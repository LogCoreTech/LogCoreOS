import { NavLink } from 'react-router-dom'

// The sections of the current area as underlined tabs above the page (Plan:
// Tasks · Calendar · Goals). Only when the area has more than one section.
// They wrap onto a second line; they never scroll sideways.
export default function AreaTabs({ area }) {
  if (!area || area.sections.length < 2) return null
  return (
    <nav className="tabs mb-5 shrink-0" aria-label={`${area.label} sections`}>
      {area.sections.map(s => (
        <NavLink
          key={s.id}
          to={s.to}
          end={s.to === '/'}
          className={({ isActive }) => `tab ${isActive ? 'tab-on' : ''}`}
        >
          {s.sectionLabel}
        </NavLink>
      ))}
    </nav>
  )
}
