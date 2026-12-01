import { useEffect, useState } from 'react'
import { Pencil, X } from 'lucide-react'
import { homes as homesApi } from './api'
import ConfirmDialog from '../../../components/ConfirmDialog'

// Things in a home (appliances, systems) with their warranties, and home
// projects with a budget and what has been spent (family rework, 2026-11-30).
// Both are part of the home's own record; spending on a project is every
// Finance expense tagged with the project's tag.

const KINDS = ['appliance', 'system', 'electronics', 'furniture', 'vehicle', 'other']
const STATUSES = [['idea', 'Idea'], ['planned', 'Planned'], ['doing', 'Doing'], ['done', 'Done']]

function money(cents) {
  if (cents === null || cents === undefined) return '—'
  return (cents / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
}

function toCents(text) {
  const n = parseFloat(String(text ?? '').replace(/[$,\s]/g, ''))
  return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null
}

function warrantyNote(until) {
  if (!until) return null
  const days = Math.ceil((new Date(`${until}T12:00:00`) - new Date()) / 86400000)
  if (days < 0) return { text: 'Warranty ended', tone: 'text-charcoal-400' }
  if (days <= 30) return { text: `Warranty ends in ${days} day${days === 1 ? '' : 's'}`, tone: 'text-orange-500' }
  return { text: `Warranty until ${until}`, tone: 'text-charcoal-500 dark:text-charcoal-400' }
}

function Modal({ title, onClose, children }) {
  return (
    <div className="modal-overlay">
      <div className="modal-card p-5 max-w-sm">
        <div className="flex items-center justify-between gap-2 mb-4">
          <h3 className="font-semibold text-lg min-w-0">{title}</h3>
          <button onClick={onClose} aria-label="Close" className="btn-icon w-8 h-8 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

function ThingForm({ home, pool, thing, onClose, onSaved }) {
  const [f, setF] = useState({
    name: thing?.name || '', kind: thing?.kind || 'appliance', room: thing?.room || '',
    brand: thing?.brand || '', model: thing?.model || '', serial: thing?.serial || '',
    purchased_on: thing?.purchased_on || '', warranty_until: thing?.warranty_until || '',
    price: thing?.price_cents != null ? String(thing.price_cents / 100) : '', notes: thing?.notes || '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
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
      </form>
    </Modal>
  )
}

function ProjectForm({ home, pool, project, onClose, onSaved }) {
  const [f, setF] = useState({
    name: project?.name || '', status: project?.status || 'idea',
    budget: project?.budget_cents != null ? String(project.budget_cents / 100) : '',
    started_on: project?.started_on || '', finished_on: project?.finished_on || '', notes: project?.notes || '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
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
        {error && <p className="text-sm text-red-500">{error}</p>}
        <div className="flex gap-2">
          <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
          <button type="submit" disabled={busy || !f.name.trim()} className="btn-primary flex-1">{busy ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </Modal>
  )
}

export function ThingsTab({ home, pool, canEdit, onChanged }) {
  const [editing, setEditing] = useState(null) // null | 'new' | thing
  const [confirm, setConfirm] = useState(null)
  const things = [...(home.things || [])].sort((a, b) => (a.room || '~').localeCompare(b.room || '~') || a.name.localeCompare(b.name))

  return (
    <div className="space-y-3">
      {canEdit && (
        <div className="flex justify-end">
          <button onClick={() => setEditing('new')} className="btn-secondary">+ Thing</button>
        </div>
      )}
      {things.length === 0 ? (
        <div className="card p-8 text-center text-sm text-charcoal-500 dark:text-charcoal-400">
          Keep track of appliances and systems here: where they are, model and serial, and when the warranty runs out.
        </div>
      ) : (
        <div className="card">
          {things.map(t => {
            const w = warrantyNote(t.warranty_until)
            return (
              <div key={t.id} className="row items-start">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium break-words">{t.name}{t.room && <span className="text-charcoal-500 dark:text-charcoal-400 font-normal"> · {t.room}</span>}</p>
                  <p className="text-xs text-charcoal-500 dark:text-charcoal-400 break-words">{[t.brand, t.model, t.serial && `SN ${t.serial}`].filter(Boolean).join(' · ') || t.kind}</p>
                  {w && <p className={`text-xs ${w.tone}`}>{w.text}</p>}
                </div>
                {canEdit && (
                  <div className="flex gap-1 shrink-0">
                    <button onClick={() => setEditing(t)} aria-label={`Edit ${t.name}`} className="btn-icon w-8 h-8"><Pencil className="w-4 h-4" strokeWidth={1.75} /></button>
                    <button
                      onClick={() => setConfirm({
                        title: 'Remove thing', message: `Remove "${t.name}" from this home?`, confirmLabel: 'Remove', danger: true,
                        onConfirm: async () => { setConfirm(null); await homesApi.removeThing(home.id, t.id, pool); onChanged() },
                      })}
                      aria-label={`Remove ${t.name}`}
                      className="btn-icon w-8 h-8 hover:text-red-500"
                    ><X className="w-4 h-4" strokeWidth={1.75} /></button>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      {editing && (
        <ThingForm home={home} pool={pool} thing={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged() }} />
      )}
      {confirm && <ConfirmDialog {...confirm} onCancel={() => setConfirm(null)} />}
    </div>
  )
}

export function ProjectsTab({ home, pool, canEdit, onChanged }) {
  const [editing, setEditing] = useState(null)
  const [spent, setSpent] = useState({})
  const [confirm, setConfirm] = useState(null)
  const projects = home.projects || []

  useEffect(() => {
    if (!projects.length) return
    homesApi.projectCosts(home.id, pool).then(setSpent).catch(() => setSpent({}))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [home.id, pool, home.updated_at])

  return (
    <div className="space-y-3">
      {canEdit && (
        <div className="flex justify-end">
          <button onClick={() => setEditing('new')} className="btn-secondary">+ Project</button>
        </div>
      )}
      {projects.length === 0 ? (
        <div className="card p-8 text-center text-sm text-charcoal-500 dark:text-charcoal-400">
          Plan a project here. Tag its expenses in Finance with the project&apos;s tag and the cost adds up by itself.
        </div>
      ) : (
        <div className="space-y-2">
          {projects.map(p => {
            const used = spent[p.id] || 0
            const pct = p.budget_cents ? Math.min(100, Math.round((used / p.budget_cents) * 100)) : null
            return (
              <div key={p.id} className="card p-3">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium break-words">{p.name}</p>
                    <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
                      {STATUSES.find(([v]) => v === p.status)?.[1]} · tag <span className="font-mono">{p.tag}</span>
                    </p>
                  </div>
                  {canEdit && (
                    <div className="flex gap-1 shrink-0">
                      <button onClick={() => setEditing(p)} aria-label={`Edit ${p.name}`} className="btn-icon w-8 h-8"><Pencil className="w-4 h-4" strokeWidth={1.75} /></button>
                      <button
                        onClick={() => setConfirm({
                          title: 'Delete project', message: `Delete "${p.name}"? Its expenses stay in Finance.`, confirmLabel: 'Delete', danger: true,
                          onConfirm: async () => { setConfirm(null); await homesApi.removeProject(home.id, p.id, pool); onChanged() },
                        })}
                        aria-label={`Delete ${p.name}`}
                        className="btn-icon w-8 h-8 hover:text-red-500"
                      ><X className="w-4 h-4" strokeWidth={1.75} /></button>
                    </div>
                  )}
                </div>
                <div className="mt-2 text-xs flex justify-between gap-2 tabular-nums">
                  <span>Spent {money(used)}</span>
                  <span className="text-charcoal-500 dark:text-charcoal-400">{p.budget_cents != null ? `of ${money(p.budget_cents)}` : 'no budget set'}</span>
                </div>
                {pct !== null && (
                  <div className="mt-1 h-1.5 rounded-full bg-charcoal-100 dark:bg-charcoal-800 overflow-hidden">
                    <div className={`h-full ${used > p.budget_cents ? 'bg-red-500' : 'bg-orange-500'}`} style={{ width: `${pct}%` }} />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      {editing && (
        <ProjectForm home={home} pool={pool} project={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged() }} />
      )}
      {confirm && <ConfirmDialog {...confirm} onCancel={() => setConfirm(null)} />}
    </div>
  )
}
