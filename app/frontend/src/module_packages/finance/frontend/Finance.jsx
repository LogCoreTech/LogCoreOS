import { useEffect, useRef, useState } from 'react'
import {
  Archive, ArchiveRestore, BookPlus, ChevronDown, ChevronLeft, LineChart, ListChecks, MoreHorizontal,
  Plus, Landmark, Repeat, Settings, Trash2, Wallet,
} from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import SelectCheckbox from '../../../components/SelectCheckbox'
import BulkActionBar from '../../../components/BulkActionBar'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import useBulkSelect from '../../../lib/useBulkSelect'
import { useToast } from '../../../lib/toast'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { finance as financeApi } from './api'
import { get } from '../../../lib/api'
import { useAuth } from '../../../lib/auth'
import { isParent } from '../../../lib/familyScope'
import TransactionModal from './TransactionModal'
import TransferEditModal from './TransferEditModal'
import BookSettings from './BookSettings'
import SimpleFinPanel from './SimpleFinPanel'
import BudgetsPanel from './BudgetsPanel'
import RecurringPanel from './RecurringPanel'
import MoneyHome from './MoneyHome'
import { fmtMoney, monthStr } from '../../../components/finance/money'
import ConfirmDialog from '../../../components/ConfirmDialog'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'

// Money (module redesign, 2026-11-30, mockups/money.html). The page opens on
// one summary ("home": left to spend this month, budgets, bills coming up,
// recent entries, see MoneyHome.jsx). The four older views stay one tap away
// ("All ›" links and the ⋯ menu): the full transaction list, budgets, bills
// and planned items, and accounts with the balance forecast. Bank, book
// settings, archived books, a new book and the trash live in the ⋯ menu;
// "Add expense" is the one filled button.

const SUBVIEWS = {
  overview: 'Accounts and forecast',
  transactions: 'All transactions',
  budgets: 'Budgets',
  recurring: 'Bills and planned',
}

export default function Finance() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [books, setBooks] = useState([])
  const [activeId, setActiveId] = useState(searchParams.get('book') || null)
  const [view, setView] = useState(SUBVIEWS[searchParams.get('view')] ? searchParams.get('view') : 'home')
  const [loading, setLoading] = useState(true)
  const [refreshKey, setRefreshKey] = useState(0)
  const [showNewBook, setShowNewBook] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [showBank, setShowBank] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [bookPickerOpen, setBookPickerOpen] = useState(false)
  const [txModal, setTxModal] = useState(null) // null | {tx: null|obj}
  const [transferModal, setTransferModal] = useState(null) // null | {tx: obj}
  const [showArchived, setShowArchived] = useState(false)
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }

  const isAdmin = user?.role === 'admin'
  // Parents make books (their own, the family's, or a kid's); a kid only adds expenses.
  const canMakeBooks = isParent(user)
  const active = books.find(b => b.id === activeId) || books[0] || null
  const canEdit = active?._access === 'edit'
  const isContribute = active?._access === 'contribute'
  const caps = active?._caps || {}
  const canAddTx = canEdit || (isContribute && (caps.add || []).length > 0)
  // Contribute viewers without see_balances can't read reports, budgets or
  // the forecast (the server refuses them); they get their own entries only.
  const fullRead = !isContribute || !!caps.see_balances

  async function load(keepActive = true) {
    setLoading(true)
    try {
      const list = await financeApi.listBooks(showArchived)
      const arr = Array.isArray(list) ? list : []
      setBooks(arr)
      if (!keepActive || !arr.some(b => b.id === activeId)) {
        let next = arr.find(b => !b.archived)?.id || arr[0]?.id || null
        // Only consult the server-remembered last book absent an explicit
        // ?book= deep link — that link (already captured into activeId at
        // mount, handled above) always wins.
        if (!searchParams.get('book')) {
          try {
            const prefs = await financeApi.getPrefs()
            if (prefs?.last_book_id && arr.some(b => b.id === prefs.last_book_id)) {
              next = prefs.last_book_id
            }
          } catch { /* ignore — keep the default fallback */ }
        }
        setActiveId(next)
      }
    } catch {
      setBooks([])
    } finally {
      setLoading(false)
      setRefreshKey(k => k + 1)
    }
  }

  useEffect(() => { load(true) }, [showArchived]) // eslint-disable-line react-hooks/exhaustive-deps
  // Consume deep-link params (?book=&view=) — also fires when a bell action
  // navigates here while the page is already mounted.
  useEffect(() => {
    const bookParam = searchParams.get('book')
    const viewParam = searchParams.get('view')
    if (!bookParam && !viewParam) return
    if (bookParam) setActiveId(bookParam)
    if (viewParam) setView(SUBVIEWS[viewParam] ? viewParam : 'home')
    setSearchParams({}, { replace: true })
  }, [searchParams]) // eslint-disable-line react-hooks/exhaustive-deps

  // Command palette / + New "New transaction". Waits for a real book to
  // resolve first — TransactionModal always needs an active book.
  useEffect(() => {
    if (searchParams.get('create') !== '1' || !active) return
    setTxModal({ tx: null })
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, active]) // eslint-disable-line react-hooks/exhaustive-deps

  function selectBook(id) {
    setActiveId(id)
    setView('home')
    financeApi.setLastBook(id).catch(() => { /* non-fatal — just a UX nicety */ })
  }

  async function unarchiveBook() {
    try {
      await financeApi.updateBook(active.id, { archived: false })
      load(true)
    } catch { /* surfaced by reload */ }
  }

  // A row tapped on the summary: open it the way the full list would.
  function editTx(tx) {
    const editable = canEdit || (isContribute && caps.edit_own && tx.created_by === user?.name)
    if (!editable) return
    if (tx.transfer_pair_id) setTransferModal({ tx })
    else setTxModal({ tx })
  }

  function menuDo(fn) { setMenuOpen(false); fn() }

  const pull = usePullToRefresh(() => load(true))
  const bookLabel = active ? `${active.icon ? `${active.icon} ` : ''}${active.name}${active._owner === 'household' ? ' 🏠' : ''}${active.archived ? ' (archived)' : ''}` : ''

  return (
    <div className="w-full max-w-3xl min-[900px]:max-w-5xl mx-auto space-y-5 overflow-x-hidden">
      <PullToRefreshIndicator {...pull} />

      {/* Header: title, the book (quietly), ⋯ and the one filled action */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="min-w-0">
          <span className="flex items-center gap-2 min-w-0">
            <h1 className="page-title leading-tight">Money</h1>
            <HelpButton section="finance" />
          </span>
          {active && (books.length > 1 ? (
            <button
              type="button"
              onClick={() => setBookPickerOpen(true)}
              className="inline-flex items-center gap-1 min-h-[32px] -ml-1 px-1 rounded-md text-[13px] text-charcoal-500 dark:text-charcoal-400 hover:text-fg hover:bg-charcoal-100 dark:hover:bg-charcoal-800 transition-colors max-w-full"
              aria-label={`Book: ${active.name}. Switch book`}
            >
              <span className="truncate">{bookLabel}</span>
              <ChevronDown className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
            </button>
          ) : (
            <p className="text-[13px] text-charcoal-500 dark:text-charcoal-400 truncate">{bookLabel}</p>
          ))}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button onClick={() => setMenuOpen(true)} aria-label="More" title="More" className="btn-icon w-11 h-11">
            <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
          </button>
          {active && canAddTx && !active.archived && (
            <button onClick={() => setTxModal({ tx: null })} className="btn-primary h-11 px-4 whitespace-nowrap">
              <Plus className="w-4 h-4" strokeWidth={2} />Add expense
            </button>
          )}
          {!loading && books.length === 0 && canMakeBooks && (
            <button onClick={() => setShowNewBook(true)} className="btn-primary h-11 px-4 whitespace-nowrap">
              <Plus className="w-4 h-4" strokeWidth={2} />New book
            </button>
          )}
        </div>
      </div>

      {active?.archived && (
        <div className="callout flex items-center justify-between gap-3 flex-wrap text-sm">
          <span>This book is archived.</span>
          {canEdit && <button onClick={unarchiveBook} className="btn-secondary btn-sm">Unarchive</button>}
        </div>
      )}

      {loading && !active ? (
        <div className="space-y-3">{[1, 2].map(i => <div key={i} className="h-24 card animate-pulse" />)}</div>
      ) : !active ? (
        <div className="card p-8 text-center text-charcoal-500 dark:text-charcoal-400">
          <p className="text-4xl mb-2">💵</p>
          <p className="mb-1">No books yet.</p>
          <p className="text-sm">Create a book to start tracking money — every book has its own accounts, categories and reports.</p>
        </div>
      ) : view === 'home' ? (
        <MoneyHome
          book={active}
          fullRead={fullRead}
          canEdit={canEdit}
          caps={caps}
          userName={user?.name}
          refreshKey={refreshKey}
          onOpen={setView}
          onEditTx={editTx}
        />
      ) : (
        <>
          <div className="flex items-center gap-2 -mt-2">
            <button onClick={() => setView('home')} className="btn-ghost -ml-3 h-11">
              <ChevronLeft className="w-4 h-4" strokeWidth={1.75} />Money
            </button>
            <h2 className="text-[15px] font-semibold truncate">{SUBVIEWS[view]}</h2>
          </div>
          {view === 'overview' && (
            <OverviewView book={active} canEdit={canEdit} onAddTx={() => setTxModal({ tx: null })} onAddAccount={() => setShowSettings(true)} />
          )}
          {view === 'transactions' && (
            <TransactionsView
              book={active}
              canEdit={canEdit}
              contribute={isContribute ? { caps, userName: user?.name } : null}
              onEdit={tx => setTxModal({ tx })}
              onEditTransfer={tx => setTransferModal({ tx })}
            />
          )}
          {view === 'budgets' && <BudgetsPanel key={active.id} book={active} canEdit={canEdit} />}
          {view === 'recurring' && <RecurringPanel key={active.id} book={active} canEdit={canEdit} />}
        </>
      )}

      {/* ⋯ menu: the full views, the bank, book settings, archived books, a new book, the trash */}
      <Sheet open={menuOpen} onClose={() => setMenuOpen(false)} title="Money menu" anchor="right">
        {active && (
          <div className="px-2 py-2">
            <p className="section-label px-3 pt-1 pb-1.5">This book</p>
            <SheetRow icon={<ListChecks className="w-5 h-5" strokeWidth={1.75} />} label="All transactions" active={view === 'transactions'} onClick={() => menuDo(() => setView('transactions'))} />
            {fullRead && (
              <>
                <SheetRow icon={<Wallet className="w-5 h-5" strokeWidth={1.75} />} label="Budgets" active={view === 'budgets'} onClick={() => menuDo(() => setView('budgets'))} />
                <SheetRow icon={<Repeat className="w-5 h-5" strokeWidth={1.75} />} label="Bills and planned" active={view === 'recurring'} onClick={() => menuDo(() => setView('recurring'))} />
              </>
            )}
            <SheetRow icon={<LineChart className="w-5 h-5" strokeWidth={1.75} />} label="Accounts and forecast" active={view === 'overview'} onClick={() => menuDo(() => setView('overview'))} />
            {canEdit && !active.archived && (
              <SheetRow icon={<Settings className="w-5 h-5" strokeWidth={1.75} />} label="Book settings" hint="Accounts, categories, sharing, CSV import" onClick={() => menuDo(() => setShowSettings(true))} />
            )}
            {active.archived && canEdit && (
              <SheetRow icon={<ArchiveRestore className="w-5 h-5" strokeWidth={1.75} />} label="Unarchive this book" onClick={() => menuDo(unarchiveBook)} />
            )}
          </div>
        )}
        <div className="px-2 py-2 border-t border-charcoal-200 dark:border-charcoal-800">
          <SheetRow icon={<Landmark className="w-5 h-5" strokeWidth={1.75} />} label="Bank" hint="Link bank accounts to this app" onClick={() => menuDo(() => setShowBank(true))} />
          <SheetRow
            icon={<Archive className="w-5 h-5" strokeWidth={1.75} />}
            label={showArchived ? 'Hide archived books' : 'Show archived books'}
            onClick={() => menuDo(() => setShowArchived(s => !s))}
          />
          {/* Books are tucked away (owner, 2026-11-30: keep them, "it won't be needed likely"). */}
          {canMakeBooks && books.length > 0 && (
            <SheetRow icon={<BookPlus className="w-5 h-5" strokeWidth={1.75} />} label="New book" hint="Start another money book" onClick={() => menuDo(() => setShowNewBook(true))} />
          )}
          <SheetRow icon={<Trash2 className="w-5 h-5" strokeWidth={1.75} />} label="Trash" onClick={() => menuDo(() => navigate('/trash?module=finance'))} />
        </div>
      </Sheet>

      {/* Book picker (only when there is more than one book) */}
      <Sheet open={bookPickerOpen} onClose={() => setBookPickerOpen(false)} title="Books" anchor="right">
        <div className="px-2 py-2">
          <p className="section-label px-3 pt-1 pb-1.5">Books</p>
          {books.map(b => (
            <SheetRow
              key={b.id}
              icon={<span className="text-lg leading-none">{b.icon || '💰'}</span>}
              label={`${b.name}${b._owner === 'household' ? ' 🏠' : ''}`}
              hint={b.archived ? 'Archived' : undefined}
              active={active?.id === b.id}
              onClick={() => { setBookPickerOpen(false); selectBook(b.id) }}
            />
          ))}
        </div>
      </Sheet>

      {showNewBook && (
        <NewBookModal
          onClose={() => setShowNewBook(false)}
          onCreated={book => { setShowNewBook(false); selectBook(book.id); load() }}
        />
      )}
      {showBank && (
        <SimpleFinPanel
          books={books}
          isAdmin={isAdmin}
          onClose={() => { setShowBank(false); load() }}
        />
      )}
      {showSettings && active && (
        <BookSettings
          book={active}
          onClose={() => setShowSettings(false)}
          onChanged={() => { setShowSettings(false); load() }}
          onDeletedBook={() => { setShowSettings(false); setActiveId(null); load(false) }}
        />
      )}
      {txModal && active && (
        <TransactionModal
          key={txModal.tx?.id || 'new'}
          book={active}
          tx={txModal.tx}
          allowedKinds={canEdit ? ['expense', 'income', 'transfer'] : (caps.add || [])}
          allBooks={books}
          onClose={() => setTxModal(null)}
          onSaved={() => { setTxModal(null); load() }}
          onSavedKeepOpen={() => load()}
          onDeleted={() => { setTxModal(null); load() }}
        />
      )}
      {transferModal && active && (
        <TransferEditModal
          key={transferModal.tx.id}
          book={active}
          tx={transferModal.tx}
          onClose={() => setTransferModal(null)}
          onSaved={() => { setTransferModal(null); load() }}
          onDeleted={() => { setTransferModal(null); load() }}
        />
      )}

      {confirmState && (
        <ConfirmDialog
          title={confirmState.title}
          message={confirmState.message}
          danger={confirmState.danger}
          confirmLabel={confirmState.confirmLabel}
          onConfirm={confirmState.onConfirm}
          onCancel={() => setConfirmState(null)}
        />
      )}

    </div>
  )
}

function plusDays(days) {
  const d = new Date(Date.now() + days * 86400000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function OverviewView({ book, canEdit, onAddTx, onAddAccount }) {
  const [report, setReport] = useState(null)
  const [projAccount, setProjAccount] = useState('')
  const [projDate, setProjDate] = useState(plusDays(30))
  const [projection, setProjection] = useState(null)

  useEffect(() => {
    let alive = true
    financeApi.monthlyReport(book.id, monthStr())
      .then(r => { if (alive) setReport(r) })
      .catch(() => { if (alive) setReport(null) })
    return () => { alive = false }
  }, [book.id])

  const projTarget = projAccount || (book.accounts || []).find(a => !a.archived)?.id || ''
  useEffect(() => {
    if (!projTarget || !projDate) { setProjection(null); return }
    let alive = true
    financeApi.projection(book.id, projTarget, projDate)
      .then(p => { if (alive) setProjection(p) })
      .catch(() => { if (alive) setProjection(null) })
    return () => { alive = false }
  }, [book.id, projTarget, projDate])

  const accounts = (book.accounts || []).filter(a => !a.archived)
  const topExpenses = (report?.categories || [])
    .filter(c => c.expense_cents < 0)
    .slice(0, 5)

  return (
    <div className="space-y-4">
      {/* Balance summary */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-3 gap-2">
          <h2 className="section-label">
            {book._owner === 'household' ? 'Family balance' : 'Balance'}
          </h2>
          <div className="flex items-center gap-2 min-w-0">
            {canEdit && <button onClick={onAddAccount} className="pill shrink-0">＋ Account</button>}
            <span className="text-xl font-bold tabular-nums truncate">{fmtMoney(book.total_cents, book.currency)}</span>
          </div>
        </div>
        {accounts.length === 0 ? (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
            No accounts yet.{canEdit && ' Add a bank or cash account with ＋ Account above.'}
            {book._owner && canEdit && ' Bank-linked accounts on shared books are admin-managed.'}
          </p>
        ) : !book.balances ? (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
            Balances aren&apos;t visible with your access — you can still submit entries.
          </p>
        ) : (
          <div className="space-y-2">
            {accounts.map(a => (
              <div key={a.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="flex items-center gap-2 min-w-0">
                  <span className="truncate">{a.name}</span>
                  <span className="badge bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-600 dark:text-charcoal-300 capitalize shrink-0">{a.type}</span>
                </span>
                <span className="font-medium tabular-nums shrink-0">{fmtMoney(book.balances?.[a.id], book.currency)}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* This month */}
      <div className="card p-5">
        <div className="flex items-center justify-between gap-2 flex-wrap mb-3">
          <h2 className="section-label">This month</h2>
          {canEdit && <button onClick={onAddTx} className="pill">＋ Add transaction</button>}
        </div>
        {!report ? (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400">No data yet.</p>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-3 text-center mb-4 tabular-nums">
              <div>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Income</p>
                <p className="font-semibold text-green-600 dark:text-green-400">{fmtMoney(report.income_cents, book.currency)}</p>
              </div>
              <div>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Expenses</p>
                <p className="font-semibold text-red-500 dark:text-red-400">{fmtMoney(report.expense_cents, book.currency)}</p>
              </div>
              <div>
                <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Net</p>
                <p className={`font-semibold ${report.net_cents >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-500 dark:text-red-400'}`}>
                  {fmtMoney(report.net_cents, book.currency)}
                </p>
              </div>
            </div>
            {topExpenses.length > 0 && (
              <div className="space-y-1.5">
                {topExpenses.map(c => (
                  <div key={c.category || '(uncategorized)'} className="flex items-center justify-between gap-2 text-sm">
                    <span className="text-charcoal-600 dark:text-charcoal-300 truncate">{c.category || 'Uncategorized'}</span>
                    <span className="tabular-nums shrink-0">{fmtMoney(c.expense_cents, book.currency)}</span>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>

      {/* Projected balance (hidden when balances are capped away server-side) */}
      {accounts.length > 0 && book.balances && (
        <div className="card p-5">
          <h2 className="section-label mb-3">
            Projected balance
          </h2>
          <div className="flex gap-2 flex-wrap items-center mb-3">
            <select className="input w-40" value={projTarget} onChange={e => setProjAccount(e.target.value)}>
              {accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
            <span className="text-sm text-charcoal-500 dark:text-charcoal-400">on</span>
            <input type="date" className="input w-40" value={projDate} onChange={e => setProjDate(e.target.value)} />
          </div>
          {!projection ? (
            <p className="text-sm text-charcoal-500 dark:text-charcoal-400">
              Projection = today&apos;s balance + recurring bills/income + planned items up to that date.
            </p>
          ) : (
            <>
              <div className="flex items-baseline justify-between gap-2 flex-wrap mb-2 tabular-nums">
                <span className="text-sm text-charcoal-500 dark:text-charcoal-400">
                  {fmtMoney(projection.current_cents, book.currency)} today →
                </span>
                <span className={`text-xl font-bold ${projection.projected_cents < 0 ? 'text-red-500' : ''}`}>
                  {fmtMoney(projection.projected_cents, book.currency)}
                </span>
              </div>
              {projection.items.length === 0 ? (
                <p className="text-xs text-charcoal-400 dark:text-charcoal-500">
                  Nothing scheduled before then — add recurring bills or planned items to shape the forecast.
                </p>
              ) : (
                <div className="space-y-1">
                  {projection.items.map((i, idx) => (
                    <div key={idx} className="flex items-center justify-between gap-2 text-xs text-charcoal-500 dark:text-charcoal-400">
                      <span className="min-w-0 truncate">{i.date} · {i.name}{i.source === 'planned' ? ' (planned)' : ''}</span>
                      <span className={`tabular-nums shrink-0 ${i.amount_cents > 0 ? 'text-green-600 dark:text-green-400' : ''}`}>
                        {fmtMoney(i.amount_cents, book.currency)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}

function TransactionsView({ book, canEdit, contribute, onEdit, onEditTransfer }) {
  const rowEditable = tx =>
    canEdit ||
    (contribute && contribute.caps?.edit_own && tx.created_by === contribute.userName)
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [q, setQ] = useState('')
  const [account, setAccount] = useState('')
  const [category, setCategory] = useState('__all')
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const bulkSelect = useBulkSelect()
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false)
  const [bulkDeleting, setBulkDeleting] = useState(false)
  const toast = useToast()
  const LIMIT = 100

  async function handleBulkDelete() {
    setConfirmBulkDelete(false)
    setBulkDeleting(true)
    try {
      const result = await financeApi.bulkDeleteTransactions(book.id, [...bulkSelect.selected])
      // Removed locally rather than re-fetching the whole page from the
      // server — this view's own load effect is keyed on
      // [book.id, q, account, category, offset], none of which change on a
      // delete, so it wouldn't refire on its own.
      if (result.deleted?.length) {
        setItems(prev => prev.filter(tx => !result.deleted.includes(tx.id)))
        setTotal(t => Math.max(0, t - result.deleted.length))
      }
      if (result.failed?.length) {
        toast.error(`${result.deleted.length} deleted, ${result.failed.length} couldn't be deleted.`)
      } else {
        toast.success(`${result.deleted.length} transaction${result.deleted.length === 1 ? '' : 's'} deleted`)
      }
      bulkSelect.stop()
    } catch (err) {
      toast.error(err.message || 'Bulk delete failed.')
    } finally {
      setBulkDeleting(false)
    }
  }

  useEffect(() => {
    let alive = true
    setLoading(true)
    const opts = { limit: LIMIT, offset }
    if (q) opts.q = q
    if (account) opts.account = account
    if (category !== '__all') opts.category = category
    financeApi.transactions(book.id, opts)
      .then(r => {
        if (!alive) return
        if (offset === 0) setItems(r.items)
        else setItems(prev => [...prev, ...r.items])
        setTotal(r.total)
      })
      .catch(() => { if (alive) { setItems([]); setTotal(0) } })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [book.id, q, account, category, offset])

  useEffect(() => { setOffset(0) }, [book.id, q, account, category])

  const accountName = Object.fromEntries((book.accounts || []).map(a => [a.id, a.name]))

  return (
    <div className="space-y-3">
      <div className="flex gap-2 flex-wrap items-center">
        <input
          className="input flex-1 min-w-[8rem]" placeholder="Search payee or notes…"
          value={q} onChange={e => setQ(e.target.value)}
        />
        <select className="input w-32" value={account} onChange={e => setAccount(e.target.value)}>
          <option value="">All accounts</option>
          {(book.accounts || []).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <select className="input w-36" value={category} onChange={e => setCategory(e.target.value)}>
          <option value="__all">All categories</option>
          <option value="">Uncategorized</option>
          {(book.categories || []).map(c => <option key={c.name} value={c.name}>{c.name}</option>)}
        </select>
        <button
          onClick={() => (bulkSelect.active ? bulkSelect.stop() : bulkSelect.setActive(true))}
          className="btn-ghost md:hidden"
        >
          {bulkSelect.active ? 'Cancel' : 'Select'}
        </button>
      </div>

      <BulkActionBar
        count={bulkSelect.count}
        onCancel={bulkSelect.stop}
        actions={[
          { label: 'Delete', variant: 'danger', busy: bulkDeleting, onClick: () => setConfirmBulkDelete(true) },
        ]}
      />

      {contribute && !contribute.caps?.see_all_tx && (
        <p className="text-[11px] text-charcoal-400 dark:text-charcoal-500">
          Shared with you for submitting entries — you see only your own.
        </p>
      )}

      {loading && items.length === 0 ? (
        <div className="space-y-2">{[1, 2, 3].map(i => <div key={i} className="h-12 card animate-pulse" />)}</div>
      ) : items.length === 0 ? (
        <div className="card p-8 text-center text-charcoal-500 dark:text-charcoal-400">
          <p>No transactions{q || account || category !== '__all' ? ' match these filters' : ' yet'}.</p>
        </div>
      ) : (
        <div className="card">
          {items.map(tx => {
            const isTransfer = !!tx.transfer_pair_id
            const editable = rowEditable(tx)
            // Transfer legs are edited/deleted from the Transfer only (see
            // _reject_transfer_leg server-side) — never individually
            // selectable for bulk delete either.
            const selectable = editable && !isTransfer
            return (
              <div
                key={tx.id}
                className="row"
              >
                {selectable && (
                  <SelectCheckbox
                    checked={bulkSelect.isSelected(tx)}
                    onChange={() => bulkSelect.toggle(tx)}
                    label={`Select ${tx.payee || tx.notes || tx.date} transaction`}
                    className={bulkSelect.active ? 'inline-flex' : 'hidden md:inline-flex'}
                  />
                )}
                {/* Nested inside the row's own div (not a <button> root) so the
                    checkbox above stays valid, non-nested-interactive HTML. */}
                <button
                  onClick={() => editable && (isTransfer ? onEditTransfer(tx) : onEdit(tx))}
                  disabled={!editable}
                  className="flex-1 min-w-0 flex items-center gap-3 text-left disabled:cursor-default"
                >
                  <div className="flex-1 min-w-0">
                    <p className="text-sm truncate">
                      {isTransfer
                        ? `⇄ ${tx.amount_cents < 0 ? `To ${tx.transfer_peer_book_name}` : `From ${tx.transfer_peer_book_name}`}`
                        : (tx.payee || tx.notes || (tx.amount_cents > 0 ? 'Income' : 'Expense'))}
                    </p>
                    <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
                      {tx.date} · {accountName[tx.account_id] || 'Unknown account'}
                      {isTransfer ? ` · ${tx.transfer_peer_account_name}` : (tx.category ? ` · ${tx.category}` : '')}
                    </p>
                  </div>
                  <span className={`font-medium text-sm tabular-nums shrink-0 ${isTransfer ? 'text-charcoal-500 dark:text-charcoal-400' : tx.amount_cents > 0 ? 'text-green-600 dark:text-green-400' : ''}`}>
                    {fmtMoney(tx.amount_cents, book.currency)}
                  </span>
                </button>
              </div>
            )
          })}
        </div>
      )}

      {items.length < total && (
        <button onClick={() => setOffset(offset + LIMIT)} className="btn-ghost w-full">
          Load more ({total - items.length} left)
        </button>
      )}

      {confirmBulkDelete && (
        <ConfirmDialog
          title="Delete selected transactions?"
          message={`${bulkSelect.count} transaction${bulkSelect.count === 1 ? '' : 's'} will be moved to Trash and can be restored within 30 days.`}
          danger
          confirmLabel="Delete"
          onConfirm={handleBulkDelete}
          onCancel={() => setConfirmBulkDelete(false)}
        />
      )}
    </div>
  )
}

function NewBookModal({ onClose, onCreated }) {
  const [name, setName] = useState('')
  const [icon, setIcon] = useState('💰')
  // 'mine' | 'family' | a kid's account name
  const [forWhom, setForWhom] = useState('mine')
  const [kids, setKids] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const cardRef = useRef(null)
  useEscapeToClose(onClose)
  useFocusTrap(cardRef)
  useScrollLock()

  useEffect(() => {
    get('/family/members').then(list => setKids((list || []).filter(m => m.role === 'kid'))).catch(() => {})
  }, [])

  async function submit(e) {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const body = { name, icon }
      if (forWhom === 'family') body.pool = true
      else if (forWhom !== 'mine') body.for_user = forWhom
      const book = await financeApi.createBook(body)
      onCreated(book)
    } catch (err) {
      setError(err.message || 'Could not create book')
      setBusy(false)
    }
  }

  const hint = forWhom === 'mine'
    ? 'Private to you: nobody else sees it.'
    : forWhom === 'family'
      ? 'The family book: every parent can see and change it. Kids and guests can’t see it.'
      : `${forWhom}’s own book: they can add their spending; parents can see it and add money.`

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card max-w-sm p-5">
        <h3 className="font-semibold text-lg mb-4">New book</h3>
        <form onSubmit={submit} className="space-y-3">
          <div className="grid grid-cols-[1fr_4rem] gap-2">
            <div>
              <label className="block text-sm font-medium mb-1">Name</label>
              <input className="input" value={name} onChange={e => setName(e.target.value)} maxLength={80} autoFocus
                placeholder="Family budget" required />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Icon</label>
              <input className="input text-center" value={icon} onChange={e => setIcon(e.target.value)} maxLength={8} />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" htmlFor="new-book-for">Whose book?</label>
            <select id="new-book-for" className="input" value={forWhom} onChange={e => setForWhom(e.target.value)}>
              <option value="mine">Mine</option>
              <option value="family">The family&apos;s</option>
              {kids.map(k => <option key={k.name} value={k.name}>{k.name}&apos;s (kid)</option>)}
            </select>
          </div>
          <p className="text-[11px] text-charcoal-400 dark:text-charcoal-500">{hint}</p>
          {error && <p className="text-sm text-red-500">{error}</p>}
          <div className="flex gap-2 pt-1">
            <button type="button" onClick={onClose} disabled={busy} className="btn-secondary flex-1">Cancel</button>
            <button type="submit" disabled={busy || !name.trim()} className="btn-primary flex-1">
              {busy ? 'Creating…' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
