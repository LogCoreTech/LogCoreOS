import { useCallback, useEffect, useState } from 'react'
import { helpers as api } from '../../../lib/api'
import SettingsPageHeader from '../../../components/settings/SettingsPageHeader'

// Parents: invite a helper, choose what they can see, switch them off. Everything a helper logged is kept.
export default function Helpers() {
  const [data, setData] = useState({ helpers: [], sections: [] })
  const [name, setName] = useState('')
  const [link, setLink] = useState(null) // { name, url }
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)

  const load = useCallback(() => api.list().then(setData).catch(e => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  const run = async fn => { setError(''); try { await fn(); await load() } catch (e) { setError(e.message || 'Failed') } }
  const url = p => `${window.location.origin}${p}`

  const toggle = (h, id) => run(() => api.setSections(h.id, h.sections.includes(id) ? h.sections.filter(x => x !== id) : [...h.sections, id]))

  return (
    <div className="max-w-lg mx-auto space-y-4">
      <SettingsPageHeader title="Helpers" backTo="/settings/admin" backLabel="Admin Settings" />
      <p className="text-sm text-charcoal-500">A helper only sees the sections you switch on. They get a link, set their own password, and everything they log shows who added it.</p>

      <form className="card p-3 flex gap-2" onSubmit={e => { e.preventDefault(); if (!name.trim()) return
        run(async () => { const r = await api.create(name.trim()); setLink({ name: name.trim(), url: url(r.invite_path) }); setName('') }) }}>
        <input value={name} onChange={e => setName(e.target.value)} placeholder="Helper's name" className="flex-1 min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-3 py-3" />
        <button className="btn-primary min-h-[48px] px-4">Invite</button>
      </form>
      {error && <p className="text-sm text-red-600">{error}</p>}

      {link && (
        <div className="card p-3 space-y-2 border-orange-500">
          <p className="text-sm font-bold">Invite link for {link.name}</p>
          <p className="text-xs break-all select-all">{link.url}</p>
          <button className="btn-primary min-h-[44px] w-full" onClick={() => { navigator.clipboard?.writeText(link.url); setCopied(true) }}>{copied ? 'Copied ✓' : 'Copy link'}</button>
          <p className="text-xs text-charcoal-500">Send it only to {link.name}. It works once; after they set a password it's dead.</p>
        </div>
      )}

      {data.helpers.length === 0 && <p className="text-sm text-charcoal-400">No helpers yet.</p>}
      {data.helpers.map(h => (
        <div key={h.id} className="card p-3 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="font-bold truncate">{h.name}</p>
              <p className="text-xs text-charcoal-500">{!h.active ? 'Switched off' : h.invite_pending ? 'Invite not used yet' : 'Active'}</p>
            </div>
            <button className="rounded-xl border px-3 min-h-[44px] text-sm" onClick={() => run(() => api.setActive(h.id, !h.active))}>{h.active ? 'Switch off' : 'Switch on'}</button>
          </div>
          <ul className="space-y-2">
            {data.sections.map(s => (
              <li key={s.id}>
                <label className={`flex gap-3 items-start ${s.built ? '' : 'opacity-50'}`}>
                  <input type="checkbox" className="mt-1 w-5 h-5" disabled={!s.built} checked={h.sections.includes(s.id)} onChange={() => toggle(h, s.id)} />
                  <span className="text-sm"><b>{s.title}</b>{!s.built && ' (coming soon)'}<br /><span className="text-charcoal-500">{s.covers} {s.can_do}</span></span>
                </label>
                {s.id === 'health' && h.sections.includes('health') && (
                  <fieldset className="ml-8 mt-2 space-y-1" data-testid="health-picker">
                    <legend className="text-xs text-charcoal-500">Whose health can {h.name} see and add to? Tick one or more.</legend>
                    {(data.members || []).map(m => {
                      const on = (h.health_members || []).includes(m.id)
                      const waits = on && m.kind === 'adult' && !m.consent
                      return (
                        <label key={m.id} className="flex gap-3 items-start min-h-[44px]">
                          <input type="checkbox" className="mt-1 w-5 h-5" checked={on}
                            onChange={() => run(() => api.setHealthMembers(h.id, on ? h.health_members.filter(x => x !== m.id) : [...(h.health_members || []), m.id]))} />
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
          <button className="text-sm underline text-charcoal-500 min-h-[44px]" onClick={() => run(async () => { const r = await api.newInvite(h.id); setCopied(false); setLink({ name: h.name, url: url(r.invite_path) }) })}>New invite link</button>
        </div>
      ))}
    </div>
  )
}
