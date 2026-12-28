import { useState } from 'react'

// Shows a made invite link once, with Copy. The link is shown only at creation (only its hash is stored).
export default function InviteLink({ name, path, expiresAt }) {
  const [copied, setCopied] = useState(false)
  const url = `${window.location.origin}${path}`
  const days = expiresAt ? Math.max(1, Math.round((new Date(expiresAt) - Date.now()) / 86400000)) : 7
  return (
    <div className="card p-3 space-y-2 border-orange-500" data-testid="invite-link">
      <p className="text-sm font-bold">Invite link for {name}</p>
      <p className="text-xs break-all select-all">{url}</p>
      <button type="button" className="btn-primary min-h-[44px] w-full" onClick={() => { navigator.clipboard?.writeText(url); setCopied(true) }}>{copied ? 'Copied ✓' : 'Copy link'}</button>
      <p className="text-xs text-charcoal-500">Send it only to {name}. It works once and stops after {days} days. They set their own name, email and password.</p>
    </div>
  )
}
