import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Download } from 'lucide-react'
import { auth as authApi, user as userApi } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import useEscapeToClose from '../../lib/useEscapeToClose'
import useFocusTrap from '../../lib/useFocusTrap'
import useScrollLock from '../../lib/useScrollLock'
import SettingsPageHeader from '../../components/settings/SettingsPageHeader'
import SimpleFormModal from '../../components/SimpleFormModal'
import TwoFactorSection from '../../components/settings/TwoFactorSection'
import McpAccessSection from '../../components/settings/McpAccessSection'

export default function Account() {
  const { user, updateUserField } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const [exporting, setExporting] = useState(false)
  const [teamExport, setTeamExport] = useState(false) // old Team data is available to download
  const [exportingTeam, setExportingTeam] = useState(false)
  const [email, setEmail] = useState(user?.email || '')

  // Reset Password / Update Email are popups, not default-open fields — the
  // whole point of this page is that email/password read as fixed account
  // facts you glance at, not a form you're mid-editing (owner feedback,
  // 2026-09-20).
  const [modal, setModal] = useState(null) // 'password' | 'email' | null
  const modalCardRef = useRef(null)
  useEscapeToClose(() => setModal(null))
  useFocusTrap(modalCardRef, !!modal)
  useScrollLock(!!modal)

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [changingPassword, setChangingPassword] = useState(false)
  const [passwordError, setPasswordError] = useState('')

  const [emailPassword, setEmailPassword] = useState('')
  const [newEmail, setNewEmail] = useState('')
  const [changingEmail, setChangingEmail] = useState(false)
  const [emailError, setEmailError] = useState('')

  useEffect(() => {
    authApi.me().then(me => {
      setEmail(me.email || '')
    })
  }, [])

  function closeModal() {
    setModal(null)
    setCurrentPassword('')
    setNewPassword('')
    setPasswordError('')
    setEmailPassword('')
    setNewEmail('')
    setEmailError('')
  }

  async function changePassword() {
    setPasswordError('')
    setChangingPassword(true)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      updateUserField('mustChangePassword', false)
      toast.success('Password changed.')
      closeModal()
    } catch (e) {
      setPasswordError(e.message || 'Failed to change password')
    } finally {
      setChangingPassword(false)
    }
  }

  async function changeEmail() {
    setEmailError('')
    setChangingEmail(true)
    try {
      const result = await authApi.changeEmail(emailPassword, newEmail)
      setEmail(result.email)
      updateUserField('email', result.email)
      toast.success('Email updated.')
      closeModal()
    } catch (e) {
      setEmailError(e.message || 'Failed to update email')
    } finally {
      setChangingEmail(false)
    }
  }

  async function handleExport() {
    setExporting(true)
    try {
      await userApi.export()
    } catch (e) {
      toast.error(e.message || 'Export failed')
    } finally {
      setExporting(false)
    }
  }

  async function handleTeamExport() {
    setExportingTeam(true)
    try {
      await userApi.exportTeam()
    } catch (e) {
      toast.error(e.message || 'Export failed')
    } finally {
      setExportingTeam(false)
    }
  }

  // Admins only: offer the old shared Team data for download when there is any.
  useEffect(() => {
    if (user?.role !== 'admin') return
    userApi.teamExportAvailable().then(r => setTeamExport(!!r?.available)).catch(() => {})
  }, [user?.role])

  return (
    <div className="max-w-lg mx-auto space-y-6">
      <SettingsPageHeader title="Account" backTo="/settings" backLabel="Settings" />

      {/* Email + Password */}
      <div className="card p-5">
        <h2 className="font-semibold mb-3">Sign-in</h2>
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Email</p>
              <p className="text-sm font-medium truncate">{email}</p>
            </div>
            <button onClick={() => setModal('email')} className="btn-secondary shrink-0">
              Update Email
            </button>
          </div>
          <div className="flex items-center justify-between gap-3 border-t border-charcoal-200 dark:border-charcoal-800 pt-3">
            <div className="min-w-0">
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Password</p>
              <p className="text-sm font-medium tracking-widest">••••••••</p>
            </div>
            <button onClick={() => setModal('password')} className="btn-secondary shrink-0">
              Reset Password
            </button>
          </div>
        </div>
      </div>

      {/* Two-Factor Authentication (moved here from its own Security page, 2026-09-20) */}
      <TwoFactorSection />

      <McpAccessSection />

      {/* Timezone */}
      <div className="card p-5">
        <div className="flex items-center justify-between gap-3 mb-1">
          <h2 className="font-semibold">Timezone</h2>
        </div>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-1">
          Central (Chicago), set for the family. Every time in the app uses it.
        </p>
      </div>

      {/* Your Brain */}
      <div className="card p-5">
        <h2 className="font-semibold mb-1">Your Brain</h2>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
          View and edit your Brain files directly — memory, profile, notes, and more.
        </p>
        <button onClick={() => navigate('/brain')} className="btn-secondary">
          Open Brain Editor
        </button>
      </div>

      {/* Export */}
      <div className="card p-5">
        <h2 className="font-semibold mb-3">Export</h2>
        <button
          onClick={handleExport}
          disabled={exporting}
          className="btn-secondary"
        >
          <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
          {exporting ? 'Preparing download…' : 'Export Brain (zip)'}
        </button>
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-2">
          If you ever used the old Business workspace, its folder is included here — LogCore no
          longer shows that data, but it stays stored until you remove it.
        </p>
        {teamExport && (
          <>
            <button
              onClick={handleTeamExport}
              disabled={exportingTeam}
              className="btn-secondary mt-3"
            >
              <Download className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
              {exportingTeam ? 'Preparing download…' : 'Export old Team data (zip)'}
            </button>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-2">
              The old shared Team pool&apos;s data — admins only.
            </p>
          </>
        )}
      </div>

      {modal === 'password' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Reset Password"
          onClose={closeModal}
          onCancel={closeModal}
          onSubmit={changePassword}
          submitLabel="Change Password"
          submitBusyLabel="Saving…"
          busy={changingPassword}
          submitDisabled={changingPassword || !currentPassword || newPassword.length < 8}
          error={passwordError}
        >
          <div className="space-y-2 mb-3">
            <div>
              <label className="block text-sm font-medium mb-1">Current password</label>
              <input
                type="password"
                value={currentPassword}
                onChange={e => setCurrentPassword(e.target.value)}
                className="input w-full"
                autoComplete="current-password"
                autoFocus
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">New password</label>
              <input
                type="password"
                value={newPassword}
                onChange={e => setNewPassword(e.target.value)}
                className="input w-full"
                autoComplete="new-password"
                minLength={8}
              />
            </div>
          </div>
        </SimpleFormModal>
      )}

      {modal === 'email' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Update Email"
          onClose={closeModal}
          onCancel={closeModal}
          onSubmit={changeEmail}
          submitLabel="Update Email"
          submitBusyLabel="Saving…"
          busy={changingEmail}
          submitDisabled={changingEmail || !emailPassword || !newEmail}
          error={emailError}
        >
          <div className="space-y-2 mb-3">
            <div>
              <label className="block text-sm font-medium mb-1">New email</label>
              <input
                type="email"
                value={newEmail}
                onChange={e => setNewEmail(e.target.value)}
                className="input w-full"
                autoComplete="email"
                autoFocus
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Current password</label>
              <input
                type="password"
                value={emailPassword}
                onChange={e => setEmailPassword(e.target.value)}
                className="input w-full"
                autoComplete="current-password"
              />
            </div>
          </div>
        </SimpleFormModal>
      )}

    </div>
  )
}
