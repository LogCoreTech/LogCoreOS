import { useEffect, useState } from 'react'
import { get, post, del } from '../../lib/api'

// "Health from your watch": the member's own ingest tokens for the Apple Watch
// Shortcut (docs/HEALTH_APPLE_WATCH.md). A new token's secret shows once.

export default function HealthTokens() {
  const [tokens, setTokens] = useState(null)
  const [fresh, setFresh] = useState(null)
  const [err, setErr] = useState('')
  const load = () => get('/health/tokens').then(r => setTokens(r.tokens)).catch(() => setTokens([]))
  useEffect(() => { load() }, [])
  const make = async () => {
    setErr('')
    try { setFresh(await post('/health/tokens', { name: 'Apple Watch' })); load() } catch (e) { setErr(e.message || 'Could not make a token') }
  }
  const revoke = async (id) => { await del(`/health/tokens/${encodeURIComponent(id)}`); load() }
  if (tokens === null) return null
  const active = tokens.filter(t => !t.revoked_at)
  return (
    <section data-testid="health-tokens" className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900 p-4 mb-3">
      <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">⌚ Health from your watch</h2>
      <p className="text-sm text-charcoal-600 dark:text-charcoal-400 mb-2">
        Sleep, steps and heart rate go from your iPhone Shortcut straight to this server. No cloud. Steps: docs/HEALTH_APPLE_WATCH.md.
      </p>
      {fresh && (
        <div className="rounded-xl bg-orange-50 dark:bg-charcoal-800 border border-orange-200 p-3 mb-2 break-all text-sm">
          <b>Copy it now, it shows once:</b>
          <code className="block mt-1 select-all">{fresh.token}</code>
        </div>
      )}
      {active.map(t => (
        <div key={t.id} className="flex items-center justify-between py-1.5 border-t border-charcoal-200 dark:border-charcoal-800 text-sm">
          <span>{t.name} <span className="text-charcoal-500">· {t.last_used_at ? `last sent ${new Date(t.last_used_at).toLocaleString()}` : 'not used yet'}</span></span>
          <button type="button" onClick={() => revoke(t.id)} className="text-red-700 font-semibold px-2 py-1">Revoke</button>
        </div>
      ))}
      {err && <p className="text-sm text-red-700">{err}</p>}
      <button type="button" onClick={make} className="mt-2 rounded-xl border border-charcoal-300 dark:border-charcoal-700 px-4 py-2 font-semibold">New token</button>
    </section>
  )
}
