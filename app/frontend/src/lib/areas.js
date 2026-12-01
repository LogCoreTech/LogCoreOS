// The app's areas (UI overhaul, 2026-11-30: the Portal's layout). An area is
// a bottom-bar tab on phones and a sidebar row on wider screens; its sections
// are the modules inside it, shown as tabs above the page when there are more
// than one. Owner's pick: Today · Plan · Notes · Chat · Family · Money (six,
// the Portal's maximum, no More tab). Everything else is "Other": the avatar
// menu on phones, the sidebar's foot on wider screens.
//
// A module manifest may name an area (`area: 'plan'`) to join it; a module
// that names none lands in Other. Sections a person can't use (switched off for
// them, or not installed) drop out, and so does an area left with none.

import { ALL_MODULES } from './constants'
import { isPackageModule } from './moduleRegistry'

export const AREAS = [
  { id: 'today',  label: 'Today',  sections: ['today'] },
  { id: 'plan',   label: 'Plan',   sections: ['tasks', 'calendar', 'goals'] },
  { id: 'notes',  label: 'Notes',  sections: ['notes', 'journal'] },
  { id: 'chat',   label: 'Chat',   sections: ['chat'] },
  { id: 'family', label: 'Family', sections: ['family', 'contacts', 'homes'] }, // Homes here for now (owner, 2026-11-30)
  { id: 'money',  label: 'Money',  sections: ['finance'] },
]

// Names a module goes by inside its area (the module's own label elsewhere).
const SECTION_LABELS = { contacts: 'People', chat: 'AI Chat' }

export function canUseModule(moduleId, user, activeModuleIds) {
  if (user?.disabledModules?.includes(moduleId)) return false
  if (isPackageModule(moduleId) && !(activeModuleIds || []).includes(moduleId)) return false
  return true
}

/**
 * The person's own layout: { areas: [{id, label, sections: [module...]}], other: [module...] }.
 * Each section is the module entry from ALL_MODULES plus `sectionLabel`.
 */
export function workspace(user, activeModuleIds) {
  const usable = ALL_MODULES.filter(m => m.to && m.nav !== false && canUseModule(m.id, user, activeModuleIds))
  const byId = new Map(usable.map(m => [m.id, m]))
  const placed = new Set()
  const areas = AREAS.map(area => {
    const ids = [
      ...area.sections,
      ...usable.filter(m => m.area === area.id && !area.sections.includes(m.id)).map(m => m.id),
    ]
    const sections = ids
      .map(id => byId.get(id))
      .filter(Boolean)
      .map(m => ({ ...m, sectionLabel: SECTION_LABELS[m.id] || m.label }))
    sections.forEach(s => placed.add(s.id))
    return { ...area, sections, to: sections[0]?.to }
  }).filter(area => area.sections.length > 0)
  const other = usable.filter(m => !placed.has(m.id))
  return { areas, other }
}

function matches(path, to) {
  if (to === '/') return path === '/'
  return path === to || path.startsWith(`${to}/`)
}

/** The area (and section) the current path belongs to, if any. */
export function areaForPath(areas, path) {
  for (const area of areas) {
    const section = area.sections.find(s => matches(path, s.to))
    if (section) return { area, section }
  }
  return { area: null, section: null }
}
