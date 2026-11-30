import { useNavigate } from 'react-router-dom'
import { CircleHelp, LogOut, Settings, UserRound } from 'lucide-react'
import { auth as authApi } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { applyDarkMode, getSystemDarkPreference } from '../../lib/theme'
import Sheet, { SheetRow } from './Sheet'
import ModuleIcon from './ModuleIcon'

export function initials(name) {
  const parts = (name || '?').trim().split(/\s+/).filter(Boolean)
  return ((parts[0]?.[0] || '?') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

const ROLE_NAMES = { member: 'Parent', parent: 'Parent', kid: 'Kid', guest: 'Guest' }
const MODES = [['light', 'Light'], ['dark', 'Dark'], ['system', 'Auto']]

// The avatar menu (the Portal's): who you are, the modules in no area (phones
// only; wider screens have them in the sidebar), your pages, Light/Dark/Auto,
// Sign out.
export default function AvatarMenu({ open, onClose, other }) {
  const { user, logout, updateUserField } = useAuth()
  const navigate = useNavigate()
  const go = to => { onClose(); navigate(to) }
  const mode = user?.darkMode || 'system'
  const role = user?.role === 'admin' ? 'Admin' : (ROLE_NAMES[(user?.featureRole || 'member').toLowerCase()] || 'Parent')

  async function setMode(next) {
    applyDarkMode(next, getSystemDarkPreference())
    updateUserField('darkMode', next)
    try { await authApi.updateMe({ dark_mode: next }) } catch { /* shown again on the next load if it didn't save */ }
  }

  return (
    <Sheet open={open} onClose={onClose} title="Your menu" anchor="right">
      <div className="flex items-center gap-3 px-4 pt-3 pb-3">
        <span className="w-10 h-10 rounded-full bg-orange-500 text-on-accent flex items-center justify-center text-sm font-semibold shrink-0">{initials(user?.name)}</span>
        <div className="min-w-0">
          <p className="text-sm font-semibold truncate">{user?.name}</p>
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400">{role}</p>
        </div>
      </div>

      {other.length > 0 && (
        <div className="px-2 pb-2 min-[900px]:hidden">
          <p className="section-label px-3 pt-1 pb-1.5">Other</p>
          {other.map(m => (
            <SheetRow key={m.id} icon={<ModuleIcon id={m.id} emoji={m.icon} />} label={m.label} onClick={() => go(m.to)} />
          ))}
        </div>
      )}

      <div className="px-2 py-2 border-t border-charcoal-200 dark:border-charcoal-800">
        <SheetRow icon={<UserRound className="w-5 h-5" strokeWidth={1.75} />} label="Profile" onClick={() => go('/profile')} />
        <SheetRow icon={<Settings className="w-5 h-5" strokeWidth={1.75} />} label="Settings" onClick={() => go('/settings')} />
        <SheetRow icon={<CircleHelp className="w-5 h-5" strokeWidth={1.75} />} label="Help" onClick={() => go('/help')} />
      </div>

      <div className="px-4 py-3 border-t border-charcoal-200 dark:border-charcoal-800">
        <p className="section-label pb-2">Appearance</p>
        <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 bg-charcoal-100 dark:bg-charcoal-900 rounded-lg p-1">
          {MODES.map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="radio"
              aria-checked={mode === id}
              onClick={() => setMode(id)}
              className={`min-h-9 rounded-md text-sm font-medium transition-colors ${
                mode === id ? 'bg-white dark:bg-charcoal-700 text-fg shadow-sm' : 'text-charcoal-500 dark:text-charcoal-400'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-2 pt-1 pb-1 border-t border-charcoal-200 dark:border-charcoal-800">
        <SheetRow danger icon={<LogOut className="w-5 h-5" strokeWidth={1.75} />} label="Sign out" onClick={() => { onClose(); logout() }} />
      </div>
    </Sheet>
  )
}
