import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, ChevronDown, ChevronLeft, ChevronRight, History, Plus, RotateCcw, X } from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import TrashLink from '../../../components/TrashLink'
import { journal as journalApi } from './api'
import { tags as tagsApi } from '../../../lib/api'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

// Journal, redesigned 2026-11-30 to read like Day One (mockup
// ALTAIR/projects/logcoreos/ui-redesign/mockups/journal.html): a week strip
// (a dot under each day you wrote), the date as a serif heading, the entry
// as calm text you edit in place, saved by itself a second after you stop
// typing ("Saved 6:42 pm"; "Try again" only if a save fails), tags as pills,
// and "On this day" when you wrote on the same date a year ago. "All
// entries" opens the history list; the month name opens the date picker.

function isoOf(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function atNoon(iso) {
  return new Date(`${iso}T12:00:00`)
}

function addDays(iso, n) {
  const d = atNoon(iso)
  d.setDate(d.getDate() + n)
  return isoOf(d)
}

function daysBetween(fromIso, toIso) {
  return Math.round((atNoon(toIso) - atNoon(fromIso)) / 86400000)
}

// The same date a year earlier, or null for Feb 29 (no such day).
function yearAgo(iso) {
  const [y, m, d] = iso.split('-')
  const candidate = `${Number(y) - 1}-${m}-${d}`
  return isoOf(atNoon(candidate)) === candidate ? candidate : null
}

// The list's preview: the entry's first non-empty line (as the server makes it).
function firstLine(text) {
  for (const line of (text || '').split('\n')) {
    const s = line.trim()
    if (s) return s.slice(0, 100)
  }
  return ''
}

function timeWords(d) {
  return d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }).toLowerCase()
}

export default function Journal() {
  const today = isoOf(new Date())
  const [searchParams] = useSearchParams()
  const [date, setDate]         = useState(() => searchParams.get('date') || today)
  const [stripEnd, setStripEnd] = useState(() => {
    const d = searchParams.get('date') || today
    return daysBetween(d, today) < 7 ? today : (addDays(d, 3) < today ? addDays(d, 3) : today)
  })
  const [content, setContent]   = useState('')
  const [loading, setLoading]   = useState(true)
  const [status, setStatus]     = useState('idle')  // idle | saving | saved | error
  const [savedAt, setSavedAt]   = useState(null)
  const [error, setError]       = useState('')
  const [entries, setEntries]   = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [entryTags, setEntryTags] = useState([])
  const [tagSuggestions, setTagSuggestions] = useState([])
  const [addingTag, setAddingTag] = useState(false)
  const [tagText, setTagText] = useState('')
  const [onThisDay, setOnThisDay] = useState(null)  // { date, content }
  const historyCardRef = useRef(null)
  const textareaRef = useRef(null)
  const pickerRef = useRef(null)
  const saveTimer = useRef(null)
  const saveSeq = useRef(0)
  // What the server holds for the day on screen; typing that changes it
  // starts the auto-save, opening a day never writes it.
  const lastSaved = useRef({ date: null, content: '' })
  const live = useRef({ date, content, loading: true })
  live.current = { date, content, loading }

  useEscapeToClose(() => setShowHistory(false))
  useFocusTrap(historyCardRef, showHistory)
  useScrollLock(showHistory)

  const written = useMemo(() => new Set(entries.filter(e => e.preview).map(e => e.date)), [entries])

  async function loadEntry(d) {
    setLoading(true)
    setError('')
    setStatus('idle')
    setSavedAt(null)
    try {
      const data = await journalApi.get(d)
      if (live.current.date !== d) return
      lastSaved.current = { date: d, content: data.content || '' }
      setContent(data.content || '')
      setEntryTags(data.tags || [])
    } catch {
      if (live.current.date !== d) return
      lastSaved.current = { date: d, content: '' }
      setError('Could not load this day.')
      setContent('')
      setEntryTags([])
    } finally {
      if (live.current.date === d) setLoading(false)
    }
  }

  async function loadHistory() {
    try {
      setEntries(await journalApi.list())
    } catch { /* the dots and the history list are extras; the entry still works */ }
  }

  useEffect(() => { loadEntry(date) }, [date])
  useEffect(() => { loadHistory() }, [])

  useEffect(() => {
    tagsApi.list(false).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [])

  // On this day: what you wrote on this date a year ago, if anything.
  const lastYear = yearAgo(date)
  const hasLastYear = !!lastYear && written.has(lastYear)
  useEffect(() => {
    setOnThisDay(null)
    if (!hasLastYear) return
    let cancelled = false
    journalApi.get(lastYear)
      .then(data => { if (!cancelled && (data.content || '').trim()) setOnThisDay({ date: lastYear, content: data.content }) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [lastYear, hasLastYear])

  // ── Saving ────────────────────────────────────────────────────────────────

  async function saveNow(d, text) {
    if (lastSaved.current.date === d && lastSaved.current.content === text) return true
    const seq = ++saveSeq.current
    if (live.current.date === d) setStatus('saving')
    try {
      await journalApi.upsert(d, text)
      if (seq === saveSeq.current) lastSaved.current = { date: d, content: text }
      if (live.current.date === d && seq === saveSeq.current) {
        setStatus('saved')
        setSavedAt(new Date())
        setError('')
      }
      const preview = firstLine(text)
      setEntries(prev => {
        const rest = prev.filter(e => e.date !== d)
        const old = prev.find(e => e.date === d)
        return [...rest, { ...(old || { tags: [] }), date: d, preview }].sort((a, b) => b.date.localeCompare(a.date))
      })
      return true
    } catch (e) {
      if (live.current.date === d && seq === saveSeq.current) {
        setStatus('error')
        setError(e.message || 'Could not save.')
      }
      return false
    }
  }

  // Save what's on screen now (leaving the day, leaving the page, blur).
  function flush() {
    clearTimeout(saveTimer.current)
    const { date: d, content: text, loading: busy } = live.current
    if (busy) return Promise.resolve(true)
    return saveNow(d, text)
  }

  // Auto-save a second after the typing stops.
  useEffect(() => {
    if (loading) return
    if (lastSaved.current.date === date && lastSaved.current.content === content) return
    clearTimeout(saveTimer.current)
    saveTimer.current = setTimeout(() => { saveNow(date, content) }, 1000)
    return () => clearTimeout(saveTimer.current)
  }, [content]) // eslint-disable-line react-hooks/exhaustive-deps

  // Leaving the page keeps the last words too.
  useEffect(() => () => { flush() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // The entry grows with its text; the page scrolls, not the box.
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [content, loading])

  async function goTo(d) {
    if (!d) return
    setShowHistory(false)
    if (d === date) return
    const target = d > today ? today : d
    // Keep the words on screen if they couldn't be saved ("Try again" shows).
    if (!(await flush())) return
    setDate(target)
    setStripEnd(end => {
      if (daysBetween(target, end) >= 0 && daysBetween(target, end) < 7) return end
      return daysBetween(target, today) < 7 ? today : (addDays(target, 3) < today ? addDays(target, 3) : today)
    })
  }

  async function saveTags(newTags) {
    setEntryTags(newTags)
    try {
      await journalApi.setTags(date, newTags)
    } catch {
      setError('Could not save tags.')
    }
  }

  function addTag(raw) {
    const v = raw.trim().replace(/^#/, '')
    setTagText('')
    if (!v) return
    const canonical = tagSuggestions.find(s => s.toLowerCase() === v.toLowerCase()) || v
    if (!entryTags.includes(canonical)) saveTags([...entryTags, canonical])
  }

  function openPicker() {
    const el = pickerRef.current
    if (!el) return
    try {
      if (el.showPicker) el.showPicker()
      else { el.focus(); el.click() }
    } catch { /* an older browser: the arrows and All entries still reach every day */ }
  }

  // ── What's on screen ──────────────────────────────────────────────────────

  const week = Array.from({ length: 7 }, (_, i) => addDays(stripEnd, i - 6))
  const selected = atNoon(date)
  const heading = selected.toLocaleDateString(undefined, {
    weekday: 'long', month: 'long', day: 'numeric',
    ...(selected.getFullYear() !== atNoon(today).getFullYear() ? { year: 'numeric' } : {}),
  })
  const monthLabel = selected.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
  const ago = daysBetween(date, today)
  const dayWord = ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : ago < 30 ? `${ago} days ago` : ''

  return (
    <div className="max-w-2xl mx-auto w-full pb-8">
      {/* Month (opens the date picker), week arrows, all entries */}
      <div className="flex items-center gap-1 mt-1">
        <span className="relative inline-flex min-w-0 mr-auto">
          <button
            type="button"
            onClick={openPicker}
            className="inline-flex items-center gap-1 min-h-11 pr-2 text-base font-semibold text-fg min-w-0"
            aria-label={`${monthLabel}, pick a date`}
          >
            <span className="truncate">{monthLabel}</span>
            <ChevronDown className="w-4 h-4 shrink-0 text-charcoal-500" strokeWidth={2} />
          </button>
          <input
            ref={pickerRef}
            type="date"
            value={date}
            max={today}
            onChange={e => e.target.value && goTo(e.target.value)}
            tabIndex={-1}
            aria-hidden="true"
            className="absolute inset-0 w-full h-full opacity-0 pointer-events-none"
          />
        </span>
        <button type="button" onClick={() => goTo(addDays(date, -7))} className="btn-icon w-11 h-11 shrink-0" aria-label="A week back">
          <ChevronLeft className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <button
          type="button"
          onClick={() => goTo(addDays(date, 7))}
          disabled={date >= today}
          className="btn-icon w-11 h-11 shrink-0 disabled:opacity-30 disabled:pointer-events-none"
          aria-label="A week on"
        >
          <ChevronRight className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <button type="button" onClick={() => { flush(); loadHistory(); setShowHistory(true) }} className="btn-ghost min-h-11 px-2 shrink-0" aria-label="All entries">
          <History className="w-4 h-4" strokeWidth={1.75} /> <span className="hidden min-[380px]:inline">All entries</span>
        </button>
      </div>

      {/* Week strip: tap a day; a dot marks days you wrote; today is orange */}
      <div className="grid grid-cols-7 border-b border-charcoal-200 dark:border-charcoal-800 pb-2" role="group" aria-label="This week">
        {week.map(d => {
          const dd = atNoon(d)
          const isSel = d === date
          const isToday = d === today
          const future = d > today
          return (
            <button
              key={d}
              type="button"
              disabled={future}
              onClick={() => goTo(d)}
              aria-pressed={isSel}
              aria-label={`${dd.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}${written.has(d) ? ', written' : ''}`}
              className="flex flex-col items-center gap-1 py-1.5 min-w-0 disabled:opacity-30 rounded-lg hover:bg-charcoal-100/60 dark:hover:bg-charcoal-800/60 transition-colors"
            >
              <span className="text-[11px] font-medium uppercase tracking-wide text-charcoal-500 dark:text-charcoal-400">
                {dd.toLocaleDateString(undefined, { weekday: 'short' })}
              </span>
              <span className={`w-9 h-9 rounded-full flex items-center justify-center text-[17px] tabular-nums ${
                isSel && isToday ? 'bg-orange-500 text-on-accent font-semibold'
                  : isSel ? 'bg-charcoal-800 text-white dark:bg-charcoal-100 dark:text-charcoal-900 font-semibold'
                    : isToday ? 'text-orange-600 dark:text-orange-400 font-semibold'
                      : 'text-fg'
              }`}>
                {dd.getDate()}
              </span>
              <span className={`w-1.5 h-1.5 rounded-full ${written.has(d) ? 'bg-charcoal-400 dark:bg-charcoal-500' : 'bg-transparent'}`} aria-hidden="true" />
            </button>
          )
        })}
      </div>

      {/* The entry is the page */}
      <h1 className="font-display text-[28px] md:text-4xl font-semibold leading-tight text-fg mt-6">{heading}</h1>
      <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-1 flex items-center gap-1.5 flex-wrap min-h-5" aria-live="polite">
        {dayWord && <span>{dayWord}</span>}
        {status === 'saving' && <span>{dayWord ? '· ' : ''}Saving…</span>}
        {status === 'saved' && savedAt && (
          <span className="inline-flex items-center gap-1">{dayWord ? '· ' : ''}<Check className="w-3.5 h-3.5" strokeWidth={2} /> Saved {timeWords(savedAt)}</span>
        )}
        {status === 'error' && (
          <span className="text-red-600 dark:text-red-400">
            {dayWord ? '· ' : ''}Not saved.{' '}
            <button type="button" onClick={() => saveNow(date, content)} className="font-medium underline">Try again</button>
          </span>
        )}
      </p>

      {error && status !== 'error' && <p className="text-red-500 text-sm mt-2">{error}</p>}

      {loading ? (
        <div className="mt-5 space-y-3" aria-hidden="true">
          <div className="h-4 w-11/12 rounded bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />
          <div className="h-4 w-4/5 rounded bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />
          <div className="h-4 w-2/3 rounded bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />
        </div>
      ) : (
        <textarea
          ref={textareaRef}
          value={content}
          onChange={e => setContent(e.target.value)}
          onBlur={() => { flush() }}
          placeholder={ago === 0 ? 'How was today?' : 'What happened this day?'}
          aria-label={`Journal entry for ${heading}`}
          rows={6}
          // 17 px (over 16) so iOS Safari never zooms in.
          className="block w-full mt-4 min-h-[10rem] bg-transparent resize-none text-[17px] leading-[1.7] text-fg placeholder:text-charcoal-400 focus:outline-none overflow-hidden"
        />
      )}

      {/* Tags as pills */}
      <div className="flex flex-wrap items-center gap-2 mt-4">
        {entryTags.map(tag => (
          <span key={tag} className="pill pr-1">
            #{tag}
            <button
              type="button"
              onClick={() => saveTags(entryTags.filter(t => t !== tag))}
              className="inline-flex items-center justify-center w-6 h-6 rounded-full hover:bg-charcoal-300/50 dark:hover:bg-charcoal-600/60"
              aria-label={`Remove tag ${tag}`}
            >
              <X className="w-3.5 h-3.5" strokeWidth={2} />
            </button>
          </span>
        ))}
        {addingTag ? (
          <>
            <input
              autoFocus
              list="journal-tag-suggestions"
              value={tagText}
              onChange={e => setTagText(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addTag(tagText) }
                if (e.key === 'Escape') { e.stopPropagation(); setTagText(''); setAddingTag(false) }
              }}
              onBlur={() => { addTag(tagText); setAddingTag(false) }}
              placeholder="Tag name"
              aria-label="New tag"
              className="input w-40 h-9 py-1"
            />
            <datalist id="journal-tag-suggestions">
              {tagSuggestions.filter(s => !entryTags.includes(s)).map(s => <option key={s} value={s} />)}
            </datalist>
          </>
        ) : (
          <button
            type="button"
            onClick={() => setAddingTag(true)}
            className="inline-flex items-center gap-1 h-8 px-3 rounded-full border border-dashed border-charcoal-300 dark:border-charcoal-700 text-[13px] font-medium text-charcoal-500 dark:text-charcoal-400 hover:text-fg hover:border-charcoal-400 transition-colors relative before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-[''] md:before:hidden"
          >
            <Plus className="w-3.5 h-3.5" strokeWidth={2} /> Tag
          </button>
        )}
      </div>

      {/* On this day, a year ago */}
      {onThisDay && (
        <button
          type="button"
          onClick={() => goTo(onThisDay.date)}
          className="card w-full text-left mt-6 p-4 hover:bg-charcoal-50 dark:hover:bg-charcoal-800/60 transition-colors"
        >
          <span className="section-label inline-flex items-center gap-1.5">
            <RotateCcw className="w-3.5 h-3.5" strokeWidth={2} /> On this day · {onThisDay.date.slice(0, 4)}
          </span>
          <span className="block mt-2 text-[15px] leading-relaxed text-fg whitespace-pre-line line-clamp-4">{onThisDay.content.trim()}</span>
        </button>
      )}

      {/* All entries */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex">
          <div className="flex-1 bg-black/40" onClick={() => setShowHistory(false)} />
          <div ref={historyCardRef} className="w-80 max-w-[85vw] md:w-96 h-full bg-white dark:bg-charcoal-900 border-l border-charcoal-200 dark:border-charcoal-800 flex flex-col shadow-xl">
            <div className="flex items-center gap-1 pl-4 pr-2 pb-1 pt-[max(0.5rem,env(safe-area-inset-top))] border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
              <h2 className="font-display text-lg font-semibold flex-1 min-w-0 truncate">All entries</h2>
              <HelpButton section="journal" />
              <TrashLink module="journal" />
              <button type="button" onClick={() => setShowHistory(false)} aria-label="Close" className="btn-icon w-11 h-11">
                <X className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto">
              {entries.length === 0 ? (
                <p className="text-sm text-charcoal-500 dark:text-charcoal-400 text-center py-10">No entries yet. Today is a good day to start.</p>
              ) : (
                <div>
                  {entries.map(e => (
                    <button
                      key={e.date}
                      type="button"
                      onClick={() => goTo(e.date)}
                      className={`w-full text-left px-4 py-3 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800 transition-colors ${
                        e.date === date
                          ? 'bg-orange-500/10 shadow-[inset_3px_0_0_rgb(var(--accent-500))]'
                          : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-800'
                      }`}
                    >
                      <p className="text-sm font-semibold text-fg">
                        {atNoon(e.date).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}
                      </p>
                      {e.preview && <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-0.5 truncate">{e.preview}</p>}
                      {e.tags?.length > 0 && (
                        <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5 truncate">{e.tags.map(t => `#${t}`).join(' ')}</p>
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
