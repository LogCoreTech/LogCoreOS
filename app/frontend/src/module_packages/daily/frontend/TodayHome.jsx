import { Flame } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { daily } from './api'
import BabyCard from './BabyCard'
import { friendlyDue } from './babyUtil'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import RollingNumber from '../../../components/RollingNumber'
import TickMark from '../../../components/plan/TickMark'
import { TICK_HOLD_MS } from '../../../lib/useTickHold'

// The home screen (Today, A+C mix, 2026-12-23). One read: GET /api/v1/daily.
// Everything here is also readable and writable through the AI / MCP tools.

const DOT = {
  yes: 'bg-green-600',
  missed: 'bg-red-700',
  today: 'border-2 border-orange-500',
  none: 'bg-charcoal-200 dark:bg-charcoal-800',
  no: 'bg-charcoal-200 dark:bg-charcoal-800',
}

function Dots({ dots }) {
  return (
    <div className="flex gap-1 w-full" aria-hidden="true">
      {dots.map(d => <i key={d.date} className={`flex-1 min-w-0 max-w-[18px] aspect-square rounded-[5px] ${DOT[d.status] || DOT.none}`} />)}
    </div>
  )
}

const Card = ({ title, children, className = '' }) => (
  <section className={`rounded-2xl border border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900 p-4 mb-3 ${className}`}>
    {title && <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">{title}</h2>}
    {children}
  </section>
)

export default function TodayHome() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [asking, setAsking] = useState(false)
  const [text, setText] = useState('')
  const [ticked, setTicked] = useState(() => new Set()) // Next 3 rows just ticked

  const load = useCallback(() => daily.today().then(setData).catch(e => setError(e.message || 'Could not load')), [])
  useEffect(() => { load() }, [load])
  const act = fn => async (...a) => { try { await fn(...a); await load() } catch (e) { setError(e.message) } }

  // The tick shows at the tap; the reload settles the truth (and the streak).
  const toggleChain = async it => {
    setData(d => ({ ...d, chain: d.chain.map(x => (x.id === it.id ? { ...x, today_done: !it.today_done } : x)) }))
    try { await (it.today_done ? daily.uncheck : daily.check)(it.label) } catch (e) { setError(e.message) }
    await load()
  }
  // A ticked row stays a moment, so the check is seen and a second tap can take it back.
  const tickTask = async t => {
    const untick = () => setTicked(s => { const n = new Set(s); n.delete(t.id); return n })
    const undo = ticked.has(t.id)
    if (undo) untick()
    else setTicked(s => new Set(s).add(t.id))
    try {
      await Promise.all([
        tasksApi.update(t.id, { status: undo ? 'pending' : 'done' }),
        !undo && new Promise(r => setTimeout(r, TICK_HOLD_MS)),
      ])
      await load()
    } catch (e) { setError(e.message) }
    if (!undo) untick()
  }

  if (error && !data) return <p className="p-4 text-red-600">{error}</p>
  if (!data) return <p className="p-4 text-charcoal-500">Loading…</p>

  const dateLabel = new Date(`${data.date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
  const focus = data.focus

  return (
    <div className="max-w-5xl mx-auto w-full">
      <div className="flex items-center justify-between mb-3">
        <div>
          <div className="text-2xl font-bold">{dateLabel}</div>
          <div className="text-sm text-charcoal-500">Your day, one thing at a time</div>
        </div>
        {data.days_to_baby != null && (
          <div className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 px-4 py-2 text-center">
            <div className="text-2xl font-bold text-orange-500" data-testid="baby-days">{data.days_to_baby}</div>
            <div className="text-xs text-charcoal-500">days to baby</div>
          </div>
        )}
      </div>
      {error && <p className="text-sm text-red-600 mb-2">{error}</p>}

      <div className="grid grid-cols-1 gap-x-4 min-[900px]:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div>
          <BabyCard />
          <Card className="text-center py-6">
            <div className="text-xs text-charcoal-500">Right now</div>
            {focus ? (
              <>
                <div className="text-3xl font-bold my-3">{focus.title}</div>
                <button type="button" onClick={() => act(daily.doneFocus)()}
                  className="w-full rounded-xl bg-orange-500 text-on-accent font-bold text-xl py-5">DONE</button>
                {focus.note && <div className="text-sm text-charcoal-500 mt-3">{focus.note}</div>}
              </>
            ) : (
              <div className="my-4 text-charcoal-500">
                Nothing set. Your AI can pick it, or
                {asking ? (
                  <form className="mt-3 flex gap-2" onSubmit={e => { e.preventDefault(); if (text.trim()) act(daily.setFocus)(text.trim(), '').then(() => { setText(''); setAsking(false) }) }}>
                    <input autoFocus value={text} onChange={e => setText(e.target.value)} placeholder="One thing" className="flex-1 rounded-lg border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-3 py-2" />
                    <button className="rounded-lg bg-orange-500 text-on-accent px-4 font-semibold">Set</button>
                  </form>
                ) : <button type="button" className="ml-1 underline" onClick={() => setAsking(true)}>set it yourself</button>}
              </div>
            )}
          </Card>

          <Card title="The chain · never two days in a row">
            {data.chain.map((it, n) => (
              <div key={it.id} className={n ? 'mt-4' : ''}>
                <div className="flex items-center justify-between mb-1.5">
                  <b>{it.label}{it.time && <span className="text-charcoal-500 font-normal"> {it.time}</span>}</b>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-charcoal-100 dark:bg-charcoal-800 px-2.5 py-0.5 text-xs"><Flame className="inline w-3 h-3 mr-1 align-[-1px] text-orange-500" aria-hidden="true" /><RollingNumber value={it.streak} /> {it.streak === 1 ? 'day' : 'days'}</span>
                    <button type="button" onClick={() => toggleChain(it)} aria-label={`${it.today_done ? 'Undo' : 'Check off'} ${it.label}`}
                      className="grid place-items-center min-w-[48px] min-h-[48px] -m-2.5">
                      <TickMark done={it.today_done} tone="green" className="w-7 h-7 rounded-lg" idleClass="border-charcoal-400" /></button>
                  </div>
                </div>
                <Dots dots={it.dots} />
                {it.at_risk && <div className="text-xs text-orange-500 mt-1">Yesterday was missed: today can&apos;t be.</div>}
              </div>
            ))}
            <div className="text-sm text-charcoal-500 mt-3">One miss is fine. A second one in a row starts over.</div>
          </Card>

          <Card title="Next 3">
            {data.next3.length === 0 && <div className="text-sm text-charcoal-500">No open tasks.</div>}
            {data.next3.map(t => (
              <div key={t.id} className="flex items-center gap-3 py-1.5">
                <button type="button" aria-label={`Done: ${t.title}`} aria-pressed={ticked.has(t.id)} className="grid place-items-center min-w-[48px] min-h-[48px] -m-3"
                  onClick={() => tickTask(t)}><TickMark done={ticked.has(t.id)} className="w-6 h-6 rounded-lg" idleClass="border-charcoal-400" /></button>
                <span className="flex-1 min-w-0 line-clamp-2">{t.title}</span>
                {t.due_date
                  ? (() => { const d = friendlyDue(t.due_date); return <span className={`text-xs shrink-0 ${d.overdue ? 'font-bold text-red-500' : 'text-charcoal-500'}`}>{d.text}</span> })()
                  : <span className="text-xs text-charcoal-500 shrink-0">{t.category || ''}</span>}
              </div>
            ))}
          </Card>
        </div>

        <div>
          <Card title="The 7 areas · this week">
            {data.areas.map(a => (
              <div key={a.area} className="flex items-center justify-between gap-2 py-1.5">
                <button type="button" className="text-left min-h-[48px] pr-2" onClick={act(() => daily.touch(a.area, ''))} title="Tap to log time here">{a.area}</button>
                <span className="flex items-center gap-2">
                  {a.open > 0 && <span className="rounded-full bg-charcoal-100 dark:bg-charcoal-800 px-2 py-0.5 text-xs">{a.open} open</span>}
                  {a.warning
                    ? <span className="rounded-full bg-red-900/50 text-red-200 px-2.5 py-0.5 text-xs">{a.warning}</span>
                    : <span className="flex gap-1">{a.week.map(d => <i key={d.date} className={`w-3.5 h-3.5 rounded ${DOT[d.status === 'no' ? 'none' : d.status]}`} />)}</span>}
                </span>
              </div>
            ))}
          </Card>
          <Card title="Only 2 minutes?">
            <ul className="text-sm space-y-1.5">
              {data.two_min.map(q => <li key={q.id}>• {q.text}</li>)}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
