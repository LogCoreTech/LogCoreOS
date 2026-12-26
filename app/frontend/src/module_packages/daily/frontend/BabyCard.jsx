import { useCallback, useEffect, useRef, useState } from 'react'
import { daily } from './api'
import BabyProfile from './BabyProfile'
import BabyForm from './BabyForm'
import BabyHealth from './BabyHealth'
import { dayLabel, fmtMin, nightActive } from './babyUtil'
import { flushQueue, pendingEntries, saveEntry, saveSleepToggle, takeDuplicate } from './babyQueue'

// Baby card on Today: built to read at 3 AM (big text, one tap per log).
// Shared by the whole family; every entry records who logged it.

const DIAPER = { wet: 'Wet', dirty: 'Dirty', both: 'Wet + dirty' }

function Stat({ label, children, night }) {
  return (
    <div className={`rounded-xl px-2.5 py-2 ${night ? 'bg-neutral-900' : 'bg-charcoal-100 dark:bg-charcoal-800'}`}>
      <div className="text-[11px] tracking-widest uppercase text-charcoal-500">{label}</div>
      <div className="text-xl font-bold leading-tight">{children}</div>
    </div>
  )
}

const BTN = 'rounded-xl font-bold text-base py-3 min-h-[48px] active:scale-[0.97] disabled:opacity-50'
const NIGHT_KEY = 'baby-night-v1'
const NIGHT_NEXT = { off: 'on', on: 'auto', auto: 'off' }
const NIGHT_LABEL = { off: '🌙 Night: off', on: '🌙 Night: on', auto: '🌙 Night: auto' }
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
  const [nightMode, setNightMode] = useState(() => { try { return localStorage.getItem(NIGHT_KEY) || 'off' } catch { return 'off' } })
  const [clock, setClock] = useState(() => new Date())
  const panelRef = useRef(null)
  const noticeT = useRef(null)
  const undoT = useRef({})
  const [twin, setTwin] = useState(null)         // the other parent logged the same thing a moment ago
  const twinT = useRef(null)

  const load = useCallback(async () => {
    try {
      const [card, list] = await Promise.all([daily.baby(), daily.babyEntries(limit)])
      setS(card); setRecent(list.entries); setError('')
    } catch (e) { if (pendingEntries().length === 0) setError(e.message || 'Could not load the baby log') }
  }, [limit])
  // Both parents log from their own phones: look again every 15 s and the moment this phone wakes up.
  useEffect(() => {
    load()
    const t = setInterval(load, 15000)
    const wake = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', wake); window.addEventListener('focus', wake)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', wake); window.removeEventListener('focus', wake) }
  }, [load])
  // when the card closes, no timer may fire on an unmounted card
  useEffect(() => () => { clearTimeout(noticeT.current); Object.values(undoT.current).forEach(clearTimeout); clearTimeout(twinT.current) }, [])

  useEffect(() => { const t = setInterval(() => setClock(new Date()), 60000); return () => clearInterval(t) }, [])
  const night = nightActive(nightMode, clock)
  const cycleNight = () => {
    const n = NIGHT_NEXT[nightMode] || 'off'
    try { localStorage.setItem(NIGHT_KEY, n) } catch { /* private mode: fine for this visit */ }
    setNightMode(n)
  }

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
    const d = r === 'queued' ? null : takeDuplicate()
    setTwin(d)
    flash(r === 'queued' ? 'No connection: saved on this phone, will send when it is back' : 'Saved ✓')
    if (d) { clearTimeout(twinT.current); twinT.current = setTimeout(() => setTwin(null), 15000) }
    if (r !== 'queued') await load()
  }
  const toggleSleep = async () => {
    setBusy(true)
    try { setError(''); await afterSave(await saveSleepToggle()) } catch (e) { setError(e.message || 'Could not save') } finally { setBusy(false) }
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

  const undoTwin = async () => {
    const d = twin; if (!d) return
    setTwin(null)
    try { await daily.babyHide(d.mine); await load(); flash('Mine hidden ✓') } catch (e) { setError(e.message || 'Could not undo') }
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
  const ls = s.last_sleep, ww = s.wake_window
  const pendingSleeps = pendingEntries().filter(x => x.op === 'sleep').length
  const asleep = !!s.sleeping !== (pendingSleeps % 2 === 1) // a Sleep/Wake tap still waiting to send counts
  const BT = night ? BTN.replace('min-h-[48px]', 'min-h-[60px]').replace('text-base', 'text-lg') : BTN
  const pri = night ? 'bg-amber-900 text-amber-50' : 'bg-orange-500 text-on-accent'
  const sec = night ? 'bg-neutral-800 text-amber-100' : 'bg-charcoal-200 dark:bg-charcoal-700'
  const acc = night ? 'text-amber-600' : 'text-orange-500'
  return (
    <section data-testid="baby-card" className={`rounded-2xl border p-3 mb-3 ${night ? 'border-amber-950 bg-black text-amber-100' : 'border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900'}`}>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-xs tracking-widest uppercase text-charcoal-500">Baby</h2>
        <button type="button" data-testid="night-toggle" onClick={cycleNight} aria-label={`Night mode ${nightMode}. Tap to change`} className={`min-h-[44px] px-3 rounded-xl text-sm font-semibold ${night ? 'bg-neutral-800 text-amber-100' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{NIGHT_LABEL[nightMode]}</button>
      </div>
      {error && <p className="text-sm text-red-500 mb-2">{error}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Stat night={night} label="Last feed">
          {lf ? <>{lf.ago} ago<div className={`text-sm font-semibold ${acc}`}>{lf.side === 'bottle' ? `Bottle${lf.oz ? ` ${lf.oz} oz` : ''}` : `${lf.side === 'L' ? 'Left' : 'Right'}${lf.minutes ? ` · ${fmtMin(lf.minutes)}` : ''}`}</div></> : '—'}
        </Stat>
        <Stat night={night} label="Next feed around">
          {nf ? <>{nf.local_time}<div className={`text-sm font-semibold ${nf.overdue ? 'text-red-400' : 'text-charcoal-500'}`}>{nf.overdue ? 'due now' : `in ${fmtMin(nf.in_minutes)}`}{lf?.next_side ? ` · ${lf.next_side === 'L' ? 'Left' : 'Right'} next` : ''}</div></> : <span className="text-charcoal-500 text-base">after 2 feeds</span>}
        </Stat>
        <Stat night={night} label="Last diaper">
          {ld ? <>{ld.ago} ago<div className={`text-sm font-semibold ${acc}`}>{DIAPER[ld.diaper]}</div></> : '—'}
        </Stat>
        <Stat night={night} label={s.sleeping ? 'Asleep now' : 'Sleep today'}>
          {s.sleeping ? <>{fmtMin(s.sleeping.minutes)}<div className={`text-sm font-semibold ${acc}`}>{s.sleep_today} today</div></> : <>{s.sleep_today}{ls && <div className={`text-sm font-semibold ${acc}`}>last sleep {fmtMin(ls.minutes)}</div>}</>}
        </Stat>
      </div>

      {ww && !asleep && (
        <p data-testid="wake-window" className={`mt-2 rounded-xl px-3 py-2 text-sm ${night ? 'bg-neutral-900' : 'bg-charcoal-100 dark:bg-charcoal-800'}`}>
          <b>Next nap about {ww.next_nap_local}</b> <span className="text-charcoal-500">(estimate)</span>
          <span className="block text-xs text-charcoal-500">Awake {fmtMin(ls.awake_minutes)} so far. At {ww.age_weeks} weeks babies are usually awake {ww.window_minutes[0]}–{ww.window_minutes[1]} min between sleeps; every baby differs, so watch for sleepy signs.</span>
        </p>
      )}

      {(!s.newborn || s.pumps_today > 0 || s.tummy_today_minutes > 0) && <p className="mt-2 text-sm" data-testid="baby-counts">
        {!s.newborn && <>Wet <b>{s.wet_today}</b> · Dirty <b>{s.dirty_today}</b> · Feeds <b>{s.feeds_today}</b></>}
        {s.pumps_today > 0 && <> · Pumped <b>{s.pumped_oz_today} oz</b></>}
        {s.tummy_today_minutes > 0 && <> · Tummy <b>{s.tummy_today_minutes} min</b></>}
      </p>}

      {s.newborn && (
        <div data-testid="newborn-block" className={`mt-2 rounded-xl px-3 py-2 text-sm ${night ? 'bg-neutral-900' : 'bg-charcoal-100 dark:bg-charcoal-800'}`}>
          <div className="flex items-baseline justify-between">
            <b>Day {s.newborn.day} of life</b>
            <span className="text-xs text-charcoal-500">{s.newborn.partial ? `${s.newborn.hours_old} h old · so far` : 'last 24 h'}</span>
          </div>
          <div className="grid grid-cols-3 gap-2 mt-1 text-center">
            {s.newborn.rows.map(r => (
              <div key={r.label} data-testid={`newborn-${r.label.toLowerCase()}`}>
                <div className={`text-lg font-bold tabular-nums ${r.ok || s.newborn.partial ? '' : acc}`}>{r.have}<span className="block text-xs font-semibold text-charcoal-500">{s.newborn.partial ? `usual ${r.want}+/day` : `usual ${r.want}+`}</span></div>
                <div className="text-[11px] tracking-widest uppercase text-charcoal-500">{r.label}{r.ok && !s.newborn.partial ? ' ✓' : ''}</div>
              </div>
            ))}
          </div>
          {s.newborn.tips.map(t => <p key={t} className="mt-1 text-xs text-charcoal-500">{t}</p>)}
          <p className="mt-1 text-[11px] text-charcoal-500">{s.newborn.note}</p>
        </div>
      )}

      {timer ? (
        <div data-testid="feed-timer" className="mt-3 rounded-xl border-2 border-orange-500 p-3 text-center">
          <div className="text-xs tracking-widest uppercase text-charcoal-500">Feeding · {SIDE[timer.side]}</div>
          <div className="text-4xl font-bold tabular-nums my-1" aria-live="off">{`${Math.floor((tick - timer.start) / 60000)}:${String(Math.floor(((tick - timer.start) % 60000) / 1000)).padStart(2, '0')}`}</div>
          <div className="grid grid-cols-3 gap-2 mt-2">
            <button type="button" onClick={clearTimer} className={`${BT} ${sec} text-sm`}>Cancel</button>
            <button type="button" disabled={busy} onClick={stopTimer} className={`${BT} col-span-2 ${pri}`}>Stop &amp; save</button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-2 mt-3">
          {['L', 'R'].map(side => {
            const next = lf?.next_side === side
            return (
              <button key={side} type="button" disabled={busy} onClick={add({ kind: 'feed', side })} className={`${BT} ${pri} ${next ? 'ring-2 ring-offset-2 ring-orange-300 dark:ring-offset-charcoal-900' : ''}`}>
                Feed {SIDE[side]}{next && <span className="block text-[11px] font-semibold leading-none opacity-90">next side</span>}
              </button>
            )
          })}
          <button type="button" disabled={busy} onClick={add({ kind: 'feed', side: 'bottle' })} className={`${BT} ${pri}`}>Bottle</button>
          <button type="button" onClick={() => startTimer(lf?.next_side || 'L')} className={`${BT} col-span-3 ${sec}`}>⏱ Time a feed · {SIDE[lf?.next_side || 'L']} side</button>
          <button type="button" onClick={() => startTimer(lf?.next_side === 'L' ? 'R' : 'L')} className="col-span-3 -mt-1 min-h-[44px] text-sm text-charcoal-500 underline">Start the {SIDE[lf?.next_side === 'L' ? 'R' : 'L']} side instead</button>
        </div>
      )}
      <div className="grid grid-cols-3 gap-2 mt-2">
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'wet' })} className={`${BT} ${sec}`}>Wet</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'dirty' })} className={`${BT} ${sec}`}>Dirty</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'both' })} className={`${BT} ${sec} text-sm`}>Wet + dirty</button>
        <button type="button" disabled={busy} onClick={toggleSleep} className={`${BT} ${asleep ? (night ? 'bg-green-900 text-green-100' : 'bg-green-700 text-white') : sec}`}>{asleep ? 'Wake' : 'Sleep'}</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'pump', side: 'both' })} className={`${BT} ${sec}`}>Pump</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'tummy', minutes: 5 })} className={`${BT} ${sec} text-sm`}>Tummy 5 min</button>
      </div>
      {(notice || waiting > 0) && (
        <p role="status" data-testid="baby-notice" className={`mt-2 text-sm font-semibold ${waiting > 0 ? acc : 'text-green-600'}`}>
          {notice}{waiting > 0 && !notice.includes('phone') && ` ${waiting} waiting to send (kept on this phone)`}
        </p>
      )}
      {twin && (
        <div role="status" data-testid="baby-twin" className={`mt-2 flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm ${night ? 'bg-neutral-900' : 'bg-amber-100 dark:bg-amber-950'}`}>
          <span>{twin.by} logged the same {twin.seconds < 5 ? 'just now' : `${twin.seconds} s ago`}. Both are kept.</span>
          <button type="button" onClick={undoTwin} className="min-h-[44px] px-3 font-bold underline">Hide mine</button>
        </div>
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
                {e.kind === 'sleep' && (e.end_at ? `Slept ${fmtMin(e.duration_minutes)}` : 'Sleeping')}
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
