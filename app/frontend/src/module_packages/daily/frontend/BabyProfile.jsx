import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { daily } from './api'

// The baby's profile and birth record. Every field may be blank and filled in later.
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
// Fixed choices are pickers; the server refuses anything outside the same lists.
export const BLOOD_PICK = [['', 'Not set'], ['A+', 'A+'], ['A-', 'A-'], ['B+', 'B+'], ['B-', 'B-'], ['AB+', 'AB+'], ['AB-', 'AB-'], ['O+', 'O+'], ['O-', 'O-'], ['Unknown', 'Not known yet']]
export const DELIVERY_PICK = [['', 'Not set'], ['Vaginal', 'Vaginal'], ['Vaginal (induced)', 'Vaginal (induced)'], ['Assisted (vacuum/forceps)', 'Assisted (vacuum/forceps)'], ['C-section (planned)', 'C-section (planned)'], ['C-section (unplanned)', 'C-section (unplanned)'], ['Other', 'Other']]
const PICKS = { blood_type: BLOOD_PICK, delivery_type: DELIVERY_PICK, sex: [['', 'Not set'], ['girl', 'Girl'], ['boy', 'Boy']] }
const FIELDS = [
  ['name', 'Name'], ['sex', 'Girl or boy (picks the WHO growth chart)'], ['birth_date', 'Birth date', 'date'], ['birth_time', 'Birth time (e.g. 3:42 AM)'],
  ['place', 'Place of birth'], ['hospital', 'Hospital'], ['pediatrician', 'Pediatrician'],
  ['delivery_type', 'Delivery type'], ['blood_type', 'Blood type'],
  ['length_in', 'Length (inches)', 'num'],
  ['head_circumference_in', 'Head (inches)', 'num'], ['apgar_1', 'APGAR 1 min', 'num'], ['apgar_5', 'APGAR 5 min', 'num'],
  ['feed_interval_hours', 'Hours between feeds (default 3). Sets the next-feed time', 'num'],
  ['feed_timer_limit', 'Stop a running feed timer by itself after (minutes, default 45)', 'num'],
  ['notes', 'Notes'],
]

export default function BabyProfile() {
  const [p, setP] = useState(null)
  const [msg, setMsg] = useState('')
  const [raw, setRaw] = useState(null) // typed birth weight; a hook, so it stays above the early return below
  useEffect(() => { daily.babyProfile().then(setP).catch(e => setMsg(e.message)) }, [])
  if (!p) return <p className="mt-3 text-charcoal-500">{msg || 'Loading…'}</p>

  const save = async () => {
    const body = {}
    FIELDS.forEach(([k, , t]) => { const v = p[k]; if (v !== undefined && v !== null && !(PICKS[k] && !PICKS[k].some(o => o[0] === v && v !== ''))) body[k] = t === 'num' && v !== '' ? Number(v) : v })
    if (p.birth_weight_oz !== undefined && p.birth_weight_oz !== null) body.birth_weight_oz = p.birth_weight_oz === '' ? '' : Number(p.birth_weight_oz)
    try { setP(await daily.babySaveProfile(body)); setMsg('Saved') } catch (e) { setMsg(e.message || 'Could not save') }
  }
  // Birth weight is typed as lb + oz (like the birth record); the server still keeps total ounces.
  const totalOz = Number(p.birth_weight_oz) || 0
  const wLb = totalOz ? Math.floor(totalOz / 16) : ''
  const wOz = totalOz ? Math.round(totalOz % 16 * 10) / 10 : ''
  // what he is typing stays as typed (so "6." and "6.5" work); the box shows the total again on blur
  const shLb = raw ? raw.lb : wLb, shOz = raw ? raw.oz : wOz
  const setWeight = (lb, oz) => { setRaw({ lb, oz }); const l = Number(lb) || 0, o = Number(oz) || 0; setP({ ...p, birth_weight_oz: l || o ? Math.round((l * 16 + o) * 10) / 10 : '' }) }

  return (
    <div data-testid="baby-profile" className="mt-3 rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-3">
      <div className="text-xs tracking-widest uppercase text-charcoal-500">Baby profile · birth record</div>
      {FIELDS.map(([k, label, t]) => (
        <label key={k} className="block text-sm text-charcoal-500">{label}
          {PICKS[k]
            ? <select className={IN} data-testid={`pick-${k}`} value={p[k] ?? ''} onChange={e => setP({ ...p, [k]: e.target.value })}>{PICKS[k].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            : <input type={t === 'date' ? 'date' : 'text'} inputMode={t === 'num' ? 'decimal' : undefined} className={IN}
              value={p[k] ?? ''} onChange={e => setP({ ...p, [k]: e.target.value })} />}
        </label>
      ))}
      <div className="text-sm text-charcoal-500" data-testid="birth-weight">Birth weight
        <div className="mt-1 grid grid-cols-2 gap-2">
          <label className="min-w-0">lb<input data-testid="weight-lb" className={IN} inputMode="numeric" value={shLb} onChange={e => setWeight(e.target.value, shOz)} onBlur={() => setRaw(null)} /></label>
          <label className="min-w-0">oz<input data-testid="weight-oz" className={IN} inputMode="decimal" value={shOz} onChange={e => setWeight(shLb, e.target.value)} onBlur={() => setRaw(null)} /></label>
        </div>
      </div>
      <button type="button" onClick={save} className="w-full rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3">Save profile</button>
      {msg && <p className="text-sm text-charcoal-500">{msg}</p>}
      {p.contact_id && <Link to="/contacts" className="block text-center underline text-orange-500">Open in Contacts (profile page and history)</Link>}
    </div>
  )
}
