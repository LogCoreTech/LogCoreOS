import TickMark from './TickMark'

// The round tick of the Plan screens (Reminders style). A 44 px tap area
// around a 24 px circle; filled with the accent once done.
export default function TickCircle({ done = false, onClick, disabled = false, label, className = '' }) {
  return (
    <button
      type="button"
      onClick={e => { e.stopPropagation(); onClick?.() }}
      disabled={disabled}
      aria-label={label || (done ? 'Mark as not done' : 'Mark as done')}
      aria-pressed={done}
      className={`group shrink-0 -m-2.5 p-2.5 inline-flex items-center justify-center rounded-full disabled:opacity-40 disabled:cursor-not-allowed ${className}`}
    >
      <TickMark
        done={done}
        className="w-6 h-6 rounded-full"
        ringClass="border-[1.5px]"
        idleClass="border-charcoal-300 dark:border-charcoal-600 group-hover:border-orange-500 group-disabled:group-hover:border-charcoal-300"
      />
    </button>
  )
}
