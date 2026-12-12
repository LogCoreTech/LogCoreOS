import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { calendar as calendarApi } from './api'
import { family as familyApi } from '../../family/frontend/api'
import { useAuth } from '../../../lib/auth'
import { FAMILY, PRIVATE, canMakePrivate, isGuest, isParent } from '../../../lib/familyScope'
import ScopeToggle from '../../../components/ScopeToggle'
import ConfirmDialog from '../../../components/ConfirmDialog'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import { fmtTime, isoDate } from '../../../components/plan/planDates'
import { BLOCK_KINDS, DAY_LABELS, DAY_LETTERS, shortDay } from './timeBlocks'

// Add or change a time block: a repeating stretch of the week ("Available,
// Mon–Fri 7 AM–7 PM"). Same shape as EventModal: the details, Mine or
// Family, then Delete / Cancel / Save. A saved block also has "Changes for
// one day" (a day off, or other hours that day), saved as soon as they're
// added. A Parent can make a new block for someone else ("For").
export default function TimeBlockModal({ block, defaultScope, onClose, onSave }) {
  const { user } = useAuth()
  const editing = !!block
  const [form, setForm] = useState({
    title:      block?.title      || '',
    kind:       block?.kind       || 'available',
    start_time: block?.start_time || '09:00',
    end_time:   block?.end_time   || '17:00',
    weekdays:   block?.weekdays   || [0, 1, 2, 3, 4],
    starts_on:  block?.starts_on  || '',
    ends_on:    block?.ends_on    || '',
    scope:      block?.scope      || defaultScope || PRIVATE,
    person:     user?.name || '',
  })
  const [exceptions, setExceptions] = useState(block?.exceptions || [])
  const [changed, setChanged] = useState(false) // a one-day change was saved: reload on close
  const [members, setMembers] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [confirmState, setConfirmState] = useState(null)
  const cardRef = useRef(null)

  const [initialFormJson] = useState(() => JSON.stringify(form))
  const hasUnsavedChanges = JSON.stringify(form) !== initialFormJson
  const close = () => (changed ? onSave() : onClose())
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
    if (hasUnsavedChanges) confirmDiscard(close)
    else close()
  }
  useEscapeToClose(close, { hasUnsavedChanges, onUnsavedAttempt: () => confirmDiscard(close) })
  useFocusTrap(cardRef)
  useScrollLock()

  // Parents can put a new block on someone else's calendar.
  const canPickPerson = !editing && isParent(user)
  useEffect(() => {
    if (!canPickPerson) return
    familyApi.members().then(setMembers).catch(() => setMembers([]))
  }, [canPickPerson])
  const forSomeoneElse = form.person && form.person !== user?.name

  let scopeLockedTo, scopeLockedHint
  if (isGuest(user)) {
    scopeLockedTo = editing ? form.scope : PRIVATE
    scopeLockedHint = "Guests can't add family items."
  } else if (forSomeoneElse) {
    scopeLockedTo = FAMILY
    scopeLockedHint = `A block on ${form.person}'s calendar is shared with the family, so you both see it.`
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
    if (form.end_time === form.start_time) { setError('Pick two different times.'); return }
    if (!form.weekdays.length) { setError('Pick at least one day.'); return }
    if (form.starts_on && form.ends_on && form.ends_on < form.starts_on) { setError('The last day is before the first.'); return }
    const kindLabel = BLOCK_KINDS.find(k => k.id === form.kind)?.label || 'Time block'
    const payload = {
      title: form.title.trim() || kindLabel,
      kind: form.kind,
      start_time: form.start_time,
      end_time: form.end_time,
      weekdays: form.weekdays,
      starts_on: form.starts_on || null,
      ends_on: form.ends_on || null,
      scope: forSomeoneElse ? FAMILY : form.scope,
    }
    setLoading(true)
    setError('')
    try {
      if (editing) await calendarApi.updateBlock(block.id, payload)
      else await calendarApi.addBlock(forSomeoneElse ? { ...payload, person: form.person } : payload)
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

  const overnight = form.start_time && form.end_time && form.end_time < form.start_time
  const kind = BLOCK_KINDS.find(k => k.id === form.kind) || BLOCK_KINDS[0]

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card p-5 max-w-md">
        <div className="flex items-center justify-between gap-2 mb-4">
          <h2 className="font-semibold truncate">{editing ? 'Edit time block' : 'Add time block'}</h2>
          <button onClick={attemptClose} aria-label="Close" className="btn-icon -my-2 -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {canPickPerson && members.length > 1 && (
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="block-person">For</label>
              <select id="block-person" value={form.person} onChange={e => set('person', e.target.value)} className="input">
                {members.map(m => (
                  <option key={m.name} value={m.name}>{m.name === user?.name ? `${m.name} (me)` : m.name}</option>
                ))}
              </select>
            </div>
          )}

          <div>
            <span className="block text-sm font-medium mb-1" id="block-kind-label">Kind</span>
            <div role="radiogroup" aria-labelledby="block-kind-label" className="flex flex-wrap gap-1.5">
              {BLOCK_KINDS.map(k => {
                const on = form.kind === k.id
                return (
                  <button
                    key={k.id}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => set('kind', k.id)}
                    className={`min-h-[40px] rounded-full px-3 text-sm font-medium flex items-center gap-1.5 border transition-colors ${
                      on
                        ? 'border-charcoal-800 dark:border-charcoal-200 bg-white dark:bg-charcoal-700 text-fg'
                        : 'border-charcoal-200 dark:border-charcoal-700 text-charcoal-600 dark:text-charcoal-300 hover:text-fg'
                    }`}
                  >
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: k.color }} aria-hidden="true" />
                    {k.label}
                  </button>
                )
              })}
            </div>
            <p className="text-xs text-charcoal-400 mt-1">{kind.hint}</p>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1" htmlFor="block-title">
              Title <span className="text-charcoal-400 font-normal">(optional)</span>
            </label>
            <input id="block-title" type="text" value={form.title} maxLength={80} onChange={e => set('title', e.target.value)} placeholder={kind.label} className="input" />
          </div>

          <div>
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
            {overnight && <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-1">Ends the next day, at {fmtTime(form.end_time)}.</p>}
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

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="block-starts">
                Starts <span className="text-charcoal-400 font-normal">(optional)</span>
              </label>
              <input id="block-starts" type="date" value={form.starts_on} onChange={e => set('starts_on', e.target.value)} className="input" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="block-ends">
                Ends <span className="text-charcoal-400 font-normal">(optional)</span>
              </label>
              <input id="block-ends" type="date" value={form.ends_on} onChange={e => set('ends_on', e.target.value)} className="input" />
            </div>
          </div>

          {editing && (
            <OneDayChanges
              block={block}
              exceptions={exceptions}
              onChanged={next => { setExceptions(next); setChanged(true) }}
              onError={setError}
            />
          )}

          <ScopeToggle value={forSomeoneElse ? FAMILY : form.scope} onChange={scope => set('scope', scope)} lockedTo={scopeLockedTo} lockedHint={scopeLockedHint} />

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

// "Changes for one day": a day off, or other hours for one date. Saved at
// once (they don't wait for Save changes), each removable.
function OneDayChanges({ block, exceptions, onChanged, onError }) {
  const [day, setDay] = useState(() => isoDate())
  const [off, setOff] = useState(true)
  const [from, setFrom] = useState(block.start_time)
  const [to, setTo] = useState(block.end_time)
  const [busy, setBusy] = useState(false)

  async function add() {
    if (!day) return
    if (!off && (!from || !to || from === to)) { onError('Pick two different times for that day.'); return }
    setBusy(true)
    try {
      const saved = await calendarApi.setBlockException(block.id, { date: day, windows: off ? [] : [[from, to]] })
      onChanged(saved.exceptions || [])
      onError('')
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }
  async function remove(ds) {
    setBusy(true)
    try {
      const saved = await calendarApi.removeBlockException(block.id, ds)
      onChanged(saved.exceptions || [])
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const today = isoDate()
  const upcoming = exceptions.filter(e => e.date >= today)
  return (
    <div className="rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-3">
      <p className="text-sm font-medium">Changes for one day</p>
      {upcoming.length > 0 && (
        <ul className="space-y-1">
          {upcoming.map(e => (
            <li key={e.date} className="flex items-center gap-2 text-sm">
              <span className="flex-1 min-w-0 break-words">
                <span className="font-medium">{shortDay(e.date)}</span>
                {' · '}
                {(e.windows || []).length === 0 ? 'Off' : e.windows.map(([s, t]) => `${fmtTime(s)}–${fmtTime(t)}`).join(', ')}
                {e.note ? ` · ${e.note}` : ''}
              </span>
              <button type="button" onClick={() => remove(e.date)} disabled={busy} aria-label={`Remove the change on ${shortDay(e.date)}`} className="btn-icon-sm shrink-0">
                <X className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid grid-cols-2 gap-2 items-end">
        <div>
          <label className="block text-xs font-medium mb-1" htmlFor="exc-day">Day</label>
          <input id="exc-day" type="date" value={day} onChange={e => setDay(e.target.value)} className="input" />
        </div>
        <label className="flex items-center gap-2 text-sm min-h-[44px] cursor-pointer select-none">
          <input type="checkbox" checked={off} onChange={e => setOff(e.target.checked)} className="w-4 h-4 rounded accent-orange-500" />
          Off that day
        </label>
      </div>
      {!off && (
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-xs font-medium mb-1" htmlFor="exc-from">From</label>
            <input id="exc-from" type="time" value={from} onChange={e => setFrom(e.target.value)} className="input" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" htmlFor="exc-to">To</label>
            <input id="exc-to" type="time" value={to} onChange={e => setTo(e.target.value)} className="input" />
          </div>
        </div>
      )}
      <button type="button" onClick={add} disabled={busy} className="btn-secondary btn-sm w-full">
        {off ? 'Take that day off' : 'Use these hours that day'}
      </button>
    </div>
  )
}
