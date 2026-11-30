import { Link } from 'react-router-dom'
import { Menu, Plus, Search } from 'lucide-react'
import { BRAND } from '../../lib/brand'
import NotifBell from './NotifBell'
import { initials } from './AvatarMenu'

// The top bar (the Portal's). Phones: the wordmark, then search, the bell, a
// round + New and the avatar. Wider screens: ☰ (every page), a search box
// (Ctrl+K), the bell, a labelled + New and the avatar. Frosted like Loqva's.
export default function TopBar({ userName, onPages, onSearch, onNew, onAvatar }) {
  return (
    <header className="shrink-0 z-30 flex items-center gap-1.5 px-3 min-[900px]:px-6 h-[calc(3.5rem+env(safe-area-inset-top))] pt-[env(safe-area-inset-top)] min-[900px]:h-16 min-[900px]:pt-0 bg-page/85 backdrop-blur border-b border-charcoal-200 dark:border-charcoal-800">
      <button type="button" onClick={onPages} className="btn-icon hidden min-[900px]:inline-flex" aria-label="All pages" title="All pages">
        <Menu className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
      </button>

      <Link to="/" className="min-[900px]:hidden font-display text-xl font-semibold tracking-tight text-fg px-1">
        {BRAND.shortName}
      </Link>

      <button
        type="button"
        onClick={onSearch}
        className="hidden min-[900px]:flex items-center gap-2 w-[min(520px,46vw)] ml-1 rounded-full border border-charcoal-300 dark:border-charcoal-700 bg-charcoal-50 dark:bg-charcoal-900 px-3.5 py-1.5 text-sm text-charcoal-500 dark:text-charcoal-400 hover:border-charcoal-400 dark:hover:border-charcoal-600 transition-colors"
      >
        <Search className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
        <span className="flex-1 text-left">Search</span>
        <kbd className="text-[11px] font-sans px-1.5 py-0.5 rounded border border-charcoal-300 dark:border-charcoal-700">Ctrl K</kbd>
      </button>

      <div className="flex-1" />

      <button type="button" onClick={onSearch} className="btn-icon min-[900px]:hidden" aria-label="Search">
        <Search className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
      </button>
      <NotifBell />
      <button
        type="button"
        onClick={onNew}
        aria-label="New"
        className="inline-flex items-center justify-center gap-1.5 h-10 w-10 min-[900px]:w-auto min-[900px]:px-4 rounded-full bg-orange-500 hover:bg-orange-600 text-on-accent text-sm font-medium transition-colors"
      >
        <Plus className="w-5 h-5" strokeWidth={2} aria-hidden="true" />
        <span className="hidden min-[900px]:inline">New</span>
      </button>
      <button
        type="button"
        onClick={onAvatar}
        aria-label="Your menu"
        className="ml-1 w-10 h-10 rounded-full bg-charcoal-200 dark:bg-charcoal-800 text-fg text-sm font-semibold flex items-center justify-center hover:ring-2 hover:ring-orange-500/40 transition-shadow"
      >
        {initials(userName)}
      </button>
    </header>
  )
}
