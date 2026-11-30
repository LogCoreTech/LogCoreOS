import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { admin as adminApi, features as featuresApi } from '../../../lib/api'
import { finance as financeApi } from '../../../module_packages/finance/frontend/api'
import { useAuth } from '../../../lib/auth'
import { ALL_MODULES } from '../../../lib/constants'
import SettingsPageHeader from '../../../components/settings/SettingsPageHeader'
import ConfirmDialog from '../../../components/ConfirmDialog'

const ROLE_COLORS = {
  admin:  'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  member: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  guest:  'bg-charcoal-100 text-charcoal-600 dark:bg-charcoal-800 dark:text-charcoal-400',
}

function initials(name) {
  return name.split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2)
}

export default function UserDetail() {
  const { userId } = useParams()
  const navigate = useNavigate()
  const { user: currentUser } = useAuth()
  const isSelf = userId === currentUser?.id

  const [target, setTarget] = useState(null)
  // Family roles: { member: {moduleId: on?}, kid: {...}, guest: {...} } + labels
  const [roleDefaults, setRoleDefaults] = useState({ member: {}, kid: {}, guest: {} })
  const [roleLabels, setRoleLabels] = useState({ member: 'Parent', kid: 'Kid', guest: 'Guest' })
  const [loading, setLoading] = useState(true)
  const [msg, setMsg] = useState(null)

  const [role, setRole] = useState('member')
  const [roleSaving, setRoleSaving] = useState(false)

  const [poolEdit, setPoolEdit] = useState([])
  const [poolSaving, setPoolSaving] = useState(false)

  const [featureRole, setFeatureRole] = useState('member')
  const [fRoleSaving, setFRoleSaving] = useState(false)

  // What this person can use, per module id (true = on). Saved as the
  // difference from their role's defaults.
  const [moduleAccess, setModuleAccess] = useState({})
  const [moduleSaving, setModuleSaving] = useState(false)

  // Bank connection
  const [bankRow, setBankRow] = useState(null) // null = loading
  const [tokenInput, setTokenInput] = useState('')
  const [showTokenInput, setShowTokenInput] = useState(false)
  const [revealed, setRevealed] = useState(null)
  const [bankBusy, setBankBusy] = useState(false)
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }

  // Password reset
  const [tempPassword, setTempPassword] = useState(null)
  const [resetting, setResetting] = useState(false)

  // 2FA reset
  const [resettingTotp, setResettingTotp] = useState(false)

  function flash(ok, text) {
    setMsg({ ok, text })
    setTimeout(() => setMsg(null), 4000)
  }

  async function load() {
    const [d, fd, sfRows] = await Promise.all([
      adminApi.listUsers(),
      featuresApi.get(),
      financeApi.sfConnections().catch(() => []),
    ])
    const list = d.users || d
    const found = list.find(u => u.id === userId)
    setTarget(found || null)
    const defaults = fd.roles || { member: {} }
    setRoleDefaults(defaults)
    if (fd.labels) setRoleLabels(fd.labels)
    if (found) {
      setRole(found.role)
      setPoolEdit(found.pool_edit || [])
      // An account with no stored family role is treated as a Parent.
      const fRole = defaults[found.feature_role] ? found.feature_role : 'member'
      setFeatureRole(fRole)
      // A flat list; users saved before the Business workspace was removed
      // hold {personal, business} — only the personal list applies now.
      const raw = found.disabled_modules
      const off = Array.isArray(raw) ? raw : raw?.personal || []
      const on = Array.isArray(found.enabled_modules) ? found.enabled_modules : []
      const roleMap = defaults[fRole] || {}
      const access = {}
      for (const mod of ALL_MODULES) {
        const byRole = roleMap[mod.id] !== false
        access[mod.id] = on.includes(mod.id) || (byRole && !off.includes(mod.id))
      }
      setModuleAccess(access)
    }
    setBankRow((Array.isArray(sfRows) ? sfRows : []).find(r => r.user_id === userId) || null)
  }

  // Reload when the viewed user changes only; `load` is redefined every
  // render and isn't memoized, so including it would refetch on every render.
  useEffect(() => {
    load().finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId])

  async function saveRole() {
    setRoleSaving(true)
    try {
      const updated = await adminApi.updateUserRole(userId, role)
      setTarget(t => ({ ...t, role: updated.role }))
      flash(true, 'Account type updated.')
    } catch (err) {
      flash(false, err.message || 'Failed to update role')
    } finally {
      setRoleSaving(false)
    }
  }

  function togglePoolEdit(pool) {
    setPoolEdit(prev => prev.includes(pool) ? prev.filter(p => p !== pool) : [...prev, pool])
  }

  async function savePoolEdit() {
    setPoolSaving(true)
    try {
      await adminApi.updatePoolEdit(userId, poolEdit)
      flash(true, 'Pool management access saved.')
    } catch (err) {
      flash(false, err.message || 'Failed to save pool access')
    } finally {
      setPoolSaving(false)
    }
  }

  async function saveFeatureRole() {
    setFRoleSaving(true)
    try {
      await featuresApi.setUserRole(userId, featureRole)
      await load()
      flash(true, 'Family role updated.')
    } catch (err) {
      flash(false, err.message || 'Failed to update family role')
    } finally {
      setFRoleSaving(false)
    }
  }

  function toggleModule(modId) {
    setModuleAccess(prev => ({ ...prev, [modId]: !prev[modId] }))
  }

  // The saved family role's default for one module (not the unsaved picker value).
  const savedRoleMap = roleDefaults[roleDefaults[target?.feature_role] ? target.feature_role : 'member'] || {}
  const roleAllows = modId => savedRoleMap[modId] !== false

  async function saveModules() {
    setModuleSaving(true)
    try {
      const off = ALL_MODULES.filter(m => roleAllows(m.id) && !moduleAccess[m.id]).map(m => m.id)
      const on = ALL_MODULES.filter(m => !roleAllows(m.id) && moduleAccess[m.id]).map(m => m.id)
      await adminApi.updateUserModules(userId, off, on)
      flash(true, 'Module access saved.')
    } catch (err) {
      flash(false, err.message || 'Failed to save module access')
    } finally {
      setModuleSaving(false)
    }
  }

  function goToDelete() {
    if (!target) return
    navigate(`/settings/admin/users/${userId}/delete`)
  }

  async function resetPassword() {
    setResetting(true)
    try {
      const r = await adminApi.resetPassword(userId)
      setTempPassword(r.temp_password)
    } catch (err) {
      flash(false, err.message || 'Failed to reset password')
    } finally {
      setResetting(false)
    }
  }

  async function resetTotp() {
    if (!confirm(`Reset ${target.name}'s two-factor authentication? They'll need to set it up again.`)) return
    setResettingTotp(true)
    try {
      await adminApi.resetTotp(userId)
      setTarget(t => ({ ...t, totp_enabled: false }))
      flash(true, "2FA reset — they'll be prompted to set it up again.")
    } catch (err) {
      flash(false, err.message || 'Failed to reset 2FA')
    } finally {
      setResettingTotp(false)
    }
  }

  // --- Bank connection actions ---
  async function bankClaim() {
    if (!tokenInput.trim()) return
    setBankBusy(true)
    try {
      await financeApi.sfClaim(userId, tokenInput.trim())
      setTokenInput('')
      setShowTokenInput(false)
      flash(true, 'Connected — the user was notified to map their accounts.')
      load()
    } catch (err) {
      flash(false, err.message || 'Claim failed')
    } finally {
      setBankBusy(false)
    }
  }

  async function bankSync() {
    setBankBusy(true)
    try {
      const r = await financeApi.sfSync(userId)
      flash(true, `Synced — ${r.created} new, ${r.skipped} already known.`)
      load()
    } catch (err) {
      flash(false, err.message || 'Sync failed')
    } finally {
      setBankBusy(false)
    }
  }

  async function bankReveal() {
    setBankBusy(true)
    try {
      const r = await financeApi.sfReveal(userId)
      setRevealed(r.access_url)
    } catch (err) {
      flash(false, err.message || 'Reveal failed')
    } finally {
      setBankBusy(false)
    }
  }

  function bankDisconnect() {
    if (!target) return
    setConfirmState({
      title: 'Disconnect account',
      message: `Disconnect ${target.name}'s bank connection? Their imported transactions stay.`,
      confirmLabel: 'Disconnect',
      onConfirm: async () => {
        setConfirmState(null)
        setBankBusy(true)
        try {
          await financeApi.sfDisconnect(userId)
          flash(true, 'Disconnected.')
          load()
        } catch (err) {
          flash(false, err.message || 'Disconnect failed')
        } finally {
          setBankBusy(false)
        }
      },
    })
  }

  if (loading) {
    return (
      <div className="max-w-lg mx-auto space-y-6">
        <SettingsPageHeader title="User" backTo="/settings/admin/users" backLabel="Users & Roles" />
        <p className="text-sm text-charcoal-400">Loading…</p>
      </div>
    )
  }

  if (!target) {
    return (
      <div className="max-w-lg mx-auto space-y-6">
        <SettingsPageHeader title="User" backTo="/settings/admin/users" backLabel="Users & Roles" />
        <p className="text-sm text-red-500">User not found.</p>
      </div>
    )
  }

  return (
    <div className="max-w-lg mx-auto space-y-6">
      <SettingsPageHeader title={target.name} backTo="/settings/admin/users" backLabel="Users & Roles" />

      <div className="card p-5 flex items-center gap-3">
        <div className="w-10 h-10 rounded-full bg-orange-500 text-white flex items-center justify-center text-sm font-semibold shrink-0">
          {initials(target.name)}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-medium text-sm truncate">{target.name}</span>
            {isSelf && <span className="text-xs text-charcoal-400">(you)</span>}
            <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${ROLE_COLORS[target.role] || ROLE_COLORS.member}`}>{target.role}</span>
          </div>
          <div className="text-xs text-charcoal-400 truncate">{target.email}</div>
        </div>
      </div>

      {msg && (
        <p className={`text-sm ${msg.ok ? 'text-green-600 dark:text-green-400' : 'text-red-500'}`}>{msg.text}</p>
      )}

      {/* Account type (admin or not) — separate from the family role below */}
      <div className="card p-5">
        <h2 className="font-semibold mb-3">Account Type</h2>
        <div className="flex items-center gap-2">
          <select
            value={role}
            disabled={isSelf}
            onChange={e => setRole(e.target.value)}
            className="input text-sm flex-1 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <option value="admin">Admin (manages accounts and settings)</option>
            <option value="member">Standard</option>
            <option value="guest">Guest</option>
          </select>
          <button
            onClick={saveRole}
            disabled={isSelf || role === target.role || roleSaving}
            className="btn-primary text-sm px-3 py-1.5 disabled:opacity-30"
          >
            {roleSaving ? '…' : 'Save'}
          </button>
        </div>
        {isSelf && <p className="text-xs text-charcoal-400 mt-2">You cannot change your own account type.</p>}
      </div>

      {target.role !== 'admin' && (
        <>
          {/* Pool management */}
          <div className="card p-5">
            <h2 className="font-semibold mb-1">Can Manage</h2>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
              Allow this user to add &amp; edit events and add &amp; assign tasks in the shared pool.
            </p>
            <div className="flex items-center gap-4 mb-3">
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={poolEdit.includes('household')} onChange={() => togglePoolEdit('household')} className="accent-orange-500 w-4 h-4" />
                <span className="text-sm">Household</span>
              </label>
            </div>
            <button onClick={savePoolEdit} disabled={poolSaving} className="btn-primary text-sm px-3 py-1.5 disabled:opacity-30">
              {poolSaving ? '…' : 'Save'}
            </button>
          </div>

          {/* Family role */}
          <div className="card p-5">
            <h2 className="font-semibold mb-1">Family Role</h2>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
              Sets what this person can use by default. A Parent gets everything, a Kid everything
              except money, contacts, homes and smart-home control, and a Guest only the home
              screen, tasks, calendar and family items. Fine-tune it for this account below.
            </p>
            <div className="flex items-center gap-2">
              <select value={featureRole} onChange={e => setFeatureRole(e.target.value)} className="input text-sm flex-1">
                {Object.keys(roleDefaults).map(r => <option key={r} value={r}>{roleLabels[r] || r}</option>)}
              </select>
              <button onClick={saveFeatureRole} disabled={featureRole === (roleDefaults[target.feature_role] ? target.feature_role : 'member') || fRoleSaving} className="btn-primary text-sm px-3 py-1.5 disabled:opacity-30">
                {fRoleSaving ? '…' : 'Save'}
              </button>
            </div>
          </div>

          {/* Per-account access on top of the family role */}
          <div className="card p-5">
            <h2 className="font-semibold mb-1">What They Can Use</h2>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
              Starts from the {roleLabels[roleDefaults[target.feature_role] ? target.feature_role : 'member']} defaults. Changes here apply to this account only.
            </p>
            <div className="space-y-1 mb-3">
              {ALL_MODULES.map(mod => {
                const on = !!moduleAccess[mod.id]
                const changed = on !== roleAllows(mod.id)
                return (
                  <label key={mod.id} className="flex items-center gap-3 px-3 py-2 rounded-lg hover:bg-charcoal-50 dark:hover:bg-charcoal-800 cursor-pointer">
                    <input type="checkbox" checked={on} onChange={() => toggleModule(mod.id)} className="accent-orange-500 w-4 h-4" />
                    <span className="text-sm leading-none">{mod.icon}</span>
                    <span className="text-sm flex-1">{mod.label}</span>
                    {changed && <span className="text-xs text-orange-600 dark:text-orange-400">{on ? 'added' : 'removed'}</span>}
                  </label>
                )
              })}
            </div>
            <button onClick={saveModules} disabled={moduleSaving} className="btn-primary text-sm px-3 py-1.5 w-full">
              {moduleSaving ? '…' : 'Save module access'}
            </button>
          </div>
        </>
      )}

      {/* Bank connection */}
      <div className="card p-5">
        <h2 className="font-semibold mb-1">Bank Connection</h2>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
          SimpleFIN bank sync. The user connects at <span className="font-mono">bridge.simplefin.org</span>,
          sends you their setup token, and you connect it below. Tokens are read-only.
        </p>
        <div className="flex items-center gap-2 flex-wrap mb-2">
          <div className={`w-2 h-2 rounded-full shrink-0 ${bankRow?.connected ? (bankRow?.last_error ? 'bg-yellow-500' : 'bg-green-500') : 'bg-charcoal-300'}`} />
          {bankRow?.connected ? (
            <span className="text-xs text-charcoal-500 dark:text-charcoal-400">
              {bankRow.mapped_accounts} mapped{bankRow.last_sync ? ` · synced ${new Date(bankRow.last_sync).toLocaleDateString()}` : ' · never synced'}
            </span>
          ) : (
            <span className="text-xs text-charcoal-400">not connected</span>
          )}
        </div>
        {bankRow?.last_error && <p className="text-xs text-red-500 mb-2">{bankRow.last_error}</p>}

        {showTokenInput ? (
          <div className="flex gap-2 mb-2">
            <input className="input flex-1" placeholder="Paste SimpleFIN setup token" value={tokenInput} onChange={e => setTokenInput(e.target.value)} autoFocus />
            <button onClick={bankClaim} disabled={bankBusy || !tokenInput.trim()} className="btn-primary shrink-0 text-sm">
              {bankBusy ? '…' : 'Connect'}
            </button>
            <button onClick={() => { setShowTokenInput(false); setTokenInput('') }} className="btn-ghost shrink-0 text-sm">Cancel</button>
          </div>
        ) : (
          <div className="flex gap-1.5 flex-wrap">
            <button onClick={() => setShowTokenInput(true)} className="btn-ghost text-xs">
              {bankRow?.connected ? 'Replace token' : '＋ Connect'}
            </button>
            {bankRow?.connected && (
              <>
                <button onClick={bankSync} disabled={bankBusy} className="btn-ghost text-xs">{bankBusy ? 'Syncing…' : 'Sync now'}</button>
                <button onClick={bankReveal} disabled={bankBusy} className="btn-ghost text-xs">Reveal</button>
                <button onClick={bankDisconnect} disabled={bankBusy} className="btn-ghost text-xs text-red-500">Disconnect</button>
              </>
            )}
          </div>
        )}

        {revealed && (
          <div className="text-xs bg-charcoal-100 dark:bg-charcoal-800 rounded p-2 break-all mt-2">
            <p className="text-charcoal-500 dark:text-charcoal-400 mb-1">Access URL (treat like a password — read-only bank data):</p>
            <p className="font-mono">{revealed}</p>
            <button onClick={() => setRevealed(null)} className="text-orange-500 mt-1">Hide</button>
          </div>
        )}
      </div>

      {/* Password reset */}
      <div className="card p-5">
        <h2 className="font-semibold mb-1">Password</h2>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
          Generate a random temporary password for this user. They&apos;ll be required to set their
          own the next time they use it.
        </p>
        {tempPassword ? (
          <div className="text-sm bg-charcoal-50 dark:bg-charcoal-800 rounded-lg p-3">
            <p className="text-charcoal-500 dark:text-charcoal-400 mb-1">
              Temporary password (shown once — copy it now):
            </p>
            <p className="font-mono select-all break-all">{tempPassword}</p>
            <button onClick={() => setTempPassword(null)} className="text-orange-500 mt-2 text-sm">
              Done
            </button>
          </div>
        ) : (
          <button
            onClick={resetPassword}
            disabled={resetting || isSelf}
            title={isSelf ? 'Use Settings → Account to change your own password' : ''}
            className="btn-ghost text-sm disabled:opacity-30 disabled:cursor-not-allowed"
          >
            {resetting ? 'Resetting…' : 'Reset Password'}
          </button>
        )}
      </div>

      {/* 2FA reset */}
      <div className="card p-5">
        <h2 className="font-semibold mb-1">Two-Factor Authentication</h2>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
          {target.totp_enabled
            ? "This user has 2FA enabled. Reset it if they've lost their device and can't sign in."
            : 'This user does not have 2FA enabled.'}
        </p>
        <button
          onClick={resetTotp}
          disabled={resettingTotp || !target.totp_enabled}
          className="btn-ghost text-sm disabled:opacity-30 disabled:cursor-not-allowed"
        >
          {resettingTotp ? 'Resetting…' : 'Reset 2FA'}
        </button>
      </div>

      {/* Delete */}
      <div className="card p-5">
        <h2 className="font-semibold mb-1 text-red-500">Danger Zone</h2>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
          Permanently delete this user and their Brain folder. This cannot be undone.
        </p>
        <button
          onClick={goToDelete}
          disabled={isSelf}
          title={isSelf ? 'Cannot delete your own account' : ''}
          className="text-sm text-red-500 hover:text-red-600 font-medium disabled:opacity-30 disabled:cursor-not-allowed"
        >
          Delete User
        </button>
      </div>

      <div className="h-20 md:hidden" aria-hidden="true" />

      {confirmState && (
        <ConfirmDialog
          title={confirmState.title}
          message={confirmState.message}
          danger={confirmState.danger}
          confirmLabel={confirmState.confirmLabel}
          onConfirm={confirmState.onConfirm}
          onCancel={() => setConfirmState(null)}
        />
      )}
    </div>
  )
}
