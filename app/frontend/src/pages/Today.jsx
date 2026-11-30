import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { tasks as tasksApi } from '../module_packages/tasks/frontend/api'
import { canCompleteItem } from '../lib/familyScope'
import { fmtMoney } from '../components/finance/money'
import PullToRefreshIndicator from '../components/PullToRefreshIndicator'
import usePullToRefresh from '../lib/usePullToRefresh'

// The home page: what matters for this person today (family rework, 2026-11-30).
// One call, GET /api/v1/today; every section is there only when its module
// is on for this person.

function greeting(name) {
  const h = new Date().getHours()
  const part = h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
  return `${part}, ${(name || '').split(' ')[0]}`
}

function longDate(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })
}

function shortDay(iso, todayIso) {
  if (iso === todayIso) return 'Today'
  const d = new Date(`${iso}T12:00:00`)
  const t = new Date(`${todayIso}T12:00:00`)
  if ((d - t) / 86400000 === 1) return 'Tomorrow'
  return d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
}

function Section({ title, to, linkLabel, children }) {
  return (
    <section className="card p-4">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h2 className="font-semibold">{title}</h2>
        {to && <Link to={to} className="text-xs text-orange-600 dark:text-orange-400 shrink-0">{linkLabel || 'Open'} →</Link>}
      </div>
      {children}
    </section>
  )
}

function Empty({ children }) {
  return <p className="text-sm text-charcoal-400 dark:text-charcoal-500">{children}</p>
}

function TaskRow({ task, user, todayIso, onToggle, tone }) {
  const can = canCompleteItem(user, task)
  return (
    <li className="flex items-start gap-3 py-1.5">
      <button
        type="button"
        onClick={() => onToggle(task)}
        disabled={!can}
        aria-label={`Mark "${task.title}" done`}
        className="mt-0.5 shrink-0 w-5 h-5 rounded border-2 border-charcoal-300 dark:border-charcoal-600 hover:border-orange-500 hover:bg-orange-500 transition-colors disabled:opacity-40"
      />
      <div className="min-w-0 flex-1">
        <p className="text-sm break-words">{task.title}</p>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
          {task.due_date && <span className={tone === 'late' ? 'text-red-500 font-medium' : ''}>{tone === 'late' ? 'Overdue · ' : ''}{shortDay(task.due_date, todayIso)}</span>}
          {task.scope === 'family' && <span className="text-blue-500 dark:text-blue-400">{task.due_date ? ' · ' : ''}🏠 {task.assigned_to === user?.name ? 'yours' : 'family'}</span>}
          {task.priority === 'High' && <span className="text-orange-500">{task.due_date || task.scope === 'family' ? ' · ' : ''}High</span>}
        </p>
      </div>
    </li>
  )
}

export default function Today() {
  const { user } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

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
    try { await tasksApi.update(task.id, { status: 'done' }); load() } catch (e) { setError(e.message) }
  }

  if (!data) {
    return (
      <div className="w-full max-w-3xl mx-auto">
        {error ? <p className="text-sm text-red-500">{error}</p> : <div className="h-32 card animate-pulse" />}
      </div>
    )
  }

  const t = data.tasks
  const nothingToDo = t && !t.overdue.length && !t.today.length && !t.coming.length && !t.important.length
  return (
    <div className="w-full max-w-3xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />
      <div>
        <h1 className="text-2xl font-bold">{greeting(data.name)}</h1>
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-0.5">{longDate(data.date)}</p>
      </div>
      {error && <p className="text-sm text-red-500">{error}</p>}

      {t && (
        <Section title="To do" to="/tasks" linkLabel="All tasks">
          {nothingToDo ? <Empty>Nothing due. Enjoy the day.</Empty> : (
            <ul className="divide-y divide-charcoal-100 dark:divide-charcoal-800">
              {t.overdue.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={data.date} onToggle={toggle} tone="late" />)}
              {t.today.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={data.date} onToggle={toggle} />)}
              {t.important.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={data.date} onToggle={toggle} />)}
              {t.coming.map(x => <TaskRow key={x.id} task={x} user={user} todayIso={data.date} onToggle={toggle} />)}
            </ul>
          )}
        </Section>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {data.events && (
          <Section title="This week" to="/calendar" linkLabel="Calendar">
            {data.events.length === 0 ? <Empty>Nothing on the calendar this week.</Empty> : (
              <ul className="space-y-1.5">
                {data.events.map(e => (
                  <li key={e.id} className="text-sm flex gap-2">
                    <span className="text-charcoal-500 dark:text-charcoal-400 w-24 shrink-0">{shortDay(e.start_date < data.date ? data.date : e.start_date, data.date)}</span>
                    <span className="min-w-0 break-words">{e.scope === 'family' && '🏠 '}{e.title}{!e.all_day && e.start_time ? ` · ${e.start_time}` : ''}</span>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}

        {data.dates && (
          <Section title="Birthdays & anniversaries" to="/contacts" linkLabel="People">
            {data.dates.length === 0 ? <Empty>None in the next month.</Empty> : (
              <ul className="space-y-1.5">
                {data.dates.map(d => (
                  <li key={`${d.contact_id}-${d.kind}`} className="text-sm flex gap-2">
                    <span className="text-charcoal-500 dark:text-charcoal-400 w-24 shrink-0">{d.in_days === 0 ? 'Today' : d.in_days === 1 ? 'Tomorrow' : `In ${d.in_days} days`}</span>
                    <span className="min-w-0 break-words">{d.icon} {d.name}{d.years ? ` (${d.years})` : ''}</span>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}

        {data.money && data.money.length > 0 && (
          <Section title="Money" to="/finance" linkLabel="Finance">
            <ul className="space-y-1.5">
              {data.money.map(m => (
                <li key={m.id} className="text-sm flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate">{m.icon} {m.name}{m.family ? ' 🏠' : ''}</span>
                  <span className={`font-semibold tabular-nums ${m.total_cents < 0 ? 'text-red-500' : ''}`}>{fmtMoney(m.total_cents)}</span>
                </li>
              ))}
            </ul>
          </Section>
        )}
      </div>

      <p className="text-xs text-charcoal-400 dark:text-charcoal-500">
        Want your own layout? Build one in <Link to="/dashboards" className="text-orange-600 dark:text-orange-400">Dashboards</Link>.
      </p>
      <div className="h-20 md:hidden" aria-hidden="true" />
    </div>
  )
}
