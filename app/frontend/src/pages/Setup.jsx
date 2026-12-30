import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { setup as setupApi } from '../lib/api'
import { BRAND } from '../lib/brand'

// Family-only app: one home, one clock (owner 2026-12-29).
const TIMEZONE = 'America/Chicago'
const BASE_CATEGORIES = ['Religion', 'Family', 'Job', 'Personal Growth', 'Hobbies']

export default function Setup() {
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
        timezone: TIMEZONE,
      })
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="h-full overflow-y-auto bg-page">
    <div className="min-h-full flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <h1 className="font-display text-4xl font-semibold tracking-tight text-fg">{BRAND.shortName}</h1>
          <p className="text-charcoal-500 dark:text-charcoal-400 text-sm mt-2">Let&apos;s set up your Brain</p>
        </div>

        <div className="card p-6">
          <div className="space-y-4">
            <h2 className="font-display font-semibold text-xl">Ready when you are</h2>

            {error && <p className="text-red-500 text-sm">{error}</p>}

            <button onClick={finish} disabled={loading} className="btn-primary w-full mt-2 min-h-[48px]">
              {loading ? 'Setting up…' : `Launch ${BRAND.shortName}`}
            </button>
            <p className="text-xs text-charcoal-400 dark:text-charcoal-500 text-center">
              Your Life Priorities start with a sensible default — fine-tune them anytime on the Profile page.
            </p>
          </div>
        </div>
      </div>
    </div>
    </div>
  )
}
