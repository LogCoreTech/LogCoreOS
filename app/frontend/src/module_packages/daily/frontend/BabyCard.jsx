import { useCallback, useEffect, useRef, useState } from 'react'
import { daily } from './api'
import BabyProfile from './BabyProfile'
import BabyForm from './BabyForm'
import BabyHealth from './BabyHealth'
import { dayLabel, fmtMin } from './babyUtil'
import { flushQueue, pendingEntries, saveEntry } from './babyQueue'

// Baby card on Today: built to read at 3 AM (big text, one tap per log).
// Shared by the whole family; every entry records who logged it.

const DIAPER = { wet: 'Wet', dirty: 'Dirty', both: 'Wet + dirty' }

function Stat({ label, children }) {
  return (
    <div className="rounded-xl bg-charcoal-100 dark:bg-charcoal-800 px-2.5 py-2">
      <div className="text-[11px] tracking-widest uppercase text-charcoal-500">{label}</div>
      <div className="text-xl font-bold leading-tight">{children}</div>
    </div>
  )
}

const BTN = 'rounded-xl font-bold text-base py-3 min-h-[48px] active:scale-[0.97] disabled:opacity-50'
const TIMER_KEY = 'baby-feed-timer-v1'
const SIDE = { L: 'left', R: 'right' }

function readTimer() {
  try { return JSON.parse(localStorage.getItem(TIMER_KEY) || 'null') } catch { return null }
}

export default function BabyCard() {
  const [s, setS] = useState(null)
  const [recent, setRecent] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [showLog, setShowLog] = useState(false)
  const [panel, setPanel] = useState('') // '', 'form', 'profile'
  const [editing, setEditing] = useState(null)
  const [limit, setLimit] = useState(8)
  const [notice, setNotice] = useState('')     // "Saved ✓" / "saved on this phone"
  const [waiting, setWaiting] = useState(() => pendingEntries().length)
  const [undo, setUndo] = useState([])         // ids hidden in the last 5 s, each with its own Undo
  const [timer, setTimer] = useState(readTimer)
  const [tick, setTick] = useState(() => Date.now())
  const panelRef = useRef(null)
  const noticeT = useRef(null)
  const undoT = useRef({})

  const load = useCallback(async () => {
    try {
      const [card, list] = await Promise.all([daily.baby(), daily.babyEntries(limit)])
      setS(card); setRecent(list.entries); setError('')
    } catch (e) { if (pendingEntries().length === 0) setError(e.message || 'Could not load the baby log') }
  }, [limit])
  useEffect(() => { load(); const t = setInterval(load, 60000); return () => clearInterval(t) }, [load])
  // when the card closes, no timer may fire on an unmounted card
  useEffect(() => () => { clearTimeout(noticeT.current); Object.values(undoT.current).forEach(clearTimeout) }, [])

  const flash = text => {
    setNotice(text); clearTimeout(noticeT.current)
    noticeT.current = setTimeout(() => setNotice(''), 3000)
  }
  const retryWaiting = useCallback(async () => {
    if (pendingEntries().length === 0) return
    const n = await flushQueue()
    setWaiting(pendingEntries().length)
    if (n > 0) { flash(`Sent ${n} waiting ${n === 1 ? 'entry' : 'entries'} ✓`); load() }
  }, [load])
  useEffect(() => {
    retryWaiting()
    const t = setInterval(retryWaiting, 15000)
    window.addEventListener('online', retryWaiting)
    return () => { clearInterval(t); window.removeEventListener('online', retryWaiting) }
  }, [retryWaiting])
  useEffect(() => { if (!timer) return undefined; const t = setInterval(() => setTick(Date.now()), 1000); return () => clearInterval(t) }, [timer])
  // A form opened under the buttons used to sit below the fold: bring it up.
  useEffect(() => { if (panel) panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [panel, editing])

  const afterSave = async r => {
    setWaiting(pendingEntries().length)
    flash(r === 'queued' ? 'No connection: saved on this phone, will send when it is back' : 'Saved ✓')
    if (r !== 'queued') await load()
  }
  const log = fn => async () => {
    setBusy(true)
    try { await fn(); flash('Saved ✓'); await load() } catch (e) { setError(e.message || 'Could not save') } finally { setBusy(false) }
  }
  const add = body => async () => {
    setBusy(true)
    try { setError(''); await afterSave(await saveEntry(body)) } catch (e) { setError(e.message || 'Could not save') } finally { setBusy(false) }
  }
  const hide = id => async () => {
    setBusy(true)
    try {
      await daily.babyHide(id); await load()
      setUndo(u => [...u.filter(x => x !== id), id])
      clearTimeout(undoT.current[id])
      undoT.current[id] = setTimeout(() => setUndo(u => u.filter(x => x !== id)), 5000)
    } catch (e) { setError(e.message || 'Could not hide') } finally { setBusy(false) }
  }
  const undoHide = async id => {
    setUndo(u => u.filter(x => x !== id)); clearTimeout(undoT.current[id])
    try { await daily.babyRestore(id); await load() } catch (e) { setError(e.message || 'Could not undo') }
  }

  const startTimer = side => {
    const t = { side, start: Date.now() }
    localStorage.setItem(TIMER_KEY, JSON.stringify(t)); setTimer(t); setTick(Date.now())
  }
  const clearTimer = () => { localStorage.removeItem(TIMER_KEY); setTimer(null) }
  const stopTimer = async () => {
    const t = timer; if (!t) return
    const minutes = Math.max(1, Math.round((Date.now() - t.start) / 60000))
    setBusy(true)
    try {
      await afterSave(await saveEntry({ kind: 'feed', side: t.side, minutes, at: new Date(t.start).toISOString() }))
      clearTimer()
    } catch (e) { setError(e.message || 'Could not save') } finally { setBusy(false) }
  }

  if (!s) return <section className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 p-4 mb-3 text-charcoal-500">{error || 'Loading baby log…'}</section>

  const lf = s.last_feed, ld = s.last_diaper, nf = s.next_feed
  return (
    <section data-testid="baby-card" className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900 p-3 mb-3">
      <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">Baby</h2>
      {error && <p className="text-sm text-red-500 mb-2">{error}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Stat label="Last feed">
          {lf ? <>{lf.ago} ago<div className="text-sm font-semibold text-orange-500">{lf.side === 'bottle' ? `Bottle${lf.oz ? ` ${lf.oz} oz` : ''}` : `${lf.side === 'L' ? 'Left' : 'Right'}${lf.minutes ? ` · ${fmtMin(lf.minutes)}` : ''}`}</div></> : '—'}
        </Stat>
        <Stat label="Next feed around">
          {nf ? <>{nf.local_time}<div className={`text-sm font-semibold ${nf.overdue ? 'text-red-400' : 'text-charcoal-500'}`}>{nf.overdue ? 'due now' : `in ${fmtMin(nf.in_minutes)}`}{lf?.next_side ? ` · ${lf.next_side === 'L' ? 'Left' : 'Right'} next` : ''}</div></> : <span className="text-charcoal-500 text-base">after 2 feeds</span>}
        </Stat>
        <Stat label="Last diaper">
          {ld ? <>{ld.ago} ago<div className="text-sm font-semibold text-orange-500">{DIAPER[ld.diaper]}</div></> : '—'}
        </Stat>
        <Stat label={s.sleeping ? 'Asleep now' : 'Sleep today'}>
          {s.sleeping ? <>{fmtMin(s.sleeping.minutes)}<div className="text-sm font-semibold text-orange-500">{s.sleep_today} today</div></> : s.sleep_today}
        </Stat>
      </div>

      <p className="mt-2 text-sm" data-testid="baby-counts">
        Wet <b>{s.wet_today}</b> · Dirty <b>{s.dirty_today}</b> · Feeds <b>{s.feeds_today}</b>
        {s.pumps_today > 0 && <> · Pumped <b>{s.pumped_oz_today} oz</b></>}
        {s.tummy_today_minutes > 0 && <> · Tummy <b>{s.tummy_today_minutes} min</b></>}
      </p>

      {timer ? (
        <div data-testid="feed-timer" className="mt-3 rounded-xl border-2 border-orange-500 p-3 text-center">
          <div className="text-xs tracking-widest uppercase text-charcoal-500">Feeding · {SIDE[timer.side]}</div>
          <div className="text-4xl font-bold tabular-nums my-1" aria-live="off">{`${Math.floor((tick - timer.start) / 60000)}:${String(Math.floor(((tick - timer.start) % 60000) / 1000)).padStart(2, '0')}`}</div>
          <div className="grid grid-cols-3 gap-2 mt-2">
            <button type="button" onClick={clearTimer} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700 text-sm`}>Cancel</button>
            <button type="button" disabled={busy} onClick={stopTimer} className={`${BTN} col-span-2 bg-orange-500 text-on-accent`}>Stop &amp; save</button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-2 mt-3">
          {['L', 'R'].map(side => {
            const next = lf?.next_side === side
            return (
              <button key={side} type="button" disabled={busy} onClick={add({ kind: 'feed', side })} className={`${BTN} bg-orange-500 text-on-accent ${next ? 'ring-2 ring-offset-2 ring-orange-300 dark:ring-offset-charcoal-900' : ''}`}>
                Feed {SIDE[side]}{next && <span className="block text-[11px] font-semibold leading-none opacity-90">next side</span>}
              </button>
            )
          })}
          <button type="button" disabled={busy} onClick={add({ kind: 'feed', side: 'bottle' })} className={`${BTN} bg-orange-500 text-on-accent`}>Bottle</button>
          <button type="button" onClick={() => startTimer(lf?.next_side || 'L')} className={`${BTN} col-span-3 bg-charcoal-200 dark:bg-charcoal-700`}>⏱ Time a feed · {SIDE[lf?.next_side || 'L']} side</button>
          <button type="button" onClick={() => startTimer(lf?.next_side === 'L' ? 'R' : 'L')} className="col-span-3 -mt-1 min-h-[44px] text-sm text-charcoal-500 underline">Start the {SIDE[lf?.next_side === 'L' ? 'R' : 'L']} side instead</button>
        </div>
      )}
      <div className="grid grid-cols-3 gap-2 mt-2">
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'wet' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Wet</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'dirty' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Dirty</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'both' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700 text-sm`}>Wet + dirty</button>
        <button type="button" disabled={busy} onClick={log(daily.babySleep)} className={`${BTN} ${s.sleeping ? 'bg-green-700 text-white' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{s.sleeping ? 'Wake' : 'Sleep'}</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'pump', side: 'both' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Pump</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'tummy', minutes: 5 })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700 text-sm`}>Tummy 5 min</button>
      </div>
      {(notice || waiting > 0) && (
        <p role="status" data-testid="baby-notice" className={`mt-2 text-sm font-semibold ${waiting > 0 ? 'text-orange-500' : 'text-green-600'}`}>
          {notice}{waiting > 0 && !notice.includes('phone') && ` ${waiting} waiting to send (kept on this phone)`}
        </p>
      )}
      <div className="grid grid-cols-2 gap-2 mt-2">
        <button type="button" onClick={() => { setEditing(null); setPanel(panel === 'form' ? '' : 'form') }} className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 min-h-[44px] py-2.5 text-sm font-semibold">Log with details</button>
        <button type="button" onClick={() => setPanel(panel === 'profile' ? '' : 'profile')} className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 min-h-[44px] py-2.5 text-sm font-semibold">Baby profile</button>
      </div>
      <button type="button" onClick={() => setPanel(panel === 'health' ? '' : 'health')} className="mt-2 w-full min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2.5 text-sm font-semibold">Health · growth · visits · firsts</button>
      <div ref={panelRef} className="scroll-mt-16">
        {panel === 'health' && <BabyHealth />}
        {panel === 'form' && <BabyForm entry={editing} onDone={r => { setPanel(''); setEditing(null); afterSave(r || 'saved') }} />}
        {panel === 'profile' && <BabyProfile />}
      </div>

      <button type="button" onClick={() => setShowLog(v => !v)} className="mt-3 min-h-[44px] text-sm text-charcoal-500 underline">
        {showLog ? 'Hide recent' : 'Recent entries'}
      </button>
      {showLog && (
        <ul className="mt-2 text-sm divide-y divide-charcoal-200 dark:divide-charcoal-800">
          {recent.length === 0 && <li className="py-2 text-charcoal-500">Nothing logged yet.</li>}
          {recent.map(e => (
            <li key={e.id} className="py-1 flex items-center gap-1">
              <span className="flex-1 min-w-0">
                <b>{dayLabel(e.local_time)}</b>{' '}
                {e.kind === 'pump' && `Pump ${e.side === 'both' ? 'both' : e.side}${e.oz ? ` ${e.oz} oz` : ''}`}
                {e.kind === 'tummy' && `Tummy time ${e.minutes} min`}
                {e.kind === 'feed' && (e.side === 'bottle' ? `Bottle${e.oz ? ` ${e.oz} oz` : ''}${e.milk ? ` ${e.milk}` : ''}` : `Feed ${SIDE[e.side] || e.side}${e.minutes ? ` ${fmtMin(e.minutes)}` : ''}`)}
                {e.kind === 'diaper' && `Diaper ${e.diaper === 'both' ? 'wet + dirty' : e.diaper}${e.note ? ` (${e.note})` : ''}`}
                {e.kind === 'sleep' && (e.end_at ? 'Slept' : 'Sleeping')}
                {e.kind === 'note' && e.note}
                <span className="text-charcoal-500"> · {e.by}</span>
              </span>
              <button type="button" aria-label="Edit this entry" className="text-charcoal-500 min-h-[44px] min-w-[44px] text-lg" onClick={() => { setEditing(e); setPanel('form') }}>✎</button>
              <button type="button" aria-label="Hide this entry" className="text-charcoal-500 min-h-[44px] min-w-[44px] text-lg" disabled={busy} onClick={hide(e.id)}>✕</button>
            </li>
          ))}
        </ul>
      )}
      {showLog && recent.length >= limit && limit < 60 && (
        <button type="button" onClick={() => setLimit(l => l + 20)} className="mt-1 w-full min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 text-sm font-semibold">Show more</button>
      )}
      {undo.map((id, i) => (
        <div key={id} role="status" data-testid="baby-undo" style={{ bottom: `${5 + i * 3.5}rem` }} className="fixed left-3 right-3 z-50 mx-auto max-w-md flex items-center justify-between gap-3 rounded-xl bg-charcoal-900 dark:bg-charcoal-100 text-white dark:text-charcoal-900 px-4 py-2 shadow-lg">
          <span className="text-sm">Entry hidden</span>
          <button type="button" onClick={() => undoHide(id)} className="min-h-[44px] min-w-[44px] px-3 font-bold text-orange-400 dark:text-orange-600">Undo</button>
        </div>
      ))}
    </section>
  )
}
