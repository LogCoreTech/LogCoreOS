"""Regression: a screen shown outside the app frame must scroll on a phone.

index.css locks <html> and <body> (position:fixed; overflow:hidden) so only
<main> in Layout scrolls. A full-screen page rendered OUTSIDE Layout (forced
password change, error screen) that uses `min-h-screen` therefore can never
scroll: taller than the phone (keyboard up, small phone) = cut off, no scroll.
Such pages need an `h-full overflow-y-auto` wrapper (see Login.jsx / Setup.jsx).
Reported 2026-12-28: a helper account's app "won't scroll at all".
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


def test_no_min_h_screen_anywhere():
    bad = [str(p.relative_to(SRC)) for p in SRC.rglob("*.jsx") if "min-h-screen" in p.read_text()]
    assert not bad, f"min-h-screen can't scroll inside the locked body; use h-full overflow-y-auto: {bad}"


def test_standalone_screens_have_scroll_wrapper():
    for rel in ("components/ForcePasswordChange.jsx", "components/ErrorBoundary.jsx", "pages/Login.jsx", "pages/Setup.jsx"):
        text = (SRC / rel).read_text()
        assert "h-full overflow-y-auto" in text, rel


def test_scroll_lock_clears_all_mains_on_last_unlock():
    text = (SRC / "lib" / "useScrollLock.js").read_text()
    assert "querySelectorAll('main, body')" in text


def test_ios26_shell_class_and_css():
    """iOS 26 installed apps: body scrolls under html.ios-26 (reported 2026-12-28)."""
    css = (SRC / "index.css").read_text()
    assert "html.ios-26 body" in css and "overflow-y: auto" in css and "100dvh" in css
    assert "html.ios-26 main#main-content" in css
    js = (SRC / "lib" / "iosShell.js").read_text()
    assert "classList.toggle('ios-26'" in js and "getScroller" in js
    assert "applyIosShellClass()" in (SRC / "main.jsx").read_text()
    lock = (SRC / "lib" / "useScrollLock.js").read_text()
    assert "getScroller()" in lock and "main, body" in lock
    layout = (SRC / "components" / "Layout.jsx").read_text()
    assert "app-shell" in layout and "app-col" in layout
