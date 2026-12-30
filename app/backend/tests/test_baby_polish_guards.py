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


def test_no_feed_timer_one_log_sheet_breast_or_bottle_only():
    # 0.13.21: no timer, one 'Log a feed' sheet. 2026-12-30 (owner): Breast / Bottle only, no next side, no "Feeding from".
    src, flow = card(), (D / "FeedFlow.jsx").read_text()
    assert "baby-feed-timer-v1" not in flow
    assert "daily.timerStart" not in flow and "daily.timerStop" not in flow
    assert "next_side" not in src and "next_side" not in flow and "feed_side_mode" not in flow
    assert "side-mode" not in flow and "Left only" not in flow and "NEXT" not in flow
    assert "const sides = ['breast', 'bottle']" in flow


def test_details_form_scrolls_into_view_and_log_it_stays_on_screen():
    assert "scrollIntoView" in card()
    assert "sticky bottom-2" in (D / "BabyForm.jsx").read_text()


def test_edit_and_hide_buttons_are_48px_and_hide_has_a_5_second_undo():
    src = card()
    for label in ("Edit this entry", "Hide this entry"):
        line = next(l for l in src.splitlines() if label in l)
        assert "min-h-[48px]" in line and "min-w-[48px]" in line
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
    assert "Feed L" not in card() and "SIDE[e.side]" in card()
    assert ".replace(/\\.md$/i, '')" in (FRONT / "module_packages/notes/frontend/Notes.jsx").read_text()
    today = (D / "TodayHome.jsx").read_text()
    assert "friendlyDue(t.due_date)" in today and "min-w-[48px]" in today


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


# -- wave 2 (2026-12-25): sleep, night mode, doctor page, growth CSV ------------


def test_sleep_toggle_goes_through_the_offline_queue_with_its_tap_time():
    q = (D / "babyQueue.js").read_text()
    assert "saveSleepToggle" in q and "op: 'sleep'" in q and "entry_id: item.entry_id" in q
    src = card()
    assert "saveSleepToggle" in src and "onClick={toggleSleep}" in src and "daily.babySleep" not in src


def test_wake_window_is_labelled_an_estimate_and_sleep_durations_show():
    src = card()
    assert "Next nap about" in src and "(estimate)" in src and "wake-window" in src
    assert "fmtMin(e.duration_minutes)" in src and "last sleep" in src


def test_night_mode_has_a_toggle_big_buttons_and_auto():
    src = card()
    assert "night-toggle" in src and "min-h-[60px]" in src and "baby-night-v1" in src
    assert "nightActive" in src and "'auto'" in src
    util = (D / "babyUtil.js").read_text()
    assert "h >= 21 || h < 6" in util


def test_doctor_page_prints_only_itself_and_growth_exports_csv():
    s = (D / "BabySummary.jsx").read_text()
    assert "window.print()" in s and "@media print" in s and "baby-print" in s
    h = (D / "BabyHealth.jsx").read_text()
    assert "growth-csv" in h and "baby-growth.csv" in h and "BabySummary" in h
    assert "growthCsv" in (D / "babyUtil.js").read_text()


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_night_and_csv_helpers_run_under_node():
    js = (D / "babyUtil.js").read_text().replace("export function", "function").replace("export const", "const")
    prog = js + """
const a = nightActive('auto', new Date(2026, 11, 25, 23, 0)), b = nightActive('auto', new Date(2026, 11, 25, 12, 0))
const csv = growthCsv({ points: [{ on: '2026-12-25', age_days: 0, weight_kg: 3.4, weight_kg_pct: 50 }] })
console.log(JSON.stringify([a, b, nightActive('on'), nightActive('off'), csv]))
"""
    out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [True, False, True, False, "on,age_days,weight_kg,weight_kg_pct,length_cm,length_cm_pct,head_cm,head_cm_pct\n2026-12-25,0,3.4,50,,,,\n"]


def test_round1_two_phones_refresh_fast_and_offer_hide_mine():
    src = card()
    assert "setInterval(load, 15000)" in src and "visibilitychange" in src  # the other parent's tap shows up quickly
    assert "takeDuplicate" in src and 'data-testid="baby-twin"' in src and "Hide mine" in src
    q = (D / "babyQueue.js").read_text()
    assert "possible_duplicate" in q and "export function takeDuplicate" in q


def test_round1_newborn_block_shows_day_of_life_and_24h_counts():
    src = card()
    assert 'data-testid="newborn-block"' in src and "Day {s.newborn.day} of life" in src
    assert "s.newborn.note" in src  # the "not medical advice" line is always shown with it
    assert "'${acc}'" not in src  # the waiting-to-send colour bug


def test_newborn_rows_not_orange_while_baby_under_24h():
    src = card()
    assert "r.ok || s.newborn.partial ? '' : acc" in src  # no alarm colour against the full-day usual
    assert "h old · so far" in src


def test_baby_profile_keeps_all_hooks_above_its_early_return():
    """0.13.8 had useState after `if (!p) return`: opening Baby profile crashed with React error 310."""
    src = (D / "BabyProfile.jsx").read_text()
    assert src.index("const [raw, setRaw]") < src.index("if (!p) return")


def test_account_page_never_crashes_on_missing_key_list_and_has_no_timezone_row():
    # s1034: the MCP section read data.keys.filter and crashed the whole Account page when the list was missing;
    # the app is locked to America/Chicago so "timezone" is no user setting anywhere in Settings.
    mcp = (FRONT / "components" / "settings" / "McpAccessSection.jsx").read_text()
    assert "data.keys.filter" not in mcp and "Array.isArray(data.keys)" in mcp
    assert "imezone" not in (FRONT / "pages" / "settings" / "Account.jsx").read_text()
    assert "imezone" not in (FRONT / "pages" / "Settings.jsx").read_text()
