import { useNavigate } from 'react-router-dom'
import { QUICK_CREATE_ACTIONS, ALL_MODULES } from '../../lib/constants'
import Sheet, { SheetRow } from './Sheet'
import ModuleIcon from './ModuleIcon'

// "+ New": one place to start anything (the Portal's New menu). Each item opens
// its page with ?create=1, the deep link those pages already answer; Journal
// has no form, so it opens today's entry.
export default function NewMenu({ open, onClose, canUse }) {
  const navigate = useNavigate()
  const go = to => { onClose(); navigate(to) }
  const byId = new Map(ALL_MODULES.map(m => [m.id, m]))
  const items = QUICK_CREATE_ACTIONS
    .filter(a => byId.has(a.module) && canUse(a.module))
    .map(a => ({ ...a, to: `${byId.get(a.module).to}?create=1` }))
  if (byId.has('journal') && canUse('journal')) {
    items.push({ module: 'journal', label: "Today's journal entry", to: byId.get('journal').to })
  }

  return (
    <Sheet open={open} onClose={onClose} title="New" anchor="right">
      <p className="section-label px-5 pt-3 pb-1.5">New</p>
      <div className="px-2 pb-2">
        {items.map(item => (
          <SheetRow
            key={item.module}
            icon={<ModuleIcon id={item.module} emoji={byId.get(item.module)?.icon} />}
            label={item.label}
            onClick={() => go(item.to)}
          />
        ))}
        {items.length === 0 && <p className="px-3 py-2 text-sm text-charcoal-500">Nothing to add here.</p>}
      </div>
    </Sheet>
  )
}
