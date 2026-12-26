"""Tests for the baby log: entries, who logged them, the card numbers, the
one-time note import, family sharing and the MCP tools."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby
from module_packages.daily.backend.agent_tools import READ_TOOLS, execute
from services import auth_service, notes_service

NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)  # 9:00 AM in Chicago


@pytest.fixture()
def users(brain):
    anna = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    ben = auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    return anna, ben


def ago(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat()


def test_entry_records_who_and_validates(users):
    anna, ben = users
    e = baby.add_entry(anna, "feed", at=ago(30), side="left", minutes=15, now=NOW)
    assert e["by"] == "Anna" and e["side"] == "L" and e["minutes"] == 15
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
    assert s["last_feed"]["side"] == "R" and s["last_feed"]["next_side"] == "L"
    assert s["last_feed"]["ago_minutes"] == 40 and s["last_feed"]["ago"] == "40m"
    assert s["next_feed"]["avg_gap_minutes"] == 120
    assert s["next_feed"]["in_minutes"] == 80 and not s["next_feed"]["overdue"]
    assert s["feeds_today"] == 4  # 400 min ago = 2:20 AM Chicago, same local day


def test_summary_with_one_feed_has_no_estimate_and_empty_is_safe(users):
    anna, _ = users
    assert baby.summary("Anna", NOW)["last_feed"] is None
    baby.add_entry(anna, "feed", at=ago(10), side="bottle", oz=3, now=NOW)
    s = baby.summary("Anna", NOW)
    assert s["next_feed"] is None and s["last_feed"]["oz"] == 3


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
    feed = next(e for e in rows if e.get("side") == "L")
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
    assert rows[0]["kind"] == "feed" and rows[0]["side"] == "L"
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
         "apgar_1": 8, "apgar_5": 9, "blood_type": "O+", "hospital": "St. Mary's", "delivery_type": "induction"},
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
