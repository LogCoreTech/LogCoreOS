import { useNavigate } from 'react-router-dom'
import { AREA_ICONS } from './icons'

// Phones (< 900 px): the areas, at most six, icon over a 12 px word, the
// current one lit with a pill behind its icon. No More tab: the rest is in the
// avatar menu. Tapping the current area goes back to its first section.
//
// Fixed AND rendered outside every overflow:hidden container (Layout puts it
// last, outside the flex shell): Safari clips a fixed child to an
// overflow:hidden ancestor in some cases (MEMORY.md gotcha on the bottom nav).
export default function TabBar({ areas, currentId }) {
  const navigate = useNavigate()
  const shown = areas.slice(0, 6)
  return (
    <nav
      aria-label="Main"
      className="min-[900px]:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/90 dark:bg-charcoal-950/90 backdrop-blur border-t border-charcoal-200 dark:border-charcoal-800 pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]"
    >
      <div className="flex">
        {shown.map(area => {
          const Icon = AREA_ICONS[area.id]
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
      </div>
    </nav>
  )
}
