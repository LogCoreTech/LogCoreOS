import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { auth as authApi, helpers } from '../lib/api'

// The page a helper opens from their invite link: set their own sign-in once, then they are
// signed in straight away (owner, 2026-12-28); the Login page is only the fallback.
export default function InviteAccept() {
  const { token } = useParams()
  const navigate = useNavigate()
  const [name, setName] = useState(null)
  const [myName, setMyName] = useState('')
  const [canRename, setCanRename] = useState(true)
  const [bad, setBad] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { helpers.inviteInfo(token).then(d => { setName(d.name); setMyName(d.name); setCanRename(d.can_rename !== false) }).catch(() => setBad(true)) }, [token])

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      await helpers.accept(token, email.trim(), password, canRename ? myName.trim() : undefined)
      try {
        const result = await authApi.login(email.trim(), password)
        if (result && result.totp_required) { navigate('/login', { replace: true }); return }
        // A full load so the app reads the new session cookie and opens the helper screen.
        window.location.replace('/')
        return
      } catch { navigate('/login', { replace: true }) }
    } catch (err) { setError(err.message || 'Could not save') } finally { setBusy(false) }
  }

  return (
    <div className="h-full overflow-y-auto bg-charcoal-50 dark:bg-charcoal-950" data-testid="scroll-screen">
    <div className="min-h-full flex items-center justify-center p-4">
      <div className="w-full max-w-sm card p-5 space-y-4">
        {bad ? (
          <p className="text-sm">This invite link isn't valid any more. Ask the family for a new one.</p>
        ) : name === null ? (
          <p className="text-sm text-charcoal-500">Loading…</p>
        ) : (
          <form onSubmit={submit} className="space-y-3">
            <h1 className="text-lg font-bold">Welcome, {name}</h1>
            <p className="text-sm text-charcoal-500">Check your name, then pick the email and password you'll sign in with.</p>
            {canRename && <input type="text" required maxLength={60} autoComplete="name" placeholder="Your name" value={myName} onChange={e => setMyName(e.target.value)} className="w-full rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-3 py-3" />}
            <input type="email" required autoComplete="email" placeholder="Your email" value={email} onChange={e => setEmail(e.target.value)} className="w-full rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-3 py-3" />
            <input type="password" required minLength={8} autoComplete="new-password" placeholder="Password (8+ characters)" value={password} onChange={e => setPassword(e.target.value)} className="w-full rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-3 py-3" />
            {error && <p className="text-sm text-red-600">{error}</p>}
            <button disabled={busy} className="btn-primary w-full min-h-[48px]">{busy ? 'Saving…' : 'Save and continue'}</button>
          </form>
        )}
      </div>
    </div>
    </div>
  )
}
