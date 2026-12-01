import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import TrashLink from '../../../components/TrashLink'
import { calendar as calendarApi } from './api'
import { FAMILY, PRIVATE, canEditItem, isFamily, isGuest } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import EventModal from '../../../components/EventModal'
import CalendarGrid from '../../../components/CalendarGrid'

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']

const PRI_ON = {
  High:   'bg-orange-500 text-on-accent border-orange-500',
  Medium: 'bg-yellow-400 text-charcoal-900 border-yellow-400',
  Low:    'bg-charcoal-300 dark:bg-charcoal-600 text-charcoal-700 dark:text-charcoal-200 border-charcoal-300 dark:border-charcoal-600',
}
const PRI_OFF = 'bg-transparent text-charcoal-500 dark:text-charcoal-400 border-charcoal-300 dark:border-charcoal-700 hover:text-fg'

// One calendar, three views (owner, 2026-11-30: "turn family and personal calendar
// into one module with View toggle"). The Family page links here with ?view=family.
const VIEWS = [
  { id: 'mine',   label: '🔒 Mine' },
  { id: 'family', label: '🏠 Family' },
  { id: 'all',    label: 'All' },
]
const VIEW_KEY = 'lc_calendar_view'

function savedView() {
  try { return localStorage.getItem(VIEW_KEY) } catch { return null }
}

function todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function Calendar() {
  const { user } = useAuth()
  const poolEmoji = '🏠'
  // The family side can be switched off for a person (Admin → Users).
  const poolModuleVisible = !user?.disabledModules?.includes('family')

  const today = new Date()
  const [year, setYear]   = useState(today.getFullYear())
  const [month, setMonth] = useState(today.getMonth())
  const [tasks, setTasks]               = useState([])
  const [events, setEvents]             = useState([])
  const [selected, setSelected] = useState(todayStr())
  const [shownPriorities, setShownPriorities] = useState(['High', 'Medium', 'Low'])
  const [showModal, setShowModal]       = useState(false)
  const [editTask, setEditTask]         = useState(null)
  const [showEventModal, setShowEventModal] = useState(false)
  const [editEvent, setEditEvent]       = useState(null)
  const [loading, setLoading] = useState(true)
  const [searchParams, setSearchParams] = useSearchParams()
  const [view, setViewState] = useState(() => {
    if (!poolModuleVisible) return 'mine'
    const asked = searchParams.get('view')
    const start = VIEWS.some(v => v.id === asked) ? asked : savedView()
    return VIEWS.some(v => v.id === start) ? start : 'all'
  })
  function setView(next) {
    setViewState(next)
    try { localStorage.setItem(VIEW_KEY, next) } catch { /* a remembered view is only a convenience */ }
  }

  // ?view= from a link is read once, then dropped from the address bar.
  useEffect(() => {
    if (!searchParams.get('view')) return
    searchParams.delete('view')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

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

  // Mine = my private items plus the family tasks that are mine to do (assigned
  // to me, or added by me and not handed to anyone). Family = everything the
  // family shares. All = both. Family items carry CalendarGrid's 🏠 mark.
  const mineToDo = t => t.assigned_to === user?.name || (t.owner === user?.name && !t.assigned_to)
  const showTask = t => (view === 'family' ? isFamily(t)
    : view === 'mine' ? (!isFamily(t) || mineToDo(t))
    : true)
  const showEvent = e => (view === 'family' ? isFamily(e) : view === 'mine' ? !isFamily(e) : true)
  const mark = x => (isFamily(x) ? { ...x, _household: true, _poolEmoji: poolEmoji } : x)

  const allCalendarTasks = tasks.filter(t => t.status !== 'done').filter(showTask).map(mark)
  const visibleTasks = allCalendarTasks.filter(t => shownPriorities.includes(t.priority))
  const allEvents = events.filter(showEvent).map(mark)

  // New items start on the side being looked at; a Guest only reads the family side.
  const newScope = view === 'family' ? FAMILY : PRIVATE
  const readOnly = view === 'family' && isGuest(user)

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <span className="flex items-center gap-2 min-w-0"><h1 className="page-title">Calendar</h1><HelpButton section="calendar" /><TrashLink module="calendar" /></span>
        {!readOnly && (
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => { setEditTask(null); setShowModal(true) }}
              className="btn-secondary"
            >
              + Task
            </button>
            <button
              onClick={() => { setEditEvent(null); setShowEventModal(true) }}
              className="btn-primary"
            >
              + Event
            </button>
          </div>
        )}
      </div>

      {/* View: Mine / Family / All */}
      {poolModuleVisible && (
        <div role="radiogroup" aria-label="Calendar view" className="tabs">
          {VIEWS.map(v => (
            <button
              key={v.id}
              type="button"
              role="radio"
              aria-checked={view === v.id}
              onClick={() => setView(v.id)}
              className={`tab ${view === v.id ? 'tab-on' : ''}`}
            >
              {v.label}
            </button>
          ))}
        </div>
      )}

      {/* Which task priorities show */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="section-label">Tasks</span>
        {['High', 'Medium', 'Low'].map(p => (
          <button
            key={p}
            onClick={() => togglePriority(p)}
            aria-pressed={shownPriorities.includes(p)}
            className={`text-xs px-2.5 py-1 rounded-full border font-medium transition-colors ${
              shownPriorities.includes(p) ? PRI_ON[p] : PRI_OFF
            }`}
          >
            {p}
          </button>
        ))}
      </div>

      {/* Month nav */}
      <div className="flex items-center justify-between gap-2">
        <button onClick={prev} aria-label="Previous month" className="btn-icon shrink-0"><ChevronLeft className="w-5 h-5" strokeWidth={1.75} /></button>
        <div className="flex items-center gap-3 min-w-0">
          <span className="font-display font-semibold text-lg truncate">{MONTHS[month]} {year}</span>
          <button onClick={goToday} className="pill shrink-0">
            Today
          </button>
        </div>
        <button onClick={next} aria-label="Next month" className="btn-icon shrink-0"><ChevronRight className="w-5 h-5" strokeWidth={1.75} /></button>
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
          readOnly={readOnly}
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


      {showModal && (
        <TaskModal
          task={editTask}
          defaultScope={newScope}
          onClose={() => { setShowModal(false); setEditTask(null) }}
          onSave={() => { setShowModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowModal(false); setEditTask(null); load() }}
        />
      )}
      {showEventModal && (
        <EventModal
          event={editEvent}
          defaultDate={selected || undefined}
          defaultScope={newScope}
          onClose={() => { setShowEventModal(false); setEditEvent(null) }}
          onSave={() => { setShowEventModal(false); setEditEvent(null); load() }}
        />
      )}
    </div>
  )
}
