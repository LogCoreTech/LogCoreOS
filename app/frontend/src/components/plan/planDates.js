// Dates and times in words for the Plan screens (Today, Tasks, Calendar,
// Goals; UI redesign 2026-11-30): "Today", "Tomorrow", "Thu", "Dec 3",
// "4:45 pm". All local dates are "YYYY-MM-DD" strings, like the records.

export function isoDate(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function parseIso(iso) {
  return new Date(`${iso}T12:00:00`)
}

export function addDays(iso, n) {
  const d = parseIso(iso)
  d.setDate(d.getDate() + n)
  return isoDate(d)
}

// Whole days from `from` to `to` (positive when `to` is later).
export function daysBetween(from, to) {
  return Math.round((parseIso(to) - parseIso(from)) / 86400000)
}

// "Today", "Tomorrow", "Yesterday", a weekday within a week either way,
// else "Dec 3" (with the year when it isn't this year).
export function dayWord(iso, todayIso = isoDate()) {
  if (!iso) return ''
  const diff = daysBetween(todayIso, iso)
  if (diff === 0) return 'Today'
  if (diff === 1) return 'Tomorrow'
  if (diff === -1) return 'Yesterday'
  const d = parseIso(iso)
  if (diff > 1 && diff < 7) return d.toLocaleDateString(undefined, { weekday: 'short' })
  if (diff < -1 && diff > -7) return d.toLocaleDateString(undefined, { weekday: 'short' })
  return shortDate(iso, todayIso)
}

// "Dec 3", or "Dec 3, 2027" outside this year.
export function shortDate(iso, todayIso = isoDate()) {
  const d = parseIso(iso)
  const sameYear = iso.slice(0, 4) === todayIso.slice(0, 4)
  return d.toLocaleDateString(undefined, sameYear ? { month: 'short', day: 'numeric' } : { month: 'short', day: 'numeric', year: 'numeric' })
}

// "14:30" -> "2:30 pm"
export function fmtTime(hhmm) {
  if (!hhmm) return ''
  const [h, m] = hhmm.split(':').map(Number)
  const suffix = h >= 12 ? 'pm' : 'am'
  const h12 = h % 12 === 0 ? 12 : h % 12
  return `${h12}:${String(m || 0).padStart(2, '0')} ${suffix}`
}

// "14:30" -> { clock: "2:30", suffix: "pm" } for the big Up next time.
export function splitTime(hhmm) {
  const [clock, suffix] = fmtTime(hhmm).split(' ')
  return { clock, suffix }
}

export function minutesOfDay(hhmm) {
  if (!hhmm) return null
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + (m || 0)
}

export function nowMinutes(d = new Date()) {
  return d.getHours() * 60 + d.getMinutes()
}

// "in 35 min", "in 1 h 20 min", "in 2 h"
export function untilWords(minutes) {
  if (minutes <= 0) return 'now'
  if (minutes < 60) return `in ${minutes} min`
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `in ${h} h ${m} min` : `in ${h} h`
}

// Monday of the week holding `iso` (for "done this week").
export function weekStartMonday(iso = isoDate()) {
  const d = parseIso(iso)
  const back = (d.getDay() + 6) % 7
  return addDays(iso, -back)
}
