import { useRef, useState } from 'react'
import { Check, RotateCcw } from 'lucide-react'

// Swipe a row left or right past a threshold to finish it (touch and pen
// only; a mouse keeps plain clicks). The tick on the row always works too,
// so the swipe is a shortcut, never the only way. `touch-action: pan-y`
// lets the page scroll up and down while a sideways drag belongs to the row.
const THRESHOLD = 96
const DECIDE = 10

export default function SwipeRow({ enabled = true, done = false, onSwipe, onClick, children, className = '' }) {
  const start = useRef(null)
  const swiped = useRef(false)
  const [dx, setDx] = useState(0)
  const [dragging, setDragging] = useState(false)

  function down(e) {
    if (!enabled || e.pointerType === 'mouse') return
    start.current = { x: e.clientX, y: e.clientY, id: e.pointerId, mode: null }
  }
  function move(e) {
    const s = start.current
    if (!s || s.id !== e.pointerId) return
    const mx = e.clientX - s.x
    const my = e.clientY - s.y
    if (!s.mode) {
      if (Math.abs(mx) < DECIDE && Math.abs(my) < DECIDE) return
      s.mode = Math.abs(mx) > Math.abs(my) ? 'x' : 'y'
      if (s.mode === 'x') {
        try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* not every browser captures */ }
        setDragging(true)
      }
    }
    if (s.mode === 'x') setDx(mx)
  }
  function up() {
    const s = start.current
    start.current = null
    if (s?.mode === 'x') {
      swiped.current = true
      setTimeout(() => { swiped.current = false }, 350)
      if (Math.abs(dx) >= THRESHOLD) onSwipe?.()
    }
    setDx(0)
    setDragging(false)
  }
  function click(e) {
    // The click that ends a swipe isn't a tap on the row.
    if (swiped.current) { swiped.current = false; e.preventDefault(); return }
    onClick?.(e)
  }

  const past = Math.abs(dx) >= THRESHOLD
  const Icon = done ? RotateCcw : Check
  return (
    <div className={`relative overflow-hidden ${className}`}>
      {dragging && (
        <div
          aria-hidden="true"
          className={`absolute inset-0 flex items-center px-5 text-sm font-medium transition-colors ${
            dx > 0 ? 'justify-start' : 'justify-end'
          } ${past ? 'bg-orange-500 text-on-accent' : 'bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-500 dark:text-charcoal-400'}`}
        >
          <Icon className="w-5 h-5 mr-1.5" strokeWidth={2} />
          {done ? 'Not done' : 'Done'}
        </div>
      )}
      <div
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onClick={click}
        role={onClick ? 'button' : undefined}
        tabIndex={onClick ? 0 : undefined}
        onKeyDown={onClick ? e => {
          if (e.target !== e.currentTarget) return
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(e) }
        } : undefined}
        className={`relative bg-white dark:bg-charcoal-900 touch-pan-y focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-orange-500 ${dragging ? '' : 'transition-transform duration-200'}`}
        style={dx ? { transform: `translateX(${dx}px)` } : undefined}
      >
        {children}
      </div>
    </div>
  )
}
