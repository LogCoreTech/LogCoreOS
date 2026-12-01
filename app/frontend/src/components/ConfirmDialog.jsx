import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import useEscapeToClose from '../lib/useEscapeToClose'
import useFocusTrap from '../lib/useFocusTrap'
import useScrollLock from '../lib/useScrollLock'

// Shared confirmation dialog (item #7 of the 2026-09-04 UX Polish Batch) —
// replaces the app's 34 raw confirm()/window.confirm() call sites with one
// styled, accessible component. Modeled on GlobalSearch.jsx's own
// .modal-overlay/.modal-card shape (mobile-safe bottom-sheet, dark-mode
// themed).
//
// Two variants: plain Yes/No/Cancel (default, everything except account
// deletion), and a stricter "type X to confirm" variant (requireTypedText)
// used ONLY for account deletion — the confirm button stays disabled until
// the typed value matches exactly.
//
// Parent conditionally mounts this (`{confirmOpen && <ConfirmDialog .../>}`),
// matching every other modal in this codebase — there's no internal `open`
// prop to manage.
//
// Real bug reported 2026-09-05: this is overwhelmingly opened from WITHIN an
// already-open edit modal (a Delete button, or #9's "Discard changes?"
// prompt), and every one of those outer modals is `.modal-card`, which
// applied `.card`'s `backdrop-blur-sm` (gone since the 2026-11-30 overhaul;
// the portal stays, since any filtered or transformed ancestor does the
// same) — `backdrop-filter` on an ancestor creates a new containing block for `position: fixed` descendants (the
// same documented nested-modal-clipping bug class as assetDisplay.jsx's
// ImageLightbox and GoalModal's own Portal), so this dialog's own "fixed"
// overlay was resolving against the OUTER modal's scrolled box instead of
// the true viewport — it visually rode along as the outer modal's own
// content scrolled, instead of staying centered on screen. Fixed at the
// source, once, here — every current and future call site (nested or not)
// is automatically correct, rather than patching each of the ~40 call
// sites individually. createPortal(..., document.body) escapes the DOM
// tree (and every ancestor's CSS) entirely; useScrollLock stops the
// background from scrolling underneath while this is open.
export default function ConfirmDialog({
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  danger = false,
  requireTypedText = null, // e.g. "DELETE" — null means the plain variant
  onConfirm,
  onCancel,
}) {
  const [typedValue, setTypedValue] = useState('')
  const confirmBtnRef = useRef(null)
  const inputRef = useRef(null)
  const cardRef = useRef(null)

  useEscapeToClose(onCancel)
  useFocusTrap(cardRef)
  useScrollLock()

  useEffect(() => {
    if (requireTypedText) inputRef.current?.focus()
    else confirmBtnRef.current?.focus()
  }, [requireTypedText])

  const typedMatches = !requireTypedText || typedValue === requireTypedText
  const titleId = 'confirm-dialog-title'

  return createPortal(
    <div className="modal-overlay" onClick={onCancel}>
      <div
        ref={cardRef}
        className="modal-card max-w-sm px-5 pt-3 md:pt-5"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={e => e.stopPropagation()}
      >
        <h2 id={titleId} className="font-display text-lg font-semibold mb-2">
          {title}
        </h2>
        {message && (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mb-4 whitespace-pre-line">{message}</p>
        )}

        {requireTypedText && (
          <div className="mb-4">
            <label className="block text-sm font-medium mb-1">
              Type <span className="font-mono font-semibold">{requireTypedText}</span> to confirm
            </label>
            <input
              ref={inputRef}
              className="input w-full"
              value={typedValue}
              onChange={e => setTypedValue(e.target.value)}
              autoComplete="off"
              autoCapitalize="off"
              spellCheck={false}
            />
          </div>
        )}

        <div className="flex justify-end gap-2 flex-wrap">
          <button
            onClick={onCancel}
            className="btn-ghost min-h-[44px]"
          >
            {cancelLabel}
          </button>
          <button
            ref={confirmBtnRef}
            onClick={onConfirm}
            disabled={!typedMatches}
            className={`min-h-[44px] disabled:opacity-40 ${
              danger
                ? 'inline-flex items-center justify-center gap-1.5 bg-red-600 hover:bg-red-700 text-white text-sm font-medium px-4 py-2 rounded-[calc(var(--card-radius)*0.75)] transition-colors disabled:cursor-not-allowed'
                : 'btn-primary'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body
  )
}
