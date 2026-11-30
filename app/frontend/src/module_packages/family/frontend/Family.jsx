import { useEffect, useRef, useState } from 'react'
import HelpButton from '../../../components/HelpButton'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { calendar as calendarApi } from '../../calendar/frontend/api'
import { FAMILY, canCompleteItem, canEditItem, isGuest } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import EventModal from '../../../components/EventModal'
import CalendarGrid from '../../../components/CalendarGrid'
import EmptyState from '../../../components/EmptyState'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import { catColor } from '../../../lib/constants'
import { handleTabListKeyDown } from '../../../lib/tabListKeyboard'

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']

const PRI_ON = {
  High:   'bg-orange-500 text-white border-orange-500',
  Medium: 'bg-yellow-400 text-charcoal-900 border-yellow-400',
  Low:    'bg-charcoal-400 text-white border-charcoal-400',
}
const PRI_OFF = 'bg-transparent text-charcoal-500 dark:text-charcoal-400 border-charcoal-300 dark:border-charcoal-600'

const PRI_DOT = {
  High:   'bg-orange-500',
  Medium: 'bg-yellow-400',
  Low:    'bg-charcoal-300 dark:bg-charcoal-600',
}

const TABS = [
  { id: 'calendar', label: 'Calendar' },
  { id: 'tasks',    label: 'Tasks' },
]

function todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function Family() {
  const { user } = useAuth()
  // Anyone but a guest can add family items. Changing one is decided per
  // item (the person who added it, or a Parent): see lib/familyScope.js.
  const canAdd   = !isGuest(user)
  const calendarOn = !user?.disabledModules?.includes('calendar')
  const today    = new Date()

  const [view, setView]     = useState('calendar')
  const tabRefs = useRef([])
  const [year, setYear]     = useState(today.getFullYear())
  const [month, setMonth]   = useState(today.getMonth())
  const [tasks, setTasks]   = useState([])
  const [events, setEvents] = useState([])
  const [selected, setSelected]           = useState(todayStr())
  const [shownPriorities, setShownPriorities] = useState(['High', 'Medium', 'Low'])
  const [taskFilter, setTaskFilter]       = useState('pending')
  const [showTaskModal, setShowTaskModal] = useState(false)
  const [editTask, setEditTask]           = useState(null)
  const [showEventModal, setShowEventModal] = useState(false)
  const [editEvent, setEditEvent]         = useState(null)

  async function load() {
    const [t, e] = await Promise.allSettled([
      tasksApi.list(FAMILY),
      calendarOn ? calendarApi.events(FAMILY) : Promise.resolve([]),
    ])
    if (t.status === 'fulfilled') setTasks(t.value)
    if (e.status === 'fulfilled') setEvents(e.value)
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load() }, [])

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
  async function toggleDone(task) {
    const newStatus = task.status === 'done' ? 'pending' : 'done'
    await tasksApi.update(task.id, { status: newStatus })
    load()
  }

  const pendingTasks = tasks.filter(t => t.status !== 'done')
  const visibleTasks = pendingTasks.filter(t => shownPriorities.includes(t.priority))

  const _today = todayStr()
  const filteredTasks = tasks.filter(t =>
    taskFilter === 'all'     ? true :
    taskFilter === 'pending' ? t.status === 'pending' :
    taskFilter === 'done'    ? t.status === 'done' :
    taskFilter === 'overdue' ? (t.status === 'pending' && t.due_date && t.due_date < _today) : true
  )

  const pull = usePullToRefresh(load)

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />

      {/* Header */}
      <div>
        <span className="flex items-center gap-2"><h1 className="text-2xl font-bold">Family</h1><HelpButton section="family" /></span>
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-0.5">Everything shared with the whole family</p>
      </div>

      {/* Tab bar */}
      <div role="tablist" aria-label="Family view" className="flex gap-1 bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-1">
        {TABS.map(({ id, label }, i, arr) => (
          <button
            key={id}
            ref={el => { tabRefs.current[i] = el }}
            role="tab"
            aria-selected={view === id}
            tabIndex={view === id ? 0 : -1}
            onClick={() => setView(id)}
            onKeyDown={e => handleTabListKeyDown(e, {
              tabs: arr.map(t => t.id),
              activeIndex: i,
              onActivate: setView,
              refs: tabRefs,
            })}
            className={`flex-1 py-1.5 rounded-md text-xs font-medium transition-colors ${
              view === id
                ? 'bg-white dark:bg-charcoal-600 text-charcoal-900 dark:text-gray-100 shadow-sm'
                : 'text-charcoal-500 dark:text-charcoal-400'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* ── Calendar tab ── */}
      {view === 'calendar' && (
        <>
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

          {/* Calendar action bar — priority filters + add buttons */}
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
            </div>
            {canAdd && (
              <div className="flex gap-2 ml-auto">
                <button
                  onClick={() => { setEditEvent(null); setShowEventModal(true) }}
                  className="btn-primary text-sm px-3 py-1.5"
                >
                  + Event
                </button>
                <button
                  onClick={() => { setEditTask(null); setShowTaskModal(true) }}
                  className="btn-ghost text-sm px-3 py-1.5"
                >
                  + Task
                </button>
              </div>
            )}
          </div>

          {/* Calendar grid — full-bleed on mobile, card on desktop */}
          <div className="-mx-4 md:mx-0 md:card md:p-4">
            <CalendarGrid
              tasks={pendingTasks}
              visibleTasks={visibleTasks}
              events={events}
              year={year}
              month={month}
              selectedDay={selected}
              onSelectDay={ds => setSelected(ds ?? todayStr())}
              readOnly={!canAdd}
              onEditTask={task => { setEditTask(task); setShowTaskModal(true) }}
              onEditEvent={ev  => { if (!canEditItem(user, ev)) return; setEditEvent(ev); setShowEventModal(true) }}
              onAddTask={() => { setEditTask(null); setShowTaskModal(true) }}
              onAddEvent={() => { setEditEvent(null); setShowEventModal(true) }}
            />
          </div>
        </>
      )}

      {/* ── Tasks tab ── */}
      {view === 'tasks' && (
        <>
          {/* Filter bar + add button */}
          <div className="flex items-center gap-2">
            <div className="flex gap-1 bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-1 flex-1">
              {['pending', 'all', 'done', 'overdue'].map(f => (
                <button
                  key={f}
                  onClick={() => setTaskFilter(f)}
                  className={`flex-1 py-1 rounded-md text-xs font-medium capitalize transition-colors ${
                    taskFilter === f
                      ? 'bg-white dark:bg-charcoal-600 text-charcoal-900 dark:text-gray-100 shadow-sm'
                      : 'text-charcoal-500 dark:text-charcoal-400'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
            {canAdd && (
              <button
                onClick={() => { setEditTask(null); setShowTaskModal(true) }}
                className="btn-primary text-sm px-3 py-1.5 shrink-0"
              >
                + Task
              </button>
            )}
          </div>

          {/* Task list */}
          {filteredTasks.length === 0 ? (
            <EmptyState
              icon="✓"
              title="No family tasks here"
              description="A task becomes a family task when you pick Family on it."
              ctaLabel={canAdd ? '+ Task' : undefined}
              onCta={canAdd ? () => { setEditTask(null); setShowTaskModal(true) } : undefined}
            />
          ) : (
            <div className="space-y-2">
              {filteredTasks.map(task => (
                <FamilyTaskCard
                  key={task.id}
                  task={task}
                  canEdit={canEditItem(user, task)}
                  canComplete={canCompleteItem(user, task)}
                  today={_today}
                  onDone={() => toggleDone(task)}
                  onEdit={() => { setEditTask(task); setShowTaskModal(true) }}
                />
              ))}
            </div>
          )}
        </>
      )}

      {/* Clears the fixed mobile footer nav so the bottom of either tab is never hidden behind it */}
      <div className="h-20 md:hidden" aria-hidden="true" />

      {/* Modals */}
      {showTaskModal && (
        <TaskModal
          task={editTask}
          defaultScope={FAMILY}
          onClose={() => { setShowTaskModal(false); setEditTask(null) }}
          onSave={() => { setShowTaskModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowTaskModal(false); setEditTask(null); load() }}
        />
      )}
      {showEventModal && (
        <EventModal
          event={editEvent}
          defaultDate={selected || undefined}
          defaultScope={FAMILY}
          onClose={() => { setShowEventModal(false); setEditEvent(null) }}
          onSave={() => { setShowEventModal(false); setEditEvent(null); load() }}
        />
      )}
    </div>
  )
}

function FamilyTaskCard({ task, canEdit, canComplete, today, onDone, onEdit }) {
  const overdue = task.status === 'pending' && task.due_date && task.due_date < today

  return (
    <div className={`card p-3 flex items-start gap-3 overflow-hidden ${overdue ? 'border-red-500/40' : ''}`}>
      {/* Checkbox */}
      <button
        onClick={onDone}
        disabled={!canComplete}
        aria-label={task.status === 'done' ? 'Mark not done' : 'Mark done'}
        title={canComplete ? undefined : 'Only the person this is assigned to, the person who added it, or a parent can tick this off'}
        className={`mt-0.5 shrink-0 w-5 h-5 rounded transition-colors flex items-center justify-center text-white text-xs disabled:opacity-40 disabled:cursor-not-allowed ${
          task.status === 'done'
            ? 'bg-orange-500 hover:bg-orange-400'
            : 'border-2 border-charcoal-300 dark:border-charcoal-600 hover:border-orange-500 hover:bg-orange-500'
        }`}
      >
        {task.status === 'done' && '✓'}
      </button>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className={`badge ${catColor(task.category)}`}>{task.category}</span>
          <span className={`w-2 h-2 rounded-full shrink-0 ${PRI_DOT[task.priority] || 'bg-charcoal-300'}`} />
          <span className="text-xs text-charcoal-500 dark:text-charcoal-400">{task.priority}</span>
          {overdue && <span className="text-xs text-red-500 font-medium">OVERDUE</span>}
        </div>
        <p className={`text-sm mt-1 truncate ${task.status === 'done' ? 'line-through text-charcoal-400' : ''}`}>
          {task.recurrence && '↻ '}{task.title}
        </p>
        <div className="flex items-center gap-2 mt-0.5 flex-wrap">
          {task.due_date && (
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Due {task.due_date}</p>
          )}
          {task.assigned_to && (
            <p className="text-xs text-blue-500 dark:text-blue-400 font-medium">→ {task.assigned_to}</p>
          )}
          {(task.owner || task.created_by) && (
            <p className="text-xs text-charcoal-400 dark:text-charcoal-500">by {task.owner || task.created_by}</p>
          )}
        </div>
        {task.notes && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5 truncate">{task.notes}</p>
        )}
      </div>

      {/* Edit — the person who added it, or a parent */}
      {canEdit && (
        <button onClick={onEdit} aria-label="Edit" className="text-charcoal-400 hover:text-orange-500 p-1 text-xs shrink-0">✎</button>
      )}
    </div>
  )
}
