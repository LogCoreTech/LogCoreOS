import { lazy, Suspense, useEffect, useState } from 'react'
import { useAuth } from '../lib/auth'
import { daily } from '../module_packages/daily/frontend/api'

const BabyCard = lazy(() => import('../module_packages/daily/frontend/BabyCard.jsx'))
const BabyHealth = lazy(() => import('../module_packages/daily/frontend/BabyHealth.jsx'))
const MemberHistory = lazy(() => import('../module_packages/daily/frontend/MemberHistory.jsx'))

// Health for a helper: only the people a parent picked (and, for a grown-up, who allowed it). The server
// refuses every other person, so this list is just what it returned.
function HelperHealth() {
  const [people, setPeople] = useState(null)
  const [pick, setPick] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => {
    daily.memberList().then(d => { setPeople(d.members); setPick(d.members[0]?.member || '') }).catch(e => setErr(e.message))
  }, [])
  const who = people?.find(p => p.member === pick)
  return (
    <section className="card p-3 mt-3 space-y-3" data-testid="helper-health">
      <h2 className="font-bold">Health</h2>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {people && people.length === 0 && <p className="text-sm text-charcoal-500">No one's health is open to you yet. A parent can pick who, and a grown-up has to allow it themselves.</p>}
      {people && people.length > 0 && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Whose health">
          {people.map(p => (
            <button key={p.member} type="button" aria-pressed={pick === p.member} onClick={() => setPick(p.member)}
              className={`rounded-full min-h-[44px] px-4 text-sm font-semibold ${pick === p.member ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{p.label || p.member}</button>
          ))}
        </div>
      )}
      <Suspense fallback={<p className="text-charcoal-500">Loading…</p>}>
        {who && who.member === 'baby' && <BabyHealth key="baby" helper />}
        {who && who.member !== 'baby' && <MemberHistory key={who.member} member={who.member} name={who.label || who.member} helper />}
      </Suspense>
    </section>
  )
}

// What a helper (Guest) account sees: only the sections a parent switched on. Nothing else in the app is reachable.
export default function HelperHome() {
  const { user, logout } = useAuth()
  const sections = user.helper?.sections || []
  return (
    <div className="min-h-screen bg-charcoal-50 dark:bg-charcoal-950">
      <header className="flex items-center justify-between px-4 py-3 border-b border-charcoal-200 dark:border-charcoal-800">
        <span className="font-bold">Hi {user.name}</span>
        <button onClick={logout} className="text-sm underline text-charcoal-500 min-h-[44px] px-2">Sign out</button>
      </header>
      <main className="max-w-lg mx-auto p-3">
        {sections.length === 0 && (
          <p className="card p-4 text-sm text-charcoal-500">Nothing is switched on for you yet. A parent can turn on what you can use.</p>
        )}
        {sections.includes('baby_care') && (
          <Suspense fallback={<p className="p-4 text-charcoal-500">Loading…</p>}>
            <BabyCard helper />
          </Suspense>
        )}
        {sections.includes('health') && <HelperHealth />}
      </main>
    </div>
  )
}
