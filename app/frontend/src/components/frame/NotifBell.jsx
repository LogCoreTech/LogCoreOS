import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell } from 'lucide-react'
import { suggestions as sugApi } from '../../lib/api'
import { finance as financeApi } from '../../module_packages/finance/frontend/api'
import { dashboards as dashboardsApi, dashboardTemplates as dashboardTemplatesApi } from '../../module_packages/dashboard/frontend/api'
import { deepLinkUrl } from '../../lib/deepLinks'

// The notifications bell and its panel (moved out of Layout.jsx in the UI
// overhaul, 2026-11-30; behaviour unchanged). On phones the panel spans the
// width under the top bar; on wider screens it drops from the bell.
export default function NotifBell() {
  const [notifs, setNotifs] = useState([])
  const [open, setOpen] = useState(false)
  const panelRef = useRef(null)
  const navigate = useNavigate()

  // Navigation actions rendered as a View → button.
  function navTarget(action) {
    if (action?.type === 'open_admin_banking') return `/settings/admin/users/${action.user_id || ''}`
    if (action?.type === 'open_finance_book') return deepLinkUrl('finance', action.book_id)
    if (action?.type === 'open_contact') return deepLinkUrl('contacts', action.contact_id)
    if (action?.type === 'open_chat') return deepLinkUrl('chat', action.chat_id)
    if (action?.type === 'open_settings') return '/settings'
    if (action?.type === 'open_mcp_access') return `/settings/account?mcp=${action.key_id || ''}`
    if (action?.type === 'open_admin_mcp') return '/settings/admin/mcp'
    if (action?.type === 'finance_share') return '/finance'  // old book-share requests: books are no longer shared one by one
    if (action?.type === 'contacts_share') return '/contacts'  // old share requests: contacts are Mine or Family now
    if (action?.type === 'notes_share') return '/notes'  // old share requests: notes are Mine or Family now
    return null
  }

  function openTarget(n) {
    markRead(n.id)
    setOpen(false)
    navigate(navTarget(n.action))
  }

  function load() {
    // Guard against a non-array response (e.g. an error object) — `list || []`
    // would keep a truthy object and crash notifs.filter below.
    sugApi.notifications().then(list => setNotifs(Array.isArray(list) ? list : [])).catch(() => {})
  }

  useEffect(() => {
    load()
    const t = setInterval(load, 60000)
    return () => clearInterval(t)
  }, [])

  // Close panel when clicking outside
  useEffect(() => {
    if (!open) return
    function handler(e) {
      if (panelRef.current && !panelRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const unread = (Array.isArray(notifs) ? notifs : []).filter(n => !n.read).length

  function markRead(id) {
    sugApi.markRead(id).catch(() => {})
    setNotifs(prev => prev.map(n => n.id === id ? { ...n, read: true } : n))
  }

  async function respond(n, accept) {
    // Optimistically resolve the request notification
    setNotifs(prev => prev.map(x => x.id === n.id ? { ...x, status: 'resolved', read: true } : x))
    try {
      if (n.action?.type === 'finance_share') await financeApi.respondShare(n.id, accept)
      // dashboard_share/dashboard_template_share take (owner, id, accept) —
      // a different shape than the notif-id-keyed respondShare every other
      // module above uses.
      else if (n.action?.type === 'dashboard_share') await dashboardsApi.respondShare(n.action.owner, n.action.dashboard_id, accept)
      else if (n.action?.type === 'dashboard_template_share') await dashboardTemplatesApi.respondShare(n.action.owner, n.action.template_id, accept)
      // Any other action type (e.g. one left by a removed module) has nothing
      // to answer it — it just stays resolved locally.
    } catch { /* keep resolved locally */ }
    load()
  }

  function clearAll() {
    sugApi.clearAll().catch(() => {})
    setNotifs(prev => prev.map(n => ({ ...n, read: true })))
    setOpen(false)
  }

  function fmt(iso) {
    try {
      const d = new Date(iso)
      const now = new Date()
      const diff = Math.floor((now - d) / 60000)
      if (diff < 1) return 'just now'
      if (diff < 60) return `${diff}m ago`
      if (diff < 1440) return `${Math.floor(diff / 60)}h ago`
      return d.toLocaleDateString()
    } catch { return '' }
  }

  return (
    <div className="relative" ref={panelRef}>
      <button
        onClick={() => setOpen(o => !o)}
        className="btn-icon relative"
        title="Notifications"
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
      >
        <Bell className="w-5 h-5" strokeWidth={1.75} aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute top-1 right-1 min-w-4 h-4 px-1 bg-red-600 text-white text-[10px] font-medium rounded-full flex items-center justify-center leading-none">
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="fixed left-3 right-3 top-[calc(3.75rem+env(safe-area-inset-top))] min-[900px]:absolute min-[900px]:left-auto min-[900px]:right-0 min-[900px]:top-full min-[900px]:mt-2 min-[900px]:w-80 max-h-[70dvh] min-[900px]:max-h-[420px] bg-white dark:bg-charcoal-950 border border-charcoal-200 dark:border-charcoal-800 rounded-xl shadow-lg z-50 flex flex-col">
          <div className="flex items-center justify-between px-4 py-3 border-b border-charcoal-200 dark:border-charcoal-700">
            <span className="text-sm font-semibold">Notifications</span>
            {notifs.some(n => !n.read) && (
              <button onClick={clearAll} className="text-xs text-charcoal-400 hover:text-orange-500 transition-colors">
                Mark all read
              </button>
            )}
          </div>
          <div className="overflow-y-auto flex-1">
            {notifs.length === 0 ? (
              <p className="text-xs text-charcoal-400 dark:text-charcoal-500 text-center py-6">No notifications yet</p>
            ) : (
              notifs.map(n => (
                <div
                  key={n.id}
                  onClick={() => markRead(n.id)}
                  className={`px-4 py-3 border-b border-charcoal-100 dark:border-charcoal-800 last:border-0 cursor-pointer hover:bg-charcoal-50 dark:hover:bg-charcoal-800 transition-colors ${n.read ? 'opacity-60' : ''}`}
                >
                  <div className="flex items-start gap-2">
                    {!n.read && <div className="w-1.5 h-1.5 rounded-full bg-orange-500 mt-1.5 shrink-0" />}
                    <div className={!n.read ? '' : 'pl-3.5'}>
                      <p className="text-xs font-semibold text-charcoal-800 dark:text-charcoal-100">{n.title}</p>
                      <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5 line-clamp-2">{n.body}</p>
                      {navTarget(n.action) ? (
                        // Navigation action — always available (re-viewable, no resolve)
                        <div className="flex gap-2 mt-1.5" onClick={e => e.stopPropagation()}>
                          <button
                            onClick={() => openTarget(n)}
                            className="btn-primary text-[11px] px-2.5 py-1"
                          >
                            View →
                          </button>
                          <span className="text-[10px] text-charcoal-400 dark:text-charcoal-500 self-center">{fmt(n.created_at)}</span>
                        </div>
                      ) : n.action && n.status !== 'resolved' ? (
                        <div className="flex gap-2 mt-1.5" onClick={e => e.stopPropagation()}>
                          <button onClick={() => respond(n, true)} className="btn-primary text-[11px] px-2.5 py-1">Accept</button>
                          <button onClick={() => respond(n, false)} className="btn-ghost text-[11px] px-2.5 py-1">Decline</button>
                        </div>
                      ) : (
                        <p className="text-[10px] text-charcoal-400 dark:text-charcoal-500 mt-1">
                          {n.action ? '✓ handled · ' : ''}{fmt(n.created_at)}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
