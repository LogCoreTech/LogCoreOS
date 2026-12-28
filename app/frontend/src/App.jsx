import { Suspense, lazy } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './lib/auth'
import { ToastProvider } from './lib/toast'
import { MODULE_PACKAGES, isPackageModule } from './lib/moduleRegistry'
import ErrorBoundary from './components/ErrorBoundary'
import ForcePasswordChange from './components/ForcePasswordChange'
import Layout from './components/Layout'
import Today from './pages/Today'
const TodayHome = lazy(() => import('./module_packages/daily/frontend/TodayHome.jsx'))
import Brain from './pages/Brain'
import Trash from './pages/Trash'
import Settings from './pages/Settings'
import SettingsAppearance from './pages/settings/Appearance'
import SettingsNotifications from './pages/settings/Notifications'
import SettingsAccount from './pages/settings/Account'
import AdminMenu from './pages/settings/AdminMenu'
import AdminUsers from './pages/settings/admin/Users'
import AdminNewUser from './pages/settings/admin/NewUser'
import AdminUserDetail from './pages/settings/admin/UserDetail'
import AdminUserDeletionReview from './pages/settings/admin/UserDeletionReview'
import AdminAi from './pages/settings/admin/Ai'
import AdminGeneral from './pages/settings/admin/General'
import AdminFamily from './pages/settings/admin/Family'
import AdminHosting from './pages/settings/admin/Hosting'
import AdminModStore from './pages/settings/admin/ModStore'
import AdminAuditLog from './pages/settings/admin/AuditLog'
import AdminMcpAccess from './pages/settings/admin/McpAccess'
import Login from './pages/Login'
import Setup from './pages/Setup'
import Profile from './pages/Profile'
import Help from './pages/Help'
import AdminHelpers from './pages/settings/admin/Helpers'
import InviteAccept from './pages/InviteAccept'
import HelperHome from './pages/HelperHome'

function Protected({ children }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  // A helper (Guest) account only ever sees its own small screen, never the family app.
  if (user.helper) return <HelperHome />
  if (user.mustChangePassword) return <ForcePasswordChange />
  return children
}

function AdminOnly({ children }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'admin') return <Navigate to="/" replace />
  return children
}

function ModuleRoute({ moduleId, children }) {
  const { user, activeModuleIds } = useAuth()
  if (user?.disabledModules?.includes(moduleId)) return <Navigate to="/" replace />
  // A converted module's route also needs to be genuinely live in the
  // CURRENT backend process, not just "installed" (the marker file, which
  // disabledModules already reflects) — between an admin clicking Install
  // and clicking Restart Now, the marker says active but the router isn't
  // registered yet and would 404. Core modules skip this check entirely
  // (they're never in activeModuleIds, which only ever lists module_packages
  // ids — they're always live by definition).
  if (isPackageModule(moduleId) && !activeModuleIds.includes(moduleId)) {
    return <Navigate to="/" replace />
  }
  return children
}

function PageSkeleton() {
  return (
    <div className="flex-1 flex items-center justify-center">
      <div className="w-8 h-8 border-2 border-orange-500 border-t-transparent rounded-full animate-spin" />
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <ErrorBoundary>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route path="/invite/:token" element={<InviteAccept />} />
              <Route path="/setup" element={<Protected><Setup /></Protected>} />
              <Route element={<Protected><Layout /></Protected>}>
                {/* Home is the Today screen (family rework, 2026-11-30): a core page every
                    signed-in person can always reach. Dashboards moved to /dashboards and
                    are routed like any other module below. */}
                <Route path="/"         element={<Suspense fallback={<PageSkeleton />}><TodayHome /></Suspense>} />
                {/* The old overview, kept (not deleted): reached from More. */}
                <Route path="/overview" element={<Today />} />
                {MODULE_PACKAGES.map(pkg => {
                  const Page = lazy(pkg.loadPage)
                  return (
                    <Route
                      key={pkg.id}
                      path={pkg.to}
                      element={
                        <ModuleRoute moduleId={pkg.id}>
                          <Suspense fallback={<PageSkeleton />}><Page /></Suspense>
                        </ModuleRoute>
                      }
                    />
                  )
                })}
                <Route path="/brain"     element={<Brain />} />
                <Route path="/trash"     element={<Trash />} />
                <Route path="/profile"   element={<Profile />} />
                <Route path="/settings" element={<Settings />} />
                <Route path="/settings/appearance" element={<SettingsAppearance />} />
                <Route path="/settings/notifications" element={<SettingsNotifications />} />
                <Route path="/settings/shortcuts" element={<Navigate to="/settings" replace />} />
                <Route path="/settings/account" element={<SettingsAccount />} />
                <Route path="/settings/admin" element={<AdminOnly><AdminMenu /></AdminOnly>} />
                <Route path="/settings/admin/users" element={<AdminOnly><AdminUsers /></AdminOnly>} />
                <Route path="/settings/admin/users/new" element={<AdminOnly><AdminNewUser /></AdminOnly>} />
                <Route path="/settings/admin/users/:userId" element={<AdminOnly><AdminUserDetail /></AdminOnly>} />
                <Route path="/settings/admin/users/:userId/delete" element={<AdminOnly><AdminUserDeletionReview /></AdminOnly>} />
                <Route path="/settings/admin/ai" element={<AdminOnly><AdminAi /></AdminOnly>} />
                <Route path="/settings/admin/general" element={<AdminOnly><AdminGeneral /></AdminOnly>} />
                <Route path="/settings/admin/helpers" element={<AdminOnly><AdminHelpers /></AdminOnly>} />
                <Route path="/settings/admin/family" element={<AdminOnly><AdminFamily /></AdminOnly>} />
                <Route path="/settings/admin/household" element={<Navigate to="/settings/admin/family" replace />} />
                <Route path="/settings/admin/hosting" element={<AdminOnly><AdminHosting /></AdminOnly>} />
                <Route path="/settings/admin/mod-store" element={<AdminOnly><AdminModStore /></AdminOnly>} />
                <Route path="/settings/admin/audit-log" element={<AdminOnly><AdminAuditLog /></AdminOnly>} />
                <Route path="/settings/admin/mcp" element={<AdminOnly><AdminMcpAccess /></AdminOnly>} />
                <Route path="/help"     element={<Help />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </ErrorBoundary>
      </ToastProvider>
    </AuthProvider>
  )
}
