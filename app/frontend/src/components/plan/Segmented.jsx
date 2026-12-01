// A small segmented switch (Mine / 🏠 Family / All) for the Plan screens.
// options: [{ id, label }]. A radio group: arrow keys move between options.
export default function Segmented({ options, value, onChange, label, className = '' }) {
  function onKeyDown(e, i) {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    e.preventDefault()
    const next = (i + (e.key === 'ArrowRight' ? 1 : -1) + options.length) % options.length
    onChange(options[next].id)
    e.currentTarget.parentElement?.children[next]?.focus()
  }
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={`inline-flex max-w-full rounded-xl bg-charcoal-100 dark:bg-charcoal-800 p-1 ${className}`}
    >
      {options.map((o, i) => {
        const on = o.id === value
        return (
          <button
            key={o.id}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={on ? 0 : -1}
            onClick={() => onChange(o.id)}
            onKeyDown={e => onKeyDown(e, i)}
            className={`min-h-[36px] min-w-0 px-3 sm:px-4 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
              on
                ? 'bg-white dark:bg-charcoal-950 text-fg shadow-sm'
                : 'text-charcoal-600 dark:text-charcoal-300 hover:text-fg'
            }`}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
