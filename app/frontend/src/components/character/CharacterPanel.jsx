import GrowthChart from './GrowthChart'

// The Character Panel: a game-style screen for one person. Sections come from
// /character/me and depend on the age mode; a stat with no data isn't sent, so
// nothing here is invented.

const Card = ({ title, badge, children, tone = '' }) => (
  <section className={`rounded-2xl border p-4 mb-3 ${tone || 'border-charcoal-200 dark:border-charcoal-800 bg-white dark:bg-charcoal-900'}`}>
    {title && (
      <h2 className="text-xs tracking-widest uppercase text-charcoal-500 mb-2">
        {title}{badge && <span className="ml-2 rounded-full bg-orange-100 text-orange-700 px-2 py-0.5 text-[10px] font-semibold tracking-wide">{badge}</span>}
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
      {note && <div className="text-[11px] text-charcoal-500 mt-0.5">{note}</div>}
    </div>
  )
}

function Hero({ p }) {
  const lv = p.level
  return (
    <Card>
      <div className="flex flex-col items-center text-center">
        <div className="relative">
          <div className="w-24 h-24 rounded-full border-4 border-orange-700 bg-gradient-to-br from-orange-100 to-orange-300 flex items-center justify-center text-5xl">
            {p.mode === 'baby' ? '👶' : p.mode === 'toddler' ? '🧒' : p.mode === 'teen' ? '🧑' : '🧑'}
          </div>
          {lv && <span data-testid="level-badge" className="absolute -bottom-2 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-orange-700 text-white text-xs font-bold px-2.5 py-1">LV {lv.level}</span>}
        </div>
        <h1 className="mt-4 text-2xl font-bold">{p.name}</h1>
        <div className="text-sm text-charcoal-500">{lv ? `${lv.age_text} · ` : ''}{p.mode_label}</div>
        {p.class && <div className="mt-2 rounded-full bg-orange-100 text-orange-900 px-3 py-1 text-sm">⚔ Class: {p.class}</div>}
      </div>
      {lv && (
        <div className="mt-3">
          <div className="flex justify-between text-sm mb-1"><span>XP to {lv.next}</span><b>{lv.xp} / {lv.xp_max} {lv.xp_unit}</b></div>
          <Bar frac={lv.xp / lv.xp_max} />
        </div>
      )}
    </Card>
  )
}

function Dots({ dots }) {
  const cls = { yes: 'bg-orange-400', missed: 'bg-charcoal-300 dark:bg-charcoal-700', today: 'border-2 border-orange-500', none: 'bg-charcoal-200 dark:bg-charcoal-800' }
  return <div className="flex gap-1 mt-1" aria-hidden="true">{dots.map((s, i) => <i key={i} className={`flex-1 max-w-[22px] aspect-square rounded-md ${cls[s] || cls.none}`} />)}</div>
}

function Habits({ habits }) {
  return (
    <Card title="Habit streaks">
      {habits.map(h => (
        <div key={h.id} className="mb-3 last:mb-0">
          <div className="flex justify-between"><span>{h.label}</span><b>{h.streak > 0 ? `🔥 ${h.streak} day${h.streak === 1 ? '' : 's'}` : 'no streak yet'}</b></div>
          <Dots dots={h.dots} />
        </div>
      ))}
      <div className="text-[11px] text-charcoal-500">Never two days in a row missed.</div>
    </Card>
  )
}

function BabyBody({ b }) {
  return (
    <>
      {b.stats_today.length > 0 && (
        <Card title="Stats today">
          {b.stats_today.map(s => <StatRow key={s.key} icon={s.icon} label={s.label} value={s.value} frac={s.frac} note={s.target_label} />)}
        </Card>
      )}
      {b.next_feed && (
        <Card title="Next feed" badge="Estimate">
          <div className="flex justify-between items-baseline">
            <span className="text-3xl font-bold">~{b.next_feed.time}</span>
            <span className="text-sm text-charcoal-500">avg gap {b.next_feed.avg_gap}</span>
          </div>
          {b.next_feed.overdue && <div className="text-sm text-red-600">Past the usual gap.</div>}
          <div className="text-[11px] text-charcoal-500 mt-1">{b.next_feed.note}</div>
        </Card>
      )}
      {b.growth.available && (
        <Card title="Growth · WHO percentile" badge="Guideline">
          <GrowthChart growth={b.growth} />
        </Card>
      )}
      {!b.growth.available && b.growth.need.length > 0 && b.growth.points.length > 0 && (
        <Card title="Growth · WHO percentile"><p className="text-sm text-charcoal-500">Add the baby&apos;s {b.growth.need.join(' and ')} in All details to draw the WHO chart.</p></Card>
      )}
      {b.history.length > 0 && (
        <Card title="Recent history">
          {b.history.map((h, i) => (
            <div key={i} className="flex gap-3 py-1.5 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800">
              <span className="w-20 shrink-0 text-sm text-charcoal-500">{h.time}</span><span>{h.icon} {h.text}</span>
            </div>
          ))}
        </Card>
      )}
      {b.fever_rule && (
        <section className="rounded-2xl border border-red-200 bg-red-50 dark:bg-red-950/40 dark:border-red-900 text-red-900 dark:text-red-200 p-4 mb-3">
          <b className="block">{b.fever_rule.title}</b>
          <span className="text-sm">{b.fever_rule.text}</span>
          <div className="text-xs mt-1 opacity-80">{b.fever_rule.note}</div>
        </section>
      )}
    </>
  )
}

export default function CharacterPanel({ p, onDetails }) {
  return (
    <div data-testid="character-panel" data-mode={p.mode} className="max-w-2xl mx-auto w-full">
      <Hero p={p} />
      {p.mode === 'baby' && p.baby && <BabyBody b={p.baby} />}
      {p.mode !== 'baby' && (
        <>
          {p.habits?.length > 0 && <Habits habits={p.habits} />}
          {p.health?.length > 0 && (
            <Card title="Health stats">{p.health.map(h => <StatRow key={h.label} label={h.label} value={h.value} />)}</Card>
          )}
          {p.goals?.length > 0 && (
            <Card title="Goals">
              {p.goals.map(g => <StatRow key={g.id} label={`${g.title}${g.family ? ' 🏠' : ''}`} value={`${g.pct}%`} frac={g.pct / 100} />)}
            </Card>
          )}
          {p.history?.length > 0 && (
            <Card title="Recent history">
              {p.history.map((h, i) => <div key={i} className="py-0.5">{h.icon} {h.text} <span className="text-charcoal-500">· {h.when}</span></div>)}
            </Card>
          )}
        </>
      )}
      <button type="button" data-testid="all-details" onClick={onDetails}
        className="w-full rounded-2xl border border-charcoal-300 dark:border-charcoal-700 py-4 text-lg font-semibold mb-2">
        All details · edit profile
      </button>
      <p className="text-xs text-charcoal-500 px-1 pb-6">{p.disclaimer}</p>
    </div>
  )
}
