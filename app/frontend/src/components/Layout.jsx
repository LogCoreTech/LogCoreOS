import { useEffect, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { presence as presenceApi } from '../lib/api'
import { areaForPath, canUseModule, workspace } from '../lib/areas'
import WhatsNewBanner from './WhatsNewBanner'
import WelcomeBackPopup from './WelcomeBackPopup'
import OfflineBanner from './OfflineBanner'
import RunningFeedBar from '../module_packages/daily/frontend/RunningFeedBar'
import GlobalSearch from './GlobalSearch'
import TopBar from './frame/TopBar'
import Sidebar from './frame/Sidebar'
import TabBar from './frame/TabBar'
import AreaTabs from './frame/AreaTabs'
import AvatarMenu from './frame/AvatarMenu'
import NewMenu from './frame/NewMenu'
import PagesDrawer from './frame/PagesDrawer'

// The app frame (UI overhaul, 2026-11-30): the Portal's layout in Loqva's
// Modern look. Areas come from lib/areas.js. Below 900 px: a top bar and a
// bottom tab bar of areas; from 900 px: a sidebar of areas and a top bar with
// ☰, search and + New. Inside an area with more than one section, the
// sections show as tabs above the page.
export default function Layout() {
  const { user, activeModuleIds } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem('lc_sidebar') === 'collapsed' } catch { return false }
  })
  const [searchOpen, setSearchOpen] = useState(false)
  const [menu, setMenu] = useState(null) // 'avatar' | 'new' | 'pages'

  function toggleSidebar() {
    const next = !collapsed
    setCollapsed(next)
    try { localStorage.setItem('lc_sidebar', next ? 'collapsed' : 'expanded') } catch { /* a convenience only */ }
  }

  // App-wide online/offline presence (2026-08-17): ping every 30 s while visible.
  useEffect(() => {
    function ping() {
      if (document.visibilityState === 'visible') presenceApi.ping().catch(() => {})
    }
    ping()
    const interval = setInterval(ping, 30000)
    document.addEventListener('visibilitychange', ping)
    return () => {
      clearInterval(interval)
      document.removeEventListener('visibilitychange', ping)
    }
  }, [])

  // "?" opens Help (not while typing); Ctrl/Cmd+K and "/" open search.
  useEffect(() => {
    function onKey(e) {
      const t = e.target
      const typing = t?.tagName === 'INPUT' || t?.tagName === 'TEXTAREA' || t?.isContentEditable
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setSearchOpen(true)
        return
      }
      if (typing || e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === '?') { e.preventDefault(); navigate('/help') }
      else if (e.key === '/') { e.preventDefault(); setSearchOpen(true) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [navigate])

  // A menu never stays open across a page change.
  useEffect(() => { setMenu(null) }, [pathname])

  const { areas, other } = workspace(user, activeModuleIds)
  const { area } = areaForPath(areas, pathname)
  const canUse = id => canUseModule(id, user, activeModuleIds)
  const close = () => setMenu(null)

  return (
    <>
    {/* Keyboard users skip the frame (accessibility audit, 2026-09-05). */}
    <a
      href="#main-content"
      className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-[100] focus:px-4 focus:py-2 focus:rounded-lg focus:bg-orange-500 focus:text-on-accent focus:text-sm focus:font-medium"
    >
      Skip to content
    </a>
    <div className="app-shell flex h-full overflow-hidden">
      <Sidebar
        areas={areas}
        other={other}
        currentId={area?.id}
        collapsed={collapsed}
        onToggle={toggleSidebar}
        userName={user?.name}
      />

      <div className="app-col flex-1 flex flex-col min-w-0 overflow-hidden">
        <TopBar
          userName={user?.name}
          onPages={() => setMenu('pages')}
          onSearch={() => setSearchOpen(true)}
          onNew={() => setMenu('new')}
          onAvatar={() => setMenu('avatar')}
        />

        <OfflineBanner />
        <WhatsNewBanner />
        <WelcomeBackPopup />
        {canUseModule('daily', user, activeModuleIds) && pathname !== '/' && <RunningFeedBar />}
        {/* Today ("/") already shows the feed timer card, so the bar would repeat it. */}

        {/* The single scroller. Its bottom padding clears the phone tab bar.
            Each page fills the width ([&>*]:w-full: a page root like
            "max-w-lg mx-auto" in this flex column would otherwise grow to its
            longest line and run off a phone). tabIndex -1: the skip link's target. */}
        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 min-h-0 overflow-y-scroll overflow-x-hidden overscroll-y-contain px-4 pt-4 pb-[calc(5.5rem+env(safe-area-inset-bottom))] min-[900px]:px-8 min-[900px]:pt-6 min-[900px]:pb-10 flex flex-col [&>*]:w-full [&>*]:min-w-0"
        >
          {area && area.sections.length > 1 && (
            <div className="max-w-4xl mx-auto">
              <AreaTabs area={area} />
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>

    {searchOpen && <GlobalSearch onClose={() => setSearchOpen(false)} />}

    {/* Outside every overflow:hidden container on purpose (iOS fixed-position clipping). */}
    <TabBar canUse={canUse} onMore={() => setMenu('pages')} />

    <AvatarMenu open={menu === 'avatar'} onClose={close} other={other} />
    <NewMenu open={menu === 'new'} onClose={close} canUse={canUse} />
    <PagesDrawer open={menu === 'pages'} onClose={close} areas={areas} other={other} canUse={canUse} onSearch={() => setSearchOpen(true)} />
    </>
  )
}
