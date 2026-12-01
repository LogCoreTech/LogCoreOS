import { Bell, Palette, ShieldCheck, Trash2, UserRound, UserCog } from 'lucide-react'
import { useAuth } from '../lib/auth'
import MenuRow from '../components/settings/MenuRow'

export default function Settings() {
  const { user } = useAuth()

  return (
    <div className="max-w-lg mx-auto space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <span className="flex items-center gap-2 min-w-0">
          <h1 className="page-title">Settings</h1>
        </span>
      </div>

      <div className="card overflow-hidden divide-y divide-charcoal-200 dark:divide-charcoal-800">
        <MenuRow icon={UserRound} label="Profile" subtitle="Your details, priorities, and values" to="/profile" />
        <MenuRow icon={Palette} label="Appearance" subtitle="Dark mode, accent color, background, density" to="/settings/appearance" />
        <MenuRow icon={Bell} label="Notifications" subtitle="Push notifications, proactive suggestions" to="/settings/notifications" />
        <MenuRow icon={UserCog} label="Account" subtitle="Email, password, 2FA, timezone, your Brain" to="/settings/account" />
        <MenuRow icon={Trash2} label="Trash" subtitle="Restore or permanently remove deleted items" to="/trash" />
      </div>

      {user?.role === 'admin' && (
        <div className="space-y-2">
          <p className="section-label px-1">Admin</p>
          <div className="card overflow-hidden">
            <MenuRow icon={ShieldCheck} label="Admin Settings" subtitle="Users, AI, hosting, and instance-wide settings" to="/settings/admin" />
          </div>
        </div>
      )}

    </div>
  )
}
