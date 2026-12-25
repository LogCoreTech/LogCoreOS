import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get } from '../lib/api'
import { contacts as contactsApi } from '../module_packages/contacts/frontend/api'
import CharacterPanel from '../components/character/CharacterPanel'
import { useAuth } from '../lib/auth'
import ContactDetail from '../module_packages/contacts/frontend/ContactDetail'
import ContactModal from '../module_packages/contacts/frontend/ContactModal'

// Profile = the Character Panel (2026-12-25): a game-style screen for the
// person, shaped by age mode (GET /character/me). Every profile field still
// lives on the person's self-contact; "All details" opens the same read-first
// ContactDetail / ContactModal pair Contacts.jsx uses, so nothing was dropped.
// Falls back to that detail view if the panel can't load.
export default function Profile() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [contact, setContact] = useState(null)
  const [panel, setPanel] = useState(null)
  const [mode, setMode] = useState('panel') // panel | view | edit
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    setError('')
    // The panel carries the person's whole self-contact, so it is the first read;
    // only if it fails do we fall back to the plain profile page.
    get('/character/me')
      .then(p => { setPanel(p); setContact(p.contact) })
      .catch(() => contactsApi.me().then(c => { setContact(c); setMode('view') }))
      .catch(() => setError('Could not load profile.'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="max-w-2xl mx-auto space-y-3">
        {[1, 2, 3, 4].map(i => <div key={i} className="h-14 card animate-pulse" />)}
      </div>
    )
  }

  if (error || !contact) {
    return <p className="text-red-500 text-sm max-w-2xl mx-auto">{error || 'Profile unavailable.'}</p>
  }

  if (mode === 'panel' && panel) {
    return <CharacterPanel p={panel} onDetails={() => setMode('view')} />
  }

  return mode === 'edit' ? (
    <ContactModal
      contact={contact}
      user={user}
      fullPage
      onClose={() => setMode('view')}
      onSaved={saved => { setContact(saved); setMode('view'); get('/character/me').then(setPanel).catch(() => {}) }}
    />
  ) : (
    <ContactDetail
      contact={contact}
      user={user}
      fullPage
      onClose={() => (panel ? setMode('panel') : navigate('/settings'))}
      onEdit={() => setMode('edit')}
    />
  )
}
