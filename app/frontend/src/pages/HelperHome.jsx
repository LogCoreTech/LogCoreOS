import { lazy, Suspense } from 'react'
import { useAuth } from '../lib/auth'

const BabyCard = lazy(() => import('../module_packages/daily/frontend/BabyCard.jsx'))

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
      </main>
    </div>
  )
}
