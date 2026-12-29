import { Bot, Globe, House, KeyRound, Puzzle, ScrollText, ShieldCheck, SlidersHorizontal, Users } from 'lucide-react'
import MenuRow from '../../components/settings/MenuRow'
import SettingsPageHeader from '../../components/settings/SettingsPageHeader'

export default function AdminMenu() {
  return (
    <div className="max-w-lg mx-auto space-y-6">
      <SettingsPageHeader title="Admin Settings" backTo="/settings" backLabel="Settings" />

      <div className="card overflow-hidden divide-y divide-charcoal-200 dark:divide-charcoal-800">
        <MenuRow icon={Users} label="Users & Roles" subtitle="Accounts, invite links, helpers, family roles, and access" to="/settings/admin/users" />
        <MenuRow icon={ShieldCheck} label="Sharing & access" subtitle="Everyone with access, what they can reach, who added what, and Stop all access" to="/settings/admin/access" />
        <MenuRow icon={Bot} label="AI" subtitle="Provider, usage & limits, web search" to="/settings/admin/ai" />
        <MenuRow icon={SlidersHorizontal} label="General" subtitle="Two-factor policy, session length, updates" to="/settings/admin/general" />
        <MenuRow icon={House} label="Family" subtitle="Family priorities, the family book's bank connections" to="/settings/admin/family" />
        <MenuRow icon={Globe} label="Hosting" subtitle="Domain, Home Assistant" to="/settings/admin/hosting" />
        <MenuRow icon={Puzzle} label="Mod Store" subtitle="Install first-party modules" to="/settings/admin/mod-store" />
        <MenuRow icon={KeyRound} label="MCP access" subtitle="Let AI apps act as a person, with only the tools you pick" to="/settings/admin/mcp" />
        <MenuRow icon={ScrollText} label="Audit Log" subtitle="Recent admin actions — deletions, role changes, module access" to="/settings/admin/audit-log" />
      </div>

    </div>
  )
}
