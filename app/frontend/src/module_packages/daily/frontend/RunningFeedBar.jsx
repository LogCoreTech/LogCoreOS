import { useCallback, useEffect, useState } from 'react'
import { daily } from './api'

// A bar under the top bar on EVERY screen while a feed timer is open (it lives on the server, so both phones see it).
// Stop = save the feed now; "Ended at…" = it really ended a few minutes ago (a forgotten timer), saves the real length.
const NUDGE_MIN = 25
const SIDE = { L: 'Left', R: 'Right', bottle: 'Bottle' }
const pad = n => String(n).padStart(2, '0')

export default function RunningFeedBar() {
  const [tm, setTm] = useState(null)
  const [now, setNow] = useState(() => Date.now())
  const [sheet, setSheet] = useState(false)
  const [mins, setMins] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try { setTm((await daily.timerGet()).timer || null) } catch { /* offline or not allowed: keep what we had */ }
  }, [])
  useEffect(() => {
    load()
    const t = setInterval(load, 15000)
    const wake = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', wake); window.addEventListener('focus', wake)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', wake); window.removeEventListener('focus', wake) }
  }, [load])
  useEffect(() => { if (!tm) return; const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [tm])

  if (!tm) return null
  const sec = Math.max(0, Math.floor((now - new Date(tm.started_at).getTime()) / 1000))
  const clock = sec >= 3600 ? `${Math.floor(sec / 3600)}:${pad(Math.floor(sec / 60) % 60)}:${pad(sec % 60)}` : `${pad(Math.floor(sec / 60))}:${pad(sec % 60)}`
  const long = sec / 60 >= NUDGE_MIN
  const stop = async agoMin => {
    setBusy(true); setErr('')
    try {
      const body = { timer_id: tm.id }
      if (agoMin) body.stopped_at = new Date(Date.now() - agoMin * 60000).toISOString()
      await daily.timerStop(body); setTm(null); setSheet(false); setMins('')
    } catch (e) { setErr(e.message || 'Could not stop'); load() } finally { setBusy(false) }
  }
  const typed = Math.round(Number(mins))
  return (
    <div data-testid="running-feed-bar" role="status" className="shrink-0 px-3 pt-2">
      <div className="rounded-2xl bg-charcoal-900 text-white px-3 py-2">
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1">
            <div className="text-xs text-charcoal-300 truncate">Feeding · {SIDE[tm.type] || 'Feed'} · started by {tm.started_by}</div>
            <div className="text-2xl font-bold tabular-nums leading-tight" data-testid="running-feed-clock">{clock}</div>
          </div>
          <button type="button" disabled={busy} onClick={() => stop(0)} className="min-h-[48px] px-5 rounded-xl bg-orange-600 font-bold text-white active:scale-[0.97] disabled:opacity-50">Stop</button>
        </div>
        {long && !sheet && (
          <p className="mt-1 text-sm text-amber-200" data-testid="running-feed-nudge">
            Still feeding? Over {NUDGE_MIN} min. <button type="button" className="underline font-bold min-h-[44px]" onClick={() => setSheet(true)}>It ended at…</button>
          </p>
        )}
        {!long && !sheet && <button type="button" className="text-xs text-charcoal-300 underline min-h-[44px]" onClick={() => setSheet(true)}>It ended at…</button>}
        {sheet && (
          <div className="mt-2 space-y-2" data-testid="running-feed-sheet">
            <div className="grid grid-cols-3 gap-2">
              {[5, 10, 15].map(m => <button key={m} type="button" disabled={busy} onClick={() => stop(m)} className="min-h-[48px] rounded-xl bg-charcoal-700 font-bold disabled:opacity-50">{m} min ago</button>)}
            </div>
            <div className="flex gap-2">
              <input type="number" inputMode="numeric" min="1" max="600" value={mins} onChange={e => setMins(e.target.value)} placeholder="or type minutes ago" aria-label="Minutes ago it ended" className="min-w-0 flex-1 min-h-[48px] rounded-xl bg-charcoal-800 px-3 text-white placeholder:text-charcoal-400" />
              <button type="button" disabled={busy || !(typed > 0)} onClick={() => stop(typed)} className="min-h-[48px] px-4 rounded-xl bg-orange-600 font-bold disabled:opacity-40">Save</button>
              <button type="button" onClick={() => setSheet(false)} className="min-h-[48px] px-3 text-charcoal-300 underline">Back</button>
            </div>
            <p className="text-xs text-charcoal-300">Saves the real length, not the tap time.</p>
          </div>
        )}
        {err && <p className="text-sm text-red-300 mt-1">{err}</p>}
      </div>
    </div>
  )
}
