import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Sparkles, X } from 'lucide-react'
import { help as helpApi } from '../lib/api'
import { BRAND } from '../lib/brand'

// Dismissible bar shown for a few days after an app update (window driven by the
// backend). Per-version dismissal is remembered locally so it doesn't nag.
export default function WhatsNewBanner() {
  const [info, setInfo] = useState(null)
  const [hidden, setHidden] = useState(false)

  useEffect(() => {
    helpApi.whatsNew().then(setInfo).catch(() => {})
  }, [])

  if (!info?.version || hidden) return null
  if (localStorage.getItem('lc_whatsnew_dismissed') === info.version) return null

  function dismiss() {
    localStorage.setItem('lc_whatsnew_dismissed', info.version)
    setHidden(true)
  }

  return (
    <div className="shrink-0 bg-orange-500/10 border-b border-orange-500/20 px-4 py-2 flex items-center gap-3 text-sm">
      <Sparkles className="w-4 h-4 shrink-0 text-orange-500" strokeWidth={1.75} aria-hidden="true" />
      <Link
        to="/help#whats-new"
        className="flex-1 min-w-0 truncate text-orange-600 dark:text-orange-400 hover:underline"
      >
        {BRAND.shortName} updated to v{info.version} — see what&apos;s new
      </Link>
      <button
        onClick={dismiss}
        aria-label="Dismiss"
        className="btn-icon w-8 h-8 shrink-0 -mr-2"
      >
        <X className="w-4 h-4" strokeWidth={1.75} />
      </button>
    </div>
  )
}
