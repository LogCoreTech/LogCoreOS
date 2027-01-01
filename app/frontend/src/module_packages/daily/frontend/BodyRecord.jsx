import { useCallback, useEffect, useState } from 'react'
import { Lock } from 'lucide-react'
import { daily } from './api'

// Body record (Profile > Body): Latest / Catalog / Exercise / Add, as in the approved mock-ups. Plain facts only:
// a value outside its range says "ask your doctor", never a diagnosis. Same privacy as the health history.
const SUB = [['latest', 'Latest'], ['catalog', 'Catalog'], ['exercise', 'Exercise'], ['add', 'Add']]
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3 px-4'
const CARD = 'rounded-xl bg-charcoal-100 dark:bg-charcoal-800/60 p-2.5'
// A range with one end missing reads as words: "up to 99" / "at least 40" (the ends themselves are in range).
const rangeWords = (lo, hi) => (lo == null ? `up to ${hi}` : hi == null ? `at least ${lo}` : `${lo}–${hi}`)
const day = iso => (iso ? new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '')

function Spark({ pts, h = 28 }) {
  const v = (pts || []).map(p => p.value)
  if (v.length < 2) return null
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1
  const line = v.map((x, i) => `${(i / (v.length - 1)) * 100},${h - 4 - ((x - lo) / span) * (h - 8)}`).join(' ')
  return <svg viewBox={`0 0 100 ${h}`} className="w-full" style={{ height: h }} aria-hidden="true"><polyline fill="none" stroke="rgb(var(--accent-500))" strokeWidth="2" points={line} /></svg>
}

const YEAR = 365 * 864e5
const csvCell = v => { const t = String(v ?? ''); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t }

function exportCsv(data) {
  const rows = [['group', 'metric', 'value', 'unit', 'date', 'source']]
  data.groups.forEach(g => g.items.forEach(m => (m.trend || []).forEach(p => rows.push([g.group, m.label, p.value, p.unit ?? m.unit, p.at, p.source ?? m.source]))))
  const blob = new Blob([rows.map(r => r.map(csvCell).join(',')).join('\n')], { type: 'text/csv' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = 'body-record.csv'; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

// 12-month trend for one metric, drawn from its own history; sparse data is shown as it is (dots, a note).
function Trend({ m }) {
  if (!m) return null
  const now = Date.now()
  const pts = (m.trend || []).map(p => ({ t: new Date(p.at).getTime(), v: p.value, at: p.at, source: p.source ?? m.source })).filter(p => p.t >= now - YEAR && p.t <= now + 864e5)
  const W = 300, H = 90, PX = 6, PY = 10
  const vs = pts.map(p => p.v), lo = Math.min(...vs), hi = Math.max(...vs), span = hi - lo || 1
  const x = t => PX + ((t - (now - YEAR)) / YEAR) * (W - 2 * PX)
  const y = v => PY + (1 - (v - lo) / span) * (H - 2 * PY)
  return (
    <div className={CARD} data-testid="body-trend">
      <h3 className="text-xs uppercase tracking-wide text-orange-500 mb-1">Trend: {m.label}, 12 months</h3>
      {pts.length === 0 ? <p className="text-sm text-charcoal-500">No readings in the last 12 months.</p> : (
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 110 }} role="img" aria-label={`${m.label} over 12 months`}>
          {pts.length > 1 && <polyline fill="none" stroke="rgb(var(--accent-500))" strokeWidth="2" points={pts.map(p => `${x(p.t)},${y(p.v)}`).join(' ')} />}
          {pts.map((p, i) => <circle key={i} cx={x(p.t)} cy={y(p.v)} r="3" fill="rgb(var(--accent-500))"><title>{`${p.v} ${m.unit} · ${day(p.at)} · ${p.source}`}</title></circle>)}
        </svg>
      )}
      <small className="block text-charcoal-500">{pts.length ? `${pts.length} reading${pts.length > 1 ? 's' : ''}, ${lo}–${hi} ${m.unit}. ` : ''}{pts.length === 1 ? 'Only one reading so far. ' : ''}Hover a point for its date and source.</small>
    </div>
  )
}

function Latest({ data }) {
  const [pick, setPick] = useState('')
  if (!data) return <p className="text-charcoal-500">Loading…</p>
  if (!data.groups.length) return <p className="text-charcoal-500" data-testid="body-empty">Nothing logged yet. Use Add to log your first number.</p>
  const all = data.groups.flatMap(g => g.items)
  const sel = all.find(m => m.metric === pick) || all.find(m => m.metric === 'weight') || all.find(m => (m.trend || []).length > 1) || all[0]
  const half = Math.ceil(data.groups.length / 2)
  const col = gs => gs.map(g => (
    <section key={g.group}>
      <h3 className="text-xs uppercase tracking-wide text-orange-500 mt-3 mb-1.5">{g.group}</h3>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
        {g.items.map(m => (
          <div key={m.metric} className={`${CARD} cursor-pointer ${sel && sel.metric === m.metric ? 'lg:ring-1 lg:ring-orange-500' : ''}`} data-testid={`metric-${m.metric}`} onClick={() => setPick(m.metric)}>
            <small className="block text-charcoal-500">{m.label}</small>
            <b className={`block text-xl lg:text-lg break-words ${m.flag ? 'text-red-500' : ''}`}>{m.value} {m.unit}</b>
            <Spark pts={m.trend} />
            <small className="block text-charcoal-500">{day(m.at)} · {m.source}</small>
            {m.flag && <small className="block text-red-500">outside {m.range_kind === 'printed' ? 'printed' : 'typical'} range ({rangeWords(m.range_low, m.range_high)}): ask your doctor</small>}
          </div>
        ))}
      </div>
    </section>
  ))
  return (
    <div data-testid="body-latest" className="lg:grid lg:grid-cols-2 lg:gap-x-3 lg:items-start">
      <div>{col(data.groups.slice(0, half))}</div>
      <div>{col(data.groups.slice(half))}<div className="hidden lg:block mt-3"><Trend m={sel} /></div></div>
    </div>
  )
}

function Catalog({ cat }) {
  if (!cat) return <p className="text-charcoal-500">Loading…</p>
  return (
    <div className="grid lg:grid-cols-2 gap-2 lg:items-start" data-testid="body-catalog">
      {cat.groups.map(g => {
        const items = cat.items.filter(i => i.group === g)
        return (
          <div key={g} className={CARD}>
            <h3 className="text-xs uppercase tracking-wide text-orange-500 mb-1">{g} ({items.length})</h3>
            {items.map(i => (
              <div key={i.key} className="flex justify-between py-1 border-b border-charcoal-200 dark:border-charcoal-700 text-sm"><span>{i.label}</span><span className="text-charcoal-500">{i.unit}</span></div>
            ))}
          </div>
        )
      })}
    </div>
  )
}

const localDay = d => d.toLocaleDateString('en-CA')
const monday = d => new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7))

// Desktop: the program days Monday to Sunday against the workouts really logged.
function ThisWeek({ prog, workouts }) {
  const today = localDay(new Date())
  const mon = monday(new Date())
  const days = [...Array(7)].map((_, i) => new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + i))
  const week = new Set(days.map(localDay))
  const mine = workouts.filter(w => week.has(localDay(new Date(w.at))))
  const rope = mine.flatMap(w => w.sets).filter(s => s.exercise === 'Jump rope').reduce((a, s) => a + (s.secs || 0), 0)
  return (
    <div className={`${CARD} hidden lg:block lg:order-first`} data-testid="body-week">
      <b>This week</b>
      {days.map((d, i) => {
        const key = localDay(d)
        const done = mine.some(w => localDay(new Date(w.at)) === key)
        const state = done ? 'done' : key === today ? 'today' : key > today ? 'planned' : 'not logged'
        return (
          <div key={key} className="flex justify-between py-1 border-b border-charcoal-200 dark:border-charcoal-700 text-sm">
            <span>{d.toLocaleDateString([], { weekday: 'short' })} {prog.days?.[prog.week?.[String(i)]]?.title}</span>
            <span className={done ? 'text-green-500' : 'text-charcoal-500'}>{state}</span>
          </div>
        )
      })}
      <div className="flex justify-between py-1 text-sm"><span>Jump rope total</span><span className="text-charcoal-500">{Math.round(rope / 60)} min</span></div>
    </div>
  )
}

// Desktop: best set per week for one exercise (weight if logged, else reps, else seconds).
function LiftTrend({ workouts }) {
  const [pick, setPick] = useState('')
  const by = {}
  workouts.forEach(w => w.sets.forEach(s => { (by[s.exercise] ||= []).push({ ...s, at: w.at }) }))
  const names = Object.keys(by).sort((a, b) => by[b].length - by[a].length)
  const name = by[pick] ? pick : names[0]
  const sets = by[name] || []
  const [field, unit] = [['weight', 'lb'], ['reps', 'reps'], ['secs', 's']].find(([k]) => sets.some(s => s[k])) || ['reps', 'reps']
  const weeks = {}
  sets.forEach(s => {
    const k = localDay(monday(new Date(s.at)))
    if (s[field]) weeks[k] = Math.max(weeks[k] || 0, s[field])
  })
  const keys = Object.keys(weeks).sort()
  const vs = keys.map(k => weeks[k])
  return (
    <div className={`${CARD} hidden lg:block lg:order-first`} data-testid="body-lift">
      <b>Lift trend</b>
      {!keys.length ? <p className="text-sm text-charcoal-500">No sets logged yet.</p> : (
        <>
          <select className={`${IN} my-1`} aria-label="Exercise" value={name} onChange={e => setPick(e.target.value)}>{names.map(n => <option key={n}>{n}</option>)}</select>
          <Spark pts={vs.map(value => ({ value }))} h={90} />
          <small className="block text-charcoal-500">Best set per week: {vs[vs.length - 1]} {unit}{keys.length === 1 ? '. Only one week so far.' : ` (from ${vs[0]}, ${keys.length} weeks)`}</small>
        </>
      )}
    </div>
  )
}

function Exercise({ member }) {
  const [prog, setProg] = useState(null)
  const [past, setPast] = useState(null)
  const [sets, setSets] = useState([])
  const [err, setErr] = useState('')
  const [done, setDone] = useState('')
  const load = useCallback(() => { daily.bodyProgram(member).then(setProg).catch(e => setErr(e.message)); daily.bodyWorkouts(member).then(setPast).catch(() => {}) }, [member])
  useEffect(load, [load])
  if (!prog) return <p className="text-charcoal-500">{err || 'Loading…'}</p>
  const t = prog.today
  const tick = (it, i) => setSets(s => [...s, { exercise: it.exercise, ...(it.secs ? { secs: it.secs } : {}), ...(parseInt(it.reps) ? { reps: parseInt(it.reps) } : it.secs ? {} : { reps: 1 }), n: i }])
  const finish = async () => {
    setErr('')
    try {
      const r = await daily.bodyLogWorkout(member, { name: t.title, sets: sets.map(({ n, ...s }) => s), finish: true })
      setSets([]); setDone(r.chain_ticked ? 'Saved. Workout checked off ✓' : 'Saved.'); load()
    } catch (e) { setErr(e.message) }
  }
  return (
    <div data-testid="body-exercise" className="space-y-2 lg:space-y-0 lg:grid lg:grid-cols-2 lg:gap-3 lg:items-start">
      {t && <ThisWeek prog={prog} workouts={past?.workouts || []} />}
      <LiftTrend workouts={past?.workouts || []} />
      {t && (
        <div className={CARD}>
          <b>{t.title} · Day {t.letter}</b>
          <small className="block text-charcoal-500">From your calisthenics plan · {t.when}</small>
          {t.items.map((it, i) => (
            <div key={i} className="flex justify-between items-center gap-2 py-1 border-b border-charcoal-200 dark:border-charcoal-700 text-sm">
              <span>{it.exercise}</span>
              <span className="text-charcoal-500 shrink-0">{it.secs && it.sets >= 5 && it.exercise === 'Jump rope' ? '10 min' : `${it.sets}×${it.reps || (it.secs ? it.secs + ' s' : '')}`}
                <button type="button" className="ml-2 rounded-lg border border-charcoal-300 px-2 py-0.5" onClick={() => tick(it, i)}>Log set</button></span>
            </div>
          ))}
          <p className="text-xs text-charcoal-500 mt-1">{sets.length} set(s) logged so far</p>
          {err && <p role="alert" className="text-red-500 text-sm">{err}</p>}
          {done && <p className="text-green-500 text-sm">{done}</p>}
          <button type="button" disabled={!sets.length} onClick={finish} className={`${BTN} mt-2 w-full disabled:opacity-40`}>Finish → checks Workout ✓</button>
        </div>
      )}
      <div className={CARD}>
        <b>Recent workouts</b>
        {(past?.workouts || []).slice(0, 7).map(w => <div key={w.id} className="flex justify-between text-sm py-1"><span>{day(w.at)} · {w.name}</span><span className="text-charcoal-500">{w.sets.length} sets</span></div>)}
        {!past?.workouts?.length && <p className="text-sm text-charcoal-500">None yet.</p>}
      </div>
    </div>
  )
}

function Add({ member, cat, onSaved }) {
  const [f, setF] = useState({ metric: 'weight', value: '', range_low: '', range_high: '', at: '' })
  const [err, setErr] = useState('')
  if (!cat) return <p className="text-charcoal-500">Loading…</p>
  const set = k => e => setF(x => ({ ...x, [k]: e.target.value }))
  const save = async () => {
    setErr('')
    const body = { metric: f.metric, value: f.value }
    if (f.range_low !== '') body.range_low = f.range_low
    if (f.range_high !== '') body.range_high = f.range_high
    if (f.at) body.at = f.at
    try { await daily.bodyLogMetric(member, body); setF(x => ({ ...x, value: '' })); onSaved() } catch (e) { setErr(e.message) }
  }
  const cur = cat.items.find(i => i.key === f.metric)
  return (
    <div className={`${CARD} space-y-2 lg:max-w-2xl`} data-testid="body-add">
      <label className="block text-sm">Metric
        <select className={IN} value={f.metric} onChange={set('metric')}>
          {cat.groups.map(g => <optgroup key={g} label={g}>{cat.items.filter(i => i.group === g).map(i => <option key={i.key} value={i.key}>{i.label}</option>)}</optgroup>)}
        </select></label>
      <label className="block text-sm">Value {cur?.unit ? `(${cur.unit})` : ''}<input className={IN} inputMode="decimal" value={f.value} onChange={set('value')} /></label>
      <div className="grid grid-cols-2 gap-2">
        <label className="block text-sm">Range as printed: low<input className={IN} inputMode="decimal" value={f.range_low} onChange={set('range_low')} /></label>
        <label className="block text-sm">high<input className={IN} inputMode="decimal" value={f.range_high} onChange={set('range_high')} /></label>
      </div>
      <label className="block text-sm">Date (blank = now)<input className={IN} type="datetime-local" value={f.at} onChange={set('at')} /></label>
      {err && <p role="alert" className="text-red-500 text-sm">{err}</p>}
      <button type="button" className={`${BTN} w-full`} onClick={save}>Save</button>
      <p className="text-xs text-charcoal-500">Self-reported. About 135 names preloaded from the Blueprint list. Plain facts only, not a diagnosis.</p>
    </div>
  )
}

export default function BodyRecord({ member = 'me' }) {
  const [sub, setSub] = useState('latest')
  const [data, setData] = useState(null)
  const [cat, setCat] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => { daily.bodyMetrics(member).then(setData).catch(e => setErr(e.message)); daily.bodyCatalog(member).then(setCat).catch(() => {}) }, [member])
  useEffect(load, [load])
  return (
    <div data-testid="body-record">
      <div className="flex gap-1.5 mb-2 overflow-x-auto" role="tablist" aria-label="Body sections">
        {SUB.map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={sub === k} data-testid={`body-tab-${k}`} onClick={() => setSub(k)}
            className={`px-3 py-1.5 rounded-full text-sm whitespace-nowrap ${sub === k ? 'bg-orange-500 text-on-accent font-bold' : 'bg-charcoal-100 dark:bg-charcoal-800'}`}>{l}</button>
        ))}
        {data?.groups?.length > 0 && <button type="button" data-testid="body-export" onClick={() => daily.bodyMetrics(member, true).then(exportCsv).catch(e => setErr(e.message))} className="hidden lg:block ml-auto px-3 py-1.5 rounded-full text-sm bg-charcoal-100 dark:bg-charcoal-800 whitespace-nowrap">Export CSV</button>}
      </div>
      <p className="text-xs text-charcoal-500 mb-1"><Lock className="inline w-3 h-3 mr-1 align-[-1px]" aria-hidden="true" />Shared with both parents. A helper picked for your health sees your numbers in History.</p>
      {err && <p role="alert" className="text-red-500 text-sm">{err}</p>}
      {sub === 'latest' && <Latest data={data} />}
      {sub === 'catalog' && <Catalog cat={cat} />}
      {sub === 'exercise' && <Exercise member={member} />}
      {sub === 'add' && <Add member={member} cat={cat} onSaved={() => { load(); setSub('latest') }} />}
    </div>
  )
}
