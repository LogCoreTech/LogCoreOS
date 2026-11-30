// The Family module's API client. Family tasks, events and goals go through
// the Tasks, Calendar and Goals clients with scope 'family'; this only adds
// the members list (for "assign to").
import { get } from '../../../lib/api'
import { tasks as tasksApi } from '../../tasks/frontend/api'

export const family = {
  members: () => get('/family/members'),
}

// A task client for a family-side context (a family goal's linked tasks, a
// family home's reminders): lists family tasks, and a TaskModal given this
// as its `saveApi` starts a new task on the Family side (`scope` below).
export const familyTasks = {
  scope: 'family',
  list:   ()          => tasksApi.list('family'),
  add:    (task)      => tasksApi.add({ scope: 'family', ...task }),
  update: (id, upd)   => tasksApi.update(id, upd),
  remove: (id)        => tasksApi.remove(id),
}

