// The mark inside every "done" button: a ring (or rounded box) that fills and
// draws its check when `done` turns true. Transitions live in index.css
// (.tick-*): fill 150 ms, check 200 ms after 80 ms, undo 100 ms, nothing for
// reduced motion. A mark that is already done when it first shows never draws.
const TONES = {
  accent: { ring: 'border-orange-500', fill: 'bg-orange-500 text-on-accent' },
  green: { ring: 'border-green-600', fill: 'bg-green-600 text-white' },
}

// `className` = size and corners, `ringClass` = the ring's width, `idleClass` =
// the ring's color until it's done.
export default function TickMark({ done = false, tone = 'accent', className = '', ringClass = 'border-2', idleClass = '' }) {
  const t = TONES[tone] || TONES.accent
  return (
    <span aria-hidden="true" className={`relative block shrink-0 ${done ? 'tick-on' : ''} ${className}`}>
      <span className={`tick-ring absolute inset-0 rounded-[inherit] ${ringClass} ${done ? t.ring : idleClass}`} />
      <span className={`tick-fill absolute inset-0 flex items-center justify-center rounded-[inherit] ${t.fill}`}>
        <svg viewBox="0 0 24 24" className="w-[60%] h-[60%]" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round">
          <path className="tick-draw" pathLength="1" d="M4.5 12.5 9.5 17.5 19.5 6.5" />
        </svg>
      </span>
    </span>
  )
}
