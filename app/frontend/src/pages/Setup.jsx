import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { setup as setupApi } from '../lib/api'
import { BRAND } from '../lib/brand'

const BASE_CATEGORIES = ['Religion', 'Family', 'Job', 'Personal Growth', 'Hobbies']

export default function Setup() {
  const [timezone, setTimezone] = useState(() => {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/Chicago' } catch { return 'America/Chicago' }
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function finish() {
    setLoading(true)
    setError('')
    try {
      await setupApi.create({
        priority_order: BASE_CATEGORIES,
        custom_categories: [],
        timezone,
      })
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-charcoal-50 dark:bg-charcoal-900 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <img src="/icon-192.png" alt={BRAND.shortName} className="h-16 w-16 mx-auto" />
          <p className="text-charcoal-500 dark:text-charcoal-400 text-sm mt-2">Let&apos;s set up your Brain</p>
        </div>

        <div className="card p-6">
          <div className="space-y-4">
            <h2 className="font-semibold text-lg">About You</h2>

            <div>
              <label className="block text-sm font-medium mb-1 text-charcoal-700 dark:text-charcoal-300">
                Timezone
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={timezone}
                  onChange={e => setTimezone(e.target.value)}
                  placeholder="e.g. America/Chicago"
                  className="input flex-1"
                />
                <button
                  type="button"
                  onClick={() => {
                    try { setTimezone(Intl.DateTimeFormat().resolvedOptions().timeZone) } catch {}
                  }}
                  className="btn-ghost text-xs px-3 whitespace-nowrap"
                >
                  Detect
                </button>
              </div>
              <p className="text-xs text-charcoal-400 dark:text-charcoal-500 mt-1">
                Auto-detected from your device. Use any{' '}
                <a
                  href="https://en.wikipedia.org/wiki/List_of_tz_database_time_zones"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-orange-500 hover:underline"
                >IANA timezone name</a>.
              </p>
            </div>

            {error && <p className="text-red-500 text-sm">{error}</p>}

            <button onClick={finish} disabled={loading} className="btn-primary w-full mt-2">
              {loading ? 'Setting up…' : `Launch ${BRAND.shortName}`}
            </button>
            <p className="text-xs text-charcoal-400 dark:text-charcoal-500 text-center">
              Your Life Priorities start with a sensible default — fine-tune them anytime on the Profile page.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
