import { NavLink, useNavigate } from 'react-router-dom'
import { ChevronsLeft, ChevronsRight, CircleHelp, Settings } from 'lucide-react'
import { BRAND } from '../../lib/brand'
import { AREA_ICONS } from './icons'
import ModuleIcon from './ModuleIcon'

const ROW = 'flex items-center gap-3 rounded-lg px-3 min-h-9 text-sm transition-colors'
const ROW_OFF = 'text-charcoal-600 dark:text-charcoal-300 hover:bg-charcoal-100 dark:hover:bg-charcoal-900 hover:text-fg'
const ROW_ON = 'bg-charcoal-100 dark:bg-charcoal-800/80 font-semibold text-fg'

// Wider screens (>= 900 px): the brand, the areas, then "Other" (modules in
// no area) and Settings / Help at the foot. Collapses to icons only.
export default function Sidebar({ areas, other, currentId, collapsed, onToggle, userName }) {
  const navigate = useNavigate()
  const linkClass = ({ isActive }) => `${ROW} ${isActive ? ROW_ON : ROW_OFF} ${collapsed ? 'justify-center px-0' : ''}`

  return (
    <aside className={`hidden min-[900px]:flex flex-col shrink-0 bg-white/60 dark:bg-charcoal-950/60 border-r border-charcoal-200 dark:border-charcoal-800 transition-[width] duration-200 ${collapsed ? 'w-16' : 'w-[248px]'}`}>
      <div className={`flex items-center h-16 shrink-0 ${collapsed ? 'justify-center' : 'px-5'}`}>
        {collapsed ? (
          <span className="font-display text-xl font-semibold text-orange-600 dark:text-orange-400">L</span>
        ) : (
          <div className="min-w-0">
            <span className="block font-display text-xl font-semibold tracking-tight text-fg">{BRAND.shortName}</span>
            {userName && <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{userName}</span>}
          </div>
        )}
      </div>

      <nav aria-label="Areas" className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-2 py-1 space-y-0.5 [scrollbar-width:thin]">
        {areas.map(area => {
          const Icon = AREA_ICONS[area.id]
          const on = area.id === currentId
          return (
            <button
              key={area.id}
              type="button"
              onClick={() => navigate(area.to)}
              aria-current={on ? 'page' : undefined}
              title={collapsed ? area.label : undefined}
              aria-label={collapsed ? area.label : undefined}
              className={`w-full ${ROW} ${on ? ROW_ON : ROW_OFF} ${collapsed ? 'justify-center px-0' : ''}`}
            >
              {Icon && <Icon className={`w-5 h-5 shrink-0 ${on ? 'text-orange-600 dark:text-orange-400' : ''}`} strokeWidth={1.75} aria-hidden="true" />}
              {!collapsed && area.label}
            </button>
          )
        })}

        {other.length > 0 && (
          <>
            {!collapsed && <p className="section-label px-3 pt-5 pb-1.5">Other</p>}
            {collapsed && <div className="my-2 mx-3 border-t border-charcoal-200 dark:border-charcoal-800" />}
            {other.map(m => (
              <NavLink key={m.id} to={m.to} className={linkClass} title={collapsed ? m.label : undefined} aria-label={collapsed ? m.label : undefined}>
                <ModuleIcon id={m.id} emoji={m.icon} />
                {!collapsed && <span className="truncate">{m.label}</span>}
              </NavLink>
            ))}
          </>
        )}
      </nav>

      <div className="shrink-0 px-2 py-2 border-t border-charcoal-200 dark:border-charcoal-800 space-y-0.5">
        <NavLink to="/settings" className={linkClass} title={collapsed ? 'Settings' : undefined} aria-label={collapsed ? 'Settings' : undefined}>
          <Settings className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          {!collapsed && 'Settings'}
        </NavLink>
        <NavLink to="/help" className={linkClass} title={collapsed ? 'Help' : undefined} aria-label={collapsed ? 'Help' : undefined}>
          <CircleHelp className="w-5 h-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          {!collapsed && 'Help'}
        </NavLink>
        <button
          type="button"
          onClick={onToggle}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className={`w-full ${ROW} ${ROW_OFF} ${collapsed ? 'justify-center px-0' : ''}`}
        >
          {collapsed
            ? <ChevronsRight className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
            : <><ChevronsLeft className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" /><span>Collapse</span></>}
        </button>
      </div>
    </aside>
  )
}
