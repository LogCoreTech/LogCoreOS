import { isValidElement } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'

// One settings menu row (Loqva's menu rows): put several inside one
// `.card divide-y` so they read as hairline-divided rows. `icon` may be an
// emoji or an element (as before) or a lucide icon component, drawn at the
// frame's size.
function RowIcon({ icon }) {
  if (icon == null || icon === false) return null
  if (typeof icon === 'string' || typeof icon === 'number' || isValidElement(icon)) {
    return <span className="text-base leading-none shrink-0 flex items-center justify-center min-w-[1.25rem]">{icon}</span>
  }
  const Icon = icon
  return <Icon className="w-5 h-5 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} aria-hidden="true" />
}

export default function MenuRow({ icon, label, subtitle, to, onClick, disabled, trailing }) {
  const classes = `w-full min-h-[44px] flex items-center gap-3 px-4 py-2.5 text-left transition-colors overflow-hidden ${
    disabled
      ? 'opacity-50 cursor-not-allowed'
      : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-800/60'
  }`

  const content = (
    <>
      <RowIcon icon={icon} />
      <span className="flex-1 min-w-0">
        <span className="block text-sm font-medium truncate">{label}</span>
        {subtitle && (
          <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">
            {subtitle}
          </span>
        )}
      </span>
      {trailing}
      {!disabled && (to || onClick) && (
        <ChevronRight className="w-4 h-4 shrink-0 text-charcoal-400 dark:text-charcoal-500" strokeWidth={1.75} aria-hidden="true" />
      )}
    </>
  )

  if (to && !disabled) {
    return (
      <Link to={to} className={classes}>
        {content}
      </Link>
    )
  }

  return (
    <button type="button" onClick={disabled ? undefined : onClick} disabled={disabled} className={classes}>
      {content}
    </button>
  )
}
