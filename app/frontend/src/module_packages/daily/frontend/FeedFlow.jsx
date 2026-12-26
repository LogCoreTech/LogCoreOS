import { useEffect, useRef, useState } from 'react'
import { daily } from './api'
import { newEntryId } from './babyUtil'
import { saveEntry } from './babyQueue'
import { amountBody } from './feedUnit'

// The feed flow (round 2): ONE big Start feed button. Left / Right / Bottle are choices on the running
// timer. Stop opens a finish sheet that depends on the type. The timer lives on the server, so the
// other parent's phone sees it, can switch the side and can stop it. Nothing ends by itself.

const NAME = { L: 'Left', R: 'Right', bottle: 'Bottle' }

function mmss(ms) {
  const t = Math.max(0, Math.floor(ms / 1000))
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`
}

function Chip({ on, onClick, children, cls, testid, big }) {
  return (
    <button type="button" data-testid={testid} aria-pressed={on} onClick={onClick}
      className={`rounded-xl font-bold ${big ? 'min-h-[60px] text-lg' : 'min-h-[52px] text-base'} px-2 active:scale-[0.97] ${on ? cls.on : cls.off}`}>{children}</button>
  )
}

// amount stepper in the family's unit: oz in 0.5 steps, ml in 5 steps; the number can also be typed exactly
function Amount({ label, value, setValue, unit, cls }) {
  const step = unit === 'ml' ? 5 : 0.5
  const n = Number(value) || 0
  const set = v => setValue(Math.max(0, Math.round(v * 100) / 100))
  const type = e => { const t = e.target.value.replace(',', '.'); if (/^\d*\.?\d*$/.test(t)) setValue(t === '' ? 0 : t) }
  return (
    <div className="mt-2">
      <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">{label}</div>
      <div className="grid grid-cols-[64px_1fr_64px] gap-2 items-center">
        <button type="button" aria-label={`Less ${label}`} onClick={() => set(n - step)} className={`min-h-[56px] rounded-xl text-2xl font-bold ${cls.off}`}>−</button>
        <label className="flex items-baseline justify-center gap-1 min-w-0">
          <input aria-label={`${label} (${unit})`} data-testid="amount" inputMode="decimal" value={value === 0 ? '0' : value} onChange={type} onFocus={e => e.target.select()}
            className="w-full min-w-0 text-center text-3xl font-bold tabular-nums bg-transparent" />
          <span className="text-base font-semibold text-charcoal-500">{unit}</span>
        </label>
        <button type="button" aria-label={`More ${label}`} onClick={() => set(n + step)} className={`min-h-[56px] rounded-xl text-2xl font-bold ${cls.off}`}>+</button>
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
    </div>
  )
}

const blank = () => ({ outcome: '', thenBottle: false, amount: 0, left: 0, milk: 'formula' })

// what the finish sheet may send; null while a required pick is missing
function body(f, breast, bottle, unit) {
  const withBottle = bottle || (breast && f.thenBottle)
  const refused = f.outcome === 'refused'
  const out = { outcome: f.outcome }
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

export default function FeedFlow({ s, night, BT, pri, sec, onSaved, setError, load }) {
  const unit = s.unit === 'ml' ? 'ml' : 'oz'  // the family's unit, kept on the server
  const [busy, setBusy] = useState(false)
  const [sheet, setSheet] = useState(null) // null | 'finish' | 'earlier'
  const [cancelAsk, setCancelAsk] = useState(false)
  const [keepGoing, setKeepGoing] = useState(0) // minute mark the "Still feeding?" was waved off at
  const [f, setF] = useState(blank)
  const [stoppedAt, setStoppedAt] = useState(null) // the real Stop tap, sent with Save
  const [tick, setTick] = useState(() => Date.now())
  const [skew, setSkew] = useState(0)
  const [ago, setAgo] = useState(10)
  const [eSide, setESide] = useState('L')
  const [eMin, setEMin] = useState(10)
  const tm = s.feed_timer
  const set = p => setF(x => ({ ...x, ...p }))
  const cls = night ? { on: 'bg-amber-900 text-amber-50 ring-2 ring-amber-600', off: 'bg-neutral-800 text-amber-100' } : { on: 'bg-orange-500 text-on-accent', off: 'bg-charcoal-200 dark:bg-charcoal-700' }
  const setUnit = u => run(async () => { await daily.babySaveProfile({ feed_unit: u }); set({ amount: 0, left: 0 }); await load() })

  useEffect(() => { if (s.now) setSkew(Date.parse(s.now) - Date.now()) }, [s.now])
  useEffect(() => { if (!tm) return undefined; const t = setInterval(() => setTick(Date.now()), 1000); return () => clearInterval(t) }, [tm])
  // the other phone stopped it while a sheet was open here
  useEffect(() => { if (!tm && sheet === 'finish') setSheet(null) }, [tm, sheet])

  const run = async fn => {
    setBusy(true)
    try { setError(''); await fn() } catch (e) { setError(e.message || 'Could not save'); await load() } finally { setBusy(false) }
  }
  const start = () => run(async () => { await daily.timerStart({ timer_id: newEntryId() }); await load() })
  const switchTo = type => run(async () => { await daily.timerSwitch({ type, timer_id: tm.id }); await load() })
  const cancel = () => run(async () => { await daily.timerCancel({ timer_id: tm.id }); setCancelAsk(false); await load() })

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
  const still = tm && longMin >= 60 && (keepGoing === 0 || longMin >= keepGoing + 60) && !sheet

  const startEarlier = () => { setF(blank()); setAgo(10); setESide(s.last_feed?.next_side || 'L'); setEMin(10); setSheet('earlier') }
  const saveEarlier = () => run(async () => {
    const isBottle = eSide === 'bottle'
    const at = new Date(Date.now() - ago * 60000).toISOString()
    const b = body(f, !isBottle, isBottle, unit)
    const entry = { kind: 'feed', side: eSide, at, ...b }
    if (!isBottle) entry.minutes = eMin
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

  const unitToggle = (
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
        <div className="grid grid-cols-3 gap-2 mt-2">
          <button type="button" onClick={() => setSheet(null)} className={`${BT} ${sec} text-sm`}>Back</button>
          <button type="button" data-testid="finish-save" disabled={busy || !ready(f, breast, bottle)} onClick={stop} className={`${BT} col-span-2 ${pri}`}>Save</button>
        </div>
        {!f.outcome && <p className="text-xs text-charcoal-500 text-center mt-1">Pick how it went to save.</p>}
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
        <div className="text-5xl font-bold tabular-nums my-1" aria-live="off">{mmss(elapsed)}</div>
        <div className="grid grid-cols-3 gap-2 mt-2" role="group" aria-label="Left, right or bottle">
          {['L', 'R', 'bottle'].map(t => (
            <Chip key={t} big cls={cls} on={tm.type === t} testid={`type-${t}`} onClick={() => tm.type !== t && !busy && switchTo(t)}>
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

  return (
    <div className="mt-3">
      <button type="button" data-testid="start-feed" disabled={busy} onClick={start}
        className={`w-full rounded-2xl font-bold text-2xl min-h-[84px] active:scale-[0.98] disabled:opacity-50 ${pri}`}>Start feed</button>
      <button type="button" data-testid="earlier-feed" onClick={startEarlier} className="w-full min-h-[44px] text-sm text-charcoal-500 underline">Log a feed that already happened</button>
    </div>
  )
}
