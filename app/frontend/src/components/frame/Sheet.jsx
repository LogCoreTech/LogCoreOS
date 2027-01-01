import { useRef } from 'react'
import { createPortal } from 'react-dom'
import useEscapeToClose from '../../lib/useEscapeToClose'
import useFocusTrap from '../../lib/useFocusTrap'
import useScrollLock from '../../lib/useScrollLock'

// The frame's menus (avatar, + New, the pages drawer). Phones: a bottom sheet
// with a grab handle. Wider screens: `anchor="right"` drops a card under the
// top bar's right side; `anchor="left"` slides a drawer in from the left.
// Rendered in a portal so no overflow:hidden ancestor can clip it (iOS).
export default function Sheet({ open, onClose, title, anchor = 'right', children }) {
  const cardRef = useRef(null)
  useEscapeToClose(() => { if (open) onClose() })
  useFocusTrap(cardRef, open)
  useScrollLock(open)
  if (!open) return null

  const wide = anchor === 'left'
    ? 'min-[900px]:top-0 min-[900px]:bottom-0 min-[900px]:left-0 min-[900px]:right-auto min-[900px]:w-[320px] min-[900px]:max-h-none min-[900px]:rounded-none min-[900px]:border-r min-[900px]:border-t-0 min-[900px]:pt-[max(1rem,env(safe-area-inset-top))]'
    : 'min-[900px]:top-14 min-[900px]:right-4 min-[900px]:left-auto min-[900px]:bottom-auto min-[900px]:w-[340px] min-[900px]:max-h-[calc(100dvh-5rem)] min-[900px]:rounded-xl min-[900px]:border'

  return createPortal(
    <div className="fixed inset-0 z-50" role="presentation">
      <div className="absolute inset-0 bg-black/40 min-[900px]:bg-black/20" onClick={onClose} />
      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`absolute bottom-0 left-0 right-0 max-h-[85dvh] overflow-y-auto overscroll-contain bg-white dark:bg-charcoal-950 border-t border-charcoal-200 dark:border-charcoal-800 rounded-t-3xl shadow-xl pb-[max(1rem,env(safe-area-inset-bottom))] min-[900px]:pb-2 ${wide}`}
      >
        <div className="mx-auto mt-2.5 mb-1 h-1.5 w-10 rounded-full bg-charcoal-300 dark:bg-charcoal-700 min-[900px]:hidden" aria-hidden="true" />
        {children}
      </div>
    </div>,
    document.body,
  )
}

/** A menu row: icon + label (+ optional count / trailing), 44 px tall on phones. */
export function SheetRow({ icon, label, onClick, active, danger, trailing, hint, wrapHint }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`w-full flex items-center gap-3.5 rounded-lg px-3 min-h-11 min-[900px]:min-h-9 text-[15px] min-[900px]:text-sm text-left transition-colors ${wrapHint ? 'py-1.5 ' : ''}${
        danger
          ? 'text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/40'
          : active
            ? 'bg-charcoal-100 dark:bg-charcoal-800/80 font-semibold text-fg'
            : 'text-charcoal-700 dark:text-charcoal-200 hover:bg-charcoal-100 dark:hover:bg-charcoal-900'
      }`}
    >
      <span className="shrink-0 text-charcoal-500 dark:text-charcoal-400">{icon}</span>
      <span className="flex-1 min-w-0 truncate">
        {label}
        {hint && <span className={`block text-xs font-normal text-charcoal-500 dark:text-charcoal-400 ${wrapHint ? 'whitespace-normal' : 'truncate'}`}>{hint}</span>}
      </span>
      {trailing}
    </button>
  )
}
