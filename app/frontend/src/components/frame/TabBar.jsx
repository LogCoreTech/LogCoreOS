import { useNavigate } from 'react-router-dom'
import { useLocation } from 'react-router-dom'
import { Ellipsis } from 'lucide-react'
import { AREA_ICONS, MODULE_ICONS } from './icons'

// Phone tabs (2026-12-23, owner: mostly Altair via MCP; by hand only notes, journal, tasks):
// Today, Calendar, Journal, Notes and a More tab (2026-12-25, owner: no Year tab on phones, its goals are in Calendar; Year stays on desktop).
const TABS = [
  { id: 'today', label: 'Today', to: '/', icon: AREA_ICONS.today },
  { id: 'week', label: 'Calendar', to: '/calendar', icon: MODULE_ICONS.calendar, module: 'calendar' },
  { id: 'journal', label: 'Journal', to: '/journal', icon: MODULE_ICONS.journal, module: 'journal' },
  { id: 'notes', label: 'Notes', to: '/notes', icon: MODULE_ICONS.notes, module: 'notes' },
]

// Phones (< 900 px): the areas, at most six, icon over a 12 px word, the
// current one lit with a pill behind its icon. No More tab: the rest is in the
// avatar menu. Tapping the current area goes back to its first section.
//
// Fixed AND rendered outside every overflow:hidden container (Layout puts it
// last, outside the flex shell): Safari clips a fixed child to an
// overflow:hidden ancestor in some cases (MEMORY.md gotcha on the bottom nav).
export default function TabBar({ onMore, canUse = () => true }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const shown = TABS.filter(t => !t.module || canUse(t.module))
  const currentId = shown.find(t => (t.to === '/' ? pathname === '/' : pathname === t.to || pathname.startsWith(`${t.to}/`)))?.id
  return (
    <nav
      aria-label="Main"
      className="min-[900px]:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/90 dark:bg-charcoal-950/90 backdrop-blur border-t border-charcoal-200 dark:border-charcoal-800 pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]"
    >
      <div className="flex">
        {shown.map(area => {
          const Icon = area.icon
          const on = area.id === currentId
          return (
            <button
              key={area.id}
              type="button"
              onClick={() => navigate(area.to)}
              aria-current={on ? 'page' : undefined}
              className={`flex-1 min-w-0 flex flex-col items-center gap-1 pt-2 pb-1.5 text-xs transition-colors ${
                on ? 'text-orange-600 dark:text-orange-400 font-semibold' : 'text-charcoal-500 dark:text-charcoal-400'
              }`}
            >
              <span className={`flex items-center justify-center h-7 w-12 rounded-full transition-colors ${on ? 'bg-orange-500/15' : ''}`}>
                {Icon && <Icon className="w-[22px] h-[22px]" strokeWidth={on ? 2.1 : 1.75} aria-hidden="true" />}
              </span>
              <span className="w-full text-center truncate px-0.5">{area.label}</span>
            </button>
          )
        })}
        <button
          type="button"
          onClick={onMore}
          className={`flex-1 min-w-0 flex flex-col items-center gap-1 pt-2 pb-1.5 text-xs ${currentId ? 'text-charcoal-500 dark:text-charcoal-400' : 'text-orange-600 dark:text-orange-400 font-semibold'}`}
        >
          <span className="flex items-center justify-center h-7 w-12 rounded-full"><Ellipsis className="w-[22px] h-[22px]" aria-hidden="true" /></span>
          <span className="w-full text-center truncate px-0.5">More</span>
        </button>
      </div>
    </nav>
  )
}
