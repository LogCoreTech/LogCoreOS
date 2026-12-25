import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'
import BabyProfile from './BabyProfile'
import BabyForm from './BabyForm'
import BabyHealth from './BabyHealth'

// Baby card on Today: built to read at 3 AM (big text, one tap per log).
// Shared by the whole family; every entry records who logged it.

const DIAPER = { wet: 'Wet', dirty: 'Dirty', both: 'Wet + dirty' }

function Stat({ label, children }) {
  return (
    <div className="rounded-xl bg-charcoal-100 dark:bg-charcoal-800 px-2.5 py-2">
      <div className="text-[11px] tracking-widest uppercase text-charcoal-500">{label}</div>
      <div className="text-xl font-bold leading-tight">{children}</div>
    </div>
  )
}

const BTN = 'rounded-xl font-bold text-base py-3 active:scale-[0.97] disabled:opacity-50'

export default function BabyCard() {
  const [s, setS] = useState(null)
  const [recent, setRecent] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [showLog, setShowLog] = useState(false)
  const [panel, setPanel] = useState('') // '', 'form', 'profile'
  const [editing, setEditing] = useState(null)

  const load = useCallback(async () => {
    try {
      const [card, list] = await Promise.all([daily.baby(), daily.babyEntries(8)])
      setS(card); setRecent(list.entries); setError('')
    } catch (e) { setError(e.message || 'Could not load the baby log') }
  }, [])
  useEffect(() => { load(); const t = setInterval(load, 60000); return () => clearInterval(t) }, [load])

  const log = fn => async () => {
    setBusy(true)
    try { await fn(); await load() } catch (e) { setError(e.message || 'Could not save') } finally { setBusy(false) }
  }
  const add = body => log(() => daily.babyAdd(body))

  if (!s) return <section className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 p-4 mb-3 text-charcoal-500">{error || 'Loading baby log…'}</section>

  const lf = s.last_feed, ld = s.last_diaper, nf = s.next_feed
  return (
    <section data-testid="baby-card" className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900 p-3 mb-3">
      <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">Baby</h2>
      {error && <p className="text-sm text-red-500 mb-2">{error}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Stat label="Last feed">
          {lf ? <>{lf.ago} ago<div className="text-sm font-semibold text-orange-500">{lf.side === 'bottle' ? `Bottle${lf.oz ? ` ${lf.oz} oz` : ''}` : `${lf.side === 'L' ? 'Left' : 'Right'}${lf.minutes ? ` · ${lf.minutes} min` : ''}`}</div></> : '—'}
        </Stat>
        <Stat label="Next feed around">
          {nf ? <>{nf.local_time}<div className={`text-sm font-semibold ${nf.overdue ? 'text-red-400' : 'text-charcoal-500'}`}>{nf.overdue ? 'due now' : `in ${nf.in_minutes} min`}{lf?.next_side ? ` · ${lf.next_side === 'L' ? 'Left' : 'Right'} next` : ''}</div></> : <span className="text-charcoal-500 text-base">after 2 feeds</span>}
        </Stat>
        <Stat label="Last diaper">
          {ld ? <>{ld.ago} ago<div className="text-sm font-semibold text-orange-500">{DIAPER[ld.diaper]}</div></> : '—'}
        </Stat>
        <Stat label={s.sleeping ? 'Asleep now' : 'Sleep today'}>
          {s.sleeping ? <>{s.sleeping.minutes} min<div className="text-sm font-semibold text-orange-500">{s.sleep_today} today</div></> : s.sleep_today}
        </Stat>
      </div>

      <p className="mt-2 text-sm" data-testid="baby-counts">
        Wet <b>{s.wet_today}</b> · Dirty <b>{s.dirty_today}</b> · Feeds <b>{s.feeds_today}</b>
        {s.pumps_today > 0 && <> · Pumped <b>{s.pumped_oz_today} oz</b></>}
        {s.tummy_today_minutes > 0 && <> · Tummy <b>{s.tummy_today_minutes} min</b></>}
      </p>

      <div className="grid grid-cols-3 gap-2 mt-3">
        <button type="button" disabled={busy} onClick={add({ kind: 'feed', side: 'L' })} className={`${BTN} bg-orange-500 text-on-accent`}>Feed L</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'feed', side: 'R' })} className={`${BTN} bg-orange-500 text-on-accent`}>Feed R</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'feed', side: 'bottle' })} className={`${BTN} bg-orange-500 text-on-accent`}>Bottle</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'wet' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Wet</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'diaper', diaper: 'dirty' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Dirty</button>
        <button type="button" disabled={busy} onClick={log(daily.babySleep)} className={`${BTN} ${s.sleeping ? 'bg-green-700 text-white' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{s.sleeping ? 'Wake' : 'Sleep'}</button>
      </div>

      <div className="grid grid-cols-2 gap-2 mt-2">
        <button type="button" disabled={busy} onClick={add({ kind: 'pump', side: 'both' })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Pump</button>
        <button type="button" disabled={busy} onClick={add({ kind: 'tummy', minutes: 5 })} className={`${BTN} bg-charcoal-200 dark:bg-charcoal-700`}>Tummy 5 min</button>
      </div>
      <div className="grid grid-cols-2 gap-2 mt-2">
        <button type="button" onClick={() => { setEditing(null); setPanel(panel === 'form' ? '' : 'form') }} className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2.5 text-sm font-semibold">Log with details</button>
        <button type="button" onClick={() => setPanel(panel === 'profile' ? '' : 'profile')} className="rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2.5 text-sm font-semibold">Baby profile</button>
      </div>
      <button type="button" onClick={() => setPanel(panel === 'health' ? '' : 'health')} className="mt-2 w-full rounded-xl border border-charcoal-300 dark:border-charcoal-700 py-2.5 text-sm font-semibold">Health · growth · visits · firsts</button>
      {panel === 'health' && <BabyHealth />}
      {panel === 'form' && <BabyForm entry={editing} onDone={() => { setPanel(''); setEditing(null); load() }} />}
      {panel === 'profile' && <BabyProfile />}

      <button type="button" onClick={() => setShowLog(v => !v)} className="mt-3 text-sm text-charcoal-500 underline">
        {showLog ? 'Hide recent' : 'Recent entries'}
      </button>
      {showLog && (
        <ul className="mt-2 text-sm divide-y divide-charcoal-200 dark:divide-charcoal-800">
          {recent.length === 0 && <li className="py-2 text-charcoal-500">Nothing logged yet.</li>}
          {recent.map(e => (
            <li key={e.id} className="py-1.5 flex items-center gap-2">
              <span className="flex-1 min-w-0">
                <b>{e.local_time.split(' ').slice(1).join(' ')}</b>{' '}
                {e.kind === 'pump' && `Pump ${e.side === 'both' ? 'both' : e.side}${e.oz ? ` ${e.oz} oz` : ''}`}
                {e.kind === 'tummy' && `Tummy time ${e.minutes} min`}
                {e.kind === 'feed' && (e.side === 'bottle' ? `Bottle${e.oz ? ` ${e.oz} oz` : ''}${e.milk ? ` ${e.milk}` : ''}` : `Feed ${e.side}${e.minutes ? ` ${e.minutes} min` : ''}`)}
                {e.kind === 'diaper' && `Diaper ${e.diaper}${e.note ? ` (${e.note})` : ''}`}
                {e.kind === 'sleep' && (e.end_at ? 'Slept' : 'Sleeping')}
                {e.kind === 'note' && e.note}
                <span className="text-charcoal-500"> · {e.by}</span>
              </span>
              <button type="button" aria-label="Edit this entry" className="text-charcoal-500 px-2" onClick={() => { setEditing(e); setPanel('form') }}>✎</button>
              <button type="button" aria-label="Hide this entry" className="text-charcoal-500 px-2" onClick={log(() => daily.babyHide(e.id))}>✕</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
