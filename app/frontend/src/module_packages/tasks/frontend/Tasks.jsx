import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowUpDown, Check, ChevronDown, CircleHelp, ListChecks, Plus, SlidersHorizontal, Tag, Trash2, X, Flame } from 'lucide-react'
import EmptyState from '../../../components/EmptyState'
import ConfirmDialog from '../../../components/ConfirmDialog'
import SelectCheckbox from '../../../components/SelectCheckbox'
import BulkActionBar from '../../../components/BulkActionBar'
import useBulkSelect from '../../../lib/useBulkSelect'
import useTickHold from '../../../lib/useTickHold'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import { useToast } from '../../../lib/toast'
import { tasks as tasksApi } from './api'
import { priorities as prioritiesApi, auth as authApi } from '../../../lib/api'
import { canCompleteItem, canEditItem, isFamily } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import { describeRecurrence } from '../../../components/RecurrencePicker'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import TickCircle from '../../../components/plan/TickCircle'
import RollingNumber from '../../../components/RollingNumber'
import SwipeRow from '../../../components/plan/SwipeRow'
import { dayWord, fmtTime, isoDate, weekStartMonday } from '../../../components/plan/planDates'
import { scoreTask } from '../../../lib/constants'

// Tasks, Reminders style (UI redesign 2026-11-30, from the approved mockup):
// rows grouped Overdue / Today / Upcoming / No date with a round tick and one
// meta line; finished tasks fold into "N done this week". Everything the old
// toolbar did (show filter, sort, tag filter, select, reorder today, trash,
// help) lives in one View menu. Swipe a row sideways on a phone to finish it.

const FILTERS = [
  { id: 'pending', label: 'Open' },
  { id: 'all', label: 'All' },
  { id: 'done', label: 'Done' },
  { id: 'overdue', label: 'Overdue' },
]
const SORT_MODES = [
  { id: 'date', label: 'By date' },
  { id: 'priority', label: 'By priority' },
  { id: 'alpha', label: 'A–Z' },
]

const GROUPS = [
  { id: 'overdue', label: 'Overdue', tone: '!text-red-600 dark:!text-red-400' },
  { id: 'today', label: 'Today' },
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'nodate', label: 'No date' },
  { id: 'done', label: 'Done' },
]

function groupOf(task, today) {
  if (task.status === 'done') return 'done'
  if (!task.due_date) return 'nodate'
  if (task.due_date < today) return 'overdue'
  if (task.due_date === today) return 'today'
  return 'upcoming'
}

export default function Tasks() {
  const { user, updateUserField } = useAuth()
  const navigate = useNavigate()
  const [taskList, setTaskList] = useState([])
  const { held, hold } = useTickHold()
  const [history, setHistory] = useState([])
  const [priorityOrder, setPriorityOrder] = useState([])
  // 2026-09-04 UX Polish Batch item #22 — server-side, per-account (syncs
  // across devices).
  const [filter, setFilter] = useState(() => user?.tasksFilter || 'pending')
  const [tagFilter, setTagFilter] = useState(null)
  const [sortMode, setSortMode] = useState(() => user?.tasksSortMode || 'date')
  const [editTask, setEditTask] = useState(null)
  const [showModal, setShowModal] = useState(false)
  const [showReorder, setShowReorder] = useState(false)
  const [showView, setShowView] = useState(false)
  const [showDone, setShowDone] = useState(false)
  const reorderCardRef = useRef(null)
  // Found 2026-09-05 while systematically checking every popup in the app —
  // this reorder modal had none of the standard modal protections.
  useEscapeToClose(() => setShowReorder(false))
  useFocusTrap(reorderCardRef, showReorder)
  useScrollLock(showReorder)
  const [tempOrder, setTempOrder] = useState([])
  const [dragIdx, setDragIdx] = useState(null)
  const [loading, setLoading] = useState(true)
  const loadGeneration = useRef(0)
  const [searchParams, setSearchParams] = useSearchParams()
  const toast = useToast()
  const bulkSelect = useBulkSelect()
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false)
  const [bulkDeleting, setBulkDeleting] = useState(false)

  async function handleBulkDelete() {
    setConfirmBulkDelete(false)
    setBulkDeleting(true)
    try {
      const result = await tasksApi.bulkDelete([...bulkSelect.selected])
      if (result.failed?.length) {
        toast.error(`${result.deleted.length} deleted, ${result.failed.length} couldn't be deleted.`)
      } else {
        toast.success(`${result.deleted.length} task${result.deleted.length === 1 ? '' : 's'} deleted`)
      }
      bulkSelect.stop()
      load()
    } catch (err) {
      toast.error(err.message || 'Bulk delete failed.')
    } finally {
      setBulkDeleting(false)
    }
  }

  // Deep link (?task=<id>) — dashboard nav-button and Today clicks land here.
  useEffect(() => {
    const target = searchParams.get('task')
    if (!target || loading) return
    const found = taskList.find(t => t.id === target)
    if (found) { setEditTask(found); setShowModal(true) }
    searchParams.delete('task')
    setSearchParams(searchParams, { replace: true })
  }, [loading, taskList, searchParams, setSearchParams])

  // Item #3, 2026-09-04 UX Polish Batch — command palette "create" mode.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    setEditTask(null)
    setShowModal(true)
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  async function load() {
    // `loadGeneration` makes only the most-recently-STARTED call's response
    // ever apply (an older, slower response must never overwrite a newer one).
    const myGeneration = ++loadGeneration.current
    setLoading(true)
    const [all, prio, hist] = await Promise.allSettled([
      tasksApi.list('all'),
      prioritiesApi.get(),
      tasksApi.history(200),
    ])
    if (loadGeneration.current !== myGeneration) return
    if (all.status === 'fulfilled') setTaskList(all.value)
    if (prio.status === 'fulfilled') {
      setPriorityOrder(prio.value.order || [])
      setTempOrder(prio.value.order || [])
    }
    if (hist.status === 'fulfilled' && Array.isArray(hist.value)) setHistory(hist.value)
    setLoading(false)
  }

  // Reload when the user changes only; `load` is redefined every
  // render and isn't memoized, so including it would refetch on every render.
  useEffect(() => { load() }, [user?.name])

  async function toggleDone(task) {
    const newStatus = task.status === 'done' ? 'pending' : 'done'
    // Optimistic: the tick shows at once, the row stays in its group until the
    // check was seen; the reload after that settles the truth.
    const seen = newStatus === 'done' ? hold(task.id, groupOf(task, isoDate())) : null
    setTaskList(list => list.map(t => (t.id === task.id ? { ...t, status: newStatus, completed_at: newStatus === 'done' ? new Date().toISOString() : null } : t)))
    try {
      await tasksApi.update(task.id, { status: newStatus })
    } catch (err) {
      toast.error(err.message || 'Could not update the task.')
    }
    await seen
    load()
  }

  async function saveOverride() {
    try {
      await prioritiesApi.saveOverride(tempOrder)
    } catch { /* non-fatal — order is still applied locally */ }
    setPriorityOrder(tempOrder)
    setShowReorder(false)
  }

  // Drag for reorder modal (desktop)
  function onDragStart(i) { setDragIdx(i) }
  function onDragOver(e, i) {
    e.preventDefault()
    if (dragIdx === null || dragIdx === i) return
    const next = [...tempOrder]
    const [m] = next.splice(dragIdx, 1)
    next.splice(i, 0, m)
    setTempOrder(next)
    setDragIdx(i)
  }
  function onDragEnd() { setDragIdx(null) }

  function moveItem(from, to) {
    const next = [...tempOrder]
    const [m] = next.splice(from, 1)
    next.splice(to, 0, m)
    setTempOrder(next)
  }

  function changeSortMode(mode) {
    setSortMode(mode)
    authApi.updateMe({ tasks_sort_mode: mode }).then(() => updateUserField('tasksSortMode', mode)).catch(() => {})
  }

  function changeFilter(f) {
    setFilter(f)
    authApi.updateMe({ tasks_filter: f }).then(() => updateUserField('tasksFilter', f)).catch(() => {})
  }

  function openNew() { setEditTask(null); setShowModal(true) }

  const todayStr = isoDate()

  // "My tasks" = everything private, plus the family tasks that are mine to
  // do: assigned to me, or added by me and not handed to anyone yet. The rest
  // of the family's tasks are on the Family page.
  const allTasks = taskList.filter(t =>
    !isFamily(t) || t.assigned_to === user?.name || (t.owner === user?.name && !t.assigned_to)
  )
  const allTags = [...new Set(allTasks.flatMap(t => t.tags || []))].sort((a, b) => a.localeCompare(b))

  const filtered = allTasks
    .filter(t =>
      filter === 'all'     ? true :
      filter === 'pending' ? (t.status === 'pending' || held.has(t.id)) :
      filter === 'done'    ? t.status === 'done' :
      filter === 'overdue' ? ((t.status === 'pending' || held.has(t.id)) && t.due_date && t.due_date < todayStr) : true
    )
    .filter(t => !tagFilter || (t.tags || []).includes(tagFilter))

  // Inside each group the sort mode picks the order. 'priority' mirrors the
  // backend's own score_task() formula (lib/constants.js), 'date' goes by due
  // date and time, 'alpha' by title.
  function compare(a, b) {
    if (sortMode === 'date') {
      const ad = a.due_date ? `${a.due_date} ${a.due_time || '99:99'}` : null
      const bd = b.due_date ? `${b.due_date} ${b.due_time || '99:99'}` : null
      if (ad && bd && ad !== bd) return ad < bd ? -1 : 1
      if (ad && !bd) return -1
      if (bd && !ad) return 1
      return (a.title || '').localeCompare(b.title || '')
    }
    if (sortMode === 'alpha') return (a.title || '').localeCompare(b.title || '')
    return scoreTask(b, priorityOrder, todayStr) - scoreTask(a, priorityOrder, todayStr)
  }

  const groups = {}
  for (const t of filtered) (groups[held.get(t.id) || groupOf(t, todayStr)] ||= []).push(t)
  for (const g of Object.values(groups)) g.sort(compare)

  // "N done this week": finished this week, from the open list (done today,
  // not archived yet), the archive, and each repeating task's own log.
  const weekStart = weekStartMonday(todayStr)
  const inWeek = iso => !!iso && iso.slice(0, 10) >= weekStart
  const doneListed = allTasks.filter(t => t.status === 'done' && t.type !== 'recurring' && inWeek(t.completed_at))
  const listedIds = new Set(allTasks.map(t => t.id))
  const doneArchived = history.filter(t => inWeek(t.completed_at) && !listedIds.has(t.id))
  const repeatDone = allTasks.reduce((n, t) => n + (t.type === 'recurring'
    ? (t.completion_log || []).filter(e => e.date >= weekStart && e.status !== 'missed').length
    : 0), 0)
  const doneThisWeek = doneListed.length + doneArchived.length + repeatDone
  const showFoldedDone = filter === 'pending' && !tagFilter

  const filterLabel = FILTERS.find(f => f.id === filter)?.label || 'Open'
  const sortLabel = SORT_MODES.find(s => s.id === sortMode)?.label || ''
  const hasAny = filtered.length > 0

  const pull = usePullToRefresh(load)

  function rowProps(task) {
    return {
      task,
      user,
      today: todayStr,
      onDone: () => toggleDone(task),
      onOpen: () => { setEditTask(task); setShowModal(true) },
      onTagClick: t => setTagFilter(t),
      selectable: canEditItem(user, task),
      selectActive: bulkSelect.active,
      selected: bulkSelect.isSelected(task),
      onToggleSelect: () => bulkSelect.toggle(task),
    }
  }

  return (
    <div className="w-full max-w-3xl mx-auto space-y-5 overflow-x-hidden">
      <PullToRefreshIndicator {...pull} />
      {/* Header: title, one View menu, one New */}
      <div className="flex items-center justify-between gap-x-3 gap-y-2 flex-wrap">
        <h1 className="page-title !text-3xl">Tasks</h1>
        <div className="flex items-center gap-2 min-w-0 ml-auto">
          <button
            type="button"
            onClick={() => setShowView(true)}
            aria-haspopup="dialog"
            className="inline-flex items-center gap-2 min-h-[44px] max-w-full rounded-full border border-charcoal-300 dark:border-charcoal-700 px-4 text-sm font-medium hover:bg-charcoal-100 dark:hover:bg-charcoal-800 transition-colors min-w-0"
          >
            <SlidersHorizontal className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span className="truncate">{filterLabel} · {sortLabel}</span>
            <ChevronDown className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          </button>
          <button onClick={openNew} className="btn-primary min-h-[44px] whitespace-nowrap shrink-0">
            <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />New
          </button>
        </div>
      </div>

      <BulkActionBar
        count={bulkSelect.count}
        onCancel={bulkSelect.stop}
        actions={[
          { label: 'Delete', variant: 'danger', busy: bulkDeleting, onClick: () => setConfirmBulkDelete(true) },
        ]}
      />

      {(bulkSelect.active && bulkSelect.count === 0) && (
        <div className="callout flex items-center justify-between gap-3 py-2.5">
          <span className="text-sm">Tick the tasks to select.</span>
          <button type="button" onClick={bulkSelect.stop} className="btn-ghost btn-sm min-h-[36px]">Done</button>
        </div>
      )}

      {tagFilter && (
        <button
          onClick={() => setTagFilter(null)}
          aria-label={`Clear tag filter ${tagFilter}`}
          className="pill pill-on max-w-full"
        >
          <span className="truncate">Tag: {tagFilter}</span> <X className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        </button>
      )}

      {loading && taskList.length === 0 ? (
        <div className="space-y-3">
          {[1, 2, 3].map(i => <div key={i} className="h-16 card animate-pulse" />)}
        </div>
      ) : allTasks.length === 0 && doneThisWeek === 0 ? (
        <EmptyState
          icon="✓"
          title="No tasks yet"
          description="Add your first task to get started."
          ctaLabel="New task"
          onCta={openNew}
        />
      ) : (
        <div className="space-y-6">
          {!hasAny && (
            <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
              {filter === 'pending' ? 'All done. Nothing open.' : `No ${filterLabel.toLowerCase()} tasks${tagFilter ? ' with this tag' : ''}.`}{' '}
              <button type="button" onClick={openNew} className="text-orange-600 dark:text-orange-400 hover:underline">Add a task</button>
            </p>
          )}
          {GROUPS.filter(g => groups[g.id]?.length).map(g => (
            <section key={g.id} aria-label={g.label}>
              <h2 className="flex items-baseline gap-2 mb-2 px-1">
                <span className={`section-label ${g.tone || ''}`}>{g.label}</span>
                <span className="text-sm text-charcoal-400 dark:text-charcoal-500 tabular-nums">{groups[g.id].length}</span>
              </h2>
              <ul className="card overflow-hidden">
                {groups[g.id].map((task, i) => (
                  <TaskRow key={task.id} first={i === 0} group={g.id} {...rowProps(task)} />
                ))}
              </ul>
            </section>
          ))}

          {showFoldedDone && doneThisWeek > 0 && (
            <section aria-label="Done this week">
              <div className="flex items-center justify-between gap-3 px-1">
                <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
                  <Check className="inline w-4 h-4 -mt-0.5 mr-1" strokeWidth={2} aria-hidden="true" />
                  <RollingNumber value={doneThisWeek} /> done this week
                </p>
                <button
                  type="button"
                  onClick={() => setShowDone(s => !s)}
                  aria-expanded={showDone}
                  className="min-h-[44px] px-2 text-sm font-medium text-orange-600 dark:text-orange-400 hover:underline"
                >
                  {showDone ? 'Hide' : 'Show'}
                </button>
              </div>
              {showDone && (
                <ul className="card overflow-hidden mt-1">
                  {allTasks.filter(t => t.status === 'done').map((task, i) => (
                    <TaskRow key={task.id} first={i === 0} group="done" {...rowProps(task)} />
                  ))}
                  {doneArchived.map((task, i) => (
                    <ArchivedRow key={`h-${task.id}-${task.completed_at}`} task={task} first={i === 0 && !allTasks.some(t => t.status === 'done')} today={todayStr} />
                  ))}
                </ul>
              )}
            </section>
          )}
        </div>
      )}

      {/* The View menu: what shows, the order, tags, and the page's other tools */}
      <Sheet open={showView} onClose={() => setShowView(false)} title="View">
        <div className="px-3 pt-2 pb-1 min-[900px]:pt-3">
          <p className="section-label px-3 pb-1">Show</p>
          {FILTERS.map(f => (
            <SheetRow
              key={f.id}
              icon={<span className="w-5 inline-flex justify-center">{filter === f.id && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label={f.id === 'pending' ? 'Open tasks' : f.id === 'all' ? 'All tasks' : f.id === 'done' ? 'Done tasks' : 'Overdue tasks'}
              active={filter === f.id}
              onClick={() => { changeFilter(f.id); setShowView(false) }}
            />
          ))}
          <p className="section-label px-3 pt-3 pb-1">Order</p>
          {SORT_MODES.map(s => (
            <SheetRow
              key={s.id}
              icon={<span className="w-5 inline-flex justify-center">{sortMode === s.id && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label={s.label}
              active={sortMode === s.id}
              onClick={() => { changeSortMode(s.id); setShowView(false) }}
            />
          ))}
          {allTags.length > 0 && (
            <>
              <p className="section-label px-3 pt-3 pb-1">Tag</p>
              {tagFilter && (
                <SheetRow icon={<X className="w-4 h-4" strokeWidth={1.75} />} label="Any tag" onClick={() => { setTagFilter(null); setShowView(false) }} />
              )}
              {allTags.map(t => (
                <SheetRow
                  key={t}
                  icon={tagFilter === t ? <Check className="w-4 h-4" strokeWidth={2} /> : <Tag className="w-4 h-4" strokeWidth={1.75} />}
                  label={t}
                  active={tagFilter === t}
                  onClick={() => { setTagFilter(t); setShowView(false) }}
                />
              ))}
            </>
          )}
          <div className="my-2 border-t border-charcoal-200 dark:border-charcoal-800" />
          <SheetRow
            icon={<ListChecks className="w-4 h-4" strokeWidth={1.75} />}
            label={bulkSelect.active ? 'Stop selecting' : 'Select tasks'}
            hint="Delete several at once"
            onClick={() => { bulkSelect.active ? bulkSelect.stop() : bulkSelect.setActive(true); setShowView(false) }}
          />
          <SheetRow
            icon={<ArrowUpDown className="w-4 h-4" strokeWidth={1.75} />}
            label="Reorder today's priorities"
            hint="Category order for today only"
            onClick={() => { setShowView(false); setShowReorder(true) }}
          />
          <SheetRow icon={<Trash2 className="w-4 h-4" strokeWidth={1.75} />} label="Trash" onClick={() => navigate('/trash?module=tasks')} />
          <SheetRow icon={<CircleHelp className="w-4 h-4" strokeWidth={1.75} />} label="How to use Tasks" onClick={() => navigate('/help#tasks')} />
        </div>
      </Sheet>

      {confirmBulkDelete && (
        <ConfirmDialog
          title="Delete selected tasks?"
          message={`${bulkSelect.count} task${bulkSelect.count === 1 ? '' : 's'} will be moved to Trash.`}
          danger
          confirmLabel="Delete"
          onConfirm={handleBulkDelete}
          onCancel={() => setConfirmBulkDelete(false)}
        />
      )}

      {/* Reorder Today modal */}
      {showReorder && (
        <div className="modal-overlay">
          <div ref={reorderCardRef} className="modal-card p-5 max-w-sm">
            <h3 className="font-semibold mb-1">Reorder today&apos;s priorities</h3>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-4">
              Use the arrows or drag to change order for today only. Resets tomorrow.
            </p>
            <ul className="space-y-2 mb-4">
              {tempOrder.map((cat, i) => (
                <li
                  key={cat}
                  draggable
                  onDragStart={() => onDragStart(i)}
                  onDragOver={e => onDragOver(e, i)}
                  onDragEnd={onDragEnd}
                  className={`flex items-center gap-2 px-3 py-2 rounded-lg border transition-colors ${
                    dragIdx === i
                      ? 'border-orange-500 bg-orange-500/10'
                      : 'border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900'
                  }`}
                >
                  <span className="text-charcoal-400 text-xs w-4 shrink-0">{i + 1}</span>
                  <span className="flex-1 min-w-0 truncate text-sm">{cat}</span>
                  <div className="flex flex-col shrink-0">
                    <button
                      type="button"
                      onClick={() => moveItem(i, i - 1)}
                      disabled={i === 0}
                      aria-label={`Move ${cat} up`}
                      className="text-charcoal-400 hover:text-orange-500 disabled:opacity-20 leading-none px-1 py-0.5 text-xs"
                    >▲</button>
                    <button
                      type="button"
                      onClick={() => moveItem(i, i + 1)}
                      disabled={i === tempOrder.length - 1}
                      aria-label={`Move ${cat} down`}
                      className="text-charcoal-400 hover:text-orange-500 disabled:opacity-20 leading-none px-1 py-0.5 text-xs"
                    >▼</button>
                  </div>
                  <span className="text-charcoal-300 dark:text-charcoal-600 cursor-grab hidden md:block">⠿</span>
                </li>
              ))}
            </ul>
            <div className="flex gap-2">
              <button onClick={() => setShowReorder(false)} className="btn-ghost flex-1">Cancel</button>
              <button onClick={saveOverride} className="btn-primary flex-1">Apply today</button>
            </div>
          </div>
        </div>
      )}

      {showModal && (
        <TaskModal
          task={editTask}
          categories={priorityOrder}
          onClose={() => { setShowModal(false); setEditTask(null) }}
          onSave={() => { setShowModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowModal(false); setEditTask(null); load() }}
        />
      )}

    </div>
  )
}

// One plain meta line: "Thu · High · 🏠 Jordan · Every 3 days · 🔥 6 in a row · tag"
function metaParts(task, today, group, user) {
  const parts = []
  if (task.due_date) {
    const late = task.status === 'pending' && task.due_date < today
    const word = group === 'today' ? '' : dayWord(task.due_date, today)
    const time = task.due_time ? fmtTime(task.due_time) : ''
    const text = [word, time].filter(Boolean).join(' · ')
    if (text) parts.push({ key: 'd', node: text, tone: late ? 'text-red-600 dark:text-red-400' : '' })
  }
  if (task.priority === 'High') parts.push({ key: 'p', node: 'High' })
  if (isFamily(task)) {
    const who = task.assigned_to ? (task.assigned_to === user?.name ? 'you' : task.assigned_to) : 'Family'
    parts.push({ key: 'f', node: <><span aria-label="Family" title="Family">🏠</span> {who}</> })
  }
  if (task.type === 'recurring' && task.recurrence) parts.push({ key: 'r', node: describeRecurrence(task.recurrence) })
  if (task.streak_count > 0) parts.push({ key: 's', node: <><Flame className="inline w-3 h-3 mr-1 align-[-1px] text-orange-500" aria-hidden="true" />{task.streak_count} in a row</> })
  return parts
}

function TaskRow({ task, user, today, group, first, onDone, onOpen, onTagClick, selectable, selectActive, selected, onToggleSelect }) {
  const done = task.status === 'done'
  const canTick = canCompleteItem(user, task)
  const parts = metaParts(task, today, group, user)
  const tags = task.tags || []
  return (
    <li>
      <SwipeRow enabled={canTick && !selectActive} done={done} onSwipe={onDone} onClick={selectActive && selectable ? onToggleSelect : onOpen}>
        <div className="flex items-start gap-3 pl-4 pr-3 cursor-pointer hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors">
          {selectActive && selectable && (
            <SelectCheckbox checked={selected} onChange={onToggleSelect} label={`Select ${task.title}`} className="inline-flex -ml-2 mt-1" />
          )}
          <span className="pt-3 shrink-0">
            <TickCircle done={done} onClick={onDone} disabled={!canTick} label={done ? `Mark "${task.title}" not done` : `Mark "${task.title}" done`} />
          </span>
          <div className={`flex-1 min-w-0 py-3 min-h-[56px] ${first ? '' : 'border-t border-charcoal-200 dark:border-charcoal-800'}`}>
            <p className={`text-[15px] break-words ${done ? 'line-through text-charcoal-400 dark:text-charcoal-500' : ''}`}>{task.title}</p>
            {(parts.length > 0 || tags.length > 0) && (
              <p className="text-[13px] text-charcoal-500 dark:text-charcoal-400 mt-0.5 break-words">
                {parts.map((p, i) => (
                  <span key={p.key} className={p.tone}>{i > 0 && <span className="text-charcoal-400"> · </span>}{p.node}</span>
                ))}
                {tags.map((t, i) => (
                  <span key={t}>
                    {(parts.length > 0 || i > 0) && <span className="text-charcoal-400"> · </span>}
                    <button
                      type="button"
                      onClick={e => { e.stopPropagation(); onTagClick(t) }}
                      className="hover:text-orange-600 dark:hover:text-orange-400 hover:underline"
                      title={`Show tasks tagged ${t}`}
                    >
                      #{t}
                    </button>
                  </span>
                ))}
              </p>
            )}
          </div>
        </div>
      </SwipeRow>
    </li>
  )
}

// A task finished earlier this week and already archived: read only.
function ArchivedRow({ task, first, today }) {
  const when = task.completed_at ? dayWord(task.completed_at.slice(0, 10), today) : ''
  return (
    <li className="flex items-start gap-3 pl-4 pr-3">
      <span className="mt-3.5 w-6 h-6 rounded-full bg-charcoal-200 dark:bg-charcoal-700 text-charcoal-500 dark:text-charcoal-300 flex items-center justify-center shrink-0" aria-hidden="true">
        <Check className="w-3.5 h-3.5" strokeWidth={3} />
      </span>
      <div className={`flex-1 min-w-0 py-3 ${first ? '' : 'border-t border-charcoal-200 dark:border-charcoal-800'}`}>
        <p className="text-[15px] break-words line-through text-charcoal-400 dark:text-charcoal-500">{task.title}</p>
        {when && <p className="text-[13px] text-charcoal-500 dark:text-charcoal-400 mt-0.5">Done {when === 'Today' ? 'today' : when}</p>}
      </div>
    </li>
  )
}
