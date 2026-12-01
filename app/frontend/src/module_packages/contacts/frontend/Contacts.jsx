import { useEffect, useState, useCallback, useRef } from 'react'
import { Archive, Cake, CheckSquare, ChevronRight, Heart, House, MoreHorizontal, Plus, Search, Trash2 } from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import EmptyState from '../../../components/EmptyState'
import ConfirmDialog from '../../../components/ConfirmDialog'
import SelectCheckbox from '../../../components/SelectCheckbox'
import BulkActionBar from '../../../components/BulkActionBar'
import PersonFace from '../../../components/PersonFace'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import useBulkSelect from '../../../lib/useBulkSelect'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { contacts as contactsApi } from './api'
import { useAuth } from '../../../lib/auth'
import ContactDetail from './ContactDetail'
import ContactModal from './ContactModal'
import { useContactPhotoUrl } from './ContactAvatar'
import BulkConvertContactsModal from './BulkConvertContactsModal'
import { formatPhoneShort } from './phone'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import { useToast } from '../../../lib/toast'
import { daysBetween, isoToday, inWords } from '../../../lib/whenWords'

// People (module redesign, 2026-11-30, mockups/people.html): like the phone's
// own Contacts app. Search, your own card, "Coming up" (the next birthdays and
// anniversaries, worked out from the dates saved on each person), then
// everyone A to Z as plain rows with one grey line. Select, archived, move to
// Family and the trash live in the ⋯ menu so "+ New" is the one filled button.

const COMING_UP_DAYS = 45
const COMING_UP_MAX = 3

function firstName(name) {
  return (name || '').trim().split(/\s+/)[0] || name || ''
}

function capitalize(s) {
  return s ? s[0].toUpperCase() + s.slice(1) : ''
}

// The next time this month-day comes round (today or later) and how many
// years it will be then (none when the saved year is a placeholder). Same
// rules as the backend's people_reminders._next_occurrence.
function nextOccurrence(iso, today) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '')
  if (!m) return null
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])]
  const ty = Number(today.slice(0, 4))
  for (const year of [ty, ty + 1]) {
    const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0
    const day = mo === 2 && d === 29 && !leap ? 28 : d
    const when = `${year}-${String(mo).padStart(2, '0')}-${String(day).padStart(2, '0')}`
    if (when >= today) return { date: when, years: y > 1900 ? year - y : null }
  }
  return null
}

function dateLine(iso, today) {
  const n = daysBetween(today, iso)
  if (n === 0) return 'Today'
  if (n === 1) return 'Tomorrow'
  const d = new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
  return `${d} · ${inWords(iso, today)}`
}

// Birthdays one by one; anniversaries saved with the same date on two people
// (a couple) become one line: "Alex and Jordan, 12 years".
function comingUp(contacts, today) {
  const out = []
  const anniversaries = new Map()
  for (const c of contacts) {
    if (c.archived) continue
    const b = nextOccurrence(c.birthday, today)
    if (b && daysBetween(today, b.date) <= COMING_UP_DAYS) {
      out.push({
        key: `b-${c.id}`, kind: 'birthday', contact: c, date: b.date,
        title: b.years ? `${firstName(c.name)} turns ${b.years}` : `${firstName(c.name)}'s birthday`,
      })
    }
    const a = nextOccurrence(c.anniversary, today)
    if (a && daysBetween(today, a.date) <= COMING_UP_DAYS) {
      const group = anniversaries.get(c.anniversary) || { a, people: [] }
      group.people.push(c)
      anniversaries.set(c.anniversary, group)
    }
  }
  for (const [iso, { a, people }] of anniversaries) {
    const names = people.map(p => firstName(p.name)).join(' and ')
    out.push({
      key: `a-${iso}-${people[0].id}`, kind: 'anniversary', contact: people.find(p => !p.self_of) || people[0], date: a.date,
      title: a.years ? `${names}, ${a.years} year${a.years === 1 ? '' : 's'}` : (people.length > 1 ? names : `${names}'s anniversary`),
    })
  }
  out.sort((x, y) => x.date.localeCompare(y.date) || x.title.localeCompare(y.title))
  return out.slice(0, COMING_UP_MAX)
}

function presenceWords(c) {
  if (c._online) return 'here now'
  if (!c._last_seen) return ''
  const seen = new Date(c._last_seen)
  if (Number.isNaN(seen.getTime())) return ''
  const minutes = Math.max(0, Math.floor((Date.now() - seen.getTime()) / 60000))
  if (minutes < 1) return 'last here just now'
  if (minutes < 60) return `last here ${minutes} min ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `last here ${hours} h ago`
  const days = Math.floor(hours / 24)
  return `last here ${days} day${days === 1 ? '' : 's'} ago`
}

// Who they are and how to reach them, in one grey line. Someone with an
// account shows whether they're here instead of a phone number.
function metaLine(c) {
  const reach = c.self_of
    ? presenceWords(c)
    : ((c.phones || [])[0] && formatPhoneShort(c.phones[0])) || (c.emails || [])[0] || ''
  const parts = [capitalize(c.relationship), reach]
  if (c._owner && c._owner !== 'household') parts.push(`from ${c._owner}`)
  const line = parts.filter(Boolean).join(' · ')
  return line || (c.tags || []).join(', ')
}

export default function Contacts() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const loadGeneration = useRef(0)
  const [search, setSearch] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const [modal, setModal] = useState(null)      // { contact } for edit / {} for new
  const [detail, setDetail] = useState(null)    // contact being viewed
  const [showBulkConvert, setShowBulkConvert] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const bulkSelect = useBulkSelect()
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false)
  const [bulkDeleting, setBulkDeleting] = useState(false)

  async function handleBulkDelete() {
    setConfirmBulkDelete(false)
    setBulkDeleting(true)
    try {
      const result = await contactsApi.bulkDelete([...bulkSelect.selected])
      if (result.failed?.length) {
        toast.error(`${result.deleted.length} deleted, ${result.failed.length} couldn't be deleted.`)
      } else {
        toast.success(`${result.deleted.length} contact${result.deleted.length === 1 ? '' : 's'} deleted`)
      }
      bulkSelect.stop()
      load()
    } catch (err) {
      toast.error(err.message || 'Bulk delete failed.')
    } finally {
      setBulkDeleting(false)
    }
  }

  const load = useCallback(async () => {
    // `load()` is called from a lot of independent places (mount, the 60s
    // presence poll, every delete/save handler, bulk-delete) with no
    // relationship to each other — two overlapping calls can have their
    // responses arrive out of order over the network. Without this guard, an
    // older call's slower response can land AFTER a newer call's faster one
    // and silently overwrite the correct up-to-date list with stale data (a
    // real report: a deleted contact reappeared because an older,
    // still-in-flight `load()` resolved later and won the last `setState`).
    // `loadGeneration` makes only the most-recently-STARTED call's response
    // ever actually apply.
    const myGeneration = ++loadGeneration.current
    setLoading(true)
    try {
      const list = await contactsApi.list(showArchived)
      if (loadGeneration.current !== myGeneration) return
      const cleanList = Array.isArray(list) ? list : []
      setItems(cleanList)
      // Re-sync the open detail panel (if any) by re-fetching the one open
      // contact directly by id: still-existing-but-archived succeeds with
      // fresh data, genuinely deleted 404s and closes the panel instead of
      // showing stale data (real bug, found 2026-09-06).
      setDetail(prev => {
        if (!prev) return prev
        contactsApi.get(prev.id).then(setDetail).catch(() => setDetail(null))
        return prev
      })
    } finally {
      if (loadGeneration.current === myGeneration) setLoading(false)
    }
  }, [showArchived])
  useEffect(() => { load() }, [load])

  // Presence goes stale while this page sits open (owner report, 2026-08-17),
  // so refetch every minute while the page is visible.
  useEffect(() => {
    function refresh() {
      if (document.visibilityState === 'visible') load()
    }
    const interval = setInterval(refresh, 60000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      clearInterval(interval)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [load])

  // ?contact=<id> deep link (from asset contact fields and Finance payee chips)
  const [searchParams, setSearchParams] = useSearchParams()
  useEffect(() => {
    const target = searchParams.get('contact')
    if (!target || loading) return
    const found = items.find(c => c.id === target)
    if (found) openContact(found)
    searchParams.delete('contact')
    setSearchParams(searchParams, { replace: true })
  }, [loading, items, searchParams]) // eslint-disable-line react-hooks/exhaustive-deps

  // Command palette / + New "create" mode.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    setModal({})
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams]) // eslint-disable-line react-hooks/exhaustive-deps

  const q = search.trim().toLowerCase()
  const qDigits = q.replace(/\D/g, '')
  const matches = c => (!q ||
    (c.name || '').toLowerCase().includes(q) ||
    (c.relationship || '').toLowerCase().includes(q) ||
    (c.emails || []).some(e => e.toLowerCase().includes(q)) ||
    (qDigits.length >= 3 && (c.phones || []).some(p => (p.number || '').includes(qDigits))) ||
    (c.tags || []).some(t => t.toLowerCase().includes(q)))

  // The viewer's own self-contact is "My card" on THEIR OWN list only (never
  // shown pinned to anyone else) — see contacts_service.list_visible_contacts.
  const mine = items.find(c => c.self_of === user?.name)
  const rest = items.filter(c => c !== mine)
  const mineMatch = mine && matches(mine) ? mine : null

  // Eligible for bulk move to Family: the viewer's own personal contacts
  // only — no `_owner` (not already pool, not shared-to-me from someone
  // else) and not a self-contact (already permanently pool).
  const eligibleForConvert = items.filter(c => !c._owner && !c.self_of)

  // Everyone else, alphabetical, grouped by first letter, with a jump strip.
  const restSorted = rest.filter(matches).sort((a, b) => (a.name || '').localeCompare(b.name || ''))
  const letterGroups = []
  for (const c of restSorted) {
    const first = (c.name || '').trim()[0] || ''
    const letter = /[a-z]/i.test(first) ? first.toUpperCase() : '#'
    const last = letterGroups[letterGroups.length - 1]
    if (last && last.letter === letter) last.contacts.push(c)
    else letterGroups.push({ letter, contacts: [c] })
  }
  const ALPHABET = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', '#']
  const availableLetters = new Set(letterGroups.map(g => g.letter))
  const today = isoToday()
  const upcoming = q ? [] : comingUp(items, today)

  function jumpToLetter(letter) {
    document.getElementById(`contact-letter-${letter}`)?.scrollIntoView({ block: 'start' })
  }

  function openContact(c) {
    // Your own profile has a lot more data and lives at its own full page —
    // everyone else's contact (including someone else's shared self-contact)
    // still opens in the regular modal card.
    if (c.self_of === user?.name) { navigate('/profile'); return }
    setDetail(c)
  }

  function menuDo(fn) { setMenuOpen(false); fn() }

  const pull = usePullToRefresh(load)

  return (
    <div className="w-full max-w-3xl min-[900px]:max-w-5xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <span className="flex items-center gap-2 min-w-0">
          <h1 className="page-title leading-tight">People</h1>
          <HelpButton section="contacts" />
        </span>
        <div className="flex items-center gap-1 min-w-0">
          <button onClick={() => setMenuOpen(true)} aria-label="More" title="More" className="btn-icon w-11 h-11">
            <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
          </button>
          <button onClick={() => setModal({})} className="btn-primary h-11 px-4">
            <Plus className="w-4 h-4" strokeWidth={2} />New
          </button>
        </div>
      </div>

      <BulkActionBar
        count={bulkSelect.count}
        onCancel={bulkSelect.stop}
        actions={[
          { label: 'Delete', variant: 'danger', busy: bulkDeleting, onClick: () => setConfirmBulkDelete(true) },
        ]}
      />
      {bulkSelect.active && bulkSelect.count === 0 && (
        <div className="flex items-center justify-between gap-2 text-sm text-charcoal-500 dark:text-charcoal-400">
          <span>Tick the people to select them.</span>
          <button onClick={bulkSelect.stop} className="btn-ghost">Done</button>
        </div>
      )}
      {showArchived && (
        <div className="flex items-center justify-between gap-2 text-sm text-charcoal-500 dark:text-charcoal-400">
          <span>Showing archived people too.</span>
          <button onClick={() => setShowArchived(false)} className="btn-ghost">Hide archived</button>
        </div>
      )}

      <label className="relative block">
        <span className="sr-only">Search people</span>
        <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-charcoal-400 pointer-events-none" strokeWidth={1.75} />
        <input
          className="input !rounded-full h-11 pl-10 bg-charcoal-100 dark:bg-charcoal-900 border-transparent dark:border-transparent"
          placeholder="Search people"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </label>

      {loading && items.length === 0 ? (
        <div className="space-y-2">{[1, 2, 3].map(i => <div key={i} className="h-14 card animate-pulse" />)}</div>
      ) : items.length === 0 ? (
        <EmptyState
          icon="👥"
          title="No people yet"
          description="Add family, friends, neighbours and the people you rely on."
          ctaLabel="+ New"
          onCta={() => setModal({})}
        />
      ) : (
        <div className="grid gap-4 min-[900px]:grid-cols-[minmax(0,1fr)_320px] min-[900px]:items-start">
          {/* My card + Coming up: above the list on phones, beside it on wide screens */}
          {(mineMatch || upcoming.length > 0) && (
            <aside className="space-y-3 min-[900px]:order-2 min-[900px]:sticky min-[900px]:top-4">
              {mineMatch && (
                <button
                  type="button"
                  onClick={() => openContact(mineMatch)}
                  className="w-full flex items-center gap-3 py-2.5 px-1 border-b border-charcoal-200 dark:border-charcoal-800 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
                >
                  <ContactFace contact={mineMatch} />
                  <span className="flex-1 min-w-0">
                    <span className="block text-[15px] font-medium truncate">{mineMatch.name}</span>
                    <span className="block text-xs text-charcoal-500 dark:text-charcoal-400">My card</span>
                  </span>
                  <ChevronRight className="w-[18px] h-[18px] text-charcoal-400 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                </button>
              )}

              {upcoming.length > 0 && (
                <div className="card overflow-hidden">
                  <h2 className="section-label px-3 pt-3">Coming up</h2>
                  <div className="divide-y divide-charcoal-200 dark:divide-charcoal-800">
                    {upcoming.map(u => (
                      <button
                        key={u.key}
                        type="button"
                        onClick={() => openContact(u.contact)}
                        className="w-full flex items-center gap-3 px-3 py-2.5 min-h-[52px] text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
                      >
                        <span className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
                          u.kind === 'birthday'
                            ? 'bg-orange-500/10 text-orange-600 dark:text-orange-400'
                            : 'bg-charcoal-100 dark:bg-charcoal-800 text-charcoal-600 dark:text-charcoal-300'
                        }`} aria-hidden="true">
                          {u.kind === 'birthday' ? <Cake className="w-4 h-4" strokeWidth={1.75} /> : <Heart className="w-4 h-4" strokeWidth={1.75} />}
                        </span>
                        <span className="flex-1 min-w-0">
                          <span className="block text-[15px] truncate">{u.title}</span>
                          <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">
                            {u.kind === 'birthday' ? 'Birthday' : 'Anniversary'} · {dateLine(u.date, today)}
                          </span>
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </aside>
          )}

          {/* Everyone A to Z */}
          <div className="min-w-0 min-[900px]:order-1">
            {letterGroups.length === 0 ? (
              q ? <p className="text-sm text-charcoal-500 dark:text-charcoal-400 px-1 py-6 text-center">Nobody matches &ldquo;{search.trim()}&rdquo;.</p> : null
            ) : (
              <div className="flex gap-1">
                <div className="flex-1 min-w-0">
                  {letterGroups.map(g => (
                    <div key={g.letter} id={`contact-letter-${g.letter}`}>
                      <h2 className="sticky top-0 z-10 bg-page text-xs font-semibold text-charcoal-500 dark:text-charcoal-400 px-1 pt-2 pb-0.5">
                        {g.letter}
                      </h2>
                      {g.contacts.map(c => (
                        <ContactRow
                          key={c.id}
                          contact={c}
                          onOpen={openContact}
                          selectable={!c.self_of}
                          selectActive={bulkSelect.active}
                          selected={bulkSelect.isSelected(c)}
                          onToggleSelect={() => bulkSelect.toggle(c)}
                        />
                      ))}
                    </div>
                  ))}
                </div>

                {/* A-Z jump strip */}
                <nav aria-label="Jump to letter" className="flex flex-col items-center shrink-0 py-1 sticky top-4 self-start">
                  {ALPHABET.map(letter => (
                    <button
                      key={letter}
                      type="button"
                      onClick={() => jumpToLetter(letter)}
                      disabled={!availableLetters.has(letter)}
                      aria-label={`Jump to ${letter}`}
                      className={`text-[10px] font-semibold leading-[12px] w-5 text-center transition-colors ${
                        availableLetters.has(letter)
                          ? 'text-charcoal-500 dark:text-charcoal-400 hover:text-orange-600 dark:hover:text-orange-400 cursor-pointer'
                          : 'text-charcoal-300 dark:text-charcoal-700 cursor-default'
                      }`}
                    >
                      {letter}
                    </button>
                  ))}
                </nav>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ⋯ menu: everything that used to sit in the header */}
      <Sheet open={menuOpen} onClose={() => setMenuOpen(false)} title="People menu" anchor="right">
        <div className="px-2 py-2">
          <SheetRow
            icon={<CheckSquare className="w-5 h-5" strokeWidth={1.75} />}
            label={bulkSelect.active ? 'Stop selecting' : 'Select'}
            hint={bulkSelect.active ? undefined : 'Pick several people to delete at once'}
            onClick={() => menuDo(() => (bulkSelect.active ? bulkSelect.stop() : bulkSelect.setActive(true)))}
          />
          <SheetRow
            icon={<Archive className="w-5 h-5" strokeWidth={1.75} />}
            label={showArchived ? 'Hide archived' : 'Show archived'}
            onClick={() => menuDo(() => setShowArchived(s => !s))}
          />
          {eligibleForConvert.length > 0 && (
            <SheetRow
              icon={<House className="w-5 h-5" strokeWidth={1.75} />}
              label={`Move to Family (${eligibleForConvert.length})`}
              hint="Share your own contacts with the whole family"
              onClick={() => menuDo(() => setShowBulkConvert(true))}
            />
          )}
          <SheetRow
            icon={<Trash2 className="w-5 h-5" strokeWidth={1.75} />}
            label="Trash"
            hint="People deleted in the last 30 days"
            onClick={() => menuDo(() => navigate('/trash?module=contacts'))}
          />
        </div>
      </Sheet>

      {confirmBulkDelete && (
        <ConfirmDialog
          title="Delete selected contacts?"
          message={`${bulkSelect.count} contact${bulkSelect.count === 1 ? '' : 's'} will be moved to Trash and can be restored within 30 days.`}
          danger
          confirmLabel="Delete"
          onConfirm={handleBulkDelete}
          onCancel={() => setConfirmBulkDelete(false)}
        />
      )}

      {modal && (
        <ContactModal
          contact={modal.contact}
          user={user}
          onClose={() => setModal(null)}
          onSaved={saved => { setModal(null); load(); if (detail) setDetail(saved) }}
        />
      )}
      {showBulkConvert && (
        <BulkConvertContactsModal
          contacts={eligibleForConvert}
          onClose={() => setShowBulkConvert(false)}
          onDone={res => {
            setShowBulkConvert(false)
            load()
            toast.success(`Converted ${res.converted}${res.skipped ? `, skipped ${res.skipped}` : ''}.`)
          }}
        />
      )}
      {detail && (
        <ContactDetail
          contact={detail}
          user={user}
          onClose={() => setDetail(null)}
          onEdit={() => { setModal({ contact: detail }); setDetail(null) }}
        />
      )}
    </div>
  )
}

// Their photo when they have one, else their initial; the green dot only
// while someone with an account is here now.
function ContactFace({ contact }) {
  const url = useContactPhotoUrl(contact.id, contact.photo_ext)
  return <PersonFace name={contact.name} size="md" photoUrl={url} online={!!contact.self_of && !!contact._online} />
}

function ContactRow({ contact: c, onOpen, selectable, selectActive, selected, onToggleSelect }) {
  return (
    <div className={`flex items-center gap-2 border-b border-charcoal-200 dark:border-charcoal-800 ${c.archived ? 'opacity-50' : ''}`}>
      {selectable && selectActive && (
        <SelectCheckbox checked={selected} onChange={onToggleSelect} label={`Select ${c.name}`} />
      )}
      {/* Nested inside the row's own div (not a <button> root) so the
          checkbox above stays valid, non-nested-interactive HTML. */}
      <button
        onClick={() => (selectActive && selectable ? onToggleSelect() : onOpen(c))}
        className="flex-1 min-w-0 flex items-center gap-3 min-h-[56px] py-1.5 px-1 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors"
      >
        <ContactFace contact={c} />
        <span className="flex-1 min-w-0">
          <span className="block text-[15px] font-medium leading-snug truncate">
            {c.name}
            {c._owner === 'household' && <span className="text-xs ml-1" title="Family" aria-label="Family">🏠</span>}
            {c.archived && <span className="text-xs font-normal text-charcoal-500 dark:text-charcoal-400"> · archived</span>}
          </span>
          {metaLine(c) && <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 truncate">{metaLine(c)}</span>}
        </span>
      </button>
    </div>
  )
}
