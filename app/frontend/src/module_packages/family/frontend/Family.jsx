import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import HelpButton from '../../../components/HelpButton'
import { tasks as tasksApi } from '../../tasks/frontend/api'
import { FAMILY, canCompleteItem, canEditItem, isGuest } from '../../../lib/familyScope'
import { useAuth } from '../../../lib/auth'
import TaskModal from '../../../components/TaskModal'
import EmptyState from '../../../components/EmptyState'
import PullToRefreshIndicator from '../../../components/PullToRefreshIndicator'
import usePullToRefresh from '../../../lib/usePullToRefresh'
import { catColor } from '../../../lib/constants'

const PRI_DOT = {
  High:   'bg-orange-500',
  Medium: 'bg-yellow-400',
  Low:    'bg-charcoal-300 dark:bg-charcoal-600',
}

function todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function Family() {
  const { user } = useAuth()
  // Anyone but a guest can add family items. Changing one is decided per
  // item (the person who added it, or a Parent): see lib/familyScope.js.
  const canAdd   = !isGuest(user)
  const calendarOn = !user?.disabledModules?.includes('calendar')
  const [tasks, setTasks]   = useState([])
  const [taskFilter, setTaskFilter]       = useState('pending')
  const [showTaskModal, setShowTaskModal] = useState(false)
  const [editTask, setEditTask]           = useState(null)

  async function load() {
    try { setTasks(await tasksApi.list(FAMILY)) } catch { /* the list stays as it was */ }
  }

  useEffect(() => { load() }, [])

  async function toggleDone(task) {
    const newStatus = task.status === 'done' ? 'pending' : 'done'
    await tasksApi.update(task.id, { status: newStatus })
    load()
  }

  const _today = todayStr()
  const filteredTasks = tasks.filter(t =>
    taskFilter === 'all'     ? true :
    taskFilter === 'pending' ? t.status === 'pending' :
    taskFilter === 'done'    ? t.status === 'done' :
    taskFilter === 'overdue' ? (t.status === 'pending' && t.due_date && t.due_date < _today) : true
  )

  const pull = usePullToRefresh(load)

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />

      {/* Header */}
      <div>
        <span className="flex items-center gap-2"><h1 className="text-2xl font-bold">Family</h1><HelpButton section="family" /></span>
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-0.5">Everything shared with the whole family</p>
      </div>

      {/* The family calendar lives on the Calendar page now (one calendar, a
          Mine / Family / All view); this page keeps the family's tasks. */}
      {calendarOn && (
        <Link to="/calendar?view=family" className="card p-3 flex items-center gap-3 hover:border-orange-400 transition-colors">
          <span className="text-xl" aria-hidden="true">📅</span>
          <span className="flex-1 min-w-0">
            <span className="block text-sm font-medium">Family calendar</span>
            <span className="block text-xs text-charcoal-500 dark:text-charcoal-400">Opens the Calendar on its Family view</span>
          </span>
          <span className="text-charcoal-400" aria-hidden="true">›</span>
        </Link>
      )}

      <h2 className="font-semibold text-sm text-charcoal-500 dark:text-charcoal-400 pt-1">Family tasks</h2>
      {/* Filter bar + add button */}
      <div className="flex items-center gap-2">
        <div className="flex gap-1 bg-charcoal-100 dark:bg-charcoal-800 rounded-lg p-1 flex-1">
          {['pending', 'all', 'done', 'overdue'].map(f => (
            <button
              key={f}
              onClick={() => setTaskFilter(f)}
              className={`flex-1 py-1 rounded-md text-xs font-medium capitalize transition-colors ${
                taskFilter === f
                  ? 'bg-white dark:bg-charcoal-600 text-charcoal-900 dark:text-gray-100 shadow-sm'
                  : 'text-charcoal-500 dark:text-charcoal-400'
              }`}
            >
              {f}
            </button>
          ))}
        </div>
        {canAdd && (
          <button
            onClick={() => { setEditTask(null); setShowTaskModal(true) }}
            className="btn-primary text-sm px-3 py-1.5 shrink-0"
          >
            + Task
          </button>
        )}
      </div>

      {/* Task list */}
      {filteredTasks.length === 0 ? (
        <EmptyState
          icon="✓"
          title="No family tasks here"
          description="A task becomes a family task when you pick Family on it."
          ctaLabel={canAdd ? '+ Task' : undefined}
          onCta={canAdd ? () => { setEditTask(null); setShowTaskModal(true) } : undefined}
        />
      ) : (
        <div className="space-y-2">
          {filteredTasks.map(task => (
            <FamilyTaskCard
              key={task.id}
              task={task}
              canEdit={canEditItem(user, task)}
              canComplete={canCompleteItem(user, task)}
              today={_today}
              onDone={() => toggleDone(task)}
              onEdit={() => { setEditTask(task); setShowTaskModal(true) }}
            />
          ))}
        </div>
      )}

      {/* Clears the fixed mobile footer nav so the bottom of the list is never hidden behind it */}
      <div className="h-20 md:hidden" aria-hidden="true" />

      {/* Modals */}
      {showTaskModal && (
        <TaskModal
          task={editTask}
          defaultScope={FAMILY}
          onClose={() => { setShowTaskModal(false); setEditTask(null) }}
          onSave={() => { setShowTaskModal(false); setEditTask(null); load() }}
          onDelete={() => { setShowTaskModal(false); setEditTask(null); load() }}
        />
      )}
    </div>
  )
}

function FamilyTaskCard({ task, canEdit, canComplete, today, onDone, onEdit }) {
  const overdue = task.status === 'pending' && task.due_date && task.due_date < today

  return (
    <div className={`card p-3 flex items-start gap-3 overflow-hidden ${overdue ? 'border-red-500/40' : ''}`}>
      {/* Checkbox */}
      <button
        onClick={onDone}
        disabled={!canComplete}
        aria-label={task.status === 'done' ? 'Mark not done' : 'Mark done'}
        title={canComplete ? undefined : 'Only the person this is assigned to, the person who added it, or a parent can tick this off'}
        className={`mt-0.5 shrink-0 w-5 h-5 rounded transition-colors flex items-center justify-center text-white text-xs disabled:opacity-40 disabled:cursor-not-allowed ${
          task.status === 'done'
            ? 'bg-orange-500 hover:bg-orange-400'
            : 'border-2 border-charcoal-300 dark:border-charcoal-600 hover:border-orange-500 hover:bg-orange-500'
        }`}
      >
        {task.status === 'done' && '✓'}
      </button>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className={`badge ${catColor(task.category)}`}>{task.category}</span>
          <span className={`w-2 h-2 rounded-full shrink-0 ${PRI_DOT[task.priority] || 'bg-charcoal-300'}`} />
          <span className="text-xs text-charcoal-500 dark:text-charcoal-400">{task.priority}</span>
          {overdue && <span className="text-xs text-red-500 font-medium">OVERDUE</span>}
        </div>
        <p className={`text-sm mt-1 truncate ${task.status === 'done' ? 'line-through text-charcoal-400' : ''}`}>
          {task.recurrence && '↻ '}{task.title}
        </p>
        <div className="flex items-center gap-2 mt-0.5 flex-wrap">
          {task.due_date && (
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400">Due {task.due_date}</p>
          )}
          {task.assigned_to && (
            <p className="text-xs text-blue-500 dark:text-blue-400 font-medium">→ {task.assigned_to}</p>
          )}
          {(task.owner || task.created_by) && (
            <p className="text-xs text-charcoal-400 dark:text-charcoal-500">by {task.owner || task.created_by}</p>
          )}
        </div>
        {task.notes && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5 truncate">{task.notes}</p>
        )}
      </div>

      {/* Edit — the person who added it, or a parent */}
      {canEdit && (
        <button onClick={onEdit} aria-label="Edit" className="text-charcoal-400 hover:text-orange-500 p-1 text-xs shrink-0">✎</button>
      )}
    </div>
  )
}
