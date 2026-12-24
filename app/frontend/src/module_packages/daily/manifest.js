// The Today screen module (id "daily"; "today" is the core overview page).
// Frontend of backend/module_packages/daily. Home ("/") renders this page too.
export default {
  id: 'daily',
  to: '/daily',
  icon: '☀️',
  label: 'Today',
  nav: false,
  loadPage: () => import('./frontend/TodayHome.jsx'),
  blocks: [],
}
