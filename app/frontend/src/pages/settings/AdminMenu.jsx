import MenuRow from '../../components/settings/MenuRow'
import SettingsPageHeader from '../../components/settings/SettingsPageHeader'

export default function AdminMenu() {
  return (
    <div className="max-w-lg mx-auto space-y-6">
      <SettingsPageHeader title="Admin Settings" backTo="/settings" backLabel="Settings" />

      <div className="card divide-y divide-charcoal-100 dark:divide-charcoal-800">
        <MenuRow icon="👥" label="Users & Roles" subtitle="Accounts, access, and feature roles" to="/settings/admin/users" />
        <MenuRow icon="🤖" label="AI" subtitle="Provider, usage & limits, web search" to="/settings/admin/ai" />
        <MenuRow icon="⚙️" label="General" subtitle="Two-factor policy, session length, updates" to="/settings/admin/general" />
        <MenuRow icon="🏠" label="Household" subtitle="Household priorities, bank connections" to="/settings/admin/household" />
        <MenuRow icon="🌐" label="Hosting" subtitle="Domain, managed hosting, n8n, Home Assistant" to="/settings/admin/hosting" />
        <MenuRow icon="🧩" label="Mod Store" subtitle="Install first-party modules" to="/settings/admin/mod-store" />
        <MenuRow icon="🔑" label="MCP access" subtitle="Let AI apps act as a person, with only the tools you pick" to="/settings/admin/mcp" />
        <MenuRow icon="📜" label="Audit Log" subtitle="Recent admin actions — deletions, role changes, module access" to="/settings/admin/audit-log" />
      </div>

      <div className="h-20 md:hidden" aria-hidden="true" />
    </div>
  )
}
