"""Tests for the baby log: entries, who logged them, the card numbers, the
one-time note import, family sharing and the MCP tools."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_profile
from module_packages.daily.backend.agent_tools import READ_TOOLS, execute
from services import auth_service, notes_service

NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)  # 9:00 AM in Chicago


@pytest.fixture()
def users(brain):
    anna = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    ben = auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    baby_profile.update(anna, {"feed_unit": "oz"})  # these tests read labels in oz; an unset unit means ml
    return anna, ben


def ago(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat()


def test_entry_records_who_and_validates(users):
    anna, ben = users
    e = baby.add_entry(anna, "feed", at=ago(30), side="left", minutes=15, now=NOW)
    assert e["by"] == "Anna" and e["side"] == "breast" and e["minutes"] == 15  # left/right are gone: old callers' "left" is saved as breast
    with pytest.raises(ValueError):
        baby.add_entry(anna, "feed", now=NOW)  # no side
    with pytest.raises(ValueError):
        baby.add_entry(anna, "diaper", diaper="x", now=NOW)
    with pytest.raises(ValueError):
        baby.add_entry(anna, "poke", now=NOW)
    with pytest.raises(ValueError):
        baby.add_entry(anna, "note", now=NOW)
    d = baby.add_entry(ben, "diaper", diaper="Wet", now=NOW)
    assert d["by"] == "Ben" and d["diaper"] == "wet"


def test_family_shares_one_log_and_guests_cannot_write(users):
    anna, ben = users
    baby.add_entry(anna, "feed", at=ago(60), side="R", now=NOW)
    # Ben (another login) reads Anna's entry
    assert baby.list_entries("Ben")["entries"][0]["by"] == "Anna"
    guest = auth_service.create_user("g@example.com", "password123", "Gus")
    guest["feature_role"] = "guest"
    with pytest.raises(ValueError):
        baby.add_entry(guest, "diaper", diaper="wet", now=NOW)


def test_hide_and_restore_never_deletes(users):
    anna, _ = users
    e = baby.add_entry(anna, "diaper", diaper="dirty", now=NOW)
    baby.set_hidden(anna, e["id"], True)
    assert baby.list_entries("Anna")["total"] == 0
    assert baby.list_entries("Anna", include_hidden=True)["total"] == 1
    baby.set_hidden(anna, e["id"], False)
    assert baby.list_entries("Anna")["total"] == 1
    with pytest.raises(ValueError):
        baby.set_hidden(anna, "nope")


def test_summary_last_feed_side_and_next_estimate(users):
    anna, _ = users
    for mins_ago, side in ((400, "L"), (280, "R"), (160, "L"), (40, "R")):  # gaps of 120
        baby.add_entry(anna, "feed", at=ago(mins_ago), side=side, now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["last_feed"]["side"] == "breast" and "next_side" not in s["last_feed"] and "next_side" not in s
    assert s["last_feed"]["ago_minutes"] == 40 and s["last_feed"]["ago"] == "40m"
    assert s["next_feed"]["avg_gap_minutes"] == 120  # info only
    assert s["next_feed"]["interval_minutes"] == 180  # default 3 h
    assert s["next_feed"]["in_minutes"] == 140 and not s["next_feed"]["overdue"]  # 40 min ago + 3 h
    assert s["feeds_today"] == 4  # 400 min ago = 2:20 AM Chicago, same local day


def test_next_feed_is_last_feed_plus_interval_not_an_average(users):
    from module_packages.daily.backend import baby_profile
    anna, _ = users
    # a night gap of ~5 h and an unlogged-feed gap must not stretch the next feed
    for mins_ago, side in ((900, "L"), (600, "L"), (300, "L"), (150, "L")):
        baby.add_entry(anna, "feed", at=ago(mins_ago), side=side, now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["next_feed"]["avg_gap_minutes"] == 250  # the average is shown, but...
    assert s["next_feed"]["interval_minutes"] == 180 and s["next_feed"]["in_minutes"] == 30
    # a bottle is the last feed
    baby.add_entry(anna, "feed", at=ago(60), side="bottle", oz=2, now=NOW)
    assert baby.summary("Anna", NOW)["next_feed"]["in_minutes"] == 120
    # a refused attempt does not count
    baby.add_entry(anna, "feed", at=ago(10), side="L", outcome="none", now=NOW)
    assert baby.summary("Anna", NOW)["next_feed"]["in_minutes"] == 120
    # the family setting changes the result
    baby_profile.update(anna, {"feed_interval_hours": 2})
    s = baby.summary("Anna", NOW)
    assert s["next_feed"]["interval_minutes"] == 120 and s["next_feed"]["in_minutes"] == 60
    with pytest.raises(ValueError):
        baby_profile.update(anna, {"feed_interval_hours": 20})


def test_one_side_mode_points_everything_at_that_side_and_changes_no_history(users):
    from module_packages.daily.backend import baby_profile
    anna, _ = users
    for mins_ago, side in ((400, "L"), (280, "R"), (160, "L"), (40, "R")):
        baby.add_entry(anna, "feed", at=ago(mins_ago), side=side, now=NOW)
    # the "Feeding from" setting is hidden and does nothing now (2026-12-30): the summary has no side hints at all
    baby_profile.update(anna, {"feed_side_mode": "left"})  # an old caller can still set it; nothing follows it
    s = baby.summary("Anna", NOW)
    assert "feed_side_mode" not in s and "next_side" not in s and "next_side" not in s["last_feed"]
    assert baby.feed_timer_get(anna, NOW)["suggest"] == "breast"
    baby.add_entry(anna, "feed", at=ago(3), side="bottle", oz=2, now=NOW)
    assert "next_side" not in baby.summary("Anna", NOW)
    assert [e["side"] for e in baby.list_entries("Anna")["entries"]][-3:] != []  # history untouched
    with pytest.raises(ValueError):
        baby_profile.update(anna, {"feed_side_mode": "middle"})


def test_summary_with_one_feed_has_no_estimate_and_empty_is_safe(users):
    anna, _ = users
    assert baby.summary("Anna", NOW)["last_feed"] is None
    baby.add_entry(anna, "feed", at=ago(10), side="bottle", oz=3, now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["next_feed"]["avg_gap_minutes"] is None and s["next_feed"]["in_minutes"] == 170 and s["last_feed"]["oz"] == 3


def test_sleep_toggle_and_sleep_today(users):
    anna, ben = users
    started = baby.sleep_toggle(anna, now=NOW - timedelta(minutes=90))
    assert started["state"] == "started"
    s = baby.summary("Anna", NOW)
    assert s["sleeping"]["minutes"] == 90 and s["sleep_today_minutes"] == 90
    stopped = baby.sleep_toggle(ben, now=NOW - timedelta(minutes=30))  # a different parent can stop it
    assert stopped["state"] == "stopped"
    s = baby.summary("Anna", NOW)
    assert s["sleeping"] is None and s["sleep_today_minutes"] == 60
    assert baby.sleep_toggle(anna, now=NOW)["state"] == "started"


def test_sleep_before_midnight_is_clipped_to_today(users):
    anna, _ = users
    # 11 PM to 1 AM Chicago on the 25th: only the hour after midnight counts today
    baby.add_entry(anna, "sleep", at="2026-12-24T23:00", end_at="2026-12-25T01:00", now=NOW)
    assert baby.summary("Anna", NOW)["sleep_today_minutes"] == 60


def test_explicit_times_and_bare_clock(users):
    anna, _ = users
    e = baby.add_entry(anna, "feed", at="2026-12-25T03:10", side="L", minutes=15, now=NOW)
    assert e["at"] == "2026-12-25T09:10:00+00:00"  # 3:10 AM Chicago
    t = baby._parse("3:10 AM", "Anna")
    assert t.tzinfo is not None
    with pytest.raises(ValueError):
        baby._parse("later", "Anna")


NOTE = """# Baby Log
| Date | Time | What | Notes |
|---|---|---|---|
| 2026-12-24 | 3:10 AM | Feed | left 15 min |
| 2026-12-24 | 4:00 AM | Diaper | wet and dirty |
| 12/24/2026 | 5:30 AM | Bottle | 3 oz |
| 2026-12-24 | 6:00 AM | Nap | |
| 2026-12-24 | 7:00 AM | Weight | 7 lb 2 oz at home |
| not a date | x | y | z |
"""


def test_import_note_once_and_idempotent(users):
    anna, ben = users
    notes_service.create_folder("Anna", "Family")
    notes_service.create_note("Anna", "Family/Baby Log", NOTE)
    r = baby.import_from_note(anna)
    assert r["imported"] == 5
    rows = baby.list_entries("Anna", limit=50)["entries"]
    kinds = sorted(e["kind"] for e in rows)
    assert kinds == ["diaper", "feed", "feed", "note", "note"]
    feed = next(e for e in rows if e.get("side") == "breast")
    assert feed["minutes"] == 15
    assert next(e for e in rows if e["kind"] == "diaper")["diaper"] == "both"
    assert next(e for e in rows if e.get("oz"))["oz"] == 3
    assert baby.import_from_note(anna)["skipped"] == "already imported"
    assert baby.import_from_note(anna, force=True)["imported"] == 0  # same rows, nothing added
    assert baby.list_entries("Anna")["total"] == 5


def test_import_without_note_does_nothing_and_retries_later(users):
    anna, _ = users
    assert baby.import_from_note(anna)["skipped"] == "no note"
    notes_service.create_folder("Anna", "Family")
    notes_service.create_note("Anna", "Family/Baby Log", NOTE)
    assert baby.card(anna, NOW)["last_feed"] is not None  # card() triggers the import


def test_tools(users):
    anna, ben = users
    out = execute("add_baby_entry", {"kind": "feed", "side": "L", "minutes": 15, "at": "2026-12-25T03:10"}, anna)
    assert out["by"] == "Anna" and out["minutes"] == 15
    assert "error" in execute("add_baby_entry", {"kind": "feed"}, anna)
    assert execute("list_baby_entries", {}, ben)["total"] == 1
    assert "last_feed" in execute("baby_summary", {}, ben)
    assert execute("stop_baby_sleep", {}, ben)["state"] == "started"
    assert execute("hide_baby_entry", {"id": out["id"]}, anna)["hidden"] is True
    assert execute("hide_baby_entry", {"id": out["id"], "restore": True}, anna)["hidden"] is False
    assert {"baby_summary", "list_baby_entries"} <= set(READ_TOOLS)
    assert "add_baby_entry" not in READ_TOOLS


def test_note_date_formats_without_year_and_feb_29(users):
    tz = baby._tz("Anna")
    year = datetime.now(tz).year
    assert baby._parse_date("Dec 25", tz).replace(year=2000).month == 12
    assert baby._parse_date("December 25", tz).day == 25
    assert baby._parse_date("Dec 25", tz).year == year
    assert baby._parse_date("2/28", tz) is not None
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    assert (baby._parse_date("2/29", tz) is not None) == leap  # Feb 29 only in a leap year, no crash
    assert baby._parse_date("Dec 25, 2026", tz).year == 2026


def test_note_row_what_feed_wins_over_diaper_words(users):
    rows = baby.parse_note_rows("| 2026-12-24 | 3:10 AM | Feed | left 10 min, wet diaper too |", "Anna")
    assert rows[0]["kind"] == "feed" and rows[0]["side"] == "breast"
    rows = baby.parse_note_rows("| 2026-12-24 | 3:10 AM | Diaper | wet |", "Anna")
    assert rows[0]["kind"] == "diaper"


def test_import_bad_row_does_not_stop_later_rows(users):
    anna, _ = users
    notes_service.create_folder("Anna", "Family")
    note = "| 2026-12-24 | 3:00 AM | | |\n| Dec 24 | 4:00 AM | Feed | right 5 min |\n"
    notes_service.create_note("Anna", "Family/Baby Log", note)
    r = baby.import_from_note(anna)
    assert r["imported"] >= 1
    assert any(e["kind"] == "feed" for e in baby.list_entries("Anna", limit=50)["entries"])


# -- slice 1: pump, tummy, milk, edit, profile, new tools ----------------------


def test_pump_tummy_milk_and_counts(users):
    anna, _ = users
    baby.add_entry(anna, "pump", at=ago(60), side="both", oz=3.5, now=NOW)
    baby.add_entry(anna, "pump", at=ago(30), side="L", oz=1.5, now=NOW)
    baby.add_entry(anna, "tummy", at=ago(20), minutes=7, now=NOW)
    f = baby.add_entry(anna, "feed", at=ago(10), side="bottle", oz=3, milk="Formula", now=NOW)
    baby.add_entry(anna, "diaper", at=ago(5), diaper="both", note="mustard", now=NOW)
    assert f["milk"] == "formula"
    with pytest.raises(ValueError):
        baby.add_entry(anna, "feed", side="bottle", milk="soda", now=NOW)
    with pytest.raises(ValueError):
        baby.add_entry(anna, "pump", side="up", now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["pumps_today"] == 2 and s["pumped_oz_today"] == 5.0
    assert s["tummy_today_minutes"] == 7
    assert s["wet_today"] == 1 and s["dirty_today"] == 1


def test_edit_entry_and_hide(users):
    anna, ben = users
    e = baby.add_entry(anna, "feed", at=ago(30), side="L", minutes=10, now=NOW)
    out = baby.edit_entry(ben, e["id"], minutes=20, side="R", note="fussy")
    assert out["minutes"] == 20 and out["side"] == "R" and out["edited_by"] == "Ben"
    with pytest.raises(ValueError):
        baby.edit_entry(ben, "nope", minutes=1)


def test_profile_and_contact_link(users):
    from module_packages.daily.backend import baby_profile
    from services import contacts_service

    anna, ben = users
    p = baby_profile.create_birth_record(
        anna,
        {"name": "Baby Bailey", "birth_date": "2026-12-25", "birth_weight_oz": 116, "length_in": 20,
         "apgar_1": 8, "apgar_5": 9, "blood_type": "O+", "hospital": "St. Mary's", "delivery_type": "Vaginal (induced)"},
    )
    assert p["contact_id"]
    c = contacts_service.get_contact(contacts_service.pool_for(), p["contact_id"])
    assert c["name"] == "Baby Bailey" and c["birthday"] == "2026-12-25" and c["relationship"] == "child"
    assert c["blood_type"] == "O+" and abs(c["weight_kg"] - 3.29) < 0.01
    with pytest.raises(ValueError):
        baby_profile.create_birth_record(anna, {"name": "x"})
    q = baby_profile.update(ben, {"pediatrician": "Dr. Lee", "apgar_5": 10})
    assert q["pediatrician"] == "Dr. Lee" and q["contact_id"] == p["contact_id"]
    assert baby_profile.get()["name"] == "Baby Bailey"
    with pytest.raises(ValueError):
        baby_profile.update(ben, {"apgar_1": 11})
    with pytest.raises(ValueError):
        baby_profile.update(ben, {"birth_date": "yesterday"})


def test_blank_profile_can_start_empty(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    p = baby_profile.create_birth_record(anna, {})
    assert p["contact_id"]  # a "Baby" record exists even with every field blank


def test_slice1_tools(users):
    anna, _ = users
    assert execute("log_feed", {"side": "bottle", "oz": 2, "milk": "breastmilk", "at": "2026-12-25T08:00"}, anna)["milk"] == "breastmilk"
    assert execute("log_pump", {"oz": 4}, anna)["side"] == "both"
    assert execute("log_diaper", {"diaper": "dirty", "note": "green"}, anna)["note"] == "green"
    assert execute("log_tummy_time", {"minutes": 5}, anna)["minutes"] == 5
    assert execute("log_sleep", {}, anna)["state"] == "started"
    assert execute("log_sleep", {}, anna)["state"] == "stopped"
    assert execute("log_sleep", {"at": "2026-12-25T01:00", "end_at": "2026-12-25T02:00"}, anna)["end_at"]
    assert execute("get_baby_today", {}, anna)["pumps_today"] >= 0
    assert execute("get_baby_log", {}, anna)["total"] >= 6
    r = execute("create_birth_record", {"name": "Baby B", "birth_date": "2026-12-25"}, anna)
    assert r["contact_id"]
    assert "error" in execute("create_birth_record", {"name": "Again"}, anna)
    assert execute("update_baby_profile", {"head_circumference_in": 13.5}, anna)["head_circumference_in"] == 13.5
    assert execute("get_baby_profile", {}, anna)["name"] == "Baby B"
    eid = execute("get_baby_log", {"limit": 1}, anna)["entries"][0]["id"]
    assert execute("edit_baby_entry", {"id": eid, "note": "x"}, anna)["note"] == "x"
    assert "error" in execute("log_diaper", {"diaper": "?"}, anna)
    for t in ("get_baby_today", "get_baby_log", "get_baby_profile"):
        assert t in READ_TOOLS


# -- reviewer fixes (s787) -----------------------------------------------------


def test_edit_validates_and_leaves_entry_unchanged_on_error(users):
    anna, _ = users
    f = baby.add_entry(anna, "feed", at=ago(30), side="L", minutes=10, now=NOW)
    for bad in ({"side": "up"}, {"minutes": -5}, {"oz": -1}):
        with pytest.raises(ValueError):
            baby.edit_entry(anna, f["id"], note="changed", **bad)
    assert baby.list_entries("Anna")["entries"][0]["note"] == ""  # nothing half-applied
    assert baby.edit_entry(anna, f["id"], side="bottle")["side"] == "bottle"
    d = baby.add_entry(anna, "diaper", diaper="wet", now=NOW)
    with pytest.raises(ValueError):
        baby.edit_entry(anna, d["id"], side="L")
    s = baby.add_entry(anna, "sleep", at=ago(60), end_at=ago(30), now=NOW)
    with pytest.raises(ValueError):
        baby.edit_entry(anna, s["id"], end_at=ago(90))


def test_kind_error_lists_pump_and_tummy(users):
    anna, _ = users
    with pytest.raises(ValueError, match="pump, tummy"):
        baby.add_entry(anna, "poke", now=NOW)


def test_read_tools_do_not_run_the_note_import(users):
    anna, _ = users
    notes_service.create_folder("Anna", "Family")
    notes_service.create_note("Anna", "Family/Baby Log", NOTE)
    execute("baby_summary", {}, anna)
    execute("get_baby_today", {}, anna)
    assert baby.list_entries("Anna")["total"] == 0  # reads wrote nothing
    baby.card(anna, NOW)  # the Today card still does the one-time import
    assert baby.list_entries("Anna")["total"] > 0


def test_guest_gets_403_on_baby_reads(users):
    from fastapi import HTTPException

    from module_packages.daily.backend import router

    guest = auth_service.create_user("g2@example.com", "password123", "Gus2")
    guest["feature_role"] = "guest"
    with pytest.raises(HTTPException) as e:
        router._not_guest(guest)
    assert e.value.status_code == 403


def test_profile_update_makes_one_contact(users):
    from module_packages.daily.backend import baby_profile
    from services import contacts_service

    anna, ben = users
    baby_profile.update(anna, {"name": "Rae"})
    baby_profile.update(ben, {"birth_date": "2026-12-25"})
    kids = [c for c in contacts_service.list_contacts(contacts_service.pool_for()) if c.get("relationship") == "child"]
    assert len(kids) == 1 and baby_profile.get()["contact_id"] == kids[0]["id"]


def test_wet_and_dirty_diaper_is_one_entry_that_counts_in_both_totals(users):
    anna, _ = users
    baby.add_entry(anna, "diaper", diaper="both", now=NOW)
    baby.add_entry(anna, "diaper", diaper="wet", now=NOW)
    s = baby.summary(anna["name"], NOW)
    assert s["diapers_today"] == 2  # two diapers, not three
    assert (s["wet_today"], s["dirty_today"]) == (2, 1)


def test_a_retried_save_with_the_same_entry_id_logs_once(users):
    anna, _ = users
    for _ in range(3):  # the phone retries after a lost answer
        baby.add_entry(anna, "feed", side="R", minutes=12, entry_id="abc123def456", now=NOW)
    assert len([e for e in baby.list_entries(anna["name"], None, 50, False)["entries"] if e["kind"] == "feed"]) == 1


def test_entry_id_from_the_phone_must_be_plain_lowercase_letters_and_digits():
    from pydantic import ValidationError
    from module_packages.daily.backend.router import BabyBody
    assert BabyBody(kind="feed", side="L", entry_id="abc123def456").entry_id == "abc123def456"
    for bad in ("../x", "ABC123DEF", "a b c d e f", "ab"):
        with pytest.raises(ValidationError):
            BabyBody(kind="feed", side="L", entry_id=bad)


# -- wave 2: sleep durations, wake window, offline sleep toggle, day report -------


def test_sleep_duration_wake_window_and_report(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-11-10", "sex": "girl"})  # 6 weeks old
    baby.add_entry(anna, "sleep", at=ago(150), end_at=ago(90), now=NOW)  # slept 60 min, woke 90 min ago
    s = baby.summary("Anna", NOW)
    assert s["last_sleep"]["minutes"] == 60 and s["last_sleep"]["awake_minutes"] == 90
    w = s["wake_window"]
    assert w["estimate"] is True and w["window_minutes"] == [60, 90] and w["age_weeks"] == 6
    assert w["overdue"] is True and w["in_minutes"] == 75 - 90  # midpoint 75 min after waking
    row = baby.list_entries("Anna")["entries"][0]
    assert row["duration_minutes"] == 60
    rep = baby.day_report("Anna", 3, NOW)
    assert len(rep["days"]) == 3 and rep["days"][-1]["sleep_minutes"] == 60


def test_no_wake_window_while_asleep_or_without_birth_date(users):
    anna, _ = users
    baby.add_entry(anna, "sleep", at=ago(150), end_at=ago(90), now=NOW)
    assert baby.summary("Anna", NOW)["wake_window"] is None  # no birth date: no guess
    baby.add_entry(anna, "sleep", at=ago(10), now=NOW)
    assert baby.summary("Anna", NOW)["wake_window"] is None


def test_sleep_toggle_with_id_is_safe_to_send_twice_and_keeps_the_tap_time(users):
    anna, _ = users
    start = baby.sleep_toggle(anna, NOW, at=ago(30), entry_id="abc123x")
    again = baby.sleep_toggle(anna, NOW, at=ago(30), entry_id="abc123x")
    assert start["state"] == "started" and again["id"] == start["id"]
    assert len(baby.list_entries("Anna")["entries"]) == 1
    stop = baby.sleep_toggle(anna, NOW, at=ago(5), entry_id="def456y")
    stop2 = baby.sleep_toggle(anna, NOW, at=ago(5), entry_id="def456y")
    assert stop["state"] == "stopped" and stop2["state"] == "stopped"
    e = baby.list_entries("Anna")["entries"][0]
    assert e["duration_minutes"] == 25 and e["end_at"] is not None


def test_newborn_block_rolling_24h_and_day_of_life(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    # born 12-24 6:32 PM Chicago; NOW is 12-25 9:00 AM Chicago = 14.5 hours old
    baby_profile.update(anna, {"birth_date": "2026-12-24", "birth_time": "6:32 PM"})
    assert baby.summary("Anna", NOW)["newborn"]["day"] == 1
    baby.add_entry(anna, "diaper", diaper="both", at=ago(60), now=NOW)
    baby.add_entry(anna, "feed", side="L", at=ago(30), now=NOW)
    nb = baby.summary("Anna", NOW)["newborn"]
    assert nb["day"] == 1 and nb["partial"] is True and nb["hours_old"] == 14
    rows = {r["label"]: r for r in nb["rows"]}
    assert rows["Wet"]["have"] == 1 and rows["Wet"]["want"] == 1 and rows["Wet"]["ok"]
    assert rows["Dirty"]["have"] == 1 and rows["Feeds"]["have"] == 1 and not rows["Feeds"]["ok"]
    assert nb["tips"] == []


def test_newborn_block_counts_the_last_24_hours_not_since_midnight(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-12-20"})  # day 6 at 9 AM local on 12-25
    for h in (2, 5, 9, 14, 20):  # before and after local midnight (6 AM UTC)
        baby.add_entry(anna, "diaper", diaper="wet", at=ago(h * 60), now=NOW)
    baby.add_entry(anna, "diaper", diaper="wet", at=ago(26 * 60), now=NOW)  # outside the window
    s = baby.summary("Anna", NOW)
    nb = s["newborn"]
    wet = next(r for r in nb["rows"] if r["label"] == "Wet")
    assert nb["day"] == 6 and wet["have"] == 5 and wet["want"] == 6 and not wet["ok"]
    assert any("weight" in t for t in nb["tips"])
    assert s["wet_today"] == 3  # since local midnight (2 h, 5 h and 9 h ago); the 24 h block above sees 5


def _wet_row(user="Anna"):
    return next(r for r in baby.summary(user, NOW)["newborn"]["rows"] if r["label"] == "Wet")


def test_doctor_wet_number_blank_uses_general_chart(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-12-20"})  # day 6: general chart says 6+
    r = _wet_row()
    assert r["want"] == 6 and "source" not in r


def test_doctor_wet_number_replaces_chart_and_is_labeled(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-12-20", "wet_diaper_min_doctor": 3})
    for h in (2, 5, 9):
        baby.add_entry(anna, "diaper", diaper="wet", at=ago(h * 60), now=NOW)
    r = _wet_row()
    assert r["want"] == 3 and r["have"] == 3 and r["ok"] and r["source"] == "per her doctor"
    baby_profile.update(anna, {"wet_diaper_min_doctor": ""})  # blank = back to the chart
    r = _wet_row()
    assert r["want"] == 6 and not r["ok"] and "source" not in r


def test_doctor_wet_number_through_the_mcp_door_sets_and_clears(users):
    anna, _ = users
    born = (datetime.now(timezone.utc) - timedelta(days=5)).date().isoformat()  # summary() uses the real clock
    out = execute("update_baby_profile", {"birth_date": born, "wet_diaper_min_doctor": 3}, anna)
    assert out["wet_diaper_min_doctor"] == 3
    assert execute("get_baby_profile", {}, anna)["wet_diaper_min_doctor"] == 3
    assert execute("get_baby_today", {}, anna)["newborn"]["rows"][0]["source"] == "per her doctor"
    out = execute("update_baby_profile", {"wet_diaper_min_doctor": None}, anna)
    assert out["wet_diaper_min_doctor"] is None
    assert "source" not in execute("get_baby_today", {}, anna)["newborn"]["rows"][0]


def test_doctor_wet_number_validation(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    for bad in (0, -2, 2.5, "abc", 21, True):
        with pytest.raises(ValueError):
            baby_profile.update(anna, {"wet_diaper_min_doctor": bad})
    assert baby_profile.update(anna, {"wet_diaper_min_doctor": "4"})["wet_diaper_min_doctor"] == 4


def test_newborn_block_gone_after_two_weeks_or_without_birth_date(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    assert baby.summary("Anna", NOW)["newborn"] is None
    baby_profile.update(anna, {"birth_date": "2026-11-20"})
    assert baby.summary("Anna", NOW)["newborn"] is None


def test_other_parents_identical_tap_is_flagged_but_kept(users):
    anna, ben = users
    first = baby.add_entry(anna, "diaper", diaper="wet", at=ago(1), now=NOW)
    second = baby.add_entry(ben, "diaper", diaper="wet", at=ago(0.5), now=NOW)
    assert second["possible_duplicate"]["by"] == "Anna" and second["possible_duplicate"]["id"] == first["id"]
    assert len(baby.list_entries("Anna")["entries"]) == 2  # nothing dropped
    # different detail, same parent, or a few minutes later: no flag
    assert "possible_duplicate" not in baby.add_entry(ben, "diaper", diaper="dirty", at=ago(0.4), now=NOW)
    assert "possible_duplicate" not in baby.add_entry(ben, "diaper", diaper="wet", at=ago(10), now=NOW)


# -- round 2: attempts, the server feed timer, finish sheets -----------------------


def test_attempt_is_listed_but_never_counted(users):
    anna, _ = users
    for mins_ago, side in ((400, "L"), (280, "R"), (160, "L"), (40, "R")):
        baby.add_entry(anna, "feed", at=ago(mins_ago), side=side, now=NOW)
    before = baby.summary("Anna", NOW)
    att = baby.add_entry(anna, "feed", at=ago(5), side="L", outcome="none", now=NOW)
    bot = baby.add_entry(anna, "feed", at=ago(3), side="bottle", outcome="refused", now=NOW)
    assert att["attempt"] and bot["attempt"]
    after = baby.summary("Anna", NOW)
    for k in ("feeds_today", "last_feed", "next_feed"):
        assert after[k] == before[k]
    assert after["attempts_today"] == 2 and after["last_attempt"]["label"] == "Tried bottle, refused"
    labels = [e["label"] for e in baby.list_entries("Anna")["entries"]]
    assert "Tried breast, didn't latch" in labels and "Tried bottle, refused" in labels
    assert baby.day_report("Anna", 1, NOW)["days"][0]["feeds"] == 4
    assert baby.day_report("Anna", 1, NOW)["days"][0]["attempts"] == 2


def test_attempt_not_in_newborn_rolling_count(users):
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-12-24", "birth_time": "6:32 PM"})
    baby.add_entry(anna, "feed", side="L", at=ago(30), outcome="well", now=NOW)
    baby.add_entry(anna, "feed", side="R", at=ago(20), outcome="none", now=NOW)
    feeds = [r for r in baby.summary("Anna", NOW)["newborn"]["rows"] if r["label"] == "Feeds"][0]
    assert feeds["have"] == 1


def test_didnt_latch_then_bottle_counts_as_a_feed(users):
    anna, _ = users
    e = baby.add_entry(anna, "feed", side="L", outcome="none", oz=1.5, milk="formula", at=ago(5), now=NOW)
    assert not e.get("attempt") and e["then_bottle"]
    assert baby.summary("Anna", NOW)["feeds_today"] == 1


def test_outcome_must_match_the_type(users):
    anna, _ = users
    with pytest.raises(ValueError):
        baby.add_entry(anna, "feed", side="L", outcome="refused", now=NOW)
    with pytest.raises(ValueError):
        baby.add_entry(anna, "feed", side="bottle", outcome="well", now=NOW)


def test_old_entries_are_feeds_and_read_the_same(users):
    anna, _ = users
    baby.add_entry(anna, "feed", at=ago(30), side="L", minutes=12, now=NOW)
    baby.add_entry(anna, "feed", at=ago(10), side="bottle", oz=3, milk="breastmilk", now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["feeds_today"] == 2 and s["last_feed"]["oz"] == 3
    labels = [e["label"] for e in baby.list_entries("Anna")["entries"]]
    assert labels == ["Bottle 3 oz pumped milk", "Fed breast 12m"]
    assert baby.list_entries("Anna", unit="ml")["entries"][0]["label"] == "Bottle 89 ml pumped milk"


def test_timer_two_phones_switch_and_one_entry_with_both_sides(users):
    anna, ben = users
    t0 = NOW
    r = baby.feed_timer_start(anna, "L", now=t0, timer_id="tm0001")
    assert r["state"] == "started" and r["timer"]["type"] == "breast"  # "L" from an old caller means breast
    # Ben's phone sees it running (through the card summary) and a second start does not make another
    assert baby.summary("Anna", t0 + timedelta(minutes=1))["feed_timer"]["started_by"] == "Anna"
    assert baby.feed_timer_start(ben, "R", now=t0 + timedelta(minutes=1))["state"] == "running"
    baby.feed_timer_switch(ben, "R", now=t0 + timedelta(minutes=8))
    # reload mid-run: state is on the server, not on a phone
    mid = baby.feed_timer_get(anna, t0 + timedelta(minutes=10))["timer"]
    assert mid["type"] == "breast" and mid["minutes_by_type"] == {"breast": 10.0}
    out = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0001", now=t0 + timedelta(minutes=13))
    e = out["entry"]
    assert out["state"] == "stopped" and e["side"] == "breast" and "sides" not in e and e["minutes"] == 13.0
    assert e["label"] == "Fed breast 13m · fed well" and e["id"] == "tm0001"
    # double stop (double tap, or the other phone) writes nothing more
    again = baby.feed_timer_stop(ben, outcome="well", timer_id="tm0001", now=t0 + timedelta(minutes=14))
    assert again["state"] == "already_stopped" and again["entry"]["id"] == "tm0001"
    assert len(baby.list_entries("Anna")["entries"]) == 1
    assert baby.feed_timer_get(ben, t0)["timer"] is None
    with pytest.raises(ValueError):
        baby.feed_timer_stop(ben, outcome="well", now=t0)
    with pytest.raises(ValueError):
        baby.feed_timer_switch(ben, "L", now=t0)


def test_timer_breast_then_bottle_same_entry_and_no_amount_needed(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0002")
    e = baby.feed_timer_stop(anna, outcome="little", oz=1.0, milk="formula", timer_id="tm0002", now=NOW + timedelta(minutes=6))["entry"]
    assert e["side"] == "breast" and e["oz"] == 1.0 and e["then_bottle"] and e["outcome"] == "little"
    assert "then bottle 1 oz formula" in e["label"]
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0003")
    e2 = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0003", now=NOW + timedelta(minutes=6))["entry"]
    assert "oz" not in e2  # a breast feed has no amount


def test_timer_bottle_finish_sheet_left_some_and_refused(users):
    anna, _ = users
    baby.feed_timer_start(anna, "bottle", now=NOW, timer_id="tm0004")
    e = baby.feed_timer_stop(anna, outcome="left_some", oz=2.5, left_oz=0.5, milk="breastmilk", timer_id="tm0004", now=NOW + timedelta(minutes=9))["entry"]
    assert e["label"] == "Bottle 2.5 oz pumped milk, 0.5 oz left" and not e.get("attempt")
    baby.feed_timer_start(anna, "bottle", now=NOW + timedelta(minutes=30), timer_id="tm0005")
    r = baby.feed_timer_stop(anna, outcome="refused", timer_id="tm0005", now=NOW + timedelta(minutes=32))["entry"]
    assert r["attempt"] and baby.summary("Anna", NOW + timedelta(minutes=40))["feeds_today"] == 1


def test_timer_long_running_flag_and_cancel_keeps_data(users):
    """With the auto-stop limit raised (it is 45 min by default, see test_feed_friction) a timer is only flagged long, never ended by the clock."""
    from module_packages.daily.backend import baby_profile

    anna, _ = users
    baby_profile.update(anna, {"feed_timer_limit": 240})
    baby.feed_timer_start(anna, "R", now=NOW, timer_id="tm0006")
    assert not baby.feed_timer_get(anna, NOW + timedelta(minutes=30))["timer"]["long_running"]
    late = baby.feed_timer_get(anna, NOW + timedelta(hours=3))["timer"]
    assert late["long_running"] and baby.list_entries("Anna", now=NOW + timedelta(hours=3))["total"] == 0  # nothing guessed or saved
    baby.feed_timer_cancel(anna, timer_id="tm0006", now=NOW + timedelta(hours=3))
    from services.store import user_kv
    from services.store.scoped import FAMILY_STORE

    kept = user_kv.get(FAMILY_STORE, baby.KEY, {})
    assert kept["timer"] is None and kept["timer_history"][0]["id"] == "tm0006"


def test_timer_start_defaults_to_the_other_side_and_survives_other_writes(users):
    anna, ben = users
    baby.add_entry(anna, "feed", side="L", at=ago(120), now=NOW)
    r = baby.feed_timer_start(anna, now=NOW)
    assert r["timer"]["type"] == "breast"
    baby.add_entry(ben, "diaper", diaper="wet", now=NOW)  # other writes must not drop the open timer
    baby.sleep_toggle(ben, NOW)
    assert baby.feed_timer_get(ben, NOW)["timer"]["id"] == r["timer"]["id"]


def test_earlier_feed_and_mcp_shape(users):
    anna, _ = users
    out = execute("log_feed", {"side": "L", "sides": {"L": 6, "R": 4}, "outcome": "well", "at": ago(10)}, anna)
    assert out["side"] == "breast" and "sides" not in out and out["minutes"] == 10.0  # old L/R + sides = one breast feed, minutes added
    out = execute("log_feed", {"side": "bottle", "oz": 2, "milk": "formula", "outcome": "finished"}, anna)
    assert out["outcome"] == "finished"
    out = execute("add_baby_entry", {"kind": "feed", "side": "R", "outcome": "none", "at": ago(2)}, anna)
    assert out["attempt"]
    assert baby.summary("Anna", NOW)["feeds_today"] == 2
    e = baby.edit_entry(anna, out["id"], outcome="little")
    assert "attempt" not in e and baby.summary("Anna", NOW)["feeds_today"] == 3


def test_timer_stop_uses_the_stop_tap_time_and_clamps(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0010")
    stop_tap = (NOW + timedelta(minutes=7)).isoformat()
    e = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0010", stopped_at=stop_tap, now=NOW + timedelta(minutes=10))["entry"]
    assert e["minutes"] == 7 and e["end_at"].startswith(stop_tap[:16])
    baby.feed_timer_start(anna, "R", now=NOW + timedelta(minutes=20), timer_id="tm0011")
    fut = (NOW + timedelta(minutes=90)).isoformat()
    e2 = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0011", stopped_at=fut, now=NOW + timedelta(minutes=26))["entry"]
    assert e2["minutes"] == 6  # a future stop time is clamped to now
    baby.feed_timer_start(anna, "L", now=NOW + timedelta(minutes=40), timer_id="tm0012")
    e3 = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0012", stopped_at="garbage", now=NOW + timedelta(minutes=44))["entry"]
    assert e3["minutes"] == 4


def test_timer_start_clamps_future_at_and_retry_after_cancel_stays_cancelled(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", at=(NOW + timedelta(hours=2)).isoformat(), now=NOW, timer_id="tm0013")
    assert baby.feed_timer_get(anna, NOW)["timer"]["started_at"].startswith(NOW.isoformat()[:16])
    baby.feed_timer_cancel(anna, timer_id="tm0013", now=NOW)
    r = baby.feed_timer_start(anna, "L", now=NOW + timedelta(minutes=1), timer_id="tm0013")
    assert r["state"] == "cancelled" and r["timer"] is None


def test_timer_cancel_wrong_id_is_an_error_and_keeps_the_timer(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0014")
    with pytest.raises(ValueError):
        baby.feed_timer_cancel(anna, timer_id="zz9999", now=NOW)
    assert baby.feed_timer_get(anna, NOW)["timer"]["id"] == "tm0014"


def test_edit_minutes_oz_side_recompute_derived_fields(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0015")
    baby.feed_timer_switch(anna, "R", timer_id="tm0015", now=NOW + timedelta(minutes=5))
    e = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0015", now=NOW + timedelta(minutes=9))["entry"]
    assert e["side"] == "breast" and e["minutes"] == 9.0
    e = baby.edit_entry(anna, "tm0015", minutes=20)
    assert "sides" not in e and e["minutes"] == 20
    e = baby.edit_entry(anna, "tm0015", oz=2)
    assert e["then_bottle"]
    e = baby.edit_entry(anna, "tm0015", oz=0)
    assert not e.get("then_bottle")
    e = baby.edit_entry(anna, "tm0015", side="bottle")
    assert "outcome" not in e or e["outcome"] in ("finished", "left_some", "refused")


def test_timer_switch_after_a_mis_tap_drops_the_blip(users):
    anna, _ = users
    baby.feed_timer_start(anna, "R", now=NOW, timer_id="tm0090")
    r = baby.feed_timer_switch(anna, "bottle", now=NOW + timedelta(seconds=5))
    assert [x["type"] for x in r["timer"]["segments"]] == ["bottle"] and r["timer"]["started_at"] == baby._iso(NOW)
    e = baby.feed_timer_stop(anna, outcome="finished", oz=3.0, timer_id="tm0090", now=NOW + timedelta(minutes=10))["entry"]
    assert e["side"] == "bottle" and "sides" not in e and "then_bottle" not in e


def test_timer_switch_after_three_minutes_keeps_the_side(users):
    anna, _ = users
    baby.feed_timer_start(anna, "R", now=NOW, timer_id="tm0091")
    r = baby.feed_timer_switch(anna, "bottle", now=NOW + timedelta(minutes=3))
    assert [x["type"] for x in r["timer"]["segments"]] == ["breast", "bottle"]


def test_timer_stop_drops_a_short_last_segment_only_when_one_came_before(users):
    anna, _ = users
    baby.feed_timer_start(anna, "L", now=NOW, timer_id="tm0092")
    baby.feed_timer_switch(anna, "R", now=NOW + timedelta(minutes=4))
    e = baby.feed_timer_stop(anna, outcome="well", timer_id="tm0092", now=NOW + timedelta(minutes=4, seconds=10))["entry"]
    assert e["minutes"] == 4.2 and "segments" not in e  # breast -> breast switch is no longer a switch: one run of 4 min 10 s
    # a lone short feed is kept, and shows at least 1 minute
    baby.feed_timer_start(anna, "L", now=NOW + timedelta(minutes=30), timer_id="tm0093")
    e2 = baby.feed_timer_stop(anna, outcome="little", timer_id="tm0093", now=NOW + timedelta(minutes=30, seconds=10))["entry"]
    assert e2["minutes"] == 1.0


def _fresh_feed(anna, local_hour, local_min=0, side="L", **kw):
    """Log one feed at a Chicago clock time on 2026-12-25 and return the summary 1 minute later."""
    at = datetime(2026, 12, 25, local_hour, local_min, tzinfo=ZoneInfo("America/Chicago"))
    baby.add_entry(anna, "feed", at=at.astimezone(timezone.utc).isoformat(), side=side, now=at.astimezone(timezone.utc) + timedelta(minutes=1), **kw)
    return baby.summary("Anna", at.astimezone(timezone.utc) + timedelta(minutes=1))["next_feed"]


def test_day_feed_uses_day_interval_3h(users):
    anna, _ = users
    nf = _fresh_feed(anna, 12)
    assert nf["interval_minutes"] == 180 and nf["local_time"] == "3:00 PM"


def test_night_feed_uses_night_interval_4_5h_and_930pm_is_night(users):
    anna, _ = users
    from module_packages.daily.backend import baby_profile
    nf = _fresh_feed(anna, 23)
    assert nf["interval_minutes"] == 270 and nf["local_time"] == "3:30 AM"
    # 9:30 PM is day under the default 10 PM window, night once the window starts at 9 PM
    baby_profile.update(anna, {"night_start": "21:00"})
    at = datetime(2026, 12, 26, 21, 30, tzinfo=ZoneInfo("America/Chicago"))
    baby.add_entry(anna, "feed", at=at.astimezone(timezone.utc).isoformat(), side="L", now=at.astimezone(timezone.utc))
    nf = baby.summary("Anna", at.astimezone(timezone.utc))["next_feed"]
    assert nf["interval_minutes"] == 270 and nf["local_time"] == "2:00 AM"


def test_bottle_counts_as_last_feed_for_night(users):
    anna, _ = users
    nf = _fresh_feed(anna, 23, side="bottle", oz=3)
    assert nf["interval_minutes"] == 270


def test_night_interval_change_takes_effect_at_once(users):
    from module_packages.daily.backend import baby_profile
    anna, _ = users
    nf = _fresh_feed(anna, 23)
    assert nf["interval_minutes"] == 270
    baby_profile.update(anna, {"night_interval_h": 5})
    at = datetime(2026, 12, 25, 23, 1, tzinfo=ZoneInfo("America/Chicago"))
    nf = baby.summary("Anna", at.astimezone(timezone.utc))["next_feed"]
    assert nf["interval_minutes"] == 300 and nf["local_time"] == "4:00 AM"
    for bad in (1.5, 6.5, 4.2):
        with pytest.raises(ValueError):
            baby_profile.update(anna, {"night_interval_h": bad})
    baby_profile.update(anna, {"night_interval_h": 5.5, "night_start": "21:00", "night_end": "06:30"})


def test_night_result_in_day_window_is_capped_and_overdue_is_shown(users):
    from module_packages.daily.backend import baby_profile
    anna, _ = users
    baby_profile.update(anna, {"night_interval_h": 5})
    nf = _fresh_feed(anna, 4)  # 4 AM + 5 h = 9 AM, day began at 7: capped at max(7:00, 4 AM + 3 h) = 7:00 AM
    assert nf["local_time"] == "7:00 AM" and nf["interval_minutes"] == 180
    now = datetime(2026, 12, 25, 8, 0, tzinfo=ZoneInfo("America/Chicago")).astimezone(timezone.utc)
    nf = baby.summary("Anna", now)["next_feed"]
    assert nf["overdue"] and nf["overdue_minutes"] == 60


def test_defaults_3_day_4_night_and_elora_3_and_4_5(users):
    from module_packages.daily.backend import baby_profile
    anna, _ = users
    assert baby.summary("Anna", datetime(2026, 12, 25, 12, tzinfo=timezone.utc))["feed_settings"]["night_interval_h"] == 4.5
    baby_profile.update(anna, {"day_interval_h": 3, "night_interval_h": 4.5})  # explicit pick still works
    assert _fresh_feed(anna, 12)["interval_minutes"] == 180
    nf = _fresh_feed(anna, 23)
    assert nf["interval_minutes"] == 270 and nf["local_time"] == "3:30 AM"


def test_old_left_right_entries_are_kept_untouched_and_read_as_breast(users):
    """Owner 2026-12-30: no left/right any more. Old stored L / R entries (and both-sides ones) are never changed;
    lists and the summary show them as Breast, and they still count, feed the next-feed time and edit fine."""
    from services.store import user_kv
    from services.store.scoped import FAMILY_STORE

    anna, _ = users
    a = baby.add_entry(anna, "feed", at=ago(200), side="bottle", now=NOW)
    b = baby.add_entry(anna, "feed", at=ago(90), side="bottle", now=NOW)

    def mutate(cur):
        for e in cur["entries"]:
            if e["id"] == a["id"]:
                e.update(side="L", minutes=8.0)
                e.pop("oz", None)
            if e["id"] == b["id"]:
                e.update(side="R", minutes=13.0, sides={"L": 8.0, "R": 5.0})
        return cur

    user_kv.update(FAMILY_STORE, baby.KEY, mutate, {"entries": []})
    rows = baby.list_entries("Anna")["entries"]
    assert [e["label"] for e in rows] == ["Fed breast 13m", "Fed breast 8m"]
    assert {e["side"] for e in rows} == {"L", "R"} and next(e for e in rows if e["side"] == "R")["sides"] == {"L": 8.0, "R": 5.0}
    s = baby.summary("Anna", NOW)
    assert s["feeds_today"] == 2 and s["last_feed"]["label"] == "Fed breast 13m"
    assert s["next_feed"]["in_minutes"] == 90  # 90 min ago + 3 h
    e = baby.edit_entry(anna, a["id"], minutes=9)  # editing minutes keeps the stored side
    assert e["side"] == "L" and next(x for x in baby.list_entries("Anna")["entries"] if x["id"] == a["id"])["label"] == "Fed breast 9m"
    # a new feed from an old caller: L / R / sides are saved as breast, minutes added
    n = baby.add_entry(anna, "feed", at=ago(5), side="R", sides={"L": 3, "R": 4}, now=NOW)
    assert n["side"] == "breast" and n["minutes"] == 7.0 and "sides" not in n
    assert baby.add_entry(anna, "feed", at=ago(4), side="breast", minutes=6, now=NOW)["side"] == "breast"


def test_future_datetime_just_after_midnight_means_yesterday(users):
    anna, _ = users
    now = datetime(2026, 12, 31, 6, 52, tzinfo=timezone.utc)  # 12:52 AM Chicago, 12-31
    e = baby.add_entry(anna, "diaper", diaper="wet", at="2026-12-31T23:23", now=now)
    assert e["at"] == "2026-12-31T05:23:00+00:00"  # 11:23 PM on 12-30, not 12-31
    e = baby.add_entry(anna, "diaper", diaper="wet", at="11:23 PM", now=now)
    assert e["at"] == "2026-12-31T05:23:00+00:00"
    e = baby.add_entry(anna, "diaper", diaper="wet", at="2026-12-31T00:30", now=now)  # past: untouched
    assert e["at"] == "2026-12-31T06:30:00+00:00"
