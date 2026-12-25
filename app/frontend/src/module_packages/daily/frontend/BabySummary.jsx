import { useEffect, useState } from 'react'
import { daily } from './api'
import { fmtMin } from './babyUtil'

// One page for the pediatrician: the last days in numbers, growth, medicines,
// vaccines and questions. Plain facts, no advice. "Print" prints only this page.
const PRINT_CSS = `@media print {
  body * { visibility: hidden !important; }
  #baby-print, #baby-print * { visibility: visible !important; }
  #baby-print { position: absolute; left: 0; top: 0; width: 100%; background: #fff !important; color: #000 !important; padding: 12mm; }
  #baby-print .no-print { display: none !important; }
}`
const lbOz = oz => `${Math.floor(oz / 16)} lb ${Math.round((oz % 16) * 10) / 10} oz`
const day = iso => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })

export default function BabySummary() {
  const [days, setDays] = useState(7)
  const [r, setR] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { daily.babyReport(days).then(setR).catch(e => setErr(e.message || 'Could not load')) }, [days])
  if (!r) return <p className="text-charcoal-500">{err || 'Loading…'}</p>
  const { report, profile: p, growth: g, overview: o, vaccines: v } = r
  const a = report.averages
  const pct = (k, unit) => (g.latest[k] ? `${g.latest[k].value} ${unit}${g.latest[k].percentile != null ? ` (${g.latest[k].percentile}th percentile)` : ''}` : '—')
  const due = (v?.items || []).filter(i => i.status === 'due' || i.status === 'overdue').slice(0, 6)
  const visits = (o.appointments || []).filter(x => x.questions?.length).slice(0, 3)
  return (
    <div data-testid="baby-summary" className="space-y-3">
      <style>{PRINT_CSS}</style>
      <div className="no-print flex gap-2 items-center">
        <select aria-label="Days to show" value={days} onChange={e => setDays(Number(e.target.value))} className="min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2 text-base">
          {[3, 7, 14, 30].map(n => <option key={n} value={n}>Last {n} days</option>)}
        </select>
        <button type="button" onClick={() => window.print()} className="flex-1 min-h-[44px] rounded-xl bg-orange-500 text-on-accent font-bold">Print this page</button>
      </div>
      <div id="baby-print" className="rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 text-sm space-y-3 bg-white dark:bg-charcoal-900">
        <div>
          <div className="text-lg font-bold">{p.name || 'Baby'} — summary for the pediatrician</div>
          <div className="text-charcoal-500">{[p.birth_date && `Born ${p.birth_date}`, p.sex, p.birth_weight_oz && `birth weight ${lbOz(p.birth_weight_oz)}`].filter(Boolean).join(' · ') || 'Add the birth details in the Baby profile.'}</div>
          {p.pediatrician && <div className="text-charcoal-500">Pediatrician: {p.pediatrician}</div>}
        </div>
        <div>
          <div className="font-bold">Averages per day ({report.averages_over_days} full {report.averages_over_days === 1 ? 'day' : 'days'})</div>
          <div>{a.feeds} feeds · {a.wet} wet · {a.dirty} dirty diapers · {fmtMin(a.sleep_minutes)} sleep</div>
        </div>
        <table className="w-full text-left tabular-nums">
          <thead><tr className="text-charcoal-500 text-xs uppercase"><th className="py-1">Day</th><th>Feeds</th><th>Wet</th><th>Dirty</th><th>Sleep</th></tr></thead>
          <tbody>
            {report.days.map(d => <tr key={d.date} className="border-t border-charcoal-200 dark:border-charcoal-800"><td className="py-1">{day(d.date)}</td><td>{d.feeds}</td><td>{d.wet}</td><td>{d.dirty}</td><td>{fmtMin(d.sleep_minutes)}</td></tr>)}
          </tbody>
        </table>
        <div>
          <div className="font-bold">Growth (WHO percentiles)</div>
          <div>Weight {pct('weight_kg', 'kg')} · Length {pct('length_cm', 'cm')} · Head {pct('head_cm', 'cm')}</div>
        </div>
        {o.temps?.length > 0 && <div><div className="font-bold">Recent temperatures</div>{o.temps.slice(0, 3).map(t => <div key={t.id}>{t.value}°{t.unit || 'F'} · {new Date(t.at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</div>)}</div>}
        {o.medicines?.length > 0 && <div><div className="font-bold">Medicines given</div>{o.medicines.slice(0, 5).map(m => <div key={m.id}>{m.name} {m.dose} · {new Date(m.at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</div>)}</div>}
        {due.length > 0 && <div><div className="font-bold">Vaccines due or overdue</div>{due.map(i => <div key={i.code}>{i.vaccine} {i.dose} · {i.status}</div>)}</div>}
        {visits.length > 0 && <div><div className="font-bold">Questions to ask</div>{visits.flatMap(x => x.questions).slice(0, 10).map((q, i) => <div key={i}>• {q}</div>)}</div>}
        <p className="text-xs text-charcoal-500">Numbers come from what the family logged. Not medical advice.</p>
      </div>
    </div>
  )
}
