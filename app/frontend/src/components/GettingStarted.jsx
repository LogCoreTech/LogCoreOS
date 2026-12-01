import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, X } from 'lucide-react'
import { help as helpApi } from '../lib/api'
import { useAuth } from '../lib/auth'
import { BRAND } from '../lib/brand'

// First-run checklist shown on the Dashboard. Steps mark themselves done when
// clicked; the card hides once dismissed or all steps are complete.
//
// 2026-09-04 UX Polish Batch item #28 — real gap found and fixed: these
// steps used to be a fixed list regardless of the viewer's own module
// access, so a restricted feature-role user (e.g. a "cleaner" role with
// Tasks/Chat disabled) could see a checklist linking to pages they can't
// actually reach. `moduleId` (when set) is checked against
// `user.disabledModules` and that step is filtered out entirely rather than
// shown as a dead link. `/profile` and `/help` have no module gate (same as
// their own routes) so always show.
const STEPS = [
  { id: 'priorities', icon: '⭐', label: 'Set your life priorities', to: '/profile' },
  { id: 'first-task', icon: '✅', label: 'Create your first task', to: '/tasks', moduleId: 'tasks' },
  { id: 'try-chat', icon: '💬', label: 'Ask the AI to plan your day', to: '/chat', moduleId: 'chat' },
  { id: 'read-help', icon: '❔', label: 'Skim the Help guide', to: '/help' },
]

export default function GettingStarted() {
  const [state, setState] = useState(null) // { dismissed, done: [] }
  const { user } = useAuth()

  useEffect(() => {
    helpApi.getOnboarding().then(setState).catch(() => {})
  }, [])

  const steps = useMemo(() => {
    const disabled = new Set(user?.disabledModules || [])
    return STEPS.filter(s => !s.moduleId || !disabled.has(s.moduleId))
  }, [user])

  if (!state || state.dismissed) return null
  const done = new Set(state.done || [])
  if (steps.length === 0 || steps.every(s => done.has(s.id))) return null

  function complete(id) {
    if (done.has(id)) return
    setState({ ...state, done: [...(state.done || []), id] })
    helpApi.setOnboarding({ done: [id] }).catch(() => {})
  }

  function dismiss() {
    setState({ ...state, dismissed: true })
    helpApi.setOnboarding({ dismissed: true }).catch(() => {})
  }

  const completed = steps.filter(s => done.has(s.id)).length

  return (
    <div className="card p-5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="font-semibold">👋 Welcome to {BRAND.shortName}</h2>
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5">
            A few steps to get you started ({completed}/{steps.length}).
          </p>
        </div>
        <button
          onClick={dismiss}
          aria-label="Dismiss"
          className="btn-icon shrink-0 -mr-2 -mt-2"
        >
          <X className="w-4 h-4" strokeWidth={1.75} />
        </button>
      </div>
      <div className="mt-3 space-y-1">
        {steps.map(s => {
          const isDone = done.has(s.id)
          return (
            <Link
              key={s.id}
              to={s.to}
              onClick={() => complete(s.id)}
              className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                isDone ? 'text-charcoal-400' : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-800/60'
              }`}
            >
              <span
                className={`w-5 h-5 rounded-full border-2 flex items-center justify-center shrink-0 text-xs ${
                  isDone
                    ? 'border-orange-500 bg-orange-500 text-on-accent'
                    : 'border-charcoal-300 dark:border-charcoal-600'
                }`}
              >
                {isDone && <Check className="w-3 h-3" strokeWidth={3} />}
              </span>
              <span className={`flex-1 min-w-0 ${isDone ? 'line-through' : ''}`}>
                {s.icon} {s.label}
              </span>
              {!isDone && <ArrowRight className="w-4 h-4 shrink-0 text-charcoal-400 dark:text-charcoal-500" strokeWidth={1.75} aria-hidden="true" />}
            </Link>
          )
        })}
      </div>
    </div>
  )
}
