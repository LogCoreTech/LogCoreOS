import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'

// Sleep for the baby ("baby") and for a grown-up ("me"): one big Start/Stop for 3 AM, last night and naps, longest
// stretch, wakes, wake windows for her age, a 7/14-day chart, a 24 h strip per day, and who/what logged each sleep.
// Monitors (day / night) send readings with their own token; a hand entry always wins. Nothing is deleted:
// "Hide" is undoable for 30 days, then the row is deleted. Plain facts only.
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'w-full rounded-xl bg-orange-500 text-on-accent font-bold text-base min-h-[44px] py-3'
const GHOST = 'rounded-xl border border-charcoal-300 dark:border-charcoal-700 min-h-[44px] px-3 py-2 text-sm font-semibold'
const BOX = 'rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3'
const NIGHT = 'bg-indigo-600 dark:bg-indigo-400'
const NAP = 'bg-amber-500 dark:bg-amber-400'

const hm = m => (m == null ? '–' : m >= 60 ? `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, '0')}m` : `${Math.round(m)}m`)
const dayName = iso => new Date(iso + 'T12:00:00').toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })
const shortDay = iso => new Date(iso + 'T12:00:00').toLocaleDateString([], { weekday: 'narrow' })
const localInput = d => { const x = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return x.toISOString().slice(0, 16) }
const toIso = v => new Date(v).toISOString()

function Tile({ label, value, sub }) {
  return (
    <div className={`${BOX} min-w-0`}>
      <div className="text-xs uppercase tracking-wide text-charcoal-500">{label}</div>
      <div className="text-xl font-bold tabular-nums">{value}</div>
      {sub && <div className="text-xs text-charcoal-500">{sub}</div>}
    </div>
  )
}

// A small stacked bar chart: night (blue) under day (amber), one column per day with finished sleep.
function Trend({ days, n }) {
  const rows = days.slice(-n)
  const max = Math.max(60, ...rows.map(d => d.total)) * 1.18  // headroom for the number above the tallest bar
  const W = 100 / rows.length
  return (
    <svg viewBox="0 0 100 44" className="w-full h-32" role="img" aria-label={`Sleep per day, last ${n} days`} data-testid="sleep-trend">
      {[0.5, 1].map(f => <line key={f} x1="0" x2="100" y1={36 - 34 * f} y2={36 - 34 * f} stroke="currentColor" strokeOpacity="0.12" strokeWidth="0.3" />)}
      {rows.map((d, i) => {
        const hN = (d.night / max) * 34, hD = (d.day / max) * 34
        const x = i * W + W * 0.15, w = W * 0.7
        return (
          <g key={d.date}>
            <rect x={x} y={36 - hN} width={w} height={hN} className="fill-indigo-600 dark:fill-indigo-400" rx="0.6" />
            <rect x={x} y={36 - hN - hD} width={w} height={hD} className="fill-amber-500 dark:fill-amber-400" rx="0.6" />
            {n <= 7 && d.total > 0 && <text x={x + w / 2} y={36 - hN - hD - 1.2} fontSize="3" textAnchor="middle" fill="currentColor">{Math.round(d.total / 6) / 10}</text>}
            <text x={x + w / 2} y="42" fontSize="3.2" textAnchor="middle" fill="currentColor" fillOpacity="0.6">{n <= 7 ? shortDay(d.date) : (i % 2 === 0 ? shortDay(d.date) : '')}</text>
          </g>
        )
      })}
    </svg>
  )
}

function Strip({ d }) {
  return (
    <div className="relative h-4 rounded bg-charcoal-100 dark:bg-charcoal-800 overflow-hidden" aria-hidden="true">
      {[25, 50, 75].map(p => <span key={p} className="absolute top-0 bottom-0 w-px bg-charcoal-300/60 dark:bg-charcoal-600/60" style={{ left: `${p}%` }} />)}
      {d.sessions.filter(s => s.bar).map(s => (
        <span key={s.id} className={`absolute top-0 bottom-0 ${s.night ? NIGHT : NAP} ${s.source === 'device' ? 'opacity-60 ring-1 ring-inset ring-white/60' : ''}`}
          style={{ left: `${s.bar.left}%`, width: `${s.bar.width}%` }} />
      ))}
    </div>
  )
}

function Row({ s, member, reload, setMsg }) {
  const [edit, setEdit] = useState(false)
  const [f, setF] = useState({ start: localInput(new Date(s.start)), end: s.end ? localInput(new Date(s.end)) : '' })
  const run = fn => async () => { try { setMsg(''); await fn(); setEdit(false); await reload() } catch (e) { setMsg(e.message || 'Could not save') } }
  const who = s.source === 'manual' ? `typed by ${s.by || 'someone'}` : `from ${s.device || 'a monitor'}`
  return (
    <li className="py-2 border-t border-charcoal-200 dark:border-charcoal-800 first:border-0" data-testid="sleep-row">
      <div className="flex items-center gap-2 flex-wrap">
        <span className={`inline-block w-2.5 h-2.5 rounded-sm ${s.night ? NIGHT : NAP}`} />
        <span className="font-semibold tabular-nums">{s.local}</span>
        <span className="text-charcoal-500">{hm(s.minutes)}</span>
        <span className={`text-xs rounded-full px-2 py-0.5 ${s.source === 'manual' ? 'bg-charcoal-200 dark:bg-charcoal-800' : 'bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200'}`} data-testid="sleep-source">{who}</span>
      </div>
      {s.source === 'manual' && !s.open && !edit && (
        <button type="button" className="mt-1 mr-2 min-h-[44px] px-2 text-sm font-semibold underline" onClick={() => setEdit(true)}>Fix times</button>
      )}
      {!edit && <button type="button" className="mt-1 min-h-[44px] px-2 text-sm font-semibold underline" onClick={run(() => daily.sleepHide(member, s.id))}>Hide (deleted after 30 days)</button>}
      {edit && (
        <div className="mt-2 grid grid-cols-1 gap-2">
          <label className="text-sm text-charcoal-500">Fell asleep<input type="datetime-local" className={IN} value={f.start} onChange={e => setF({ ...f, start: e.target.value })} /></label>
          <label className="text-sm text-charcoal-500">Woke<input type="datetime-local" className={IN} value={f.end} onChange={e => setF({ ...f, end: e.target.value })} /></label>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className={BTN} onClick={run(() => daily.sleepEdit(member, s.id, { start: toIso(f.start), end: toIso(f.end) }))}>Save</button>
            <button type="button" className={GHOST} onClick={() => setEdit(false)}>Cancel</button>
          </div>
        </div>
      )}
    </li>
  )
}

function Devices({ member, v, reload, setMsg }) {
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ name: '', role: 'night' })
  const [made, setMade] = useState(null)
  const [making, setMaking] = useState(false)
  const make = async () => {
    if (making) return
    setMaking(true)
    try { setMsg(''); setMade(await daily.sleepDeviceNew(member, f)); await reload() } catch (e) { setMsg(e.message || 'Could not make a token') } finally { setMaking(false) }
  }
  const revoke = id => async () => { try { await daily.sleepDeviceRevoke(member, id); await reload() } catch (e) { setMsg(e.message) } }
  const ROLE = { night: 'night monitor', day: 'day monitor', both: 'day + night' }
  return (
    <div className={`${BOX} mt-3`} data-testid="sleep-devices">
      <div className="text-xs tracking-widest uppercase text-charcoal-500">Monitors · auto-fill</div>
      <p className="text-sm text-charcoal-500 mt-1">A monitor, mat or watch sends its sleep here by itself. Day and night monitors are fine. What you type by hand always wins.</p>
      <ul className="mt-2">
        {v.devices.map(d => (
          <li key={d.id} className="flex items-center justify-between gap-2 py-1.5 border-t border-charcoal-200 dark:border-charcoal-800 first:border-0">
            <span className="min-w-0"><span className="font-semibold">{d.name}</span> <span className="text-sm text-charcoal-500">{ROLE[d.role]} · {d.revoked_at ? 'turned off' : d.last_used_at ? `last sent ${new Date(d.last_used_at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}` : 'nothing sent yet'}</span></span>
            {!d.revoked_at && <button type="button" className={GHOST} onClick={revoke(d.id)}>Turn off</button>}
          </li>
        ))}
      </ul>
      {!open && <button type="button" className={`${GHOST} w-full mt-2`} onClick={() => setOpen(true)}>Add a monitor</button>}
      {open && !made && (
        <div className="mt-2 space-y-2">
          <label className="block text-sm text-charcoal-500">Name<input className={IN} placeholder="Crib monitor" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></label>
          <label className="block text-sm text-charcoal-500">When it watches
            <select className={IN} value={f.role} onChange={e => setF({ ...f, role: e.target.value })}>
              <option value="night">Night</option><option value="day">Day</option><option value="both">Day and night</option>
            </select></label>
          <button type="button" className={`${BTN} disabled:opacity-50`} data-testid="make-token" disabled={making} onClick={make}>{making ? 'Making…' : 'Make its token'}</button>
        </div>
      )}
      {made && (
        <div className="mt-2 text-sm space-y-1" data-testid="sleep-token">
          <p className="font-semibold">Copy this now. It shows once.</p>
          <code className="block break-all rounded-lg bg-charcoal-100 dark:bg-charcoal-800 p-2 text-xs">{made.token}</code>
          <p className="text-charcoal-500">Send sleep to <code className="break-all">{`${location.origin}/api/v1/daily/sleep/ingest`}</code> as JSON <code className="break-all">{'{"sessions":[{"start":"…","end":"…"}]}'}</code> with the header <code>Authorization: Bearer &lt;token&gt;</code>. The same sleep sent twice is stored once.</p>
          <button type="button" className={GHOST} onClick={() => { setMade(null); setOpen(false); setF({ name: '', role: 'night' }) }}>Done</button>
        </div>
      )}
    </div>
  )
}

export default function SleepPanel({ member = 'baby', name }) {
  const [v, setV] = useState(null)
  const [msg, setMsg] = useState('')
  const [range, setRange] = useState(7)
  const [open, setOpen] = useState(null)
  const [adding, setAdding] = useState(false)
  const [f, setF] = useState(() => ({ start: localInput(new Date(Date.now() - 3600e3)), end: localInput(new Date()) }))
  const [busy, setBusy] = useState(false)
  const reload = useCallback(async () => { try { setV(await daily.sleepView(member, 14)) } catch (e) { setMsg(e.message || 'Could not load sleep') } }, [member])
  useEffect(() => { reload(); const t = setInterval(reload, 30000); return () => clearInterval(t) }, [reload])
  if (!v) return <p className="mt-3 text-charcoal-500">{msg || 'Loading…'}</p>

  const who = member === 'baby' ? 'her' : 'you'
  const asleep = !!v.sleeping_since
  const tap = async () => { setBusy(true); try { setMsg(''); await daily.sleepToggle(member, { entry_id: Math.random().toString(36).slice(2, 12) }); await reload() } catch (e) { setMsg(e.message || 'Could not save') } finally { setBusy(false) } }
  const addSleep = async () => { try { setMsg(''); await daily.sleepAdd(member, { start: toIso(f.start), end: toIso(f.end) }); setAdding(false); await reload() } catch (e) { setMsg(e.message || 'Could not save') } }
  const finished = v.days.filter(d => d.has_data && d.date !== v.today)
  const last = finished[finished.length - 1]
  const today = v.days.find(d => d.date === v.today)
  const ww = [...finished].reverse().find(d => d.wake_window_avg != null)
  const t = v.trend
  const delta = t.avg7 != null && t.prev7 != null ? t.avg7 - t.prev7 : null
  const recent = [...v.days].reverse().slice(0, 7)

  return (
    <div data-testid="sleep-panel" className="mt-3 space-y-3">
      <button type="button" disabled={busy} onClick={tap} data-testid="sleep-toggle"
        className={`w-full min-h-[64px] rounded-2xl text-xl font-bold ${asleep ? 'bg-green-700 text-white' : 'bg-indigo-600 text-white'}`}>
        {asleep ? `Awake now · asleep since ${new Date(v.sleeping_since).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : `Start sleep`}
      </button>
      {msg && <p role="alert" className="text-sm text-red-600">{msg}</p>}

      <div className="grid grid-cols-2 gap-2">
        <Tile label="Last night" value={last ? hm(last.night) : '–'} sub={last ? `${last.wakes} wake${last.wakes === 1 ? '' : 's'} · longest ${hm(last.longest)}` : 'no finished night yet'} />
        <Tile label="Naps today" value={today ? hm(today.day) : '–'} sub={today ? `${today.naps} nap${today.naps === 1 ? '' : 's'}` : ''} />
        <Tile label="Night / day" value={last ? hm(last.night) : '–'} sub={last ? `night, and ${hm(last.day)} in the day` : 'last full day'} />
        <Tile label="Total" value={last ? hm(last.total) : '–'} sub={t.avg7 != null ? `7-day average ${hm(t.avg7)}` : ''} />
      </div>

      {v.wake_window && (
        <div className={BOX} data-testid="sleep-windows">
          <div className="text-xs uppercase tracking-wide text-charcoal-500">Awake between sleeps</div>
          <div className="font-semibold">At {v.age_days} day{v.age_days === 1 ? '' : 's'}, usually {v.wake_window.lo}–{v.wake_window.hi} min</div>
          <div className="text-sm text-charcoal-500">
            {ww ? `${dayName(ww.date)}: ${hm(ww.wake_window_avg)} on average${ww.wake_windows_off ? `, ${ww.wake_windows_off} outside that range` : ', all in range'}.` : 'Shows once there are two sleeps in a day.'} A guide, not a rule: babies differ.
          </div>
        </div>
      )}

      <div className={BOX}>
        <div className="flex items-center justify-between gap-2">
          <div className="text-xs uppercase tracking-wide text-charcoal-500">Per day</div>
          <div className="flex gap-1" role="group" aria-label="Range">
            {[7, 14].map(n => <button key={n} type="button" aria-pressed={range === n} onClick={() => setRange(n)} className={`min-h-[44px] min-w-[44px] rounded-lg px-3 text-sm font-semibold ${range === n ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{n} d</button>)}
          </div>
        </div>
        <Trend days={v.days} n={range} />
        <div className="flex gap-3 text-xs text-charcoal-500"><span><i className={`inline-block w-2.5 h-2.5 rounded-sm mr-1 ${NIGHT}`} />night</span><span><i className={`inline-block w-2.5 h-2.5 rounded-sm mr-1 ${NAP}`} />naps</span></div>
        <p className="text-sm mt-1" data-testid="sleep-trend-text">
          {t.avg7 != null ? `${hm(t.avg7)} a day this week` : 'Not enough finished days yet'}
          {delta != null && delta !== 0 && <span className="text-charcoal-500">, {delta > 0 ? 'up' : 'down'} {hm(Math.abs(delta))} from the week before</span>}
          {t.avg14 != null && <span className="text-charcoal-500"> · 14-day average {hm(t.avg14)}</span>}
          {t.wakes7 != null && <span className="text-charcoal-500"> · {t.wakes7} wake{t.wakes7 === 1 ? '' : 's'} a night</span>}
        </p>
      </div>

      <div className={BOX} data-testid="sleep-days">
        <div className="text-xs uppercase tracking-wide text-charcoal-500">Each day, 7 PM to 7 PM</div>
        <ul className="mt-2 space-y-2">
          {recent.map(d => (
            <li key={d.date}>
              <button type="button" onClick={() => setOpen(open === d.date ? null : d.date)} aria-expanded={open === d.date}
                className="w-full min-h-[44px] text-left" data-testid="sleep-day">
                <div className="flex justify-between text-sm"><span className="font-semibold">{dayName(d.date)}{d.date === v.today ? ' (so far)' : ''}</span><span className="tabular-nums text-charcoal-500">{d.has_data ? `${hm(d.total)} · ${d.wakes} wake${d.wakes === 1 ? '' : 's'}` : 'nothing logged'}</span></div>
                <Strip d={d} />
              </button>
              {open === d.date && (
                <ul className="mt-1">{d.sessions.length ? [...d.sessions].reverse().map(s => <Row key={s.id} s={s} member={member} reload={reload} setMsg={setMsg} />) : <li className="text-sm text-charcoal-500 py-1">Nothing logged this day.</li>}</ul>
              )}
            </li>
          ))}
        </ul>
        <div className="flex justify-between text-[11px] text-charcoal-500 mt-1"><span>7 PM</span><span>1 AM</span><span>7 AM</span><span>1 PM</span><span>7 PM</span></div>
        <div className="text-xs text-charcoal-500 mt-1">Solid = typed by hand. Faded with an outline = from a monitor.</div>
      </div>

      {!adding
        ? <button type="button" className={`${GHOST} w-full`} onClick={() => setAdding(true)}>Add a sleep I missed</button>
        : (
          <div className={`${BOX} space-y-2`} data-testid="sleep-add">
            <label className="block text-sm text-charcoal-500">Fell asleep<input type="datetime-local" className={IN} value={f.start} onChange={e => setF({ ...f, start: e.target.value })} /></label>
            <label className="block text-sm text-charcoal-500">Woke<input type="datetime-local" className={IN} value={f.end} onChange={e => setF({ ...f, end: e.target.value })} /></label>
            <div className="grid grid-cols-2 gap-2"><button type="button" className={BTN} onClick={addSleep}>Save</button><button type="button" className={GHOST} onClick={() => setAdding(false)}>Cancel</button></div>
          </div>
        )}

      {v.hidden.length > 0 && (
        <details className={BOX}>
          <summary className="min-h-[44px] flex items-center font-semibold">Hidden ({v.hidden.length}), deleted after 30 days</summary>
          <ul>{v.hidden.map(h => (
            <li key={h.id} className="flex items-center justify-between gap-2 py-1.5">
              <span className="text-sm">{h.local} · {hm(h.minutes)} · {h.source === 'manual' ? `typed by ${h.by}` : `from ${h.by}`}</span>
              <button type="button" className={GHOST} onClick={async () => { await daily.sleepRestore(member, h.id); reload() }}>Restore</button>
            </li>))}</ul>
        </details>
      )}

      <Devices member={member} v={v} reload={reload} setMsg={setMsg} />
      {member !== 'baby' && <p className="text-xs text-charcoal-500">{name ? `${name}'s` : 'Your'} sleep is private. The &ldquo;Share with spouse&rdquo; switch under History controls who can read it.</p>}
      {member === 'baby' && <p className="text-xs text-charcoal-500">This is {who} sleep log, shared by both parents.</p>}
    </div>
  )
}
