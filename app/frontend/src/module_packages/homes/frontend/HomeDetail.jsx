import { useEffect, useState } from 'react'
import {
  CalendarDays, ChevronDown, ChevronRight, Hammer, KeyRound, ListChecks, NotebookPen, Pencil,
  Refrigerator, ShieldAlert, Users, Wallet, Wrench,
} from 'lucide-react'
import { homes as homesApi } from './api'
import HomeHero from './HomeHero'
import TaggedItemRow from './TaggedItemRow'
import { HomeRow, ProjectForm, ProjectsSection, ThingForm, ThingsSection } from './HomeThings'
import ContactPicker from '../../../components/contacts/ContactPicker'
import TaskModal from '../../../components/TaskModal'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { useAuth } from '../../../lib/auth'
import { dayWords, daysBetween, inWords, isoToday, repeatWords } from '../../../lib/whenWords'

// One home as one page (module redesign, 2026-11-30, mockups/homes.html):
// the hero, "Needs attention" (warranties running out, a lease ending, and
// maintenance due from tasks tagged with this home), Things and Projects as
// rows, then the rarely used tagged lists (tasks, notes, money, events,
// people) as rows with counts that open in place, and the home's details
// ("About") last. The eight tabs this replaced are all still here.

const WARRANTY_SOON_DAYS = 60
const LEASE_SOON_DAYS = 60
const TASK_SOON_DAYS = 14

// A pool-scoped task/goal/event doesn't come back from search() with
// `_module` set to "tasks"/"goals"/"calendar" — household's own
// SearchProviderSpecs cover those, so `_module` is "household" instead.
// `_provider` is the fully namespaced key search_service.py assigns per
// result ("household:events", "tasks:tasks", ...): its suffix alone is what
// identifies the record type (real bug found live 2026-09-18).
function itemKind(item) {
  return (item._provider || item._module || '').split(':').pop()
}

// A past calendar event tagged with a home is no longer useful to see there
// (owner ask, 2026-09-18). Date-only comparison so an event later today
// never disappears before it's over.
function isPastEvent(item) {
  if (itemKind(item) !== 'events') return false
  const dateStr = item.end_date || item.start_date
  if (!dateStr) return false
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return new Date(dateStr) < today
}

// Quick-create common maintenance/warranty reminders tagged with the home
// (owner ask, 2026-09-18). Always opens the real TaskModal, pre-filled, so
// the user still reviews/adjusts before saving.
const REMINDER_PRESETS = [
  { key: 'hvac_filter', label: 'HVAC filter — monthly', title: 'Replace HVAC filter' },
  { key: 'gutter_cleaning', label: 'Gutter cleaning — every 6 months', title: 'Clean gutters' },
  {
    key: 'smoke_detector',
    label: 'Smoke detector batteries — every 6 months',
    title: 'Replace smoke detector batteries',
  },
  { key: 'water_heater', label: 'Water heater flush — yearly', title: 'Flush water heater' },
  { key: 'custom', label: 'Another task for this home…', title: '' },
]

// Dates computed from "today" at pick-time, no clamping — same convention
// RecurrencePicker.jsx's own defaultRuleForFreq() already uses.
function presetRecurrence(key) {
  const d = new Date()
  const day = d.getDate()
  const month = d.getMonth() + 1
  switch (key) {
    case 'hvac_filter':
      return { freq: 'monthly', interval: 1, month_day: day }
    case 'gutter_cleaning':
    case 'smoke_detector':
      return { freq: 'monthly', interval: 6, month_day: day }
    case 'water_heater':
      return { freq: 'yearly', interval: 1, month, month_day: day }
    default:
      return null
  }
}

// Not cross-imported from GoalModal.jsx — Homes keeps its own pieces
// self-contained, same convention homes/backend/service.py states.
async function poolTaskApi() {
  const { familyTasks } = await import('../../family/frontend/api')
  return familyTasks
}

// For the edit form: each `<field>_cents` becomes typed dollars under `<field>`, and
// the cents keys are dropped so clearing a box really clears the amount.
const CENTS_SUFFIX = '_cents'
function withDollars(variant) {
  const out = {}
  for (const [key, value] of Object.entries(variant || {})) {
    if (!key.endsWith(CENTS_SUFFIX)) {
      out[key] = value
    } else if (value !== null && value !== undefined) {
      const field = key.slice(0, key.length - CENTS_SUFFIX.length)
      out[field] = value % 100 === 0 ? String(value / 100) : (value / 100).toFixed(2)
    }
  }
  return out
}

function shortDate(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

const MORE = [
  ['tasks', 'Tasks and goals', ListChecks],
  ['notes', 'Notes', NotebookPen],
  ['money', 'Money', Wallet],
  ['events', 'Coming up on the calendar', CalendarDays],
  ['contacts', 'People', Users],
]

export default function HomeDetail({
  home, pool, onChanged, canEdit, canConvertToPool, poolLabel, onConvertToPool,
  converting, onDeleteHome, addOpen = false, onAddClose,
}) {
  const { user } = useAuth()
  const tasksOn = !user?.disabledModules?.includes('tasks')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [homeTasks, setHomeTasks] = useState([])
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [reminderPreset, setReminderPreset] = useState(null)
  const [openTask, setOpenTask] = useState(null)
  const [thingForm, setThingForm] = useState(null)     // null | 'new' | thing
  const [projectForm, setProjectForm] = useState(null) // null | 'new' | project
  const [openMore, setOpenMore] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const today = isoToday()

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    homesApi.items(home.id, pool)
      .then(r => { if (!cancelled) setItems(r.items || []) })
      .catch(() => { if (!cancelled) setItems([]) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [home.id, pool, refreshKey])

  // Maintenance due: the open tasks (yours and the family's) tagged with this home.
  useEffect(() => {
    if (!tasksOn || !home.tag) { setHomeTasks([]); return }
    let cancelled = false
    tasksApi.list('all')
      .then(list => {
        if (cancelled) return
        setHomeTasks((Array.isArray(list) ? list : []).filter(t => t.status === 'pending' && (t.tags || []).includes(home.tag)))
      })
      .catch(() => { if (!cancelled) setHomeTasks([]) })
    return () => { cancelled = true }
  }, [home.tag, tasksOn, refreshKey])

  // Things and projects live on the home record itself: fetch it again after a change.
  async function reloadHome() {
    try { onChanged?.(await homesApi.get(home.id, !!pool)) } catch { /* the list refresh shows it */ }
  }

  const visibleItems = items.filter(i => !isPastEvent(i))
  const variant = home.ownership_type === 'rent' ? home.rent : home.own
  const isRent = home.ownership_type === 'rent'

  function startEdit() {
    setForm({
      name: home.name,
      address: home.address || '',
      notes: home.notes || '',
      ownership_type: home.ownership_type,
      rent: withDollars(home.rent),
      own: withDollars(home.own),
    })
    setError('')
    setEditing(true)
  }

  async function save() {
    setSaving(true)
    setError('')
    try {
      const payload = {
        name: form.name,
        address: form.address,
        notes: form.notes,
        ownership_type: form.ownership_type,
        [form.ownership_type]: form.ownership_type === 'rent' ? form.rent : form.own,
        // Without this, a home converted to the household pool 404'd on its
        // very next edit (real bug, 2026-09-18): say which store to look in.
        pool: !!pool,
      }
      const updated = await homesApi.update(home.id, payload)
      setEditing(false)
      onChanged?.(updated)
    } catch (e) {
      setError(e.message || 'Failed to save')
    } finally {
      setSaving(false)
    }
  }

  const filtered = {
    tasks: visibleItems.filter(i => ['tasks', 'goals'].includes(itemKind(i))),
    notes: visibleItems.filter(i => itemKind(i) === 'notes'),
    money: visibleItems.filter(i => itemKind(i) === 'finance'),
    events: visibleItems.filter(i => itemKind(i) === 'events'),
    contacts: visibleItems.filter(i => itemKind(i) === 'contacts'),
  }

  // ── Needs attention ────────────────────────────────────────────────────
  const attention = []
  for (const t of home.things || []) {
    if (!t.warranty_until || t.warranty_until < today) continue
    const n = daysBetween(today, t.warranty_until)
    if (n > WARRANTY_SOON_DAYS) continue
    attention.push({
      key: `w-${t.id}`, sort: t.warranty_until, icon: ShieldAlert, tone: 'bg-orange-500/10 text-orange-600 dark:text-orange-400',
      title: n === 0 ? `${t.name} warranty ends today` : `${t.name} warranty ends soon`,
      meta: [shortDate(t.warranty_until), inWords(t.warranty_until, today), t.room].filter(Boolean).join(' · '),
      onClick: canEdit ? () => setThingForm(t) : undefined,
    })
  }
  if (isRent && variant?.lease_end && variant.lease_end >= today && daysBetween(today, variant.lease_end) <= LEASE_SOON_DAYS) {
    attention.push({
      key: 'lease', sort: variant.lease_end, icon: KeyRound, tone: 'bg-orange-500/10 text-orange-600 dark:text-orange-400',
      title: 'The lease ends soon',
      meta: [shortDate(variant.lease_end), inWords(variant.lease_end, today), variant.landlord_name].filter(Boolean).join(' · '),
      onClick: canEdit ? startEdit : undefined,
    })
  }
  for (const t of homeTasks) {
    if (!t.due_date) continue
    const n = daysBetween(today, t.due_date)
    if (n > TASK_SOON_DAYS) continue
    const late = n < 0
    attention.push({
      key: `t-${t.id}`, sort: t.due_date, icon: Wrench, title: t.title,
      metaNode: (
        <>
          <span className={late ? 'text-red-600 dark:text-red-400' : ''}>{late || n <= 6 ? `Due ${dayWords(t.due_date, today).toLowerCase()}` : dayWords(t.due_date, today)}</span>
          {[repeatWords(t.recurrence), t.assigned_to].filter(Boolean).map(x => ` · ${x}`).join('')}
        </>
      ),
      onClick: () => setOpenTask(t),
    })
  }
  attention.sort((a, b) => a.sort.localeCompare(b.sort))

  function closeAdd() { onAddClose?.() }

  return (
    <div className="space-y-5">
      <HomeHero home={home} />

      <div className="grid gap-6 min-[900px]:grid-cols-2 min-[900px]:items-start">
        <div className="space-y-6 min-w-0">
          {attention.length > 0 && (
            <section>
              <h2 className="section-label mb-1">Needs attention</h2>
              {attention.map(a => (
                <HomeRow
                  key={a.key}
                  icon={a.icon}
                  tone={a.tone}
                  title={a.title}
                  meta={a.metaNode || a.meta}
                  onClick={a.onClick}
                  chevron={!!a.onClick}
                />
              ))}
            </section>
          )}

          <ThingsSection home={home} canEdit={canEdit} onOpen={t => setThingForm(t)} onAdd={() => setThingForm('new')} />
          <ProjectsSection home={home} pool={!!pool} canEdit={canEdit} onOpen={p => setProjectForm(p)} onAdd={() => setProjectForm('new')} />
        </div>

        <div className="space-y-6 min-w-0">
          {/* The rarely used lists: rows with counts, only when they have something */}
          {!loading && MORE.some(([key]) => filtered[key].length > 0) && (
            <section>
              <h2 className="section-label mb-1">Tagged with this home</h2>
              {MORE.filter(([key]) => filtered[key].length > 0).map(([key, label, Icon]) => {
                const isOpen = openMore === key
                return (
                  <div key={key}>
                    <button
                      type="button"
                      onClick={() => setOpenMore(isOpen ? null : key)}
                      aria-expanded={isOpen}
                      className="w-full flex items-center gap-3 min-h-[52px] py-1.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
                    >
                      <span className="w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center shrink-0 bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-700 dark:text-charcoal-200" aria-hidden="true">
                        <Icon className="w-[18px] h-[18px]" strokeWidth={1.75} />
                      </span>
                      <span className="flex-1 min-w-0 text-[15px] truncate">{label}</span>
                      <span className="text-[13px] tabular-nums text-charcoal-500 dark:text-charcoal-400">{filtered[key].length}</span>
                      {isOpen
                        ? <ChevronDown className="w-[18px] h-[18px] text-charcoal-400 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        : <ChevronRight className="w-[18px] h-[18px] text-charcoal-400 shrink-0" strokeWidth={1.75} aria-hidden="true" />}
                    </button>
                    {isOpen && (
                      <div className="card my-2">
                        {filtered[key].map(item => <TaggedItemRow key={`${item._module}-${item.record_id}`} item={item} />)}
                      </div>
                    )}
                  </div>
                )
              })}
            </section>
          )}

          {/* About: the home's details, the tag, edit, share, delete */}
          <section>
            <div className="flex items-center justify-between gap-2 mb-1">
              <h2 className="section-label">About</h2>
              {canEdit && !editing && (
                <button onClick={startEdit} className="pill"><Pencil className="w-3.5 h-3.5" strokeWidth={1.75} />Edit</button>
              )}
            </div>

            {!editing ? (
              <div className="card p-4 space-y-1.5 text-sm break-words">
                {home.address && <p><span className="text-charcoal-500 dark:text-charcoal-400">Address:</span> {home.address}</p>}
                {isRent ? (
                  <>
                    {variant?.landlord_name && <p><span className="text-charcoal-500 dark:text-charcoal-400">Landlord:</span> {variant.landlord_name}</p>}
                    {variant?.lease_start && <p><span className="text-charcoal-500 dark:text-charcoal-400">Lease:</span> {variant.lease_start} → {variant.lease_end || 'month to month'}</p>}
                  </>
                ) : (
                  <>
                    {variant?.lender_name && <p><span className="text-charcoal-500 dark:text-charcoal-400">Lender:</span> {variant.lender_name}</p>}
                    {variant?.purchase_date && <p><span className="text-charcoal-500 dark:text-charcoal-400">Bought:</span> {variant.purchase_date}</p>}
                  </>
                )}
                {home.notes && <p className="pt-1 text-charcoal-600 dark:text-charcoal-300 whitespace-pre-wrap">{home.notes}</p>}
                <p className="pt-1 text-xs text-charcoal-500 dark:text-charcoal-400">
                  Tag anything with <span className="font-mono">{home.tag}</span> and it shows up here.
                </p>
                {!pool && canConvertToPool && (
                  <div className="pt-2">
                    <button onClick={onConvertToPool} disabled={converting} className="pill">
                      {converting ? 'Sharing…' : `Share with ${poolLabel} →`}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <div className="card p-4 space-y-3">
                {error && <p className="text-sm text-red-500 dark:text-red-400">{error}</p>}
                <div>
                  <label className="block text-sm font-medium mb-1">Name</label>
                  <input className="input w-full" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Address</label>
                  <input className="input w-full" value={form.address} onChange={e => setForm(f => ({ ...f, address: e.target.value }))} />
                </div>
                {form.ownership_type === 'rent' ? (
                  <>
                    <ContactPicker
                      label="Landlord"
                      pool={!!pool}
                      value={{ name: form.rent.landlord_name, contactId: form.rent.landlord_contact_id }}
                      onChange={(name, contactId) => setForm(f => ({ ...f, rent: { ...f.rent, landlord_name: name, landlord_contact_id: contactId } }))}
                    />
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-sm font-medium mb-1">Monthly rent</label>
                        <input type="text" inputMode="decimal" className="input w-full" value={form.rent.monthly_rent || ''} onChange={e => setForm(f => ({ ...f, rent: { ...f.rent, monthly_rent: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Security deposit</label>
                        <input type="text" inputMode="decimal" className="input w-full" value={form.rent.security_deposit || ''} onChange={e => setForm(f => ({ ...f, rent: { ...f.rent, security_deposit: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Lease start</label>
                        <input type="date" className="input w-full" value={form.rent.lease_start || ''} onChange={e => setForm(f => ({ ...f, rent: { ...f.rent, lease_start: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Lease end</label>
                        <input type="date" className="input w-full" value={form.rent.lease_end || ''} onChange={e => setForm(f => ({ ...f, rent: { ...f.rent, lease_end: e.target.value } }))} />
                      </div>
                    </div>
                  </>
                ) : (
                  <>
                    <ContactPicker
                      label="Lender"
                      pool={!!pool}
                      value={{ name: form.own.lender_name, contactId: form.own.lender_contact_id }}
                      onChange={(name, contactId) => setForm(f => ({ ...f, own: { ...f.own, lender_name: name, lender_contact_id: contactId } }))}
                    />
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-sm font-medium mb-1">Monthly payment</label>
                        <input type="text" inputMode="decimal" className="input w-full" value={form.own.monthly_payment || ''} onChange={e => setForm(f => ({ ...f, own: { ...f.own, monthly_payment: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Purchase price</label>
                        <input type="text" inputMode="decimal" className="input w-full" value={form.own.purchase_price || ''} onChange={e => setForm(f => ({ ...f, own: { ...f.own, purchase_price: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Purchase date</label>
                        <input type="date" className="input w-full" value={form.own.purchase_date || ''} onChange={e => setForm(f => ({ ...f, own: { ...f.own, purchase_date: e.target.value } }))} />
                      </div>
                      <div>
                        <label className="block text-sm font-medium mb-1">Property tax / yr</label>
                        <input type="text" inputMode="decimal" className="input w-full" value={form.own.property_tax_annual || ''} onChange={e => setForm(f => ({ ...f, own: { ...f.own, property_tax_annual: e.target.value } }))} />
                      </div>
                    </div>
                  </>
                )}
                <div>
                  <label className="block text-sm font-medium mb-1">Notes</label>
                  <textarea className="input w-full" rows={2} value={form.notes} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))} />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button onClick={save} disabled={saving} className="btn-primary">{saving ? 'Saving…' : 'Save'}</button>
                  <button onClick={() => setEditing(false)} className="btn-secondary">Cancel</button>
                  {onDeleteHome && (
                    <button type="button" onClick={onDeleteHome} className="btn-danger-ghost ml-auto">Delete home</button>
                  )}
                </div>
              </div>
            )}
          </section>
        </div>
      </div>

      {/* + Add: a thing, a project or a reminder for this home */}
      <Sheet open={addOpen && canEdit} onClose={closeAdd} title="Add to this home" anchor="right">
        <div className="px-2 py-2">
          <SheetRow icon={<Refrigerator className="w-5 h-5" strokeWidth={1.75} />} label="A thing" hint="An appliance or system, with its warranty"
            onClick={() => { closeAdd(); setThingForm('new') }} />
          <SheetRow icon={<Hammer className="w-5 h-5" strokeWidth={1.75} />} label="A project" hint="With a budget; tagged spending adds up"
            onClick={() => { closeAdd(); setProjectForm('new') }} />
        </div>
        {tasksOn && (
          <div className="px-2 py-2 border-t border-charcoal-200 dark:border-charcoal-800">
            <p className="section-label px-3 pt-1 pb-1.5">A reminder</p>
            {REMINDER_PRESETS.map(p => (
              <SheetRow key={p.key} icon={<Wrench className="w-5 h-5" strokeWidth={1.75} />} label={p.label}
                onClick={() => { closeAdd(); setReminderPreset(p.key) }} />
            ))}
          </div>
        )}
      </Sheet>

      {thingForm && (
        <ThingForm home={home} pool={!!pool} thing={thingForm === 'new' ? null : thingForm}
          onClose={() => setThingForm(null)} onSaved={() => { setThingForm(null); reloadHome() }} />
      )}
      {projectForm && (
        <ProjectForm home={home} pool={!!pool} project={projectForm === 'new' ? null : projectForm}
          onClose={() => setProjectForm(null)} onSaved={() => { setProjectForm(null); reloadHome() }} />
      )}
      {openTask && (
        <TaskModal
          task={openTask}
          onClose={() => setOpenTask(null)}
          onSave={() => { setOpenTask(null); setRefreshKey(k => k + 1) }}
          onDelete={() => { setOpenTask(null); setRefreshKey(k => k + 1) }}
        />
      )}
      {reminderPreset && (
        <HomeTaskCreateModal
          pool={!!pool}
          home={home}
          presetKey={reminderPreset}
          onClose={() => setReminderPreset(null)}
          onSave={() => { setReminderPreset(null); setRefreshKey(k => k + 1) }}
        />
      )}
    </div>
  )
}

// Mirrors GoalModal.jsx's own PoolAwareTaskCreateModal — resolves the pool
// task API client asynchronously before rendering TaskModal, since a pool
// home's reminder must be created on the Family side.
function HomeTaskCreateModal({ pool, home, presetKey, onClose, onSave }) {
  const [saveApi, setSaveApi] = useState(undefined)
  const [ready, setReady] = useState(!pool)

  useEffect(() => {
    if (!pool) return
    poolTaskApi().then(api => { setSaveApi(() => api); setReady(true) })
  }, [pool])

  if (!ready) return null

  const preset = REMINDER_PRESETS.find(p => p.key === presetKey)
  const recurrence = presetRecurrence(presetKey)

  return (
    <TaskModal
      defaultTags={[home.tag]}
      defaultTitle={preset?.title || ''}
      defaultRecurrence={recurrence}
      defaultType={recurrence ? 'recurring' : undefined}
      saveApi={saveApi}
      onClose={onClose}
      onSave={onSave}
    />
  )
}
