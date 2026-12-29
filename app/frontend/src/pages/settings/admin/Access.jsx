import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { helpers as api } from '../../../lib/api'
import SettingsPageHeader from '../../../components/settings/SettingsPageHeader'

// One page for sharing: everyone who has access, what each can reach (switch on or off here), one red
// "Stop all access" per person, and the last 7 days of who added what. The per-person view on each user's
// own page (Users & Roles) stays: that is where you add more for one person and see their health picks.
const when = iso => new Date(iso).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })

export default function Access() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [asking, setAsking] = useState('')
  const load = useCallback(() => api.overview().then(setData).catch(e => setError(e.message || 'Could not load')), [])
  useEffect(() => { load() }, [load])
  const run = async fn => { setError(''); try { await fn(); await load() } catch (e) { setError(e.message || 'Failed') } }
  const toggle = (list, id) => (list.includes(id) ? list.filter(x => x !== id) : [...list, id])
  if (!data) return <div className="max-w-lg mx-auto text-charcoal-500">{error || 'Loading…'}</div>
  const built = data.sections.filter(s => s.built)
  return (
    <div className="max-w-lg mx-auto space-y-4" data-testid="access-page">
      <SettingsPageHeader title="Sharing & access" backTo="/settings/admin" backLabel="Admin Settings" />
      {error && <p className="text-sm text-red-600">{error}</p>}
      {data.helpers.length === 0 && <p className="card p-4 text-sm text-charcoal-500">No helpers yet. Make one under Users &amp; Roles.</p>}
      {data.helpers.map(h => (
        <section key={h.id} className="card p-4 space-y-2" data-testid={`access-${h.name}`}>
          <h2 className="text-xs tracking-widest uppercase text-charcoal-500">{h.name} · helper{!h.active && ' · switched off'}</h2>
          <ul className="divide-y divide-charcoal-200 dark:divide-charcoal-800">
            {built.map(s => {
              const on = h.sections.includes(s.id)
              return (
                <li key={s.id} className="flex items-center justify-between gap-3 min-h-[48px]">
                  <span className="text-base">{s.title}</span>
                  <button type="button" role="switch" aria-checked={on} aria-label={`${s.title} for ${h.name}`} disabled={!h.active}
                    onClick={() => run(() => api.setSections(h.id, toggle(h.sections, s.id)))}
                    className={`relative w-12 h-7 rounded-full shrink-0 transition-colors disabled:opacity-40 ${on ? 'bg-orange-600' : 'bg-charcoal-300 dark:bg-charcoal-700'}`}>
                    <span className={`absolute top-0.5 w-6 h-6 rounded-full bg-white transition-all ${on ? 'left-[22px]' : 'left-0.5'}`} />
                  </button>
                </li>
              )
            })}
          </ul>
          {h.sections.includes('health') && <p className="text-sm text-charcoal-500">Health: {(h.health_members || []).length ? (h.health_members || []).join(', ') : 'nobody picked yet'}</p>}
          {h.active ? (
            asking === h.id ? (
              <div className="rounded-xl border-2 border-red-600 p-3 space-y-2">
                <p className="text-sm">Stop all access for {h.name}? Their sign-in is refused and any invite link is cancelled. Everything {h.name} logged stays, marked with the name.</p>
                <div className="flex gap-2">
                  <button type="button" className="flex-1 min-h-[48px] rounded-xl bg-red-600 text-white font-bold" onClick={() => run(async () => { await api.stopAll(h.id); setAsking('') })}>Yes, stop all access</button>
                  <button type="button" className="min-h-[48px] px-4 rounded-xl border" onClick={() => setAsking('')}>Cancel</button>
                </div>
              </div>
            ) : (
              <button type="button" onClick={() => setAsking(h.id)} className="w-full min-h-[48px] rounded-xl border-2 border-red-600 text-red-700 dark:text-red-400 font-bold">Stop all access now</button>
            )
          ) : (
            <button type="button" onClick={() => run(() => api.setActive(h.id, true))} className="w-full min-h-[48px] rounded-xl border font-semibold">Switch access back on</button>
          )}
          <p className="text-xs text-charcoal-500">Add more for {h.name}, health picks and the invite link: <Link className="underline" to={`/settings/admin/users/${h.id}`}>{h.name}&apos;s own page</Link>.</p>
        </section>
      ))}
      <section className="card p-4" data-testid="access-activity">
        <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">Activity · last 7 days</h2>
        {data.activity.length === 0 && <p className="text-sm text-charcoal-500">Nothing yet.</p>}
        <ul className="divide-y divide-charcoal-200 dark:divide-charcoal-800">
          {data.activity.map((a, i) => (
            <li key={i} className="py-2 flex items-start justify-between gap-3 text-sm">
              <span><b>{a.who}</b> {a.text}</span><span className="text-charcoal-500 shrink-0">{when(a.at)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
