import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, ChevronDown, ChevronRight, CircleHelp, Plus, Tag, Trash2, X } from 'lucide-react'
import EmptyState from '../../../components/EmptyState'
import { goals as goalsApi } from './api'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { priorities as prioritiesApi } from '../../../lib/api'
import { useAuth } from '../../../lib/auth'
import GoalModal, { poolTaskApi } from './GoalModal'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import Segmented from '../../../components/plan/Segmented'
import { isoDate, shortDate } from '../../../components/plan/planDates'

// Goals (UI redesign 2026-11-30, from the approved mockup): a summary on top
// ("4 / 5 goals on pace", and which one needs a push), then calm rows with a
// thin progress bar and one plain line, sub-goals and linked tasks indented
// under their goal. Mine / 🏠 Family is one small switch; the status and
// timeframe filters, tags, Trash and Help fold into one menu.

const STATUS = [
  { id: 'pending', label: 'In progress' },
  { id: 'done', label: 'Done' },
  { id: 'all', label: 'All' },
]
const TIMEFRAMES = [
  { id: 'all', label: 'Any time' },
  { id: 'day', label: 'Due today' },
  { id: 'week', label: 'Due this week' },
  { id: 'month', label: 'Due this month' },
  { id: 'quarter', label: 'Due this quarter' },
  { id: 'year', label: 'Due this year' },
]

function num(v) {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  return Number.isFinite(n) ? n.toLocaleString(undefined, { maximumFractionDigits: 2 }) : String(v)
}

export default function Goals() {
  const { user, activeModuleIds } = useAuth()
  const navigate = useNavigate()
  const [goals, setGoals] = useState([])
  const [categories, setCategories] = useState([])
  const [tab, setTab] = useState('me') // 'me' | 'pool'
  const [filter, setFilter] = useState('pending')
  const [timeframe, setTimeframe] = useState('all')
  const [tagFilter, setTagFilter] = useState(null)
  const [collapsed, setCollapsed] = useState(new Set())
  const [tasksByGoal, setTasksByGoal] = useState({})
  const [openGoalId, setOpenGoalId] = useState(null)
  const [openGoalPool, setOpenGoalPool] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [showMenu, setShowMenu] = useState(false)
  const [loading, setLoading] = useState(true)

  // Two views: Mine = your private goals, Family = the family's goals
  // (everyone sees them; who may change them follows the family rules).
  const poolId = 'family'
  const poolAvailable = activeModuleIds?.includes(poolId) && !user?.disabledModules?.includes(poolId)

  async function load() {
    setLoading(true)
    try {
      const [all, prio] = await Promise.all([goalsApi.list(), prioritiesApi.get()])
      setGoals(all)
      setCategories(prio.order || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])
  useEffect(() => { if (!poolAvailable && tab === 'pool') setTab('me') }, [poolAvailable, tab])

  // Linked tasks shown inline under their goal (owner ask, 2026-08-30) —
  // fetched once per tab and grouped by goal_id client-side.
  useEffect(() => {
    let cancelled = false
    async function loadTasks() {
      const api = tab === 'pool' ? await poolTaskApi() : tasksApi
      const all = await api.list().catch(() => [])
      if (cancelled) return
      const map = {}
      for (const t of Array.isArray(all) ? all : []) {
        if (!t.goal_id) continue
        ;(map[t.goal_id] = map[t.goal_id] || []).push(t)
      }
      setTasksByGoal(map)
    }
    loadTasks()
    return () => { cancelled = true }
  }, [tab])

  function toggle(id) {
    setCollapsed(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  const fmt = dt => isoDate(dt)
  const todayStr = isoDate()
  function periodEnd(tf) {
    const d = new Date()
    if (tf === 'day') return fmt(d)
    if (tf === 'week') { const e = new Date(d); e.setDate(d.getDate() + 6); return fmt(e) }
    if (tf === 'month') return fmt(new Date(d.getFullYear(), d.getMonth() + 1, 0))
    if (tf === 'quarter') { const q = Math.floor(d.getMonth() / 3); return fmt(new Date(d.getFullYear(), q * 3 + 3, 0)) }
    if (tf === 'year') return `${d.getFullYear()}-12-31`
    return null // 'all'
  }
  const horizon = periodEnd(timeframe)
  const inWindow = g => {
    if (!g.due_date) return true // undated goals are common (due_date is optional) — always shown
    return horizon === null || g.due_date <= horizon
  }

  const isPoolGoal = g => !!g._owner && g._owner.startsWith('_')
  const tabGoals = goals.filter(g => isPoolGoal(g) === (tab === 'pool'))
  const allTags = [...new Set(tabGoals.flatMap(g => g.tags || []))].sort((a, b) => a.localeCompare(b))

  const filtered = tabGoals
    .filter(inWindow)
    .filter(g => (filter === 'pending' ? g.status !== 'done' : filter === 'done' ? g.status === 'done' : true))
    .filter(g => !tagFilter || (g.tags || []).includes(tagFilter))

  // Sub-goals of a goal in the list, every status (done steps show with a
  // quiet tick under an open goal). A goal whose parent isn't in the list
  // floats up to the top level instead of vanishing.
  const tree = useMemo(() => {
    const shownIds = new Set(filtered.map(g => g.id))
    const byParent = {}
    for (const g of tabGoals) {
      if (!g.parent_id) continue
      ;(byParent[g.parent_id] = byParent[g.parent_id] || []).push(g)
    }
    for (const key of Object.keys(byParent)) byParent[key].sort((x, y) => x.title.localeCompare(y.title))
    const hasShownAncestor = g => {
      let p = g.parent_id
      const seen = new Set()
      while (p && !seen.has(p)) {
        if (shownIds.has(p)) return true
        seen.add(p)
        p = tabGoals.find(x => x.id === p)?.parent_id
      }
      return false
    }
    const roots = filtered.filter(g => !hasShownAncestor(g)).sort((x, y) => x.title.localeCompare(y.title))
    return { roots, byParent }
  }, [filtered, tabGoals])

  // The summary: how many goals with a target and a date are on pace.
  const paced = filtered.filter(g => g.status !== 'done' && g.on_pace)
  const onPace = paced.filter(g => g.on_pace === 'on_pace')
  const behind = paced.filter(g => g.on_pace === 'behind_pace')

  function openGoal(goal) {
    setOpenGoalId(goal.id)
    setOpenGoalPool(isPoolGoal(goal))
  }

  const pull = usePullToRefresh(load)
  const statusLabel = STATUS.find(s => s.id === filter)?.label
  const timeLabel = TIMEFRAMES.find(t => t.id === timeframe)?.label

  return (
    <div className="w-full max-w-3xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />
      <div className="flex items-center justify-between gap-3">
        <h1 className="page-title !text-3xl">Goals</h1>
        <button onClick={() => setShowCreate(true)} className="btn-primary min-h-[44px] shrink-0 whitespace-nowrap">
          <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />New
        </button>
      </div>

      {/* Mine / Family, and the one filter menu */}
      <div className="flex items-center justify-between gap-x-3 gap-y-2 flex-wrap">
        {poolAvailable
          ? <Segmented label="Whose goals" options={[{ id: 'me', label: 'Mine' }, { id: 'pool', label: '🏠 Family' }]} value={tab} onChange={setTab} />
          : <span />}
        <button
          type="button"
          onClick={() => setShowMenu(true)}
          aria-haspopup="dialog"
          className="ml-auto inline-flex items-center gap-1.5 min-h-[44px] px-2 text-sm font-medium text-charcoal-600 dark:text-charcoal-300 hover:text-fg min-w-0"
        >
          <span className="truncate">{statusLabel} · {timeLabel}</span>
          <ChevronDown className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      {tagFilter && (
        <button
          onClick={() => setTagFilter(null)}
          aria-label={`Clear tag filter ${tagFilter}`}
          className="pill pill-on max-w-full"
        >
          <span className="truncate">Tag: {tagFilter}</span> <X className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        </button>
      )}

      {loading && goals.length === 0 ? (
        <div className="space-y-2">
          {[1, 2, 3].map(i => <div key={i} className="h-16 card animate-pulse" />)}
        </div>
      ) : tabGoals.length === 0 ? (
        <EmptyState
          icon="🎯"
          title={tab === 'pool' ? 'No family goals yet' : 'No goals yet'}
          description="Set a goal to start tracking your progress."
          ctaLabel="New goal"
          onCta={() => setShowCreate(true)}
        />
      ) : filtered.length === 0 ? (
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
          No goals match this view.{' '}
          <button
            type="button"
            onClick={() => { setFilter('all'); setTimeframe('all'); setTagFilter(null) }}
            className="text-orange-600 dark:text-orange-400 hover:underline"
          >
            Show all goals
          </button>
        </p>
      ) : (
        <>
          {filter !== 'done' && (
            <Summary
              paced={paced.length}
              onPace={onPace.length}
              behind={behind}
              open={filtered.filter(g => g.status !== 'done').length}
              onOpen={openGoal}
            />
          )}
          <ul className="card overflow-hidden">
            {tree.roots.map((goal, i) => (
              <GoalRow
                key={goal.id}
                goal={goal}
                first={i === 0}
                byParent={tree.byParent}
                tasksByGoal={tasksByGoal}
                collapsed={collapsed}
                onToggle={toggle}
                onOpen={openGoal}
                onTagClick={t => setTagFilter(t)}
                today={todayStr}
              />
            ))}
          </ul>
        </>
      )}

      {/* The one menu: status, timeframe, tags, Trash, Help */}
      <Sheet open={showMenu} onClose={() => setShowMenu(false)} title="Which goals">
        <div className="px-3 pt-2 pb-1 min-[900px]:pt-3">
          <p className="section-label px-3 pb-1">Show</p>
          {STATUS.map(s => (
            <SheetRow
              key={s.id}
              icon={<span className="w-5 inline-flex justify-center">{filter === s.id && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label={s.label}
              active={filter === s.id}
              onClick={() => { setFilter(s.id); setShowMenu(false) }}
            />
          ))}
          <p className="section-label px-3 pt-3 pb-1">When</p>
          {TIMEFRAMES.map(t => (
            <SheetRow
              key={t.id}
              icon={<span className="w-5 inline-flex justify-center">{timeframe === t.id && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label={t.label}
              active={timeframe === t.id}
              onClick={() => { setTimeframe(t.id); setShowMenu(false) }}
            />
          ))}
          {allTags.length > 0 && (
            <>
              <p className="section-label px-3 pt-3 pb-1">Tag</p>
              {tagFilter && (
                <SheetRow icon={<X className="w-4 h-4" strokeWidth={1.75} />} label="Any tag" onClick={() => { setTagFilter(null); setShowMenu(false) }} />
              )}
              {allTags.map(t => (
                <SheetRow
                  key={t}
                  icon={tagFilter === t ? <Check className="w-4 h-4" strokeWidth={2} /> : <Tag className="w-4 h-4" strokeWidth={1.75} />}
                  label={t}
                  active={tagFilter === t}
                  onClick={() => { setTagFilter(t); setShowMenu(false) }}
                />
              ))}
            </>
          )}
          <div className="my-2 border-t border-charcoal-200 dark:border-charcoal-800" />
          <SheetRow icon={<Trash2 className="w-4 h-4" strokeWidth={1.75} />} label="Trash" onClick={() => navigate('/trash?module=goals')} />
          <SheetRow icon={<CircleHelp className="w-4 h-4" strokeWidth={1.75} />} label="How to use Goals" onClick={() => navigate('/help#goals')} />
        </div>
      </Sheet>

      {(openGoalId || showCreate) && (
        <GoalModal
          goalId={openGoalId}
          pool={showCreate ? tab === 'pool' : openGoalPool}
          categories={categories}
          onClose={() => { setOpenGoalId(null); setShowCreate(false) }}
          onChanged={load}
          onOpenGoal={id => { setOpenGoalId(id); setOpenGoalPool(false) }}
        />
      )}

    </div>
  )
}

// "4 / 5 goals on pace · The lake trip needs a push" (new idea, 2026-11-30).
// With no goal that has both a target and a date, it says how many are open.
function Summary({ paced, onPace, behind, open, onOpen }) {
  if (!open) return null
  return (
    <section className="card flex items-center gap-4 px-4 sm:px-5 py-4" aria-label="How the goals are going">
      <p className="shrink-0 font-display text-fg leading-none pr-4 border-r border-charcoal-200 dark:border-charcoal-800">
        {paced > 0 ? (
          <>
            <span className="text-4xl font-semibold">{onPace}</span>
            <span className="text-2xl text-charcoal-400 dark:text-charcoal-500"> / {paced}</span>
          </>
        ) : (
          <span className="text-4xl font-semibold">{open}</span>
        )}
      </p>
      <div className="min-w-0">
        <p className="font-semibold">{paced > 0 ? `Goal${paced === 1 ? '' : 's'} on pace` : `Goal${open === 1 ? '' : 's'} in progress`}</p>
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 break-words">
          {paced === 0
            ? 'Give a goal a target and a date to see if it is on pace.'
            : behind.length === 0
              ? 'Everything is on track.'
              : (
                <>
                  <button type="button" onClick={() => onOpen(behind[0])} className="hover:underline text-left">{behind[0].title}</button>
                  {behind.length > 1 ? ` and ${behind.length - 1} more need a push` : ' needs a push'}
                </>
              )}
        </p>
      </div>
    </section>
  )
}

function ProgressBar({ pct, thin = false, muted = false }) {
  const value = Math.max(0, Math.min(100, Number(pct) || 0))
  return (
    <div
      className={`w-full rounded-full bg-charcoal-200/70 dark:bg-charcoal-800 overflow-hidden ${thin ? 'h-1' : 'h-1.5'}`}
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={`h-full rounded-full ${muted ? 'bg-charcoal-400 dark:bg-charcoal-500' : 'bg-charcoal-700 dark:bg-charcoal-300'}`}
        style={{ width: `${value}%` }}
      />
    </div>
  )
}

// "1 of 3 steps done" from the sub-goals and one-off linked tasks.
function steps(goal, byParent, tasksByGoal) {
  const subs = byParent[goal.id] || []
  const tasks = (tasksByGoal[goal.id] || []).filter(t => t.type !== 'recurring')
  const total = subs.length + tasks.length
  const done = subs.filter(g => g.status === 'done').length + tasks.filter(t => t.status === 'done').length
  return { total, done }
}

function amount(goal) {
  const p = goal.progress || {}
  if (p.source !== 'metric' || p.target === null || p.target === undefined) return ''
  return `${num(p.current)} of ${num(p.target)}`
}

// A top-level goal: title and %, a thin bar, one plain line, then its steps.
function GoalRow({ goal, first, byParent, tasksByGoal, collapsed, onToggle, onOpen, onTagClick, today }) {
  const done = goal.status === 'done'
  const pct = goal.progress?.pct ?? 0
  const subs = byParent[goal.id] || []
  const linked = tasksByGoal[goal.id] || []
  const hasKids = subs.length > 0 || linked.length > 0
  const isOpen = hasKids && !collapsed.has(goal.id)
  const { total, done: doneSteps } = steps(goal, byParent, tasksByGoal)

  const meta = []
  const amt = amount(goal)
  if (amt) meta.push({ key: 'a', text: amt })
  if (done) meta.push({ key: 'done', text: 'Done' })
  else if (goal.due_date) {
    meta.push(goal.due_date < today
      ? { key: 'due', text: `Was due ${shortDate(goal.due_date, today)}`, tone: 'text-red-600 dark:text-red-400' }
      : { key: 'due', text: `by ${shortDate(goal.due_date, today)}` })
  }
  if (!done && goal.on_pace === 'on_pace') meta.push({ key: 'pace', text: 'On pace' })
  if (!done && goal.on_pace === 'behind_pace') meta.push({ key: 'pace', text: 'Behind pace', tone: 'text-red-600 dark:text-red-400' })
  if (total > 0) meta.push({ key: 'steps', text: `${doneSteps} of ${total} step${total === 1 ? '' : 's'} done` })
  if (goal.scope === 'family' && goal.owner) meta.push({ key: 'by', text: `Added by ${goal.owner}` })

  return (
    <li className={first ? '' : 'border-t border-charcoal-200 dark:border-charcoal-800'}>
      <div className="flex items-start">
        {hasKids && (
          <button
            type="button"
            onClick={() => onToggle(goal.id)}
            aria-label={isOpen ? `Hide the steps of ${goal.title}` : `Show the steps of ${goal.title}`}
            aria-expanded={isOpen}
            className="shrink-0 w-10 h-12 flex items-center justify-end text-charcoal-400 hover:text-fg"
          >
            {isOpen ? <ChevronDown className="w-4 h-4" strokeWidth={2} /> : <ChevronRight className="w-4 h-4" strokeWidth={2} />}
          </button>
        )}
        <button
          type="button"
          onClick={() => onOpen(goal)}
          className={`flex-1 min-w-0 text-left py-3.5 pr-4 sm:pr-5 hover:bg-charcoal-50/60 dark:hover:bg-charcoal-900/30 transition-colors ${hasKids ? 'pl-1.5' : 'pl-4 sm:pl-5'}`}
        >
          <span className="flex items-baseline justify-between gap-3">
            <span className={`text-[16px] font-medium break-words min-w-0 ${done ? 'text-charcoal-500 dark:text-charcoal-400' : ''}`}>
              {done && <Check className="inline w-4 h-4 mr-1 -mt-0.5" strokeWidth={2.5} aria-hidden="true" />}
              {goal.title}
            </span>
            <span className="shrink-0 font-semibold tabular-nums">{pct}%</span>
          </span>
          <span className="block mt-2"><ProgressBar pct={pct} muted={done} /></span>
          {meta.length > 0 && (
            <span className="block mt-1.5 text-[13px] text-charcoal-500 dark:text-charcoal-400 break-words">
              {meta.map((m, i) => (
                <span key={m.key} className={m.tone}>{i > 0 && <span className="text-charcoal-400"> · </span>}{m.text}</span>
              ))}
            </span>
          )}
        </button>
      </div>
      {(goal.tags || []).length > 0 && (
        <p className={`-mt-2 pb-3 pr-4 text-[13px] text-charcoal-500 dark:text-charcoal-400 ${hasKids ? 'pl-[3.1rem]' : 'pl-4 sm:pl-5'}`}>
          {goal.tags.map(t => (
            <button
              key={t}
              type="button"
              onClick={() => onTagClick(t)}
              className="mr-2 min-h-[32px] hover:text-orange-600 dark:hover:text-orange-400 hover:underline"
              title={`Show goals tagged ${t}`}
            >
              #{t}
            </button>
          ))}
        </p>
      )}
      {isOpen && (
        <ul className="ml-6 sm:ml-8 mr-4 sm:mr-5 mb-2">
          {linked.map(t => <TaskStep key={t.id} task={t} onOpen={() => onOpen(goal)} />)}
          {subs.map(sg => (
            <SubGoalRow
              key={sg.id}
              goal={sg}
              depth={0}
              byParent={byParent}
              tasksByGoal={tasksByGoal}
              onOpen={onOpen}
              today={today}
            />
          ))}
        </ul>
      )}
    </li>
  )
}

// A sub-goal: a lighter one-line row. Done = a quiet tick; not started = no "0%".
function SubGoalRow({ goal, depth, byParent, tasksByGoal, onOpen, today }) {
  const done = goal.status === 'done'
  const pct = goal.progress?.pct ?? 0
  const subs = byParent[goal.id] || []
  const linked = tasksByGoal[goal.id] || []
  const amt = amount(goal)
  const right = done
    ? 'Done'
    : amt || (pct > 0 ? `${pct}%` : goal.due_date ? `by ${shortDate(goal.due_date, today)} · not started` : 'not started')
  const pad = ['', 'pl-4', 'pl-8', 'pl-12'][Math.min(depth, 3)]
  return (
    <>
      <li className={`border-t border-charcoal-200 dark:border-charcoal-800 ${pad}`}>
        <button type="button" onClick={() => onOpen(goal)} className="w-full text-left py-3 min-h-[48px] hover:bg-charcoal-50/60 dark:hover:bg-charcoal-900/30 transition-colors">
          <span className="flex items-baseline justify-between gap-3">
            <span className={`text-[15px] break-words min-w-0 ${done ? 'text-charcoal-500 dark:text-charcoal-400' : ''}`}>
              {done && <Check className="inline w-4 h-4 mr-1.5 -mt-0.5" strokeWidth={2} aria-hidden="true" />}
              {goal.title}
            </span>
            <span className="shrink-0 text-[13px] text-charcoal-500 dark:text-charcoal-400 tabular-nums">{right}</span>
          </span>
          {!done && pct > 0 && <span className="block mt-2"><ProgressBar pct={pct} thin /></span>}
        </button>
      </li>
      {linked.map(t => <TaskStep key={t.id} task={t} depth={depth + 1} onOpen={() => onOpen(goal)} />)}
      {subs.map(sg => (
        <SubGoalRow key={sg.id} goal={sg} depth={depth + 1} byParent={byParent} tasksByGoal={tasksByGoal} onOpen={onOpen} today={today} />
      ))}
    </>
  )
}

// A linked task under its goal — a glance, not a second place to edit it.
// Tapping opens the goal, whose page has the task actions (unlink, counts
// toward progress, and so on).
function TaskStep({ task, depth = 0, onOpen }) {
  const done = task.status === 'done'
  const pad = ['', 'pl-4', 'pl-8', 'pl-12'][Math.min(depth, 3)]
  return (
    <li className={`border-t border-charcoal-200 dark:border-charcoal-800 ${pad}`}>
      <button type="button" onClick={onOpen} className="w-full flex items-center gap-2.5 text-left py-3 min-h-[48px] hover:bg-charcoal-50/60 dark:hover:bg-charcoal-900/30 transition-colors">
        <span
          className={`w-4 h-4 rounded-full shrink-0 flex items-center justify-center ${done ? 'bg-charcoal-400 dark:bg-charcoal-500 text-white dark:text-charcoal-950' : 'border-[1.5px] border-charcoal-300 dark:border-charcoal-600'}`}
          aria-hidden="true"
        >
          {done && <Check className="w-2.5 h-2.5" strokeWidth={3} />}
        </span>
        <span className={`flex-1 min-w-0 text-[15px] break-words ${done ? 'text-charcoal-500 dark:text-charcoal-400 line-through' : ''}`}>{task.title}</span>
        <span className="shrink-0 text-[13px] text-charcoal-500 dark:text-charcoal-400">
          {task.type === 'recurring' ? 'Repeats' : done ? 'Done' : 'Task'}
        </span>
      </button>
    </li>
  )
}
