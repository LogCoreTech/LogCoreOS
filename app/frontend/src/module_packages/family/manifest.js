// The Family module's frontend manifest — discovered by
// src/lib/moduleRegistry.js's import.meta.glob. Same id as the backend
// manifest. The Family page shows everything shared with the whole family;
// the records themselves are ordinary tasks, events and goals whose scope is
// 'family' (see lib/familyScope.js).
export default {
  id: 'family',
  to: '/family',
  icon: '🏠',
  label: 'Family',
  loadPage: () => import('./frontend/Family.jsx'),
  blocks: [
    {
      type: 'family_tasks',
      loadComponent: () => import('./frontend/FamilyTasksBlock.jsx'),
      icon: '🏠',
      label: 'Family Tasks',
      defaultLayout: { w: 12, h: 9 },
      shape: 'list',
    },
    {
      type: 'family_goals',
      loadComponent: () => import('./frontend/FamilyGoalsBlock.jsx'),
      icon: '🎯',
      label: 'Family Goals',
      defaultLayout: { w: 12, h: 9 },
      shape: 'list',
    },
  ],
}
