import { Link } from 'react-router-dom'
import { CircleHelp } from 'lucide-react'

// Small ⓘ affordance placed next to a page title. Deep-links to that module's
// section in the Help guide (Help.jsx scrolls to the matching #id).
//
// w-11 h-11 (44×44px) real touch-target box, same fix and reasoning as
// TrashLink.jsx (its identical w-6 h-6 gap was fixed alongside this one).
export default function HelpButton({ section, className = '' }) {
  return (
    <Link
      to={`/help#${section}`}
      title="How to use this"
      aria-label="How to use this"
      className={`btn-icon w-11 h-11 ${className}`}
    >
      <CircleHelp className="w-4 h-4" strokeWidth={1.75} />
    </Link>
  )
}
