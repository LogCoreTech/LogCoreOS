import { useEffect, useRef, useState } from 'react'
import { daily } from './api'
import { newEntryId } from './babyUtil'
import { saveEntry } from './babyQueue'
import { amountBody } from './feedUnit'
import { FeedNotes } from './feedNotes'
import { useAuth } from '../../../lib/auth'
import { shownAmount } from './feedUnit'

// The feed flow (round 2): ONE big Start feed button. Left / Right / Bottle are choices on the running
// timer. Stop opens a finish sheet that depends on the type. The timer lives on the server, so the
// other parent's phone sees it, can switch the side and can stop it. A timer left running stops itself on the
// server after the limit (45 min, set in the baby profile) and is saved marked 'stopped automatically'.

const NAME = { L: 'Left', R: 'Right', bottle: 'Bottle' }

// Family-only: these two helpers get a "Log a feed" button instead of the feed timer (owner 2026-12-29: "No timer
// seems better"; they kept forgetting to stop it and add details). Anthony and the other parent keep the timer.
const NO_TIMER = ['andrea', 'jaylin']
const LAST_KEY = 'baby-last-bottle-v1' // { amt, unit, milk } of the last bottle logged on this phone
const readLast = () => { try { return JSON.parse(localStorage.getItem(LAST_KEY)) || {} } catch { return {} } }

function mmss(ms) {
  const t = Math.max(0, Math.floor(ms / 1000))
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`
}

// the suggested next side: a thick white ring with a dark gap (visible on the orange running button) plus a 'NEXT' tag
const NEXT = 'ring-4 ring-offset-4 ring-charcoal-900 ring-offset-white dark:ring-white dark:ring-offset-charcoal-900'

function Chip({ on, onClick, children, cls, testid, big, next }) {
  return (
    <button type="button" data-testid={testid} aria-pressed={on} onClick={onClick}
      className={`relative rounded-xl font-bold ${big ? 'min-h-[60px] text-base min-[360px]:text-lg' : 'min-h-[52px] text-base'} px-1 min-[360px]:px-2 active:scale-[0.97] ${on ? cls.on : cls.off} ${next ? NEXT : ''}`} data-next={next ? 'true' : undefined}>{children}{next && <span data-testid="next-tag" className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-charcoal-900 text-white dark:bg-white dark:text-charcoal-900 px-2 text-[10px] leading-4 font-extrabold tracking-wider">NEXT</span>}</button>
  )
}

// amount control in the family's unit: quick chips, -1 / +1 (oz: 0.25) and a number that can be typed exactly
const CHIPS = { ml: [5, 10, 15, 20, 30], oz: [0.5, 1, 2, 3, 4] }
function Amount({ label, value, setValue, unit, cls, chips }) {
  const step = unit === 'ml' ? 1 : 0.25
  const n = Number(value) || 0
  const set = v => setValue(Math.max(0, Math.round(v * 100) / 100))
  const type = e => { const t = e.target.value.replace(',', '.'); if (/^\d*\.?\d*$/.test(t)) setValue(t === '' ? 0 : t) }
  return (
    <div className="mt-2">
      <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">{label}</div>
      <div className="grid grid-cols-5 gap-1.5" role="group" aria-label={`${label} quick amounts`}>
        {(chips || CHIPS[unit]).map(c => (
          <button key={c} type="button" data-testid={`chip-${c}`} aria-pressed={n === c} onClick={() => set(c)}
            className={`min-h-[44px] rounded-xl text-base font-bold ${n === c ? cls.on : cls.off}`}>{c}</button>
        ))}
      </div>
      <div className="grid grid-cols-[64px_1fr_64px] gap-2 items-center mt-1.5">
        <button type="button" aria-label={`Less ${label}`} data-testid="amount-minus" onClick={() => set(n - step)} className={`min-h-[56px] rounded-xl text-xl font-bold ${cls.off}`}>−{step}</button>
        <label className="flex items-baseline justify-center gap-1 min-w-0">
          <input aria-label={`${label} (${unit})`} data-testid="amount" inputMode="decimal" value={value === 0 ? '0' : value} onChange={type} onFocus={e => e.target.select()}
            className="w-full min-w-0 text-center text-3xl font-bold tabular-nums bg-transparent" />
          <span className="text-base font-semibold text-charcoal-500">{unit}</span>
        </label>
        <button type="button" aria-label={`More ${label}`} data-testid="amount-plus" onClick={() => set(n + step)} className={`min-h-[56px] rounded-xl text-xl font-bold ${cls.off}`}>+{step}</button>
      </div>
    </div>
  )
}

// The fields of the finish sheet, by type. `f` is the form state, `set` merges into it.
function Fields({ breast, bottle, f, set, unit, cls }) {
  return (
    <div data-testid="finish-fields">
      {breast && (
        <>
          <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">How did it go?</div>
          <div className="grid grid-cols-3 gap-2">
            <Chip cls={cls} on={f.outcome === 'well'} onClick={() => set({ outcome: 'well' })} testid="oc-well">Fed well</Chip>
            <Chip cls={cls} on={f.outcome === 'little'} onClick={() => set({ outcome: 'little' })} testid="oc-little">Fed a little</Chip>
            <Chip cls={cls} on={f.outcome === 'none'} onClick={() => set({ outcome: 'none' })} testid="oc-none">Didn’t latch</Chip>
          </div>
          {!bottle && (
            <label className="mt-2 flex items-center gap-3 min-h-[52px] text-base font-semibold">
              <input type="checkbox" className="w-6 h-6" checked={f.thenBottle} onChange={e => set({ thenBottle: e.target.checked })} data-testid="then-bottle" />
              Then a bottle
            </label>
          )}
        </>
      )}
      {(bottle || (breast && f.thenBottle)) && (
        <div className={breast ? 'mt-1' : ''}>
          {!breast && (
            <>
              <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">How did it go?</div>
              <div className="grid grid-cols-3 gap-2">
                <Chip cls={cls} on={f.outcome === 'finished'} onClick={() => set({ outcome: 'finished' })} testid="oc-finished">Finished</Chip>
                <Chip cls={cls} on={f.outcome === 'left_some'} onClick={() => set({ outcome: 'left_some' })} testid="oc-left">Left some</Chip>
                <Chip cls={cls} on={f.outcome === 'refused'} onClick={() => set({ outcome: 'refused' })} testid="oc-refused">Refused</Chip>
              </div>
            </>
          )}
          {f.outcome !== 'refused' && (
            <>
              <Amount label="Amount" value={f.amount} setValue={v => set({ amount: v })} unit={unit} cls={cls} />
              <div className="grid grid-cols-2 gap-2 mt-2">
                <Chip cls={cls} on={f.milk === 'formula'} onClick={() => set({ milk: 'formula' })} testid="milk-formula">Formula</Chip>
                <Chip cls={cls} on={f.milk === 'breastmilk'} onClick={() => set({ milk: 'breastmilk' })} testid="milk-pumped">Pumped milk</Chip>
              </div>
              {!breast && f.outcome === 'left_some' && <Amount label="Left over" value={f.left} setValue={v => set({ left: v })} unit={unit} cls={cls} />}
            </>
          )}
        </div>
      )}
      <FeedNotes note={f.note} tags={f.tags} onNote={v => set({ note: v })} onTags={v => set({ tags: v })} cls={cls} />
    </div>
  )
}

const blank = () => ({ outcome: '', thenBottle: false, amount: 0, left: 0, milk: 'formula', note: '', tags: [] })

// what the finish sheet may send; null while a required pick is missing
function body(f, breast, bottle, unit) {
  const withBottle = bottle || (breast && f.thenBottle)
  const refused = f.outcome === 'refused'
  const out = { outcome: f.outcome, note: (f.note || '').trim(), tags: f.tags || [] }
  if (withBottle && !refused) {
    Object.assign(out, amountBody(Number(f.amount), unit)); out.milk = f.milk
    if (!breast && f.outcome === 'left_some') Object.assign(out, amountBody(Number(f.left), unit, 'left_oz'))
  }
  return out
}
const ready = (f, breast, bottle) => {
  if (!f.outcome) return false
  const withBottle = bottle || (breast && f.thenBottle)
  return !withBottle || f.outcome === 'refused' || Number(f.amount) > 0
}

// `helper`: a helper (Guest) account can't change family settings (unit, Feeding from); the server refuses them.
export default function FeedFlow({ s, night, BT, pri, sec, onSaved, setError, load, helper = false }) {
  const unit = s.unit === 'oz' ? 'oz' : 'ml'  // the family's unit, kept on the server
  const { user } = useAuth()
  const noTimer = NO_TIMER.includes(String(user?.name || '').trim().split(/\s+/)[0].toLowerCase())
  const [busy, setBusy] = useState(false)
  const [sheet, setSheet] = useState(null) // null | 'finish' | 'earlier' | 'quick'
  const [cancelAsk, setCancelAsk] = useState(false)
  const [keepGoing, setKeepGoing] = useState(0) // minute mark the "Still feeding?" was waved off at
  const [f, setF] = useState(blank)
  const [stoppedAt, setStoppedAt] = useState(null) // the real Stop tap, sent with Save
  const [tick, setTick] = useState(() => Date.now())
  const [skew, setSkew] = useState(0)
  const [ago, setAgo] = useState(10)
  const [eSide, setESide] = useState('L')
  const [eMin, setEMin] = useState(10)
  const [qAgo, setQAgo] = useState(0) // quick sheet: the feed ended this many minutes ago (0 = just now)
  const [qBase, setQBase] = useState(0) // quick sheet: the last bottle amount the chips sit around
  const tm = s.feed_timer
  const limit = tm?.limit_minutes || 45
  const cancelling = useRef(false) // this phone threw the feed away: nothing was saved, so no 'stopped by itself'
  const lastTm = useRef(null) // the timer this phone last saw running (its id, if it stops by itself)
  const [autoMsg, setAutoMsg] = useState('')
  const set = p => setF(x => ({ ...x, ...p }))
  const nextSide = s.next_side ?? s.last_feed?.next_side
  const sideMode = s.feed_side_mode || 'both'
  const setSideMode = m => run(async () => { await daily.babySaveProfile({ feed_side_mode: m }); await load() })
  const cls = night ? { on: 'bg-amber-900 text-amber-50 ring-2 ring-amber-600', off: 'bg-neutral-800 text-amber-100' } : { on: 'bg-orange-500 text-on-accent', off: 'bg-charcoal-200 dark:bg-charcoal-700' }
  const setUnit = u => run(async () => { await daily.babySaveProfile({ feed_unit: u }); set({ amount: 0, left: 0 }); await load() })

  useEffect(() => { if (s.now) setSkew(Date.parse(s.now) - Date.now()) }, [s.now])
  useEffect(() => { if (!tm) return undefined; const t = setInterval(() => setTick(Date.now()), 1000); return () => clearInterval(t) }, [tm])
  // The timer is gone while we watched it. Past the limit the server stopped it itself and saved the feed:
  // answers typed in an open finish sheet go onto that entry; otherwise just say so. (Or the other phone stopped it.)
  useEffect(() => {
    if (tm) { lastTm.current = { id: tm.id, started: Date.parse(tm.started_at), limit: tm.limit_minutes || 45, breast, bottle }; return }
    const lt = lastTm.current
    if (!lt) return
    lastTm.current = null
    const auto = !cancelling.current && Date.now() + skew - lt.started >= lt.limit * 60000 - 20000
    cancelling.current = false
    if (auto) setAutoMsg(`The feed stopped by itself after ${lt.limit} min and was saved. Fix the end time in Recent entries if it ended sooner.`)
    if (sheet === 'finish') {
      setSheet(null)
      // with no outcome picked yet, the typed note and tags still go onto the auto-stopped entry (server _fill_auto)
      const hasText = (f.note || '').trim() || (f.tags || []).length
      if (auto && !busy && (f.outcome || hasText)) {
        const b = f.outcome ? body(f, lt.breast, lt.bottle, unit) : { note: (f.note || '').trim(), tags: f.tags || [] }
        run(async () => { await daily.timerStop({ timer_id: lt.id, ...b }); await onSaved('saved') })
      }
    }
  }, [tm]) // eslint-disable-line react-hooks/exhaustive-deps
  // the limit passed on this phone: ask the server now (it closes the feed) instead of waiting for the next refresh
  const askedAt = useRef('')
  useEffect(() => {
    if (!tm || askedAt.current === tm.id) return
    if (Date.now() + skew - Date.parse(tm.started_at) >= limit * 60000 + 1000) { askedAt.current = tm.id; load() }
  }, [tick]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = async fn => {
    setBusy(true)
    try { setError(''); await fn() } catch (e) { setError(e.message || 'Could not save'); await load() } finally { setBusy(false) }
  }
  const start = () => run(async () => { setAutoMsg(''); await daily.timerStart({ timer_id: newEntryId() }); await load() })
  const switchTo = type => run(async () => { await daily.timerSwitch({ type, timer_id: tm.id }); await load() })
  const cancel = () => run(async () => { cancelling.current = true; try { await daily.timerCancel({ timer_id: tm.id }) } catch (e) { cancelling.current = false; throw e } setCancelAsk(false); await load() })

  // the finish sheet mirrors the server: a last side held under 20 s (with one before it) was a mis-tap
  const segsAll = tm ? tm.segments : []
  const openFinish = () => { setStoppedAt(new Date(Date.now() + skew).toISOString()); setF({ ...blank(), thenBottle: false }); setSheet('finish') }
  const stop = () => run(async () => {
    await daily.timerStop({ timer_id: tm.id, stopped_at: stoppedAt || undefined, ...body(f, breast, bottle, unit) })
    setSheet(null); await onSaved('saved')
  })

  const nowMs = (sheet === 'finish' && stoppedAt) ? Date.parse(stoppedAt) : tick + skew
  const elapsed = tm ? nowMs - Date.parse(tm.started_at) : 0
  const blip = sheet === 'finish' && segsAll.length > 1 && nowMs - Date.parse(segsAll[segsAll.length - 1].at) < 20000
  const segs = blip ? segsAll.slice(0, -1) : segsAll
  const endMs = blip ? Date.parse(segsAll[segsAll.length - 1].at) : nowMs
  const types = [...new Set(segs.map(x => x.type))]
  const breast = types.some(x => x !== 'bottle')
  const bottle = types.includes('bottle')
  const live = {}
  segs.forEach((sg, i) => {
    const a = Date.parse(sg.at), b = i + 1 < segs.length ? Date.parse(segs[i + 1].at) : endMs
    live[sg.type] = (live[sg.type] || 0) + Math.max(0, b - a)
  })
  const longMin = Math.floor(elapsed / 60000)
  const askAt = Math.max(10, limit - 10) // 'Still feeding?' shows 10 min before the auto-stop (never before minute 10)
  const still = tm && longMin >= askAt && (keepGoing === 0 || longMin >= keepGoing + 10) && !sheet

  const startEarlier = () => { setF(blank()); setAgo(10); setESide(nextSide || 'L'); setEMin(10); setSheet('earlier') }
  const saveEarlier = () => run(async () => {
    const isBottle = eSide === 'bottle'
    const at = new Date(Date.now() - ago * 60000).toISOString()
    const b = body(f, !isBottle, isBottle, unit)
    const entry = { kind: 'feed', side: eSide, at, ...b }
    if (!isBottle) entry.minutes = eMin
    await onSaved(await saveEntry(entry)); setSheet(null)
  })

  // "Log a feed" (no-timer helpers): one sheet, last bottle pre-picked, one Save. Bottle is the default side.
  const openQuick = () => {
    const last = readLast(), lf = s.last_feed
    let base = last.unit === unit && last.amt > 0 ? Number(last.amt) : 0
    if (!base && lf && lf.oz) base = Number(shownAmount(lf, unit)) || 0
    if (!(base > 0)) base = unit === 'ml' ? 60 : 2
    setQBase(base); setQAgo(0); setESide('bottle'); setEMin(15)
    setF({ ...blank(), amount: base, milk: last.milk === 'breastmilk' ? 'breastmilk' : 'formula' })
    setSheet('quick')
  }
  const saveQuick = () => run(async () => {
    const isBottle = eSide === 'bottle'
    const at = new Date(Date.now() - (qAgo + (isBottle ? 0 : eMin)) * 60000).toISOString()
    const b = body({ ...f, outcome: isBottle ? 'finished' : 'well' }, !isBottle, isBottle, unit)
    const entry = { kind: 'feed', side: eSide, at, ...b }
    if (!isBottle) entry.minutes = eMin
    if ((isBottle || f.thenBottle) && Number(f.amount) > 0) { try { localStorage.setItem(LAST_KEY, JSON.stringify({ amt: Number(f.amount), unit, milk: f.milk })) } catch { /* private mode: no memory */ } }
    await onSaved(await saveEntry(entry)); setSheet(null)
  })

  // on a phone the sheet / timer can sit below the fold of a tall card: bring it into view when it opens
  const boxRef = useRef(null)
  const boxKey = sheet || (tm ? 'timer' : '')
  useEffect(() => {
    const el = boxRef.current
    if (boxKey && el && typeof el.scrollIntoView === 'function') {
      try { el.scrollIntoView({ block: 'center', behavior: 'smooth' }) } catch { /* old browser: stay put */ }
    }
  }, [boxKey])

  const unitToggle = helper ? null : (
    <button type="button" onClick={() => setUnit(unit === 'oz' ? 'ml' : 'oz')} className="min-h-[44px] px-3 text-sm underline text-charcoal-500" data-testid="unit-toggle">Amounts in {unit} (tap for {unit === 'oz' ? 'ml' : 'oz'}, for everyone)</button>
  )
  const panel = night ? 'bg-neutral-900' : 'bg-charcoal-100 dark:bg-charcoal-800'

  if (sheet === 'finish' && tm) {
    return (
      <div ref={boxRef} data-testid="finish-sheet" className="mt-3 rounded-xl border-2 border-orange-500 p-3">
        <div className="text-center text-sm text-charcoal-500 mb-2">
          {types.map(t => `${NAME[t]} ${Math.max(1, Math.round((live[t] || 0) / 60000))} min`).join(' · ')}
        </div>
        <Fields breast={breast} bottle={bottle} f={f} set={set} unit={unit} cls={cls} />
        <div className="flex justify-end">{unitToggle}</div>
        <div className="grid grid-cols-3 gap-2 mt-2 sticky bottom-0 z-10 -mx-3 px-3 pt-2 pb-2 rounded-b-xl bg-white dark:bg-charcoal-900" data-testid="finish-actions">
          <button type="button" onClick={() => setSheet(null)} className={`${BT} ${sec} text-sm`}>Back</button>
          <button type="button" data-testid="finish-save" disabled={busy || !ready(f, breast, bottle)} onClick={stop} className={`${BT} col-span-2 ${pri}`}>Save</button>
        </div>
        {!f.outcome && <p className="text-xs text-charcoal-500 text-center mt-1">Pick how it went to save.</p>}
      </div>
    )
  }
  if (sheet === 'quick' && noTimer && !tm) {
    const isBottle = eSide === 'bottle'
    const step = unit === 'ml' ? 5 : 0.5
    const chips = [-2, -1, 0, 1, 2].map(i => Math.round((qBase + i * step) * 100) / 100).filter(v => v > 0)
    const sides = ['bottle', ...['L', 'R'].filter(t => sideMode === 'both' || sideMode === t)]
    return (
      <div ref={boxRef} data-testid="quick-sheet" className="mt-3 rounded-xl border-2 border-orange-500 p-3">
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">Log a feed</div>
        <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${sides.length}, minmax(0, 1fr))` }}>
          {sides.map(t => <Chip key={t} cls={cls} on={eSide === t} onClick={() => setESide(t)} testid={`q-${t}`}>{NAME[t]}</Chip>)}
        </div>
        {!isBottle && (
          <>
            <div className="text-xs tracking-widest uppercase text-charcoal-500 mt-2 mb-1">Minutes on the breast</div>
            <div className="grid grid-cols-3 gap-2">
              {[10, 15, 20].map(m => <Chip key={m} cls={cls} on={eMin === m} onClick={() => setEMin(m)} testid={`qmin-${m}`}>{m}</Chip>)}
            </div>
            <label className="mt-2 flex items-center gap-3 min-h-[52px] text-base font-semibold">
              <input type="checkbox" className="w-6 h-6" checked={f.thenBottle} onChange={e => set({ thenBottle: e.target.checked })} data-testid="q-then-bottle" />
              Then a bottle
            </label>
          </>
        )}
        {(isBottle || f.thenBottle) && (
          <>
            <Amount label="Amount" value={f.amount} setValue={v => set({ amount: v })} unit={unit} cls={cls} chips={chips} />
            <div className="grid grid-cols-2 gap-2 mt-2">
              <Chip cls={cls} on={f.milk === 'formula'} onClick={() => set({ milk: 'formula' })} testid="milk-formula">Formula</Chip>
              <Chip cls={cls} on={f.milk === 'breastmilk'} onClick={() => set({ milk: 'breastmilk' })} testid="milk-pumped">Pumped milk</Chip>
            </div>
          </>
        )}
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mt-2 mb-1">When</div>
        <div className="grid grid-cols-4 gap-2">
          {[[0, 'Just now'], [15, '15 min ago'], [30, '30 min ago'], [60, '60 min ago']].map(([m, label]) => (
            <Chip key={m} cls={cls} on={qAgo === m} onClick={() => setQAgo(m)} testid={`qago-${m}`}><span className="block text-sm leading-tight">{label}</span></Chip>
          ))}
        </div>
        <div className="grid grid-cols-3 gap-2 mt-3">
          <button type="button" onClick={() => setSheet(null)} className={`${BT} ${sec} text-sm`}>Back</button>
          <button type="button" data-testid="quick-save" disabled={busy || ((isBottle || f.thenBottle) && !(Number(f.amount) > 0))} onClick={saveQuick} className={`${BT} col-span-2 ${pri}`}>Save</button>
        </div>
      </div>
    )
  }
  if (sheet === 'earlier') {
    const isBottle = eSide === 'bottle'
    return (
      <div ref={boxRef} data-testid="earlier-sheet" className="mt-3 rounded-xl border-2 border-orange-500 p-3">
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">A feed that already happened</div>
        <div className="grid grid-cols-3 gap-2">
          {['L', 'R', 'bottle'].map(t => <Chip key={t} cls={cls} on={eSide === t} onClick={() => { setESide(t); setF(blank()) }} testid={`e-${t}`}>{NAME[t]}</Chip>)}
        </div>
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mt-2 mb-1">Started about</div>
        <div className="grid grid-cols-4 gap-2">
          {[5, 10, 20, 30, 45, 60, 90, 120].map(m => <Chip key={m} cls={cls} on={ago === m} onClick={() => setAgo(m)} testid={`ago-${m}`}>{m < 60 ? `${m}m` : `${m / 60}h`}</Chip>)}
        </div>
        <div className="text-xs text-charcoal-500 mt-1">minutes (m) / hours (h) ago</div>
        {!isBottle && (
          <>
            <div className="text-xs tracking-widest uppercase text-charcoal-500 mt-2 mb-1">Minutes on the breast</div>
            <div className="grid grid-cols-4 gap-2">
              {[5, 10, 15, 20].map(m => <Chip key={m} cls={cls} on={eMin === m} onClick={() => setEMin(m)} testid={`emin-${m}`}>{m}</Chip>)}
            </div>
          </>
        )}
        <div className="mt-3"><Fields breast={!isBottle} bottle={isBottle} f={f} set={set} unit={unit} cls={cls} /></div>
        <div className="flex justify-end">{unitToggle}</div>
        <div className="grid grid-cols-3 gap-2 mt-2">
          <button type="button" onClick={() => setSheet(null)} className={`${BT} ${sec} text-sm`}>Back</button>
          <button type="button" data-testid="earlier-save" disabled={busy || !ready(f, !isBottle, isBottle)} onClick={saveEarlier} className={`${BT} col-span-2 ${pri}`}>Save</button>
        </div>
      </div>
    )
  }

  if (tm) {
    return (
      <div ref={boxRef} data-testid="feed-timer" className="mt-3 rounded-xl border-2 border-orange-500 p-3 text-center">
        <div className="text-xs tracking-widest uppercase text-charcoal-500">Feeding · started by {tm.started_by}</div>
        <div className="text-5xl font-bold tabular-nums my-1" aria-live="off">{mmss(Math.min(elapsed, limit * 60000))}</div>
        <div data-testid="auto-stop-hint" className="text-xs text-charcoal-500">Stops by itself at {limit} min</div>
        <div className="grid grid-cols-3 gap-2 mt-2" role="group" aria-label="Left, right or bottle">
          {['L', 'R', 'bottle'].map(t => (
            <Chip key={t} big cls={cls} on={tm.type === t} next={nextSide === t} testid={`type-${t}`} onClick={() => tm.type !== t && !busy && switchTo(t)}>
              {NAME[t]}
              <span className="block text-xs font-semibold opacity-80 tabular-nums">{live[t] ? mmss(live[t]) : '–'}</span>
            </Chip>
          ))}
        </div>
        {still && (
          <div data-testid="still-feeding" className={`mt-2 rounded-xl px-3 py-2 text-sm ${panel}`}>
            <b>Still feeding?</b> It has been running {longMin} min.
            <div className="grid grid-cols-2 gap-2 mt-2">
              <button type="button" className={`${BT} ${sec}`} onClick={() => setKeepGoing(longMin)}>Keep going</button>
              <button type="button" className={`${BT} ${pri}`} onClick={openFinish}>Stop</button>
            </div>
          </div>
        )}
        {cancelAsk ? (
          <div className={`mt-2 rounded-xl px-3 py-2 text-sm ${panel}`}>
            <b>Throw this feed away?</b> It will not be logged.
            <div className="grid grid-cols-2 gap-2 mt-2">
              <button type="button" className={`${BT} ${sec}`} onClick={() => setCancelAsk(false)}>Keep it</button>
              <button type="button" disabled={busy} data-testid="cancel-confirm" className={`${BT} ${sec}`} onClick={cancel}>Yes, discard</button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-3 gap-2 mt-2">
            <button type="button" data-testid="cancel-feed" onClick={() => setCancelAsk(true)} className={`${BT} ${sec} text-sm`}>Cancel</button>
            <button type="button" data-testid="stop-feed" disabled={busy} onClick={openFinish} className={`${BT} col-span-2 ${pri}`}>Stop</button>
          </div>
        )}
      </div>
    )
  }

  if (noTimer) {
    return (
      <div className="mt-3">
        <button type="button" data-testid="log-feed" disabled={busy} onClick={openQuick}
          className={`w-full rounded-2xl font-bold text-2xl min-h-[84px] active:scale-[0.98] disabled:opacity-50 ${pri}`}>Log a feed</button>
      </div>
    )
  }

  return (
    <div className="mt-3">
      {autoMsg && <p role="status" data-testid="auto-stopped-msg" className={`mb-2 rounded-xl px-3 py-2 text-sm ${panel}`}>{autoMsg}</p>}
      <button type="button" data-testid="start-feed" disabled={busy} onClick={start}
        className={`w-full rounded-2xl font-bold text-2xl min-h-[84px] active:scale-[0.98] disabled:opacity-50 ${pri}`}>Start feed</button>
      <button type="button" data-testid="earlier-feed" onClick={startEarlier} className="w-full min-h-[44px] text-sm text-charcoal-500 underline">Log a feed that already happened</button>
      {!helper && (
      <div data-testid="side-mode" role="group" aria-label="Feeding from" className="mt-1 flex items-center justify-center gap-1 text-sm text-charcoal-500">
        <span>Feeding from:</span>
        {[['both', 'Both'], ['L', 'Left only'], ['R', 'Right only']].map(([m, label]) => (
          <button key={m} type="button" disabled={busy} data-testid={`side-mode-${m}`} aria-pressed={sideMode === m} onClick={() => sideMode !== m && setSideMode(m)}
            className={`min-h-[44px] px-2 rounded-lg ${sideMode === m ? 'font-bold text-orange-500 underline' : ''}`}>{label}</button>
        ))}
      </div>
      )}
    </div>
  )
}
