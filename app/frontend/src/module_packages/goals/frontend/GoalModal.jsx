import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ChevronDown, ChevronRight, Pencil, X } from 'lucide-react'
import { goals as goalsApi } from './api'
import { tags as tagsApi } from '../../../lib/api'
import TaskModal from '../../../components/TaskModal'
import TaskPicker from '../../../components/TaskPicker'
import TagInput from '../../../components/TagInput'
import MetricPicker from './MetricPicker'
import GoalPicker from './GoalPicker'
import RecurrenceLog from '../../../components/RecurrenceLog'
import HistoryCalendar from '../../../components/HistoryCalendar'
import MetricGraph from '../../../components/MetricGraph'
import ConfirmDialog from '../../../components/ConfirmDialog'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import { useAuth } from '../../../lib/auth'
import { FAMILY, PRIVATE, isGuest } from '../../../lib/familyScope'
import ScopeToggle from '../../../components/ScopeToggle'

const METRIC_LOG_LEGEND = [{ colorClass: 'bg-orange-500', label: 'Logged value' }]

function ProgressBar({ pct }) {
  return (
    <div className="h-2 bg-charcoal-200 dark:bg-charcoal-700 rounded-full overflow-hidden">
      <div className="h-full bg-orange-500 rounded-full transition-all duration-500" style={{ width: `${pct}%` }} />
    </div>
  )
}

function emptyForm(parentId, scope) {
  return { title: '', notes: '', category: '', due_date: '', parent_id: parentId || null, metric: null, tags: [], scope }
}

// Nested modals (the "+ Subgoal"/"+ Task" flows and the delete-choice popup)
// render INSIDE this modal's own DOM subtree, but CSS backdrop-filter (used
// by .card, which .modal-card applies) creates a new containing block for
// position:fixed descendants — so without a portal they'd size/clip against
// THIS modal's own box instead of the real viewport. Mirrors the existing
// createPortal precedent in components/assetDisplay.jsx's photo viewer, for
// the exact same reason. AssetModal.jsx's own nested TaskModal had the
// identical latent bug, fixed in the same pass (2026-08-29).
function Portal({ children }) {
  return createPortal(children, document.body)
}

export async function poolTaskApi() {
  const { familyTasks } = await import('../../family/frontend/api')
  return familyTasks
}

/**
 * Goal detail — drill-down modal. Mirrors AssetModal/AssetView's own
 * pattern: subgoals + linked tasks listed together underneath, clicking a
 * subgoal reopens THIS SAME modal on it (via onOpenGoal, handled by the
 * parent Goals.jsx re-setting goalId) rather than nesting DOM.
 *
 * Props: goalId (null = create mode), categories, onClose,
 * onChanged, onOpenGoal(goalId), parentId (create-a-subgoal preset), pool
 */
export default function GoalModal({ goalId, categories, onClose, onChanged, onOpenGoal, parentId, pool = false }) {
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(!!goalId)
  const [editing, setEditing] = useState(!goalId)
  const { user } = useAuth()
  // `pool` = this goal is on the family side; the switch below can move a top goal.
  const startScope = pool ? FAMILY : PRIVATE
  const [form, setForm] = useState(emptyForm(parentId, startScope))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [tagSuggestions, setTagSuggestions] = useState([])

  const [showSubgoalCreate, setShowSubgoalCreate] = useState(false)
  const [showSubgoalLink, setShowSubgoalLink] = useState(false)
  const [linkGoalId, setLinkGoalId] = useState(null)
  const [showTaskCreate, setShowTaskCreate] = useState(false)
  const [showTaskLink, setShowTaskLink] = useState(false)
  const [linkTaskId, setLinkTaskId] = useState(null)
  const [showDelete, setShowDelete] = useState(false)
  const [deleteCascade, setDeleteCascade] = useState(false)
  const [deleteLinkedTasks, setDeleteLinkedTasks] = useState(false)
  const [manualValue, setManualValue] = useState('')
  const [expandedHistory, setExpandedHistory] = useState(new Set())
  const [metricView, setMetricView] = useState('graph')
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const cardRef = useRef(null)
  const deleteCardRef = useRef(null)

  // Item #9, 2026-09-04 UX Polish Batch — warn before discarding unsaved
  // changes. Unlike TaskModal/AssetModal (which get the full record
  // synchronously via props), an existing goal's real form data only lands
  // after load()'s async fetch resolves — so the baseline is (re-)captured
  // inside load() itself below, not at raw mount, or every existing goal
  // would read as "changed" the instant Edit is pressed.
  const [initialFormJson, setInitialFormJson] = useState(() => JSON.stringify(form))
  const hasUnsavedChanges = editing && JSON.stringify(form) !== initialFormJson

  function confirmDiscard(onConfirm) {
    setConfirmState({
      title: 'Discard changes?',
      message: 'You have unsaved changes. Discard them?',
      confirmLabel: 'Discard',
      danger: true,
      onConfirm: () => { setConfirmState(null); onConfirm() },
    })
  }

  function attemptClose() {
    if (hasUnsavedChanges) confirmDiscard(onClose)
    else onClose()
  }

  useEscapeToClose(onClose, {
    hasUnsavedChanges,
    onUnsavedAttempt: () => confirmDiscard(onClose),
  })
  useFocusTrap(cardRef)
  useScrollLock()
  useEscapeToClose(() => setShowDelete(false))
  // showDelete's popup mounts/unmounts inside this same persistent GoalModal
  // instance (see the `{showDelete && (...)}` block below) rather than via a
  // separate component the parent mounts fresh — tying `active` to showDelete
  // forces the trap to re-attach to deleteCardRef.current each time that
  // popup actually opens.
  useFocusTrap(deleteCardRef, showDelete)
  useScrollLock(showDelete)

  function toggleHistory(taskId) {
    setExpandedHistory(prev => {
      const next = new Set(prev)
      if (next.has(taskId)) next.delete(taskId)
      else next.add(taskId)
      return next
    })
  }

  async function load() {
    if (!goalId) return
    setLoading(true)
    try {
      const d = await goalsApi.get(goalId, pool)
      setDetail(d)
      const loaded = {
        title: d.goal.title,
        notes: d.goal.notes || '',
        category: d.goal.category || '',
        due_date: d.goal.due_date || '',
        parent_id: d.goal.parent_id,
        metric: d.goal.metric || null,
        tags: d.goal.tags || [],
        scope: startScope,
      }
      setForm(loaded)
      setInitialFormJson(JSON.stringify(loaded))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [goalId]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    tagsApi.list(pool).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [pool])

  async function save(e) {
    e?.preventDefault()
    if (!form.title.trim()) { setError('Title is required'); return }
    setSaving(true)
    setError('')
    try {
      const payload = {
        title: form.title,
        notes: form.notes || null,
        category: form.category || '',
        due_date: form.due_date || null,
        parent_id: form.parent_id || null,
        metric: form.metric,
        tags: form.tags,
      }
      if (goalId) {
        const moved = form.scope !== startScope
        await goalsApi.update(goalId, moved ? { ...payload, scope: form.scope } : payload)
        if (moved) {
          // The goal, its sub-goals and their tasks changed sides: reopen from the list.
          onChanged()
          onClose()
          return
        }
      } else {
        payload.scope = form.scope
        const created = await goalsApi.create(payload)
        onChanged()
        onOpenGoal(created.id)
        return
      }
      setEditing(false)
      await load()
      onChanged()
    } catch (err) {
      setError(err.message || 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  // Cancel out of the edit form: an existing goal returns to its read view
  // (mirrors TaskModal/AssetModal's own handleCancel); a brand-new goal has
  // no view to return to, but it also has no Cancel button (see the
  // `{detail && ...}` guard around it below), so this only ever needs the
  // "return to view" branch. Item #9: guarded when there are unsaved edits.
  function handleCancelEdit() {
    const proceed = () => setEditing(false)
    if (hasUnsavedChanges) confirmDiscard(proceed)
    else proceed()
  }

  async function toggleDone() {
    await goalsApi.update(goalId, { status: detail.goal.status === 'done' ? 'pending' : 'done', pool })
    await load()
    onChanged()
  }

  async function logManual() {
    const n = Number(manualValue)
    if (manualValue === '' || Number.isNaN(n)) return
    await goalsApi.logMetric(goalId, n, null, pool)
    setManualValue('')
    await load()
    onChanged()
  }

  async function linkExistingTask() {
    if (!linkTaskId) return
    const api = pool ? await poolTaskApi() : (await import('../../tasks/frontend/api')).tasks
    await api.update(linkTaskId, { goal_id: goalId })
    setShowTaskLink(false)
    setLinkTaskId(null)
    await load()
    onChanged()
  }

  async function unlinkTask(taskId) {
    const api = pool ? await poolTaskApi() : (await import('../../tasks/frontend/api')).tasks
    await api.update(taskId, { goal_id: null })
    await load()
    onChanged()
  }

  async function toggleTaskCounts(taskId, current) {
    const api = pool ? await poolTaskApi() : (await import('../../tasks/frontend/api')).tasks
    await api.update(taskId, { counts_toward_goal: !current })
    await load()
    onChanged()
  }

  async function linkExistingGoal() {
    if (!linkGoalId) return
    await goalsApi.update(linkGoalId, { parent_id: goalId, pool })
    setShowSubgoalLink(false)
    setLinkGoalId(null)
    await load()
    onChanged()
  }

  async function doDelete() {
    await goalsApi.remove(goalId, { pool, cascade: deleteCascade, deleteLinkedTasks })
    setShowDelete(false)
    onChanged()
    onClose()
  }

  const goal = detail?.goal
  const progress = detail?.progress
  const hasMetric = !!goal?.metric

  return (
    <Portal>
      <div className="modal-overlay" onClick={attemptClose}>
        <div ref={cardRef} className="modal-card p-5 max-w-lg" onClick={e => e.stopPropagation()}>
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="font-semibold min-w-0 flex-1 truncate">{goalId ? (editing ? 'Edit Goal' : goal?.title) : 'New Goal'}</h2>
            <button onClick={attemptClose} aria-label="Close" className="btn-icon -my-2 -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
          </div>

          {loading ? (
            <p className="text-sm text-charcoal-400">Loading…</p>
          ) : editing ? (
            <form onSubmit={save} className="space-y-3">
              <div>
                <label className="block text-sm font-medium mb-1">Title</label>
                <input className="input w-full" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} autoFocus />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Category</label>
                <select className="input w-full" value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
                  <option value="">—</option>
                  {categories.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Due date (optional)</label>
                <input type="date" className="input w-full" value={form.due_date} onChange={e => setForm({ ...form, due_date: e.target.value })} />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Tags</label>
                <TagInput value={form.tags} onChange={t => setForm({ ...form, tags: t })} suggestions={tagSuggestions} placeholder="Add a tag…" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Notes</label>
                <textarea className="input w-full" rows={3} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} />
              </div>
              {/* Mine or Family: a top goal only; its sub-goals and tasks move with it. */}
              {!form.parent_id && (() => {
                const owner = detail?.goal?.created_by
                let lockedTo, lockedHint
                if (isGuest(user)) {
                  lockedTo = goalId ? startScope : PRIVATE
                  lockedHint = "Guests can't add family items."
                } else if (goalId && startScope === FAMILY && owner && owner !== user?.name) {
                  lockedTo = FAMILY
                  lockedHint = `Only ${owner} can make this private again.`
                }
                return (
                  <div>
                    <ScopeToggle value={form.scope} onChange={scope => setForm({ ...form, scope })} lockedTo={lockedTo} lockedHint={lockedHint} />
                    {goalId && form.scope !== startScope && (
                      <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-1">Its sub-goals and their tasks move too.</p>
                    )}
                  </div>
                )
              })()}
              <MetricPicker value={form.metric} onChange={m => setForm({ ...form, metric: m })} />
              {error && <p className="text-sm text-red-500">{error}</p>}
              <div className="flex justify-end gap-2 pt-2">
                {detail && <button type="button" className="btn-ghost" onClick={handleCancelEdit}>Cancel</button>}
                <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center gap-2 flex-wrap">
                {goal.category && <span className="badge bg-charcoal-100 dark:bg-charcoal-700 text-charcoal-600 dark:text-charcoal-300">{goal.category}</span>}
                {goal.due_date && <span className="text-xs text-charcoal-500 dark:text-charcoal-400">Target: {goal.due_date}</span>}
              </div>

              {goal.tags?.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {goal.tags.map(t => (
                    <span key={t} className="inline-flex items-center bg-orange-500/10 text-orange-600 dark:text-orange-400 text-xs px-2 py-0.5 rounded-full">
                      {t}
                    </span>
                  ))}
                </div>
              )}

              {/* Progress */}
              <div className="bg-charcoal-50 dark:bg-charcoal-950 border border-charcoal-200 dark:border-charcoal-800 rounded-lg p-3">
                <div className="flex items-center justify-between text-sm mb-2">
                  <span className="font-medium capitalize">{progress.source === 'metric' ? 'Metric progress' : progress.source === 'rollup' ? 'Combined progress' : 'Progress'}</span>
                  <span className="text-orange-600 dark:text-orange-400 font-semibold tabular-nums">{progress.pct}%</span>
                </div>
                <ProgressBar pct={progress.pct} />
                {detail.on_pace && (
                  <p className={`text-xs mt-2 font-medium ${detail.on_pace === 'on_pace' ? 'text-green-600' : 'text-amber-600'}`}>
                    {detail.on_pace === 'on_pace' ? '✓ On pace to hit your target' : '⚠ Behind pace to hit your target'}
                  </p>
                )}
                {goal.metric?.provider === 'manual' && (
                  <>
                    <div className="flex gap-2 mt-3">
                      <input
                        type="text"
                        inputMode="decimal"
                        className="input flex-1 !py-1 text-sm"
                        placeholder="Log a new value…"
                        value={manualValue}
                        onChange={e => setManualValue(e.target.value)}
                      />
                      <button className="btn-secondary shrink-0 px-3 py-1" onClick={logManual}>Log</button>
                    </div>
                    <div className="mt-3">
                      <div className="flex justify-center mb-2">
                        <div className="inline-flex bg-charcoal-100 dark:bg-charcoal-700 rounded-full p-0.5 text-[11px]">
                          {['graph', 'calendar'].map(v => (
                            <button
                              key={v}
                              type="button"
                              onClick={() => setMetricView(v)}
                              className={`px-2.5 py-0.5 rounded-full font-medium capitalize transition-colors ${
                                metricView === v
                                  ? 'bg-white dark:bg-charcoal-600 text-fg shadow-sm'
                                  : 'text-charcoal-500 dark:text-charcoal-400'
                              }`}
                            >
                              {v}
                            </button>
                          ))}
                        </div>
                      </div>
                      {metricView === 'graph' ? (
                        <MetricGraph
                          entries={goal.metric.history || []}
                          target={goal.metric.config?.target_value}
                        />
                      ) : (
                        <HistoryCalendar
                          entriesByDate={Object.fromEntries(
                            (goal.metric.history || []).map(e => [
                              e.date,
                              { colorClass: 'bg-orange-500', label: String(e.value) },
                            ])
                          )}
                          legend={METRIC_LOG_LEGEND}
                        />
                      )}
                    </div>
                  </>
                )}
                {!hasMetric && (
                  <label className="flex items-center gap-2 text-sm mt-3 cursor-pointer">
                    <input type="checkbox" checked={goal.status === 'done'} onChange={toggleDone} />
                    Mark done manually
                  </label>
                )}
              </div>

              {goal.notes && <p className="text-sm text-charcoal-600 dark:text-charcoal-300">{goal.notes}</p>}

              {/* Subgoals */}
              <div>
                <div className="flex items-center justify-between gap-2 flex-wrap mb-2">
                  <h3 className="section-label">
                    Subgoals ({detail.subgoals.length})
                  </h3>
                  <div className="flex gap-2">
                    <button className="pill" onClick={() => setShowSubgoalLink(true)}>Link existing</button>
                    <button className="pill" onClick={() => setShowSubgoalCreate(true)}>+ Subgoal</button>
                  </div>
                </div>
                {detail.subgoals.length === 0 ? (
                  <p className="text-xs text-charcoal-400">No subgoals.</p>
                ) : (
                  <div className="space-y-1.5">
                    {detail.subgoals.map(sg => (
                      <button key={sg.id} onClick={() => onOpenGoal(sg.id)} className="w-full text-left text-sm flex items-center justify-between p-2 rounded-lg border border-charcoal-200 dark:border-charcoal-800 hover:border-orange-400">
                        <span className={`min-w-0 break-words ${sg.status === 'done' ? 'line-through text-charcoal-400' : ''}`}>{sg.title}</span>
                        <ChevronRight className="w-4 h-4 text-charcoal-400 shrink-0 ml-2" strokeWidth={1.75} aria-hidden="true" />
                      </button>
                    ))}
                  </div>
                )}
                {showSubgoalLink && (
                  <div className="flex gap-2 items-end mt-2">
                    <div className="flex-1 min-w-0"><GoalPicker label="Pick a goal to move under this one" value={linkGoalId} onChange={setLinkGoalId} excludeId={goalId} pool={pool} /></div>
                    <button className="btn-secondary shrink-0 px-3" onClick={linkExistingGoal}>Link</button>
                    <button className="btn-ghost shrink-0 px-2" onClick={() => { setShowSubgoalLink(false); setLinkGoalId(null) }} aria-label="Cancel"><X className="w-4 h-4" strokeWidth={1.75} /></button>
                  </div>
                )}
              </div>

              {/* Linked tasks */}
              <div>
                <div className="flex items-center justify-between gap-2 flex-wrap mb-2">
                  <h3 className="section-label">
                    Linked tasks ({detail.linked_tasks.length})
                  </h3>
                  <div className="flex gap-2">
                    <button className="pill" onClick={() => setShowTaskLink(true)}>Link existing</button>
                    <button className="pill" onClick={() => setShowTaskCreate(true)}>+ Task</button>
                  </div>
                </div>
                {detail.linked_tasks.length === 0 ? (
                  <p className="text-xs text-charcoal-400">No linked tasks.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {detail.linked_tasks.map(t => (
                      <li key={t.id} className="text-sm p-2 rounded-lg border border-charcoal-200 dark:border-charcoal-800">
                        <div className="flex items-center justify-between">
                          <span className={`min-w-0 break-words ${t.status === 'done' ? 'line-through text-charcoal-400' : ''}`}>
                            {t.title}{t.type === 'recurring' && <span className="text-xs text-charcoal-400 ml-1">(recurring — {t.recurring_rate ?? 0}% / 30d)</span>}
                          </span>
                          <button onClick={() => unlinkTask(t.id)} className="text-xs text-charcoal-400 hover:text-red-500 shrink-0 ml-2">Unlink</button>
                        </div>
                        {t.type === 'recurring' && (
                          <>
                            <label className="flex items-center gap-1.5 mt-1 text-xs text-charcoal-400">
                              <input
                                type="checkbox"
                                checked={t.counts_toward_goal !== false}
                                onChange={() => toggleTaskCounts(t.id, t.counts_toward_goal !== false)}
                              />
                              Counts toward this goal&apos;s progress
                            </label>
                            <button
                              type="button"
                              onClick={() => toggleHistory(t.id)}
                              className="inline-flex items-center gap-0.5 text-[11px] text-orange-600 dark:text-orange-400 hover:underline mt-1"
                            >
                              {expandedHistory.has(t.id)
                                ? <><ChevronDown className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />Hide history</>
                                : <><ChevronRight className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />Show history</>}
                            </button>
                            {expandedHistory.has(t.id) && (
                              <div className="mt-2">
                                <RecurrenceLog completionLog={t.completion_log || []} />
                              </div>
                            )}
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {showTaskLink && (
                <TaskLinkPicker pool={pool} value={linkTaskId} onChange={setLinkTaskId} onLink={linkExistingTask} onCancel={() => { setShowTaskLink(false); setLinkTaskId(null) }} />
              )}

              <div className="flex justify-between gap-2 pt-3 border-t border-charcoal-200 dark:border-charcoal-800">
                <button onClick={() => setShowDelete(true)} className="btn-ghost text-red-500 dark:text-red-400 hover:text-red-600 dark:hover:text-red-300 hover:bg-red-50 dark:hover:bg-red-900/20">Delete</button>
                <button onClick={() => setEditing(true)} className="btn-primary"><Pencil className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />Edit</button>
              </div>
            </div>
          )}

          {showSubgoalCreate && (
            <GoalModal
              goalId={null}
              parentId={goalId}
              pool={pool}
              categories={categories}
              onClose={() => setShowSubgoalCreate(false)}
              onChanged={() => { onChanged(); load() }}
              onOpenGoal={id => { setShowSubgoalCreate(false); onOpenGoal(id) }}
            />
          )}

          {showTaskCreate && (
            <PoolAwareTaskCreateModal
              pool={pool}
              goalId={goalId}
              categories={categories}
              onClose={() => setShowTaskCreate(false)}
              onSave={() => { setShowTaskCreate(false); load(); onChanged() }}
            />
          )}

          {showDelete && (
            <Portal>
              <div className="modal-overlay">
                <div ref={deleteCardRef} className="modal-card p-5 max-w-sm space-y-3">
                  <h2 className="font-semibold">Delete Goal?</h2>
                  {detail.subgoals.length > 0 && (
                    <label className="flex items-start gap-2 text-sm">
                      <input type="checkbox" checked={deleteCascade} onChange={e => setDeleteCascade(e.target.checked)} className="mt-0.5" />
                      <span>Also delete its {detail.subgoals.length} subgoal{detail.subgoals.length === 1 ? '' : 's'} (otherwise they move up a level)</span>
                    </label>
                  )}
                  {detail.linked_tasks.length > 0 && (
                    <label className="flex items-start gap-2 text-sm">
                      <input type="checkbox" checked={deleteLinkedTasks} onChange={e => setDeleteLinkedTasks(e.target.checked)} className="mt-0.5" />
                      <span>Also delete its {detail.linked_tasks.length} linked task{detail.linked_tasks.length === 1 ? '' : 's'} (otherwise they&apos;re just unlinked)</span>
                    </label>
                  )}
                  <div className="flex gap-2 pt-2">
                    <button onClick={() => setShowDelete(false)} className="btn-ghost flex-1">Cancel</button>
                    <button onClick={doDelete} className="flex-1 inline-flex items-center justify-center gap-1.5 bg-red-600 hover:bg-red-700 text-white text-sm font-medium px-4 py-2 rounded-[calc(var(--card-radius)*0.75)] transition-colors">Delete</button>
                  </div>
                </div>
              </div>
            </Portal>
          )}

          {confirmState && (
            <Portal>
              <ConfirmDialog
                title={confirmState.title}
                message={confirmState.message}
                danger={confirmState.danger}
                confirmLabel={confirmState.confirmLabel}
                onConfirm={confirmState.onConfirm}
                onCancel={() => setConfirmState(null)}
              />
            </Portal>
          )}
        </div>
      </div>
    </Portal>
  )
}

// Resolves the correct task-picker source (personal vs. pool) before
// rendering — TaskPicker's listFn needs a real function reference up front,
// not a promise, so this small wrapper awaits the dynamic import once.
function TaskLinkPicker({ pool, value, onChange, onLink, onCancel }) {
  const [listFn, setListFn] = useState(null)

  useEffect(() => {
    if (pool) {
      poolTaskApi().then(api => setListFn(() => api.list))
    } else {
      import('../../tasks/frontend/api').then(({ tasks }) => setListFn(() => tasks.list))
    }
  }, [pool])

  return (
    <div className="flex gap-2 items-end">
      <div className="flex-1 min-w-0">
        {listFn && <TaskPicker label="Pick a task" value={value} onChange={onChange} listFn={listFn} />}
      </div>
      <button className="btn-secondary shrink-0 px-3" onClick={onLink}>Link</button>
      <button className="btn-ghost shrink-0 px-2" onClick={onCancel} aria-label="Cancel"><X className="w-4 h-4" strokeWidth={1.75} /></button>
    </div>
  )
}

// Same "resolve the async pool client before rendering" need as
// TaskLinkPicker above, applied to TaskModal's saveApi prop instead of
// TaskPicker's listFn.
function PoolAwareTaskCreateModal({ pool, goalId, categories, onClose, onSave }) {
  const [saveApi, setSaveApi] = useState(undefined)
  const [ready, setReady] = useState(!pool)

  useEffect(() => {
    if (!pool) return
    poolTaskApi().then(api => { setSaveApi(() => api); setReady(true) })
  }, [pool])

  if (!ready) return null
  return (
    <Portal>
      <TaskModal
        defaultGoalId={goalId}
        categories={categories}
        saveApi={saveApi}
        onClose={onClose}
        onSave={onSave}
      />
    </Portal>
  )
}
