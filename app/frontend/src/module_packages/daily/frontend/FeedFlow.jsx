import { useEffect, useRef, useState } from 'react'
import { daily } from './api'
import { saveEntry } from './babyQueue'
import { amountBody, shownAmount } from './feedUnit'
import { FeedNotes } from './feedNotes'

// The feed flow (owner 2026-12-29: "remove the timer for all of us ... a one time entry"): ONE 'Log a feed'
// button and ONE sheet with everything at once (side, minutes, bottle, when, how it went, notes) and one Save.
// The server's feed-timer routes still exist (old data, harmless) but nothing here starts one.

const NAME = { L: 'Left', R: 'Right', bottle: 'Bottle' }

const LAST_KEY = 'baby-last-bottle-v1' // { amt, unit, milk } of the last bottle logged on this phone
const readLast = () => { try { return JSON.parse(localStorage.getItem(LAST_KEY)) || {} } catch { return {} } }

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
function Amount({ label, value, setValue, unit, cls, chips, step: stepProp, testid = 'amount' }) {
  const step = stepProp || (unit === 'ml' ? 1 : 0.25)
  const n = Number(value) || 0
  const set = v => setValue(Math.max(0, Math.round(v * 100) / 100))
  const type = e => { const t = e.target.value.replace(',', '.'); if ((unit === 'min' ? /^\d*$/ : /^\d*\.?\d*$/).test(t)) setValue(t === '' ? 0 : t) }
  return (
    <div className="mt-2">
      <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">{label}</div>
      <div className={`grid gap-1.5 ${(chips || CHIPS[unit]).length === 5 ? 'grid-cols-3 min-[360px]:grid-cols-5' : 'grid-cols-4'}`} role="group" aria-label={`${label} quick amounts`}>
        {(chips || CHIPS[unit]).map(c => (
          <button key={c} type="button" data-testid={`chip-${c}`} aria-pressed={n === c} onClick={() => set(c)}
            className={`min-h-[48px] rounded-xl text-base font-bold ${n === c ? cls.on : cls.off}`}>{c}</button>
        ))}
      </div>
      <div className="grid grid-cols-[56px_1fr_56px] min-[360px]:grid-cols-[64px_1fr_64px] gap-2 items-start mt-1.5">
        <button type="button" aria-label={`Less ${label}`} data-testid={`${testid}-minus`} onClick={() => set(n - step)} className={`min-h-[56px] rounded-xl text-lg min-[360px]:text-xl font-bold ${cls.off}`}>−{step}</button>
        <label className="flex flex-col items-center min-w-0">
          <input aria-label={`${label} (${unit})`} data-testid={testid} inputMode={unit === 'min' ? 'numeric' : 'decimal'} placeholder="type it" value={value === 0 ? '0' : value} onChange={type} onFocus={e => e.target.select()}
            className="w-full min-w-0 min-h-[56px] text-center text-3xl font-bold tabular-nums px-1 bg-transparent rounded-xl border-2 border-charcoal-300 dark:border-charcoal-600" />
          <span className="text-sm font-semibold text-charcoal-500 leading-5">{unit}</span>
        </label>
        <button type="button" aria-label={`More ${label}`} data-testid={`${testid}-plus`} onClick={() => set(n + step)} className={`min-h-[56px] rounded-xl text-lg min-[360px]:text-xl font-bold ${cls.off}`}>+{step}</button>
      </div>
    </div>
  )
}

// The fields of the finish sheet, by type. `f` is the form state, `set` merges into it.
function Fields({ breast, bottle, f, set, unit, cls, chips }) {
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
            <label className="mt-2 flex items-center gap-3 min-h-[52px] py-1 text-base font-semibold cursor-pointer">
              <input type="checkbox" className="w-8 h-8 shrink-0" checked={f.thenBottle} onChange={e => set({ thenBottle: e.target.checked })} data-testid="then-bottle" />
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
              <Amount label="Amount" value={f.amount} setValue={v => set({ amount: v })} unit={unit} cls={cls} chips={chips} />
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

const pad = n => String(n).padStart(2, '0')
const clockOf = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`
// Hour / minute / AM-PM pickers: always hours and minutes only (a native time input shows seconds on some browsers)
function ClockPick({ value, onChange, on }) {
  const [h24, m] = value.split(':').map(Number)
  const pm = h24 >= 12
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12
  const put = (h, mm, p) => onChange(`${pad((h % 12) + (p ? 12 : 0))}:${pad(mm)}`)
  const box = `min-h-[52px] min-w-0 flex-1 rounded-xl px-1 text-lg min-[360px]:text-xl font-bold tabular-nums bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-900 dark:text-white border-2 ${on ? 'border-orange-500' : 'border-transparent'}`
  return (
    <span data-testid="exact-time" data-value={value} className="flex items-center gap-1 w-full min-[360px]:w-auto min-[360px]:flex-1">
      <select aria-label="Start hour" data-testid="exact-hour" value={h12} onChange={e => put(Number(e.target.value), m, pm)} className={box}>
        {[...Array(12)].map((_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
      </select>
      <span className="font-bold">:</span>
      <select aria-label="Start minute" data-testid="exact-minute" value={m} onChange={e => put(h12, Number(e.target.value), pm)} className={box}>
        {[...Array(60)].map((_, i) => <option key={i} value={i}>{pad(i)}</option>)}
      </select>
      <select aria-label="AM or PM" data-testid="exact-ampm" value={pm ? 'pm' : 'am'} onChange={e => put(h12, m, e.target.value === 'pm')} className={box}>
        <option value="am">AM</option><option value="pm">PM</option>
      </select>
    </span>
  )
}
// "14:05" typed in the exact-time picker -> the Date of that clock time today (yesterday if it is still ahead of now)
function atClock(hhmm, nowMs) {
  const [h, m] = String(hhmm).split(':').map(Number)
  const d = new Date(nowMs); d.setHours(h || 0, m || 0, 0, 0)
  if (d.getTime() > nowMs + 60000) d.setDate(d.getDate() - 1)
  return d
}

// `helper`: a helper (Guest) account can't change family settings (unit, Feeding from); the server refuses them.
export default function FeedFlow({ s, night, BT, pri, sec, onSaved, setError, load, helper = false }) {
  const unit = s.unit === 'oz' ? 'oz' : 'ml'  // the family's unit, kept on the server
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)
  const [f, setF] = useState(blank)
  const [skew, setSkew] = useState(0)
  const [eSide, setESide] = useState('bottle')
  const [eMin, setEMin] = useState(10)
  const [qAgo, setQAgo] = useState(0)    // "it ended this many minutes ago" (0 = just now); null when an exact start time is used
  const [exact, setExact] = useState('') // "HH:MM" started at; '' = use the chips
  const [qBase, setQBase] = useState(0)  // the last bottle amount the chips sit around
  const set = p => setF(x => ({ ...x, ...p }))
  const nextSide = s.next_side ?? s.last_feed?.next_side
  const sideMode = s.feed_side_mode || 'both'
  const cls = night ? { on: 'bg-amber-900 text-amber-50 ring-2 ring-amber-600', off: 'bg-neutral-800 text-amber-100' } : { on: 'bg-orange-500 text-on-accent', off: 'bg-charcoal-200 dark:bg-charcoal-700' }
  const run = async fn => {
    setBusy(true)
    try { setError(''); await fn() } catch (e) { setError(e.message || 'Could not save'); await load() } finally { setBusy(false) }
  }
  const setSideMode = m => run(async () => { await daily.babySaveProfile({ feed_side_mode: m }); await load() })
  const fs = s.feed_settings || { day_interval_h: 3, night_interval_h: 4, night_start: '22:00', night_end: '07:00' }
  const setFeedSetting = patch => run(async () => { await daily.babySaveProfile(patch); await load() })
  const HOURS = [2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6]
  const setUnit = u => run(async () => { await daily.babySaveProfile({ feed_unit: u }); set({ amount: 0, left: 0 }); setQBase(u === 'ml' ? 60 : 2); await load() })
  useEffect(() => { if (s.now) setSkew(Date.parse(s.now) - Date.now()) }, [s.now])

  const sides = ['bottle', ...['L', 'R'].filter(t => sideMode === 'both' || sideMode === t)]
  const openSheet = () => {
    const last = readLast(), lf = s.last_feed
    let base = last.unit === unit && last.amt > 0 ? Number(last.amt) : 0
    if (!base && lf && lf.oz) base = Number(shownAmount(lf, unit)) || 0
    if (!(base > 0)) base = unit === 'ml' ? 60 : 2
    const first = nextSide && ['L', 'R'].includes(nextSide) && (sideMode === 'both' || sideMode === nextSide) ? nextSide : (sideMode === 'both' ? 'bottle' : sideMode)
    setQBase(base); setQAgo(0); setExact(''); setESide(first); setEMin(10)
    setF({ ...blank(), outcome: first === 'bottle' ? 'finished' : 'well', amount: base, milk: last.milk === 'breastmilk' ? 'breastmilk' : 'formula' })
    setOpen(true)
  }
  const pickSide = t => {
    setESide(t)
    set({ outcome: t === 'bottle' ? 'finished' : 'well', thenBottle: false })
  }
  const isBottle = eSide === 'bottle'
  const withBottle = isBottle || f.thenBottle
  const nowMs = Date.now() + skew
  // when the feed STARTED (what the server stores): the exact clock time, or "ended X ago" minus the breast minutes
  const startAt = () => exact ? atClock(exact, nowMs) : new Date(nowMs - (qAgo + (isBottle ? 0 : Number(eMin) || 0)) * 60000)
  const save = () => run(async () => {
    const b = body(f, !isBottle, isBottle, unit)
    const entry = { kind: 'feed', side: eSide, at: startAt().toISOString(), ...b }
    if (!isBottle) entry.minutes = Number(eMin) || 1
    if (withBottle && f.outcome !== 'refused' && Number(f.amount) > 0) { try { localStorage.setItem(LAST_KEY, JSON.stringify({ amt: Number(f.amount), unit, milk: f.milk })) } catch { /* private mode: no memory */ } }
    await onSaved(await saveEntry(entry)); setOpen(false)
  })

  // on a phone the sheet can sit below the fold of a tall card: bring it into view when it opens
  const boxRef = useRef(null)
  useEffect(() => {
    const el = boxRef.current
    if (open && el && typeof el.scrollIntoView === 'function') {
      try { el.scrollIntoView({ block: 'center', behavior: 'smooth' }) } catch { /* old browser: stay put */ }
    }
  }, [open])

  const unitToggle = helper ? null : (
    <button type="button" onClick={() => setUnit(unit === 'oz' ? 'ml' : 'oz')} className="min-h-[48px] px-3 text-sm underline text-charcoal-500" data-testid="unit-toggle">Amounts in {unit} (tap for {unit === 'oz' ? 'ml' : 'oz'}, for everyone)</button>
  )

  if (open) {
    const astep = unit === 'ml' ? 5 : 0.5
    const chips = [-2, -1, 0, 1, 2].map(i => Math.round((qBase + i * astep) * 100) / 100).filter(v => v > 0)
    const ready = !withBottle || f.outcome === 'refused' || Number(f.amount) > 0
    const st = startAt()
    return (
      <div ref={boxRef} data-testid="feed-sheet" className="mt-3 rounded-xl border-2 border-orange-500 p-3">
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">Log a feed</div>
        <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${sides.length}, minmax(0, 1fr))` }}>
          {sides.map(t => <Chip key={t} cls={cls} on={eSide === t} next={t !== 'bottle' && nextSide === t} onClick={() => pickSide(t)} testid={`q-${t}`}>{NAME[t]}</Chip>)}
        </div>
        {!isBottle && (
          <Amount label="Minutes on the breast" value={eMin} setValue={v => setEMin(Number(v) || 0)} unit="min" step={1} chips={[5, 10, 15, 20]} cls={cls} testid="minutes" />
        )}
        <div className="mt-2"><Fields breast={!isBottle} bottle={isBottle} f={f} set={set} unit={unit} cls={cls} chips={chips} /></div>
        <div className="text-xs tracking-widest uppercase text-charcoal-500 mt-3 mb-1">When</div>
        <div className="grid grid-cols-4 gap-2">
          {[[0, 'Just now'], [15, '15 min ago'], [30, '30 min ago'], [60, '60 min ago']].map(([m, label]) => (
            <Chip key={m} cls={cls} on={!exact && qAgo === m} onClick={() => { setQAgo(m); setExact('') }} testid={`qago-${m}`}><span className="block text-sm leading-tight">{label}</span></Chip>
          ))}
        </div>
        <label className="mt-2 flex flex-col min-[360px]:flex-row min-[360px]:items-center gap-1 min-[360px]:gap-3 min-h-[52px] text-base font-semibold">
          <span>Started at</span>
          <ClockPick value={exact || clockOf(st)} onChange={setExact} on={!!exact} />
        </label>
        <div data-testid="start-readout" className="text-xs text-charcoal-500">Saves as started {clockOf(st)}{st.getDate() !== new Date(nowMs).getDate() ? ' yesterday' : ''}{!isBottle ? `, ${Number(eMin) || 0} min on the breast` : ''}.</div>
        <div className="flex justify-end">{unitToggle}</div>
        <div className="grid grid-cols-3 gap-2 mt-2 sticky bottom-[calc(4.75rem+env(safe-area-inset-bottom))] min-[900px]:bottom-0 z-10 -mx-3 px-3 pt-2 pb-2 rounded-b-xl bg-white dark:bg-charcoal-900">
          <button type="button" onClick={() => setOpen(false)} className={`${BT} ${sec} text-sm`}>Back</button>
          <button type="button" data-testid="feed-save" disabled={busy || !ready || (!isBottle && !(Number(eMin) > 0))} onClick={save} className={`${BT} col-span-2 ${pri}`}>Save</button>
        </div>
      </div>
    )
  }

  return (
    <div className="mt-3">
      <button type="button" data-testid="log-feed" disabled={busy} onClick={openSheet}
        className={`w-full rounded-2xl font-bold text-2xl min-h-[84px] active:scale-[0.98] disabled:opacity-50 ${pri}`}>Log a feed</button>
      {!helper && (
      <div data-testid="side-mode" role="group" aria-label="Feeding from" className="mt-1 flex items-center justify-center gap-1 text-sm text-charcoal-500">
        <span>Feeding from:</span>
        {[['both', 'Both'], ['L', 'Left only'], ['R', 'Right only']].map(([m, label]) => (
          <button key={m} type="button" disabled={busy} data-testid={`side-mode-${m}`} aria-pressed={sideMode === m} onClick={() => sideMode !== m && setSideMode(m)}
            className={`min-h-[48px] px-2 rounded-lg ${sideMode === m ? 'font-bold text-orange-500 underline' : ''}`}>{label}</button>
        ))}
      </div>
      )}
      {!helper && (
      <div data-testid="feed-interval-settings" className="mt-1 text-sm text-charcoal-500 text-center">
        <div className="flex flex-wrap items-center justify-center gap-x-3">
          <label className="inline-flex items-center gap-1">Day: every
            <select data-testid="day-interval" disabled={busy} value={fs.day_interval_h} onChange={e => setFeedSetting({ day_interval_h: Number(e.target.value) })} className="min-h-[48px] rounded-lg bg-transparent border border-charcoal-300 px-1">
              {HOURS.map(h => <option key={h} value={h}>{h} h</option>)}
            </select></label>
          <label className="inline-flex items-center gap-1">Night: every
            <select data-testid="night-interval" disabled={busy} value={fs.night_interval_h} onChange={e => setFeedSetting({ night_interval_h: Number(e.target.value) })} className="min-h-[48px] rounded-lg bg-transparent border border-charcoal-300 px-1">
              {HOURS.map(h => <option key={h} value={h}>{h} h</option>)}
            </select></label>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-x-3">
          <label className="inline-flex items-center gap-1">Night from
            <input type="time" data-testid="night-start" disabled={busy} value={fs.night_start} onChange={e => e.target.value && setFeedSetting({ night_start: e.target.value })} className="min-h-[48px] rounded-lg bg-transparent border border-charcoal-300 px-1" /></label>
          <label className="inline-flex items-center gap-1">to
            <input type="time" data-testid="night-end" disabled={busy} value={fs.night_end} onChange={e => e.target.value && setFeedSetting({ night_end: e.target.value })} className="min-h-[48px] rounded-lg bg-transparent border border-charcoal-300 px-1" /></label>
        </div>
        <p className="text-xs">Pediatrician guidance for newborns is about 4 hours at night; going longer (Elora: 4.5 h) is your call, so check with the pediatrician.</p>
      </div>
      )}
    </div>
  )
}
