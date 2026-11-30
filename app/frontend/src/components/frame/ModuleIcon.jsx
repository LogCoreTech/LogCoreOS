import { iconFor } from './icons'

// A module's line icon, or its manifest emoji when the frame has none for it.
export default function ModuleIcon({ id, emoji, className = 'w-5 h-5', strokeWidth = 1.75 }) {
  const Icon = iconFor(id)
  if (Icon) return <Icon className={className} strokeWidth={strokeWidth} aria-hidden="true" />
  return <span className="text-base leading-none w-5 text-center" aria-hidden="true">{emoji || '•'}</span>
}
