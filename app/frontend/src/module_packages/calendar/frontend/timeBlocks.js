// Time blocks (2026-12-12): repeating weekly stretches of a person's time,
// like Google / Apple Calendar's working hours and focus time. Weekdays are
// stored 0 = Monday … 6 = Sunday (the backend's convention, Python's
// weekday()); JavaScript's getDay() counts from Sunday, so convert here.
import { EVENT_COLORS } from '../../../components/EventModal'
import { fmtTime, parseIso } from '../../../components/plan/planDates'

export const BLOCK_KINDS = [
  { id: 'available', label: 'Available', hint: 'Hours you can be reached', color: 'green' },
  { id: 'focus',     label: 'Focus',     hint: 'Busy, please don’t interrupt', color: 'purple' },
  { id: 'family',    label: 'Family',    hint: 'Family time', color: 'teal' },
]

// Monday first, as the days are stored.
export const DAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export const DAY_LETTERS = ['M', 'T', 'W', 'T', 'F', 'S', 'S']

export function kindOf(block) {
  return BLOCK_KINDS.find(k => k.id === block?.kind) || BLOCK_KINDS[0]
}

export function kindColor(block) {
  return EVENT_COLORS[kindOf(block).color]
}

// 0 = Monday for an ISO date.
export function weekdayOf(ds) {
  return (parseIso(ds).getDay() + 6) % 7
}

export function blocksOn(ds, blocks) {
  const wd = weekdayOf(ds)
  return blocks.filter(b => (b.weekdays || []).includes(wd))
}

// "Mon–Fri", "Every day", "Weekends", "Sat", "Mon, Wed, Fri".
export function daysSummary(weekdays = []) {
  const days = [...new Set(weekdays)].sort((a, b) => a - b)
  if (days.length === 7) return 'Every day'
  if (days.length === 2 && days[0] === 5 && days[1] === 6) return 'Weekends'
  const run = days.length > 2 && days.every((d, i) => i === 0 || d === days[i - 1] + 1)
  if (run) return `${DAY_LABELS[days[0]]}–${DAY_LABELS[days[days.length - 1]]}`
  return days.map(d => DAY_LABELS[d]).join(', ')
}

export function hoursSummary(block) {
  return `${fmtTime(block.start_time)}–${fmtTime(block.end_time)}`
}
