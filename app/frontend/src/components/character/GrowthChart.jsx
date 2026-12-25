import { useState } from 'react'

// WHO growth chart: the 3rd, 50th and 97th percentile lines with proper axes,
// and the baby's own measurements on top. Data from /character/me (baby.growth).

const METRICS = {
  weight_kg: { label: 'Weight', unit: 'lb', conv: v => v * 2.20462, digits: 1 },
  length_cm: { label: 'Length', unit: 'in', conv: v => v / 2.54, digits: 1 },
  head_cm: { label: 'Head', unit: 'in', conv: v => v / 2.54, digits: 1 },
}
const X_STEPS = [28, 91, 182, 365, 730]
const W = 340, H = 210, PL = 38, PR = 12, PT = 10, PB = 26

function niceTicks(lo, hi, n = 4) {
  const span = hi - lo || 1
  const raw = span / n
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  const step = [1, 2, 5, 10].map(m => m * mag).find(s => s >= raw) || raw
  const out = []
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1000) / 1000)
  return out
}

function xTicks(X) {
  if (X <= 28) return [[0, '0'], [7, '1w'], [14, '2w'], [21, '3w'], [28, '4w']]
  if (X <= 91) return [[0, '0'], [28, '4w'], [56, '8w'], [84, '12w']]
  if (X <= 182) return [0, 1, 2, 3, 4, 5, 6].map(m => [m * 30.4, m ? `${m}mo` : '0'])
  if (X <= 365) return [0, 3, 6, 9, 12].map(m => [m * 30.4, m ? (m === 12 ? '1y' : `${m}mo`) : '0'])
  return [0, 6, 12, 18, 24].map(m => [m * 30.4, m ? (m === 12 ? '1y' : m === 24 ? '2y' : `${m}mo`) : '0'])
}

export default function GrowthChart({ growth, birthLine }) {
  const have = Object.keys(METRICS).filter(m => growth.points.some(p => p[m] != null) && growth.curves[m])
  const [metric, setMetric] = useState(have[0] || 'weight_kg')
  if (!have.length) return null
  const M = METRICS[metric] || METRICS[have[0]]
  const key = have.includes(metric) ? metric : have[0]
  const pts = growth.points.filter(p => p[key] != null && p.age_days != null)
  const maxAge = Math.max(0, ...pts.map(p => p.age_days))
  const X = X_STEPS.find(s => s >= maxAge + 7) || 730
  const lines = ['3', '50', '97'].map(p => ({ p, d: (growth.curves[key][p] || []).filter(([d]) => d <= X) }))
  const ys = [...lines.flatMap(l => l.d.map(([, v]) => M.conv(v))), ...pts.map(p => M.conv(p[key]))]
  const pad = (Math.max(...ys) - Math.min(...ys)) * 0.06
  const lo = Math.min(...ys) - pad, hi = Math.max(...ys) + pad
  const sx = d => PL + (d / X) * (W - PL - PR)
  const sy = v => PT + (1 - (v - lo) / (hi - lo)) * (H - PT - PB)
  const path = arr => arr.map(([d, v], i) => `${i ? 'L' : 'M'}${sx(d).toFixed(1)},${sy(M.conv(v)).toFixed(1)}`).join(' ')
  const yt = niceTicks(lo, hi)
  const last = pts[pts.length - 1]
  const lp = last && last[key + '_pct']

  return (
    <div data-testid="growth-chart">
      <div className="flex gap-2 mb-2">
        {have.map(m => (
          <button key={m} type="button" onClick={() => setMetric(m)}
            className={`rounded-full px-3 py-1 text-xs font-semibold border ${m === key ? 'bg-orange-500 text-on-accent border-orange-500' : 'border-charcoal-300 dark:border-charcoal-700 text-charcoal-500'}`}>
            {METRICS[m].label}
          </button>
        ))}
      </div>
      {lp != null && (
        <div className="mb-1"><span className="text-3xl font-bold">{Math.round(lp)}<sup className="text-base">{ord(Math.round(lp))}</sup></span>{' '}
          <span className="text-charcoal-500">{M.label.toLowerCase()} percentile</span></div>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label={`${M.label} growth chart against the WHO 3rd, 50th and 97th percentile lines`}>
        {yt.map(v => (
          <g key={v}>
            <line x1={PL} x2={W - PR} y1={sy(v)} y2={sy(v)} stroke="currentColor" strokeOpacity="0.12" />
            <text x={PL - 5} y={sy(v) + 3} textAnchor="end" fontSize="10" fill="currentColor" fillOpacity="0.6">{v}</text>
          </g>
        ))}
        {xTicks(X).filter(([d]) => d <= X).map(([d, t]) => (
          <g key={t}>
            <line x1={sx(d)} x2={sx(d)} y1={H - PB} y2={H - PB + 4} stroke="currentColor" strokeOpacity="0.4" />
            <text x={sx(d)} y={H - PB + 15} textAnchor="middle" fontSize="10" fill="currentColor" fillOpacity="0.6">{t}</text>
          </g>
        ))}
        <line x1={PL} x2={PL} y1={PT} y2={H - PB} stroke="currentColor" strokeOpacity="0.4" />
        <line x1={PL} x2={W - PR} y1={H - PB} y2={H - PB} stroke="currentColor" strokeOpacity="0.4" />
        {lines[0].d.length > 1 && lines[2].d.length > 1 && (
          <path data-testid="growth-band" d={`${path(lines[2].d)} ${lines[0].d.slice().reverse().map(([d, v]) => `L${sx(d).toFixed(1)},${sy(M.conv(v)).toFixed(1)}`).join(' ')} Z`}
            fill="#e8dcc6" fillOpacity="0.6" stroke="none" />
        )}
        {lines.map(l => (
          <g key={l.p}>
            <path d={path(l.d)} fill="none" stroke="#9ca3af" strokeWidth={l.p === '50' ? 1.5 : 1} strokeDasharray={l.p === '50' ? '' : '4 3'} />
            {l.d.length > 0 && <text x={sx(l.d[l.d.length - 1][0]) - 2} y={sy(M.conv(l.d[l.d.length - 1][1])) - 3} textAnchor="end" fontSize="9" fill="#9ca3af">{l.p}th</text>}
          </g>
        ))}
        {pts.length > 1 && <path d={pts.map((p, i) => `${i ? 'L' : 'M'}${sx(p.age_days).toFixed(1)},${sy(M.conv(p[key])).toFixed(1)}`).join(' ')} fill="none" stroke="#c2410c" strokeWidth="2.5" />}
        {pts.map(p => <circle key={p.id || p.on} cx={sx(p.age_days)} cy={sy(M.conv(p[key]))} r="4" fill="#c2410c" />)}
      </svg>
      {birthLine && key === 'weight_kg' && <div data-testid="birth-line" className="text-sm font-semibold mt-1">{birthLine}</div>}
      <div className="text-[11px] text-charcoal-500">Age on the bottom, {M.unit} on the side. Grey band: typical range (WHO 3rd to 97th percentile); middle line is the 50th.</div>
    </div>
  )
}

function ord(n) {
  const s = ['th', 'st', 'nd', 'rd'], v = n % 100
  return s[(v - 20) % 10] || s[v] || s[0]
}
