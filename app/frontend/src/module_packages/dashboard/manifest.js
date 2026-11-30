// Dashboards' frontend manifest — discovered by src/lib/moduleRegistry.js's
// import.meta.glob. Mirrors the backend manifest's shape (same id, same
// icon-for-nav) but only carries what the frontend actually needs.
//
// Dashboards is the third LOCKED module conversion, after Tasks and Chat —
// its backend manifest sets uninstallable=True, so ModStore.jsx always
// shows it "Always active," no uninstall button.
//
// Since 2026-11-30 the home page is the Today screen (pages/Today.jsx) and
// custom dashboards live at /dashboards, routed and guarded like every other
// module.
export default {
  id: 'dashboard',
  to: '/dashboards',
  loadPage: () => import('./frontend/Dashboard.jsx'),
  icon: '⊞',
  label: 'Dashboards',
  recordParam: 'id',
  blocks: [],
}
