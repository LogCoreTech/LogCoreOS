import { useCallback, useState } from 'react'

// A ticked row stays where it is this long, so the check is seen and a second
// tap can undo it. The save itself goes out at the tap, never after the wait.
export const TICK_HOLD_MS = 600

// `held` maps a row's id to whatever the page needs to keep it in place (its
// group, or just true). `hold(id, value)` resolves once the row may leave.
export default function useTickHold() {
  const [held, setHeld] = useState(() => new Map())
  const hold = useCallback((id, value = true) => {
    setHeld(m => new Map(m).set(id, value))
    return new Promise(resolve => {
      setTimeout(() => {
        setHeld(m => { const n = new Map(m); n.delete(id); return n })
        resolve()
      }, TICK_HOLD_MS)
    })
  }, [])
  return { held, hold }
}
