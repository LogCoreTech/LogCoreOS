"""Source guards for the Baby card polish (wave 1, 2026-12-25).

The frontend has no unit-test runner: these read the JSX/JS (and run the pure
helpers under node when it is installed) so the 3 AM fixes cannot quietly go.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

D = Path(__file__).resolve().parents[2] / "frontend" / "src" / "module_packages" / "daily" / "frontend"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
card = lambda: (D / "BabyCard.jsx").read_text()


def test_feed_timer_remembers_a_running_timer_and_suggests_the_other_side():
    src = card()
    assert "baby-feed-timer-v1" in src and "Stop &amp; save" in src
    assert "lf?.next_side" in src and "next side" in src
    assert "at: new Date(t.start).toISOString()" in src  # logged from when it started


def test_details_form_scrolls_into_view_and_log_it_stays_on_screen():
    assert "scrollIntoView" in card()
    assert "sticky bottom-2" in (D / "BabyForm.jsx").read_text()


def test_edit_and_hide_buttons_are_44px_and_hide_has_a_5_second_undo():
    src = card()
    for label in ("Edit this entry", "Hide this entry"):
        line = next(l for l in src.splitlines() if label in l)
        assert "min-h-[44px]" in line and "min-w-[44px]" in line
    assert "), 5000)" in src and "undoT.current[id]" in src and "Object.values(undoT.current).forEach(clearTimeout)" in src and "babyRestore" in src


def test_recent_entries_show_the_day_and_can_show_more():
    src = card()
    assert "dayLabel(e.local_time)" in src and "Show more" in src


def test_a_failed_save_is_queued_on_the_phone_and_retried_with_an_id():
    q = (D / "babyQueue.js").read_text()
    assert "localStorage" in q and "entry_id" in q and "isRetryable" in q
    src = card()
    assert "flushQueue" in src and "'online'" in src and "Saved ✓" in src
    assert "saveEntry" in (D / "BabyForm.jsx").read_text()


def test_one_tap_wet_plus_dirty_is_one_entry():
    assert "diaper: 'both'" in card() and "Wet + dirty" in card()


def test_cleanups():
    assert "old Today" not in (FRONT / "components/frame/PagesDrawer.jsx").read_text()
    assert "Feed L" not in card() and "SIDE[side]" in card()
    assert ".replace(/\\.md$/i, '')" in (FRONT / "module_packages/notes/frontend/Notes.jsx").read_text()
    today = (D / "TodayHome.jsx").read_text()
    assert "friendlyDue(t.due_date)" in today and "min-w-[44px]" in today


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_helpers_under_node():
    script = (
        "import('" + (D / "babyUtil.js").as_uri() + "').then(m => {"
        "const n = new Date(2026, 11, 25, 12, 0);"
        "console.log(JSON.stringify([m.fmtMin(134), m.fmtMin(45), m.fmtMin(120),"
        "m.dayLabel('2026-12-24 11:46 PM', n), m.dayLabel('2026-12-24 9:10 AM', n),"
        "m.dayLabel('2026-12-25 2:05 AM', n), m.dayLabel('2026-12-20 4:00 PM', n),"
        "m.friendlyDue('2026-12-26', n), m.friendlyDue('2026-12-22', n), m.friendlyDue('2026-12-25', n),"
        "m.isRetryable(new TypeError('Failed to fetch')), m.isRetryable(new Error('A feed needs side')),"
        "...[401, 403, 429, 500, 503, 400, 422, 404].map(st => m.isRetryable(Object.assign(new Error('x'), { status: st }))),"
        "m.isRefusal(Object.assign(new Error('x'), { status: 422 })), m.isRefusal(Object.assign(new Error('x'), { status: 401 }))]))})"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    got = json.loads(out)
    assert got == [
        "2h 14m", "45 min", "2h", "Last night 11:46 PM", "Yesterday 9:10 AM", "Today 2:05 AM", "Dec 20 4:00 PM",
        {"text": "Tomorrow", "overdue": False}, {"text": "3 days overdue", "overdue": True},
        {"text": "Today", "overdue": False}, True, False,
        True, True, True, True, True, False, False, False, True, False,
    ]


def test_a_save_on_a_lapsed_session_or_busy_server_is_kept_not_lost():
    q = (D / "babyQueue.js").read_text()
    assert "isRefusal" in q and "!isRefusal(e)) break" in q
    assert "status" in (FRONT / "lib" / "api.js").read_text() and "httpError(" in (FRONT / "lib" / "api.js").read_text()
