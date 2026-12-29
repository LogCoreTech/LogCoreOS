import { lazy, Suspense, useEffect, useState } from 'react'
import { Baby, HeartPulse } from 'lucide-react'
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
      {people && people.length === 0 && <p className="text-sm text-charcoal-500">No one&apos;s health is open to you yet. A parent can pick who, and a grown-up has to allow it themselves.</p>}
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

// One tab per section a parent switched on, in this order. A later section (Housework, Food) = one more row here.
const TABS = [
  { id: 'baby_care', label: 'Baby care', icon: Baby },
  { id: 'health', label: 'Health', icon: HeartPulse },
]

// The open tab lives in the URL hash (#health), so the phone's Back button steps between tabs and a reload stays put.
function useTab(ids) {
  const read = () => {
    const h = window.location.hash.replace('#', '')
    return ids.includes(h) ? h : ids[0]
  }
  const [tab, setTab] = useState(read)
  useEffect(() => {
    const on = () => setTab(read())
    window.addEventListener('hashchange', on)
    on()
    return () => window.removeEventListener('hashchange', on)
  }, [ids.join(',')]) // eslint-disable-line react-hooks/exhaustive-deps
  const go = id => { if (id !== tab) window.location.hash = id }
  return [tab, go]
}

// What a helper (Guest) account sees: only the sections a parent switched on, each its own tab (a tab bar only when
// there are two or more). Nothing else in the app is reachable.
export default function HelperHome() {
  const { user, logout } = useAuth()
  const sections = user.helper?.sections || []
  const shown = TABS.filter(t => sections.includes(t.id))
  const [tab, go] = useTab(shown.map(t => t.id))
  const multi = shown.length > 1
  return (
    <div className="h-full overflow-y-auto bg-charcoal-50 dark:bg-charcoal-950" data-testid="scroll-screen">
      <header className="flex items-center justify-between px-4 py-3 border-b border-charcoal-200 dark:border-charcoal-800">
        <span className="font-bold">Hi {user.name}</span>
        <button onClick={logout} className="text-sm underline text-charcoal-500 min-h-[44px] px-2">Sign out</button>
      </header>
      <main className={`max-w-lg mx-auto p-3 ${multi ? 'pb-[calc(6rem+env(safe-area-inset-bottom))]' : ''}`}>
        {shown.length === 0 && (
          <p className="card p-4 text-sm text-charcoal-500">Nothing is switched on for you yet. A parent can turn on what you can use.</p>
        )}
        {tab === 'baby_care' && (
          <Suspense fallback={<p className="p-4 text-charcoal-500">Loading…</p>}>
            <BabyCard helper />
          </Suspense>
        )}
        {tab === 'health' && <HelperHealth />}
      </main>
      {multi && (
        <nav aria-label="Your sections" data-testid="helper-tabs"
          className="fixed bottom-0 left-0 right-0 z-40 bg-white/90 dark:bg-charcoal-950/90 backdrop-blur border-t border-charcoal-200 dark:border-charcoal-800 pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
          <div className="flex max-w-lg mx-auto">
            {shown.map(t => {
              const Icon = t.icon
              const on = t.id === tab
              return (
                <button key={t.id} type="button" onClick={() => go(t.id)} aria-current={on ? 'page' : undefined}
                  className={`flex-1 min-w-0 min-h-[56px] flex flex-col items-center gap-1 pt-2 pb-1.5 text-xs ${on ? 'text-orange-600 dark:text-orange-400 font-semibold' : 'text-charcoal-500 dark:text-charcoal-400'}`}>
                  <span className={`flex items-center justify-center h-7 w-12 rounded-full ${on ? 'bg-orange-500/15' : ''}`}>
                    <Icon className="w-[22px] h-[22px]" strokeWidth={on ? 2.1 : 1.75} aria-hidden="true" />
                  </span>
                  <span className="w-full text-center truncate px-0.5">{t.label}</span>
                </button>
              )
            })}
          </div>
        </nav>
      )}
    </div>
  )
}
