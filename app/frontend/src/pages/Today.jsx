import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { tasks as tasksApi } from '../module_packages/tasks/frontend/api'
import { canCompleteItem } from '../lib/familyScope'
import { fmtMoney } from '../components/finance/money'
import PullToRefreshIndicator from '../components/PullToRefreshIndicator'
import usePullToRefresh from '../lib/usePullToRefresh'
import { TICK_HOLD_MS } from '../lib/useTickHold'
import TickCircle from '../components/plan/TickCircle'
import {
  addDays, dayWord, fmtTime, isoDate, minutesOfDay, nowMinutes, parseIso, shortDate, splitTime, untilWords,
} from '../components/plan/planDates'

// The home page: what matters for this person today (family rework, 2026-11-30;
// redesigned the same day from the approved mockup). One call, GET /api/v1/today;
// every section is there only when its module is on for this person, and a
// section with nothing in it isn't shown.
//
// Top: "Up next" (the next timed event, a countdown and what comes after) and
// the 1-3 tasks that matter today. Then one "This week" list (events and
// birthdays together), then money, quietly.

const MATTERS_SHOWN = 3

function greeting(name) {
  const h = new Date().getHours()
  const part = h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
  return `${part}, ${(name || '').split(' ')[0]}`
}

function longDate(iso) {
  return parseIso(iso).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })
}

// Re-render every 30 s so the countdown and "what's next" stay true.
function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 30000)
    return () => clearInterval(id)
  }, [])
  return now
}

const familyMark = <span aria-label="Family" title="Family">🏠</span>

// The next timed event that hasn't ended, and the one after it.
function pickUpNext(list, todayIso, now) {
  const mins = nowMinutes(now)
  const live = (list || []).filter(e => {
    if (e.start_date > todayIso) return true
    if (e.start_date < todayIso) return false
    const end = minutesOfDay(e.end_time) ?? minutesOfDay(e.start_time)
    return end > mins || (!e.end_time && minutesOfDay(e.start_time) >= mins)
  })
  return { next: live[0] || null, then: live[1] || null }
}

function countdown(ev, todayIso, now) {
  if (ev.start_date !== todayIso) return dayWord(ev.start_date, todayIso)
  const start = minutesOfDay(ev.start_time)
  const mins = nowMinutes(now)
  if (start <= mins) return 'Now'
  return untilWords(start - mins)
}

// One plain meta line for a task: "Overdue since Sat · High · 🏠 yours"
function TaskMeta({ task, user, todayIso }) {
  const parts = []
  const late = task.due_date && task.due_date < todayIso
  if (late) {
    const word = dayWord(task.due_date, todayIso)
    parts.push(<span key="d" className="text-red-600 dark:text-red-400">Overdue since {word === 'Yesterday' ? 'yesterday' : word}</span>)
  } else if (task.due_date) {
    parts.push(<span key="d">{dayWord(task.due_date, todayIso)}{task.due_time ? ` · ${fmtTime(task.due_time)}` : ''}</span>)
  }
  if (task.priority === 'High') parts.push(<span key="p">High</span>)
  if (task.scope === 'family') {
    parts.push(<span key="f">{familyMark} {task.assigned_to === user?.name ? 'yours' : (task.assigned_to || 'family')}</span>)
  }
  if (!parts.length) return null
  return (
    <p className="text-[13px] text-charcoal-500 dark:text-charcoal-400 mt-0.5 break-words">
      {parts.map((p, i) => <span key={i}>{i > 0 && ' · '}{p}</span>)}
    </p>
  )
}

function TaskRow({ task, user, todayIso, done, onToggle }) {
  return (
    <li className="flex items-start gap-3 py-3 border-t border-charcoal-200 dark:border-charcoal-800 first:border-t-0">
      <span className="pt-0.5 shrink-0">
        <TickCircle
          done={done}
          onClick={() => onToggle(task)}
          disabled={!canCompleteItem(user, task)}
          label={done ? `Mark "${task.title}" not done` : `Mark "${task.title}" done`}
        />
      </span>
      <Link to={`/tasks?task=${task.id}`} className="min-w-0 flex-1 py-0.5">
        <p className="text-[15px] break-words">{task.title}</p>
        <TaskMeta task={task} user={user} todayIso={todayIso} />
      </Link>
    </li>
  )
}

function SectionHead({ title, to, linkLabel, tone }) {
  return (
    <div className="flex items-center justify-between gap-2 mb-2">
      <h2 className={`section-label ${tone || ''}`}>{title}</h2>
      {to && (
        <Link to={to} className="inline-flex items-center gap-0.5 min-h-[44px] -my-3 text-sm text-orange-600 dark:text-orange-400 hover:underline shrink-0">
          {linkLabel}
        </Link>
      )}
    </div>
  )
}

function UpNext({ next, then, todayIso, now }) {
  const { clock, suffix } = splitTime(next.start_time)
  const soon = countdown(next, todayIso, now)
  return (
    <div className="p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="section-label !text-orange-600 dark:!text-orange-400 flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-orange-500" aria-hidden="true" />
          Up next
        </h2>
        <span className="text-sm text-charcoal-500 dark:text-charcoal-400">{soon}</span>
      </div>
      <Link to={`/calendar?event=${next.id}`} className="mt-2 flex items-start gap-3 min-w-0">
        <span className="shrink-0 font-display font-semibold text-fg leading-none pt-0.5">
          <span className="text-[2.1rem] tracking-tight">{clock}</span>
          <span className="text-sm text-charcoal-500 dark:text-charcoal-400 ml-0.5 font-sans font-normal">{suffix}</span>
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-lg font-semibold leading-snug break-words">{next.title}</span>
          <span className="block text-sm text-charcoal-500 dark:text-charcoal-400">
            {next.start_date !== todayIso && `${dayWord(next.start_date, todayIso)} · `}
            {next.end_time ? `Until ${fmtTime(next.end_time)}` : fmtTime(next.start_time)}
            {next.scope === 'family' && <> · {familyMark}</>}
          </span>
        </span>
      </Link>
      {then && (
        <p className="mt-3 text-sm text-charcoal-600 dark:text-charcoal-300 break-words">
          Then{' '}
          {then.start_date !== todayIso && <>{dayWord(then.start_date, todayIso)} </>}
          <span className="font-semibold text-fg">{fmtTime(then.start_time)}</span> {then.title}
          {then.scope === 'family' && <> {familyMark}</>}
        </p>
      )}
    </div>
  )
}

// The week's events and birthdays as one list of { key, day, title, right, to }.
function weekRows(data, shownIds, now) {
  const todayIso = data.date
  const weekEnd = addDays(todayIso, 6)
  const mins = nowMinutes(now)
  const rows = []
  for (const e of data.events || []) {
    if (shownIds.has(e.id)) continue
    const day = e.start_date < todayIso ? todayIso : e.start_date
    if (day > weekEnd) continue
    const timed = !e.all_day && e.start_time
    // Today's timed events that have ended drop off.
    if (timed && e.start_date === todayIso) {
      const end = minutesOfDay(e.end_time) ?? minutesOfDay(e.start_time)
      if (end < mins) continue
    }
    rows.push({
      key: `e-${e.id}`,
      day,
      sort: `${day} ${timed ? e.start_time : '00:00'}`,
      title: e.title,
      family: e.scope === 'family',
      right: timed && e.start_date === day ? fmtTime(e.start_time) : 'All day',
      to: `/calendar?event=${e.id}`,
    })
  }
  for (const d of data.dates || []) {
    if (d.in_days > 6) continue
    rows.push(dateRow(d, todayIso))
  }
  rows.sort((a, b) => (a.sort < b.sort ? -1 : a.sort > b.sort ? 1 : 0))
  return rows
}

function dateRow(d, todayIso) {
  const day = addDays(todayIso, d.in_days)
  const title = d.kind === 'birthday'
    ? (d.years ? `${d.name} turns ${d.years}` : `${d.name}'s birthday`)
    : `${d.name}'s anniversary${d.years ? ` (${d.years})` : ''}`
  return {
    key: `d-${d.contact_id}-${d.kind}`,
    day,
    sort: `${day} 00:00`,
    title: `${title} ${d.icon}`,
    right: d.kind === 'birthday' ? 'Birthday' : 'Anniversary',
    to: '/contacts',
  }
}

function WeekRow({ row, todayIso }) {
  return (
    <li className="border-t border-charcoal-200 dark:border-charcoal-800 first:border-t-0">
      <Link to={row.to} className="flex items-center gap-3 px-4 py-3 min-h-[48px] hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors">
        <span className="w-[4.5rem] shrink-0 text-sm text-charcoal-500 dark:text-charcoal-400">{dayWord(row.day, todayIso)}</span>
        <span className="flex-1 min-w-0 text-[15px] break-words">
          {row.title}{row.family && <> {familyMark}</>}
        </span>
        <span className="shrink-0 text-sm text-charcoal-500 dark:text-charcoal-400 tabular-nums">{row.right}</span>
      </Link>
    </li>
  )
}

export default function Today() {
  const { user } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [showAll, setShowAll] = useState(false)
  const [ticked, setTicked] = useState(() => new Set())
  const now = useClock()

  async function load() {
    try {
      setData(await get('/today'))
      setError('')
    } catch (e) {
      setError(e.message || 'Could not load today')
    }
  }
  useEffect(() => { load() }, [])
  const pull = usePullToRefresh(load)

  async function toggle(task) {
    // The tick shows at once and the row stays a moment, so the check is seen
    // and a second tap can take it back; the reload then drops the row.
    const untick = () => setTicked(prev => { const n = new Set(prev); n.delete(task.id); return n })
    const undo = ticked.has(task.id)
    if (undo) untick()
    else setTicked(prev => new Set(prev).add(task.id))
    try {
      await Promise.all([
        tasksApi.update(task.id, { status: undo ? 'pending' : 'done' }),
        !undo && new Promise(r => setTimeout(r, TICK_HOLD_MS)),
      ])
      await load()
    } catch (e) {
      setError(e.message)
    }
    if (!undo) untick()
  }

  if (!data) {
    return (
      <div className="w-full max-w-3xl mx-auto">
        {error ? <p className="text-sm text-red-500">{error}</p> : <div className="h-32 card animate-pulse" />}
      </div>
    )
  }

  const todayIso = data.date || isoDate()
  const t = data.tasks
  const matters = t ? [...t.overdue, ...t.today, ...t.important] : []
  const coming = t ? t.coming : []
  const shownMatters = showAll ? matters : matters.slice(0, MATTERS_SHOWN)
  const hiddenCount = matters.length - shownMatters.length + (showAll ? 0 : coming.length)

  const { next, then } = data.up_next ? pickUpNext(data.up_next, todayIso, now) : { next: null, then: null }
  const shownIds = new Set([next?.id, then?.id].filter(Boolean))
  const week = data.events ? weekRows(data, shownIds, now) : []
  const later = (data.dates || []).filter(d => d.in_days > 6)
  const hasTopCard = next || matters.length > 0 || (showAll && coming.length > 0)

  return (
    <div className="w-full max-w-5xl mx-auto">
      <PullToRefreshIndicator {...pull} />
      <div className="mb-5">
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400">{longDate(todayIso)}</p>
        <h1 className="page-title !text-[1.75rem] sm:!text-3xl mt-0.5">{greeting(data.name)}</h1>
      </div>
      {error && <p className="text-sm text-red-500 mb-3">{error}</p>}

      <div className="grid gap-6 min-[900px]:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] items-start">
        <div className="space-y-6 min-w-0">
          {hasTopCard && (
            <section className="card overflow-hidden" aria-label="Up next and what matters today">
              {next && <UpNext next={next} then={then} todayIso={todayIso} now={now} />}
              {(matters.length > 0 || (showAll && coming.length > 0)) && (
                <div className={`px-4 sm:px-5 pt-4 pb-2 ${next ? 'border-t border-charcoal-200 dark:border-charcoal-800' : ''}`}>
                  <SectionHead
                    title="Matters today"
                    to="/tasks"
                    linkLabel={<>All {t.open_count}<ChevronRight className="w-4 h-4" strokeWidth={2} aria-hidden="true" /></>}
                  />
                  <ul>
                    {shownMatters.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={todayIso} done={ticked.has(x.id)} onToggle={toggle} />)}
                  </ul>
                  {showAll && coming.length > 0 && (
                    <>
                      <p className="section-label mt-3 mb-1">Coming up</p>
                      <ul>
                        {coming.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={todayIso} done={ticked.has(x.id)} onToggle={toggle} />)}
                      </ul>
                    </>
                  )}
                  {(hiddenCount > 0 || showAll) && (
                    <button
                      type="button"
                      onClick={() => setShowAll(s => !s)}
                      className="w-full min-h-[44px] text-sm text-charcoal-500 dark:text-charcoal-400 hover:text-fg border-t border-charcoal-200 dark:border-charcoal-800"
                    >
                      {showAll ? 'Show less' : `${hiddenCount} more to do`}
                    </button>
                  )}
                </div>
              )}
            </section>
          )}

          {t && !hasTopCard && (
            <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
              Nothing pressing today.{' '}
              {coming.length > 0
                ? <button type="button" onClick={() => setShowAll(true)} className="text-orange-600 dark:text-orange-400 hover:underline">{coming.length} coming up this week</button>
                : <Link to="/tasks?create=1" className="text-orange-600 dark:text-orange-400 hover:underline">Add a task</Link>}
            </p>
          )}
        </div>

        <div className="space-y-6 min-w-0">
          {data.events && (
            <section aria-label="This week">
              <SectionHead title="This week" to="/calendar" linkLabel="Calendar" />
              {week.length === 0 ? (
                <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
                  Nothing else on the calendar this week.{' '}
                  <Link to="/calendar?create=1" className="text-orange-600 dark:text-orange-400 hover:underline">Add an event</Link>
                </p>
              ) : (
                <ul className="card overflow-hidden">
                  {week.map(r => <WeekRow key={r.key} row={r} todayIso={todayIso} />)}
                </ul>
              )}
            </section>
          )}

          {/* Birthdays further out (the old screen showed a month ahead) */}
          {(!data.events ? (data.dates || []) : later).length > 0 && (
            <section aria-label="Birthdays and anniversaries">
              <SectionHead title={data.events ? 'Later this month' : 'Birthdays & anniversaries'} to="/contacts" linkLabel="People" />
              <ul className="card overflow-hidden">
                {(!data.events ? data.dates : later).map(d => {
                  const row = dateRow(d, todayIso)
                  return (
                    <li key={row.key} className="border-t border-charcoal-200 dark:border-charcoal-800 first:border-t-0">
                      <Link to="/contacts" className="flex items-center gap-3 px-4 py-3 min-h-[48px] hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors">
                        <span className="w-[4.5rem] shrink-0 text-sm text-charcoal-500 dark:text-charcoal-400">{d.in_days > 6 ? shortDate(row.day, todayIso) : dayWord(row.day, todayIso)}</span>
                        <span className="flex-1 min-w-0 text-[15px] break-words">{row.title}</span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}

          {data.money && data.money.length > 0 && (
            <section aria-label="Money">
              <SectionHead title="Money" to="/finance" linkLabel="Money" />
              <ul>
                {data.money.map(m => (
                  <li key={m.id} className="flex items-center justify-between gap-3 py-2.5 border-t border-charcoal-200 dark:border-charcoal-800 first:border-t-0 text-sm">
                    <span className="min-w-0 truncate text-charcoal-600 dark:text-charcoal-300">{m.icon} {m.name}{m.family ? ' 🏠' : ''}</span>
                    <span className={`tabular-nums font-medium ${m.total_cents < 0 ? 'text-red-600 dark:text-red-400' : ''}`}>{fmtMoney(m.total_cents)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      <p className="mt-8 text-xs text-charcoal-400 dark:text-charcoal-500">
        Want your own layout? Build one in <Link to="/dashboards" className="text-orange-600 dark:text-orange-400">Dashboards</Link>.
      </p>
    </div>
  )
}
