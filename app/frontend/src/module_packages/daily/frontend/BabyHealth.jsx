import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'
import BabySummary from './BabySummary'
import BabyTimeline from './BabyTimeline'
import SleepPanel from './SleepPanel'
import { growthCsv } from './babyUtil'

// Baby slice 2: health log, growth chart, visits + vaccines, firsts with photos.
// Big targets and high contrast: made to be read at 3 AM. Plain facts only.
const DOSE = { done: 'bg-green-600 text-white', due: 'bg-orange-500 text-on-accent', missed: 'bg-red-500 text-white', upcoming: 'bg-charcoal-200 dark:bg-charcoal-700' }
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'w-full rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3'
const BOX = 'rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-2'
const TABS = [['history', 'History'], ['sleep', 'Sleep'], ['health', 'Health'], ['growth', 'Growth'], ['visits', 'Visits'], ['firsts', 'Firsts'], ['summary', 'Doctor page']]
const fmt = iso => (iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '')
const lbOz = oz => `${Math.floor(oz / 16)} lb ${Math.round((oz % 16) * 10) / 10} oz`

function useSave(reload) {
  const [msg, setMsg] = useState('')
  const run = fn => async () => {
    try { setMsg(''); await fn(); await reload() } catch (e) { setMsg(e.message || 'Could not save') }
  }
  return [msg, run]
}

function Field({ label, children }) {
  return <label className="block min-w-0 text-sm text-charcoal-500">{label}{children}</label>
}

function HealthTab({ h, reload }) {
  const [t, setT] = useState({ value: '', unit: 'F' })
  const [med, setMed] = useState({ name: '', dose: '', hours: '' })
  const [sym, setSym] = useState({ symptom: '', note: '' })
  const [jn, setJn] = useState('')
  const [w, setW] = useState({ lb: '', oz: '' })
  const [msg, run] = useSave(reload)
  const [last, setLast] = useState(null)
  const alert = last?.call_doctor_now ? last : h.temps[0]
  return (
    <div className="space-y-3">
      <div className={`${BOX} ${alert?.call_doctor_now ? 'border-red-500 bg-red-500/10' : ''}`} data-testid="temp-box">
        <div className="font-bold">Temperature</div>
        <p className="text-sm text-charcoal-500" data-testid="fever-rule">{h.rule}</p>
        {alert?.call_doctor_now && <p className="font-bold text-red-500 text-lg">{alert.f} F ({alert.c} C): call the doctor now.</p>}
        <div className="flex gap-2">
          <input inputMode="decimal" placeholder="e.g. 99.1" className={IN} value={t.value} onChange={e => setT({ ...t, value: e.target.value })} />
          <select className={IN + ' !w-24'} value={t.unit} onChange={e => setT({ ...t, unit: e.target.value })}><option>F</option><option>C</option></select>
        </div>
        <button type="button" className={BTN} onClick={run(async () => { setLast(await daily.healthAdd('temp', { value: Number(t.value), unit: t.unit })); setT({ ...t, value: '' }) })}>Log temperature</button>
        <ul className="text-sm">{h.temps.map(x => <li key={x.id} className={x.call_doctor_now ? 'text-red-500 font-bold' : ''}>{fmt(x.at)} · {x.f} F / {x.c} C · {x.by}</li>)}</ul>
      </div>

      {h.medicine_plans?.length > 0 && (
        <div className={BOX} data-testid="med-plans">
          <div className="font-bold">Medicine schedule</div>
          {h.next_medicine && <p className="text-base font-semibold text-orange-500" data-testid="next-medicine-health">💊 {h.next_medicine.text}</p>}
          {h.medicine_plans.map(p => (
            <div key={p.id}>
              <div className="font-semibold">{p.name} <span className="text-sm font-normal text-charcoal-500">{p.counts.done} of {p.doses.length} done · reminder {String(p.hour).padStart(2, '0')}:{String(p.minute).padStart(2, '0')}</span></div>
              <ul className="text-sm divide-y divide-charcoal-200 dark:divide-charcoal-800">
                {p.doses.map(d => (
                  <li key={d.id} className="py-1 flex items-center gap-2">
                    <span className="w-24 shrink-0">{new Date(d.on + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}</span>
                    <span className="flex-1">{d.amount}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${DOSE[d.status]}`}>{d.status === 'upcoming' ? 'later' : d.status}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      <div className={BOX}>
        <div className="font-bold">Medicine and vitamin D</div>
        {h.medicine_due.map(d => (
          <p key={d.name} className={`text-sm ${d.overdue ? 'text-red-500 font-bold' : ''}`}>{d.name}{d.dose ? ` (${d.dose})` : ''}: next due {fmt(d.next_due)}{d.overdue ? ' · overdue' : ''}</p>
        ))}
        <button type="button" className={BTN} onClick={run(() => daily.healthAdd('vitamin-d', {}))}>Vitamin D given now</button>
        <Field label="Medicine"><input className={IN} value={med.name} onChange={e => setMed({ ...med, name: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Dose"><input className={IN} value={med.dose} onChange={e => setMed({ ...med, dose: e.target.value })} /></Field>
          <Field label="Next in (hours)"><input inputMode="decimal" className={IN} value={med.hours} onChange={e => setMed({ ...med, hours: e.target.value })} /></Field>
        </div>
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('medicine', { name: med.name, dose: med.dose, interval_hours: med.hours ? Number(med.hours) : undefined }); setMed({ name: '', dose: '', hours: '' }) })}>Log medicine</button>
        <ul className="text-sm">{h.medicines.map(x => <li key={x.id}>{fmt(x.at)} · {x.name} {x.dose} · {x.by}</li>)}</ul>
      </div>

      <div className={BOX}>
        <div className="font-bold">Weight check</div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="lb"><input inputMode="decimal" className={IN} value={w.lb} onChange={e => setW({ ...w, lb: e.target.value })} /></Field>
          <Field label="oz"><input inputMode="decimal" className={IN} value={w.oz} onChange={e => setW({ ...w, oz: e.target.value })} /></Field>
        </div>
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('weight', { lb: Number(w.lb || 0), oz: Number(w.oz || 0) }); setW({ lb: '', oz: '' }) })}>Log weight</button>
        <ul className="text-sm">{h.weights.map(x => <li key={x.id}>{x.on} · {lbOz(x.weight_oz)}</li>)}</ul>
      </div>

      <div className={BOX}>
        <div className="font-bold">Jaundice note</div>
        <input className={IN} placeholder="What you see" value={jn} onChange={e => setJn(e.target.value)} />
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('jaundice', { note: jn }); setJn('') })}>Save note</button>
        <ul className="text-sm">{h.jaundice.map(x => <li key={x.id}>{fmt(x.at)} · {x.note}{x.bilirubin ? ` · bilirubin ${x.bilirubin}` : ''}</li>)}</ul>
      </div>

      <div className={BOX}>
        <div className="font-bold">Symptom</div>
        <input className={IN} placeholder="e.g. congested" value={sym.symptom} onChange={e => setSym({ ...sym, symptom: e.target.value })} />
        <input className={IN} placeholder="Note (free text)" value={sym.note} onChange={e => setSym({ ...sym, note: e.target.value })} />
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('symptom', sym); setSym({ symptom: '', note: '' }) })}>Save symptom</button>
        <ul className="text-sm">{h.symptoms.map(x => <li key={x.id}>{fmt(x.at)} · {x.symptom}{x.note ? ` (${x.note})` : ''}</li>)}</ul>
      </div>
      {msg && <p className="text-sm text-red-500">{msg}</p>}
    </div>
  )
}

const COLORS = { weight_kg: 'Weight (kg)', length_cm: 'Length (cm)', head_cm: 'Head (cm)' }

function Chart({ g, metric }) {
  const W = 340, H = 220, P = 30
  const lines = Object.entries(g.curves[metric] || {})
  const pts = g.points.filter(p => p[metric] != null && p.age_days != null)
  const maxDay = Math.max(120, ...pts.map(p => p.age_days + 30))
  const vals = lines.flatMap(([, c]) => c.filter(([d]) => d <= maxDay).map(([, v]) => v)).concat(pts.map(p => p[metric]))
  const lo = Math.min(...vals), hi = Math.max(...vals)
  const x = d => P + (d / maxDay) * (W - P - 6)
  const y = v => H - P - ((v - lo) / (hi - lo || 1)) * (H - P - 10)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${COLORS[metric]} against WHO percentile lines`} data-testid={`chart-${metric}`}>
      {lines.map(([p, c]) => {
        const cut = c.filter(([d]) => d <= maxDay)
        const last = cut[cut.length - 1]
        return (
          <g key={p}>
            <polyline fill="none" stroke={p === '50' ? '#f59e0b' : '#6b7280'} strokeWidth={p === '50' ? 1.8 : 1} strokeDasharray={p === '50' ? '' : '3 3'}
              points={cut.map(([d, v]) => `${x(d)},${y(v)}`).join(' ')} />
            <text x={x(last[0]) - 2} y={y(last[1]) - 3} fontSize="9" fill="#9ca3af" textAnchor="end">{p}</text>
          </g>
        )
      })}
      {pts.map(p => <circle key={p.id} cx={x(p.age_days)} cy={y(p[metric])} r="5" fill="#f97316" stroke="#fff" strokeWidth="1.5" />)}
      <text x={P} y={H - 8} fontSize="10" fill="#9ca3af">age in days → {Math.round(maxDay)}</text>
      <text x="2" y="12" fontSize="10" fill="#9ca3af">{COLORS[metric]}</text>
    </svg>
  )
}

function downloadCsv(g) {
  const url = URL.createObjectURL(new Blob([growthCsv(g)], { type: 'text/csv' }))
  const a = document.createElement('a')
  a.href = url; a.download = 'baby-growth.csv'; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function GrowthTab({ g, reload }) {
  const [m, setM] = useState({ lb: '', oz: '', length: '', head: '' })
  const [msg, run] = useSave(reload)
  const body = () => {
    const b = {}
    const oz = Number(m.lb || 0) * 16 + Number(m.oz || 0)
    if (oz) b.weight_oz = oz
    if (m.length) b.length_in = Number(m.length)
    if (m.head) b.head_in = Number(m.head)
    return b
  }
  return (
    <div className="space-y-3">
      {g.need.length > 0 && <p className={BOX + ' text-sm'}>To draw percentiles, add the baby's {g.need.join(' and ')} in the Baby profile.</p>}
      <div className={BOX}>
        <div className="font-bold">New measurement</div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Weight lb"><input inputMode="decimal" className={IN} value={m.lb} onChange={e => setM({ ...m, lb: e.target.value })} /></Field>
          <Field label="oz"><input inputMode="decimal" className={IN} value={m.oz} onChange={e => setM({ ...m, oz: e.target.value })} /></Field>
          <Field label="Length (in)"><input inputMode="decimal" className={IN} value={m.length} onChange={e => setM({ ...m, length: e.target.value })} /></Field>
          <Field label="Head (in)"><input inputMode="decimal" className={IN} value={m.head} onChange={e => setM({ ...m, head: e.target.value })} /></Field>
        </div>
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('measure', body()); setM({ lb: '', oz: '', length: '', head: '' }) })}>Save measurement</button>
        {msg && <p className="text-sm text-red-500">{msg}</p>}
      </div>
      {Object.keys(COLORS).map(k => (
        <div key={k} className={BOX}>
          {g.latest[k] && (
            <p className="text-sm" data-testid={`latest-${k}`}>
              <b>{COLORS[k]}: {g.latest[k].value}</b>
              {g.latest[k].percentile != null ? ` · ${g.latest[k].percentile}th percentile, ${g.latest[k].where}` : ''}
            </p>
          )}
          {g.curves[k] ? <Chart g={g} metric={k} /> : <p className="text-sm text-charcoal-500">Chart appears once birth date and sex are set.</p>}
        </div>
      ))}
      <button type="button" data-testid="growth-csv" disabled={g.points.length === 0} onClick={() => downloadCsv(g)} className="w-full min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 text-sm font-semibold disabled:opacity-50">Download growth as CSV</button>
      <p className="text-xs text-charcoal-500">Dashed lines: 3rd, 15th, 50th (solid), 85th, 97th percentile. Source: {g.source}. A chart shows where a measurement sits; it is not medical advice. Ask your pediatrician what it means.</p>
    </div>
  )
}

function VisitsTab({ h, v, reload }) {
  const [a, setA] = useState({ at: '', title: 'Pediatrician visit', provider: '', questions: '' })
  const [msg, run] = useSave(reload)
  const [said, setSaid] = useState({})
  const [qs, setQs] = useState({})
  const show = v.items.filter(i => i.status !== 'upcoming' || i.from_months <= 12)
  return (
    <div className="space-y-3">
      <div className={BOX}>
        <div className="font-bold">Add a visit</div>
        <Field label="When"><input type="datetime-local" className={IN} value={a.at} onChange={e => setA({ ...a, at: e.target.value })} /></Field>
        <Field label="What for"><input className={IN} value={a.title} onChange={e => setA({ ...a, title: e.target.value })} /></Field>
        <Field label="Doctor"><input className={IN} value={a.provider} onChange={e => setA({ ...a, provider: e.target.value })} /></Field>
        <Field label="Questions to ask (one per line)"><textarea rows={3} className={IN} value={a.questions} onChange={e => setA({ ...a, questions: e.target.value })} /></Field>
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('appointment', { ...a, at: a.at }); setA({ at: '', title: 'Pediatrician visit', provider: '', questions: '' }) })}>Save visit</button>
        {msg && <p className="text-sm text-red-500">{msg}</p>}
      </div>
      {h.appointments.map(x => (
        <div key={x.id} className={BOX} data-testid="appt">
          <div className="font-bold">{fmt(x.at)} · {x.title}{x.provider ? ` · ${x.provider}` : ''}{x.done ? ' · done' : ''}</div>
          {x.questions.length > 0 && <ul className="list-disc pl-5 text-sm">{x.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>}
          {x.said && <p className="text-sm"><b>Said:</b> {x.said}</p>}
          {!x.done && (
            <>
              <textarea rows={2} className={IN} placeholder="Add a question (new line) or, after the visit, what was said" value={said[x.id] || ''} onChange={e => setSaid({ ...said, [x.id]: e.target.value })} />
              <div className="grid grid-cols-2 gap-2">
                <button type="button" className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-3 font-semibold" onClick={run(async () => { await daily.healthEdit(x.id, { questions: [...x.questions, ...(said[x.id] || '').split('\n')] }); setSaid({ ...said, [x.id]: '' }) })}>Add question</button>
                <button type="button" className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-3 font-semibold" onClick={run(async () => { await daily.healthEdit(x.id, { said: said[x.id] || '' }) })}>Save what was said</button>
              </div>
            </>
          )}
        </div>
      ))}
      <div className={BOX}>
        <div className="font-bold">Vaccines (CDC schedule)</div>
        {!v.birth_date && <p className="text-sm">Add the birth date in the Baby profile to see due dates.</p>}
        <ul className="divide-y divide-charcoal-200 dark:divide-charcoal-800" data-testid="vaccines">
          {show.map(i => (
            <li key={i.code} className="py-2 flex items-center gap-2">
              <span className="flex-1 min-w-0 text-sm">
                <b>{i.vaccine}</b> · {i.dose}<br />
                <span className={i.status === 'overdue' ? 'text-red-500' : i.status === 'done' ? 'text-green-500' : 'text-charcoal-500'}>
                  {i.status === 'done' ? `Done ${i.done_on}` : i.due ? `Due ${i.due}${i.status === 'overdue' ? ' · past its window' : ''}` : `From ${i.from_months} months`}
                </span>
              </span>
              {i.status !== 'done' && <button type="button" className="rounded-xl bg-charcoal-200 dark:bg-charcoal-700 px-3 py-3 font-semibold" onClick={run(() => daily.vaccineDone(i.code, {}))}>Done today</button>}
            </li>
          ))}
        </ul>
        <p className="text-xs text-charcoal-500">Source: {v.source}. {v.note}</p>
      </div>
    </div>
  )
}

function FirstsTab({ h, reload }) {
  const [f, setF] = useState({ title: '', on: '', note: '' })
  const [msg, run] = useSave(reload)
  return (
    <div className="space-y-3">
      <div className={BOX}>
        <div className="font-bold">New first or milestone</div>
        <input className={IN} placeholder="e.g. First smile" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} />
        <Field label="Date (blank = today)"><input type="date" className={IN} value={f.on} onChange={e => setF({ ...f, on: e.target.value })} /></Field>
        <input className={IN} placeholder="Note" value={f.note} onChange={e => setF({ ...f, note: e.target.value })} />
        <button type="button" className={BTN} onClick={run(async () => { await daily.healthAdd('milestone', f); setF({ title: '', on: '', note: '' }) })}>Save</button>
        {msg && <p className="text-sm text-red-500">{msg}</p>}
      </div>
      {h.milestones.map(x => (
        <div key={x.id} className={BOX} data-testid="milestone">
          <div className="font-bold">{x.on} · {x.title}</div>
          {x.note && <p className="text-sm">{x.note}</p>}
          <div className="grid grid-cols-3 gap-2">
            {x.photos.map((p, i) => <img key={p.file} src={daily.photoUrl(x.id, i)} alt={`${x.title}, ${p.on}`} className="rounded-lg w-full aspect-square object-cover" />)}
          </div>
          <label className="block text-center rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-3 font-semibold">
            Add a photo (stays on this family's box)
            <input type="file" accept="image/*" className="hidden" onChange={async e => {
              const file = e.target.files?.[0]
              if (file) { try { await daily.addPhoto(x.id, file, x.on); await reload() } catch (er) { alert(er.message) } }
            }} />
          </label>
        </div>
      ))}
      {h.milestones.length === 0 && <p className="text-sm text-charcoal-500">No firsts yet.</p>}
    </div>
  )
}

// `helper`: a helper (Guest) sees and adds history, health, growth and visits only (the server refuses the rest).
const HELPER_TABS = ['history', 'health', 'growth', 'visits']
export default function BabyHealth({ helper = false }) {
  const [tab, setTab] = useState('history')
  const [h, setH] = useState(null)
  const [g, setG] = useState(null)
  const [v, setV] = useState(null)
  const [err, setErr] = useState('')
  const reload = useCallback(async () => {
    try { const [a, b, c] = await Promise.all([daily.health(), daily.growth(), daily.vaccines()]); setH(a); setG(b); setV(c) } catch (e) { setErr(e.message) }
  }, [])
  useEffect(() => { reload() }, [reload])
  if (!h || !g || !v) return <p className="mt-3 text-charcoal-500">{err || 'Loading…'}</p>
  return (
    <div data-testid="baby-health" className="mt-3 space-y-3">
      <div className={`grid gap-1 ${helper ? "grid-cols-4" : "grid-cols-4"}`} role="tablist">
        {TABS.filter(([k]) => !helper || HELPER_TABS.includes(k)).map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`rounded-xl py-2 text-sm font-semibold ${tab === k ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{label}</button>
        ))}
      </div>
      {tab === 'history' && <BabyTimeline />}
      {tab === 'sleep' && <SleepPanel member="baby" />}
      {tab === 'health' && <HealthTab h={h} reload={reload} />}
      {tab === 'growth' && <GrowthTab g={g} reload={reload} />}
      {tab === 'visits' && <VisitsTab h={h} v={v} reload={reload} />}
      {tab === 'firsts' && <FirstsTab h={h} reload={reload} />}
      {tab === 'summary' && <BabySummary />}
    </div>
  )
}
