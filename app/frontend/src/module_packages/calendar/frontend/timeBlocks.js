// Time blocks (2026-12-12): repeating weekly stretches of a person's time,
// like Google / Apple Calendar's working hours and focus time. Weekdays are
// stored 0 = Monday … 6 = Sunday (the backend's convention, Python's
// weekday()); JavaScript's getDay() counts from Sunday, so convert here.
// The day rules mirror the backend's time_blocks.hours_on(): a one-day change
// wins (its windows, or off), else the weekday inside starts_on / ends_on.
import { fmtTime, parseIso } from '../../../components/plan/planDates'

// Kind colours (maintainer, 2026-12-12): work blue, house green, family
// orange, Available a light green shading. Focus keeps purple.
export const BLOCK_KINDS = [
  { id: 'available', label: 'Available', hint: 'Hours you can be reached', color: '#4ade80', tint: '#4ade8026' },
  { id: 'work',      label: 'Work',      hint: 'Your job, commute included', color: '#3b82f6', tint: '#3b82f61a' },
  { id: 'focus',     label: 'Focus',     hint: 'Busy, please don’t interrupt', color: '#a855f7', tint: '#a855f71a' },
  { id: 'house',     label: 'House',     hint: 'Time for the house and yard', color: '#16a34a', tint: '#16a34a1a' },
  { id: 'family',    label: 'Family',    hint: 'Family time', color: '#f97316', tint: '#f973161a' },
]

// Monday first, as the days are stored.
export const DAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export const DAY_LETTERS = ['M', 'T', 'W', 'T', 'F', 'S', 'S']

export function kindOf(block) {
  return BLOCK_KINDS.find(k => k.id === block?.kind) || BLOCK_KINDS[0]
}

export function kindColor(block) {
  return kindOf(block).color
}

export function kindTint(block) {
  return kindOf(block).tint
}

// 0 = Monday for an ISO date.
export function weekdayOf(ds) {
  return (parseIso(ds).getDay() + 6) % 7
}

export function exceptionOn(block, ds) {
  return (block.exceptions || []).find(e => e.date === ds) || null
}

// The block's windows on one day: [{ start_time, end_time, exception, note, overnight }].
export function windowsOn(block, ds) {
  const exc = exceptionOn(block, ds)
  let list
  if (exc) {
    list = (exc.windows || []).map(([s, e]) => ({ start_time: s, end_time: e, exception: true, note: exc.note || '' }))
  } else {
    const runs = (block.weekdays || []).includes(weekdayOf(ds))
      && (!block.starts_on || ds >= block.starts_on)
      && (!block.ends_on || ds <= block.ends_on)
    list = runs ? [{ start_time: block.start_time, end_time: block.end_time, exception: false, note: '' }] : []
  }
  return list.map(w => ({ ...w, overnight: w.end_time < w.start_time }))
}

// Every block window on a day: [{ block, start_time, end_time, exception, note, overnight }].
export function blocksOn(ds, blocks) {
  const out = []
  for (const b of blocks) for (const w of windowsOn(b, ds)) out.push({ block: b, ...w })
  return out.sort((a, b) => a.start_time.localeCompare(b.start_time))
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
  const next = block.end_time < block.start_time ? ' (next day)' : ''
  return `${fmtTime(block.start_time)}–${fmtTime(block.end_time)}${next}`
}

// "Dec 14" for a short date label.
export function shortDay(ds) {
  return parseIso(ds).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
}
