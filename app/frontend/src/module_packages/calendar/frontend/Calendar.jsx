import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import HelpButton from '../../../components/HelpButton'
import TrashLink from '../../../components/TrashLink'
import { calendar as calendarApi } from './api'
import { canEditItem, isFamily } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import EventModal from '../../../components/EventModal'
import CalendarGrid from '../../../components/CalendarGrid'

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']

const PRI_ON = {
  High:   'bg-orange-500 text-white border-orange-500',
  Medium: 'bg-yellow-400 text-charcoal-900 border-yellow-400',
  Low:    'bg-charcoal-400 text-white border-charcoal-400',
}
const PRI_OFF = 'bg-transparent text-charcoal-500 dark:text-charcoal-400 border-charcoal-300 dark:border-charcoal-600'

const POOL_ON  = 'bg-blue-500 text-white border-blue-500'
const POOL_OFF = 'bg-transparent text-charcoal-500 dark:text-charcoal-400 border-charcoal-300 dark:border-charcoal-600'

function todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function Calendar() {
  const { user } = useAuth()
  const poolEmoji = '🏠'
  const poolLabel = 'Family'
  // The family side can be switched off for a person (Admin → Users).
  const poolModuleVisible = !user?.disabledModules?.includes('family')

  const today = new Date()
  const [year, setYear]   = useState(today.getFullYear())
  const [month, setMonth] = useState(today.getMonth())
  const [tasks, setTasks]               = useState([])
  const [events, setEvents]             = useState([])
  const [selected, setSelected] = useState(todayStr())
  const [shownPriorities, setShownPriorities] = useState(['High', 'Medium', 'Low'])
  const [showPool, setShowPool]         = useState(true)
  const [showModal, setShowModal]       = useState(false)
  const [editTask, setEditTask]         = useState(null)
  const [showEventModal, setShowEventModal] = useState(false)
  const [editEvent, setEditEvent]       = useState(null)
  const [loading, setLoading] = useState(true)
  const [searchParams, setSearchParams] = useSearchParams()

  // Deep link (?event=<id>) — dashboard nav-button clicks land here.
  useEffect(() => {
    const target = searchParams.get('event')
    if (!target || loading) return
    const found = events.find(e => e.id === target)
    if (found) { setEditEvent(found); setShowEventModal(true) }
    searchParams.delete('event')
    setSearchParams(searchParams, { replace: true })
  }, [loading, events, searchParams, setSearchParams])

  // Item #3, 2026-09-04 UX Polish Batch — command palette "create" mode.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    setEditEvent(null)
    setShowEventModal(true)
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  async function load() {
    setLoading(true)
    // One call each: my own records and the family's come back together,
    // every one marked with its `scope` and `owner`.
    const which = poolModuleVisible ? 'all' : 'mine'
    const [t, e] = await Promise.allSettled([
      calendarApi.tasks(which),
      calendarApi.events(which),
    ])
    if (t.status === 'fulfilled') setTasks(t.value)
    if (e.status === 'fulfilled') setEvents(e.value)
    setLoading(false)
  }

  // Reload when the user changes only; `load` is redefined every
  // render and isn't memoized, so including it would refetch on every render.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load() }, [user?.name])

  function prev() {
    if (month === 0) { setYear(y => y - 1); setMonth(11) }
    else setMonth(m => m - 1)
  }
  function next() {
    if (month === 11) { setYear(y => y + 1); setMonth(0) }
    else setMonth(m => m + 1)
  }
  function goToday() {
    const d = new Date()
    setYear(d.getFullYear())
    setMonth(d.getMonth())
    setSelected(todayStr())
  }
  function togglePriority(p) {
    setShownPriorities(prev =>
      prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p]
    )
  }

  // My own tasks always; a family task shows when it is mine to do (assigned
  // to me, or added by me and not handed to anyone) and the 🏠 filter is on.
  const allCalendarTasks = tasks
    .filter(t => t.status !== 'done')
    .filter(t => !isFamily(t)
      || (showPool && (t.assigned_to === user?.name || (t.owner === user?.name && !t.assigned_to))))
    .map(t => (isFamily(t) ? { ...t, _household: true, _poolEmoji: poolEmoji } : t))
  const visibleTasks = allCalendarTasks.filter(t => shownPriorities.includes(t.priority))

  // My events plus the family's; family ones are tagged for CalendarGrid's 🏠 mark.
  const allEvents = events
    .filter(e => !isFamily(e) || showPool)
    .map(e => (isFamily(e) ? { ...e, _household: true, _poolEmoji: poolEmoji } : e))

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="flex items-center gap-2"><h1 className="text-2xl font-bold">Calendar</h1><HelpButton section="calendar" /><TrashLink module="calendar" /></span>
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex gap-1">
            {['High', 'Medium', 'Low'].map(p => (
              <button
                key={p}
                onClick={() => togglePriority(p)}
                className={`text-xs px-2.5 py-1 rounded-full border font-medium transition-colors ${
                  shownPriorities.includes(p) ? PRI_ON[p] : PRI_OFF
                }`}
              >
                {p}
              </button>
            ))}
            {poolModuleVisible && (
              <button
                onClick={() => setShowPool(h => !h)}
                aria-label={showPool ? `Hide ${poolLabel} events` : `Show ${poolLabel} events`}
                className={`text-xs px-2.5 py-1 rounded-full border font-medium transition-colors ${
                  showPool ? POOL_ON : POOL_OFF
                }`}
              >
                {poolEmoji}
              </button>
            )}
          </div>
          <button
            onClick={() => { setEditEvent(null); setShowEventModal(true) }}
            className="btn-primary"
          >
            + Event
          </button>
          <button
            onClick={() => { setEditTask(null); setShowModal(true) }}
            className="btn-ghost"
          >
            + Task
          </button>
        </div>
      </div>

      {/* Month nav */}
      <div className="flex items-center justify-between">
        <button onClick={prev} aria-label="Previous month" className="btn-ghost px-3 py-1.5 text-sm">‹</button>
        <div className="flex items-center gap-3">
          <span className="font-semibold text-base">{MONTHS[month]} {year}</span>
          <button
            onClick={goToday}
            className="text-xs px-2 py-0.5 rounded border border-orange-400 text-orange-500 hover:bg-orange-50 dark:hover:bg-orange-900/20 transition-colors"
          >
            Today
          </button>
        </div>
        <button onClick={next} aria-label="Next month" className="btn-ghost px-3 py-1.5 text-sm">›</button>
      </div>

      {/* Calendar grid — full-bleed on mobile, card on desktop */}
      <div className="-mx-4 md:mx-0 md:card md:p-4">
        <CalendarGrid
          tasks={allCalendarTasks}
          visibleTasks={visibleTasks}
          events={allEvents}
          year={year}
          month={month}
          selectedDay={selected}
          onSelectDay={ds => setSelected(ds ?? todayStr())}
          onEditTask={task => { setEditTask(task); setShowModal(true) }}
          onEditEvent={ev => {
            if (!canEditItem(user, ev)) return
            setEditEvent(ev)
            setShowEventModal(true)
          }}
          onAddTask={() => { setEditTask(null); setShowModal(true) }}
          onAddEvent={() => { setEditEvent(null); setShowEventModal(true) }}
        />
      </div>

      {/* Clears the fixed mobile footer nav so the bottom of the grid/day panel is never hidden behind it */}
      <div className="h-20 md:hidden" aria-hidden="true" />

      {showModal && (
        <TaskModal
          task={editTask}
          onClose={() => { setShowModal(false); setEditTask(null) }}
          onSave={() => { setShowModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowModal(false); setEditTask(null); load() }}
        />
      )}
      {showEventModal && (
        <EventModal
          event={editEvent}
          defaultDate={selected || undefined}
          onClose={() => { setShowEventModal(false); setEditEvent(null) }}
          onSave={() => { setShowEventModal(false); setEditEvent(null); load() }}
        />
      )}
    </div>
  )
}
