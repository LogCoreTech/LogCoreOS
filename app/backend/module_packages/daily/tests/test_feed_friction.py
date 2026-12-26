"""Feed friction fixes (0.13.9 follow-up): a forgotten feed timer stops itself on the server, tiny ml
amounts, feed tags and notes, and the sleep monitor list never makes devices by itself."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_profile, sleep_log
from services import auth_service

NOW = datetime(2026, 12, 25, 23, 0, tzinfo=timezone.utc)


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


def mins(n):
    return NOW + timedelta(minutes=n)


def test_forgotten_timer_stops_itself_at_the_limit_on_load(anna):
    baby.feed_timer_start(anna, "bottle", now=NOW)
    # inside the limit: still running
    assert baby.feed_timer_get(anna, now=mins(44))["timer"]["limit_minutes"] == 45
    assert baby.list_entries("Anna", now=mins(44))["total"] == 0
    # app closed for 3 hours; the next load closes it, capped at start + 45 min
    r = baby.feed_timer_get(anna, now=mins(180))
    assert r["timer"] is None
    e = baby.list_entries("Anna", now=mins(180))["entries"][0]
    assert e["auto_stopped"] is True and e["source"] == "timer" and e["stopped_by"] == "auto"
    assert datetime.fromisoformat(e["end_at"]) == mins(45)
    assert e["minutes"] == 45 and e["side"] == "bottle"
    # it is a real, counted feed that can be corrected by editing the end time
    assert e["counts"] is True
    fixed = baby.edit_entry(anna, e["id"], end_at=mins(12).isoformat())
    assert "auto_stopped" not in fixed and fixed["minutes"] == 12


def test_limit_is_changeable_in_the_baby_profile(anna):
    baby_profile.update(anna, {"feed_timer_limit": 20})
    baby.feed_timer_start(anna, "L", now=NOW)
    assert baby.feed_timer_get(anna, now=mins(19))["timer"]["limit_minutes"] == 20
    assert baby.feed_timer_get(anna, now=mins(21))["timer"] is None
    e = baby.list_entries("Anna", now=mins(21))["entries"][0]
    assert datetime.fromisoformat(e["end_at"]) == mins(20) and e["minutes"] == 20
    with pytest.raises(ValueError):
        baby_profile.update(anna, {"feed_timer_limit": 2})


def test_summary_and_start_also_close_it(anna):
    baby.feed_timer_start(anna, "R", now=NOW)
    s = baby.summary("Anna", now=mins(100))
    assert s["feed_timer"] is None and s["feeds_today"] == 1
    # a new feed can start after a forgotten one
    r = baby.feed_timer_start(anna, "L", now=mins(101))
    assert r["state"] == "started"


def test_stop_after_the_limit_caps_the_end_and_marks_it(anna):
    t = baby.feed_timer_start(anna, "bottle", now=NOW)["timer"]
    out = baby.feed_timer_stop(anna, outcome="left_some", ml=14, note="sleepy", tags=["sleepy", "took_poorly"], timer_id=t["id"], now=mins(70))
    e = out["entry"]
    assert datetime.fromisoformat(e["end_at"]) == mins(45) and e["auto_stopped"] is True
    assert e["ml"] == 14 and e["note"] == "sleepy" and e["tags"] == ["sleepy", "took_poorly"]


def test_finish_sheet_answers_land_on_an_entry_that_stopped_itself(anna):
    t = baby.feed_timer_start(anna, "bottle", now=NOW)["timer"]
    baby.feed_timer_get(anna, now=mins(46))  # the server closed it while the sheet was open
    out = baby.feed_timer_stop(anna, outcome="left_some", ml=14, note="fell asleep", tags=["sleepy"], timer_id=t["id"], now=mins(47))
    assert out["state"] == "already_stopped"
    e = baby.list_entries("Anna", now=mins(47))["entries"][0]
    assert e["ml"] == 14 and e["outcome"] == "left_some" and e["note"] == "fell asleep" and e["tags"] == ["sleepy"] and e["auto_stopped"]
    assert baby.list_entries("Anna", now=mins(47))["total"] == 1  # never a second entry


def test_note_and_tags_alone_land_on_an_entry_that_stopped_itself(anna):
    t = baby.feed_timer_start(anna, "bottle", now=NOW)["timer"]
    baby.feed_timer_get(anna, now=mins(46))
    out = baby.feed_timer_stop(anna, note="sleepy", tags=["sleepy"], timer_id=t["id"], now=mins(47))  # no outcome picked
    assert out["state"] == "already_stopped"
    e = baby.list_entries("Anna", now=mins(47))["entries"][0]
    assert e["note"] == "sleepy" and e["tags"] == ["sleepy"] and e["auto_stopped"] and not e.get("outcome")
    assert baby.list_entries("Anna", now=mins(47))["total"] == 1


def test_normal_stop_is_unchanged_and_not_marked(anna):
    t = baby.feed_timer_start(anna, "L", now=NOW)["timer"]
    e = baby.feed_timer_stop(anna, outcome="well", timer_id=t["id"], now=mins(12))["entry"]
    assert "auto_stopped" not in e and e["minutes"] == 12


def test_one_ml_amounts_and_tags_on_every_way_in(anna):
    e = baby.add_entry(anna, "feed", side="bottle", ml=14, outcome="left_some", tags=["took_poorly", "sleepy"], note="falling asleep", at=NOW.isoformat(), now=NOW)
    assert e["ml"] == 14 and e["tags"] == ["sleepy", "took_poorly"]  # fixed order, no repeats
    baby_profile.update(anna, {"feed_unit": "ml"})
    row = baby.list_entries("Anna", now=NOW)["entries"][0]
    assert "14 ml" in row["label"] and row["note"] == "falling asleep"
    e2 = baby.edit_entry(anna, e["id"], tags=["good_feed"], ml=19)
    assert e2["tags"] == ["good_feed"] and e2["ml"] == 19
    with pytest.raises(ValueError):
        baby.add_entry(anna, "feed", side="L", tags=["grumpy"], now=NOW)
    with pytest.raises(ValueError):
        baby.edit_entry(anna, baby.add_entry(anna, "diaper", diaper="wet", now=NOW)["id"], tags=["sleepy"])


def test_monitor_list_never_makes_devices_by_itself(anna):
    """Night-monitor check: only an explicit create_device adds a row; reading, ingesting and the
    baby card never do. (Repeated 'Night monitor' rows came from tapping 'Make its token' in a screenshot script.)"""
    assert sleep_log.list_devices(anna, "baby") == []
    sleep_log.view(anna, "baby", 14, now=NOW)
    baby.summary("Anna", now=NOW)
    assert sleep_log.list_devices(anna, "baby") == []
    sleep_log.create_device(anna, "baby", "", "night", now=NOW)
    assert [d["name"] for d in sleep_log.list_devices(anna, "baby")] == ["Night monitor"]
