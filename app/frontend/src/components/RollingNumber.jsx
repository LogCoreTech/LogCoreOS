import { useLayoutEffect, useRef, useState } from 'react'

// A whole number whose changed digits roll to the new value (300 ms). Plain
// text on first load, while nothing changes, and for reduced motion. During a
// roll the real number stays in the page (see-through), so a screen reader
// always reads the true value and the layout never depends on the animation.
const ROLL_MS = 300
const CELLS = [' ', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9']
const at = ch => `translateY(${(-CELLS.indexOf(ch) * 100) / CELLS.length}%)`
const wantsStill = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

function Digit({ from, to }) {
  const ref = useRef(null)
  const started = useRef(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!started.current) {
      started.current = true
      el.style.transform = at(from)
      el.getBoundingClientRect() // settle the start before the transition aims
    }
    el.style.transform = at(to) // a new value mid-roll just re-aims
  }, [from, to])
  return (
    <span className="block h-full overflow-hidden">
      <span ref={ref} className="roll-col block">
        {CELLS.map(c => <span key={c} className="block whitespace-pre">{c}</span>)}
      </span>
    </span>
  )
}

export default function RollingNumber({ value, className = '' }) {
  const text = String(value ?? '')
  const last = useRef(text)
  const [roll, setRoll] = useState(null) // { from } while digits move

  useLayoutEffect(() => {
    const from = last.current
    if (from === text) return undefined
    last.current = text
    if (!/^\d+$/.test(from) || !/^\d+$/.test(text) || wantsStill()) {
      setRoll(null)
      return undefined
    }
    setRoll({ from })
    const t = setTimeout(() => setRoll(null), ROLL_MS + 40)
    return () => clearTimeout(t)
  }, [text])

  if (!roll) return <span className={`tabular-nums ${className}`}>{text}</span>
  const from = roll.from.padStart(text.length, ' ').slice(-text.length)
  return (
    <span className={`relative inline-block tabular-nums ${className}`}>
      <span className="opacity-0">{text}</span>
      <span aria-hidden="true" className="absolute inset-0 flex justify-end">
        {/* keyed by place (ones, tens, ...), so a digit keeps its column */}
        {[...text].map((ch, i) => <Digit key={text.length - i} from={from[i]} to={ch} />)}
      </span>
    </span>
  )
}
