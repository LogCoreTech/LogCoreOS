// Small pure helpers for the baby card (no React: easy to test with node).

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

// 134 -> "2h 14m", 45 -> "45 min", 120 -> "2h"
export function fmtMin(m) {
  const n = Math.round(Number(m) || 0)
  if (n < 60) return `${n} min`
  const h = Math.floor(n / 60), r = n % 60
  return r ? `${h}h ${r}m` : `${h}h`
}

// "2026-12-25 11:46 PM" (as the server writes it) -> "Last night 11:46 PM",
// "Yesterday 9:10 AM", "Today 2:05 AM", "Dec 23 4:00 PM".
export function dayLabel(localTime, now = new Date()) {
  const m = /^(\d{4})-(\d{2})-(\d{2})\s+(\d{1,2}):(\d{2})\s*([AP]M)$/i.exec(String(localTime || '').trim())
  if (!m) return String(localTime || '')
  const [, y, mo, d, hh, mm, ap] = m
  const clock = `${Number(hh)}:${mm} ${ap.toUpperCase()}`
  const a = Date.UTC(+y, +mo - 1, +d)
  const b = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const diff = Math.round((b - a) / 86400000)
  let hour = Number(hh) % 12 + (ap.toUpperCase() === 'PM' ? 12 : 0)
  if (diff === 0) return `Today ${clock}`
  if (diff === 1) return `${hour >= 20 ? 'Last night' : 'Yesterday'} ${clock}`
  return `${MONTHS[+mo - 1]} ${Number(d)} ${clock}`
}

// "2026-12-26" -> { text: "Tomorrow", overdue: false }; past dates are overdue.
export function friendlyDue(iso, now = new Date()) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''))
  if (!m) return { text: String(iso || ''), overdue: false }
  const a = Date.UTC(+m[1], +m[2] - 1, +m[3])
  const b = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const diff = Math.round((a - b) / 86400000)
  if (diff < -1) return { text: `${-diff} days overdue`, overdue: true }
  if (diff === -1) return { text: 'Yesterday · overdue', overdue: true }
  if (diff === 0) return { text: 'Today', overdue: false }
  if (diff === 1) return { text: 'Tomorrow', overdue: false }
  if (diff < 7) return { text: new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('en-US', { weekday: 'long' }), overdue: false }
  return { text: `${MONTHS[+m[2] - 1]} ${Number(m[3])}`, overdue: false }
}

export const newEntryId = () =>
  Array.from({ length: 12 }, () => Math.floor(Math.random() * 36).toString(36)).join('')

// A save that failed because the network or server was down (worth retrying),
// not because the server said "no" (a real error the person must see).
export function isRetryable(e) {
  const st = Number(e?.status) || 0 // lib/api.js puts the HTTP status on its errors
  if (st === 401 || st === 403 || st === 429 || st >= 500) return true
  return e instanceof TypeError || /Request failed \(5\d\d\)/.test(String(e?.message || ''))
}

// The server said "this entry is wrong" (400/422): retrying can never work, so it may be dropped.
export function isRefusal(e) {
  const st = Number(e?.status) || 0
  return st === 400 || st === 422
}

// Night mode: 'off' | 'on' | 'auto' (auto = dark and dim from 9 PM to 6 AM).
export function nightActive(mode, now = new Date()) {
  if (mode === 'on') return true
  if (mode !== 'auto') return false
  const h = now.getHours()
  return h >= 21 || h < 6
}

// The growth table as CSV text (one row per measurement, with percentiles).
export function growthCsv(g) {
  const cols = ['on', 'age_days', 'weight_kg', 'weight_kg_pct', 'length_cm', 'length_cm_pct', 'head_cm', 'head_cm_pct']
  const cell = v => (v == null ? '' : String(v).includes(',') ? `"${v}"` : String(v))
  const rows = (g?.points || []).map(p => cols.map(c => cell(p[c])).join(','))
  return [cols.join(','), ...rows].join('\n') + '\n'
}
