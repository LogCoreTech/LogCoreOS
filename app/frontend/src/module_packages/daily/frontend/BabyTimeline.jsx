import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'
import BabyExport from './BabyExport'
import { BLOOD_PICK, DELIVERY_PICK } from './BabyProfile'

// Her whole medical history on one timeline, newest first from birth. Feeds, diapers and
// sleep are left out until their chip is on. Plain facts only: a flagged result says
// "ask her doctor", never what it means. Daily summaries from continuous metrics
// (heart rate, oxygen, ...) will arrive as rows of kind "daily_summary" (docs/BABY_TIMELINE.md).
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'w-full rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3'
const GHOST = 'rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-3 font-semibold'
const BOX = 'rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-2'
export const ICONS = {
  birth: '👶', lab: '🩸', screen: '👂', procedure: '💉', body_event: '🍼', allergy: '⚠️', document: '📄',
  temp: '🌡️', measure: '⚖️', jaundice: '🟡', medicine: '💊', symptom: '🤧', appointment: '🩺', vaccine: '💉', milestone: '⭐',
  feed: '🍼', diaper: '🧷', sleep: '😴', pump: '🥛', tummy: '🐢', note: '📝', daily_summary: '📈',
}
const FILTERS = [['', 'All'], ['lab', 'Labs'], ['screen', 'Screens'], ['procedure', 'Given'], ['body_event', 'Body'], ['allergy', 'Allergies'], ['temp', 'Temps'], ['measure', 'Growth'], ['vaccine', 'Vaccines'], ['document', 'Papers']]
const ADDS = [['lab', 'Lab'], ['screen', 'Screen'], ['procedure', 'Given at birth'], ['body_event', 'Body event'], ['allergy', 'Allergy'], ['document', 'Paper']]
const LABS = [['glucose', 'Glucose'], ['bilirubin_serum', 'Bilirubin (blood)'], ['bilirubin_skin', 'Bilirubin (skin)'], ['blood_type', 'Blood type + Rh'], ['coombs', 'Coombs / DAT'], ['cbc', 'CBC'], ['hematocrit', 'Hematocrit'], ['crp', 'CRP'], ['blood_culture', 'Blood culture'], ['other', 'Other']]
const SCREENS = [['blood_spot', 'Newborn blood spot'], ['hearing', 'Hearing'], ['cchd', 'Heart (pulse ox)'], ['eye', 'Eye check'], ['hip', 'Hip check']]
const PROCS = [['vitamin_k', 'Vitamin K'], ['eye_ointment', 'Eye ointment'], ['hepb_birth', 'Hep B birth dose'], ['oxygen', 'Oxygen'], ['phototherapy_start', 'Phototherapy start'], ['phototherapy_stop', 'Phototherapy stop'], ['nicu_in', 'NICU in'], ['nicu_out', 'NICU out'], ['other', 'Other']]
const EVENTS = [['first_pee', 'First pee'], ['first_meconium', 'First meconium'], ['cord_fell_off', 'Cord fell off'], ['discharge', 'Left the hospital'], ['birth_cert_filed', 'Birth certificate filed'], ['ssn_filed', 'SSN card requested (note only, never the number)'], ['other', 'Other']]
const DOCS = [['discharge_summary', 'Discharge summary'], ['lab_printout', 'Lab printout'], ['screening_result', 'Screening result'], ['birth_paper', 'Birth paper'], ['other', 'Other']]
const BLOOD_RESULT = BLOOD_PICK.filter(([v]) => v)
const COOMBS_RESULT = [['Positive', 'Positive'], ['Negative', 'Negative'], ['Pending', 'Pending']]
const PICK_RESULT = { blood_type: BLOOD_RESULT, coombs: COOMBS_RESULT }  // the same sets the server enforces
const fmt = iso => (iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '')
const Field = ({ label, children }) => <label className="block min-w-0 text-sm text-charcoal-500">{label}{children}</label>
const Pick = ({ value, onChange, list }) => <select className={IN} value={value} onChange={e => onChange(e.target.value)}>{list.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
const localInput = iso => { const d = new Date(iso); const p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}` }
const when = v => (v ? { at: v } : {})

function AddSheet({ kind, onDone, onCancel }) {
  const [f, setF] = useState({})
  const [file, setFile] = useState(null)
  const [msg, setMsg] = useState('')
  const set = (k, v) => setF(o => ({ ...o, [k]: v }))
  const save = async () => {
    try {
      setMsg('')
      const w = when(f.at)
      if (kind === 'lab') await daily.healthAdd('lab', { test: f.test || 'glucose', value: PICK_RESULT[f.test] ? (f.value || PICK_RESULT[f.test][0][0]) : (f.value || ''), unit: PICK_RESULT[f.test] ? '' : (f.unit || ''), range: f.range || '', where: f.where || '', note: f.note || '', ...w })
      if (kind === 'screen') await daily.healthAdd('screen', { kind: f.kind || 'blood_spot', result: f.result || '', status: f.result || '', left: f.left || '', right: f.right || '', where: f.where || '', note: f.note || '', ...w })
      if (kind === 'procedure') await daily.healthAdd('procedure', { name: f.name || 'vitamin_k', label: f.label || '', dose: f.dose || '', note: f.note || '', ...w })
      if (kind === 'body_event') await daily.healthAdd('body-event', { kind: f.kind || 'first_pee', label: f.label || '', note: f.note || '', ...w })
      if (kind === 'allergy') await daily.healthAdd('allergy', { what: f.what || '', reaction: f.reaction || '', severity: f.severity || 'unknown', note: f.note || '', ...w })
      if (kind === 'document') {
        if (!file) throw new Error('Choose a photo or PDF first')
        await daily.addDoc(file, { title: f.title, doc_kind: f.doc_kind || 'other', note: f.note, ...w })
      }
      onDone()
    } catch (e) { setMsg(e.message || 'Could not save') }
  }
  const resultsFor = { cchd: ['pass', 'fail', 'repeat'], blood_spot: ['sent', 'result', 'retest'], eye: ['pass', 'refer'], hip: ['pass', 'refer'] }[f.kind || 'blood_spot'] || []
  return (
    <div className={BOX} data-testid={`add-${kind}`}>
      <div className="font-bold">{ADDS.find(a => a[0] === kind)[1]}</div>
      {kind === 'lab' && (<>
        <Field label="Test"><Pick value={f.test || 'glucose'} onChange={v => setF({ ...f, test: v, value: '', unit: '', range: '' })} list={LABS} /></Field>
        {f.test === 'other' && <input className={IN} placeholder="Test name" onChange={e => set('test', e.target.value || 'other')} />}
        {PICK_RESULT[f.test]
          ? <Field label="Result"><Pick value={f.value || PICK_RESULT[f.test][0][0]} onChange={v => set('value', v)} list={PICK_RESULT[f.test]} /></Field>
          : (<>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Result"><input className={IN} placeholder="88 or negative" value={f.value || ''} onChange={e => set('value', e.target.value)} /></Field>
              <Field label="Unit"><input className={IN} placeholder="mg/dL" value={f.unit || ''} onChange={e => set('unit', e.target.value)} /></Field>
            </div>
            <Field label="Range printed on the result (optional)"><input className={IN} placeholder="e.g. 45-99" value={f.range || ''} onChange={e => set('range', e.target.value)} /></Field>
          </>)}
        <Field label="Where / who"><input className={IN} value={f.where || ''} onChange={e => set('where', e.target.value)} /></Field>
      </>)}
      {kind === 'screen' && (<>
        <Field label="Screen"><Pick value={f.kind || 'blood_spot'} onChange={v => setF({ ...f, kind: v, result: '' })} list={SCREENS} /></Field>
        {f.kind === 'hearing'
          ? <div className="grid grid-cols-2 gap-2">{['left', 'right'].map(s => <Field key={s} label={`${s} ear`}><Pick value={f[s] || 'pass'} onChange={v => set(s, v)} list={[['pass', 'Pass'], ['refer', 'Refer']]} /></Field>)}</div>
          : <Field label="Result"><Pick value={f.result || resultsFor[0]} onChange={v => set('result', v)} list={resultsFor.map(r => [r, r])} /></Field>}
        <Field label="Where / who"><input className={IN} value={f.where || ''} onChange={e => set('where', e.target.value)} /></Field>
      </>)}
      {kind === 'procedure' && (<>
        <Field label="What"><Pick value={f.name || 'vitamin_k'} onChange={v => set('name', v)} list={PROCS} /></Field>
        {f.name === 'other' && <input className={IN} placeholder="What was it" value={f.label || ''} onChange={e => set('label', e.target.value)} />}
        <Field label="Dose (optional)"><input className={IN} value={f.dose || ''} onChange={e => set('dose', e.target.value)} /></Field>
        {f.name === 'hepb_birth' && <p className="text-xs text-charcoal-500">This is also marked on the vaccine list, once.</p>}
      </>)}
      {kind === 'body_event' && (<>
        <Field label="What"><Pick value={f.kind || 'first_pee'} onChange={v => set('kind', v)} list={EVENTS} /></Field>
        {f.kind === 'other' && <input className={IN} placeholder="What happened" value={f.label || ''} onChange={e => set('label', e.target.value)} />}
        <p className="text-xs text-charcoal-500">Never type a Social Security number here; it is refused.</p>
      </>)}
      {kind === 'allergy' && (<>
        <Field label="What was it"><input className={IN} placeholder="food, medicine, soap…" value={f.what || ''} onChange={e => set('what', e.target.value)} /></Field>
        <Field label="Reaction"><input className={IN} value={f.reaction || ''} onChange={e => set('reaction', e.target.value)} /></Field>
        <Field label="How bad"><Pick value={f.severity || 'unknown'} onChange={v => set('severity', v)} list={['mild', 'moderate', 'severe', 'unknown'].map(x => [x, x])} /></Field>
      </>)}
      {kind === 'document' && (<>
        <Field label="Photo or PDF (stays on this family's box)"><input type="file" accept="application/pdf,image/*" className={IN} onChange={e => setFile(e.target.files?.[0] || null)} /></Field>
        <Field label="Title"><input className={IN} value={f.title || ''} onChange={e => set('title', e.target.value)} /></Field>
        <Field label="What is it"><Pick value={f.doc_kind || 'other'} onChange={v => set('doc_kind', v)} list={DOCS} /></Field>
      </>)}
      <Field label="Note"><input className={IN} value={f.note || ''} onChange={e => set('note', e.target.value)} /></Field>
      <Field label="When (blank = now; set it to back-fill)"><input type="datetime-local" className={IN} value={f.at || ''} onChange={e => set('at', e.target.value)} /></Field>
      {msg && <p className="text-sm text-red-500">{msg}</p>}
      <div className="grid grid-cols-2 gap-2"><button type="button" className={GHOST} onClick={onCancel}>Cancel</button><button type="button" className={BTN} onClick={save}>Save</button></div>
    </div>
  )
}

function BirthForm({ onDone, onCancel }) {
  const [st, setSt] = useState(null)
  const [f, setF] = useState({})
  const [msg, setMsg] = useState('')
  useEffect(() => {
    daily.birth().then(s => {
      const r = s.record, p = s.prefill
      setSt(s)
      const o = r ? { ...r, at: localInput(r.at) } : { at: p.at, weight_oz: p.weight_oz, weight_g: p.weight_g }
      const tot = o.weight_oz != null ? Number(o.weight_oz) : (o.weight_g ? o.weight_g / 28.3495 : null)  // stored as before; shown as lb + oz
      if (tot) { o.wl = Math.floor(Math.round(tot * 10) / 10 / 16); o.wo = Math.round((tot - o.wl * 16) * 10) / 10 }
      if (o.delivery_type && !DELIVERY_PICK.some(d => d[0] === o.delivery_type)) o.delivery_type = ''  // an old typed value: pick again
      o.w0 = `${o.wl ?? ''}|${o.wo ?? ''}`  // what the form showed first
      setF(o)
    }).catch(e => setMsg(e.message))
  }, [])
  const set = (k, v) => setF(o => ({ ...o, [k]: v }))
  const num = k => <input inputMode="decimal" className={IN} value={f[k] ?? ''} onChange={e => set(k, e.target.value)} />
  const txt = k => <input className={IN} value={f[k] ?? ''} onChange={e => set(k, e.target.value)} />
  const save = async () => {
    try {
      const b = { at: f.at }
      ;['gestational_weeks', 'gestational_days', 'apgar_1', 'apgar_5', 'length_in', 'head_in'].forEach(k => { if (f[k] !== '' && f[k] != null) b[k] = Number(f[k]) })
      if (`${f.wl ?? ''}|${f.wo ?? ''}` !== f.w0 && ((f.wl !== '' && f.wl != null) || (f.wo !== '' && f.wo != null))) b.weight_oz = Number(f.wl || 0) * 16 + Number(f.wo || 0)  // lb + oz in, ounces out
      ;['hospital', 'doctor', 'note'].forEach(k => { if (f[k] != null) b[k] = f[k] })
      if (f.delivery_type && DELIVERY_PICK.some(d => d[0] === f.delivery_type)) b.delivery_type = f.delivery_type  // only a picked value; an old typed one is left alone
      await daily.saveBirth(b)
      onDone()
    } catch (e) { setMsg(e.message || 'Could not save') }
  }
  if (!st) return <p className="text-charcoal-500">{msg || 'Loading…'}</p>
  return (
    <div className={BOX} data-testid="birth-form">
      <div className="font-bold">Birth record</div>
      <Field label="Born (date and time)"><input type="datetime-local" className={IN} value={f.at || ''} onChange={e => set('at', e.target.value)} /></Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Weeks">{num('gestational_weeks')}</Field><Field label="Days">{num('gestational_days')}</Field>
        <Field label="APGAR 1 min">{num('apgar_1')}</Field><Field label="APGAR 5 min">{num('apgar_5')}</Field>
        <Field label="Weight (lb)">{num('wl')}</Field><Field label="Weight (oz)">{num('wo')}</Field>
        <Field label="Length (in)">{num('length_in')}</Field><Field label="Head (in)">{num('head_in')}</Field>
      </div>
      <Field label="Delivery"><select className={IN} data-testid="pick-delivery" value={f.delivery_type || ''} onChange={e => set('delivery_type', e.target.value)}>{DELIVERY_PICK.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      <Field label="Hospital">{txt('hospital')}</Field>
      <Field label="Doctor">{txt('doctor')}</Field>
      <Field label="Note">{txt('note')}</Field>
      {(f.wl !== '' && f.wl != null) || (f.wo !== '' && f.wo != null) ? <p className="text-xs text-charcoal-500">= {Math.round((Number(f.wl || 0) * 16 + Number(f.wo || 0)) * 28.3495)} g</p> : null}
      {msg && <p className="text-sm text-red-500">{msg}</p>}
      <div className="grid grid-cols-2 gap-2"><button type="button" className={GHOST} onClick={onCancel}>Cancel</button><button type="button" className={BTN} onClick={save}>Save</button></div>
    </div>
  )
}

function RowSheet({ row, onDone, onCancel }) {
  const [note, setNote] = useState('')
  const [value, setValue] = useState(row.kind === 'lab' ? (row.edit_value ?? '') : '')
  const [at, setAt] = useState('')
  const [msg, setMsg] = useState('')
  const canTime = row.editable && !['measure', 'vaccine', 'milestone'].includes(row.kind)
  const run = fn => async () => { try { setMsg(''); await fn(); onDone() } catch (e) { setMsg(e.message || 'Could not save') } }
  const save = run(() => {
    const b = {}
    if (note) b.note = note
    if (row.kind === 'lab' && value.trim() && value !== (row.edit_value ?? '')) b.value = value  // only what changed
    if (at) b.at = at
    return daily.healthEdit(row.id, b)
  })
  const hide = run(() => (row.source === 'log' ? daily.babyHide(row.id) : daily.healthHide(row.id)))
  const restore = run(() => (row.source === 'log' ? daily.babyRestore(row.id) : daily.healthRestore(row.id)))
  return (
    <div className={BOX} data-testid="row-sheet">
      <div className="font-bold">{ICONS[row.kind]} {row.title} · {fmt(row.ts)}</div>
      <p className="text-sm">{[row.value, row.detail].filter(Boolean).join(' · ')}</p>
      {(row.attachments || []).map(a => <a key={a.id} className="block text-sm underline" href={daily.docUrl(a.id)} target="_blank" rel="noreferrer">📎 {a.title}</a>)}
      {row.kind === 'document' && <a className="block text-sm underline" href={daily.docUrl(row.id)} target="_blank" rel="noreferrer">Open the paper</a>}
      {row.editable && (<>
        {row.kind === 'lab' && (PICK_RESULT[row.test]
          ? <Field label="Result"><Pick value={value || PICK_RESULT[row.test][0][0]} onChange={setValue} list={PICK_RESULT[row.test]} /></Field>
          : <Field label="Result"><input className={IN} value={value} onChange={e => setValue(e.target.value)} /></Field>)}
        <Field label="Note"><input className={IN} value={note} placeholder="Replaces the note" onChange={e => setNote(e.target.value)} /></Field>
        {canTime && <Field label="Fix the time"><input type="datetime-local" className={IN} value={at} onChange={e => setAt(e.target.value)} /></Field>}
        <button type="button" className={BTN} onClick={save}>Save changes</button>
      </>)}
      {msg && <p className="text-sm text-red-500">{msg}</p>}
      <div className="grid grid-cols-2 gap-2">
        <button type="button" className={GHOST} onClick={onCancel}>Close</button>
        {row.hidden ? <button type="button" className={GHOST} onClick={restore}>Bring back</button> : <button type="button" className={GHOST} onClick={hide}>Hide (deleted after 30 days)</button>}
      </div>
    </div>
  )
}

export default function BabyTimeline() {
  const [data, setData] = useState(null)
  const [kind, setKind] = useState('')
  const [withDaily, setWithDaily] = useState(false)
  const [sheet, setSheet] = useState(null) // {t:'add',kind} | {t:'row',row} | {t:'birth'} | {t:'export'}
  const [err, setErr] = useState('')
  const [showHidden, setShowHidden] = useState(false)
  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams()
      if (kind) q.set('kinds', kind + (withDaily ? ',feed,diaper,sleep' : ''))
      else if (withDaily) q.set('daily', 'true')
      if (showHidden) q.set('include_hidden', 'true')
      setData(await daily.timeline(q.toString()))
    } catch (e) { setErr(e.message) }
  }, [kind, withDaily, showHidden])
  useEffect(() => { load() }, [load])
  const done = () => { setSheet(null); load() }
  const restore = async r => { try { await (r.source === 'log' ? daily.babyRestore(r.id) : daily.healthRestore(r.id)); load() } catch (e) { setErr(e.message) } }
  if (sheet?.t === 'export') return <BabyExport onClose={() => setSheet(null)} />
  if (!data) return <p className="mt-3 text-charcoal-500">{err || 'Loading…'}</p>
  return (
    <div className="space-y-3" data-testid="baby-timeline">
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter">
        {FILTERS.map(([k, l]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)} className={`rounded-full px-3 py-1.5 text-sm font-semibold ${kind === k ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{l}</button>)}
        <button type="button" data-testid="chip-hidden" aria-pressed={showHidden} onClick={() => setShowHidden(v => !v)} className={`rounded-full px-2.5 py-1 text-xs ${showHidden ? 'bg-orange-500 text-on-accent' : 'border border-dashed border-charcoal-400 text-charcoal-500'}`}>Show hidden</button>
        <button type="button" data-testid="chip-daily" aria-pressed={withDaily} onClick={() => setWithDaily(v => !v)} className={`rounded-full px-3 py-1.5 text-sm font-semibold ${withDaily ? 'bg-orange-500 text-on-accent' : 'border border-dashed border-charcoal-400'}`}>+ Feeds, diapers, sleep</button>
      </div>
      <div className="grid grid-cols-3 gap-1.5">
        {ADDS.map(([k, l]) => <button key={k} type="button" className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2 text-sm font-semibold" onClick={() => setSheet({ t: 'add', kind: k })}>+ {l}</button>)}
        <button type="button" className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2 text-sm font-semibold" onClick={() => setSheet({ t: 'birth' })}>Birth record</button>
        <button type="button" data-testid="print-export" className="col-span-2 rounded-xl bg-orange-500 text-on-accent py-2 text-sm font-bold" onClick={() => setSheet({ t: 'export' })}>Print / export</button>
      </div>
      {sheet?.t === 'add' && <AddSheet kind={sheet.kind} onDone={done} onCancel={() => setSheet(null)} />}
      {sheet?.t === 'birth' && <BirthForm onDone={done} onCancel={() => setSheet(null)} />}
      {sheet?.t === 'row' && <RowSheet row={sheet.row} onDone={done} onCancel={() => setSheet(null)} />}
      <ul className="divide-y divide-charcoal-200 dark:divide-charcoal-800" data-testid="timeline-rows">
        {data.rows.map(r => (
          <li key={`${r.source}-${r.id}`}>
            <button type="button" onClick={() => (r.kind === 'birth' ? setSheet({ t: 'birth' }) : setSheet({ t: 'row', row: r }))} className={`w-full text-left py-2.5 flex gap-2 items-start min-h-[44px] ${r.hidden ? 'opacity-50' : ''}`}>
              <span className="text-xl leading-6" aria-hidden="true">{ICONS[r.kind] || '•'}</span>
              <span className="flex-1 min-w-0 text-sm">
                <b className={r.flag ? 'text-red-500' : ''}>{r.title}</b>{r.value ? ` · ${r.value}` : ''}{r.attachments?.length ? ' 📎' : ''}{r.hidden ? ' · hidden' : ''}
                <br /><span className="text-charcoal-500">{fmt(r.ts)}{r.added_by ? ` · ${r.added_by}` : r.by ? ` · ${r.by}` : ''}{r.detail ? ` · ${r.detail}` : ''}</span>
                {r.flag && r.ask_doctor && <><br /><span className="text-red-500 font-semibold">{r.ask_doctor}</span></>}
              </span>
            </button>
            {r.hidden && <button type="button" data-testid="restore-row" className="ml-8 mb-2 text-sm font-semibold underline" onClick={() => restore(r)}>Restore</button>}
          </li>
        ))}
      </ul>
      {data.rows.length === 0 && <p className="text-sm text-charcoal-500">Nothing here yet. Add the birth record, then labs, screens and what was given.</p>}
      <p className="text-xs text-charcoal-500">Plain facts as the family entered them. Not medical advice; ask her doctor what a result means.</p>
    </div>
  )
}
