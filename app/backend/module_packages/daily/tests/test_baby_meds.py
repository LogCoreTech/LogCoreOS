"""Baby medicine dose plans: matching a logged dose, done/due/upcoming/missed,
the 'next:' line, reminders firing once, the loader file and the MCP tools."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby_health, baby_meds
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

PLAN_FILE = Path(__file__).parent.parent / "data" / "natal_k_plan.json"


def utc(y, m, d, h=15, mi=0):  # 15:00 UTC = 9:00 AM in Chicago (winter)
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


@pytest.fixture()
def users(brain):
    anna = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    ben = auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    return anna, ben


@pytest.fixture()
def plan(users):
    anna, _ = users
    return baby_meds.add_plan(anna, "Natal K", [["2027-01-01", "4 drops"], ["2027-01-08", "2 drops"], ["2027-01-15", "2 drops"]])


def statuses(now):
    return [d["status"] for d in baby_meds.view("Anna", now)["plans"][0]["doses"]]


def test_status_done_due_upcoming_missed(users, plan):
    anna, _ = users
    assert statuses(utc(2026, 12, 30)) == ["upcoming"] * 3
    assert statuses(utc(2027, 1, 1)) == ["due", "upcoming", "upcoming"]
    assert statuses(utc(2027, 1, 9)) == ["missed", "missed", "upcoming"]
    baby_health.log_medicine(anna, "natal k", "4 drops", at="2027-01-01T09:30", now=utc(2027, 1, 1, 16))
    assert statuses(utc(2027, 1, 9)) == ["done", "missed", "upcoming"]


def test_logging_ticks_nearest_unticked_dose_within_window(users, plan):
    anna, _ = users
    rec = baby_health.log_medicine(anna, "Natal K", "2 drops", at="2027-01-06T09:00", now=utc(2027, 1, 6))
    assert rec["planned_dose"]["dose_on"] == "2027-01-08"  # 2 days from the 8th, 5 from the 1st
    # another medicine, or one far from any planned dose, ticks nothing
    assert "planned_dose" not in baby_health.log_medicine(anna, "Tylenol", "1 ml", now=utc(2027, 1, 8))
    assert "planned_dose" not in baby_health.log_medicine(anna, "Natal K", "2 drops", at="2027-01-27T09:00", now=utc(2027, 1, 27))
    # a second log the same week takes the next open dose, never the ticked one twice
    again = baby_health.log_medicine(anna, "Natal K", "2 drops", at="2027-01-09T09:00", now=utc(2027, 1, 9))
    assert "planned_dose" not in again  # the 1st is 8 days off, the 15th 6 days off, the 8th is taken


def test_hide_frees_the_dose_restore_ticks_again(users, plan):
    anna, _ = users
    rec = baby_health.log_medicine(anna, "Natal K", "4 drops", at="2027-01-01T09:00", now=utc(2027, 1, 1))
    assert statuses(utc(2027, 1, 2))[0] == "done"
    baby_health.set_hidden(anna, rec["id"], True)
    assert statuses(utc(2027, 1, 2))[0] == "missed"
    baby_health.set_hidden(anna, rec["id"], False)
    assert statuses(utc(2027, 1, 2))[0] == "done"


def test_next_line(users, plan):
    anna, _ = users
    nxt = baby_meds.view("Anna", utc(2026, 12, 30))["next"]  # Wed 12-30; the dose is Fri 2027-01-01
    assert nxt["text"] == "next: Natal K, 4 drops, Fri" and nxt["status"] == "upcoming"
    assert baby_meds.view("Anna", utc(2027, 1, 1))["next"]["label"] == "today"
    assert baby_meds.view("Anna", utc(2026, 12, 31))["next"]["label"] == "tomorrow"
    baby_health.log_medicine(anna, "Natal K", "4 drops", at="2027-01-01T09:00", now=utc(2027, 1, 1))
    assert baby_meds.view("Anna", utc(2027, 1, 2))["next"]["text"] == "next: Natal K, 2 drops, Fri"
    # the health screen carries the same line and the plans
    ov = baby_health.overview(utc(2027, 1, 2))
    assert ov["next_medicine"]["on"] == "2027-01-08" and ov["medicine_plans"][0]["name"] == "Natal K"


def test_reminders_fire_once_to_both_parents_in_the_window(users, plan):
    sent = []
    notify = lambda u, t, b, source="", url="/", **kw: sent.append((u, t, b))  # noqa: E731
    assert baby_meds.run_reminders(utc(2027, 1, 1, 14, 59), notify) == 0  # 8:59 AM: too early
    assert baby_meds.run_reminders(utc(2026, 12, 31, 15), notify) == 0  # not a dose day
    assert baby_meds.run_reminders(utc(2027, 1, 1, 15, 0), notify) == 1
    assert sorted(u for u, _, _ in sent) == ["Anna", "Ben"] and sent[0][2] == "4 drops today"
    assert baby_meds.run_reminders(utc(2027, 1, 1, 15, 15), notify) == 0  # every 15 min, still once
    assert len(sent) == 2


def test_no_reminder_when_already_given_or_late_at_night_or_hidden(users, plan):
    anna, _ = users
    sent = []
    notify = lambda u, t, b, source="", url="/", **kw: sent.append(u)  # noqa: E731
    baby_health.log_medicine(anna, "Natal K", "4 drops", at="2027-01-01T08:00", now=utc(2027, 1, 1, 14))
    assert baby_meds.run_reminders(utc(2027, 1, 1, 16), notify) == 0  # given before the reminder
    assert baby_meds.run_reminders(utc(2027, 1, 9, 4), notify) == 0  # 10 PM Jan 8 local: past 9 PM
    baby_meds.set_hidden(anna, plan["id"], True)
    assert baby_meds.run_reminders(utc(2027, 1, 15, 16), notify) == 0 and sent == []
    assert baby_meds.view("Anna", utc(2027, 1, 15))["plans"] == []  # hidden, not deleted
    baby_meds.set_hidden(anna, plan["id"], False)
    assert baby_meds.run_reminders(utc(2027, 1, 15, 16), notify) == 1


def test_guests_cannot_write_and_validation(users):
    anna, _ = users
    guest = auth_service.create_user("g@example.com", "password123", "Gus")
    guest["feature_role"] = "guest"
    with pytest.raises(ValueError):
        baby_meds.add_plan(guest, "Natal K", [["2027-01-01", "4 drops"]])
    for bad in (("", [["2027-01-01", "x"]]), ("Natal K", []), ("Natal K", [["01/01/2027", "x"]])):
        with pytest.raises(ValueError):
            baby_meds.add_plan(anna, *bad)


def test_loader_file_is_idempotent_and_links_day_one(users):
    anna, _ = users
    first = baby_meds.load_file(anna, str(PLAN_FILE), now=utc(2026, 12, 26))
    again = baby_meds.load_file(anna, str(PLAN_FILE), now=utc(2026, 12, 26))
    assert again.get("already_loaded") and again["id"] == first["id"]
    doses = first["doses"]
    assert len(doses) == 14 and doses[0]["done_record_id"] == "7707c8cd90"
    assert [d["amount"] for d in doses[1:3]] == ["4 drops", "2 drops"] and doses[-1]["on"] == "2027-03-26"
    assert all(d["done_record_id"] is None for d in doses[1:])
    assert len(baby_meds.view("Anna", utc(2026, 12, 27))["plans"]) == 1


def test_mcp_tools(users):
    anna, _ = users
    names = {t["name"] for t in TOOL_SCHEMAS}
    assert {"add_baby_medicine_plan", "get_baby_medicine_plan", "hide_baby_medicine_plan"} <= names
    assert "get_baby_medicine_plan" in READ_TOOLS and "get_baby_medicine_plan" in MODULE.read_only_agent_tools
    assert {"add_baby_medicine_plan", "hide_baby_medicine_plan"} <= set(MODULE.owned_agent_tools)
    data = json.loads(PLAN_FILE.read_text())
    made = execute("add_baby_medicine_plan", data, anna)
    got = execute("get_baby_medicine_plan", {}, anna)
    assert got["plans"][0]["id"] == made["id"] and got["next"] is not None
    assert execute("hide_baby_medicine_plan", {"id": made["id"]}, anna)["hidden"] is True
