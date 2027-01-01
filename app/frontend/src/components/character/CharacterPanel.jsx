import { lazy, Suspense, useState } from 'react'
import { Flame } from 'lucide-react'
import GrowthChart from './GrowthChart'
import HealthTokens from './HealthTokens'
import { useContactPhotoUrl } from '../../module_packages/contacts/frontend/ContactAvatar'

const SleepPanel = lazy(() => import('../../module_packages/daily/frontend/SleepPanel'))
const BodyRecord = lazy(() => import('../../module_packages/daily/frontend/BodyRecord'))
const MemberHistory = lazy(() => import('../../module_packages/daily/frontend/MemberHistory'))

// The Character Panel, "mix" look (owner pick, 2026-12-25): a gradient hero and
// 2x2 rings on top, bar/stat cards below. Sections come from /character/me and
// depend on the age mode; a stat with no data isn't sent, so nothing here is
// invented.

const Card = ({ title, badge, children, tone = '' }) => (
  <section className={`rounded-2xl border p-4 mb-3 ${tone || 'border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900'}`}>
    {title && (
      <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">
        {title}{badge && <span className="ml-2 rounded-full bg-orange-100 text-orange-700 px-2 py-0.5 text-xs font-semibold tracking-wide">{badge}</span>}
      </h2>
    )}
    {children}
  </section>
)

function Bar({ frac }) {
  return (
    <div className="h-3 rounded-full bg-charcoal-200 dark:bg-charcoal-800 overflow-hidden">
      <i className="block h-full rounded-full bg-gradient-to-r from-orange-400 to-orange-700" style={{ width: `${Math.max(3, Math.round(Math.min(1, frac) * 100))}%` }} />
    </div>
  )
}

function StatRow({ icon, label, value, note, frac }) {
  return (
    <div className="mb-3 last:mb-0">
      <div className="flex justify-between items-baseline gap-2">
        <span>{icon} {label}</span><b>{value}</b>
      </div>
      {frac != null && <Bar frac={frac} />}
      {note && <div className="text-xs text-charcoal-500 mt-0.5">{note}</div>}
    </div>
  )
}

const shortDate = iso => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

function Hero({ p }) {
  const lv = p.level
  const photo = useContactPhotoUrl(p.contact?.id, p.contact?.photo_ext)
  const emoji = p.mode === 'baby' ? '👶' : p.mode === 'toddler' ? '🧒' : '🧑'
  const chip = lv ? (lv.age_short || lv.age_text) : null
  const line = p.mode === 'baby' && p.birthday
    ? `${p.class || p.mode_label} · born ${shortDate(p.birthday)}`
    : `${lv ? `${lv.age_text} · ` : ''}${p.mode_label}${p.class && p.mode !== 'baby' ? ` · ⚔ ${p.class}` : ''}`
  return (
    <section data-testid="hero" className="relative rounded-b-[2rem] -mx-4 -mt-4 mb-4 px-4 pt-6 pb-6 text-center text-white bg-gradient-to-br from-orange-300 via-orange-500 to-orange-800">
      {chip && <span data-testid="age-badge" className="absolute top-4 right-4 rounded-full bg-white text-orange-800 text-sm font-bold px-3 py-1.5 shadow">{chip}</span>}
      <div className="flex justify-center pt-8">
        {photo
          ? <img src={photo} alt="" className="w-24 h-24 rounded-full object-cover border-4 border-white/80" />
          : <div className="text-7xl leading-none drop-shadow" aria-hidden="true">{emoji}</div>}
      </div>
      <h1 className="mt-3 text-3xl font-bold">{p.name}</h1>
      <div className="text-sm opacity-90">{line}</div>
    </section>
  )
}

function Ring({ r }) {
  const R = 38, C = 2 * Math.PI * R
  const frac = Math.max(0, Math.min(1, r.frac || 0))
  const color = r.tone === 'green' ? '#3f8f5b' : '#c2410c'
  return (
    <div data-testid="ring" className="rounded-2xl border border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900 py-3 flex flex-col items-center">
      <div className="relative w-[104px] h-[104px]">
        <svg viewBox="0 0 100 100" className="w-full h-full -rotate-90" aria-hidden="true">
          <circle cx="50" cy="50" r={R} fill="none" stroke="#e8dcc6" strokeWidth="9" />
          <circle cx="50" cy="50" r={R} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round" strokeDasharray={`${(frac * C).toFixed(1)} ${C.toFixed(1)}`} />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center text-xl font-bold">{r.value}</div>
      </div>
      <b className="mt-1">{r.label}</b>
      <span className="text-xs text-charcoal-500 text-center px-1">{r.sub}</span>
    </div>
  )
}

const Rings = ({ rings }) => rings?.length > 0 && <div className="grid grid-cols-2 gap-3 mb-3">{rings.map(r => <Ring key={r.key} r={r} />)}</div>

function Dots({ dots }) {
  const cls = { yes: 'bg-orange-400', missed: 'bg-charcoal-300 dark:bg-charcoal-700', today: 'border-2 border-orange-500', none: 'bg-charcoal-200 dark:bg-charcoal-800' }
  return <div className="flex gap-1 mt-1" aria-hidden="true">{dots.map((s, i) => <i key={i} className={`flex-1 max-w-[22px] aspect-square rounded-md ${cls[s] || cls.none}`} />)}</div>
}

function Habits({ habits }) {
  return (
    <Card title="Habit streaks">
      {habits.map(h => (
        <div key={h.id} className="mb-3 last:mb-0">
          <div className="flex justify-between"><span>{h.label}</span><b>{h.streak > 0 ? <><Flame className="inline w-4 h-4 mr-1 align-[-2px] text-orange-500" aria-hidden="true" />{h.streak} day{h.streak === 1 ? '' : 's'}</> : 'no streak yet'}</b></div>
          <Dots dots={h.dots} />
        </div>
      ))}
      <div className="text-xs text-charcoal-500">Never two days in a row missed.</div>
    </Card>
  )
}

function SleepTrend({ days, hi }) {
  const max = Math.max(...days.map(d => d.minutes), (hi || 0) * 60, 60)
  return (
    <Card title="Sleep trend · hours per day">
      <div className="flex items-end gap-2 h-24" role="img" aria-label="Hours slept each of the last 7 days">
        {days.map(d => <i key={d.date} title={`${(d.minutes / 60).toFixed(1)} h`} className="flex-1 rounded-lg bg-orange-400" style={{ height: `${Math.max(6, (d.minutes / max) * 100)}%` }} />)}
      </div>
      <div className="flex justify-between text-sm text-charcoal-500 mt-1"><span>{shortDate(days[0].date)}</span><span>today</span></div>
    </Card>
  )
}

function Care({ care }) {
  const n = care.next
  return (
    <Card title="Vaccines & appointments">
      {n && <StatRow icon="💉" label={n.label} value={n.when} frac={n.frac} note={n.count > 1 ? `${n.count} doses · guideline, your pediatrician decides` : 'guideline, your pediatrician decides'} />}
      {care.visits.map((v, i) => <div key={i} className="py-0.5 text-sm">📅 {v.title} · {v.when}</div>)}
      {care.done.map((d, i) => <div key={i} className="py-0.5 text-sm">✔ {d.text} · {shortDate(d.on)}</div>)}
    </Card>
  )
}

function BabyBody({ b }) {
  return (
    <>
      <Rings rings={b.rings} />
      {b.next_feed && (
        <Card title="Next feed" tone="border-orange-200 bg-orange-50 dark:bg-orange-950/30 dark:border-orange-900">
          <div className="flex justify-between items-baseline">
            <span className="text-3xl font-bold">{b.next_feed.time}</span>
            <span className="text-sm text-charcoal-500">every {b.next_feed.interval}{b.next_feed.avg_gap ? ` · average gap ${b.next_feed.avg_gap}` : ''}</span>
          </div>
          {b.next_feed.overdue && <div className="text-sm text-red-600">Past the feeding interval.</div>}
          <div className="text-xs text-charcoal-500 mt-1">{b.next_feed.note}</div>
        </Card>
      )}
      {b.fever_rule && (
        <section className="rounded-2xl border border-red-200 bg-red-50 dark:bg-red-950/40 dark:border-red-900 text-red-900 dark:text-red-200 p-4 mb-3">
          <b className="block">{b.fever_rule.title}</b>
          <span className="text-sm">{b.fever_rule.text}</span>
          <div className="text-xs mt-1 opacity-80">{b.fever_rule.note}</div>
        </section>
      )}
      {(b.growth_stats.length > 0 || b.growth.available) && (
        <Card title="Growth stats" badge="Guideline">
          {b.growth_stats.map(s => <StatRow key={s.key} icon={s.icon} label={s.label} value={s.value} frac={s.frac} note={s.pct != null ? `${Math.round(s.pct)}th percentile` : null} />)}
          {b.growth.available && <div className="mt-3 pt-3 border-t border-charcoal-200 dark:border-charcoal-800"><GrowthChart growth={b.growth} birthLine={b.birth_line} /></div>}
        </Card>
      )}
      {!b.growth.available && b.growth.need.length > 0 && b.growth.points.length > 0 && (
        <Card title="Growth · WHO percentile"><p className="text-sm text-charcoal-500">Add the baby&apos;s {b.growth.need.join(' and ')} in All details to draw the WHO chart.</p></Card>
      )}
      {b.sleep_trend.length > 0 && <SleepTrend days={b.sleep_trend} hi={b.sleep_typical_hi} />}
      {b.milestones.length > 0 && (
        <Card title="Milestones">
          {b.milestones.map((m, i) => (
            <div key={i} className="flex justify-between gap-2 py-1"><span>⭐ {m.title}</span><b className="text-sm text-charcoal-500 whitespace-nowrap">{shortDate(m.on)}{m.age != null ? ` · day ${m.age}` : ''}</b></div>
          ))}
        </Card>
      )}
      {b.care && <Care care={b.care} />}
      {b.history.length > 0 && (
        <Card title="Recent history">
          {b.history.map((h, i) => (
            <div key={i} className="flex gap-3 py-1.5 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800">
              <span className="w-20 shrink-0 text-sm text-charcoal-500">{h.time}</span><span>{h.icon} {h.text}</span>
            </div>
          ))}
        </Card>
      )}
    </>
  )
}

// Overview | History tabs for a grown-up's page (the baby's history lives on the Today screen).
function Tabs({ tab, setTab }) {
  const keys = ['overview', 'sleep', 'body', 'history']
  const onKey = e => {  // role=tablist pattern: arrows, Home, End move the selection and the focus
    const i = keys.indexOf(tab)
    let n = null
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') n = keys[(i + 1) % keys.length]
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') n = keys[(i + keys.length - 1) % keys.length]
    else if (e.key === 'Home') n = keys[0]
    else if (e.key === 'End') n = keys[keys.length - 1]
    if (!n) return
    e.preventDefault()
    setTab(n)
    e.currentTarget.querySelector(`[data-testid="tab-${n}"]`)?.focus()
  }
  return (
    <div className="grid grid-cols-4 gap-1.5 mb-3" role="tablist" aria-label="Page section" onKeyDown={onKey}>
      {[['overview', 'Overview'], ['sleep', 'Sleep'], ['body', 'Body'], ['history', 'History']].map(([k, l]) => (
        <button key={k} type="button" role="tab" aria-selected={tab === k} tabIndex={tab === k ? 0 : -1} data-testid={`tab-${k}`} onClick={() => setTab(k)}
          className={`min-h-[44px] rounded-xl font-semibold ${tab === k ? 'bg-orange-500 text-on-accent' : 'border border-charcoal-300 dark:border-charcoal-700'}`}>{l}</button>
      ))}
    </div>
  )
}

export default function CharacterPanel({ p, onDetails }) {
  const [tab, setTab] = useState('overview')
  const adult = p.mode !== 'baby'
  return (
    <div data-testid="character-panel" data-mode={p.mode} className={`max-w-2xl mx-auto w-full ${adult && tab === 'body' ? 'lg:max-w-[1000px]' : ''}`}>
      <Hero p={p} />
      {adult && <Tabs tab={tab} setTab={setTab} />}
      {adult && tab === 'sleep' && (
        <Suspense fallback={<p className="text-charcoal-500">Loading…</p>}>
          <SleepPanel member="me" name={p.name || 'My'} />
        </Suspense>
      )}
      {adult && tab === 'body' && (
        <Suspense fallback={<p className="text-charcoal-500">Loading…</p>}>
          <BodyRecord member="me" />
        </Suspense>
      )}
      {adult && tab === 'history' && (
        <Suspense fallback={<p className="text-charcoal-500">Loading…</p>}>
          <MemberHistory member="me" name={p.name || 'My'} />
        </Suspense>
      )}
      {p.mode === 'baby' && p.baby && <BabyBody b={p.baby} />}
      {adult && tab === 'overview' && (
        <>
          <Rings rings={p.rings} />
          {p.habits?.length > 0 && <Habits habits={p.habits} />}
          {p.health?.length > 0 && (
            <Card title="Health stats">{p.health.map(h => <StatRow key={h.label} label={h.label} value={h.value} />)}</Card>
          )}
          {p.goals?.length > 0 && (
            <Card title="Goals · from Bailey Home">
              {p.goals.map(g => <StatRow key={g.id} label={`${g.title}${g.family ? ' 🏠' : ''}`} value={`${g.pct}%`} frac={g.pct / 100} />)}
            </Card>
          )}
          {p.history?.length > 0 && (
            <Card title="Recent history">
              {p.history.map((h, i) => <div key={i} className="py-0.5">{h.icon} {h.text} <span className="text-charcoal-500">· {h.when}</span></div>)}
            </Card>
          )}
          <HealthTokens />
        </>
      )}
      <button type="button" data-testid="all-details" onClick={onDetails}
        className="w-full rounded-2xl border border-charcoal-300 dark:border-charcoal-700 py-4 text-lg font-semibold mt-4 mb-2">
        All details · edit profile
      </button>
      <p className="text-xs text-charcoal-500 px-1 pb-6">{p.disclaimer}</p>
    </div>
  )
}
