import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { helpers as helpersApi, features as featuresApi } from '../../../lib/api'
import { contacts as contactsApi } from '../../../module_packages/contacts/frontend/api'
import SettingsPageHeader from '../../../components/settings/SettingsPageHeader'
import HelperAccess from './HelperAccess'
import InviteLink from './InviteLink'

const BLANK_NEW_USER = { name: '', role: 'member', feature_role: 'member' }

export default function NewUser() {
  const navigate = useNavigate()
  const [roles, setRoles] = useState(['member', 'kid', 'guest'])
  const [roleLabels, setRoleLabels] = useState({ member: 'Parent', kid: 'Kid', guest: 'Guest' })
  const [newUser, setNewUser] = useState(BLANK_NEW_USER)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [availableContacts, setAvailableContacts] = useState([])
  const [contactQuery, setContactQuery] = useState('')
  const [selectedContact, setSelectedContact] = useState(null)
  const [reg, setReg] = useState({ sections: [], members: [] })
  const [picked, setPicked] = useState({ sections: [], members: [] })
  const [made, setMade] = useState(null)

  useEffect(() => {
    featuresApi.get().then(fd => {
      setRoles(Object.keys(fd.roles || { member: {} }))
      if (fd.labels) setRoleLabels(fd.labels)
    }).catch(() => {})
    contactsApi.availableForLinking().then(setAvailableContacts).catch(() => {})
    helpersApi.list().then(d => setReg({ sections: d.sections, members: d.members })).catch(() => {})
  }, [])

  const filteredContacts = (() => {
    const q = contactQuery.trim().toLowerCase()
    const list = q ? availableContacts.filter(c => (c.name || '').toLowerCase().includes(q)) : availableContacts
    return list.slice(0, 20)
  })()

  async function submitCreate(e) {
    e.preventDefault()
    setCreating(true)
    setError('')
    try {
      const guest = newUser.role === 'guest'
      const r = await helpersApi.invite({
        name: newUser.name.trim(), role: newUser.role, feature_role: newUser.feature_role || 'member',
        sections: guest ? picked.sections : [], members: guest && picked.sections.includes('health') ? picked.members : [],
        contact_id: selectedContact?.id || null,
      })
      setMade({ id: r.id, name: r.name, path: r.invite_path, expires: r.expires_at })
    } catch (err) {
      setError(err.message || 'Failed to make the invite')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="max-w-lg mx-auto space-y-6">
      <SettingsPageHeader title="Add User" backTo="/settings/admin/users" backLabel="Users & Roles" />

      {made && (
        <div className="space-y-3">
          <InviteLink name={made.name} path={made.path} expiresAt={made.expires} />
          <button type="button" className="btn-primary w-full" onClick={() => navigate(`/settings/admin/users/${made.id}`)}>Open {made.name}'s page</button>
        </div>
      )}

      {!made && <form onSubmit={submitCreate} className="card p-5 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Full name</label>
            <input
              type="text"
              required
              value={newUser.name}
              onChange={e => setNewUser(u => ({ ...u, name: e.target.value }))}
              placeholder="Jane Smith"
              className="input text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Account type</label>
            <select
              value={newUser.role}
              onChange={e => setNewUser(u => ({ ...u, role: e.target.value }))}
              className="input text-sm"
            >
              <option value="admin">Admin (manages accounts and settings)</option>
              <option value="member">Standard</option>
              <option value="guest">Guest</option>
            </select>
          </div>
        </div>

        {newUser.role === 'guest' ? (
          <div data-testid="guest-setup" className="space-y-2">
            <p className="text-xs font-medium">What can this helper see? Everything stays off unless you tick it.</p>
            <HelperAccess name={newUser.name.trim()} registry={reg.sections} members={reg.members}
              sections={picked.sections} healthMembers={picked.members}
              onSection={id => setPicked(p => ({ ...p, sections: p.sections.includes(id) ? p.sections.filter(x => x !== id) : [...p.sections, id] }))}
              onMember={id => setPicked(p => ({ ...p, members: p.members.includes(id) ? p.members.filter(x => x !== id) : [...p.members, id] }))} />
          </div>
        ) : (
        <div>
          <label className="block text-xs font-medium mb-1">Family Role</label>
          <select
            value={newUser.feature_role || 'guest'}
            onChange={e => setNewUser(u => ({ ...u, feature_role: e.target.value }))}
            className="input text-sm"
          >
            {roles.map(r => <option key={r} value={r}>{roleLabels[r] || r}</option>)}
          </select>
          <p className="text-xs text-charcoal-400 mt-1">A Parent can use everything, a Kid everything except contacts, homes and smart-home control (in money only their own book), a Guest only tasks, calendar and family items. You can fine-tune it after creating the account.</p>
        </div>
        )}

        <div>
          <label className="block text-xs font-medium mb-1">Link to an existing contact (optional)</label>
          {selectedContact ? (
            <div className="input text-sm flex items-center justify-between gap-2">
              <span className="truncate min-w-0">🧑 {selectedContact.name}</span>
              <button type="button" onClick={() => setSelectedContact(null)} className="text-xs font-medium text-orange-600 dark:text-orange-400 hover:underline shrink-0">Change</button>
            </div>
          ) : (
            <>
              <input
                type="text"
                value={contactQuery}
                onChange={e => setContactQuery(e.target.value)}
                placeholder="Search household contacts…"
                className="input text-sm"
              />
              {contactQuery.trim() && filteredContacts.length > 0 && (
                <div className="mt-1 border border-charcoal-200 dark:border-charcoal-800 rounded-lg divide-y divide-charcoal-200 dark:divide-charcoal-800 max-h-40 overflow-y-auto">
                  {filteredContacts.map(c => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => { setSelectedContact(c); setContactQuery('') }}
                      className="w-full min-h-[40px] text-left px-3 py-2 text-sm hover:bg-charcoal-50 dark:hover:bg-charcoal-800"
                    >
                      🧑 {c.name}
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
          <p className="text-xs text-charcoal-400 mt-1">
            Picks up their existing household contact info as their profile instead of starting blank. Leave blank to start fresh — this can only be set here, at creation.
          </p>
        </div>

        <p className="text-xs text-charcoal-500">You make a link and send it. They open it and set their own name, email and password. It works once and stops after 7 days.</p>

        {error && <p className="text-sm text-red-500">{error}</p>}

        <button type="submit" disabled={creating} className="btn-primary w-full">
          {creating ? 'Making link…' : 'Make invite link'}
        </button>
      </form>}

    </div>
  )
}
