import { useEffect, useState } from 'react'
import {
  ArrowDownLeft, ArrowLeftRight, CalendarClock, Car, GraduationCap, HeartPulse, House, Receipt,
  ShoppingCart, Utensils, Zap,
} from 'lucide-react'
import { finance as financeApi } from './api'
import { fmtMoney, monthStr } from '../../../components/finance/money'
import { dayWords, daysBetween, isoToday } from '../../../lib/whenWords'

// The Money page's front (module redesign, 2026-11-30, mockups/money.html):
// how are we doing this month? "Left to spend" (budget limits minus what's
// been spent this month) with a thin bar and the days to go, then what's in
// the bank, the balance after the bills still to come, and what came in.
// Below: budgets, bills coming up and recent spending as rows, each with an
// "All ›" link to the full view. Someone who may only add entries (a kid in
// their own book) sees just their own entries.

const PREVIEW = 3

function lastDayOfMonth(d = new Date()) {
  return new Date(d.getFullYear(), d.getMonth() + 1, 0)
}

// End of this month, or of next month when this one is nearly over.
function forecastDate(today = new Date()) {
  const end = lastDayOfMonth(today)
  const left = end.getDate() - today.getDate()
  const target = left < 7 ? lastDayOfMonth(new Date(today.getFullYear(), today.getMonth() + 1, 1)) : end
  return isoToday(target)
}

const ICONS = [
  [/grocer|food|market|supermarket/i, ShoppingCart],
  [/eat|dining|restaurant|takeout|coffee/i, Utensils],
  [/gas|fuel|car|auto|transport/i, Car],
  [/mortgage|rent|home|house/i, House],
  [/utilit|power|electric|water|internet|phone/i, Zap],
  [/health|medical|doctor|pharm|dent/i, HeartPulse],
  [/school|tuition|kids|education/i, GraduationCap],
]

function iconFor(tx) {
  if (tx.transfer_pair_id) return ArrowLeftRight
  if (tx.amount_cents > 0) return ArrowDownLeft
  const hay = `${tx.category || ''} ${tx.payee || ''} ${tx.name || ''}`
  return ICONS.find(([re]) => re.test(hay))?.[1] || Receipt
}

function RowIcon({ icon: Icon }) {
  return (
    <span className="w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center shrink-0 bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-700 dark:text-charcoal-200" aria-hidden="true">
      <Icon className="w-[18px] h-[18px]" strokeWidth={1.75} />
    </span>
  )
}

function SectionHead({ title, allLabel, onAll }) {
  return (
    <div className="flex items-baseline justify-between gap-2 mb-0.5">
      <h2 className="section-label">{title}</h2>
      {onAll && (
        <button type="button" onClick={onAll} className="text-[13px] text-charcoal-600 dark:text-charcoal-300 hover:text-fg min-h-[44px] -my-3 px-1">
          {allLabel} ›
        </button>
      )}
    </div>
  )
}

// $412.60 with the cents a little smaller, like a banking app.
function BigMoney({ cents, currency }) {
  const text = fmtMoney(cents, currency)
  const dot = text.lastIndexOf('.')
  if (dot < 0) return <>{text}</>
  return <>{text.slice(0, dot)}<span className="text-[22px] text-charcoal-500 dark:text-charcoal-400">{text.slice(dot)}</span></>
}

function signed(cents, currency) {
  return cents > 0 ? `+${fmtMoney(cents, currency)}` : fmtMoney(cents, currency).replace('-', '−')
}

export default function MoneyHome({ book, fullRead, canEdit, caps, userName, refreshKey, onOpen, onEditTx }) {
  const currency = book.currency
  const [budgets, setBudgets] = useState(null)
  const [report, setReport] = useState(null)
  const [bills, setBills] = useState(null)
  const [forecast, setForecast] = useState(null)
  const [recent, setRecent] = useState(null)
  const month = monthStr()
  const today = isoToday()
  const accounts = (book.accounts || []).filter(a => !a.archived)
  const target = forecastDate()

  useEffect(() => {
    let alive = true
    financeApi.transactions(book.id, { limit: 5, offset: 0 })
      .then(r => { if (alive) setRecent(r.items || []) })
      .catch(() => { if (alive) setRecent([]) })
    if (!fullRead) return () => { alive = false }

    financeApi.budgetStatus(book.id, month)
      .then(s => { if (alive) setBudgets(Array.isArray(s) ? s : []) })
      .catch(() => { if (alive) setBudgets([]) })
    financeApi.monthlyReport(book.id, month)
      .then(r => { if (alive) setReport(r) })
      .catch(() => { if (alive) setReport(null) })
    financeApi.upcomingRecurring(book.id, 30)
      .then(r => { if (alive) setBills(r || { upcoming: [], missed: [] }) })
      .catch(() => { if (alive) setBills({ upcoming: [], missed: [] }) })
    if (book.balances && accounts.length > 0) {
      Promise.all(accounts.map(a => financeApi.projection(book.id, a.id, target).catch(() => null)))
        .then(list => {
          if (!alive) return
          const ok = list.filter(Boolean)
          if (ok.length === 0) { setForecast(null); return }
          setForecast({
            projected: ok.reduce((s, p) => s + p.projected_cents, 0),
            items: ok.reduce((s, p) => s + p.items.length, 0),
          })
        })
    } else {
      setForecast(null)
    }
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book.id, fullRead, refreshKey])

  const accountName = Object.fromEntries((book.accounts || []).map(a => [a.id, a.name]))
  const monthName = new Date().toLocaleDateString(undefined, { month: 'long' })
  const daysToGo = lastDayOfMonth().getDate() - new Date().getDate() + 1

  // ── Recent entries (everyone sees these; a capped viewer only their own) ──
  const recentRows = (recent || []).map(tx => {
    const isTransfer = !!tx.transfer_pair_id
    const title = isTransfer
      ? (tx.amount_cents < 0 ? `To ${tx.transfer_peer_book_name}` : `From ${tx.transfer_peer_book_name}`)
      : (tx.payee || tx.notes || (tx.amount_cents > 0 ? 'Income' : 'Expense'))
    const meta = [
      isTransfer ? tx.transfer_peer_account_name : tx.category,
      dayWords(tx.date, today),
      tx.created_by && tx.created_by !== userName ? tx.created_by : null,
    ].filter(Boolean).join(' · ')
    return (
      <button
        key={tx.id}
        type="button"
        onClick={() => onEditTx(tx)}
        className="w-full flex items-center gap-3 min-h-[52px] py-1.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
      >
        <RowIcon icon={iconFor(tx)} />
        <span className="flex-1 min-w-0">
          <span className="block text-[15px] truncate">{title}</span>
          {meta && <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{meta}</span>}
        </span>
        <span className={`text-[15px] font-medium tabular-nums whitespace-nowrap ${
          isTransfer ? 'text-charcoal-500 dark:text-charcoal-400' : tx.amount_cents > 0 ? 'text-green-700 dark:text-green-400' : ''
        }`}>
          {signed(tx.amount_cents, currency)}
        </span>
      </button>
    )
  })

  const recentSection = (
    <section>
      <SectionHead title={fullRead ? 'Recent' : 'Your entries'} allLabel="All" onAll={() => onOpen('transactions')} />
      {recent === null ? (
        <div className="h-12 card animate-pulse" />
      ) : recentRows.length === 0 ? (
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 py-3 px-0.5">Nothing added yet.</p>
      ) : recentRows}
    </section>
  )

  if (!fullRead) {
    return (
      <div className="space-y-5">
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
          This book is shared with you for adding entries.{!caps?.see_all_tx && ' You see only your own.'}
        </p>
        {recentSection}
      </div>
    )
  }

  // ── Hero: left to spend this month ──
  const limit = (budgets || []).reduce((s, b) => s + b.monthly_limit_cents, 0)
  const spentOnBudgets = (budgets || []).reduce((s, b) => s + b.spent_cents, 0)
  const hasBudgets = (budgets || []).length > 0
  const left = limit - spentOnBudgets
  const pct = limit ? Math.min(100, Math.round((spentOnBudgets / limit) * 100)) : 0
  const spentThisMonth = report ? Math.abs(report.expense_cents || 0) : 0

  const strip = []
  if (book.balances && accounts.length > 0 && typeof book.total_cents === 'number') {
    strip.push(['In the bank', fmtMoney(book.total_cents, currency), () => onOpen('overview')])
  }
  if (forecast && forecast.items > 0) {
    const label = `${new Date(`${target}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}, after bills`
    strip.push([label, `≈ ${fmtMoney(forecast.projected, currency)}`, () => onOpen('overview')])
  }
  if (report && report.income_cents > 0) {
    strip.push(['Came in', fmtMoney(report.income_cents, currency), () => onOpen('transactions')])
  }

  // ── Budgets: over first, then the fullest ──
  const budgetRows = [...(budgets || [])].sort((a, b) => b.pct - a.pct)

  // ── Bills: missed first (in red), then the next ones ──
  const billRows = [
    ...((bills?.missed || []).map(b => ({ ...b, _missed: true }))),
    ...(bills?.upcoming || []),
  ]

  const COLS = { 1: 'grid-cols-1', 2: 'grid-cols-2', 3: 'grid-cols-3' }

  return (
    <div className="grid gap-6 min-[900px]:grid-cols-2 min-[900px]:items-start">
      <div className="space-y-6 min-w-0">
        <div className="card overflow-hidden">
          <div className="px-4 pt-3.5 pb-3">
            {budgets === null ? (
              <div className="h-20 animate-pulse" />
            ) : hasBudgets ? (
              <>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
                  {left >= 0 ? `Left to spend in ${monthName}` : `Over budget in ${monthName}`}
                </p>
                <p className={`font-display text-[38px] font-semibold leading-none mt-1.5 tabular-nums tracking-[-0.01em] ${left < 0 ? 'text-red-700 dark:text-red-400' : ''}`}>
                  <BigMoney cents={Math.abs(left)} currency={currency} />
                </p>
                <div className="h-1.5 rounded-full bg-charcoal-100 dark:bg-charcoal-800 mt-3 overflow-hidden" role="img" aria-label={`${pct}% of the budget spent`}>
                  <div className={`h-full rounded-full ${left < 0 ? 'bg-red-600' : 'bg-charcoal-800 dark:bg-charcoal-300'}`} style={{ width: `${pct}%` }} />
                </div>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-1.5">
                  {fmtMoney(spentOnBudgets, currency)} of {fmtMoney(limit, currency)} budget spent · {daysToGo} day{daysToGo === 1 ? '' : 's'} to go
                </p>
              </>
            ) : (
              <>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Spent in {monthName}</p>
                <p className="font-display text-[38px] font-semibold leading-none mt-1.5 tabular-nums tracking-[-0.01em]">
                  <BigMoney cents={spentThisMonth} currency={currency} />
                </p>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-2">
                  {daysToGo} day{daysToGo === 1 ? '' : 's'} to go
                  {canEdit && (
                    <>
                      {' · '}
                      <button type="button" onClick={() => onOpen('budgets')} className="underline underline-offset-2 hover:text-fg">
                        Set monthly budgets to see what&apos;s left
                      </button>
                    </>
                  )}
                </p>
              </>
            )}
          </div>
          {strip.length > 0 && (
            <div className={`grid ${COLS[strip.length]} border-t border-charcoal-200 dark:border-charcoal-800 text-center bg-charcoal-50/60 dark:bg-charcoal-950/40`}>
              {strip.map(([label, value, onClick], i) => (
                <button
                  key={label}
                  type="button"
                  onClick={onClick}
                  className={`py-2.5 px-1 min-w-0 hover:bg-charcoal-100/60 dark:hover:bg-charcoal-800/40 transition-colors ${i > 0 ? 'border-l border-charcoal-200 dark:border-charcoal-800' : ''}`}
                >
                  <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{label}</span>
                  <span className="block text-[15px] font-semibold tabular-nums truncate">{value}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {hasBudgets && (
          <section>
            <SectionHead title="Budgets" allLabel={`All ${budgetRows.length}`} onAll={() => onOpen('budgets')} />
            {budgetRows.slice(0, PREVIEW).map(b => {
              const over = b.spent_cents > b.monthly_limit_cents
              return (
                <button
                  key={b.category}
                  type="button"
                  onClick={() => onOpen('budgets')}
                  className="w-full block text-left pt-2 pb-2.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
                >
                  <span className="flex justify-between items-baseline gap-2">
                    <span className="text-[15px] truncate">{b.category || 'Uncategorized'}</span>
                    <span className={`text-[15px] font-medium tabular-nums whitespace-nowrap ${over ? 'text-red-700 dark:text-red-400' : ''}`}>
                      {fmtMoney(b.spent_cents, currency).replace(/\.00$/, '')}{' '}
                      <span className="text-[13px] font-normal text-charcoal-500 dark:text-charcoal-400">
                        of {fmtMoney(b.monthly_limit_cents, currency).replace(/\.00$/, '')}
                        {over && ` · ${fmtMoney(b.spent_cents - b.monthly_limit_cents, currency).replace(/\.00$/, '')} over`}
                      </span>
                    </span>
                  </span>
                  <span className="block h-[5px] rounded-full bg-charcoal-100 dark:bg-charcoal-800 mt-1.5 overflow-hidden">
                    <span className={`block h-full rounded-full ${over ? 'bg-red-600' : 'bg-charcoal-700 dark:bg-charcoal-300'}`} style={{ width: `${Math.min(100, b.pct)}%` }} />
                  </span>
                </button>
              )
            })}
          </section>
        )}
      </div>

      <div className="space-y-6 min-w-0">
        {billRows.length > 0 && (
          <section>
            <SectionHead title="Bills coming up" allLabel={`All ${billRows.length}`} onAll={() => onOpen('recurring')} />
            {billRows.slice(0, PREVIEW).map(b => {
              const late = b._missed || (b.next_due && b.next_due < today)
              const n = b.next_due ? daysBetween(today, b.next_due) : null
              const when = b.next_due ? (n !== null && n >= 7 ? new Date(`${b.next_due}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' }) : dayWords(b.next_due, today)) : ''
              return (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => onOpen('recurring')}
                  className="w-full flex items-center gap-3 min-h-[52px] py-1.5 px-0.5 border-b border-charcoal-200 dark:border-charcoal-800 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
                >
                  <RowIcon icon={b.amount_cents > 0 ? ArrowDownLeft : (ICONS.find(([re]) => re.test(`${b.name} ${b.category || ''}`))?.[1] || CalendarClock)} />
                  <span className="flex-1 min-w-0">
                    <span className="block text-[15px] truncate">{b.name}</span>
                    <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">
                      {when && <span className={late ? 'text-red-600 dark:text-red-400' : ''}>{b._missed ? `Missed ${when.toLowerCase()}` : when}</span>}
                      {[accountName[b.account_id], b.autopay && 'autopay'].filter(Boolean).map(x => ` · ${x}`).join('')}
                    </span>
                  </span>
                  <span className={`text-[15px] font-medium tabular-nums whitespace-nowrap ${b.amount_cents > 0 ? 'text-green-700 dark:text-green-400' : ''}`}>
                    {b.amount_cents > 0 ? `+${fmtMoney(b.amount_cents, currency)}` : fmtMoney(Math.abs(b.amount_cents), currency)}
                  </span>
                </button>
              )
            })}
          </section>
        )}

        {recentSection}
      </div>
    </div>
  )
}
