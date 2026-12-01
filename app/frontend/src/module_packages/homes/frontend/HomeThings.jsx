import { useEffect, useState } from 'react'
import { Car, ChevronRight, Hammer, Package, Plus, Refrigerator, Sofa, Tv, Wrench, X } from 'lucide-react'
import { homes as homesApi } from './api'
import ConfirmDialog from '../../../components/ConfirmDialog'
import { isoToday } from '../../../lib/whenWords'

// Things in a home (appliances, systems) with their warranties, and home
// projects with a budget and what has been spent (family rework, 2026-11-30).
// Both are part of the home's own record; spending on a project is every
// Finance expense tagged with the project's tag.
//
// Module redesign (2026-11-30, mockups/homes.html): both are plain rows with
// one grey line on the home's page; tapping a row opens it to change or
// remove it.

const KINDS = ['appliance', 'system', 'electronics', 'furniture', 'vehicle', 'other']
export const STATUSES = [['idea', 'Idea'], ['planned', 'Planned'], ['doing', 'Doing'], ['done', 'Done']]
const KIND_ICON = { appliance: Refrigerator, system: Wrench, electronics: Tv, furniture: Sofa, vehicle: Car, other: Package }
const PREVIEW = 3

export function money(cents) {
  if (cents === null || cents === undefined) return '—'
  return (cents / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
}

function toCents(text) {
  const n = parseFloat(String(text ?? '').replace(/[$,\s]/g, ''))
  return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null
}

/** A small rounded icon tile at the start of a row. */
export function RowIcon({ icon: Icon, tone = '' }) {
  return (
    <span className={`w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center shrink-0 ${tone || 'bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-700 dark:text-charcoal-200'}`} aria-hidden="true">
      <Icon className="w-[18px] h-[18px]" strokeWidth={1.75} />
    </span>
  )
}

export function thingIcon(thing) {
  return KIND_ICON[thing?.kind] || Package
}

// "warranty to Jan 12" / "warranty to 2031" / "warranty ended"
function warrantyWords(until, today) {
  if (!until) return ''
  if (until < today) return 'warranty ended'
  const sameYear = until.slice(0, 4) === today.slice(0, 4)
  const nextYear = Number(until.slice(0, 4)) === Number(today.slice(0, 4)) + 1
  const label = sameYear || nextYear
    ? new Date(`${until}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
    : until.slice(0, 4)
  return `warranty to ${label}`
}

function Modal({ title, onClose, children }) {
  return (
    <div className="modal-overlay">
      <div className="modal-card p-5 max-w-sm">
        <div className="flex items-center justify-between gap-2 mb-4">
          <h3 className="font-semibold text-lg min-w-0">{title}</h3>
          <button onClick={onClose} aria-label="Close" className="btn-icon w-10 h-10 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function ThingForm({ home, pool, thing, onClose, onSaved }) {
  const [f, setF] = useState({
    name: thing?.name || '', kind: thing?.kind || 'appliance', room: thing?.room || '',
    brand: thing?.brand || '', model: thing?.model || '', serial: thing?.serial || '',
    purchased_on: thing?.purchased_on || '', warranty_until: thing?.warranty_until || '',
    price: thing?.price_cents != null ? String(thing.price_cents / 100) : '', notes: thing?.notes || '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(null)
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))

  async function save(e) {
    e.preventDefault()
    setBusy(true); setError('')
    const body = {
      name: f.name, kind: f.kind, room: f.room, brand: f.brand, model: f.model, serial: f.serial,
      purchased_on: f.purchased_on || null, warranty_until: f.warranty_until || null,
      price_cents: f.price ? toCents(f.price) : null, notes: f.notes, pool: !!pool,
    }
    try {
      if (thing) await homesApi.updateThing(home.id, thing.id, body)
      else await homesApi.addThing(home.id, body)
      onSaved()
    } catch (err) { setError(err.message || 'Could not save'); setBusy(false) }
  }

  function askRemove() {
    setConfirm({
      title: 'Remove thing', message: `Remove "${thing.name}" from this home?`, confirmLabel: 'Remove', danger: true,
      onConfirm: async () => { setConfirm(null); await homesApi.removeThing(home.id, thing.id, pool); onSaved() },
    })
  }

  return (
    <Modal title={thing ? 'Edit thing' : 'Add a thing'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <input className="input" placeholder="What is it? (e.g. Water heater)" value={f.name} onChange={e => set('name', e.target.value)} maxLength={120} required autoFocus />
        <div className="grid grid-cols-2 gap-2">
          <select className="input" value={f.kind} onChange={e => set('kind', e.target.value)} aria-label="Kind">
            {KINDS.map(k => <option key={k} value={k}>{k[0].toUpperCase() + k.slice(1)}</option>)}
          </select>
          <input className="input" placeholder="Room" value={f.room} onChange={e => set('room', e.target.value)} maxLength={120} />
          <input className="input" placeholder="Brand" value={f.brand} onChange={e => set('brand', e.target.value)} maxLength={120} />
          <input className="input" placeholder="Model" value={f.model} onChange={e => set('model', e.target.value)} maxLength={120} />
        </div>
        <input className="input" placeholder="Serial number" value={f.serial} onChange={e => set('serial', e.target.value)} maxLength={120} />
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-charcoal-500 dark:text-charcoal-400">Bought on
            <input type="date" className="input mt-1" value={f.purchased_on} onChange={e => set('purchased_on', e.target.value)} />
          </label>
          <label className="text-xs text-charcoal-500 dark:text-charcoal-400">Warranty until
            <input type="date" className="input mt-1" value={f.warranty_until} onChange={e => set('warranty_until', e.target.value)} />
          </label>
        </div>
        <input className="input" inputMode="decimal" placeholder="Price paid ($)" value={f.price} onChange={e => set('price', e.target.value)} />
        <textarea className="input resize-none" rows={2} placeholder="Notes (filter size, who installed it…)" value={f.notes} onChange={e => set('notes', e.target.value)} maxLength={2000} />
        <p className="text-[11px] text-charcoal-400">You&apos;ll get a reminder a month before the warranty ends.</p>
        {error && <p className="text-sm text-red-500">{error}</p>}
        <div className="flex gap-2">
          <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
          <button type="submit" disabled={busy || !f.name.trim()} className="btn-primary flex-1">{busy ? 'Saving…' : 'Save'}</button>
        </div>
        {thing && (
          <button type="button" onClick={askRemove} className="btn-danger-ghost w-full">Remove from this home</button>
        )}
      </form>
      {confirm && <ConfirmDialog {...confirm} onCancel={() => setConfirm(null)} />}
    </Modal>
  )
}

export function ProjectForm({ home, pool, project, onClose, onSaved }) {
  const [f, setF] = useState({
    name: project?.name || '', status: project?.status || 'idea',
    budget: project?.budget_cents != null ? String(project.budget_cents / 100) : '',
    started_on: project?.started_on || '', finished_on: project?.finished_on || '', notes: project?.notes || '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(null)
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))

  async function save(e) {
    e.preventDefault()
    setBusy(true); setError('')
    const body = {
      name: f.name, status: f.status, budget_cents: f.budget ? toCents(f.budget) : null,
      started_on: f.started_on || null, finished_on: f.finished_on || null, notes: f.notes, pool: !!pool,
    }
    try {
      if (project) await homesApi.updateProject(home.id, project.id, body)
      else await homesApi.addProject(home.id, body)
      onSaved()
    } catch (err) { setError(err.message || 'Could not save'); setBusy(false) }
  }

  function askDelete() {
    setConfirm({
      title: 'Delete project', message: `Delete "${project.name}"? Its expenses stay in Finance.`, confirmLabel: 'Delete', danger: true,
      onConfirm: async () => { setConfirm(null); await homesApi.removeProject(home.id, project.id, pool); onSaved() },
    })
  }

  return (
    <Modal title={project ? 'Edit project' : 'New project'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <input className="input" placeholder="Project (e.g. Fence repair)" value={f.name} onChange={e => set('name', e.target.value)} maxLength={100} required autoFocus />
        <div className="grid grid-cols-2 gap-2">
          <select className="input" value={f.status} onChange={e => set('status', e.target.value)} aria-label="Status">
            {STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <input className="input" inputMode="decimal" placeholder="Budget ($)" value={f.budget} onChange={e => set('budget', e.target.value)} />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-charcoal-500 dark:text-charcoal-400">Started
            <input type="date" className="input mt-1" value={f.started_on} onChange={e => set('started_on', e.target.value)} />
          </label>
          <label className="text-xs text-charcoal-500 dark:text-charcoal-400">Finished
            <input type="date" className="input mt-1" value={f.finished_on} onChange={e => set('finished_on', e.target.value)} />
          </label>
        </div>
        <textarea className="input resize-none" rows={2} placeholder="Notes" value={f.notes} onChange={e => set('notes', e.target.value)} maxLength={2000} />
        {project?.tag && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 break-words">
            Tag its expenses in Money with <span className="font-mono">{project.tag}</span> and the cost adds up by itself.
          </p>
        )}
        {error && <p className="text-sm text-red-500">{error}</p>}
        <div className="flex gap-2">
          <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
          <button type="submit" disabled={busy || !f.name.trim()} className="btn-primary flex-1">{busy ? 'Saving…' : 'Save'}</button>
        </div>
        {project && (
          <button type="button" onClick={askDelete} className="btn-danger-ghost w-full">Delete project</button>
        )}
      </form>
      {confirm && <ConfirmDialog {...confirm} onCancel={() => setConfirm(null)} />}
    </Modal>
  )
}

function SectionHead({ title, count, expanded, onToggle }) {
  return (
    <div className="flex items-baseline justify-between gap-2 mb-1">
      <h2 className="section-label">{title}</h2>
      {count > PREVIEW && (
        <button type="button" onClick={onToggle} className="text-[13px] text-charcoal-600 dark:text-charcoal-300 hover:text-fg min-h-[44px] -my-3 px-1">
          {expanded ? 'Fewer ‹' : `All ${count} ›`}
        </button>
      )}
    </div>
  )
}

function AddRow({ label, onClick }) {
  return (
    <button type="button" onClick={onClick} className="w-full flex items-center gap-3 min-h-[52px] py-1.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 text-left text-[15px] text-charcoal-500 dark:text-charcoal-400 hover:text-fg transition-colors">
      <RowIcon icon={Plus} />
      <span className="min-w-0">{label}</span>
    </button>
  )
}

/** A row on the home's page: icon, title, one grey line, an optional right side. */
export function HomeRow({ icon, tone, title, meta, right, onClick, chevron = false, children }) {
  const body = (
    <>
      <RowIcon icon={icon} tone={tone} />
      <span className="flex-1 min-w-0">
        <span className="flex items-baseline justify-between gap-2">
          <span className="text-[15px] leading-snug truncate">{title}</span>
          {right && <span className="text-[13px] tabular-nums text-charcoal-500 dark:text-charcoal-400 shrink-0">{right}</span>}
        </span>
        {meta && <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{meta}</span>}
        {children}
      </span>
      {chevron && <ChevronRight className="w-[18px] h-[18px] text-charcoal-400 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
    </>
  )
  const cls = 'w-full flex items-center gap-3 min-h-[52px] py-1.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 text-left'
  return onClick
    ? <button type="button" onClick={onClick} className={`${cls} hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors`}>{body}</button>
    : <div className={cls}>{body}</div>
}

export function ThingsSection({ home, canEdit, onOpen, onAdd }) {
  const [expanded, setExpanded] = useState(false)
  const today = isoToday()
  const things = [...(home.things || [])].sort((a, b) => (a.room || '~').localeCompare(b.room || '~') || a.name.localeCompare(b.name))
  if (things.length === 0 && !canEdit) return null
  const shown = expanded ? things : things.slice(0, PREVIEW)

  return (
    <section>
      <SectionHead title="Things" count={things.length} expanded={expanded} onToggle={() => setExpanded(x => !x)} />
      {shown.map(t => (
        <HomeRow
          key={t.id}
          icon={thingIcon(t)}
          title={t.name}
          meta={[t.brand, t.room, warrantyWords(t.warranty_until, today)].filter(Boolean).join(' · ') || (t.kind ? t.kind[0].toUpperCase() + t.kind.slice(1) : '')}
          onClick={canEdit ? () => onOpen(t) : undefined}
        />
      ))}
      {things.length === 0 && <AddRow label="Add the furnace, water heater, fridge…" onClick={onAdd} />}
    </section>
  )
}

export function ProjectsSection({ home, pool, canEdit, onOpen, onAdd }) {
  const [expanded, setExpanded] = useState(false)
  const [spent, setSpent] = useState({})
  const projects = home.projects || []

  useEffect(() => {
    if (!projects.length) return
    homesApi.projectCosts(home.id, pool).then(setSpent).catch(() => setSpent({}))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [home.id, pool, home.updated_at])

  if (projects.length === 0 && !canEdit) return null
  // Open projects first (doing, planned, idea), finished ones last.
  const order = { doing: 0, planned: 1, idea: 2, done: 3 }
  const sorted = [...projects].sort((a, b) => (order[a.status] ?? 4) - (order[b.status] ?? 4))
  const shown = expanded ? sorted : sorted.slice(0, PREVIEW)

  return (
    <section>
      <SectionHead title="Projects" count={projects.length} expanded={expanded} onToggle={() => setExpanded(x => !x)} />
      {shown.map(p => {
        const used = spent[p.id] || 0
        const status = STATUSES.find(([v]) => v === p.status)?.[1]
        const over = p.budget_cents != null && used > p.budget_cents
        const pct = p.budget_cents ? Math.min(100, Math.round((used / p.budget_cents) * 100)) : null
        const right = p.budget_cents != null
          ? `${status} · ${money(used)} of ${money(p.budget_cents)}`
          : used > 0 ? `${status} · ${money(used)} spent` : status
        return (
          <HomeRow key={p.id} icon={Hammer} title={p.name} right={right} onClick={canEdit ? () => onOpen(p) : undefined}>
            {pct !== null && (
              <span className="block h-1.5 rounded-full bg-charcoal-100 dark:bg-charcoal-800 mt-1.5 overflow-hidden" role="img" aria-label={`${pct}% of the budget spent`}>
                <span className={`block h-full rounded-full ${over ? 'bg-red-600' : 'bg-charcoal-700 dark:bg-charcoal-300'}`} style={{ width: `${pct}%` }} />
              </span>
            )}
            {over && <span className="block text-xs text-red-600 dark:text-red-400 mt-0.5">{money(used - p.budget_cents)} over</span>}
          </HomeRow>
        )
      })}
      {projects.length === 0 && <AddRow label="Plan a project (a new deck, a fence repair…)" onClick={onAdd} />}
    </section>
  )
}

