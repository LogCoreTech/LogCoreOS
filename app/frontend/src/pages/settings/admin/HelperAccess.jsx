// What a Guest (helper) may see: the sections you switch on, and whose Health for the Health section.
// Presentational: the parent page decides when it saves (live on a user's page, on Create in the new-user form).
export default function HelperAccess({ name, registry, members, sections, healthMembers, onSection, onMember }) {
  return (
    <ul className="space-y-2" data-testid="helper-access">
      {registry.map(s => (
        <li key={s.id}>
          <label className={`flex gap-3 items-start ${s.built ? '' : 'opacity-50'}`}>
            <input type="checkbox" className="mt-1 w-5 h-5" disabled={!s.built} checked={sections.includes(s.id)} onChange={() => onSection(s.id)} />
            <span className="text-sm"><b>{s.title}</b>{!s.built && ' (coming soon)'}<br /><span className="text-charcoal-500">{s.covers} {s.can_do}</span></span>
          </label>
          {s.id === 'health' && sections.includes('health') && (
            <fieldset className="ml-8 mt-2 space-y-1" data-testid="health-picker">
              <legend className="text-xs text-charcoal-500">Whose health can {name || 'they'} see and add to? Tick one or more.</legend>
              {(members || []).map(m => {
                const on = healthMembers.includes(m.id)
                const waits = on && m.kind === 'adult' && !m.consent
                return (
                  <label key={m.id} className="flex gap-3 items-start min-h-[44px]">
                    <input type="checkbox" className="mt-1 w-5 h-5" checked={on} onChange={() => onMember(m.id)} />
                    <span className="text-sm"><b>{m.name}</b>
                      {m.kind === 'adult' && <span className="text-charcoal-500"> · private until {m.name} allows it</span>}
                      {waits && <><br /><span className="text-orange-600 font-semibold">Waits for {m.name} to allow</span></>}
                      {on && m.kind === 'adult' && m.consent && <><br /><span className="text-green-700 font-semibold">{m.name} allowed it</span></>}
                    </span>
                  </label>
                )
              })}
            </fieldset>
          )}
        </li>
      ))}
    </ul>
  )
}
