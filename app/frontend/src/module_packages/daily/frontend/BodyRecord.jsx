import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'

// Body record (Profile > Body): Latest / Catalog / Exercise / Add, as in the approved mock-ups. Plain facts only:
// a value outside its range says "ask your doctor", never a diagnosis. Same privacy as the health history.
const SUB = [['latest', 'Latest'], ['catalog', 'Catalog'], ['exercise', 'Exercise'], ['add', 'Add']]
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3 px-4'
const CARD = 'rounded-xl bg-charcoal-100 dark:bg-charcoal-800/60 p-2.5'
const day = iso => (iso ? new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '')

function Spark({ pts, h = 28 }) {
  const v = (pts || []).map(p => p.value)
  if (v.length < 2) return null
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1
  const line = v.map((x, i) => `${(i / (v.length - 1)) * 100},${h - 4 - ((x - lo) / span) * (h - 8)}`).join(' ')
  return <svg viewBox={`0 0 100 ${h}`} className="w-full" style={{ height: h }} aria-hidden="true"><polyline fill="none" stroke="#f5a623" strokeWidth="2" points={line} /></svg>
}

function Latest({ data }) {
  if (!data) return <p className="text-charcoal-500">Loading…</p>
  if (!data.groups.length) return <p className="text-charcoal-500" data-testid="body-empty">Nothing logged yet. Use Add to log your first number.</p>
  return (
    <div data-testid="body-latest">
      {data.groups.map(g => (
        <section key={g.group}>
          <h3 className="text-xs uppercase tracking-wide text-orange-500 mt-3 mb-1.5">{g.group}</h3>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
            {g.items.map(m => (
              <div key={m.metric} className={CARD} data-testid={`metric-${m.metric}`}>
                <small className="block text-charcoal-500">{m.label}</small>
                <b className={`text-xl ${m.flag ? 'text-red-500' : ''}`}>{m.value} {m.unit}</b>
                <Spark pts={m.trend} />
                <small className="block text-charcoal-500">{day(m.at)} · {m.source}</small>
                {m.flag && <small className="block text-red-500">outside {m.range_kind === 'printed' ? 'printed' : 'typical'} {m.range_low ?? '…'}–{m.range_high ?? '…'}: ask your doctor</small>}
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}

function Catalog({ cat }) {
  if (!cat) return <p className="text-charcoal-500">Loading…</p>
  return (
    <div className="grid lg:grid-cols-2 gap-2" data-testid="body-catalog">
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
  const tick = (it, i) => setSets(s => [...s, { exercise: it.exercise, ...(it.secs ? { secs: it.secs } : {}), ...(typeof it.reps === 'string' && parseInt(it.reps) ? { reps: parseInt(it.reps) } : {}), n: i }])
  const finish = async () => {
    setErr('')
    try {
      const r = await daily.bodyLogWorkout(member, { name: t.title, sets: sets.map(({ n, ...s }) => s), finish: true })
      setSets([]); setDone(r.chain_ticked ? 'Saved. Workout checked off ✓' : 'Saved.'); load()
    } catch (e) { setErr(e.message) }
  }
  return (
    <div data-testid="body-exercise" className="space-y-2">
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
        <button type="button" disabled={!sets.length} onClick={finish} className={`${BTN} mt-2 w-full disabled:opacity-40`} style={{ background: '#5ad17a' }}>Finish → checks Workout ✓</button>
      </div>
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
    <div className={`${CARD} space-y-2`} data-testid="body-add">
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
      </div>
      <p className="text-xs text-charcoal-500 mb-1">🔒 Only you and your spouse. Everything stays on this box.</p>
      {err && <p role="alert" className="text-red-500 text-sm">{err}</p>}
      {sub === 'latest' && <Latest data={data} />}
      {sub === 'catalog' && <Catalog cat={cat} />}
      {sub === 'exercise' && <Exercise member={member} />}
      {sub === 'add' && <Add member={member} cat={cat} onSaved={() => { load(); setSub('latest') }} />}
    </div>
  )
}
