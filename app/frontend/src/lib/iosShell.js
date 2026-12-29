// iOS 26 installed web apps stopped scrolling an inner <main> inside a locked
// html/body (reported 2026-12-28, Andrea: iPhone 16 Pro Max, iOS 26.5: every page
// won't scroll, taps work). Under html.ios-26 (index.css) the BODY scrolls instead.
// Safari 26 freezes its UA at "OS 18_6", so 18_6+ iOS is treated the same.
// Force on/off for testing: localStorage lc_ios26 = '1' / '0'.
export function isIos26(ua = navigator.userAgent, platform = navigator.platform, touchPoints = navigator.maxTouchPoints) {
  const ios = /iPhone|iPad|iPod/.test(ua) || (platform === 'MacIntel' && touchPoints > 1)
  if (!ios) return false
  const m = /OS (\d+)_(\d+)/.exec(ua)
  if (!m) return true // iPadOS desktop-class UA hides the version; modern iPads are on 26
  const major = +m[1], minor = +m[2]
  return major >= 26 || (major === 18 && minor >= 6)
}

export function applyIosShellClass() {
  let force = null
  try { force = localStorage.getItem('lc_ios26') } catch { /* ignore */ }
  const on = force === '1' ? true : force === '0' ? false : isIos26()
  document.documentElement.classList.toggle('ios-26', on)
  return on
}

// The element that actually scrolls: body under .ios-26, else <main>.
export function getScroller() {
  return document.documentElement.classList.contains('ios-26') ? document.body : document.querySelector('main')
}
