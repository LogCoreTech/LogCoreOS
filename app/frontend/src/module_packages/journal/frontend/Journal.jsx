import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronLeft, ChevronRight, History, X } from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import TrashLink from '../../../components/TrashLink'
import { journal as journalApi } from './api'
import { tags as tagsApi } from '../../../lib/api'
import TagInput from '../../../components/TagInput'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

function _todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function Journal() {
  const today = _todayStr()
  const [searchParams] = useSearchParams()
  const [date, setDate]         = useState(() => searchParams.get('date') || today)
  const [content, setContent]   = useState('')
  const [loading, setLoading]   = useState(true)
  const [saving, setSaving]     = useState(false)
  const [saved, setSaved]       = useState(false)
  const [error, setError]       = useState('')
  const [entries, setEntries]   = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [entryTags, setEntryTags] = useState([])
  const [tagSuggestions, setTagSuggestions] = useState([])
  const historyCardRef = useRef(null)

  // Item found 2026-09-05 (owner: "fix the journal things you mentioned") —
  // this drawer had none of the standard modal protections every other
  // overlay in the app already has. Not nested inside another modal (Journal
  // is a top-level page), so no containing-block/portal issue here, just a
  // gap from Tier 1's own retrofit missing this file. `active` tied to
  // `showHistory` since the drawer's own card mounts conditionally within
  // this persistent Journal instance.
  useEscapeToClose(() => setShowHistory(false))
  useFocusTrap(historyCardRef, showHistory)
  useScrollLock(showHistory)

  async function loadEntry(d) {
    setLoading(true)
    setError('')
    try {
      const data = await journalApi.get(d)
      setContent(data.content || '')
      setEntryTags(data.tags || [])
    } catch {
      setError('Could not load entry.')
      setContent('')
      setEntryTags([])
    } finally {
      setLoading(false)
    }
  }

  async function saveTags(newTags) {
    setEntryTags(newTags)
    try {
      await journalApi.setTags(date, newTags)
    } catch {
      setError('Could not save tags.')
    }
  }

  async function loadHistory() {
    try {
      setEntries(await journalApi.list())
    } catch { /* history is a nice-to-have — a failed fetch just leaves the drawer empty */ }
  }

  useEffect(() => {
    loadEntry(date)
    loadHistory()
  }, [date])

  useEffect(() => {
    tagsApi.list(false).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [])

  async function save() {
    setSaving(true)
    setError('')
    try {
      await journalApi.upsert(date, content)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
      loadHistory()
    } catch (e) {
      setError(e.message || 'Save failed.')
    } finally {
      setSaving(false)
    }
  }

  function goDate(delta) {
    const d = new Date(date + 'T12:00:00')
    d.setDate(d.getDate() + delta)
    setDate(d.toISOString().split('T')[0])
  }

  function jumpTo(d) {
    setDate(d)
    setShowHistory(false)
  }

  const displayDate = new Date(date + 'T12:00:00').toLocaleDateString('en-US', {
    weekday: 'long', month: 'long', day: 'numeric', year: 'numeric',
  })

  return (
    <div className="max-w-2xl mx-auto w-full flex flex-col flex-1 min-h-0">
      {/* Header */}
      <div className="flex items-center justify-between gap-3 flex-wrap mb-4 shrink-0">
        <span className="flex items-center gap-2 min-w-0"><h1 className="page-title">Journal</h1><HelpButton section="journal" /><TrashLink module="journal" /></span>
        <button
          onClick={() => setShowHistory(true)}
          className="btn-secondary"
          title="Browse past entries"
        >
          <History className="w-4 h-4" strokeWidth={1.75} /> History
        </button>
      </div>

      {/* One seamless panel: date nav, editor, and save all share one border
          instead of stacking as separate cards with gaps between them. */}
      <div className="card flex-1 min-h-0 flex flex-col overflow-hidden p-0">
        {/* Date navigator */}
        <div className="flex items-center gap-1 p-2 border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
          <button onClick={() => goDate(-1)} aria-label="Previous day" className="btn-icon shrink-0"><ChevronLeft className="w-5 h-5" strokeWidth={1.75} /></button>
          <div className="flex-1 text-center min-w-0">
            <p className="font-medium text-sm text-fg truncate">{displayDate}</p>
            {date !== today && (
              <button
                onClick={() => setDate(today)}
                className="text-xs font-medium text-orange-500 hover:underline"
              >
                Back to Today
              </button>
            )}
          </div>
          <button
            onClick={() => goDate(1)}
            disabled={date >= today}
            aria-label="Next day"
            className="btn-icon shrink-0 disabled:opacity-30 disabled:pointer-events-none"
          >
            <ChevronRight className="w-5 h-5" strokeWidth={1.75} />
          </button>
          <input
            type="date"
            value={date}
            max={today}
            onChange={e => e.target.value && setDate(e.target.value)}
            className="text-xs text-charcoal-500 dark:text-charcoal-400 bg-transparent cursor-pointer shrink-0 pr-1"
          />
        </div>

        <div className="px-3 py-2 border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
          <TagInput value={entryTags} onChange={saveTags} suggestions={tagSuggestions} placeholder="Add a tag…" />
        </div>

        {error && <p className="text-red-500 text-sm px-3 pt-2 shrink-0">{error}</p>}

        {/* Editor — this is the only thing that scrolls; the page itself doesn't.
            A <textarea> set directly as the flex-1 item doesn't reliably honor
            min-h-0 shrinking the way a plain div does (a well-known flexbox +
            form-control quirk), which let it force this panel — and the whole
            page — taller than the viewport. Wrapping it in a bounded div and
            having the textarea just fill that box at 100% sidesteps it. */}
        {loading ? (
          <div className="flex-1 min-h-0 animate-pulse bg-charcoal-50 dark:bg-charcoal-800" />
        ) : (
          <div className="flex-1 min-h-0 overflow-hidden">
            <textarea
              value={content}
              onChange={e => setContent(e.target.value)}
              placeholder={`Write your entry for ${displayDate}…`}
              // text-base (16px), not text-sm — see Notes.jsx's own textarea
              // for why (iOS Safari's auto-zoom-under-16px behavior).
              className="w-full h-full font-mono text-base p-4 bg-transparent resize-none focus:outline-none leading-relaxed overscroll-contain"
            />
          </div>
        )}

        {/* Save */}
        <div className="p-3 border-t border-charcoal-200 dark:border-charcoal-800 shrink-0">
          <button
            onClick={save}
            disabled={saving || loading}
            className={`btn-primary w-full ${saved ? '!bg-green-600 !text-white' : ''}`}
          >
            {saving ? 'Saving…' : saved ? 'Saved ✓' : 'Save Entry'}
          </button>
        </div>
      </div>


      {/* History drawer */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex">
          <div className="flex-1 bg-black/40" onClick={() => setShowHistory(false)} />
          <div ref={historyCardRef} className="w-80 max-w-[85vw] md:w-96 h-full bg-white dark:bg-charcoal-900 border-l border-charcoal-200 dark:border-charcoal-800 flex flex-col shadow-xl">
            <div className="flex items-center justify-between px-4 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))] border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
              <h3 className="section-label">Journal History</h3>
              <button
                onClick={() => setShowHistory(false)}
                aria-label="Close"
                className="btn-icon -mr-2"
              >
                <X className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto">
              {entries.length === 0 ? (
                <p className="text-sm text-charcoal-400 dark:text-charcoal-500 text-center py-10">No entries yet.</p>
              ) : (
                <div className="divide-y divide-charcoal-200 dark:divide-charcoal-800">
                  {entries.map(e => (
                    <button
                      key={e.date}
                      onClick={() => jumpTo(e.date)}
                      className={`w-full text-left px-4 py-3 transition-colors ${
                        e.date === date
                          ? 'bg-orange-500/10 text-fg shadow-[inset_3px_0_0_rgb(var(--accent-500))]'
                          : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-800'
                      }`}
                    >
                      <p className="text-sm font-medium">{e.date}</p>
                      {e.preview && (
                        <p className={`text-xs mt-0.5 truncate ${e.date === date ? 'opacity-80' : 'opacity-60'}`}>{e.preview}</p>
                      )}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
