// Dates and repeats in plain words for list rows (module redesign,
// 2026-11-30: "Tomorrow · Sam · every Tuesday" instead of 2026-12-01).
// Dates are the app's YYYY-MM-DD strings, read as local days.

export function isoToday(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function atNoon(iso) {
  return new Date(`${iso}T12:00:00`)
}

/** Whole days from `fromIso` to `toIso` (negative when `toIso` is earlier). */
export function daysBetween(fromIso, toIso) {
  return Math.round((atNoon(toIso) - atNoon(fromIso)) / 86400000)
}

/** Today / Tomorrow / Yesterday / Wed (this week) / Tue, Dec 8 / Dec 8, 2027 */
export function dayWords(iso, todayIso = isoToday()) {
  if (!iso) return ''
  const d = atNoon(iso)
  if (Number.isNaN(d.getTime())) return iso
  const n = daysBetween(todayIso, iso)
  if (n === 0) return 'Today'
  if (n === 1) return 'Tomorrow'
  if (n === -1) return 'Yesterday'
  if (n > 1 && n < 7) return d.toLocaleDateString(undefined, { weekday: 'short' })
  const sameYear = d.getFullYear() === atNoon(todayIso).getFullYear()
  return sameYear
    ? d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

/** "in 5 days" / "in 6 weeks" for a date ahead; '' for today or the past. */
export function inWords(iso, todayIso = isoToday()) {
  const n = daysBetween(todayIso, iso)
  if (n <= 0) return ''
  if (n === 1) return 'tomorrow'
  if (n < 14) return `in ${n} days`
  if (n < 60) return `in ${Math.round(n / 7)} weeks`
  return `in ${Math.round(n / 30)} months`
}

const DAY_NAMES = { MO: 'Monday', TU: 'Tuesday', WE: 'Wednesday', TH: 'Thursday', FR: 'Friday', SA: 'Saturday', SU: 'Sunday' }

/** A task's repeat rule, short and lower case: "every Tuesday", "every 6 months". */
export function repeatWords(rule) {
  if (!rule || !rule.freq) return ''
  const n = rule.interval || 1
  const unit = { daily: 'day', weekly: 'week', monthly: 'month', yearly: 'year' }[rule.freq]
  if (!unit) return ''
  if (rule.freq === 'weekly' && n === 1 && (rule.weekdays || []).length === 1) {
    return `every ${DAY_NAMES[rule.weekdays[0]] || 'week'}`
  }
  return n === 1 ? `every ${unit}` : `every ${n} ${unit}s`
}
