import { useState, useRef } from 'react'
import { finance as financeApi } from './api'
import { fmtMoney, toCents } from '../../../components/finance/money'
import ConfirmDialog from '../../../components/ConfirmDialog'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

const ACCOUNT_TYPES = ['checking', 'savings', 'credit', 'cash', 'other']
export default function BookSettings({ book, onClose, onChanged, onDeletedBook }) {
  const [name, setName] = useState(book.name)
  const [icon, setIcon] = useState(book.icon || '💰')
  const [currency, setCurrency] = useState(book.currency || 'USD')
  const [categories, setCategories] = useState(book.categories || [])
  const [newCat, setNewCat] = useState('')
  const [newCatKind, setNewCatKind] = useState('expense')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // Accounts operate instantly against the API; local copy mirrors server state
  const [accounts, setAccounts] = useState(book.accounts || [])
  const [newAcct, setNewAcct] = useState({ name: '', type: 'checking', opening: '' })
  // CSV import
  const [csvFile, setCsvFile] = useState(null)
  const [csvPreview, setCsvPreview] = useState(null)
  const [csvMap, setCsvMap] = useState({ date_col: '', amount_col: '', payee_col: '', notes_col: '', date_format: '', invert_amounts: false, account_id: '' })
  const [csvResult, setCsvResult] = useState(null)
  const [csvBusy, setCsvBusy] = useState(false)
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const cardRef = useRef(null)
  useEscapeToClose(onClose)
  useFocusTrap(cardRef)
  useScrollLock()

  async function pickCsv(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setCsvFile(file); setCsvPreview(null); setCsvResult(null); setError('')
    try {
      const p = await financeApi.csvPreview(book.id, file)
      setCsvPreview(p)
      const lower = p.headers.map(h => h.toLowerCase())
      setCsvMap(m => ({
        ...m,
        date_col: p.headers[lower.findIndex(h => h.includes('date'))] || '',
        amount_col: p.headers[lower.findIndex(h => h.includes('amount'))] || '',
        payee_col: p.headers[lower.findIndex(h => h.includes('desc') || h.includes('payee') || h.includes('merchant'))] || '',
        account_id: accounts.find(a => !a.archived)?.id || '',
      }))
    } catch (err) {
      setError(err.message || 'Could not read that CSV')
      setCsvFile(null)
    }
  }

  async function importCsv() {
    if (!csvFile || !csvMap.date_col || !csvMap.amount_col || !csvMap.account_id) {
      setError('Pick the date column, amount column and target account.'); return
    }
    setCsvBusy(true); setError(''); setCsvResult(null)
    try {
      const r = await financeApi.csvCommit(book.id, csvFile, csvMap)
      setCsvResult(r)
    } catch (err) {
      setError(err.message || 'Import failed')
    } finally {
      setCsvBusy(false)
    }
  }

  async function saveBook() {
    setError(''); setBusy(true)
    try {
      await financeApi.updateBook(book.id, {
        name, icon, currency, categories,
      })
      onChanged()
    } catch (err) {
      setError(err.message || 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  function addCategory() {
    const trimmed = newCat.trim()
    if (!trimmed) return
    if (categories.some(c => c.name.toLowerCase() === trimmed.toLowerCase())) {
      setError('That category already exists.'); return
    }
    setCategories([...categories, { name: trimmed, kind: newCatKind }])
    setNewCat(''); setError('')
  }

  async function addAccount() {
    const trimmed = newAcct.name.trim()
    if (!trimmed) return
    const opening = newAcct.opening ? toCents(newAcct.opening) : 0
    if (Number.isNaN(opening)) { setError('Opening balance must be a number.'); return }
    setError(''); setBusy(true)
    try {
      const created = await financeApi.addAccount(book.id, {
        name: trimmed, type: newAcct.type, opening_balance_cents: opening,
      })
      setAccounts([...accounts, created])
      setNewAcct({ name: '', type: 'checking', opening: '' })
    } catch (err) {
      setError(err.message || 'Could not add account')
    } finally {
      setBusy(false)
    }
  }

  async function toggleAccountArchived(acct) {
    try {
      const updated = await financeApi.updateAccount(book.id, acct.id, { archived: !acct.archived })
      setAccounts(accounts.map(a => (a.id === acct.id ? updated : a)))
    } catch (err) {
      setError(err.message || 'Update failed')
    }
  }

  function removeAccount(acct) {
    setConfirmState({
      title: 'Delete account',
      // Matches the backend's own gate (router.py delete_account: 409
      // "Account still has transactions — archive it instead.") up front,
      // instead of only surfacing that reason after a failed attempt.
      message: `Move account "${acct.name}" to Trash? Only works if it has no transactions — archive it instead if it does. If deleted, it can be restored from Trash within 30 days.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        setConfirmState(null)
        try {
          await financeApi.removeAccount(book.id, acct.id)
          setAccounts(accounts.filter(a => a.id !== acct.id))
        } catch (err) {
          setError(err.message || 'Delete failed') // 409 when it still has transactions
        }
      },
    })
  }

  async function archiveBook() {
    try {
      await financeApi.updateBook(book.id, { archived: !book.archived })
      onChanged()
    } catch (err) {
      setError(err.message || 'Archive failed')
    }
  }

  function deleteBook() {
    setConfirmState({
      title: 'Delete book',
      // Matches the backend's own gate (router.py delete_book: 409 "Book
      // still has transactions — archive it instead, or delete them
      // first.") up front, instead of only surfacing that reason after a
      // failed attempt.
      message: `Move the book "${book.name}" to Trash? Only works if it has no transactions — archive it instead, or delete them first. If deleted, it can be restored from Trash within 30 days.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        setConfirmState(null)
        try {
          await financeApi.removeBook(book.id)
          onDeletedBook()
        } catch (err) {
          setError(err.message || 'Delete failed') // 409 while transactions exist
        }
      },
    })
  }

  return (
    <div className="modal-overlay">
      <div ref={cardRef} className="modal-card max-w-lg w-full p-5 space-y-5 overflow-y-auto">
        <h3 className="font-semibold">Book settings</h3>

        {/* Book meta */}
        <div className="grid grid-cols-[1fr_4rem_5rem] gap-2">
          <div>
            <label className="block text-sm font-medium mb-1">Name</label>
            <input className="input" value={name} onChange={e => setName(e.target.value)} maxLength={80} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Icon</label>
            <input className="input text-center" value={icon} onChange={e => setIcon(e.target.value)} maxLength={8} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Currency</label>
            <input className="input uppercase" value={currency} onChange={e => setCurrency(e.target.value)} maxLength={3} />
          </div>
        </div>

        {/* Accounts */}
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-widest text-charcoal-500 dark:text-charcoal-400 mb-2">Accounts</h4>
          <div className="space-y-2">
            {accounts.map(a => (
              <div key={a.id} className={`flex items-center gap-2 text-sm ${a.archived ? 'opacity-50' : ''}`}>
                <span className="flex-1 min-w-0 truncate">{a.name}</span>
                <span className="badge bg-charcoal-100 dark:bg-charcoal-700 text-charcoal-600 dark:text-charcoal-300 capitalize">{a.type}</span>
                <span className="text-xs text-charcoal-500 dark:text-charcoal-400 shrink-0">
                  opens {fmtMoney(a.opening_balance_cents, currency)}
                </span>
                <button onClick={() => toggleAccountArchived(a)} className="btn-ghost text-xs px-2" title={a.archived ? 'Unarchive' : 'Archive'} aria-label={a.archived ? 'Unarchive' : 'Archive'}>
                  {a.archived ? '↩' : '🗄'}
                </button>
                <button onClick={() => removeAccount(a)} className="btn-ghost text-xs px-2 text-red-500" title="Delete" aria-label="Delete">×</button>
              </div>
            ))}
            {accounts.length === 0 && (
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400">No accounts yet — add one to start logging transactions.</p>
            )}
          </div>
          <div className="flex gap-2 mt-2">
            <input className="input flex-1" placeholder="Account name" value={newAcct.name}
              onChange={e => setNewAcct({ ...newAcct, name: e.target.value })} maxLength={60} />
            <select className="input w-28" value={newAcct.type} onChange={e => setNewAcct({ ...newAcct, type: e.target.value })}>
              {ACCOUNT_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
            <input className="input w-24" placeholder="0.00" inputMode="decimal" value={newAcct.opening}
              onChange={e => setNewAcct({ ...newAcct, opening: e.target.value })} title="Opening balance" />
            <button onClick={addAccount} disabled={busy} aria-label="Add account" className="btn-ghost shrink-0">＋</button>
          </div>
        </div>

        {/* Categories */}
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-widest text-charcoal-500 dark:text-charcoal-400 mb-2">Categories</h4>
          <div className="flex flex-wrap gap-1.5 mb-2">
            {categories.map(c => (
              <span key={c.name} className={`badge inline-flex items-center gap-1 ${
                c.kind === 'income'
                  ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-300'
                  : 'bg-charcoal-100 text-charcoal-700 dark:bg-charcoal-700 dark:text-charcoal-300'
              }`}>
                {c.name}
                <button onClick={() => setCategories(categories.filter(x => x.name !== c.name))}
                  className="hover:text-red-500 leading-none" title="Remove (transactions become uncategorized)" aria-label="Remove category">×</button>
              </span>
            ))}
          </div>
          <div className="flex gap-2">
            <input className="input flex-1" placeholder="New category" value={newCat}
              onChange={e => setNewCat(e.target.value)} maxLength={40}
              onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addCategory() } }} />
            <select className="input w-28" value={newCatKind} onChange={e => setNewCatKind(e.target.value)}>
              <option value="expense">expense</option>
              <option value="income">income</option>
            </select>
            <button onClick={addCategory} aria-label="Add category" className="btn-ghost shrink-0">＋</button>
          </div>
          <p className="text-[11px] text-charcoal-400 dark:text-charcoal-500 mt-1">
            Category changes apply when you hit Save. Removing one relabels its transactions to Uncategorized.
          </p>
        </div>

        {/* CSV import */}
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-widest text-charcoal-500 dark:text-charcoal-400 mb-2">Import CSV</h4>
          <p className="text-[11px] text-charcoal-400 dark:text-charcoal-500 mb-2">
            Import a bank statement export. Re-importing the same file skips rows it already has.
          </p>
          <input type="file" accept=".csv,text/csv" onChange={pickCsv}
            className="text-xs text-charcoal-500 dark:text-charcoal-400" />
          {csvPreview && (
            <div className="mt-3 space-y-2">
              <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
                {csvPreview.total_rows} rows · columns: {csvPreview.headers.join(', ')}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <select className="input" value={csvMap.date_col} onChange={e => setCsvMap({ ...csvMap, date_col: e.target.value })}>
                  <option value="">Date column…</option>
                  {csvPreview.headers.map(h => <option key={h} value={h}>{h}</option>)}
                </select>
                <select className="input" value={csvMap.amount_col} onChange={e => setCsvMap({ ...csvMap, amount_col: e.target.value })}>
                  <option value="">Amount column…</option>
                  {csvPreview.headers.map(h => <option key={h} value={h}>{h}</option>)}
                </select>
                <select className="input" value={csvMap.payee_col} onChange={e => setCsvMap({ ...csvMap, payee_col: e.target.value })}>
                  <option value="">Payee column (optional)</option>
                  {csvPreview.headers.map(h => <option key={h} value={h}>{h}</option>)}
                </select>
                <select className="input" value={csvMap.account_id} onChange={e => setCsvMap({ ...csvMap, account_id: e.target.value })}>
                  <option value="">Into account…</option>
                  {accounts.filter(a => !a.archived).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
              </div>
              <label className="flex items-center gap-2 text-xs text-charcoal-500 dark:text-charcoal-400">
                <input type="checkbox" checked={csvMap.invert_amounts}
                  onChange={e => setCsvMap({ ...csvMap, invert_amounts: e.target.checked })} />
                Flip signs (my bank exports spending as positive numbers)
              </label>
              <button onClick={importCsv} disabled={csvBusy} className="btn-primary w-full">
                {csvBusy ? 'Importing…' : `Import ${csvPreview.total_rows} rows`}
              </button>
              {csvResult && (
                <p className="text-sm text-green-600 dark:text-green-400">
                  Imported {csvResult.created}, skipped {csvResult.skipped} already-known.
                  {csvResult.errors?.length ? ` ${csvResult.errors.length} rows had problems.` : ''}
                </p>
              )}
            </div>
          )}
        </div>

        {/* Danger zone */}
        <div className="flex items-center gap-2 pt-1 border-t border-charcoal-200 dark:border-charcoal-700">
          <button onClick={archiveBook} className="btn-ghost text-xs">
            {book.archived ? 'Unarchive book' : 'Archive book'}
          </button>
          <button onClick={deleteBook} className="btn-ghost text-xs text-red-500">Delete book</button>
        </div>

        {error && <p className="text-sm text-red-500">{error}</p>}

        <div className="flex gap-2">
          <button onClick={onClose} className="btn-ghost flex-1">Close</button>
          <button onClick={saveBook} disabled={busy} className="btn-primary flex-1">{busy ? 'Saving…' : 'Save'}</button>
        </div>
      </div>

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
