import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { useAuth } from '../../lib/auth'
import Sheet, { SheetRow } from './Sheet'
import ModuleIcon from './ModuleIcon'

// ☰ on wider screens: every page, grouped, with a filter box (the Portal's
// "every page" drawer). Enter opens the first match; "Search everything"
// hands the words to the app's search.
export default function PagesDrawer({ open, onClose, areas, other, onSearch, canUse = () => true }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const go = to => { onClose(); setQ(''); navigate(to) }

  const groups = useMemo(() => {
    const list = [{
      label: 'By hand',
      pages: [
        { id: 'notes', label: 'Notes', to: '/notes' },
        { id: 'journal', label: 'Journal', to: '/journal' },
        { id: 'tasks', label: 'Tasks', to: '/tasks' },
      ].filter(p => canUse(p.id)),
    }].filter(g => g.pages.length)
    // Don't list a page twice: the area sections below already hold some of these.
    const inAreas = new Set(areas.flatMap(a => a.sections.map(x => x.to)))
    list[0].pages = list[0].pages.filter(p => !inAreas.has(p.to))
    if (!list[0].pages.length) list.shift()
    list.push(...areas.map(a => ({
      label: a.label,
      pages: a.sections.map(s => ({ id: s.id, label: s.sectionLabel, to: s.to, icon: s.icon })),
    })))
    if (other.length) list.push({ label: 'Other', pages: other.map(m => ({ id: m.id, label: m.label, to: m.to, icon: m.icon })) })
    const yours = [
      { id: 'overview', label: 'Overview', to: '/overview' },
      { id: 'profile', label: 'Profile', to: '/profile' },
      { id: 'settings', label: 'Settings', to: '/settings' },
      { id: 'appearance', label: 'Appearance', to: '/settings/appearance' },
      { id: 'notifications', label: 'Notifications', to: '/settings/notifications' },
      { id: 'account', label: 'Account and security', to: '/settings/account' },
      { id: 'trash', label: 'Trash', to: '/trash' },
      { id: 'help', label: 'Help', to: '/help' },
    ]
    if (user?.role === 'admin') yours.push({ id: 'settings', label: 'Admin', to: '/settings/admin' })
    list.push({ label: 'You', pages: yours })
    return list
  }, [areas, other, user?.role, canUse])

  const needle = q.trim().toLowerCase()
  const shown = groups
    .map(g => ({ ...g, pages: g.pages.filter(p => !needle || p.label.toLowerCase().includes(needle) || g.label.toLowerCase().includes(needle)) }))
    .filter(g => g.pages.length)

  function onKeyDown(e) {
    if (e.key !== 'Enter') return
    const first = shown[0]?.pages[0]
    if (first) go(first.to)
  }

  return (
    <Sheet open={open} onClose={() => { setQ(''); onClose() }} title="Pages" anchor="left">
      <div className="px-3 pt-3 pb-2">
        <div className="flex items-center gap-2 rounded-full border border-charcoal-300 dark:border-charcoal-700 bg-charcoal-50 dark:bg-charcoal-900 px-3 py-1.5">
          <Search className="w-4 h-4 text-charcoal-400" aria-hidden="true" />
          <input
            autoFocus={window.matchMedia?.('(min-width: 900px)').matches}
            value={q}
            onChange={e => setQ(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Find a page…"
            aria-label="Find a page"
            className="flex-1 min-w-0 bg-transparent text-sm focus:outline-none"
          />
        </div>
      </div>
      <div className="px-2 pb-3">
        {needle && (
          <SheetRow icon={<Search className="w-5 h-5" strokeWidth={1.75} />} label={`Search everything for “${q.trim()}”`} onClick={() => { onClose(); setQ(''); onSearch() }} />
        )}
        {shown.map(g => (
          <div key={g.label}>
            <p className="section-label px-3 pt-3 pb-1">{g.label}</p>
            {g.pages.map(p => (
              <SheetRow key={`${g.label}-${p.to}`} icon={<ModuleIcon id={p.id} emoji={p.icon} />} label={p.label} onClick={() => go(p.to)} />
            ))}
          </div>
        ))}
      </div>
    </Sheet>
  )
}
