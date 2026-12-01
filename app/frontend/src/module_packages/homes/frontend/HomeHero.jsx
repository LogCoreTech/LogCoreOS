import { House } from 'lucide-react'
import { daysBetween, inWords, isoToday } from '../../../lib/whenWords'

// The home's own banner (module redesign, 2026-11-30, mockups/homes.html):
// owned or rented and for how long, the name and address, then its money in
// one strip. A figure that isn't filled in simply isn't shown (quiet zeros).

function dollars(cents) {
  if (cents === null || cents === undefined) return null
  return `$${(cents / 100).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
}

function yearsSince(iso, today) {
  return Math.max(0, Math.floor(daysBetween(iso, today) / 365.25))
}

function tenureLine(home, today) {
  const isRent = home.ownership_type === 'rent'
  const v = (isRent ? home.rent : home.own) || {}
  const parts = [isRent ? 'Rented' : 'Owned']
  const since = isRent ? v.lease_start : v.purchase_date
  if (since && since <= today) {
    const years = yearsSince(since, today)
    parts.push(`since ${since.slice(0, 4)}`)
    if (years >= 1) parts.push(`${years} year${years === 1 ? '' : 's'}`)
  }
  if (home._owner === 'household') parts.push('🏠 Family')
  return parts.join(' · ')
}

function moneyCells(home, today) {
  if (home.ownership_type === 'rent') {
    const v = home.rent || {}
    const lease = v.lease_end
      ? (v.lease_end < today ? 'Ended' : new Date(`${v.lease_end}T12:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' }))
      : (v.monthly_rent_cents != null ? 'Month to month' : null)
    return [
      ['Rent', dollars(v.monthly_rent_cents), '/mo'],
      ['Lease ends', lease, '', v.lease_end && v.lease_end >= today ? inWords(v.lease_end, today) : ''],
      ['Deposit', dollars(v.security_deposit_cents), ''],
    ].filter(([, value]) => value)
  }
  const v = home.own || {}
  return [
    ['Mortgage', dollars(v.monthly_payment_cents), '/mo'],
    ['Property tax', dollars(v.property_tax_annual_cents), '/yr'],
    ['Bought for', dollars(v.purchase_price_cents), ''],
  ].filter(([, value]) => value)
}

const COLS = { 1: 'grid-cols-1', 2: 'grid-cols-2', 3: 'grid-cols-3' }

export default function HomeHero({ home }) {
  const today = isoToday()
  const cells = moneyCells(home, today)

  return (
    <div className="rounded-xl overflow-hidden border border-charcoal-200 dark:border-charcoal-800 bg-gradient-to-br from-orange-500/10 via-transparent to-transparent bg-white dark:bg-charcoal-900">
      <div className="px-4 pt-3.5 pb-3 relative overflow-hidden">
        <House className="absolute right-2 -top-3 w-[104px] h-[104px] text-charcoal-800/[0.07] dark:text-white/[0.06] pointer-events-none" strokeWidth={1.5} aria-hidden="true" />
        <p className="relative text-xs text-charcoal-500 dark:text-charcoal-400">{tenureLine(home, today)}</p>
        <h1 className="relative font-display text-[26px] font-semibold leading-tight mt-0.5 break-words">
          {home.icon && home.icon !== '🏘️' ? `${home.icon} ` : ''}{home.name}
        </h1>
        {home.address && <p className="relative text-[13px] text-charcoal-600 dark:text-charcoal-300 break-words">{home.address}</p>}
      </div>
      {cells.length > 0 && (
        <div className={`grid ${COLS[cells.length]} border-t border-charcoal-200 dark:border-charcoal-800 bg-white/70 dark:bg-charcoal-950/40 text-center py-2.5`}>
          {cells.map(([label, value, unit, hint], i) => (
            <div key={label} className={`px-1 min-w-0 ${i > 0 ? 'border-l border-charcoal-200 dark:border-charcoal-800' : ''}`}>
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{label}</p>
              <p className="text-[15px] font-semibold tabular-nums truncate">
                {value}{unit && <span className="text-xs font-normal text-charcoal-500 dark:text-charcoal-400">{unit}</span>}
              </p>
              {hint && <p className="text-[11px] text-charcoal-500 dark:text-charcoal-400 truncate">{hint}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
