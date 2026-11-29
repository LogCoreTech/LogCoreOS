// Household's frontend manifest — discovered by src/lib/moduleRegistry.js's
// import.meta.glob. Mirrors the backend manifest's shape (same id, same
// icon-for-nav) but only carries what the frontend actually needs.
// `household_tasks` is the old shared `pool_tasks` block's household half
// (split 2026-08-25 — see the backend manifest's m023 migration). No
// recordKind (never had per-row actions before either) — rows route
// through this module's own `shared` API client, never `tasksApi`.
export default {
  id: 'household',
  to: '/household',
  icon: '🏠',
  label: 'Household',
  loadPage: () => import('./frontend/Household.jsx'),
  blocks: [
    {
      type: 'household_tasks',
      loadComponent: () => import('./frontend/HouseholdTasksBlock.jsx'),
      icon: '🏠',
      label: 'Household Pool Tasks',
      defaultLayout: { w: 12, h: 9 },
      shape: 'list',
    },
    {
      type: 'household_goals',
      loadComponent: () => import('./frontend/HouseholdGoalsBlock.jsx'),
      icon: '🎯',
      label: 'Household Pool Goals',
      defaultLayout: { w: 12, h: 9 },
      shape: 'list',
    },
  ],
}
