"""Session 986: hand-off line, partner push, forgotten-timer nudge, medicine Given/Skip + one follow-up."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_alerts, baby_meds, baby_profile
from services import auth_service

NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)


@pytest.fixture()
def users(brain):
    anna = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    ben = auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    baby_profile.update(anna, {"feed_unit": "oz"})
    return anna, ben


def test_handoff_line_names_who_fed_and_what_else(users):
    anna, ben = users
    assert baby.summary("Anna", NOW)["handoff"] is None
    baby.add_entry(anna, "feed", at=(NOW - timedelta(minutes=65)).isoformat(), side="left", minutes=12, now=NOW)
    baby.add_entry(ben, "diaper", at=(NOW - timedelta(minutes=45)).isoformat(), diaper="wet", now=NOW)
    h = baby.summary("Anna", NOW)["handoff"]
    assert h["head"].startswith("Anna ·") and "ago" in h["head"]
    assert "Wet diaper" in h["sub"] and "(Ben)" in h["sub"] and "Next:" not in h["sub"]


def test_partner_push_is_off_by_default_and_never_to_the_logger(users):
    anna, ben = users
    sent = []
    notify = lambda u, t, b, **kw: sent.append((u, t))  # noqa: E731
    assert baby_alerts.after_log(anna, "feed", "Fed Left 12 min", notify) == 0  # default off
    baby_alerts.set_push_mode(anna, "feeds")
    assert baby_alerts.after_log(anna, "diaper", "wet diaper", notify) == 0  # feeds only
    assert baby_alerts.after_log(anna, "feed", "Fed Left 12 min", notify) == 1
    assert sent == [("Ben", "Anna logged: Fed Left 12 min")]
    baby_alerts.set_push_mode(anna, "all")
    assert baby_alerts.after_log(ben, "diaper", "wet diaper", notify) == 1 and sent[-1][0] == "Anna"
    with pytest.raises(ValueError):
        baby_alerts.set_push_mode(anna, "loud")


def test_forgotten_timer_nudges_once_with_a_stop_button(users):
    anna, ben = users
    sent = []
    notify = lambda u, t, b, **kw: sent.append((u, t, kw))  # noqa: E731
    baby.feed_timer_start(anna, "L", now=NOW)
    assert baby_alerts.run_timer_nudge(NOW + timedelta(minutes=10), notify) == 0
    assert baby_alerts.run_timer_nudge(NOW + timedelta(minutes=26), notify) == 2
    assert sorted(u for u, _, _ in sent) == ["Anna", "Ben"] and "Breast feed still running" in sent[0][1]
    acts = sent[0][2]["push_actions"]
    assert [a["action"] for a in acts] == ["stop", "ended"] and acts[0]["post"].endswith("/feed-timer/stop")
    assert baby_alerts.run_timer_nudge(NOW + timedelta(minutes=31), notify) == 0  # once only
    baby.feed_timer_stop(anna, now=NOW + timedelta(minutes=27))
    assert baby_alerts.run_timer_nudge(NOW + timedelta(minutes=40), notify) == 0  # nothing running


def _plan(anna):
    return baby_meds.add_plan(anna, "Natal K", [["2027-01-01", "4 drops"]])


def utc(h, mi=0, d=1):
    return datetime(2027, 1, d, h, mi, tzinfo=timezone.utc)


def test_medicine_push_has_given_skip_and_one_followup(users):
    anna, ben = users
    plan = _plan(anna)
    sent = []
    notify = lambda u, t, b, **kw: sent.append((u, b, kw.get("push_actions")))  # noqa: E731
    assert baby_meds.run_reminders(utc(15, 0), notify) == 1
    assert [a["action"] for a in sent[0][2]] == ["given", "skip"] and sent[0][2][1]["body"] == {"on": "2027-01-01", "result": "skip"}
    assert baby_meds.run_reminders(utc(15, 15), notify) == 0  # not yet
    assert baby_meds.run_reminders(utc(15, 30), notify) == 1  # the one follow-up
    assert "Last reminder" in sent[-1][1]
    assert baby_meds.run_reminders(utc(16, 30), notify) == 0 and baby_meds.run_reminders(utc(18, 0), notify) == 0  # then it stops
    assert len(sent) == 4


def test_skip_stops_reminders_and_given_logs_the_dose(users):
    anna, ben = users
    plan = _plan(anna)
    notify = lambda u, t, b, **kw: None  # noqa: E731
    baby_meds.run_reminders(utc(15, 0), notify)
    assert baby_meds.respond(ben, plan["id"], "2027-01-01", "skip", utc(15, 5))["state"] == "skipped"
    assert baby_meds.respond(ben, plan["id"], "2027-01-01", "given", utc(15, 6))["state"] == "already_answered"
    assert baby_meds.run_reminders(utc(15, 40), notify) == 0
    d = baby_meds.view("Anna", utc(16))["plans"][0]["doses"][0]
    assert d["status"] == "skipped" and d["skipped_by"] == "Ben"
    assert baby_meds.view("Anna", utc(16))["next"] is None  # skipped is not "next" and not "missed"


def test_given_button_logs_the_medicine_and_ticks_the_dose(users):
    anna, ben = users
    plan = _plan(anna)
    assert baby_meds.respond(anna, plan["id"], "2027-01-01", "given", utc(15, 5))["state"] == "given"
    assert baby_meds.view("Anna", utc(16))["plans"][0]["doses"][0]["status"] == "done"
    with pytest.raises(ValueError):
        baby_meds.respond(anna, plan["id"], "2027-01-01", "maybe")
    with pytest.raises(ValueError):
        baby_meds.respond(anna, "nope", "2027-01-01", "skip")
