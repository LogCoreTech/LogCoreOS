import { useState } from 'react'
import { daily } from './api'
import { saveEntry } from './babyQueue'
import { shownAmount, amountBody } from './feedUnit'
import { FeedNotes } from './feedNotes'

// Log (or fix) one baby entry with details. Big inputs: made for 3 AM.
const KINDS = [['feed', 'Feed'], ['pump', 'Pump'], ['diaper', 'Diaper'], ['sleep', 'Sleep'], ['tummy', 'Tummy time']]
const IN = 'w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 text-base'

function toLocalInput(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const p = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}

export default function BabyForm({ entry, onDone, unit = 'oz' }) {
  const [f, setF] = useState(() => ({
    kind: entry?.kind || 'feed', side: entry?.side || 'breast', minutes: entry?.minutes ?? '', oz: entry?.oz != null ? shownAmount(entry, unit) : '',
    milk: entry?.milk || '', diaper: entry?.diaper || 'wet', note: entry?.note || '', tags: entry?.tags || [],
    at: toLocalInput(entry?.at), end_at: toLocalInput(entry?.end_at),
  }))
  const [err, setErr] = useState('')
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))
  const num = v => (v === '' ? undefined : Number(v))

  const save = async () => {
    const body = { kind: f.kind, note: f.note }
    if (f.at) body.at = f.at
    if (f.kind === 'feed' || f.kind === 'pump') { body.side = f.side; if (num(f.oz) !== undefined && String(f.oz) !== String(entry?.oz != null ? shownAmount(entry, unit) : '')) Object.assign(body, amountBody(num(f.oz), unit)); const endMoved = f.kind === 'feed' && entry?.end_at && f.end_at && f.end_at !== toLocalInput(entry.end_at)
      if (!(endMoved && String(f.minutes) === String(entry?.minutes ?? ''))) body.minutes = num(f.minutes)  // a moved end time sets the minutes itself
      if (f.kind === 'feed') { body.tags = f.tags; if (endMoved) body.end_at = f.end_at } }
    if (f.kind === 'feed' && f.side === 'bottle' && f.milk) body.milk = f.milk
    if (f.kind === 'tummy') body.minutes = num(f.minutes)
    if (f.kind === 'diaper') body.diaper = f.diaper
    if (f.kind === 'sleep' && f.end_at) body.end_at = f.end_at
    try {
      let r = 'saved'
      if (entry) { const { kind, ...rest } = body; await daily.babyEdit(entry.id, rest) } else r = await saveEntry(body)
      onDone(r)
    } catch (e) { setErr(e.message || 'Could not save') }
  }
  const sides = f.kind === 'pump' ? ['L', 'R', 'both'] : ['breast', 'bottle']  // old L / R feeds show as Breast

  return (
    <div data-testid="baby-form" className="mt-3 rounded-xl border border-charcoal-200 dark:border-charcoal-800 p-3 space-y-3">
      <div className="text-xs tracking-widest uppercase text-charcoal-500">{entry ? 'Edit entry' : 'Log with details'}</div>
      {!entry && (
        <div className="flex flex-wrap gap-2">
          {KINDS.map(([k, l]) => (
            <button key={k} type="button" onClick={() => setF(x => ({ ...x, kind: k, side: k === 'pump' ? 'both' : 'breast' }))} className={`rounded-xl px-3 min-h-[44px] text-sm font-semibold ${f.kind === k ? 'bg-orange-500 text-on-accent' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{l}</button>
          ))}
        </div>
      )}
      {(f.kind === 'feed' || f.kind === 'pump') && (
        <div className="flex gap-2">
          {sides.map(x => (
            <button key={x} type="button" onClick={() => set('side', x)} className={`flex-1 rounded-xl min-h-[44px] py-2.5 font-bold ${(f.kind === 'feed' && (f.side === 'L' || f.side === 'R') ? 'breast' : f.side) === x ? 'bg-orange-500 text-on-accent' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{x === 'bottle' ? 'Bottle' : x === 'breast' ? 'Breast' : x === 'both' ? 'Both' : x}</button>
          ))}
        </div>
      )}
      {f.kind === 'feed' && f.side === 'bottle' && (
        <div className="flex gap-2">
          {['breastmilk', 'formula'].map(m => (
            <button key={m} type="button" onClick={() => set('milk', f.milk === m ? '' : m)} className={`flex-1 rounded-xl py-2.5 font-semibold capitalize ${f.milk === m ? 'bg-orange-500 text-on-accent' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{m}</button>
          ))}
        </div>
      )}
      {f.kind === 'diaper' && (
        <div className="flex gap-2">
          {['wet', 'dirty', 'both'].map(d => (
            <button key={d} type="button" onClick={() => set('diaper', d)} className={`flex-1 rounded-xl py-2.5 font-semibold capitalize ${f.diaper === d ? 'bg-orange-500 text-on-accent' : 'bg-charcoal-200 dark:bg-charcoal-700'}`}>{d}</button>
          ))}
        </div>
      )}
      <div className="grid grid-cols-2 gap-2">
        {(f.kind === 'feed' || f.kind === 'pump' || f.kind === 'tummy') && (
          <label className="min-w-0 text-sm text-charcoal-500">Minutes<input className={IN} inputMode="decimal" value={f.minutes} onChange={e => set('minutes', e.target.value)} /></label>
        )}
        {(f.kind === 'feed' || f.kind === 'pump') && (
          <label className="min-w-0 text-sm text-charcoal-500">{unit === 'ml' ? 'Millilitres' : 'Ounces'}<input className={IN} inputMode="decimal" value={f.oz} onChange={e => set('oz', e.target.value)} /></label>
        )}
      </div>
      <label className="block text-sm text-charcoal-500">{f.kind === 'sleep' ? 'Started' : 'When (blank = now)'}
        <input type="datetime-local" className={IN} value={f.at} onChange={e => set('at', e.target.value)} />
      </label>
      {f.kind === 'sleep' && (
        <label className="block text-sm text-charcoal-500">Ended (blank = still asleep)
          <input type="datetime-local" className={IN} value={f.end_at} onChange={e => set('end_at', e.target.value)} />
        </label>
      )}
      {f.kind === 'feed' && entry?.end_at && (
        <label className="block text-sm text-charcoal-500">Ended{entry.auto_stopped ? ' (it stopped by itself: set the real end)' : ''}
          <input type="datetime-local" data-testid="feed-end" className={IN} value={f.end_at} onChange={e => set('end_at', e.target.value)} />
        </label>
      )}
      {f.kind === 'feed' && <FeedNotes note={f.note} tags={f.tags} onNote={v => set('note', v)} onTags={v => set('tags', v)} />}
      {f.kind !== 'feed' && (
        <label className="block text-sm text-charcoal-500">{f.kind === 'diaper' ? 'Color / note' : 'Note'}
          <input className={IN} value={f.note} onChange={e => set('note', e.target.value)} />
        </label>)}
      {err && <p className="text-sm text-red-500">{err}</p>}
      <button type="button" onClick={save} className="sticky bottom-2 w-full min-h-[48px] rounded-xl bg-orange-500 text-on-accent font-bold text-base py-3 shadow-lg">{entry ? 'Save changes' : 'Log it'}</button>
    </div>
  )
}
