import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  CalendarClock, CalendarDays, CalendarPlus, Check, ChevronLeft, ChevronRight, CircleHelp, ListTodo, MoreHorizontal, Plus, Rows3, Trash2,
} from 'lucide-react'
import { calendar as calendarApi } from './api'
import TimeBlockModal from './TimeBlockModal'
import { blocksOn, daysSummary, hoursSummary, kindColor, kindOf, kindTint } from './timeBlocks'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { FAMILY, PRIVATE, canCompleteItem, canEditItem, isFamily, isGuest, isParent } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import { useToast } from '../../../lib/toast'
import useTickHold from '../../../lib/useTickHold'
import TaskModal from '../../../components/TaskModal'
import EventModal, { EVENT_COLORS } from '../../../components/EventModal'
import CalendarGrid, { holidayOn } from '../../../components/CalendarGrid'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import Segmented from '../../../components/plan/Segmented'
import TickCircle from '../../../components/plan/TickCircle'
import {
  addDays, dayWord, daysBetween, fmtTime, isoDate, minutesOfDay, nowMinutes, parseIso,
} from '../../../components/plan/planDates'

// Calendar, agenda first (UI redesign 2026-11-30, from the approved mockup):
// a week strip over a day-by-day list of events and due tasks, with a "now"
// line in today. The month grid is one tap away (the calendar button). One
// small Mine / Family / All switch; task priority filters, Trash and Help
// in the ⋯ menu; one New button that asks Event or Task.

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']
const WEEK_LETTERS = ['S', 'M', 'T', 'W', 'T', 'F', 'S']
const PRIORITIES = ['High', 'Medium', 'Low']

// One calendar, three views (owner, 2026-11-30: "turn family and personal calendar
// into one module with View toggle"). The Family page links here with ?view=family.
const VIEWS = [
  { id: 'mine',   label: 'Mine' },
  { id: 'family', label: '🏠 Family' },
  { id: 'all',    label: 'All' },
]
const VIEW_KEY = 'lc_calendar_view'
const LAYOUT_KEY = 'lc_calendar_layout' // 'agenda' | 'month'
const BLOCKS_KEY = 'lc_calendar_blocks' // 'off' hides time blocks from the day list

function saved(key) {
  try { return localStorage.getItem(key) } catch { return null }
}
function remember(key, value) {
  try { localStorage.setItem(key, value) } catch { /* a remembered view is only a convenience */ }
}

// Re-render each minute so the "now" line keeps up.
function useMinuteClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 60000)
    return () => clearInterval(id)
  }, [])
  return now
}

function dayHeading(ds, today) {
  const d = parseIso(ds)
  const diff = daysBetween(today, ds)
  const short = d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
  if (diff === 0) return { word: 'Today', rest: short, today: true }
  if (diff === 1) return { word: 'Tomorrow', rest: short }
  if (diff === -1) return { word: 'Yesterday', rest: short }
  return {
    word: d.toLocaleDateString(undefined, { weekday: 'long' }),
    rest: d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
  }
}

// Everything on one day, in order: all-day things first, then by time.
// Today also carries the open tasks whose day has passed (marked overdue).
// Time blocks (repeating stretches like "Available 7–19") sit at their start
// time; the week strip leaves them out so its dots still mean "something planned".
function itemsOn(ds, events, tasks, todayIso, blocks = [], busy = []) {
  const out = []
  const holiday = holidayOn(ds)
  if (holiday) out.push({ kind: 'holiday', key: `h-${ds}`, title: holiday, at: null })
  for (const occ of blocksOn(ds, blocks)) {
    out.push({ kind: 'block', key: `b-${occ.block.id}-${ds}-${occ.start_time}`, item: occ.block, occ, at: occ.start_time })
  }
  for (const b of busy) {
    if (b.date !== ds) continue
    out.push({ kind: 'busy', key: `u-${b.person}-${ds}-${b.start_time}`, item: b, at: b.start_time })
  }
  for (const ev of events) {
    const last = ev.end_date || ev.start_date
    if (ev.start_date > ds || last < ds) continue
    const timed = !ev.all_day && ev.start_time && ev.start_date === ds
    out.push({ kind: 'event', key: `e-${ev.id}`, item: ev, at: timed ? ev.start_time : null })
  }
  for (const t of tasks) {
    const late = ds === todayIso && t.due_date && t.due_date < todayIso
    if (t.due_date !== ds && !late) continue
    out.push({ kind: 'task', key: `t-${t.id}`, item: t, at: late ? null : (t.due_time || null), late })
  }
  const rank = x => (x.at ? 1 : 0)
  out.sort((a, b) => rank(a) - rank(b) || (a.at || '').localeCompare(b.at || ''))
  return out
}

export default function Calendar() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const now = useMinuteClock()
  // The family side can be switched off for a person (Admin → Users).
  const poolModuleVisible = !user?.disabledModules?.includes('family')

  const todayIso = isoDate(now)
  const [selected, setSelected] = useState(() => isoDate())
  const { held, hold } = useTickHold()
  const [year, setYear]   = useState(() => new Date().getFullYear())
  const [month, setMonth] = useState(() => new Date().getMonth())
  const [layout, setLayoutState] = useState(() => (saved(LAYOUT_KEY) === 'month' ? 'month' : 'agenda'))
  const [tasks, setTasks]   = useState([])
  const [events, setEvents] = useState([])
  const [blocks, setBlocks] = useState([])
  const [showBlocks, setShowBlocksState] = useState(() => saved(BLOCKS_KEY) !== 'off')
  const [busy, setBusy] = useState([])
  const [sharingBusy, setSharingBusy] = useState(false)
  const [blockModal, setBlockModal] = useState(null) // null | { block } (block null = new)
  const [shownPriorities, setShownPriorities] = useState(PRIORITIES)
  const [showModal, setShowModal]       = useState(false)
  const [editTask, setEditTask]         = useState(null)
  const [showEventModal, setShowEventModal] = useState(false)
  const [editEvent, setEditEvent]       = useState(null)
  const [showNew, setShowNew] = useState(false)
  const [showMore, setShowMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [searchParams, setSearchParams] = useSearchParams()
  const [view, setViewState] = useState(() => {
    if (!poolModuleVisible) return 'mine'
    const asked = searchParams.get('view')
    const start = VIEWS.some(v => v.id === asked) ? asked : saved(VIEW_KEY)
    return VIEWS.some(v => v.id === start) ? start : 'all'
  })
  function setView(next) {
    setViewState(next)
    remember(VIEW_KEY, next)
  }
  function setShowBlocks(next) {
    setShowBlocksState(next)
    remember(BLOCKS_KEY, next ? 'on' : 'off')
  }
  function setLayout(next) {
    setLayoutState(next)
    remember(LAYOUT_KEY, next)
    if (next === 'month') {
      const d = parseIso(selected)
      setYear(d.getFullYear())
      setMonth(d.getMonth())
    }
  }

  // ?view= from a link is read once, then dropped from the address bar.
  useEffect(() => {
    if (!searchParams.get('view')) return
    searchParams.delete('view')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  // Deep link (?event=<id>) — dashboard nav-button and Today clicks land here.
  useEffect(() => {
    const target = searchParams.get('event')
    if (!target || loading) return
    const found = events.find(e => e.id === target)
    if (found) {
      if (canEditItem(user, found)) { setEditEvent(found); setShowEventModal(true) }
      else setSelected(found.start_date < todayIso ? todayIso : found.start_date)
    }
    searchParams.delete('event')
    setSearchParams(searchParams, { replace: true })
  }, [loading, events, searchParams, setSearchParams, user, todayIso])

  // Item #3, 2026-09-04 UX Polish Batch — command palette "create" mode.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    setEditEvent(null)
    setShowEventModal(true)
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  async function load() {
    setLoading(true)
    // One call each: my own records and the family's come back together,
    // every one marked with its `scope` and `owner`.
    const which = poolModuleVisible ? 'all' : 'mine'
    const [t, e, b] = await Promise.allSettled([
      calendarApi.tasks(which),
      calendarApi.events(which),
      calendarApi.blocks(which),
    ])
    if (t.status === 'fulfilled') setTasks(t.value)
    if (e.status === 'fulfilled') setEvents(e.value)
    if (b.status === 'fulfilled') setBlocks(b.value)
    setLoading(false)
  }

  // Reload when the user changes only; `load` is redefined every
  // render and isn't memoized, so including it would refetch on every render.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load() }, [user?.name])

  // Busy is asked for just the days on screen: the week from the selected day, or the month grid.
  const monthFirst = isoDate(new Date(year, month, 1))
  const busyFrom = layout === 'month' ? addDays(monthFirst, -7) : selected
  const busyTo = layout === 'month' ? addDays(monthFirst, 44) : addDays(selected, 6)
  useEffect(() => {
    if (!poolModuleVisible) return
    let current = true
    calendarApi.busy(busyFrom, busyTo).then(r => { if (current) setBusy(r.busy) }).catch(() => {})
    return () => { current = false }
  }, [busyFrom, busyTo, poolModuleVisible, user?.name])

  const canShareBusy = poolModuleVisible && !isGuest(user) && isParent(user)
  useEffect(() => {
    if (!canShareBusy) return
    calendarApi.busySharing().then(r => setSharingBusy(r.on)).catch(() => {})
  }, [canShareBusy])
  async function toggleSharingBusy() {
    const next = !sharingBusy
    setSharingBusy(next)
    try {
      await calendarApi.setBusySharing(next)
    } catch (err) {
      setSharingBusy(!next)
      toast.error(err.message || 'Could not save that.')
    }
  }

  function step(dir) {
    if (layout === 'month') {
      if (dir < 0) { if (month === 0) { setYear(y => y - 1); setMonth(11) } else setMonth(m => m - 1) }
      else if (month === 11) { setYear(y => y + 1); setMonth(0) } else setMonth(m => m + 1)
      return
    }
    setSelected(s => addDays(s, dir * 7))
  }
  function goToday() {
    const d = new Date()
    setYear(d.getFullYear())
    setMonth(d.getMonth())
    setSelected(isoDate(d))
  }
  function togglePriority(p) {
    setShownPriorities(prev => (prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p]))
  }

  async function finishTask(task) {
    // A second tap while the ticked row is still here takes the tick back.
    const status = task.status === 'done' ? 'pending' : 'done'
    const seen = status === 'done' ? hold(task.id) : null
    setTasks(list => list.map(t => (t.id === task.id ? { ...t, status } : t)))
    try {
      await tasksApi.update(task.id, { status })
    } catch (err) {
      toast.error(err.message || 'Could not finish the task.')
    }
    await seen
    load()
  }

  // Mine = my private items plus the family tasks that are mine to do (assigned
  // to me, or added by me and not handed to anyone). Family = everything the
  // family shares. All = both. Family items carry the 🏠 mark.
  const mineToDo = t => t.assigned_to === user?.name || (t.owner === user?.name && !t.assigned_to)
  const showTask = t => (view === 'family' ? isFamily(t)
    : view === 'mine' ? (!isFamily(t) || mineToDo(t))
    : true)
  const showEvent = e => (view === 'family' ? isFamily(e) : view === 'mine' ? !isFamily(e) : true)
  const mark = x => (isFamily(x) ? { ...x, _household: true, _poolEmoji: '🏠' } : x)

  const allCalendarTasks = tasks.filter(t => t.status !== 'done' || held.has(t.id)).filter(showTask).map(mark)
  const visibleTasks = allCalendarTasks.filter(t => shownPriorities.includes(t.priority))
  const allEvents = events.filter(showEvent).map(mark)
  // Blocks follow the same Mine / Family / All view as events.
  const viewBlocks = blocks.filter(showEvent)
  const dayBlocks = showBlocks ? viewBlocks : []
  // Other people's Busy time belongs to the family side, not to Mine.
  const dayBusy = showBlocks && view !== 'mine' ? busy : []

  // New items start on the side being looked at; a Guest only reads the family side.
  const newScope = view === 'family' ? FAMILY : PRIVATE
  const readOnly = view === 'family' && isGuest(user)

  function newEvent() { setShowNew(false); setEditEvent(null); setShowEventModal(true) }
  function newTask() { setShowNew(false); setEditTask(null); setShowModal(true) }
  function newBlock() { setShowNew(false); setShowMore(false); setBlockModal({ block: null }) }
  function openBlock(b) {
    if (!canEditItem(user, b)) return
    setShowMore(false)
    setBlockModal({ block: b })
  }
  function openEvent(ev) {
    if (!canEditItem(user, ev)) return
    setEditEvent(ev)
    setShowEventModal(true)
  }
  function openTask(t) {
    if (readOnly) return
    setEditTask(t)
    setShowModal(true)
  }

  // The week strip: Sunday to Saturday around the selected day.
  const sel = parseIso(selected)
  const weekStart = addDays(selected, -sel.getDay())
  const weekDays = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i))
  // The agenda: the selected day and the six after it.
  const agendaDays = Array.from({ length: 7 }, (_, i) => addDays(selected, i))
  const titleDate = layout === 'month' ? { m: month, y: year } : { m: sel.getMonth(), y: sel.getFullYear() }
  const filtersOn = shownPriorities.length < PRIORITIES.length

  const rowHandlers = { user, readOnly, now, todayIso, onOpenEvent: openEvent, onOpenTask: openTask, onFinishTask: finishTask, onOpenBlock: openBlock }

  return (
    <div className={`w-full mx-auto space-y-4 ${layout === 'month' ? 'max-w-4xl' : 'max-w-3xl'}`}>
      {/* Header: month, the month-grid switch, one New */}
      <div className="flex items-center justify-between gap-3">
        <h1 className="page-title !text-2xl sm:!text-3xl min-w-0 truncate">
          {MONTHS[titleDate.m]} <span className="hidden min-[360px]:inline font-sans text-lg sm:text-xl font-normal text-charcoal-400 dark:text-charcoal-500">{titleDate.y}</span>
        </h1>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setLayout(layout === 'month' ? 'agenda' : 'month')}
            aria-label={layout === 'month' ? 'Show the day list' : 'Show the month'}
            title={layout === 'month' ? 'Day list' : 'Month'}
            className="btn-icon w-11 h-11 border border-charcoal-300 dark:border-charcoal-700"
          >
            {layout === 'month' ? <Rows3 className="w-5 h-5" strokeWidth={1.75} /> : <CalendarDays className="w-5 h-5" strokeWidth={1.75} />}
          </button>
          {!readOnly && (
            <button type="button" onClick={() => setShowNew(true)} className="btn-primary min-h-[44px] whitespace-nowrap">
              <Plus className="w-4 h-4" strokeWidth={2} aria-hidden="true" />New
            </button>
          )}
        </div>
      </div>

      {/* Mine / Family / All, then Today and the ⋯ menu */}
      <div className="flex items-center justify-between gap-x-3 gap-y-2 flex-wrap">
        {poolModuleVisible
          ? <Segmented label="Calendar view" options={VIEWS} value={view} onChange={setView} />
          : <span />}
        <div className="flex items-center gap-0.5 ml-auto">
          <button type="button" onClick={() => step(-1)} aria-label={layout === 'month' ? 'Previous month' : 'Previous week'} className="btn-icon w-11 h-11">
            <ChevronLeft className="w-5 h-5" strokeWidth={1.75} />
          </button>
          <button type="button" onClick={goToday} className="btn-ghost min-h-[44px] px-2.5 font-medium">Today</button>
          <button type="button" onClick={() => step(1)} aria-label={layout === 'month' ? 'Next month' : 'Next week'} className="btn-icon w-11 h-11">
            <ChevronRight className="w-5 h-5" strokeWidth={1.75} />
          </button>
          <button type="button" onClick={() => setShowMore(true)} aria-label="More options" className="btn-icon w-11 h-11 relative">
            <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
            {filtersOn && <span className="absolute top-2 right-2 w-2 h-2 rounded-full bg-orange-500" aria-hidden="true" />}
          </button>
        </div>
      </div>

      {filtersOn && (
        <p className="text-xs text-charcoal-500 dark:text-charcoal-400">
          Showing {shownPriorities.length ? shownPriorities.join(' and ').toLowerCase() : 'no'} priority tasks.{' '}
          <button type="button" onClick={() => setShownPriorities(PRIORITIES)} className="text-orange-600 dark:text-orange-400 hover:underline">Show all</button>
        </p>
      )}

      {layout === 'agenda' ? (
        <>
          {/* Week strip */}
          <div className="grid grid-cols-7 border-b border-charcoal-200 dark:border-charcoal-800 pb-2" role="group" aria-label="Week">
            {weekDays.map((ds, i) => {
              const isToday = ds === todayIso
              const isSel = ds === selected
              const busy = itemsOn(ds, allEvents, visibleTasks, todayIso).length > 0
              const past = ds < todayIso
              return (
                <button
                  key={ds}
                  type="button"
                  onClick={() => setSelected(ds)}
                  aria-pressed={isSel}
                  aria-label={parseIso(ds).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}
                  className="flex flex-col items-center gap-1 py-1 min-w-0"
                >
                  <span className={`text-xs font-medium ${isToday ? 'text-orange-600 dark:text-orange-400' : 'text-charcoal-500 dark:text-charcoal-400'}`}>{WEEK_LETTERS[i]}</span>
                  <span
                    className={`w-10 h-10 sm:w-11 sm:h-11 rounded-full flex items-center justify-center text-lg tabular-nums transition-colors ${
                      isToday
                        ? 'bg-orange-500 text-on-accent font-semibold'
                        : isSel
                          ? 'ring-2 ring-orange-500 font-semibold'
                          : past
                            ? 'text-charcoal-400 dark:text-charcoal-500 hover:bg-charcoal-100 dark:hover:bg-charcoal-800'
                            : 'hover:bg-charcoal-100 dark:hover:bg-charcoal-800'
                    }`}
                  >
                    {Number(ds.slice(8))}
                  </span>
                  <span className={`w-1.5 h-1.5 rounded-full ${busy ? (isToday ? 'bg-orange-500' : 'bg-charcoal-400 dark:bg-charcoal-500') : ''}`} aria-hidden="true" />
                </button>
              )
            })}
          </div>

          {/* Day-by-day agenda */}
          {loading && tasks.length === 0 && events.length === 0 ? (
            <div className="space-y-3">{[1, 2].map(i => <div key={i} className="h-24 card animate-pulse" />)}</div>
          ) : (
            <Agenda
              days={agendaDays}
              selected={selected}
              events={allEvents}
              tasks={visibleTasks}
              blocks={dayBlocks}
              busy={dayBusy}
              onAdd={readOnly ? null : () => setShowNew(true)}
              {...rowHandlers}
            />
          )}
        </>
      ) : (
        <div className="-mx-4 md:mx-0 md:card md:p-4">
          <CalendarGrid
            tasks={allCalendarTasks}
            visibleTasks={visibleTasks}
            events={allEvents}
            year={year}
            month={month}
            selectedDay={selected}
            onSelectDay={ds => setSelected(ds ?? todayIso)}
            readOnly={readOnly}
            onEditTask={openTask}
            onEditEvent={openEvent}
            onAddTask={newTask}
            onAddEvent={newEvent}
            dayMarks={ds => [
              ...blocksOn(ds, dayBlocks).map(o => ({ key: `${o.block.id}-${o.start_time}`, color: kindColor(o.block), label: o.block.title })),
              ...dayBusy.filter(b => b.date === ds).map(b => ({ key: `u-${b.person}-${b.start_time}`, color: '#9ca3af', label: 'Busy' })),
            ]}
            renderDetail={ds => (
              <div className="px-4 md:px-0 mt-4">
                <DayBlock ds={ds} items={itemsOn(ds, allEvents, visibleTasks, todayIso, dayBlocks, dayBusy)} alwaysShow onAdd={readOnly ? null : () => setShowNew(true)} {...rowHandlers} />
              </div>
            )}
          />
        </div>
      )}

      {/* New: Event or Task */}
      <Sheet open={showNew} onClose={() => setShowNew(false)} title="New">
        <div className="px-3 pt-2 pb-1 min-[900px]:pt-3">
          <p className="section-label px-3 pb-1">New</p>
          <SheetRow icon={<CalendarPlus className="w-5 h-5" strokeWidth={1.75} />} label="Event" hint="Something happening at a time or on a day" onClick={newEvent} />
          <SheetRow icon={<ListTodo className="w-5 h-5" strokeWidth={1.75} />} label="Task" hint="Something to do, with a due date" onClick={newTask} />
          <SheetRow icon={<CalendarClock className="w-5 h-5" strokeWidth={1.75} />} label="Time block" hint="Hours that repeat each week, like Available or Focus" onClick={newBlock} />
        </div>
      </Sheet>

      {/* ⋯ menu: which task priorities show, Trash, Help */}
      <Sheet open={showMore} onClose={() => setShowMore(false)} title="Calendar options">
        <div className="px-3 pt-2 pb-1 min-[900px]:pt-3">
          <p className="section-label px-3 pb-1">Show tasks</p>
          {PRIORITIES.map(p => (
            <SheetRow
              key={p}
              icon={<span className="w-5 inline-flex justify-center">{shownPriorities.includes(p) && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label={`${p} priority`}
              active={shownPriorities.includes(p)}
              onClick={() => togglePriority(p)}
            />
          ))}
          <div className="my-2 border-t border-charcoal-200 dark:border-charcoal-800" />
          <p className="section-label px-3 pb-1">Time blocks</p>
          <SheetRow
            icon={<span className="w-5 inline-flex justify-center">{showBlocks && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
            label="Show in the day list"
            active={showBlocks}
            onClick={() => setShowBlocks(!showBlocks)}
          />
          {viewBlocks.map(b => (
            <SheetRow
              key={b.id}
              icon={<span className="w-5 inline-flex justify-center"><span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: kindColor(b) }} /></span>}
              label={`${b.title}${b.scope === 'family' ? ' 🏠' : ''}`}
              hint={`${daysSummary(b.weekdays)} · ${hoursSummary(b)}${b.owner && b.owner !== user?.name ? ` · ${b.owner}` : ''}`}
              onClick={canEditItem(user, b) ? () => openBlock(b) : undefined}
            />
          ))}
          {!readOnly && (
            <SheetRow icon={<Plus className="w-4 h-4" strokeWidth={1.75} />} label="New time block" onClick={newBlock} />
          )}
          {canShareBusy && (
            <SheetRow
              icon={<span className="w-5 inline-flex justify-center">{sharingBusy && <Check className="w-4 h-4" strokeWidth={2} />}</span>}
              label="Show my filled time as Busy"
              hint="Other Parents see start and end only, never what it is"
              wrapHint
              active={sharingBusy}
              onClick={toggleSharingBusy}
            />
          )}
          <div className="my-2 border-t border-charcoal-200 dark:border-charcoal-800" />
          <SheetRow
            icon={layout === 'month' ? <Rows3 className="w-4 h-4" strokeWidth={1.75} /> : <CalendarDays className="w-4 h-4" strokeWidth={1.75} />}
            label={layout === 'month' ? 'Day list' : 'Month'}
            onClick={() => { setShowMore(false); setLayout(layout === 'month' ? 'agenda' : 'month') }}
          />
          <SheetRow icon={<Trash2 className="w-4 h-4" strokeWidth={1.75} />} label="Trash" onClick={() => navigate('/trash?module=calendar')} />
          <SheetRow icon={<CircleHelp className="w-4 h-4" strokeWidth={1.75} />} label="How to use Calendar" onClick={() => navigate('/help#calendar')} />
        </div>
      </Sheet>

      {showModal && (
        <TaskModal
          task={editTask}
          defaultScope={newScope}
          onClose={() => { setShowModal(false); setEditTask(null) }}
          onSave={() => { setShowModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowModal(false); setEditTask(null); load() }}
        />
      )}
      {blockModal && (
        <TimeBlockModal
          block={blockModal.block}
          defaultScope={newScope}
          onClose={() => setBlockModal(null)}
          onSave={() => { setBlockModal(null); load() }}
        />
      )}
      {showEventModal && (
        <EventModal
          event={editEvent}
          defaultDate={selected || undefined}
          defaultScope={newScope}
          onClose={() => { setShowEventModal(false); setEditEvent(null) }}
          onSave={() => { setShowEventModal(false); setEditEvent(null); load() }}
        />
      )}
    </div>
  )
}

function Agenda({ days, selected, events, tasks, blocks: timeBlocks, busy, onAdd, ...rest }) {
  const blocks = days.map(ds => ({ ds, items: itemsOn(ds, events, tasks, rest.todayIso, timeBlocks, busy) }))
  const anything = blocks.some(b => b.items.length > 0)
  if (!anything) {
    return (
      <p className="text-sm text-charcoal-500 dark:text-charcoal-400 py-2">
        Nothing planned this week.{' '}
        {onAdd && <button type="button" onClick={onAdd} className="text-orange-600 dark:text-orange-400 hover:underline">Add something</button>}
      </p>
    )
  }
  return (
    <div className="space-y-6">
      {blocks.map(b => (
        <DayBlock key={b.ds} ds={b.ds} items={b.items} alwaysShow={b.ds === selected} onAdd={onAdd} {...rest} />
      ))}
    </div>
  )
}

// One day: a heading ("Today Tue, Dec 1") and its rows. Empty days are left
// out unless it's the selected day.
function DayBlock({ ds, items, alwaysShow, onAdd, todayIso, now, ...rest }) {
  if (!items.length && !alwaysShow) return null
  const h = dayHeading(ds, todayIso)
  const isToday = ds === todayIso
  // Where the "now" line goes in today: before the first timed row that
  // hasn't started yet (after everything when the day's timed rows are over).
  let nowAt = -1
  if (isToday && items.some(x => x.at)) {
    const mins = nowMinutes(now)
    nowAt = items.findIndex(x => x.at && minutesOfDay(x.at) > mins)
    if (nowAt === -1) nowAt = items.length
  }
  return (
    <section aria-label={`${h.word} ${h.rest}`}>
      <h2 className="flex items-baseline gap-2 mb-2 px-1">
        <span className={`font-display text-lg font-semibold ${h.today ? 'text-orange-600 dark:text-orange-400' : ''}`}>{h.word}</span>
        <span className="text-sm text-charcoal-500 dark:text-charcoal-400">{h.rest}</span>
      </h2>
      {items.length === 0 ? (
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 px-1">
          Nothing planned.{' '}
          {onAdd && <button type="button" onClick={onAdd} className="text-orange-600 dark:text-orange-400 hover:underline">Add something</button>}
        </p>
      ) : (
        <ul className="card overflow-hidden">
          {items.map((x, i) => (
            <AgendaRow key={x.key} entry={x} first={i === 0} nowBefore={nowAt === i} todayIso={todayIso} {...rest} />
          ))}
          {nowAt === items.length && <NowLine />}
        </ul>
      )}
    </section>
  )
}

// A thin orange line across today's list where "now" is (new idea, 2026-11-30).
// It starts at the colour bars: row padding 1rem + time column + 0.75rem gap.
function NowLine() {
  return (
    <li aria-label="Now" className="relative h-0">
      <span className="absolute left-[6rem] sm:left-[7rem] right-4 -top-[5px] flex items-center z-10 pointer-events-none" aria-hidden="true">
        <span className="w-2.5 h-2.5 rounded-full bg-orange-500 shrink-0" />
        <span className="h-0.5 flex-1 bg-orange-500" />
      </span>
    </li>
  )
}

function TimeCell({ start, end, allDay, late }) {
  return (
    <span className="w-[4.5rem] sm:w-[5.5rem] shrink-0 text-right pt-0.5 tabular-nums">
      {late ? (
        <span className="text-sm text-red-600 dark:text-red-400">{late}</span>
      ) : allDay ? (
        <span className="text-sm text-charcoal-500 dark:text-charcoal-400">All day</span>
      ) : (
        <>
          <span className="block text-sm font-medium">{fmtTime(start)}</span>
          {end && <span className="block text-xs text-charcoal-500 dark:text-charcoal-400">{fmtTime(end)}</span>}
        </>
      )}
    </span>
  )
}

function AgendaRow({ entry, first, nowBefore, user, readOnly, onOpenEvent, onOpenTask, onFinishTask, onOpenBlock, todayIso }) {
  const divider = first ? '' : 'border-t border-charcoal-200 dark:border-charcoal-800'
  const base = 'w-full flex items-start gap-3 px-4 py-3 min-h-[56px] text-left'
  const home = <span aria-label="Family" title="Family"> 🏠</span>

  let body
  if (entry.kind === 'holiday') {
    body = (
      <div className={base}>
        <TimeCell allDay />
        <span className="w-1 self-stretch rounded-full bg-amber-400 shrink-0" aria-hidden="true" />
        <span className="flex-1 min-w-0 text-[15px] break-words">🎉 {entry.title}</span>
      </div>
    )
  } else if (entry.kind === 'block') {
    // A time block: a tinted band in its kind's colour, the way Google and
    // Apple Calendar shade working hours and focus time behind the day.
    const b = entry.item
    const occ = entry.occ
    const color = kindColor(b)
    const editable = canEditItem(user, b)
    const Tag = editable ? 'button' : 'div'
    const whose = b.owner && b.owner !== user?.name ? b.owner : ''
    const meta = [
      kindOf(b).label !== b.title && kindOf(b).label,
      occ.exception ? `Changed for this day${occ.note ? `: ${occ.note}` : ''}` : `↻ ${daysSummary(b.weekdays)}`,
      occ.overnight && 'ends the next day',
      whose,
    ]
    body = (
      <Tag
        type={editable ? 'button' : undefined}
        onClick={editable ? () => onOpenBlock(b) : undefined}
        className={`${base} ${editable ? 'hover:brightness-95 dark:hover:brightness-110 transition' : ''}`}
        style={{ backgroundColor: kindTint(b) }}
      >
        <TimeCell start={occ.start_time} end={occ.end_time} />
        <span className="w-1 self-stretch rounded-full shrink-0" style={{ backgroundColor: color }} aria-hidden="true" />
        <span className="flex-1 min-w-0">
          <span className="block text-[15px] break-words">{b.title}{isFamily(b) && home}</span>
          <span className="block text-[13px] text-charcoal-500 dark:text-charcoal-400 break-words mt-0.5">
            {meta.filter(Boolean).join(' · ')}
          </span>
        </span>
      </Tag>
    )
  } else if (entry.kind === 'busy') {
    // Someone else's private time: grey, nothing to open.
    const b = entry.item
    body = (
      <div className={`${base} bg-charcoal-100 dark:bg-charcoal-800/60`}>
        <TimeCell start={b.start_time} end={b.end_time} />
        <span className="w-1 self-stretch rounded-full bg-charcoal-400 shrink-0" aria-hidden="true" />
        <span className="flex-1 min-w-0 text-charcoal-500 dark:text-charcoal-400">
          <span className="block text-[15px]">Busy</span>
          <span className="block text-[13px] break-words mt-0.5">{b.person}{b.ends_next_day && ' · ends the next day'}</span>
        </span>
      </div>
    )
  } else if (entry.kind === 'event') {
    const ev = entry.item
    const multi = ev.end_date && ev.end_date !== ev.start_date
    const note = (ev.notes || '').split('\n')[0].trim()
    const span = multi ? `${parseIso(ev.start_date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} – ${parseIso(ev.end_date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}` : ''
    const editable = canEditItem(user, ev)
    const Tag = editable ? 'button' : 'div'
    body = (
      <Tag type={editable ? 'button' : undefined} onClick={editable ? () => onOpenEvent(ev) : undefined} className={`${base} ${editable ? 'hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors' : ''}`}>
        <TimeCell start={entry.at} end={entry.at ? ev.end_time : null} allDay={!entry.at} />
        <span
          className="w-1 self-stretch rounded-full shrink-0"
          style={{ backgroundColor: EVENT_COLORS[ev.color] || EVENT_COLORS.blue }}
          aria-hidden="true"
        />
        <span className="flex-1 min-w-0">
          <span className="block text-[15px] break-words">{ev.title}{isFamily(ev) && home}</span>
          {(note || span || (isFamily(ev) && ev.created_by && ev.created_by !== user?.name)) && (
            <span className="block text-[13px] text-charcoal-500 dark:text-charcoal-400 break-words mt-0.5">
              {[span, note, isFamily(ev) && ev.created_by && ev.created_by !== user?.name ? `Added by ${ev.created_by}` : ''].filter(Boolean).join(' · ')}
            </span>
          )}
        </span>
      </Tag>
    )
  } else {
    const t = entry.item
    const meta = []
    if (isFamily(t)) meta.push(<span key="f"><span aria-label="Family">🏠</span> {t.assigned_to ? (t.assigned_to === user?.name ? 'you' : t.assigned_to) : 'Family'}</span>)
    if (t.priority === 'High') meta.push(<span key="p">High</span>)
    if (t.recurrence) meta.push(<span key="r">↻ Repeats</span>)
    if (entry.late) meta.unshift(<span key="o" className="text-red-600 dark:text-red-400">Overdue</span>)
    body = (
      <div className={`${base} ${readOnly ? '' : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40 transition-colors cursor-pointer'}`} onClick={() => onOpenTask(t)}>
        <TimeCell start={entry.at} allDay={!entry.at} late={entry.late ? dayWord(t.due_date, todayIso) : null} />
        <TickCircle done={t.status === 'done'} onClick={() => onFinishTask(t)} disabled={readOnly || !canCompleteItem(user, t)} label={t.status === 'done' ? `Mark "${t.title}" not done` : `Mark "${t.title}" done`} />
        <span className="flex-1 min-w-0">
          <span className="block text-[15px] break-words">{t.title}</span>
          {meta.length > 0 && (
            <span className="block text-[13px] text-charcoal-500 dark:text-charcoal-400 mt-0.5">
              {meta.map((m, i) => <span key={i}>{i > 0 && ' · '}{m}</span>)}
            </span>
          )}
        </span>
      </div>
    )
  }

  return (
    <>
      {nowBefore && <NowLine />}
      <li className={divider}>{body}</li>
    </>
  )
}
