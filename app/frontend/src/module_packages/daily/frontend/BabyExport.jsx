import { useEffect, useState } from 'react'
import { daily } from './api'

// A plain printable page of her whole medical history, oldest first. Print-CSS only
// (the repo has no PDF library); on a phone, Print -> "Save as PDF" makes the PDF.
// Plain facts as entered by the family. Not medical advice.
const PRINT_CSS = `@media print {
  body * { visibility: hidden !important; }
  #baby-history, #baby-history * { visibility: visible !important; }
  #baby-history { position: absolute; left: 0; top: 0; width: 100%; background: #fff !important; color: #000 !important; padding: 12mm; }
  #baby-history .no-print { display: none !important; }
  #baby-history tr { break-inside: avoid; }
}`
const fmt = iso => new Date(iso).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const lbOz = oz => `${Math.floor(oz / 16)} lb ${Math.round(oz % 16)} oz`

export default function BabyExport({ onClose }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { daily.exportData().then(setD).catch(e => setErr(e.message || 'Could not load')) }, [])
  if (!d) return <p className="text-charcoal-500">{err || 'Loading…'}</p>
  const p = d.profile || {}, b = d.birth
  return (
    <div className="space-y-3" data-testid="baby-export">
      <style>{PRINT_CSS}</style>
      <div className="no-print grid grid-cols-2 gap-2">
        <button type="button" onClick={onClose} className="min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 font-semibold">Back</button>
        <button type="button" onClick={() => window.print()} className="min-h-[44px] rounded-xl bg-orange-500 text-on-accent font-bold">Print / save as PDF</button>
      </div>
      <div id="baby-history" className="rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 text-sm space-y-3 bg-white text-black">
        <div>
          <div className="text-lg font-bold">{p.name || 'Baby'} — medical history</div>
          <div>{[p.birth_date && `Born ${p.birth_date}${p.birth_time ? ' ' + p.birth_time : ''}`, p.sex, b?.weight_oz && `birth weight ${lbOz(b.weight_oz)}${b.weight_g ? ` (${b.weight_g} g)` : ''}`, b?.length_in && `${b.length_in} in`, b?.hospital].filter(Boolean).join(' · ') || 'Birth details not entered yet.'}</div>
          {b && <div>{[b.gestational_weeks && `${b.gestational_weeks} wk`, b.apgar_1 != null && b.apgar_5 != null && `APGAR ${b.apgar_1}/${b.apgar_5}`, b.delivery_type, b.doctor && (/^dr\b\.?/i.test(b.doctor.trim()) ? b.doctor.trim() : `Dr. ${b.doctor.trim()}`)].filter(Boolean).join(' · ')}</div>}
          {p.blood_type && <div>Blood type: {p.blood_type}</div>}
        </div>
        {d.allergies.length > 0 && <div><div className="font-bold">Allergies and reactions</div>{d.allergies.map(a => <div key={a.id}>{a.what}{a.reaction ? ` — ${a.reaction}` : ''}{a.severity !== 'unknown' ? ` (${a.severity})` : ''}</div>)}</div>}
        <div className="sm:hidden print:hidden">
          {d.rows.map(r => {
            const det = [r.detail, r.flag && r.ask_doctor, r.by && `logged by ${r.by}`].filter(Boolean).join(' · ')
            return (
              <div key={`m-${r.source}-${r.id}`} className="border-t border-charcoal-300 py-2 break-words">
                <div className="font-bold">{fmt(r.ts)} · {r.title}</div>
                {(r.value || r.flag) && <div>{r.value}{r.flag ? ' ⚑' : ''}</div>}
                {det && <div className="text-xs">{det}</div>}
              </div>
            )
          })}
        </div>
        <table className="w-full text-left align-top hidden sm:table print:table">
          <thead><tr className="text-xs uppercase"><th className="py-1 pr-2">When</th><th className="pr-2">What</th><th className="pr-2">Result</th><th>Details</th></tr></thead>
          <tbody>
            {d.rows.map(r => (
              <tr key={`${r.source}-${r.id}`} className="border-t border-charcoal-300 align-top">
                <td className="py-1 pr-2 whitespace-nowrap">{fmt(r.ts)}</td>
                <td className="pr-2">{r.title}</td>
                <td className="pr-2">{r.value}{r.flag ? ' ⚑' : ''}</td>
                <td>{[r.detail, r.flag && r.ask_doctor, r.by && `logged by ${r.by}`].filter(Boolean).join(' · ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {d.rows.length === 0 && <p>Nothing logged yet.</p>}
        <p className="text-xs">{d.profile_note} Ranges shown are the ones printed on each result. ⚑ = ask her doctor.</p>
      </div>
    </div>
  )
}
