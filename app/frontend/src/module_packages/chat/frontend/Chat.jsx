import { useState, useRef, useEffect } from 'react'
import {
  ArrowUp, BookOpen, CalendarPlus, Check, ChevronDown, ChevronRight, Circle, CircleCheck, CircleHelp,
  Hourglass, ListChecks, MessageCircleQuestion, MessagesSquare, MoreHorizontal, PanelLeft, Search,
  ShieldCheck, SquareCheck, SquarePen, StickyNote, Trash2, X, Zap,
} from 'lucide-react'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { chat as chatApi } from './api'
import { suggestions as sugApi, brain as brainApi, aiUsage as aiUsageApi } from '../../../lib/api'
import { dashboards as dashboardsApi } from '../../dashboard/frontend/api'
import { useAuth } from '../../../lib/auth'
import DashboardGrid from '../../../components/dashboard/DashboardGrid'
import { BLOCK_REGISTRY } from '../../../components/dashboard/blockRegistry'
import { useToast } from '../../../lib/toast'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

const _DASHBOARD_PREVIEW_TOOLS = new Set(['add_dashboard_block', 'update_dashboard_block'])

// Client-only pointer to the chat_id last on screen — NOT a cache of the
// conversation itself (that always loads fresh from the server via
// GET /chat/sessions + the archive file). Lets a page reload reopen the same
// conversation without keeping the Chat module "running" in the background.
// "New Chat" mints a fresh id and writes it here too, but since no session
// exists server-side until the first message is actually sent, a reload
// right after clicking New Chat (with nothing sent yet) finds no matching
// session below and correctly lands on a blank chat — matching the app's own
// "New Chat then reopen should start fresh" rule for free, with no separate
// "is this fresh" flag to keep in sync.
//
// The last-open conversation pointer, so a reload reopens it.
const LAST_CHAT_KEY = 'lc_chat_last_id'

// Chat, redesigned 2026-11-30 to read like iMessage / ChatGPT (mockup
// ALTAIR/projects/logcoreos/ui-redesign/mockups/chat.html): a slim header
// (saved chats, the chat's name, ⋯ with Memory and the rest, new chat), your
// messages in navy bubbles, the AI's answers as plain text, calmer plan and
// approval cards (one line per change, one orange button + "Not now"), the
// mode as a small pill inside the message box, a send button that stays grey
// until there's text, and idea pills on a brand-new chat.

// How the AI acts on what you ask (the `mode` sent with each message).
const CHAT_MODES = [
  { id: 'approve',  label: 'Ask first',  desc: 'Asks before each change', Icon: CircleCheck },
  { id: 'plan',     label: 'Plan first', desc: 'Shows a plan before acting', Icon: ListChecks },
  { id: 'auto',     label: 'Auto',       desc: 'Makes changes without asking', Icon: Zap },
  { id: 'research', label: 'Research',   desc: 'Reads and searches the web, changes nothing', Icon: Search },
]

// Ideas on a brand-new chat; a tap sends it.
const CHAT_SUGGESTIONS = ['Plan our week', "What's on today?", "What's due this week?", 'Help me write a note']

// A 44 px tap area on phones around a smaller-looking pill.
const _HIT44 = "relative before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-[''] md:before:hidden"


// Dependency-free markdown rendering (2026-08-10) — no npm registry access in
// this environment, so this hand-rolls just the subset the agent's replies
// actually use rather than pulling in a library. Real React elements only,
// never dangerouslySetInnerHTML.
const _INLINE_PATTERNS = [
  { type: 'code', re: /`([^`]+)`/ },
  { type: 'link', re: /\[([^\]]+)\]\(([^)\s]+)\)/ },
  { type: 'bold', re: /\*\*([^*]+)\*\*/ },
  { type: 'italic', re: /\*([^*]+)\*/ },
]

function renderInline(text, keyPrefix) {
  const out = []
  let remaining = text
  let key = 0
  while (remaining.length > 0) {
    let best = null
    for (const pattern of _INLINE_PATTERNS) {
      const m = pattern.re.exec(remaining)
      if (m && (!best || m.index < best.match.index)) best = { pattern, match: m }
    }
    if (!best) { out.push(remaining); break }
    const { pattern, match } = best
    if (match.index > 0) out.push(remaining.slice(0, match.index))
    const k = `${keyPrefix}-${key++}`
    if (pattern.type === 'code') {
      out.push(<code key={k} className="px-1 py-0.5 rounded bg-charcoal-100 dark:bg-charcoal-800 text-[0.85em] font-mono">{match[1]}</code>)
    } else if (pattern.type === 'link') {
      const url = match[2]
      // Only render as a real link when the scheme is safe (http/https/mailto)
      // or it's an in-app relative path (e.g. /help#finance). Anything else —
      // javascript:, data:, etc — renders as plain text instead, since this
      // text can echo back web-search results or Brain content the AI read,
      // not just the model's own trusted output.
      const safe = /^(https?:|mailto:)/i.test(url) || url.startsWith('/')
      if (!safe) {
        out.push(match[1])
      } else {
        const external = /^https?:\/\//i.test(url)
        out.push(
          <a key={k} href={url} className="text-orange-500 hover:underline" {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
            {match[1]}
          </a>
        )
      }
    } else if (pattern.type === 'bold') {
      out.push(<strong key={k} className="font-semibold">{match[1]}</strong>)
    } else {
      out.push(<em key={k}>{match[1]}</em>)
    }
    remaining = remaining.slice(match.index + match[0].length)
  }
  return out
}

// Line-by-line block parser: headings, fenced code, bullet/numbered lists,
// plain paragraphs. Deliberately not CommonMark-complete — covers what the
// agent's own replies actually use.
function Markdown({ text }) {
  // A message with no text (e.g. a turn that was pure tool-call, no prose)
  // must render as empty, not crash the whole page — 2026-08-16, real
  // crash: "undefined is not an object (evaluating 'e.split')" the first
  // time a dashboard resize/move was requested.
  const lines = (text || '').split('\n')
  const blocks = []
  let list = null // { ordered, items }

  function flushList() {
    if (!list) return
    const Tag = list.ordered ? 'ol' : 'ul'
    const cls = list.ordered ? 'list-decimal pl-5 space-y-0.5' : 'list-disc pl-5 space-y-0.5'
    blocks.push(
      <Tag key={`b${blocks.length}`} className={cls}>
        {list.items.map((item, idx) => <li key={idx}>{renderInline(item, `b${blocks.length}-${idx}`)}</li>)}
      </Tag>
    )
    list = null
  }

  let i = 0
  while (i < lines.length) {
    const line = lines[i]

    if (line.trim().startsWith('```')) {
      flushList()
      const codeLines = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith('```')) { codeLines.push(lines[i]); i++ }
      i++
      blocks.push(
        <pre key={`b${blocks.length}`} className="bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-2.5 my-1 overflow-x-auto text-xs">
          <code className="font-mono">{codeLines.join('\n')}</code>
        </pre>
      )
      continue
    }

    const heading = /^(#{1,3})\s+(.*)$/.exec(line)
    if (heading) {
      flushList()
      const level = heading[1].length
      const HTag = level === 1 ? 'h3' : level === 2 ? 'h4' : 'h5'
      const size = level === 1 ? 'text-base font-bold' : level === 2 ? 'text-sm font-bold' : 'text-sm font-semibold'
      blocks.push(<HTag key={`b${blocks.length}`} className={`${size} mt-1.5 mb-0.5`}>{renderInline(heading[2], `b${blocks.length}`)}</HTag>)
      i++
      continue
    }

    const bullet = /^\s*[-*]\s+(.*)$/.exec(line)
    if (bullet) {
      if (!list || list.ordered) { flushList(); list = { ordered: false, items: [] } }
      list.items.push(bullet[1])
      i++
      continue
    }

    const numbered = /^\s*\d+\.\s+(.*)$/.exec(line)
    if (numbered) {
      if (!list || !list.ordered) { flushList(); list = { ordered: true, items: [] } }
      list.items.push(numbered[1])
      i++
      continue
    }

    flushList()
    if (line.trim() === '') { i++; continue }
    blocks.push(<p key={`b${blocks.length}`}>{renderInline(line, `b${blocks.length}`)}</p>)
    i++
  }
  flushList()

  return <div className="space-y-2">{blocks}</div>
}

// Rich preview for a pending Dashboard-tool approval (2026-08-09) — reuses the
// real DashboardGrid/BlockRenderer rendering path in read-only mode instead of
// ApprovalCard's plain tool/input bullet list, scoped to the two tools where
// there's an existing dashboard to show. create_dashboard has no prior state
// to preview against, so it falls back to ApprovalCard alone.
function DashboardBlockPreview({ step }) {
  const [rendered, setRendered] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    setRendered(null)
    setFailed(false)
    dashboardsApi.render(step.input.dashboard_id)
      .then(r => { if (!cancelled) setRendered(r) })
      .catch(() => { if (!cancelled) setFailed(true) })
    return () => { cancelled = true }
  }, [step.input.dashboard_id])

  if (failed || !rendered) return null

  function nextRow(blocks, bp) {
    return blocks.reduce((max, b) => {
      const l = b.layout?.[bp]
      if (!l) return max
      return Math.max(max, (Number(l.y) || 0) + (Number(l.h) || 0))
    }, 0)
  }

  let previewBlocks
  if (step.tool === 'add_dashboard_block') {
    const meta = BLOCK_REGISTRY[step.input.type]
    // step.input.layout is the agent's own optional size override (2026-08-15)
    // — preview it accurately rather than always showing the default size.
    const w = step.input.layout?.w || meta?.defaultLayout?.w || 12
    const h = step.input.layout?.h || meta?.defaultLayout?.h || 9
    const pending = {
      id: '__pending__',
      type: step.input.type,
      config: step.input.config || {},
      ok: false,
      locked_reason: 'pending_approval',
      layout: {
        lg: { x: 0, y: nextRow(rendered.blocks, 'lg'), w, h },
        sm: { x: 0, y: nextRow(rendered.blocks, 'sm'), w: 12, h },
      },
    }
    previewBlocks = [...rendered.blocks, pending]
  } else if (step.tool === 'update_dashboard_block') {
    if (!rendered.blocks.some(b => b.id === step.input.block_id)) return null
    previewBlocks = rendered.blocks.map(b => {
      if (b.id !== step.input.block_id) return b
      // step.input.layout is the agent's own optional position/size override
      // (2026-08-15) — x/w only change on lg (mobile stays full-width at
      // x=0), height changes on both, mirroring agent_service.py's own
      // _apply_layout_override so the preview matches what will actually
      // be saved.
      const override = step.input.layout
      const layout = override
        ? {
            lg: {
              ...b.layout.lg,
              ...(override.x != null ? { x: override.x } : {}),
              ...(override.y != null ? { y: override.y } : {}),
              ...(override.w ? { w: override.w } : {}),
              ...(override.h ? { h: override.h } : {}),
            },
            sm: { ...b.layout.sm, ...(override.h ? { h: override.h } : {}) },
          }
        : b.layout
      return { ...b, config: step.input.config || {}, layout, ok: false, locked_reason: 'pending_approval' }
    })
  } else {
    return null
  }

  return (
    <div className="chat-fade-in mt-3 border border-charcoal-200 dark:border-charcoal-800 rounded-[var(--card-radius)] p-3 bg-charcoal-50 dark:bg-charcoal-950">
      <p className="section-label mb-2">👁 Preview</p>
      {/* editing=true so BlockRenderer shows icon+label headers (view mode hides
          them entirely); pointer-events-none makes the real drag/resize
          wiring inert since this is a read-only preview, not an editor. */}
      <div className="pointer-events-none">
        <DashboardGrid
          blocks={previewBlocks}
          editing={true}
          blocksLocked={true}
          onRemoveBlock={() => {}}
          onEditBlock={() => {}}
          onBlockAction={() => {}}
          onLayoutChange={() => {}}
        />
      </div>
    </div>
  )
}

// The changes a plan or an approval card lists, one calm line each, with an
// icon for the kind of thing it touches.
function changeIcon(text) {
  const t = String(text || '').toLowerCase()
  if (/(event|calendar|schedule|appointment)/.test(t)) return CalendarPlus
  if (/(task|to-?do|remind|chore)/.test(t)) return SquareCheck
  if (/(note|journal)/.test(t)) return StickyNote
  return Circle
}

// "create_task" -> "Create task"
function toolWords(tool) {
  const words = String(tool || '').replaceAll('_', ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

// The one value that says what a change is about ("Soccer practice").
function changeSubject(input) {
  if (!input || typeof input !== 'object') return ''
  for (const key of ['title', 'name', 'summary', 'text', 'description', 'path', 'content']) {
    const v = input[key]
    if (typeof v === 'string' && v.trim()) return v.trim().length > 80 ? `${v.trim().slice(0, 79)}…` : v.trim()
  }
  return ''
}

const _ADD_RE = /^\s*(add|create|new|schedule|make|put)\b/i

function CardButtons({ yes, onYes, onNo }) {
  return (
    <div className="flex gap-2 mt-3">
      <button type="button" onClick={onYes} className="btn-primary flex-1 sm:flex-none sm:min-w-[10rem] min-h-11 md:min-h-0">{yes}</button>
      <button type="button" onClick={onNo} className="btn-secondary min-h-11 md:min-h-0">Not now</button>
    </div>
  )
}

function ProposalCard({ step, onConfirm, onCancel }) {
  const { summary } = step
  const actions = step.actions || []
  const n = actions.length
  const adds = n > 0 && actions.every(a => _ADD_RE.test(String(a)))
  const yes = n > 1 ? (adds ? `Add all ${n}` : `Approve all ${n}`) : (adds ? 'Add it' : 'Approve')
  return (
    <div className="chat-fade-in mt-3 card p-4">
      <p className="flex items-center gap-2 text-sm">
        <ListChecks className="w-4 h-4 shrink-0" strokeWidth={2} />
        <span className="font-semibold text-fg">Proposed plan</span>
        {n > 0 && <span className="text-charcoal-500 dark:text-charcoal-400">· {n} change{n === 1 ? '' : 's'}</span>}
      </p>
      {summary && <p className="text-sm text-charcoal-600 dark:text-charcoal-300 mt-1.5">{renderInline(summary, 'proposal-summary')}</p>}
      {n > 0 && (
        <ul className="mt-2">
          {actions.map((a, i) => {
            const Icon = changeIcon(a)
            return (
              <li key={i} className="flex items-start gap-3 py-2.5 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800">
                <Icon className="w-4 h-4 mt-0.5 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} />
                <span className="text-sm text-fg min-w-0 break-words">{renderInline(String(a), `proposal-action-${i}`)}</span>
              </li>
            )
          })}
        </ul>
      )}
      <CardButtons yes={yes} onYes={onConfirm} onNo={onCancel} />
    </div>
  )
}

function ApprovalCard({ steps, onApprove, onDeny }) {
  const [details, setDetails] = useState(false)
  const n = steps.length
  const adds = steps.every(s => /^(add|create)_/.test(s.tool || ''))
  const yes = n > 1 ? (adds ? `Add all ${n}` : `Approve all ${n}`) : (adds ? 'Add it' : 'Approve')
  return (
    <div className="chat-fade-in mt-3 card p-4">
      <p className="flex items-center gap-2 text-sm">
        <ShieldCheck className="w-4 h-4 shrink-0" strokeWidth={2} />
        <span className="font-semibold text-fg">Waiting for your OK</span>
        <span className="text-charcoal-500 dark:text-charcoal-400">· {n} change{n === 1 ? '' : 's'}</span>
      </p>
      <ul className="mt-2">
        {steps.map((s, i) => {
          const Icon = changeIcon(s.tool)
          const subject = changeSubject(s.input)
          return (
            <li key={i} className="flex items-start gap-3 py-2.5 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800">
              <Icon className="w-4 h-4 mt-0.5 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} />
              <span className="text-sm min-w-0 break-words">
                <span className="text-fg">{toolWords(s.tool)}</span>
                {subject && <span className="text-charcoal-500 dark:text-charcoal-400"> · {subject}</span>}
                {details && s.input && Object.keys(s.input).length > 0 && (
                  <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 mt-1">
                    {Object.entries(s.input).map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`).join(', ')}
                  </span>
                )}
              </span>
            </li>
          )
        })}
      </ul>
      <button
        type="button"
        onClick={() => setDetails(d => !d)}
        className="text-xs text-charcoal-500 dark:text-charcoal-400 hover:text-fg inline-flex items-center gap-1 mt-1 min-h-8"
        aria-expanded={details}
      >
        {details ? <ChevronDown className="w-3.5 h-3.5" strokeWidth={2} /> : <ChevronRight className="w-3.5 h-3.5" strokeWidth={2} />}
        {details ? 'Hide details' : 'Show details'}
      </button>
      <CardButtons yes={yes} onYes={onApprove} onNo={onDeny} />
    </div>
  )
}

function AskUserQuestionCard({ step, onSubmit }) {
  const [selected, setSelected] = useState(step.multi_select ? [] : null)
  const options = step.options || []

  function toggle(label) {
    if (step.multi_select) {
      setSelected(prev => prev.includes(label) ? prev.filter(l => l !== label) : [...prev, label])
    } else {
      setSelected(label)
    }
  }

  function submit() {
    const answer = step.multi_select ? selected : (selected ? [selected] : [])
    if (answer.length === 0) return
    onSubmit(answer)
  }

  const hasSelection = step.multi_select ? selected.length > 0 : !!selected

  return (
    <div className="chat-fade-in mt-3 card p-4">
      <p className="flex items-center gap-2 text-sm">
        <MessageCircleQuestion className="w-4 h-4 shrink-0" strokeWidth={2} />
        <span className="font-semibold text-fg">{step.header || 'A quick question'}</span>
      </p>
      <p className="text-sm text-fg mt-1.5 mb-2">{step.question}</p>
      <div className="mb-3">
        {options.map((o, i) => {
          const isChecked = step.multi_select ? selected.includes(o.label) : selected === o.label
          return (
            <label key={i} className="flex items-start gap-3 py-2.5 min-h-11 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800 text-sm cursor-pointer">
              <input
                type={step.multi_select ? 'checkbox' : 'radio'}
                name={`ask-user-question-${step.step}`}
                checked={isChecked}
                onChange={() => toggle(o.label)}
                className="mt-0.5 w-4 h-4 shrink-0 accent-orange-500"
              />
              <span className="min-w-0">
                <span className="font-medium text-fg">{o.label}</span>
                {o.description && <span className="text-charcoal-500 dark:text-charcoal-400"> · {o.description}</span>}
              </span>
            </label>
          )
        })}
      </div>
      <button type="button" onClick={submit} disabled={!hasSelection} className="btn-primary min-h-11 md:min-h-0">
        Answer
      </button>
    </div>
  )
}

function UsageConfirmCard({ onContinue, onCancel }) {
  return (
    <div className="chat-fade-in mt-3 card p-4 border-red-500/40 dark:border-red-500/40">
      <p className="text-sm font-semibold text-red-600 dark:text-red-400">You&apos;ve reached your AI limit for now.</p>
      <div className="flex flex-wrap gap-2 mt-3">
        <button type="button" onClick={onContinue} className="btn-primary min-h-11 md:min-h-0">Continue anyway</button>
        <button type="button" onClick={onCancel} className="btn-secondary min-h-11 md:min-h-0">Never mind</button>
      </div>
    </div>
  )
}

// Shape thread state into a history the /chat validator accepts: no injected
// proactive notifications, must start with a user message and end with an
// assistant one (older archives can carry leading notification messages).
function toApiHistory(msgs) {
  const h = msgs.filter(m => !m._proactive).map(m => ({ role: m.role, content: m.content }))
  while (h.length && h[0].role !== 'user') h.shift()
  while (h.length && h[h.length - 1].role !== 'assistant') h.pop()
  return h
}

// sendResume's own history — deliberately NOT toApiHistory. messages.slice(1,
// -1) at the moment a turn is paused always ends with the *user* message
// that triggered the still-pending assistant reply (a normal alternating
// conversation always has a user turn directly before an assistant one) —
// toApiHistory's trailing-pop assumes a dangling non-assistant entry is
// leftover cruft to discard, so it silently dropped that real, current user
// message every single time a turn was resumed. The server then archived
// `history + [resumed reply]` with that user turn missing, leaving two
// assistant entries adjacent in the saved .md file — invisible in the same
// live session (local `messages` state itself stayed fine), but the next
// time that archive was reloaded (a page remount, navigating away and
// back, reopening from the Chats drawer — all now more frequent since the
// 2026-08-15 background-multi-chat work), the corrupted pair loaded straight
// into `messages`, and the very next real send 422'd with "History message N
// has unexpected role 'assistant'" (found 2026-08-15, reported as "chat
// breaks after accepting an approval card").
function toResumeHistory(msgs) {
  const h = msgs.filter(m => !m._proactive).map(m => ({ role: m.role, content: m.content }))
  while (h.length && h[0].role !== 'user') h.shift()
  return h
}

function StepTrace({ steps }) {
  const [expanded, setExpanded] = useState({})

  if (!steps || steps.length === 0) return null

  const toolSteps = steps.filter(s => s.type === 'tool_call' || s.type === 'thought')

  return (
    <div className="mt-2 text-xs">
      <button
        onClick={() => setExpanded(p => ({ ...p, _open: !p._open }))}
        className="flex items-center gap-1 text-charcoal-400 dark:text-charcoal-500 hover:text-orange-500 transition-colors mb-1"
      >
        {expanded._open ? <ChevronDown className="w-3.5 h-3.5" strokeWidth={2} /> : <ChevronRight className="w-3.5 h-3.5" strokeWidth={2} />}
        <span>{toolSteps.filter(s => s.type === 'tool_call').length} action{toolSteps.filter(s => s.type === 'tool_call').length !== 1 ? 's' : ''} taken</span>
      </button>

      {expanded._open && (
        <div className="space-y-1.5 pl-3 border-l-2 border-charcoal-200 dark:border-charcoal-800">
          {toolSteps.map((s, i) => {
            if (s.type === 'thought') {
              return (
                <div key={i} className="bg-charcoal-50 dark:bg-charcoal-800 rounded px-2 py-1 italic text-charcoal-500 dark:text-charcoal-400">
                  ◎ {s.content}
                </div>
              )
            }

            const hasError = typeof s.output === 'object' && s.output?.error
            const isOpen = expanded[i]

            return (
              <div
                key={i}
                className={`rounded-md border ${hasError ? 'border-red-300 dark:border-red-800' : 'border-charcoal-200 dark:border-charcoal-800'}`}
              >
                <button
                  onClick={() => setExpanded(p => ({ ...p, [i]: !p[i] }))}
                  className="w-full flex items-center gap-2 px-2 py-1 text-left hover:bg-charcoal-50 dark:hover:bg-charcoal-800 rounded"
                >
                  <span className="font-mono text-orange-500">{s.tool}</span>
                  {hasError && <span className="text-red-500 ml-auto">error</span>}
                  <span className="ml-auto text-charcoal-400">{isOpen ? <ChevronDown className="w-3.5 h-3.5" strokeWidth={2} /> : <ChevronRight className="w-3.5 h-3.5" strokeWidth={2} />}</span>
                </button>
                {isOpen && (
                  <div className="px-2 pb-2 space-y-1">
                    <div className="font-medium text-charcoal-400 dark:text-charcoal-500 mt-1">Input</div>
                    <pre className="bg-charcoal-50 dark:bg-charcoal-900 rounded p-1.5 overflow-x-auto text-xs">
                      {JSON.stringify(s.input, null, 2)}
                    </pre>
                    <div className="font-medium text-charcoal-400 dark:text-charcoal-500">Output</div>
                    <pre className={`rounded p-1.5 overflow-x-auto text-xs ${hasError ? 'bg-red-50 dark:bg-red-950 text-red-700 dark:text-red-300' : 'bg-charcoal-50 dark:bg-charcoal-900'}`}>
                      {JSON.stringify(s.output, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function greeting(user) {
  return {
    role: 'assistant',
    content: `Hi, ${user?.name?.split(' ')[0] || 'there'}, what can I help you with today?`,
    steps: [],
  }
}

export default function Chat() {
  const { user } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  // Stable per-conversation id (background execution + multi-conversation UI,
  // 2026-08-15) — minted the moment a genuinely new conversation starts, sent
  // with every /chat call for it, and used as the primary key for the "Chats"
  // list (GET /chat/sessions) instead of a raw filename. A ref mirrors the
  // state so async response handlers can tell, once a request finally
  // resolves, whether the user is STILL looking at the conversation it
  // belongs to (state closures capture the value at call time; the ref
  // always reads live) — if not, the reply is simply not applied to
  // `messages` here, since the server has already durably saved it and
  // indexed it as unread; reopening that conversation later picks it up.
  const [chatId, setChatId] = useState(() => {
    try {
      return localStorage.getItem(LAST_CHAT_KEY) || crypto.randomUUID()
    } catch {
      return crypto.randomUUID()
    }
  })
  const chatIdRef = useRef(chatId)
  chatIdRef.current = chatId
  const [messages, setMessages] = useState([greeting(user)])
  const [input, setInput] = useState('')
  // Which chat_ids currently have a request in flight — scoped per-
  // conversation (not one global boolean) so switching to a different, idle
  // conversation is never blocked by another one still generating.
  const [loadingIds, setLoadingIds] = useState(() => new Set())
  const loading = loadingIds.has(chatId)
  // chat_ids whose "Thinking…" state came from restoring a session that's
  // still `status: "running"` server-side (reopened after a reload, or
  // opened from the drawer/a deep link) rather than from this tab's own
  // in-flight send()/sendResume() call — those already know when they
  // finish via their own awaited promise; this is for the case where nobody
  // in this tab is actually waiting on anything (owner report, 2026-08-17:
  // "the chat bubble should stay displayed when the agent is running, but
  // it doesn't save" — the Thinking bubble is pure local state, so it never
  // reappeared on reopening a conversation that was genuinely still running).
  const [restoredRunningIds, setRestoredRunningIds] = useState(() => new Set())
  const [chatMode, setChatMode] = useState('approve')
  const [showModeDrawer, setShowModeDrawer] = useState(false)
  const [showMenu, setShowMenu] = useState(false)
  // The open chat's saved name ('' for a new chat: the first message stands in).
  const [chatTitle, setChatTitle] = useState('')
  const [showHistory, setShowHistory] = useState(false)
  const historyCardRef = useRef(null)
  // Found 2026-09-05 while systematically checking every popup in the app —
  // this Chats drawer had none of the standard modal protections (same gap
  // as Journal.jsx's near-identical history drawer, fixed the same day).
  useEscapeToClose(() => setShowHistory(false))
  useFocusTrap(historyCardRef, showHistory)
  useScrollLock(showHistory)
  const [sessions, setSessions] = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [usage, setUsage] = useState(null) // { mode, pct } — null until loaded
  const bottomRef = useRef(null)
  const inputRef = useRef(null)
  const modeRef = useRef(null)

  function setLoadingFor(id, isLoading) {
    setLoadingIds(prev => {
      const next = new Set(prev)
      if (isLoading) next.add(id)
      else next.delete(id)
      return next
    })
  }

  function refreshUsage() {
    aiUsageApi.me().then(setUsage).catch(() => {})
  }

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' })
  }, [messages])

  // Auto-grow the composer textarea with content, capped so it can't swallow
  // the whole screen; collapses back to one line once `input` is cleared.
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [input])

  useEffect(refreshUsage, [])

  // Poll a restored-as-running conversation until the server-side status
  // actually moves off "running" — nothing else in this tab is watching it
  // (no live channel exists, same reasoning as the presence-ping design
  // elsewhere), so without this the Thinking bubble would stay stuck
  // forever, or the finished reply would only ever show up after a manual
  // reload. Reuses openSession() to pick up the final content once done —
  // that call re-derives everything (paused card, plain completion, etc.)
  // the normal way, so this doesn't need its own completion-handling logic.
  useEffect(() => {
    if (restoredRunningIds.size === 0) return
    const interval = setInterval(async () => {
      let list
      try {
        list = await chatApi.sessions()
      } catch {
        return // keep trying next tick
      }
      for (const id of restoredRunningIds) {
        const found = (list || []).find(s => s.chat_id === id)
        if (found && found.status === 'running') continue
        setRestoredRunningIds(prev => {
          const next = new Set(prev)
          next.delete(id)
          return next
        })
        setLoadingFor(id, false)
        if (chatIdRef.current === id && found) openSession(found)
      }
    }, 4000)
    return () => clearInterval(interval)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [restoredRunningIds])

  // Presence — pings the server so a completion/approval notification isn't
  // also sent for this chat while it's already visible live (2026-08-15,
  // owner ask: "only send a notification... when the user is not on that
  // module"). Pings immediately on mount and whenever chatId changes
  // (switching conversations, opening a session), then
  // every 20s while the tab stays open and visible — deliberately no ping
  // on backgrounding/leaving: presence just goes stale on its own (see
  // agent_service.is_chat_present's 45s window), no explicit "I left" call
  // needed. Pure server-side bookkeeping, no UI of its own — safe to add
  // without touching layout.
  useEffect(() => {
    function ping() {
      if (document.visibilityState === 'visible') chatApi.presence(chatId).catch(() => {})
    }
    ping()
    const interval = setInterval(ping, 20000)
    document.addEventListener('visibilitychange', ping)
    return () => {
      clearInterval(interval)
      document.removeEventListener('visibilitychange', ping)
    }
  }, [chatId])

  // Inject unread chat-delivery notifications as AI messages on mount
  useEffect(() => {
    sugApi.chatNotifications().then(notifs => {
      if (!Array.isArray(notifs)) return
      const unread = notifs.filter(n => !n.read && n.delivery === 'chat')
      if (unread.length === 0) return
      const injected = unread.map(n => ({
        role: 'assistant',
        content: `**${n.title}**\n\n${n.body}`,
        steps: [],
        _proactive: true,
      }))
      setMessages(prev => [prev[0], ...injected, ...prev.slice(1)])
      unread.forEach(n => sugApi.markRead(n.id).catch(() => {}))
    }).catch(() => {})
  }, [])

  // Close mode drawer when clicking outside
  useEffect(() => {
    if (!showModeDrawer) return
    function handler(e) {
      if (modeRef.current && !modeRef.current.contains(e.target)) setShowModeDrawer(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [showModeDrawer])

  // Persist which chat_id is on screen so a reload reopens the same
  // conversation. A plain pointer, not a cache of the conversation itself.
  useEffect(() => {
    try {
      localStorage.setItem(LAST_CHAT_KEY, chatId)
    } catch {
      /* ignore (private-browsing/storage-full) */
    }
  }, [chatId])

  // Look up the real content for the restored chatId (on mount). If it has no
  // server-side session yet (a brand new/never-sent chat_id, including right
  // after "New Chat"), there's nothing to load — land on a fresh blank chat.
  async function restoreLastChat() {
    let stored
    try {
      stored = localStorage.getItem(LAST_CHAT_KEY)
    } catch {
      stored = null
    }
    if (!stored) {
      setChatId(crypto.randomUUID())
      setMessages([greeting(user)])
      return
    }
    try {
      const list = await chatApi.sessions()
      const found = (list || []).find(s => s.chat_id === stored)
      if (found) {
        await openSession(found)
        return
      }
    } catch {
      /* fall through to a blank chat under the stored id below */
    }
    setChatId(stored)
    setMessages([greeting(user)])
  }

  // On first mount only, restore the last conversation.
  // Skipped when a `?chat_id=` deep link is present; that effect below owns
  // loading in that case.
  useEffect(() => {
    if (searchParams.get('chat_id')) return
    restoreLastChat()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Deep link (?chat_id=<id>) — the notification bell's "View →" on a chat
  // reply/approval-needed push lands here. Loads that conversation directly,
  // same as clicking it in the drawer (openSession below) — no separate
  // preview step, matching how every other module's own deep link works.
  useEffect(() => {
    const target = searchParams.get('chat_id')
    if (!target) return
    searchParams.delete('chat_id')
    setSearchParams(searchParams, { replace: true })
    chatApi.sessions().then(list => {
      const found = (list || []).find(s => s.chat_id === target)
      if (found) openSession(found)
    }).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])

  async function send(e, overrideMsg, modeOverride, acceptOverage) {
    e?.preventDefault()
    const msg = overrideMsg ?? input.trim()
    if (!msg || loading) return

    // Captured now, not read live later — if the user switches to a
    // different conversation (or a brand new one) before this resolves, the
    // response below must not land in whatever's currently on screen. The
    // request itself is never cancelled by switching (no AbortController),
    // and the server durably saves + indexes the result either way — this
    // guard only decides whether THIS component still shows it live.
    const sendingChatId = chatId
    const userMsg = { role: 'user', content: msg, steps: [] }
    const updated = [...messages, userMsg]
    setMessages(updated)
    if (!overrideMsg) setInput('')
    setLoadingFor(sendingChatId, true)

    try {
      const history = toApiHistory(updated.slice(1, -1))
      const res = await chatApi.send(sendingChatId, msg, history, modeOverride || chatMode, acceptOverage)
      if (chatIdRef.current === sendingChatId) {
        setMessages([...updated, {
          role: 'assistant',
          content: res.response,
          steps: res.steps || [],
          mode: res.mode,
          runId: res.run_id,
          triggerMsg: msg,
        }])
        chatApi.markSessionRead(sendingChatId).catch(() => {})
      }
      refreshUsage()
    } catch (err) {
      if (chatIdRef.current === sendingChatId) {
        setMessages([...updated, { role: 'assistant', content: `Error: ${err.message}`, steps: [] }])
      }
    } finally {
      setLoadingFor(sendingChatId, false)
      if (chatIdRef.current === sendingChatId) inputRef.current?.focus()
    }
  }

  // Enter submits (matches the old single-line input's behavior); Shift+Enter
  // inserts a real newline instead, now that this is a multi-line textarea.
  function handleComposerKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send(e)
    }
  }

  // Approve/Decline a paused write, or answer a paused clarifying question:
  // replays/answers the exact paused turn server-side instead of sending
  // synthetic chat text for the model to re-guess from.
  async function sendResume(runId, decision, answer) {
    if (loading) return
    const sendingChatId = chatId
    setLoadingFor(sendingChatId, true)
    try {
      // The pending turn (the message carrying the pending_write/pending_question/
      // pending_plan step) IS this same assistant turn, not a separate one —
      // replace it in place rather than appending. Appending left two consecutive
      // assistant messages, which breaks the strict user/assistant alternation
      // ChatRequest.history requires.
      // Use toResumeHistory, NOT toApiHistory — see its own comment above.
      // This array correctly ends in the user message whose reply is pending;
      // toApiHistory's trailing-pop is built for send()'s different shape and
      // would silently discard that message here.
      const history = toResumeHistory(messages.slice(1, -1))
      const res = await chatApi.resume(sendingChatId, runId, decision, history, answer)
      if (chatIdRef.current === sendingChatId) {
        setMessages(prev => [...prev.slice(0, -1), {
          role: 'assistant',
          content: res.response,
          steps: res.steps || [],
          mode: res.mode,
          runId: res.run_id,
        }])
        chatApi.markSessionRead(sendingChatId).catch(() => {})
      }
      refreshUsage()
    } catch (err) {
      if (chatIdRef.current === sendingChatId) {
        setMessages(prev => [...prev.slice(0, -1), { role: 'assistant', content: `Error: ${err.message}`, steps: [] }])
      }
    } finally {
      setLoadingFor(sendingChatId, false)
      if (chatIdRef.current === sendingChatId) inputRef.current?.focus()
    }
  }

  function newChat() {
    setChatId(crypto.randomUUID())
    setChatTitle('')
    setMessages([greeting(user)])
    setInput('')
  }

  // Multi-line messages: only the first line carries the **You**:/**AI**: marker,
  // so continuation lines must be accumulated — dropping them here truncates the
  // archive on the next auto-save overwrite.
  function parseSavedChat(content) {
    const parsed = []
    let current = null
    for (const line of content.split('\n')) {
      if (line.startsWith('**You**:')) {
        current = { role: 'user', content: line.slice(8).trimStart(), steps: [] }
        parsed.push(current)
      } else if (line.startsWith('**AI**:')) {
        current = { role: 'assistant', content: line.slice(7).trimStart(), steps: [] }
        parsed.push(current)
      } else if (current) {
        current.content += '\n' + line
      }
    }
    for (const m of parsed) m.content = m.content.trim()
    return parsed
  }

  // Opens a conversation directly into the main pane — no intermediate
  // preview/"Continue →" step (owner: keep the Chats button, but make it
  // open on click instead of a preview page). Works both from a drawer row
  // click and from the ?chat_id= deep link above.
  async function openSession(session) {
    setHistoryLoading(true)
    try {
      const file = await brainApi.getFile(`Chats/${session.filename}`)
      let parsed = parseSavedChat(file.content)
      // The archive itself only ever stores plain role/content turns, so a
      // conversation left mid-approval/question/plan reloaded the assistant's
      // prompt text fine but lost the actual interactive card — the user
      // could see "I need your approval..." but had no button to act on it
      // (reported 2026-08-15). If this session is still paused, re-fetch the
      // live pending-turn record and re-attach steps/mode/runId onto the
      // last (assistant) message, same shape a live pause response already
      // carries in send()/sendResume() above.
      if (
        (session.status === 'awaiting_approval' || session.status === 'awaiting_answer') &&
        parsed.length &&
        parsed[parsed.length - 1].role === 'assistant'
      ) {
        try {
          const pending = await chatApi.pending(session.chat_id)
          if (pending) {
            parsed = [
              ...parsed.slice(0, -1),
              { ...parsed[parsed.length - 1], steps: pending.steps || [], mode: pending.mode, runId: pending.run_id },
            ]
          }
        } catch {
          /* the plain text still loaded fine above — just no interactive card */
        }
      }
      setChatId(session.chat_id)
      setChatTitle(session.title || '')
      setMessages(parsed.length ? [greeting(user), ...parsed] : [greeting(user)])
      setShowHistory(false)
      chatApi.markSessionRead(session.chat_id).catch(() => {})
      setSessions(prev => prev.map(s => (s.chat_id === session.chat_id ? { ...s, unread: false } : s)))
      // Still genuinely running server-side (this tab isn't the one that
      // started it, or it survived a reload) — show the Thinking bubble and
      // start polling for it to finish, instead of silently looking idle.
      if (session.status === 'running') {
        setLoadingFor(session.chat_id, true)
        setRestoredRunningIds(prev => new Set(prev).add(session.chat_id))
      }
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' }), 50)
    } catch {
      toast.error('Failed to load that chat.')
    } finally {
      setHistoryLoading(false)
    }
  }

  async function deleteSession(session, e) {
    e.stopPropagation()
    try {
      await chatApi.deleteSaved(session.filename)
      setSessions(prev => prev.filter(s => s.chat_id !== session.chat_id))
      // Deleting the conversation currently on screen leaves nothing sensible
      // to keep showing — start fresh rather than displaying orphaned messages
      // a future send would try to (and fail to) re-save under a gone chat_id.
      if (session.chat_id === chatId) newChat()
    } catch (err) {
      toast.error(err.message || 'Failed to delete chat')
    }
  }

  async function openHistory() {
    setShowHistory(true)
    setHistoryLoading(true)
    try {
      const list = await chatApi.sessions()
      setSessions(list || [])
    } catch {
      setSessions([])
    } finally {
      setHistoryLoading(false)
    }
  }

  function fmtFilename(filename) {
    // "2026-06-21_14-30-00.md" → "Jun 21, 2026 · 2:30 PM"
    try {
      const [datePart, timePart] = filename.replace('.md', '').split('_')
      const [y, mo, d] = datePart.split('-')
      const [h, m] = timePart.split('-')
      const dt = new Date(+y, +mo - 1, +d, +h, +m)
      return dt.toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' })
    } catch { return filename }
  }

  const title = chatTitle || messages.find(m => m.role === 'user')?.content.split('\n')[0].slice(0, 60) || 'New chat'
  const isEmpty = messages.length === 1 && !loading
  const canSend = !!input.trim() && !loading
  const mode = CHAT_MODES.find(m => m.id === chatMode) || CHAT_MODES[0]
  const showUsage = usage && usage.mode !== 'off' && usage.pct !== null && usage.pct !== undefined

  return (
    <>
    <div className="max-w-3xl mx-auto w-full flex flex-col flex-1 min-h-0">
      {/* Slim header: saved chats, the chat's name, ⋯, new chat */}
      <div className="flex items-center gap-1 shrink-0 -mt-1 mb-1">
        <button type="button" onClick={openHistory} className="btn-icon w-11 h-11 shrink-0" title="Saved chats" aria-label="Saved chats">
          <PanelLeft className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <h1 className="flex-1 min-w-0 text-center text-base font-semibold text-fg truncate px-1">{title}</h1>
        <button type="button" onClick={() => setShowMenu(true)} className="btn-icon w-11 h-11 shrink-0" title="More" aria-label="More chat options">
          <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <button type="button" onClick={newChat} className="btn-icon w-11 h-11 shrink-0" title="New chat" aria-label="New chat">
          <SquarePen className="w-5 h-5" strokeWidth={1.75} />
        </button>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain">
        {isEmpty ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-4 py-10">
            <p className="font-display text-2xl text-fg">{messages[0].content}</p>
            <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-2 max-w-sm">
              Ask about your week, add things to the family plan, or look something up.
            </p>
          </div>
        ) : (
          <div className="space-y-5 pt-2 pb-4">
            {messages.map((m, i) => (
              m.role === 'user' ? (
                <div key={i} className="chat-fade-in flex justify-end">
                  <div className="max-w-[85%] md:max-w-[75%] px-4 py-2.5 rounded-2xl rounded-br-md bg-charcoal-800 text-white dark:bg-charcoal-700 text-[15px] leading-relaxed whitespace-pre-wrap break-words">
                    {m.content}
                  </div>
                </div>
              ) : (
                <div key={i} className="chat-fade-in min-w-0">
                  {m._proactive && <p className="section-label mb-1">A note from LogCore</p>}
                  <div className="text-[15px] leading-relaxed text-fg break-words">
                    <Markdown text={m.content} />
                  </div>
                  {(() => {
                    const proposalStep = m.steps?.find(s => s.type === 'pending_plan')
                    const pendingWrites = m.steps?.filter(s => s.type === 'pending_write') || []
                    const pendingQuestion = m.steps?.find(s => s.type === 'pending_question')
                    const isLastMsg = i === messages.length - 1
                    return (
                      <>
                        <StepTrace steps={m.steps} />
                        {proposalStep && isLastMsg && !loading && (
                          <ProposalCard
                            step={proposalStep}
                            onConfirm={() => sendResume(m.runId, 'approve')}
                            onCancel={() => sendResume(m.runId, 'decline')}
                          />
                        )}
                        {pendingWrites.length > 0 && isLastMsg && !loading && (
                          <>
                            {(() => {
                              const previewStep = pendingWrites.find(s => _DASHBOARD_PREVIEW_TOOLS.has(s.tool))
                              return previewStep ? <DashboardBlockPreview step={previewStep} /> : null
                            })()}
                            <ApprovalCard
                              steps={pendingWrites}
                              onApprove={() => sendResume(m.runId, 'approve')}
                              onDeny={() => sendResume(m.runId, 'decline')}
                            />
                          </>
                        )}
                        {pendingQuestion && isLastMsg && !loading && (
                          <AskUserQuestionCard
                            step={pendingQuestion}
                            onSubmit={(answer) => sendResume(m.runId, undefined, answer)}
                          />
                        )}
                        {m.mode === 'usage_confirm_required' && isLastMsg && !loading && (
                          <UsageConfirmCard
                            onContinue={() => send(null, m.triggerMsg, chatMode, true)}
                            onCancel={() => setMessages(msgs => msgs.map((mm, idx) =>
                              idx === i ? { ...mm, mode: undefined } : mm
                            ))}
                          />
                        )}
                      </>
                    )
                  })()}
                </div>
              )
            ))}
            {loading && (
              <p role="status" className="chat-fade-in card relative w-fit px-5 py-3 text-[15px] font-medium">
                <span className="working-glow" aria-hidden="true" />
                Working
              </p>
            )}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer: the box to type in, the mode as one small pill inside it,
          and a send button that stays grey until there's something to send.
          Plain flow (not sticky/fixed — an earlier sticky attempt broke this
          and Notes both). No JS keyboard-avoidance code: Safari's native
          focus-scroll plus index.html's interactive-widget=resizes-content. */}
      <div className="shrink-0 pt-2">
        {isEmpty && (
          <div className="flex flex-wrap justify-center gap-x-2 gap-y-3 mb-3" aria-label="Ideas to start with">
            {CHAT_SUGGESTIONS.map(s => (
              <button key={s} type="button" onClick={() => send(null, s)} className={`pill ${_HIT44}`}>{s}</button>
            ))}
          </div>
        )}
        <form onSubmit={send} className="card rounded-2xl px-3 pt-2.5 pb-2 focus-within:border-charcoal-400 dark:focus-within:border-charcoal-600 transition-colors">
          <textarea
            ref={inputRef}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleComposerKeyDown}
            placeholder="Message LogCore…"
            aria-label="Message"
            rows={1}
            className="block w-full bg-transparent resize-none focus:outline-none text-base leading-normal px-1 py-1 text-fg placeholder:text-charcoal-400"
            style={{ maxHeight: 160, overflowY: 'auto' }}
            disabled={loading}
          />
          <div className="flex items-center gap-2 mt-1">
            {/* Mode picker — a small pill; its list opens above it */}
            <div className="relative" ref={modeRef}>
              <button
                type="button"
                onClick={() => setShowModeDrawer(o => !o)}
                className={`pill ${_HIT44}`}
                title="How the AI acts on what you ask"
                aria-haspopup="true"
                aria-expanded={showModeDrawer}
              >
                <mode.Icon className="w-4 h-4" strokeWidth={1.75} />
                <span>{mode.label}</span>
                <ChevronDown className="w-3.5 h-3.5 opacity-60" strokeWidth={2} />
              </button>
              {showModeDrawer && (
                <div className="absolute bottom-full mb-2 left-0 w-72 max-w-[calc(100vw-3rem)] bg-white dark:bg-charcoal-900 border border-charcoal-200 dark:border-charcoal-800 rounded-xl shadow-lg z-50 overflow-hidden">
                  <div className="flex items-center justify-between pl-3 pr-1 py-1 border-b border-charcoal-200 dark:border-charcoal-800">
                    <span className="section-label">How it acts</span>
                    <button
                      type="button"
                      onClick={() => setShowModeDrawer(false)}
                      className="btn-icon w-9 h-9"
                      aria-label="Close"
                    >
                      <X className="w-4 h-4" strokeWidth={1.75} />
                    </button>
                  </div>
                  <div className="p-1">
                    {CHAT_MODES.map(m => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => { setChatMode(m.id); setShowModeDrawer(false) }}
                        className="flex items-center gap-3 w-full text-left rounded-lg px-2.5 py-2 min-h-11 hover:bg-charcoal-100 dark:hover:bg-charcoal-800 transition-colors"
                      >
                        <m.Icon className="w-4 h-4 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} />
                        <span className="min-w-0 flex-1">
                          <span className={`block text-sm font-medium ${chatMode === m.id ? 'text-fg' : 'text-charcoal-700 dark:text-charcoal-200'}`}>{m.label}</span>
                          <span className="block text-xs text-charcoal-500 dark:text-charcoal-400">{m.desc}</span>
                        </span>
                        <Check className={`w-4 h-4 shrink-0 text-orange-500 ${chatMode === m.id ? '' : 'invisible'}`} strokeWidth={2} />
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* AI usage — only once it's worth a look (80% and up); the full
                number is in the ⋯ menu. */}
            {showUsage && usage.pct >= 80 && (
              <span
                className={`badge shrink-0 ${usage.pct >= 100
                  ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300'
                  : 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-300'}`}
                title={`AI usage: ${usage.pct}% of your ${usage.period} limit`}
              >
                {usage.pct}%
              </span>
            )}

            <div className="flex-1" />

            <button
              type="submit"
              disabled={!canSend}
              aria-label="Send message"
              className={`w-11 h-11 md:w-9 md:h-9 rounded-full flex items-center justify-center shrink-0 transition-colors ${
                canSend
                  ? 'bg-orange-500 hover:bg-orange-600 text-on-accent'
                  : 'bg-charcoal-200 text-charcoal-400 dark:bg-charcoal-800 dark:text-charcoal-500 cursor-not-allowed'
              }`}
            >
              <ArrowUp className="w-5 h-5" strokeWidth={2} />
            </button>
          </div>
        </form>
      </div>
    </div>

      {/* ⋯ : memory and the rest */}
      <Sheet open={showMenu} onClose={() => setShowMenu(false)} title="Chat menu" anchor="right">
        <div className="px-2 py-2">
          <SheetRow
            icon={<MessagesSquare className="w-5 h-5" strokeWidth={1.75} />}
            label="Saved chats"
            onClick={() => { setShowMenu(false); openHistory() }}
          />
          <SheetRow
            icon={<Hourglass className="w-5 h-5" strokeWidth={1.75} />}
            label="Short-term memory"
            hint="Recent context the AI keeps handy"
            onClick={() => { setShowMenu(false); navigate('/brain?file=Short_Term_Memory.md', { state: { from: '/chat' } }) }}
          />
          <SheetRow
            icon={<BookOpen className="w-5 h-5" strokeWidth={1.75} />}
            label="Long-term memory"
            hint="Lasting facts and preferences"
            onClick={() => { setShowMenu(false); navigate('/brain?file=Long_Term_Memory.md', { state: { from: '/chat' } }) }}
          />
          <SheetRow
            icon={<CircleHelp className="w-5 h-5" strokeWidth={1.75} />}
            label="Help with Chat"
            onClick={() => { setShowMenu(false); navigate('/help#chat') }}
          />
        </div>
        {showUsage && (
          <p className="px-5 py-3 border-t border-charcoal-200 dark:border-charcoal-800 text-sm text-charcoal-500 dark:text-charcoal-400">
            AI use this {usage.period || 'period'}: <span className="font-medium text-fg">{usage.pct}%</span> of your limit
          </p>
        )}
      </Sheet>

      {/* Saved chats drawer, from the left (its button is on the left). A
          sibling of the page container, not a descendant: a `fixed inset-0`
          element inside a transformed ancestor renders relative to that
          ancestor instead of the viewport (see docs/MEMORY.md). */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex">
          <div ref={historyCardRef} className="w-80 max-w-[85vw] md:w-96 h-full bg-white dark:bg-charcoal-900 border-r border-charcoal-200 dark:border-charcoal-800 flex flex-col shadow-xl">
            <div className="flex items-center gap-1 pl-4 pr-2 pb-1 pt-[max(0.5rem,env(safe-area-inset-top))] border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
              <h2 className="font-display text-lg font-semibold flex-1 min-w-0">Chats</h2>
              <button
                type="button"
                onClick={() => { setShowHistory(false); newChat() }}
                className="btn-icon w-11 h-11"
                title="New chat"
                aria-label="New chat"
              >
                <SquarePen className="w-5 h-5" strokeWidth={1.75} />
              </button>
              <button type="button" onClick={() => setShowHistory(false)} aria-label="Close" className="btn-icon w-11 h-11">
                <X className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </div>

            {/* Clicking a row opens it directly, no preview step */}
            <div className="flex-1 min-h-0 overflow-y-auto">
              {historyLoading ? (
                <div className="flex items-center justify-center h-24">
                  <div className="w-5 h-5 border-2 border-orange-500 border-t-transparent rounded-full animate-spin" />
                </div>
              ) : sessions.length === 0 ? (
                <p className="text-sm text-charcoal-500 dark:text-charcoal-400 text-center py-10">No saved chats yet.</p>
              ) : (
                <div>
                  {sessions.map(session => (
                    <div
                      key={session.chat_id}
                      className={`flex items-center gap-1 pl-4 pr-1 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800 group transition-colors ${
                        session.chat_id === chatId ? 'bg-orange-500/10' : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-800'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => openSession(session)}
                        className="flex-1 text-left min-w-0 flex items-center gap-2 py-3"
                      >
                        {session.status === 'running' ? (
                          <span className="w-2 h-2 rounded-full bg-orange-500 shrink-0 animate-pulse" title="Still working…" />
                        ) : session.unread ? (
                          <span
                            className="w-2 h-2 rounded-full bg-orange-500 shrink-0"
                            title={session.status === 'awaiting_approval' || session.status === 'awaiting_answer' ? 'Needs your input' : 'Unread'}
                          />
                        ) : (
                          <span className="w-2 h-2 shrink-0" />
                        )}
                        <span className="min-w-0 flex-1">
                          <span className={`block text-sm truncate ${session.unread ? 'font-semibold text-fg' : 'font-medium text-charcoal-700 dark:text-charcoal-200'}`}>
                            {session.title || fmtFilename(session.filename)}
                          </span>
                          <span className="block text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5 truncate">
                            {session.status === 'awaiting_approval' || session.status === 'awaiting_answer'
                              ? 'Needs your input'
                              : session.last_message_preview || fmtFilename(session.filename)}
                          </span>
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={e => deleteSession(session, e)}
                        className="btn-icon w-11 h-11 shrink-0 md:opacity-0 md:group-hover:opacity-100 focus-visible:opacity-100 hover:!text-red-500"
                        title="Delete chat"
                        aria-label={`Delete chat ${session.title || ''}`.trim()}
                      >
                        <Trash2 className="w-4 h-4" strokeWidth={1.75} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div className="flex-1 bg-black/40" onClick={() => setShowHistory(false)} />
        </div>
      )}
    </>
  )
}
