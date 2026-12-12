import { useRef, useState } from 'react'
import { X } from 'lucide-react'
import { calendar as calendarApi } from './api'
import { useAuth } from '../../../lib/auth'
import { FAMILY, PRIVATE, canMakePrivate, isGuest } from '../../../lib/familyScope'
import ScopeToggle from '../../../components/ScopeToggle'
import ConfirmDialog from '../../../components/ConfirmDialog'
import { EVENT_COLORS } from '../../../components/EventModal'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import { BLOCK_KINDS, DAY_LABELS, DAY_LETTERS } from './timeBlocks'

// Add or change a time block: a repeating stretch of the week ("Available,
// Mon–Fri 7 AM–7 PM"). Same shape as EventModal: title, the details, Mine or
// Family, then Delete / Cancel / Save.
export default function TimeBlockModal({ block, defaultScope, onClose, onSave }) {
  const { user } = useAuth()
  const editing = !!block
  const [form, setForm] = useState({
    title:      block?.title      || '',
    kind:       block?.kind       || 'available',
    start_time: block?.start_time || '09:00',
    end_time:   block?.end_time   || '17:00',
    weekdays:   block?.weekdays   || [0, 1, 2, 3, 4],
    scope:      block?.scope      || defaultScope || PRIVATE,
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [confirmState, setConfirmState] = useState(null)
  const cardRef = useRef(null)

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
  useEscapeToClose(onClose, { hasUnsavedChanges, onUnsavedAttempt: () => confirmDiscard(onClose) })
  useFocusTrap(cardRef)
  useScrollLock()

  let scopeLockedTo, scopeLockedHint
  if (isGuest(user)) {
    scopeLockedTo = editing ? form.scope : PRIVATE
    scopeLockedHint = "Guests can't add family items."
  } else if (editing && block.scope === FAMILY && !canMakePrivate(user, block)) {
    scopeLockedTo = FAMILY
    scopeLockedHint = `Only ${block.owner || 'the person who added it'} can make this private again.`
  }

  function set(field, value) {
    setForm(f => ({ ...f, [field]: value }))
  }
  function toggleDay(d) {
    setForm(f => ({
      ...f,
      weekdays: f.weekdays.includes(d) ? f.weekdays.filter(x => x !== d) : [...f.weekdays, d].sort((a, b) => a - b),
    }))
  }

  async function submit(e) {
    e.preventDefault()
    if (!form.start_time || !form.end_time) { setError('Pick a start and an end time.'); return }
    if (form.end_time <= form.start_time) { setError('The block must end after it starts.'); return }
    if (!form.weekdays.length) { setError('Pick at least one day.'); return }
    const kindLabel = BLOCK_KINDS.find(k => k.id === form.kind)?.label || 'Time block'
    const payload = { ...form, title: form.title.trim() || kindLabel }
    setLoading(true)
    setError('')
    try {
      if (editing) await calendarApi.updateBlock(block.id, payload)
      else await calendarApi.addBlock(payload)
      onSave()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  function handleDelete() {
    setConfirmState({
      title: 'Delete time block',
      message: 'Delete this time block? It goes to Trash for 30 days.',
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        setConfirmState(null)
        setLoading(true)
        try {
          await calendarApi.removeBlock(block.id)
          onSave()
        } catch (err) {
          setError(err.message)
        } finally {
          setLoading(false)
        }
      },
    })
  }

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card p-5 max-w-sm">
        <div className="flex items-center justify-between gap-2 mb-4">
          <h2 className="font-semibold truncate">{editing ? 'Edit time block' : 'Add time block'}</h2>
          <button onClick={attemptClose} aria-label="Close" className="btn-icon -my-2 -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          <div>
            <span className="block text-sm font-medium mb-1" id="block-kind-label">Kind</span>
            <div role="radiogroup" aria-labelledby="block-kind-label" className="grid grid-cols-3 gap-1 bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-1">
              {BLOCK_KINDS.map(k => {
                const on = form.kind === k.id
                return (
                  <button
                    key={k.id}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => set('kind', k.id)}
                    className={`min-h-[40px] min-w-0 rounded-md px-2 text-sm font-medium flex items-center justify-center gap-1.5 transition-colors ${
                      on ? 'bg-white dark:bg-charcoal-700 shadow-sm text-fg' : 'text-charcoal-500 dark:text-charcoal-400 hover:text-fg'
                    }`}
                  >
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: EVENT_COLORS[k.color] }} aria-hidden="true" />
                    <span className="truncate">{k.label}</span>
                  </button>
                )
              })}
            </div>
            <p className="text-xs text-charcoal-400 mt-1">{BLOCK_KINDS.find(k => k.id === form.kind)?.hint}</p>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1" htmlFor="block-title">
              Title <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <input
              id="block-title"
              type="text"
              value={form.title}
              maxLength={80}
              onChange={e => set('title', e.target.value)}
              placeholder={BLOCK_KINDS.find(k => k.id === form.kind)?.label}
              className="input"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="block-from">From</label>
              <input id="block-from" type="time" value={form.start_time} onChange={e => set('start_time', e.target.value)} className="input" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="block-to">To</label>
              <input id="block-to" type="time" value={form.end_time} onChange={e => set('end_time', e.target.value)} className="input" />
            </div>
          </div>

          <div>
            <span className="block text-sm font-medium mb-1" id="block-days-label">Repeats on</span>
            <div role="group" aria-labelledby="block-days-label" className="grid grid-cols-7 gap-1">
              {DAY_LETTERS.map((letter, d) => {
                const on = form.weekdays.includes(d)
                return (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={on}
                    aria-label={DAY_LABELS[d]}
                    title={DAY_LABELS[d]}
                    onClick={() => toggleDay(d)}
                    className={`h-10 min-w-0 rounded-full text-sm font-medium transition-colors ${
                      on
                        ? 'bg-orange-500 text-on-accent'
                        : 'bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-600 dark:text-charcoal-300 hover:text-fg'
                    }`}
                  >
                    {letter}
                  </button>
                )
              })}
            </div>
          </div>

          <ScopeToggle value={form.scope} onChange={scope => set('scope', scope)} lockedTo={scopeLockedTo} lockedHint={scopeLockedHint} />

          {error && <p className="text-red-500 text-sm">{error}</p>}

          <div className="flex flex-wrap gap-2 pt-1">
            {editing && (
              <button type="button" onClick={handleDelete} disabled={loading} className="btn-danger-ghost">
                Delete
              </button>
            )}
            <button type="button" onClick={attemptClose} className="btn-ghost flex-1">Cancel</button>
            <button type="submit" disabled={loading} className="btn-primary flex-1">
              {loading ? 'Saving…' : editing ? 'Save changes' : 'Add block'}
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
