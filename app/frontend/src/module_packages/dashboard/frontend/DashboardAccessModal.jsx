import { useEffect, useRef, useState } from 'react'
import { dashboards as dashboardsApi } from './api'
import { useAuth } from '../../../lib/auth'
import TagInput from '../../../components/TagInput'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import { X } from 'lucide-react'

export default function DashboardAccessModal({ dashboard, isPool, isOwner, onClose, onSaved }) {
  const { user } = useAuth()
  const cardRef = useRef(null)
  useEscapeToClose(onClose)
  useFocusTrap(cardRef)
  useScrollLock()
  const [shared, setShared] = useState(dashboard.shared_with || [])
  const [contributors, setContributors] = useState(dashboard.contributors || [])
  const [hidden, setHidden] = useState(dashboard.hidden_from || [])
  const [newTarget, setNewTarget] = useState('')
  const [newAccess, setNewAccess] = useState('read')
  const [shareData, setShareData] = useState(!!dashboard.share_underlying_data)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [members, setMembers] = useState([])
  const [roleNames, setRoleNames] = useState([])

  useEffect(() => {
    dashboardsApi.members().then(m => setMembers((m || []).map(x => x.name))).catch(() => {})
    dashboardsApi.roles().then(r => setRoleNames(Array.isArray(r) ? r : [])).catch(() => {})
  }, [])

  const memberOptions = members.filter(m => m !== user?.name)
  // Pool dashboards' contributors are individual members; personal dashboards can
  // also target the whole household pool or a feature role.
  const targetOptions = isPool
    ? memberOptions
    : [...memberOptions, 'household', ...roleNames.map(r => `role:${r}`)]

  function addEntry() {
    if (!newTarget) return
    const entry = { target: newTarget, access: newAccess }
    if (isPool) setContributors([...contributors, entry])
    else setShared([...shared, entry])
    setNewTarget('')
  }

  function removeEntry(idx) {
    if (isPool) setContributors(contributors.filter((_, i) => i !== idx))
    else setShared(shared.filter((_, i) => i !== idx))
  }

  async function save() {
    setSaving(true)
    setError(null)
    try {
      await dashboardsApi.updateAccess(dashboard.id, {
        shared_with: isPool ? null : shared.map(s => ({ target: s.target, access: s.access })),
        contributors: isPool ? contributors.map(c => ({ target: c.target, access: c.access })) : null,
        hidden_from: hidden,
      })
      if (isOwner) {
        await dashboardsApi.setShareUnderlyingData(dashboard.id, shareData)
      }
      onSaved?.()
      onClose()
    } catch (e) {
      setError(e.message || 'Failed to save sharing settings')
    } finally {
      setSaving(false)
    }
  }

  const entries = isPool ? contributors : shared

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div ref={cardRef} className="modal-card px-5 pt-5 max-w-md" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between gap-2 mb-4">
          <h2 className="font-semibold min-w-0 flex-1 truncate">Share &quot;{dashboard.name}&quot;</h2>
          <button onClick={onClose} aria-label="Close" className="btn-icon -mr-2 shrink-0"><X className="w-4 h-4" strokeWidth={1.75} /></button>
        </div>

        {error && <p className="text-sm text-red-500 mb-3">{error}</p>}

        <div className="mb-4">
          {entries.length === 0 && <p className="text-sm text-charcoal-500 dark:text-charcoal-400">Not shared with anyone yet.</p>}
          {entries.map((s, i) => (
            <div key={i} className="row justify-between text-sm px-0 py-1.5 hover:bg-transparent dark:hover:bg-transparent">
              <span className="min-w-0 truncate">{s.target} <span className="text-charcoal-500 dark:text-charcoal-400">({s.access})</span></span>
              <button onClick={() => removeEntry(i)} aria-label="Remove entry" className="btn-icon w-8 h-8 shrink-0 hover:text-red-500"><X className="w-4 h-4" strokeWidth={1.75} /></button>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap gap-2 mb-4">
          <select className="input flex-1 min-w-[10rem]" value={newTarget} onChange={e => setNewTarget(e.target.value)}>
            <option value="">Choose who to share with…</option>
            {targetOptions.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <select className="input !w-32 shrink-0" value={newAccess} onChange={e => setNewAccess(e.target.value)}>
            <option value="read">read</option>
            <option value="contribute">contribute</option>
            <option value="edit">edit</option>
          </select>
          <button className="btn-secondary shrink-0" onClick={addEntry}>Add</button>
        </div>

        {!isPool && (
          <div className="mb-4">
            <label className="block text-sm font-medium mb-1">Hidden from</label>
            <TagInput
              value={hidden}
              onChange={setHidden}
              suggestions={[...memberOptions, ...roleNames.map(r => `role:${r}`)]}
              strict
              placeholder="Pick people or role:… to hide this from…"
            />
          </div>
        )}

        {isOwner && (
          <label className="flex items-start gap-2 mb-4 p-3 rounded-[var(--card-radius)] border border-charcoal-200 dark:border-charcoal-800 bg-charcoal-50 dark:bg-charcoal-950/50">
            <input
              type="checkbox"
              checked={shareData}
              onChange={e => setShareData(e.target.checked)}
              className="mt-0.5"
            />
            <span className="text-sm">
              <span className="font-medium">Share underlying data</span>
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5">
                When on, everyone this dashboard is shared with sees every block&apos;s live data as
                YOU would see it — even data they normally couldn&apos;t access on their own. Off by
                default. They never see more than you can see yourself.
              </p>
            </span>
          </label>
        )}

        <div className="flex justify-end gap-2">
          <button className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary" onClick={save} disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </div>
    </div>
  )
}
