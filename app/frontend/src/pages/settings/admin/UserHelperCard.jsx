import { useCallback, useEffect, useState } from 'react'
import { helpers as api } from '../../../lib/api'
import HelperAccess from './HelperAccess'
import InviteLink from './InviteLink'

// On a user's own page: a Guest's sections + Health people (saved as you tick), switch off/on, and the invite link
// (status, new link, cancel). `showAccess` = the account is a Guest; the invite part shows for any account that has one.
export default function UserHelperCard({ target, showAccess, onChanged }) {
  const [data, setData] = useState(null)
  const [link, setLink] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api.list().then(setData).catch(e => setError(e.message)), [])
  useEffect(() => { load() }, [load, target.id])
  const run = async fn => { setError(''); try { await fn(); await load(); onChanged?.() } catch (e) { setError(e.message || 'Failed') } }
  const h = data?.helpers.find(x => x.id === target.id)
  const pending = target.invite_pending
  const hasInviteRecord = pending || target.invite_expired
  if (!showAccess && !hasInviteRecord) return null

  const toggle = (list, id) => (list.includes(id) ? list.filter(x => x !== id) : [...list, id])
  return (
    <div className="card p-5 space-y-3" data-testid="user-helper-card">
      {showAccess && (
        <>
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="font-semibold">Helper access</h2>
              <p className="text-xs text-charcoal-500">{h && !h.active ? 'Switched off' : 'Only what you tick is visible. Everything they log is kept and shows who added it.'}</p>
            </div>
            {h && <button className="rounded-xl border px-3 min-h-[44px] text-sm shrink-0" onClick={() => run(() => api.setActive(target.id, !h.active))}>{h.active ? 'Switch off' : 'Switch on'}</button>}
          </div>
          {h && data && (
            <HelperAccess name={target.name} registry={data.sections} members={data.members}
              sections={h.sections} healthMembers={h.health_members || []}
              onSection={id => run(() => api.setSections(target.id, toggle(h.sections, id)))}
              onMember={id => run(() => api.setHealthMembers(target.id, toggle(h.health_members || [], id)))} />
          )}
        </>
      )}
      {hasInviteRecord || showAccess ? (
        <div className="space-y-2" data-testid="invite-status">
          <h2 className="font-semibold text-sm">Invite link</h2>
          <p className="text-xs text-charcoal-500">
            {pending ? `Not used yet. Stops working ${new Date(target.invite_expires_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}.` : target.invite_expired ? 'The link expired or was cancelled.' : 'Signed up. A new link lets them set a new password.'}
          </p>
          <div className="flex gap-2">
            <button className="rounded-xl border px-3 min-h-[44px] text-sm" onClick={() => run(async () => { const r = await api.newInvite(target.id); setLink({ path: r.invite_path, exp: r.expires_at }) })}>New invite link</button>
            {pending && <button className="rounded-xl border border-red-300 text-red-600 px-3 min-h-[44px] text-sm" onClick={() => run(() => api.revoke(target.id))}>Cancel link</button>}
          </div>
          {link && <InviteLink name={target.name} path={link.path} expiresAt={link.exp} />}
        </div>
      ) : null}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  )
}
