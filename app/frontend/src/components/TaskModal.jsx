import { useState, useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import { tasks as tasksApi } from '../module_packages/tasks/frontend/api'
import { priorities as prioritiesApi, tags as tagsApi, get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { FAMILY, PRIVATE, canEditItem, canMakePrivate, isGuest } from '../lib/familyScope'
import ScopeToggle from './ScopeToggle'
import TagInput from './TagInput'
import RecurrencePicker, { describeRecurrence } from './RecurrencePicker'
import TaskView from './TaskView'
import ConfirmDialog from './ConfirmDialog'
import useEscapeToClose from '../lib/useEscapeToClose'
import useFocusTrap from '../lib/useFocusTrap'
import useScrollLock from '../lib/useScrollLock'

const PRIORITIES = ['High', 'Medium', 'Low']
const TYPES = ['todo', 'recurring', 'appointment']

// defaultScope: 'private' (default) or 'family' — which side a NEW task starts on.
export default function TaskModal({ task, categories: propCategories, defaultType, saveApi, users, defaultScope, defaultGoalId, defaultTitle, defaultTags, defaultRecurrence, onClose, onSave, onDelete }) {
  const { user } = useAuth()
  const editing = !!task
  // A family task someone else added opens view-only unless you are a Parent
  // (the person it is assigned to can still tick it off from the list).
  const readOnly = editing && !canEditItem(user, task)
  // Read-first: an existing task opens in view mode (more room to show a
  // recurring task's real history — see TaskView), same pattern Assets/Goals
  // already use (AssetModal/AssetView, GoalModal's own `editing` state). A
  // readOnly task always starts (and stays) in view mode simply because
  // TaskView never renders its Edit button when canEdit is false — no
  // separate mode-forcing guard needed.
  const [mode, setMode] = useState(editing ? 'view' : 'edit')
  const [categories, setCategories] = useState(propCategories || [])
  const [form, setForm] = useState({
    title:       task?.title       || defaultTitle || '',
    category:    task?.category    || '',
    priority:    task?.priority    || 'Medium',
    type:        task?.type        || defaultType || 'todo',
    recurrence:  task?.recurrence  || defaultRecurrence || null,
    due_date:    task?.due_date    || '',
    due_time:    task?.due_time    || '',
    notes:       task?.notes       || '',
    assigned_to: task?.assigned_to || '',
    asset_id:    task?.asset_id    || '',
    goal_id:     task?.goal_id     || defaultGoalId || '',
    tags:        task?.tags        || defaultTags || [],
    // A family-side context passes a saveApi that says so (family/frontend/api.js).
    scope:       task?.scope       || defaultScope || saveApi?.scope || PRIVATE,
  })
  const [members, setMembers] = useState(users || [])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [tagSuggestions, setTagSuggestions] = useState([])
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const cardRef = useRef(null)

  // Item #9, 2026-09-04 UX Polish Batch — warn before discarding unsaved
  // changes. Captured once at mount (not on every task/defaultType change)
  // so a real edit always compares against the form's true starting point.
  const [initialFormJson] = useState(() => JSON.stringify(form))
  const hasUnsavedChanges = mode === 'edit' && JSON.stringify(form) !== initialFormJson

  function confirmDiscard(onConfirm) {
    setConfirmState({
      title: 'Discard changes?',
      message: 'You have unsaved changes. Discard them?',
      confirmLabel: 'Discard',
      danger: true,
      onConfirm: () => { setConfirmState(null); onConfirm() },
    })
  }

  // The X button's own close attempt — Escape uses the same guard via
  // useEscapeToClose's onUnsavedAttempt below, Cancel has its own (it may
  // return to view mode instead of a full close, see handleCancel).
  function attemptClose() {
    if (hasUnsavedChanges) confirmDiscard(onClose)
    else onClose()
  }

  // Guarded by mode: in 'view' mode this component renders TaskView instead
  // of its own modal-overlay below (see the early return past the effects),
  // and TaskView.jsx wires its own useEscapeToClose(onClose) — this one only
  // needs to fire while TaskModal's own edit-form overlay is what's showing.
  useEscapeToClose(mode === 'view' ? () => {} : onClose, {
    hasUnsavedChanges,
    onUnsavedAttempt: () => confirmDiscard(onClose),
  })
  // In 'view' mode this component returns <TaskView/> instead of its own
  // modal-card below (TaskView wires its own trap) — tying `active` to mode
  // makes the effect re-run (and pick up the freshly-mounted card) each time
  // this same persistent instance switches back into 'edit' mode, instead of
  // staying attached to whatever containerRef.current was at first mount.
  useFocusTrap(cardRef, mode !== 'view')
  useScrollLock(mode !== 'view')

  // Family tasks use the family's tag list and can be assigned to someone;
  // both follow the Mine / Family switch.
  const isFamilyTask = form.scope === FAMILY
  useEffect(() => {
    tagsApi.list(isFamilyTask).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [isFamilyTask])
  useEffect(() => {
    if (!isFamilyTask || users || members.length > 0) return
    get('/family/members').then(list => setMembers(list || [])).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isFamilyTask])

  // Which side of the switch is closed to this person, and why.
  let scopeLockedTo, scopeLockedHint
  if (isGuest(user)) {
    scopeLockedTo = editing ? form.scope : PRIVATE
    scopeLockedHint = "Guests can't add family items."
  } else if (editing && task.scope === FAMILY && !canMakePrivate(user, task)) {
    scopeLockedTo = FAMILY
    scopeLockedHint = `Only ${task.owner || 'the person who added it'} can make this private again.`
  }

  // Mount-only: pick an initial category once. Deliberately not re-run on
  // form.category/propCategories changes — both are written by this same
  // effect (via setForm/setCategories), so tracking them would risk
  // re-fetching priorities.get() on every unrelated re-render.
  useEffect(() => {
    if (!propCategories?.length) {
      prioritiesApi.get().then(p => {
        setCategories(p.order || [])
        if (!form.category && p.order?.length) {
          setForm(f => ({ ...f, category: p.order[0] }))
        }
      })
    } else if (!form.category && propCategories.length) {
      setForm(f => ({ ...f, category: propCategories[0] }))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function set(field, value) {
    setForm(f => ({ ...f, [field]: value }))
  }

  // Derive 12-hour display parts from stored 24-hour value
  const _tp    = (form.due_time || '').split(':')
  const _h24   = _tp[0] ? parseInt(_tp[0], 10) : null
  const tHour  = _h24 === null ? '' : _h24 === 0 ? '12' : _h24 > 12 ? String(_h24 - 12) : String(_h24)
  const tMin   = _tp[1] || ''
  const tAmpm  = _h24 === null ? '' : _h24 < 12 ? 'AM' : 'PM'

  function applyTime(h, m, ap) {
    if (!h) { set('due_time', ''); return }
    const h12 = parseInt(h, 10)
    const period = ap || 'AM'
    const h24out = period === 'AM' ? (h12 === 12 ? 0 : h12) : (h12 === 12 ? 12 : h12 + 12)
    set('due_time', `${String(h24out).padStart(2, '0')}:${m || '00'}`)
  }

  async function submit(e) {
    e.preventDefault()
    if (!form.title.trim()) { setError('Title is required'); return }
    setLoading(true)
    setError('')
    try {
      const payload = {
        ...form,
        due_date:    form.due_date   || null,
        due_time:    (form.due_date && form.due_time) ? form.due_time : null,
        recurrence:  form.type === 'recurring' ? form.recurrence : null,
        notes:       form.notes      || null,
        // Only a family task can be assigned to someone.
        assigned_to: (isFamilyTask && form.assigned_to) || null,
        asset_id:    form.asset_id   || null,
        goal_id:     form.goal_id    || null,
        tags:        form.tags,
      }
      const api = saveApi || tasksApi
      if (editing) {
        await api.update(task.id, payload)
      } else {
        await api.add(payload)
      }
      onSave()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  function handleDelete() {
    // Item #29, 2026-09-04 UX Polish Batch — same context-aware warning
    // TaskView.jsx's own handleDelete uses (both exist since edit mode can
    // reach delete directly, not only via the view).
    const message = task?.streak_count > 0
      ? `Delete this task? You'll lose its ${task.streak_count}-day streak.`
      : 'Delete this task?'
    setConfirmState({
      title: 'Delete task',
      message,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        setConfirmState(null)
        setLoading(true)
        try {
          const api = saveApi || tasksApi
          await api.remove(task.id)
          onDelete?.()
        } catch (err) {
          setError(err.message)
        } finally {
          setLoading(false)
        }
      },
    })
  }

  // Cancel returns to the view for an existing task (matching
  // AssetModal.jsx's own handleCancel exactly); a brand-new task has no
  // view to return to, so it just closes. Item #9: guarded the same way as
  // Escape/X when there are unsaved changes.
  function handleCancel() {
    const proceed = () => { if (editing) setMode('view'); else onClose() }
    if (hasUnsavedChanges) confirmDiscard(proceed)
    else proceed()
  }

  if (mode === 'view' && task) {
    return (
      <TaskView
        task={task}
        canEdit={!readOnly}
        saveApi={saveApi}
        onEdit={() => setMode('edit')}
        onClose={onClose}
        onDelete={onDelete ? handleDelete : undefined}
        onSave={onSave}
      />
    )
  }

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card p-5 max-w-sm">
        <div className="flex items-center justify-between gap-2 mb-4">
          <h2 className="font-semibold min-w-0 truncate">{editing ? 'Edit Task' : 'Add Task'}</h2>
          <button onClick={attemptClose} aria-label="Close" className="btn-icon -my-2 -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {/* Title */}
          <div>
            <label className="block text-sm font-medium mb-1">Task</label>
            <input
              type="text"
              value={form.title}
              onChange={e => set('title', e.target.value)}
              placeholder="What needs to be done?"
              autoFocus
              className="input"
            />
          </div>

          {/* Category + Priority row */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium mb-1">Category</label>
              <select value={form.category} onChange={e => set('category', e.target.value)} className="input">
                {categories.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Priority</label>
              <select value={form.priority} onChange={e => set('priority', e.target.value)} className="input">
                {PRIORITIES.map(p => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
          </div>

          {/* Type — editable only at creation; already excluded from
              TaskUpdateBase server-side, so editing an existing task shows
              it as static text instead of a control that would silently
              no-op on save. */}
          <div>
            <label className="block text-sm font-medium mb-1">Type</label>
            {editing ? (
              <p className="input !bg-charcoal-50 dark:!bg-charcoal-800 text-charcoal-600 dark:text-charcoal-300 capitalize">
                {form.type}
              </p>
            ) : (
              <div className="flex gap-1">
                {TYPES.map(t => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => set('type', t)}
                    className={`flex-1 py-1.5 rounded-md text-xs font-medium capitalize transition-colors ${
                      form.type === t
                        ? 'bg-orange-500 text-on-accent'
                        : 'bg-charcoal-100 dark:bg-charcoal-700 text-charcoal-600 dark:text-charcoal-300'
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Recurrence — create-only server-side; an existing recurring
              task's real pattern + history already shows in the task's own
              view (TaskView/RecurrenceLog), so edit mode just notes it. */}
          {form.type === 'recurring' && (
            <div>
              <label className="block text-sm font-medium mb-1">Repeats</label>
              {editing ? (
                <p className="input !bg-charcoal-50 dark:!bg-charcoal-800 text-charcoal-600 dark:text-charcoal-300">
                  {describeRecurrence(task.recurrence)} — set at creation, see the task view for history
                </p>
              ) : (
                <RecurrencePicker
                  value={form.recurrence}
                  onChange={r => set('recurrence', r)}
                  dueDate={form.due_date}
                />
              )}
            </div>
          )}

          {/* Due date + optional time */}
          <div>
            <label className="block text-sm font-medium mb-1">
              Due Date{' '}
              <span className="text-charcoal-400 font-normal">
                {!editing && form.type === 'recurring' && !form.due_date
                  ? '(starts from the pattern above if left blank)'
                  : '(optional)'}
              </span>
            </label>
            <div className="space-y-2">
              <input
                type="date"
                value={form.due_date}
                onChange={e => {
                  set('due_date', e.target.value)
                  if (!e.target.value) set('due_time', '')
                }}
                className="input"
              />
              {form.due_date && (
                <div className="flex items-center gap-1.5">
                  <span className="text-xs text-charcoal-500 dark:text-charcoal-400 shrink-0 w-8">Time</span>
                  <select
                    value={tHour}
                    onChange={e => applyTime(e.target.value, tMin, tAmpm)}
                    className="input !w-14 !px-1.5 text-center"
                  >
                    <option value="">--</option>
                    {['1','2','3','4','5','6','7','8','9','10','11','12'].map(h => (
                      <option key={h} value={h}>{h}</option>
                    ))}
                  </select>
                  <span className="text-charcoal-400 font-bold shrink-0">:</span>
                  <select
                    value={tMin}
                    onChange={e => applyTime(tHour, e.target.value, tAmpm)}
                    className="input !w-14 !px-1.5 text-center"
                  >
                    <option value="">--</option>
                    {Array.from({ length: 12 }, (_, i) => String(i * 5).padStart(2, '0')).map(m => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                  <select
                    value={tAmpm}
                    onChange={e => applyTime(tHour, tMin, e.target.value)}
                    className="input !w-16 !px-1.5 text-center"
                  >
                    <option value="">--</option>
                    <option value="AM">AM</option>
                    <option value="PM">PM</option>
                  </select>
                  {form.due_time && (
                    <button
                      type="button"
                      onClick={() => set('due_time', '')}
                      className="shrink-0 text-charcoal-400 hover:text-red-500 transition-colors ml-0.5"
                      title="Clear time"
                      aria-label="Clear time"
                    >
                      <X className="w-4 h-4" strokeWidth={1.75} />
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Tags */}
          <div>
            <label className="block text-sm font-medium mb-1">
              Tags <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <TagInput value={form.tags} onChange={t => set('tags', t)} suggestions={tagSuggestions} placeholder="Add a tag…" />
          </div>

          {/* Notes */}
          <div>
            <label className="block text-sm font-medium mb-1">
              Notes <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <textarea
              value={form.notes}
              onChange={e => set('notes', e.target.value)}
              placeholder="Any context…"
              rows={2}
              className="input resize-none"
            />
          </div>

          {/* Mine or Family */}
          <ScopeToggle
            value={form.scope}
            onChange={scope => set('scope', scope)}
            lockedTo={scopeLockedTo}
            lockedHint={scopeLockedHint}
          />

          {/* Assign to — family tasks only */}
          {isFamilyTask && members.length > 0 && (
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="task-assigned-to">Assign to</label>
              <select id="task-assigned-to" value={form.assigned_to} onChange={e => set('assigned_to', e.target.value)} className="input">
                <option value="">Anyone</option>
                {members.map(u => <option key={u.name} value={u.name}>{u.name}</option>)}
              </select>
            </div>
          )}

          {error && <p className="text-red-500 text-sm">{error}</p>}

          <div className="flex flex-wrap gap-2 pt-1">
            {editing && onDelete && (
              <button type="button" onClick={handleDelete} disabled={loading}
                className="btn-ghost text-red-500 dark:text-red-400 hover:text-red-600 dark:hover:text-red-300 hover:bg-red-50 dark:hover:bg-red-900/20">
                Delete
              </button>
            )}
            <button type="button" onClick={handleCancel} className="btn-ghost flex-1">Cancel</button>
            <button type="submit" disabled={loading} className="btn-primary flex-1">
              {loading ? 'Saving…' : editing ? 'Save Changes' : 'Add Task'}
            </button>
          </div>
        </form>

        {confirmState && (
          <ConfirmDialog
            title={confirmState.title}
            message={confirmState.message}
            danger={confirmState.danger}
            confirmLabel={confirmState.confirmLabel}
            onConfirm={confirmState.onConfirm}
            onCancel={() => setConfirmState(null)}
          />
        )}
      </div>
    </div>
  )
}
