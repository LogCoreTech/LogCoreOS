import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { calendar as calendarApi } from '../module_packages/calendar/frontend/api'
import { tags as tagsApi } from '../lib/api'
import { useAuth } from '../lib/auth'
import { FAMILY, PRIVATE, canMakePrivate, isGuest } from '../lib/familyScope'
import ScopeToggle from './ScopeToggle'
import TagInput from './TagInput'
import ConfirmDialog from './ConfirmDialog'
import useEscapeToClose from '../lib/useEscapeToClose'
import useFocusTrap from '../lib/useFocusTrap'
import useScrollLock from '../lib/useScrollLock'

export const EVENT_COLORS = {
  blue:   '#3b82f6',
  orange: '#f97316',
  green:  '#22c55e',
  red:    '#ef4444',
  purple: '#a855f7',
  teal:   '#14b8a6',
  pink:   '#ec4899',
  yellow: '#eab308',
}

// saveApi: { add, update, remove } — defaults to the calendar endpoints
// defaultScope: 'private' (default) or 'family' — which side a NEW event starts on
export default function EventModal({ event, defaultDate, defaultScope, onClose, onSave, saveApi }) {
  const { user } = useAuth()
  const editing = !!event
  const api = saveApi || {
    add:    (body)       => calendarApi.addEvent(body),
    update: (id, body)   => calendarApi.updateEvent(id, body),
    remove: (id)         => calendarApi.removeEvent(id),
  }

  const [form, setForm] = useState({
    title:      event?.title      || '',
    start_date: event?.start_date || defaultDate || '',
    end_date:   event?.end_date   || '',
    start_time: event?.start_time || '',
    end_time:   event?.end_time   || '',
    all_day:    event?.all_day    ?? true,
    color:      event?.color      || 'blue',
    notes:      event?.notes      || '',
    tags:       event?.tags       || [],
    scope:      event?.scope      || defaultScope || PRIVATE,
  })
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')
  const [tagSuggestions, setTagSuggestions] = useState([])
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const cardRef = useRef(null)

  // Item #9, 2026-09-04 UX Polish Batch — warn before discarding unsaved
  // changes. Captured once at mount so a real edit always compares against
  // the form's true starting point.
  const [initialFormJson] = useState(() => JSON.stringify(form))
  const hasUnsavedChanges = JSON.stringify(form) !== initialFormJson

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

  // Family events use the family's tag list.
  const isFamilyEvent = form.scope === FAMILY
  useEffect(() => {
    tagsApi.list(isFamilyEvent).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [isFamilyEvent])

  // Which side of the Mine / Family switch is closed to this person, and why.
  let scopeLockedTo, scopeLockedHint
  if (isGuest(user)) {
    scopeLockedTo = editing ? form.scope : PRIVATE
    scopeLockedHint = "Guests can't add family items."
  } else if (editing && event.scope === FAMILY && !canMakePrivate(user, event)) {
    scopeLockedTo = FAMILY
    scopeLockedHint = `Only ${event.owner || 'the person who added it'} can make this private again.`
  }

  function set(field, value) {
    setForm(f => ({ ...f, [field]: value }))
  }

  function toggleAllDay(checked) {
    setForm(f => ({ ...f, all_day: checked, start_time: '', end_time: '' }))
  }

  async function submit(e) {
    e.preventDefault()
    if (!form.title.trim())  { setError('Title is required'); return }
    if (!form.start_date)    { setError('Start date is required'); return }
    setLoading(true)
    setError('')
    try {
      const payload = {
        ...form,
        end_date:   form.end_date   || null,
        start_time: form.all_day ? null : (form.start_time || null),
        end_time:   form.all_day ? null : (form.end_time   || null),
        notes:      form.notes      || null,
      }

      if (editing) {
        await api.update(event.id, payload)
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
    setConfirmState({
      title: 'Delete event',
      message: 'Delete this event?',
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        setConfirmState(null)
        setLoading(true)
        try {
          await api.remove(event.id)
          onSave()
        } catch (err) {
          setError(err.message)
        } finally {
          setLoading(false)
        }
      },
    })
  }

  // Item #23, 2026-09-04 UX Polish Batch — events have no completion/streak
  // state to strip; the copy uses whichever store (personal vs. pool) this
  // modal is already editing through.
  async function handleDuplicate() {
    setLoading(true)
    try {
      await api.add({
        ...form,
        title: `${form.title} (copy)`,
        end_date: form.end_date || null,
        start_time: form.all_day ? null : (form.start_time || null),
        end_time: form.all_day ? null : (form.end_time || null),
        notes: form.notes || null,
      })
      onSave()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card p-5 max-w-sm">
        <div className="flex items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2 min-w-0">
            <h2 className="font-semibold truncate">{editing ? 'Edit Event' : 'Add Event'}</h2>
            {isFamilyEvent && (
              <span className="shrink-0 text-xs px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 font-medium">
                🏠 Family
              </span>
            )}
          </div>
          <button onClick={attemptClose} aria-label="Close" className="btn-icon -my-2 -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {/* Title */}
          <div>
            <label className="block text-sm font-medium mb-1">Title</label>
            <input
              type="text"
              value={form.title}
              onChange={e => set('title', e.target.value)}
              placeholder="Event name"
              autoFocus
              className="input"
            />
          </div>

          {/* Dates */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium mb-1">Start Date</label>
              <input type="date" value={form.start_date}
                onChange={e => set('start_date', e.target.value)} className="input" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">
                End Date <span className="text-charcoal-400 font-normal">(opt)</span>
              </label>
              <input type="date" value={form.end_date}
                onChange={e => set('end_date', e.target.value)} className="input" />
            </div>
          </div>

          {/* All day toggle */}
          <label className="flex items-center gap-2.5 text-sm cursor-pointer select-none">
            <input
              type="checkbox"
              checked={form.all_day}
              onChange={e => toggleAllDay(e.target.checked)}
              className="w-4 h-4 rounded accent-orange-500"
            />
            All day
          </label>

          {/* Times (hidden when all_day) */}
          {!form.all_day && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1">Start Time</label>
                <input type="time" value={form.start_time}
                  onChange={e => set('start_time', e.target.value)} className="input" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">End Time</label>
                <input type="time" value={form.end_time}
                  onChange={e => set('end_time', e.target.value)} className="input" />
              </div>
            </div>
          )}

          {/* Color swatches */}
          <div>
            <label className="block text-sm font-medium mb-2">Color</label>
            <div className="flex gap-2 flex-wrap">
              {Object.entries(EVENT_COLORS).map(([name, hex]) => (
                <button
                  key={name}
                  type="button"
                  onClick={() => set('color', name)}
                  style={{ backgroundColor: hex }}
                  title={name}
                  className={`w-6 h-6 rounded-full transition-all ${
                    form.color === name
                      ? 'ring-2 ring-offset-2 ring-offset-white dark:ring-offset-charcoal-900 ring-charcoal-800 dark:ring-white scale-110'
                      : 'opacity-75 hover:opacity-100 hover:scale-105'
                  }`}
                />
              ))}
            </div>
          </div>

          {/* Notes */}
          <div>
            <label className="block text-sm font-medium mb-1">
              Notes <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <textarea
              value={form.notes}
              onChange={e => set('notes', e.target.value)}
              placeholder="Any details…"
              rows={2}
              className="input resize-none"
            />
          </div>

          {/* Tags */}
          <div>
            <label className="block text-sm font-medium mb-1">
              Tags <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <TagInput
              value={form.tags}
              onChange={t => set('tags', t)}
              suggestions={tagSuggestions}
              placeholder="Add a tag…"
            />
          </div>

          {/* Mine or Family */}
          <ScopeToggle
            value={form.scope}
            onChange={scope => set('scope', scope)}
            lockedTo={scopeLockedTo}
            lockedHint={scopeLockedHint}
          />

          {error && <p className="text-red-500 text-sm">{error}</p>}

          <div className="flex flex-wrap gap-2 pt-1">
            {editing && (
              <button type="button" onClick={handleDelete} disabled={loading}
                className="btn-ghost text-red-500 dark:text-red-400 hover:text-red-600 dark:hover:text-red-300 hover:bg-red-50 dark:hover:bg-red-900/20">
                Delete
              </button>
            )}
            {editing && (
              <button type="button" onClick={handleDuplicate} disabled={loading}
                className="btn-ghost">
                Duplicate
              </button>
            )}
            <button type="button" onClick={attemptClose} className="btn-ghost flex-1">Cancel</button>
            <button type="submit" disabled={loading} className="btn-primary flex-1">
              {loading ? 'Saving…' : editing ? 'Save Changes' : 'Add Event'}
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
