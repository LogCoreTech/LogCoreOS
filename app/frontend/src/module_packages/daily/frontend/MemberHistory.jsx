import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'
import { BLOOD_PICK } from './BabyProfile'

// One person's health history (Anthony, Jaylin, any grown-up): the same timeline the baby has, on their own
// page. Private to that person unless they switch "Share with spouse" on. Fixed choices are pickers; the server
// refuses anything outside the same lists. Plain facts only: no diagnosis, no advice.
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'
const BTN = 'w-full rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3'
const GHOST = 'rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-3 font-semibold'
const BOX = 'rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-2'
const PRINT_CSS = `@media print {
  body * { visibility: hidden !important; }
  #member-history, #member-history * { visibility: visible !important; }
  #member-history { position: absolute; left: 0; top: 0; width: 100%; background: #fff !important; color: #000 !important; padding: 12mm; }
  #member-history .no-print { display: none !important; }
}`
const ICONS = { vitals: '❤️', lab: '🩸', condition: '📋', surgery: '🏥', medicine: '💊', dose: '✅', allergy: '⚠️', vaccine: '💉', appointment: '🩺', family_history: '🌳', postpartum: '🤱', document: '📄' }
const WHERE = [['visit', 'At a visit'], ['home cuff', 'Home cuff']]
const LABS = [['a1c', 'A1C'], ['lipid_panel', 'Lipid panel'], ['cbc', 'CBC'], ['cmp', 'CMP'], ['tsh', 'Thyroid (TSH)'], ['vitamin_d', 'Vitamin D'], ['iron', 'Iron / ferritin'], ['psa', 'PSA'], ['other', 'Other']]
const STATUS = [['active', 'Active'], ['resolved', 'Resolved']]
const SEV = ['mild', 'moderate', 'severe', 'unknown'].map(x => [x, x])
const VACC = [['flu', 'Flu'], ['tdap_td', 'Tdap / Td'], ['covid', 'COVID'], ['shingles', 'Shingles'], ['pneumonia', 'Pneumonia'], ['hpv', 'HPV'], ['hep_b', 'Hepatitis B'], ['other', 'Other']]
const REL = ['mother', 'father', 'sister', 'brother', 'maternal grandmother', 'maternal grandfather', 'paternal grandmother', 'paternal grandfather', 'aunt', 'uncle', 'child', 'other'].map(x => [x, x])
const PP = [['checkup_6wk', '6-week checkup'], ['bp_check', 'Blood pressure check'], ['mood_screen', 'Mood screening score'], ['bleeding', 'Bleeding note'], ['stitches', 'Stitches / healing note'], ['feeding', 'Feeding / pumping note']]
const DOCK = [['lab_printout', 'Lab printout'], ['visit_summary', 'Visit summary'], ['imaging', 'Imaging'], ['insurance', 'Insurance'], ['other', 'Other']]
const T = (k, label, p) => ({ k, label, t: 'text', ...p })
const N = (k, label, p) => ({ k, label, t: 'num', ...p })
const D = (k, label) => ({ k, label, t: 'date' })
const P = (k, label, opts) => ({ k, label, t: 'pick', opts })
// kind -> [button label, REST path, fields]. Every fixed choice is a P() picker.
const KINDS = {
  vitals: ['Blood pressure', 'vitals', [N('sys', 'Top number (systolic)'), N('dia', 'Bottom number (diastolic)'), N('pulse', 'Pulse'), P('where', 'Where', WHERE)]],
  lab: ['Lab', 'lab', [P('test', 'Test', LABS), T('test_name', 'Test name', { onlyIf: f => f.test === 'other' }), T('value', 'Result'), T('unit', 'Unit'), T('range', 'Range printed on the result (optional)'), T('where', 'Where / who')]],
  condition: ['Condition', 'condition', [T('name', 'Condition, in the doctor\'s words'), P('status', 'Status', STATUS), D('ended_on', 'Ended on (if resolved)')]],
  surgery: ['Surgery', 'surgery', [T('name', 'What was done'), T('where', 'Where')]],
  medicine: ['Medicine', 'medicine', [T('name', 'Name'), T('dose', 'Dose'), T('why', 'Why'), D('stopped_on', 'Stopped on (blank = still taking)')]],
  dose: ['Dose taken', 'dose', [T('name', 'Medicine'), T('dose', 'Amount')]],
  allergy: ['Allergy', 'allergy', [T('what', 'What was it'), T('reaction', 'Reaction'), P('severity', 'How bad', SEV)]],
  vaccine: ['Vaccine', 'vaccine', [P('vaccine', 'Vaccine', VACC)]],
  appointment: ['Visit', 'appointment', [T('title', 'Visit'), T('provider', 'Provider'), T('said', 'What the doctor said')]],
  family_history: ['Family history', 'family-history', [P('relative', 'Who', REL), T('condition', 'Condition')]],
  postpartum: ['Postpartum', 'postpartum', [P('kind', 'What', PP), N('score', 'Score (a plain number from the clinic)', { onlyIf: f => f.kind === 'mood_screen' }), T('wording', 'The clinic\'s own words for the result', { onlyIf: f => f.kind === 'mood_screen' }), N('sys', 'Top number', { onlyIf: f => f.kind === 'bp_check' }), N('dia', 'Bottom number', { onlyIf: f => f.kind === 'bp_check' })]],
  document: ['Paper', null, []],
}
const FILTERS = [['', 'All'], ['vitals', 'Vitals'], ['lab', 'Labs'], ['condition', 'Conditions'], ['medicine', 'Medicines'], ['dose', 'Doses'], ['vaccine', 'Vaccines'], ['allergy', 'Allergies'], ['surgery', 'Surgery'], ['family_history', 'Family'], ['postpartum', 'Postpartum']]
// Screen-only: hide items that only fit the other sex (server sends sex + sex_only; unknown sex shows everything).
// Saved records are never filtered: they all still show in the list.
const fits = (data, key) => { const only = data?.sex_only?.[key]; return !only || !data?.sex || only === data.sex }
const fmt = iso => (iso ? new Date(iso).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '')
const Field = ({ label, children }) => <label className="block min-w-0 text-sm text-charcoal-500">{label}{children}</label>
const Pick = ({ value, onChange, list, ...r }) => <select className={IN} value={value} onChange={e => onChange(e.target.value)} {...r}>{list.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>

function AddSheet({ member, kind, data, onDone, onCancel }) {
  const [label, path, fields0] = KINDS[kind]
  const fields = fields0.map(x => (x.k === 'test' ? { ...x, opts: x.opts.filter(([v]) => fits(data, `lab:${v}`)) } : x))
  const [f, setF] = useState(() => Object.fromEntries(fields.filter(x => x.t === 'pick').map(x => [x.k, x.opts[0][0]])))
  const [file, setFile] = useState(null)
  const [at, setAt] = useState('')
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  const set = (k, v) => setF(o => ({ ...o, [k]: v }))
  const save = async () => {
    try {
      setMsg('')
      if (kind === 'document') {
        if (!file) throw new Error('Choose a photo or PDF first')
        await daily.memberAddDoc(member, file, { title: f.title, doc_kind: f.doc_kind || 'other', note, at })
      } else {
        const b = {}
        fields.forEach(x => {
          if (x.onlyIf && !x.onlyIf(f)) return
          const v = f[x.k]
          if (v === undefined || v === '') return
          b[x.k] = x.t === 'num' ? Number(v) : v
        })
        if (kind === 'lab' && f.test === 'other') { b.test = f.test_name || 'other'; delete b.test_name }
        if (note) b.note = note
        if (at) b.at = at
        await daily.memberAdd(member, path, b)
      }
      onDone()
    } catch (e) { setMsg(e.message || 'Could not save') }
  }
  return (
    <div className={BOX} data-testid={`add-${kind}`}>
      <div className="font-bold">{label}</div>
      {kind === 'document'
        ? (<>
          <Field label="Photo or PDF (stays on this family's box)"><input type="file" accept="application/pdf,image/*" className={IN} onChange={e => setFile(e.target.files?.[0] || null)} /></Field>
          <Field label="Title"><input className={IN} value={f.title || ''} onChange={e => set('title', e.target.value)} /></Field>
          <Field label="What is it"><Pick value={f.doc_kind || 'other'} onChange={v => set('doc_kind', v)} list={DOCK} /></Field>
        </>)
        : fields.filter(x => !x.onlyIf || x.onlyIf(f)).map(x => (
          <Field key={x.k} label={x.label}>
            {x.t === 'pick' ? <Pick value={f[x.k]} onChange={v => set(x.k, v)} list={x.opts} data-testid={`pick-${x.k}`} />
              : <input className={IN} type={x.t === 'date' ? 'date' : 'text'} inputMode={x.t === 'num' ? 'decimal' : undefined} value={f[x.k] ?? ''} onChange={e => set(x.k, e.target.value)} />}
          </Field>
        ))}
      <Field label="Note"><input className={IN} value={note} onChange={e => setNote(e.target.value)} /></Field>
      <Field label="When (blank = now; set it to back-fill)"><input type="datetime-local" className={IN} value={at} onChange={e => setAt(e.target.value)} /></Field>
      {msg && <p className="text-sm text-red-500">{msg}</p>}
      <div className="grid grid-cols-2 gap-2"><button type="button" className={GHOST} onClick={onCancel}>Cancel</button><button type="button" className={BTN} onClick={save}>Save</button></div>
    </div>
  )
}

function RowSheet({ member, row, onDone, onCancel }) {
  const [note, setNote] = useState('')
  const [value, setValue] = useState(row.kind === 'lab' ? (row.edit_value ?? '') : '')
  const [at, setAt] = useState('')
  const [msg, setMsg] = useState('')
  const run = fn => async () => { try { setMsg(''); await fn(); onDone() } catch (e) { setMsg(e.message || 'Could not save') } }
  const save = run(() => {
    const b = {}
    if (note) b.note = note
    if (row.kind === 'lab' && value.trim() && value !== (row.edit_value ?? '')) b.value = value
    if (at) b.at = at
    return daily.memberEdit(member, row.id, b)
  })
  return (
    <div className={BOX} data-testid="row-sheet">
      <div className="font-bold">{ICONS[row.kind]} {row.title} · {fmt(row.ts)}</div>
      <p className="text-sm">{[row.value, row.detail].filter(Boolean).join(' · ')}</p>
      {row.kind === 'document' && <a className="block text-sm underline" href={daily.memberDocUrl(member, row.id)} target="_blank" rel="noreferrer">Open the paper</a>}
      {row.editable && !row.hidden && (<>
        {row.kind === 'lab' && <Field label="Result"><input className={IN} value={value} onChange={e => setValue(e.target.value)} /></Field>}
        <Field label="Note"><input className={IN} value={note} placeholder="Replaces the note" onChange={e => setNote(e.target.value)} /></Field>
        <Field label="Fix the time"><input type="datetime-local" className={IN} value={at} onChange={e => setAt(e.target.value)} /></Field>
        <button type="button" className={BTN} onClick={save}>Save changes</button>
      </>)}
      {msg && <p className="text-sm text-red-500">{msg}</p>}
      <div className="grid grid-cols-2 gap-2">
        <button type="button" className={GHOST} onClick={onCancel}>Close</button>
        {row.hidden
          ? <button type="button" className={GHOST} onClick={run(() => daily.memberRestore(member, row.id))}>Bring back</button>
          : <button type="button" className={GHOST} onClick={run(() => daily.memberHide(member, row.id))}>Hide (deleted after 30 days)</button>}
      </div>
    </div>
  )
}

const PLAN_BLANK = { name: '', amount: '', mode: 'times', times: '08:00, 20:00', every: '8' }
const dueText = n => (n ? `${n.status === 'upcoming' ? 'next' : n.status === 'due' ? 'due now' : 'overdue'}: ${fmt(n.due_at)}` : 'no dose due')

// The medicine view: plans with "next due", a one-tap "Took it", the doses taken lately, and a plan form.
function Medicines({ member, onChange, helper = false }) {
  const [m, setM] = useState(null)
  const [form, setForm] = useState(null)
  const [msg, setMsg] = useState('')
  const load = useCallback(() => daily.memberMeds(member).then(setM).catch(e => setMsg(e.message || 'Could not load')), [member])
  useEffect(() => { load() }, [load])
  const run = fn => async () => { try { setMsg(''); await fn(); await load(); onChange?.() } catch (e) { setMsg(e.message || 'Could not save') } }
  const savePlan = run(async () => {
    const b = { name: form.name, amount: form.amount }
    if (form.mode === 'times') b.times = form.times.split(',').map(x => x.trim()).filter(Boolean)
    else b.every_hours = Number(form.every)
    await daily.memberPlanAdd(member, b)
    setForm(null)
  })
  if (!m) return <p className="text-sm text-charcoal-500">{msg || 'Loading medicines…'}</p>
  return (
    <div className={BOX} data-testid="medicines">
      <div className="font-bold">💊 Medicines and doses</div>
      <p className="text-sm" data-testid="next-dose">{m.next ? `${m.next.name}${m.next.amount ? ` ${m.next.amount}` : ''} · ${dueText(m.next)}` : 'No dose plan yet.'}</p>
      {m.plans.map(p => (
        <div key={p.id} className="rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-2 text-sm space-y-1.5" data-testid="med-plan">
          <div><b>{p.name}</b>{p.amount ? ` · ${p.amount}` : ''}<br /><span className="text-charcoal-500">{p.every_hours ? `every ${p.every_hours} h after the last dose` : `at ${p.times.join(', ')}`} · {dueText(p.next_due)}{p.added_by ? ` · ${p.added_by}` : ''}</span></div>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className="rounded-xl bg-orange-500 text-on-accent font-bold min-h-[44px]" onClick={run(() => daily.memberAdd(member, 'dose', { name: p.name, dose: p.amount }))}>Took it now</button>
            {!helper && <button type="button" className={GHOST} onClick={run(() => daily.memberPlanHide(member, p.id))}>Hide plan</button>}
          </div>
        </div>
      ))}
      {m.recent_doses.length > 0 && <div className="text-sm"><b>Taken lately</b>{m.recent_doses.slice(0, 5).map(d => <div key={d.id} className="text-charcoal-500">{d.name}{d.dose ? ` ${d.dose}` : ''} · {fmt(d.at)}{d.added_by ? ` · ${d.added_by}` : ''}</div>)}</div>}
      {form
        ? (<div className="space-y-2" data-testid="plan-form">
          <Field label="Medicine"><input className={IN} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Amount per dose"><input className={IN} value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} /></Field>
          <Field label="When"><Pick value={form.mode} onChange={v => setForm({ ...form, mode: v })} list={[['times', 'At set times each day'], ['every', 'Every N hours after the last dose']]} /></Field>
          {form.mode === 'times'
            ? <Field label="Times (24-hour, comma between)"><input className={IN} value={form.times} onChange={e => setForm({ ...form, times: e.target.value })} /></Field>
            : <Field label="Hours between doses"><input className={IN} inputMode="decimal" value={form.every} onChange={e => setForm({ ...form, every: e.target.value })} /></Field>}
          <div className="grid grid-cols-2 gap-2"><button type="button" className={GHOST} onClick={() => setForm(null)}>Cancel</button><button type="button" className={BTN} onClick={savePlan}>Save plan</button></div>
        </div>)
        : <button type="button" className={GHOST + ' w-full'} onClick={() => setForm({ ...PLAN_BLANK })}>+ Dose plan with reminders</button>}
      {msg && <p className="text-sm text-red-500">{msg}</p>}
    </div>
  )
}

function Export({ member, name, onClose }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { daily.memberExport(member).then(setD).catch(e => setErr(e.message || 'Could not load')) }, [member])
  if (!d) return <p className="text-charcoal-500">{err || 'Loading…'}</p>
  return (
    <div className="space-y-3" data-testid="member-export">
      <style>{PRINT_CSS}</style>
      <div className="no-print grid grid-cols-2 gap-2">
        <button type="button" onClick={onClose} className="min-h-[44px] rounded-xl border border-charcoal-300 dark:border-charcoal-700 font-semibold">Back</button>
        <button type="button" onClick={() => window.print()} className="min-h-[44px] rounded-xl bg-orange-500 text-on-accent font-bold">Print / save as PDF</button>
      </div>
      <div id="member-history" className="rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 text-sm space-y-3 bg-white text-black">
        <div className="text-lg font-bold">{name} — health history</div>
        {d.blood_type && <div>Blood type: {d.blood_type === 'Unknown' ? 'not known yet' : d.blood_type}</div>}
        {(d.allergies || []).length > 0 && <div><div className="font-bold">Allergies</div>{d.allergies.map(a => <div key={a.id}>{a.what}{a.reaction ? ` — ${a.reaction}` : ''}</div>)}</div>}
        {d.rows.map(r => (
          <div key={`${r.source}-${r.id}`} className="border-t border-charcoal-300 py-2 break-words">
            <div className="font-bold">{fmt(r.ts)} · {r.title}</div>
            {(r.value || r.flag) && <div>{r.value}{r.flag ? ' ⚑' : ''}</div>}
            {(r.detail || r.flag) && <div className="text-xs">{[r.detail, r.flag && r.ask_doctor].filter(Boolean).join(' · ')}</div>}
          </div>
        ))}
        {d.rows.length === 0 && <p>Nothing logged yet.</p>}
        <p className="text-xs">{d.profile_note} Ranges shown are the ones printed on each result. ⚑ = ask your doctor.</p>
      </div>
    </div>
  )
}

// `helper`: a helper (Guest) reads and adds only; no settings, edit, hide or print (the server refuses them).
export default function MemberHistory({ member = 'me', name = 'My', helper = false }) {
  const [data, setData] = useState(null)
  const [mine, setMine] = useState(null)
  const [kind, setKind] = useState('')
  const [sheet, setSheet] = useState(null)
  const [showHidden, setShowHidden] = useState(false)
  const [err, setErr] = useState('')
  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams()
      if (kind) q.set('kinds', kind)
      if (showHidden) q.set('include_hidden', 'true')
      setData(await daily.memberTimeline(member, q.toString()))
      const l = await daily.memberList()
      setMine(l.members.find(m => m.me) || null)
    } catch (e) { setErr(e.message) }
  }, [member, kind, showHidden])
  useEffect(() => { load() }, [load])
  const done = () => { setSheet(null); load() }
  const flipWrite = async () => { try { await daily.memberSpouseWrite(!data.spouse_write); load() } catch (e) { setErr(e.message) } }
  const flipHelper = async () => { try { await daily.memberHelperHealth(!mine.helper_health); load() } catch (e) { setErr(e.message) } }
  const flip = async () => { try { await daily.memberShare(!mine.share_with_spouse); load() } catch (e) { setErr(e.message) } }
  const setBlood = async v => { try { await daily.memberSetBlood(member, v); load() } catch (e) { setErr(e.message) } }
  if (sheet?.t === 'export') return <Export member={member} name={name} onClose={() => setSheet(null)} />
  if (!data) return <p className="mt-3 text-charcoal-500">{err || 'Loading…'}</p>
  return (
    <div className="space-y-3" data-testid="member-history">
      {!helper && <div className={BOX}>
        <Field label="Blood type (from your profile)">
          <Pick value={data.blood_type || ''} onChange={v => v && setBlood(v)} list={BLOOD_PICK} data-testid="pick-blood" />
        </Field>
        {mine && data.is_owner && (
          <label className="flex items-center gap-3 min-h-[44px] text-sm" data-testid="share-switch">
            <input type="checkbox" className="h-6 w-6" checked={!!mine.share_with_spouse} onChange={flip} />
            <span><b>Share with spouse</b><br /><span className="text-charcoal-500">{mine.share_with_spouse ? 'Your spouse can read this history.' : 'Private: only you can see this history.'}</span></span>
          </label>
        )}
        {mine && data.is_owner && (
          <label className="flex items-center gap-3 min-h-[44px] text-sm" data-testid="helper-switch">
            <input type="checkbox" className="h-6 w-6" checked={!!mine.helper_health} onChange={flipHelper} />
            <span><b>Let a helper see and add to my health</b><br /><span className="text-charcoal-500">{mine.helper_health ? 'ON: a helper a parent picked for my health can read this page and add records.' : 'OFF: a helper can\'t see my health, even if a parent picked me.'}</span></span>
          </label>
        )}
        {data.is_owner ? (
          <label className="flex items-center gap-3 min-h-[44px] text-sm" data-testid="write-switch">
            <input type="checkbox" className="h-6 w-6" checked={!!data.spouse_write} onChange={flipWrite} />
            <span><b>Let my spouse (and Altair on his key) add and fix my health history</b><br /><span className="text-charcoal-500">{data.spouse_write ? 'ON: they can read this page and add, fix or hide health records. Your journal and notes stay private.' : 'OFF: only you can read or change this history.'}</span></span>
          </label>
        ) : (
          <p className="text-sm text-charcoal-500" data-testid="write-state">{name} lets you read and add to this history: {data.spouse_write ? 'yes' : 'no'}. Her journal and notes are never included.</p>
        )}
      </div>}
      <Medicines member={member} onChange={load} helper={helper} />
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter">
        {FILTERS.filter(([k]) => fits(data, k)).map(([k, l]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)} className={`rounded-full min-h-[44px] px-3 text-sm font-semibold ${kind === k ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{l}</button>)}
        {!helper && <button type="button" aria-pressed={showHidden} onClick={() => setShowHidden(v => !v)} className={`rounded-full min-h-[44px] px-3 text-xs ${showHidden ? 'bg-orange-500 text-on-accent' : 'border border-dashed border-charcoal-400 text-charcoal-500'}`}>Show hidden</button>}
      </div>
      <div className="grid gap-1.5" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(8rem, 1fr))" }}>
        {Object.entries(KINDS).filter(([k]) => !(helper && k === "document") && fits(data, k)).map(([k, [l]]) => <button key={k} type="button" className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 min-h-[44px] px-2 text-sm font-semibold" onClick={() => setSheet({ t: 'add', kind: k })}>+ {l}</button>)}
        {!helper && <button type="button" data-testid="print-export" className="col-span-full rounded-xl bg-orange-500 text-on-accent min-h-[44px] text-sm font-bold" onClick={() => setSheet({ t: 'export' })}>Print / export for my doctor</button>}
      </div>
      {sheet?.t === 'add' && <AddSheet member={member} kind={sheet.kind} data={data} onDone={done} onCancel={() => setSheet(null)} />}
      {sheet?.t === 'row' && <RowSheet member={member} row={sheet.row} onDone={done} onCancel={() => setSheet(null)} />}
      {data.warning && <p className="rounded-xl border border-red-300 bg-red-50 dark:bg-red-950/40 text-red-900 dark:text-red-200 p-3 text-sm font-semibold">{data.warning}</p>}
      {err && <p className="text-sm text-red-500">{err}</p>}
      <ul className="divide-y divide-charcoal-200 dark:divide-charcoal-800" data-testid="timeline-rows">
        {data.rows.map(r => (
          <li key={r.id}>
            <button type="button" onClick={() => !helper && setSheet({ t: 'row', row: r })} className={`w-full text-left py-2.5 flex gap-2 items-start min-h-[44px] ${r.hidden ? 'opacity-50' : ''}`}>
              <span className="text-xl leading-6" aria-hidden="true">{ICONS[r.kind] || '•'}</span>
              <span className="flex-1 min-w-0 text-sm">
                <b className={r.flag ? 'text-red-500' : ''}>{r.title}</b>{r.value ? ` · ${r.value}` : ''}{r.hidden ? ' · hidden' : ''}
                <br /><span className="text-charcoal-500">{fmt(r.ts)}{r.detail ? ` · ${r.detail}` : ''}{r.added_by ? ` · ${r.added_by}` : ''}{r.edited_by ? ` · ${r.edited_by}` : ''}</span>
                {r.flag && r.ask_doctor && <><br /><span className="text-red-500 font-semibold">{r.ask_doctor}</span></>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {data.rows.length === 0 && <p className="text-sm text-charcoal-500">Nothing here yet. Add a blood pressure, a lab, a medicine or a visit.</p>}
      <p className="text-xs text-charcoal-500">Plain facts as you entered them. Not medical advice; ask your doctor what a result means.</p>
    </div>
  )
}
