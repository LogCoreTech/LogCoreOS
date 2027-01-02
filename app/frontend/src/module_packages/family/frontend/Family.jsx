import { useEffect, useState } from 'react'
import { ChevronRight, Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import HelpButton from '../../../components/HelpButton'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { calendar as calendarApi } from '../../calendar/frontend/api'
import { family as familyApi } from './api'
import { FAMILY, canCompleteItem, isGuest } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import EmptyState from '../../../components/EmptyState'
import PersonFace from '../../../components/PersonFace'
import TickMark from '../../../components/plan/TickMark'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import useTickHold from '../../../lib/useTickHold'
import { dayWords, daysBetween, isoToday, repeatWords } from '../../../lib/whenWords'

// The Family page (module redesign, 2026-11-30, mockups/family.html): the
// family at a glance (a face per person with how many family tasks they
// have open), the next thing on the family calendar, then the family's
// tasks as Reminders-style rows grouped Overdue / This week / Later.

function nowHHMM() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function timeWords(hhmm) {
  if (!hhmm) return ''
  const [h, m] = hhmm.split(':').map(Number)
  return new Date(2000, 0, 1, h, m).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
}

// The next family event that hasn't finished yet (an event already running
// counts as today's).
function nextEvent(events, today) {
  const now = nowHHMM()
  const upcoming = []
  for (const e of events || []) {
    if (!e.start_date) continue
    const last = e.end_date || e.start_date
    if (last < today) continue
    const day = e.start_date < today ? today : e.start_date
    if (day === today && !e.all_day && last === today && (e.end_time || e.start_time) && (e.end_time || e.start_time) < now) continue
    upcoming.push({ ...e, _day: day, _key: `${day} ${e.all_day ? '00:00' : (e.start_time || '00:00')}` })
  }
  upcoming.sort((a, b) => a._key.localeCompare(b._key))
  return upcoming[0] || null
}

function groupOpen(tasks, today) {
  const groups = { overdue: [], week: [], later: [] }
  for (const t of tasks) {
    if (t.due_date && t.due_date < today) groups.overdue.push(t)
    else if (t.due_date && daysBetween(today, t.due_date) < 7) groups.week.push(t)
    else groups.later.push(t)
  }
  const byDue = (a, b) => (a.due_date || '9999').localeCompare(b.due_date || '9999') || (a.due_time || '').localeCompare(b.due_time || '')
  groups.overdue.sort(byDue)
  groups.week.sort(byDue)
  groups.later.sort(byDue)
  return [
    ['Overdue', groups.overdue],
    ['This week', groups.week],
    ['Later', groups.later],
  ].filter(([, list]) => list.length > 0)
}

export default function Family() {
  const { user } = useAuth()
  // Anyone but a guest can add family items. Changing one is decided per
  // item (the person who added it, or a Parent): see lib/familyScope.js.
  const canAdd = !isGuest(user)
  const calendarOn = !user?.disabledModules?.includes('calendar')
  const [tasks, setTasks] = useState([])
  const [members, setMembers] = useState([])
  const [event, setEvent] = useState(undefined) // undefined = loading, null = nothing coming up
  const [taskFilter, setTaskFilter] = useState('open')
  const [showTaskModal, setShowTaskModal] = useState(false)
  const [editTask, setEditTask] = useState(null)
  const { held, hold } = useTickHold()
  const today = isoToday()

  async function loadTasks() {
    try { setTasks(await tasksApi.list(FAMILY)) } catch { /* the list stays as it was */ }
  }

  async function load() {
    loadTasks()
    familyApi.members().then(list => setMembers(Array.isArray(list) ? list : [])).catch(() => {})
    if (calendarOn) {
      calendarApi.events(FAMILY).then(list => setEvent(nextEvent(list, isoToday()))).catch(() => setEvent(null))
    }
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function toggleDone(task) {
    const newStatus = task.status === 'done' ? 'pending' : 'done'
    // The tick shows at once; the row leaves its list a moment later.
    setTasks(list => list.map(t => (t.id === task.id ? { ...t, status: newStatus, completed_at: newStatus === 'done' ? today : null } : t)))
    try {
      await Promise.all([tasksApi.update(task.id, { status: newStatus }), newStatus === 'done' && hold(task.id)])
    } finally {
      loadTasks()
    }
  }

  function openNew() { setEditTask(null); setShowTaskModal(true) }

  const open = tasks.filter(t => t.status === 'pending')
  const done = tasks
    .filter(t => t.status === 'done')
    .sort((a, b) => (b.completed_at || '').localeCompare(a.completed_at || ''))
  const openRows = tasks.filter(t => t.status === 'pending' || held.has(t.id))
  const dueThisWeek = open.filter(t => t.due_date && t.due_date >= today && daysBetween(today, t.due_date) < 7).length
  const overdue = open.filter(t => t.due_date && t.due_date < today).length
  const openFor = name => open.filter(t => t.assigned_to === name).length

  const meta = [
    members.length > 0 && `${members.length} of us`,
    overdue > 0 && `${overdue} overdue`,
    dueThisWeek > 0 && `${dueThisWeek} ${dueThisWeek === 1 ? 'thing' : 'things'} due this week`,
  ].filter(Boolean).join(' · ')

  const pull = usePullToRefresh(load)

  return (
    <div className="w-full max-w-4xl mx-auto space-y-5">
      <PullToRefreshIndicator {...pull} />

      {/* Header: title, one meta line, the one filled action */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="min-w-0">
          <span className="flex items-center gap-2 min-w-0">
            <h1 className="page-title leading-tight">Family</h1>
            <HelpButton section="family" />
          </span>
          {meta && <p className="text-[13px] text-charcoal-500 dark:text-charcoal-400 mt-0.5">{meta}</p>}
        </div>
        {canAdd && (
          <button onClick={openNew} className="btn-primary h-11 px-4 shrink-0">
            <Plus className="w-4 h-4" strokeWidth={2} />Task
          </button>
        )}
      </div>

      {(members.length > 0 || calendarOn) && (
        <div className="grid gap-4 min-[900px]:grid-cols-2 min-[900px]:items-center">
          {/* The family at a glance */}
          {members.length > 0 && (
            <ul className="grid grid-cols-4 sm:grid-cols-5 min-[900px]:grid-cols-4 gap-x-1 gap-y-3 text-center" aria-label="The family">
              {members.map(m => {
                const count = openFor(m.name)
                return (
                  <li key={m.name} className="flex flex-col items-center min-w-0">
                    <PersonFace name={m.name} size="lg" online={m.online} title={m.online ? `${m.name} is here now` : undefined} />
                    <span className="text-[13px] font-medium mt-1.5 max-w-full truncate">{m.name}</span>
                    <span className="text-xs text-charcoal-500 dark:text-charcoal-400">
                      {m.role === 'guest' ? 'Guest' : count > 0 ? `${count} open` : 'All clear'}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}

          {/* Next on the family calendar (opens the calendar on its Family view) */}
          {calendarOn && (
            <Link
              to={event ? `/calendar?view=family&event=${event.id}` : '/calendar?view=family'}
              className="card px-3 py-2.5 flex items-center gap-3 min-h-[64px] hover:border-orange-500/50 transition-colors"
            >
              {event ? (
                <span className="w-11 h-11 rounded-md bg-charcoal-50 dark:bg-charcoal-800 border border-charcoal-200 dark:border-charcoal-700 flex flex-col items-center justify-center leading-none shrink-0" aria-hidden="true">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-orange-600 dark:text-orange-400">
                    {new Date(`${event._day}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short' })}
                  </span>
                  <span className="text-[17px] font-semibold mt-0.5">{Number(event._day.slice(8, 10))}</span>
                </span>
              ) : (
                <span className="w-11 h-11 rounded-md bg-charcoal-50 dark:bg-charcoal-800 border border-charcoal-200 dark:border-charcoal-700 flex items-center justify-center shrink-0 text-charcoal-400" aria-hidden="true">
                  <span className="text-[17px] font-semibold">—</span>
                </span>
              )}
              <span className="flex-1 min-w-0">
                <span className="block text-xs text-charcoal-500 dark:text-charcoal-400">
                  {event ? `Next on the family calendar · ${dayWords(event._day, today)}` : 'Family calendar'}
                </span>
                <span className="block text-[15px] font-medium truncate">
                  {event === undefined
                    ? 'Loading…'
                    : event
                      ? `${event.title}${!event.all_day && event.start_time && event._day === event.start_date ? ` · ${timeWords(event.start_time)}` : ''}`
                      : 'Nothing coming up'}
                </span>
              </span>
              <ChevronRight className="w-[18px] h-[18px] text-charcoal-400 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            </Link>
          )}
        </div>
      )}

      {/* Family tasks */}
      <section>
        <div className="flex items-center justify-between gap-3">
          <h2 className="section-label">Family tasks</h2>
          <div role="radiogroup" aria-label="Show" className="grid grid-cols-2 gap-1 bg-charcoal-100 dark:bg-charcoal-900 rounded-lg p-1 w-[160px] shrink-0">
            {[['open', 'Open'], ['done', 'Done']].map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="radio"
                aria-checked={taskFilter === id}
                onClick={() => setTaskFilter(id)}
                className={`min-h-9 rounded-md text-[13px] font-medium transition-colors ${
                  taskFilter === id ? 'bg-white dark:bg-charcoal-700 text-fg shadow-sm' : 'text-charcoal-500 dark:text-charcoal-400'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {taskFilter === 'open' ? (
          openRows.length === 0 ? (
            <div className="mt-3">
              <EmptyState
                icon="✓"
                title="Nothing open for the family"
                description="A task becomes a family task when you pick Family on it."
                ctaLabel={canAdd ? '+ Task' : undefined}
                onCta={canAdd ? openNew : undefined}
              />
            </div>
          ) : (
            <div className="mt-1">
              {groupOpen(openRows, today).map(([label, list]) => (
                <div key={label}>
                  <h3 className="text-xs font-semibold text-charcoal-500 dark:text-charcoal-400 px-1 pt-3 pb-1">{label}</h3>
                  {list.map(task => (
                    <TaskRow
                      key={task.id}
                      task={task}
                      today={today}
                      canComplete={canCompleteItem(user, task)}
                      onDone={() => toggleDone(task)}
                      onOpen={() => { setEditTask(task); setShowTaskModal(true) }}
                    />
                  ))}
                </div>
              ))}
            </div>
          )
        ) : done.length === 0 ? (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 px-1 pt-4">Nothing ticked off yet.</p>
        ) : (
          <div className="mt-2">
            {done.map(task => (
              <TaskRow
                key={task.id}
                task={task}
                today={today}
                canComplete={canCompleteItem(user, task)}
                onDone={() => toggleDone(task)}
                onOpen={() => { setEditTask(task); setShowTaskModal(true) }}
              />
            ))}
          </div>
        )}
      </section>

      {showTaskModal && (
        <TaskModal
          task={editTask}
          defaultScope={FAMILY}
          onClose={() => { setShowTaskModal(false); setEditTask(null) }}
          onSave={() => { setShowTaskModal(false); setEditTask(null); loadTasks() }}
          onDelete={() => { setShowTaskModal(false); setEditTask(null); loadTasks() }}
        />
      )}
    </div>
  )
}

// One task, Apple Reminders style: a round tick, the title, one grey line.
// Tapping the row opens the task (to change it, or to read it when it's
// someone else's and you aren't a Parent; TaskModal decides).
function TaskRow({ task, today, canComplete, onDone, onOpen }) {
  const isDone = task.status === 'done'
  const overdue = !isDone && task.due_date && task.due_date < today
  const when = isDone
    ? (task.completed_at ? `Done ${dayWords(task.completed_at.slice(0, 10), today).toLowerCase()}` : 'Done')
    : task.due_date ? dayWords(task.due_date, today) : ''
  const rest = [
    task.assigned_to,
    !isDone && task.priority === 'High' && 'High',
    repeatWords(task.recurrence),
  ].filter(Boolean)

  return (
    <div className="flex items-center gap-1 min-h-[52px] border-b border-charcoal-200 dark:border-charcoal-800">
      <button
        type="button"
        onClick={onDone}
        disabled={!canComplete}
        aria-label={isDone ? `Mark "${task.title}" not done` : `Mark "${task.title}" done`}
        title={canComplete ? undefined : 'Only the person this is assigned to, the person who added it, or a parent can tick this off'}
        className="w-11 h-11 shrink-0 flex items-center justify-center rounded-full group disabled:cursor-not-allowed"
      >
        <TickMark
          done={isDone}
          className={`w-[22px] h-[22px] rounded-full ${canComplete ? '' : 'opacity-40'}`}
          ringClass="border-[1.5px]"
          idleClass="border-charcoal-400 dark:border-charcoal-500 group-hover:border-orange-500"
        />
      </button>
      <button type="button" onClick={onOpen} className="flex-1 min-w-0 text-left py-1.5 pr-1">
        <p className={`text-[15px] leading-snug break-words ${isDone ? 'line-through text-charcoal-400' : ''}`}>{task.title}</p>
        {(when || rest.length > 0) && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 truncate">
            {when && <span className={overdue ? 'text-red-600 dark:text-red-400' : ''}>{when}</span>}
            {when && rest.length > 0 && ' · '}
            {rest.join(' · ')}
          </p>
        )}
      </button>
    </div>
  )
}
