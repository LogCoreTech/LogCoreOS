// Exported (not just used internally below) so a converted module's own
// frontend/api.js can build a hand-rolled fetch (e.g. a multipart upload
// requestFile() doesn't support the exact shape of) on the same base path,
// instead of hardcoding '/api/v1' a second time.
export const BASE = '/api/v1'

function headers(extra = {}) {
  return { 'Content-Type': 'application/json', ...extra }
}

// Re-check the session with a raw /me call (no recursion through request()).
// A single stray 401 from a data call or background poll used to hard-log-out
// the user; now we only clear the session when /me itself confirms it's dead.
let _sessionCheck = null
function sessionStillValid() {
  if (!_sessionCheck) {
    _sessionCheck = fetch(`${BASE}/auth/me`, { headers: headers(), credentials: 'include' })
      .then(r => r.status !== 401)          // 401 = genuinely expired
      .catch(() => true)                    // network blip → assume valid, don't kick
      .finally(() => { _sessionCheck = null })
  }
  return _sessionCheck
}

// An Error that also carries the HTTP status (callers like the baby offline queue classify by it).
const httpError = (message, status) => Object.assign(new Error(message), { status })

// Pages a signed-out person must be able to stay on: a 401 there (the app's own /me check on load,
// the 30-second poll) never bounces to /login. The helper invite link was bounced before its form
// could show (owner, 2026-12-28: "the invite link did not log her in, it asked her to sign in").
const onPublicPage = () => /^\/invite\//.test(window.location.pathname)

async function request(method, path, body, extraHeaders) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: headers(extraHeaders),
    credentials: 'include',  // httpOnly cookie sent automatically by browser
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401) {
    if (window.location.pathname.startsWith('/login')) {
      // On the login page surface the real server error (e.g. "Invalid email or password")
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Invalid credentials')
    }
    if (onPublicPage()) throw httpError('Not signed in.', 401)
    // Verify before nuking the session — a lone 401 is often transient.
    if (path === '/auth/me' || !(await sessionStillValid())) {
      localStorage.removeItem('lc_user')
      window.location.href = '/login'
      throw httpError('Session expired. Please sign in again.', 401)
    }
    throw httpError('Request failed — please try again.', 401)
  }
  if (res.status === 204) return null
  // A non-JSON body (a proxy's own error page, a bare-text 500 from
  // somewhere outside this app's own JSON error handling) must not surface
  // as an opaque JSON.parse failure — Safari in particular throws its own
  // "The string did not match the expected pattern." for invalid JSON,
  // which reads as a mystery error with zero indication anything server-side
  // went wrong (found via a real push-notification bug, 2026-08-15).
  let data
  try {
    data = await res.json()
  } catch {
    throw httpError(res.ok ? 'Unexpected response from server.' : `Request failed (${res.status}).`, res.status)
  }
  if (!res.ok) {
    const detail = data.detail
    const msg = Array.isArray(detail)
      ? detail.map(e => e.msg || String(e)).join('; ')
      : (detail || 'Request failed')
    throw httpError(msg, res.status)
  }
  return data
}

// Exported (not just used internally below) so a converted module's own
// frontend/api.js — e.g. module_packages/journal/frontend/api.js — can build
// its client on the same session-handling/error-normalization logic instead
// of duplicating fetch/credentials/header code per module.
export const get    = (path)       => request('GET',    path)
export const post   = (path, body) => request('POST',   path, body)
export const put    = (path, body) => request('PUT',    path, body)
export const patch  = (path, body) => request('PATCH',  path, body)
export const del    = (path)       => request('DELETE', path)

async function requestFile(method, path, file) {
  const fd = new FormData()
  fd.append('file', file)
  // No Content-Type header — the browser sets the multipart boundary itself
  const res = await fetch(`${BASE}${path}`, {
    method,
    credentials: 'include',
    body: fd,
  })
  if (res.status === 401) {
    localStorage.removeItem('lc_user')
    if (!window.location.pathname.startsWith('/login') && !onPublicPage()) window.location.href = '/login'
    throw httpError('Session expired. Please sign in again.', 401)
  }
  if (res.status === 204) return null
  const data = await res.json()
  if (!res.ok) throw new Error(data.detail || 'Request failed')
  return data
}

export const auth = {
  register: (email, password, name, session_minutes) =>
    post('/auth/register', { email, password, name, session_minutes }),
  login:            (email, password) => post('/auth/login',   { email, password }),
  logout:           ()                => post('/auth/logout',  {}),
  token:            (email, password) => post('/auth/token',   { email, password }),
  verifyTotp:       (pendingToken, code) => post('/auth/2fa/verify-login', { pending_token: pendingToken, code }),
  me:               ()                => get('/auth/me'),
  today:            ()                => get('/auth/today'),
  status:           ()                => get('/auth/status'),
  updateMe:         (data)            => patch('/auth/me', data),
  changePassword:   (currentPassword, newPassword) =>
    post('/auth/me/password', { current_password: currentPassword, new_password: newPassword }),
  changeEmail:      (currentPassword, newEmail) =>
    post('/auth/me/email', { current_password: currentPassword, new_email: newEmail }),
  uploadBackground: (file)            => requestFile('POST', '/auth/me/background', file),
  deleteBackground: ()                => del('/auth/me/background'),
}

export const totp = {
  status:              ()     => get('/auth/2fa/status'),
  setup:               ()     => post('/auth/2fa/setup', {}),
  enable:              (code) => post('/auth/2fa/enable', { code }),
  disable:             (currentPassword, code) =>
    post('/auth/2fa/disable', { current_password: currentPassword, code }),
  regenerateRecovery:  (code) => post('/auth/2fa/recovery-codes/regenerate', { code }),
}

// The signed-in user's own MCP keys — admins set them up, the user accepts
// (the key is in acceptApiKey's response only), declines, or revokes.
export const mcpAccess = {
  list:          ()                    => get('/auth/me/api-keys'),
  accept:        (id, currentPassword) => post(`/auth/me/api-keys/${id}/accept`, { current_password: currentPassword }),
  decline:       (id)                  => post(`/auth/me/api-keys/${id}/decline`, {}),
  respondChange: (id, accept)          => post(`/auth/me/api-keys/${id}/change`, { accept }),
  revoke:        (id)                  => del(`/auth/me/api-keys/${id}`),
  request:       (note)                => post('/auth/me/api-keys/request', { note }),
}

export const help = {
  content:       ()     => get('/help/content'),
  whatsNew:      ()     => get('/help/whats-new'),
  getOnboarding: ()     => get('/help/onboarding'),
  setOnboarding: (data) => put('/help/onboarding', data),
}

export const priorities = {
  get:          ()        => get('/priorities'),
  saveOverride: (order)   => post('/priorities/override', { order }),
  getPool:      ()        => get('/priorities/pool'),
  setPool:      (data)    => request('PUT', '/priorities/pool', data),
}

// Shared tag vocabulary for Goals + Tasks (2026-08-29) — see
// services/tags_service.py's own docstring for why this stays core.
export const tags = {
  list: (pool = false) => get(`/tags?pool=${pool}`),
}

// App-wide search fan-out (2026-08-29) — see services/search_service.py's
// own docstring for why this stays core, same shape as `tags` above.
export const search = {
  query: (q, tags = [], { provider = null } = {}) => {
    const params = new URLSearchParams()
    if (q) params.set('q', q)
    for (const t of tags) params.append('tags', t)
    if (provider) params.set('provider', provider)
    return get(`/search?${params.toString()}`)
  },
}

export const helpers = {
  list:        ()            => get('/auth/admin/helpers'),
  overview:    ()            => get('/auth/admin/access-overview'),
  stopAll:     (id)          => post(`/auth/admin/helpers/${id}/stop-all`, {}),
  invite:      (body)        => post('/auth/admin/invites', body),
  revoke:      (userId)      => del(`/auth/admin/users/${userId}/invite`),
  setSections: (id, sections) => put(`/auth/admin/helpers/${id}/sections`, { sections }),
  setHealthMembers: (id, members) => put(`/auth/admin/helpers/${id}/health-members`, { members }),
  setActive:   (id, active)  => put(`/auth/admin/helpers/${id}/active`, { active }),
  newInvite:   (id)          => post(`/auth/admin/helpers/${id}/invite`, {}),
  inviteInfo:  (token)       => get(`/auth/helper-invite/${token}`),
  accept:      (token, email, password, name) => post(`/auth/helper-invite/${token}`, { email, password, name }),
}

export const admin = {
  // User management
  users:             ()                          => get('/auth/users'),
  listUsers:         ()                          => get('/auth/admin/users'),
  createUser:        (u)                         => post('/auth/admin/users', u),
  updateUserRole:    (id, role)                  => patch(`/auth/admin/users/${id}`, { role }),
  deleteUser:        (id)                        => del(`/auth/admin/users/${id}`),
  resetPassword:     (id)                        => post(`/auth/admin/users/${id}/reset-password`, {}),
  resetTotp:         (id)                        => post(`/auth/admin/users/${id}/2fa/reset`, {}),
  deletionPreview:   (id)                        => get(`/auth/admin/users/${id}/deletion-preview`),
  deletionExecute:   (id, decisions)              => post(`/auth/admin/users/${id}/deletion-execute`, { decisions }),
  updateModules:          (userId, disabledModules)          => patch(`/auth/users/${userId}/modules`, { disabled_modules: disabledModules }),
  updateUser:        (userId, data)              => patch(`/auth/users/${userId}`, data),
  // Per-account changes on top of the family role: modules switched off, and
  // modules switched on over the role's default.
  updateUserModules: (userId, disabledModules, enabledModules = []) => patch(`/auth/users/${userId}/modules`, { disabled_modules: disabledModules, enabled_modules: enabledModules }),
  updateRole:        (userId, role)              => patch(`/auth/users/${userId}/role`, { role }),
  getAuditLog:       (limit = 100)                => get(`/auth/admin/audit-log?limit=${limit}`),
  // MCP keys (admin side) — an MCP key is never returned to the admin at all;
  // only the person it acts as sees it, when they accept
  listApiKeys:       ()                          => get('/auth/admin/api-keys'),
  createApiKey:      (data)                      => post('/auth/admin/api-keys', data),
  updateApiKey:      (id, data)                  => patch(`/auth/admin/api-keys/${id}`, data),
  revokeApiKey:      (id)                        => del(`/auth/admin/api-keys/${id}`),
  dismissKeyRequest: (id)                        => post(`/auth/admin/api-keys/requests/${id}/dismiss`, {}),
  // Registration settings
  getSettings:       ()                          => get('/auth/admin/settings'),
  updateSettings:    (s)                         => patch('/auth/admin/settings', s),
  // AI provider settings
  getAiSettings:         ()    => get('/auth/admin/ai-settings'),
  updateAiSettings:      (s)   => patch('/auth/admin/ai-settings', s),
  getAiProviderCatalog:  ()    => get('/auth/admin/ai-provider-catalog'),
  loadAiModels:          (req) => post('/auth/admin/ai-settings/models', req),
  // Web search settings
  getSearchSettings:     ()    => get('/auth/admin/search-settings'),
  updateSearchSettings:  (s)   => patch('/auth/admin/search-settings', s),
  // Hosting / tunnel settings
  getHostingSettings:    ()    => get('/auth/admin/hosting-settings'),
  updateHostingSettings: (s)   => patch('/auth/admin/hosting-settings', s),
  applyHostingSettings:  ()    => post('/auth/admin/hosting-settings/apply', {}),
}

export const aiUsage = {
  overview:         (month)            => get(`/ai-usage/overview${month ? `?month=${month}` : ''}`),
  users:            (month)            => get(`/ai-usage/users${month ? `?month=${month}` : ''}`),
  getDefaults:      ()                 => get('/ai-usage/defaults'),
  updateDefaults:   (body)             => patch('/ai-usage/defaults', body),
  updateUserLimits: (userId, body)     => patch(`/ai-usage/users/${userId}/limits`, body),
  me:               ()                 => get('/ai-usage/me'),
}

export const setup = {
  status: ()       => get('/setup/status'),
  create: (data)   => post('/setup', data),
}

export const brain = {
  list:     ()                    => get('/brain/files'),
  getFile:  (path)                => get(`/brain/files/${path}`),
  saveFile: (path, content)       => request('PUT', `/brain/files/${path}`, { content }),
}

export const trash = {
  list:    ()                          => get('/trash'),
  restore: (store_user, entry_id)      => post('/trash/restore', { store_user, entry_id }),
  purge:   (store_user, entry_id)      => post('/trash/purge', { store_user, entry_id }),
  bulk:    (items, action)             => post('/trash/bulk', { items, action }),
}

// App-wide online/offline presence (2026-08-17) — Layout.jsx pings this on
// an interval while any page is open and visible. Distinct from
// chat.presence above, which is a per-conversation "I'm looking at this
// exact chat" signal for suppressing a redundant notification, not a
// general online/offline status.
export const presence = {
  ping: () => post('/presence/ping'),
}

export const welcomeBack = {
  check: () => get('/welcome-back/check'),
}

export const push = {
  vapidKey:     ()           => get('/push/vapid-key'),
  subscribe:    (sub)        => post('/push/subscribe', sub),
  unsubscribe:  (endpoint)   => request('DELETE', '/push/subscribe', { endpoint }),
  test:         ()           => post('/push/test', {}),
  devices:      ()           => get('/push/devices'),
  removeDevice: (id)         => request('DELETE', `/push/devices/${id}`),
  renameDevice: (id, label)  => request('PATCH', `/push/devices/${id}`, { label }),
}

export const suggestions = {
  list:              ()    => get('/suggestions'),
  update:            (id, data) => request('PUT', `/suggestions/${id}`, data),
  run:               (id)  => post(`/suggestions/${id}/run`, {}),
  deleteCustom:      (id)  => del(`/suggestions/custom/${id}`),
  notifications:     ()    => get('/suggestions/notifications'),
  chatNotifications: ()    => get('/suggestions/notifications?delivery=chat'),
  markRead:          (id)  => post(`/suggestions/notifications/${id}/read`, {}),
  clearAll:          ()    => request('DELETE', '/suggestions/notifications'),
}

export const features = {
  get:         ()                     => get('/auth/admin/features'),
  setUserRole: (userId, feature_role) => patch(`/auth/admin/features/users/${userId}/role`, { feature_role }),
}

export const update = {
  status:        ()           => get('/update/status'),
  check:         ()           => post('/update/check', {}),
  apply:         ()           => post('/update/apply', {}),
  resync:        ()           => post('/update/resync', {}),
  log:           (lines = 100) => get(`/update/log?lines=${lines}`),
  patchSettings: (body)       => patch('/update/settings', body),
}


async function downloadZip(path, fallbackName) {
  const res = await fetch(`${BASE}${path}`, { headers: headers(), credentials: 'include' })
  if (!res.ok) {
    let detail = 'Export failed'
    try { detail = (await res.json()).detail || detail } catch { /* not JSON */ }
    throw new Error(detail)
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = res.headers.get('Content-Disposition')?.match(/filename="(.+)"/)?.[1] || fallbackName
  a.click()
  URL.revokeObjectURL(url)
}

export const user = {
  export: () => downloadZip('/user/export', 'brain.zip'),
  // Admin-only: the old shared Team pool's data (left on disk by the
  // family-only conversion, never shown anywhere else).
  teamExportAvailable: () => get('/user/export/team/available'),
  exportTeam: () => downloadZip('/user/export/team', 'team_data.zip'),
}

export const modStore = {
  catalog:    ()             => get('/mod-store/catalog'),
  installed:  ()             => get('/mod-store/installed'),
  active:     ()             => get('/mod-store/active'),
  install:    (id)           => post(`/mod-store/install/${id}`, {}),
  uninstall:  (id)           => post(`/mod-store/uninstall/${id}`, {}),
  // Bypasses the generic request() helper deliberately: a 409 here means
  // "other users are online, confirm before proceeding" — an expected,
  // structured response ({message, online_users}) the caller should branch
  // on, not a string error. request()'s generic error handling only knows
  // how to stringify an array or plain-string `detail`; an object detail
  // would collapse to the useless "[object Object]".
  async restart(force = false) {
    const res = await fetch(`${BASE}/mod-store/restart`, {
      method: 'POST',
      headers: headers(),
      credentials: 'include',
      body: JSON.stringify({ force }),
    })
    const data = await res.json().catch(() => ({}))
    if (res.status === 409) {
      return {
        ok: false,
        conflict: true,
        onlineUsers: data.detail?.online_users || [],
        message: data.detail?.message || 'Other users are currently online.',
      }
    }
    if (!res.ok) {
      throw new Error(data.detail || 'Restart failed — check server logs.')
    }
    return { ok: true, conflict: false, ...data }
  },
}
