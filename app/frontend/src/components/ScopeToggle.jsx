import { FAMILY, PRIVATE } from '../lib/familyScope'

/**
 * Mine or Family: the one switch every create/edit form uses.
 *
 * value:      'private' | 'family'
 * onChange:   (scope) => void
 * lockedTo:   set to 'private' or 'family' when the other side isn't allowed
 *             (a guest can't share; only the owner can take an item back)
 * lockedHint: one short line saying why it is locked
 */
export default function ScopeToggle({ value, onChange, lockedTo, lockedHint }) {
  const current = value === FAMILY ? FAMILY : PRIVATE
  const options = [
    { id: PRIVATE, icon: '🔒', label: 'Mine', hint: 'Only you see this.' },
    { id: FAMILY, icon: '🏠', label: 'Family', hint: 'Everyone in the family sees this.' },
  ]
  const active = options.find(o => o.id === current)
  return (
    <div>
      <span className="block text-sm font-medium mb-1" id="scope-toggle-label">Who is it for?</span>
      <div
        role="radiogroup"
        aria-labelledby="scope-toggle-label"
        className="grid grid-cols-2 gap-1 bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-1"
      >
        {options.map(o => {
          const selected = o.id === current
          const disabled = !!lockedTo && lockedTo !== o.id
          return (
            <button
              key={o.id}
              type="button"
              role="radio"
              aria-checked={selected}
              disabled={disabled}
              onClick={() => onChange(o.id)}
              className={`min-h-[40px] rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                selected
                  ? 'bg-white dark:bg-charcoal-700 shadow-sm text-charcoal-900 dark:text-white'
                  : 'text-charcoal-500 dark:text-charcoal-400 hover:text-charcoal-700 dark:hover:text-charcoal-200'
              } ${disabled ? 'opacity-40 cursor-not-allowed' : ''}`}
            >
              <span aria-hidden="true" className="mr-1.5">{o.icon}</span>{o.label}
            </button>
          )
        })}
      </div>
      <p className="text-xs text-charcoal-400 mt-1">
        {lockedTo && lockedHint ? lockedHint : active.hint}
      </p>
    </div>
  )
}
