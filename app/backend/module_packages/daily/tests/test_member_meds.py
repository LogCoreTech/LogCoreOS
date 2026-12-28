"""Grown-up medicines: doses, plans, next due, reminders, and the spouse-write access rule."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pytest
from fastapi import HTTPException

from module_packages.daily.backend import member_health, member_meds, router
from module_packages.daily.backend.agent_tools import TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

NOW = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)  # 9:00 AM in Chicago


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def jaylin(anna):
    return auth_service.create_user("jay@example.com", "password123", "Jaylin", role="admin", timezone="America/Chicago")


def test_dose_shows_on_the_timeline_and_hiding_it_frees_it(anna):
    d = member_health.log_dose(anna, None, "Ibuprofen", "200 mg", at="2026-12-27T14:30:00+00:00", now=NOW)
    rows = member_health.timeline(anna, "me")["rows"]
    assert rows[0]["kind"] == "dose" and rows[0]["title"] == "Dose: Ibuprofen" and rows[0]["value"] == "200 mg"
    assert member_health.timeline(anna, "me", ["dose"])["total"] == 1
    member_health.set_hidden(anna, d["id"], None)
    assert member_health.timeline(anna, "me")["total"] == 0
    with pytest.raises(ValueError):
        member_health.log_dose(anna, None, "", "1")


def test_set_times_plan_next_due_moves_after_a_dose(anna):
    p = member_meds.add_plan(anna, None, "Ibuprofen", "200 mg", times=["20:00", "8:00"], now=NOW)
    assert p["times"] == ["08:00", "20:00"]
    assert member_meds.add_plan(anna, None, "ibuprofen", "200 mg", times=["08:00", "20:00"], now=NOW)["already_loaded"]
    v = member_meds.view(anna, None, NOW)
    assert v["next"]["status"] == "overdue" and v["next"]["due_at"].startswith("2026-12-27T14:00")  # 8 AM missed so far
    d = member_health.log_dose(anna, None, "Ibuprofen", "200 mg", at="2026-12-27T14:20:00+00:00", now=NOW)
    v = member_meds.view(anna, None, NOW)
    assert v["next"]["status"] == "upcoming" and v["next"]["due_at"].startswith("2026-12-28T02:00")  # 8 PM Chicago
    assert v["recent_doses"][0]["id"] == d["id"]
    member_health.set_hidden(anna, d["id"], None)  # hiding the dose frees the slot
    assert member_meds.view(anna, None, NOW)["next"]["status"] == "overdue"


def test_every_hours_plan_counts_from_the_last_dose(anna):
    member_meds.add_plan(anna, None, "Amoxicillin", "500 mg", every_hours=8, now=NOW)
    assert member_meds.view(anna, None, NOW)["next"]["status"] in ("due", "overdue")
    member_health.log_dose(anna, None, "Amoxicillin", "500 mg", at="2026-12-27T14:00:00+00:00", now=NOW)
    n = member_meds.view(anna, None, NOW)["next"]
    assert n["due_at"].startswith("2026-12-27T22:00") and n["status"] == "upcoming"


def test_plan_needs_times_or_interval_not_both_and_valid_values(anna):
    for kw in ({}, {"times": ["08:00"], "every_hours": 8}, {"times": ["25:00"]}, {"every_hours": 0}):
        with pytest.raises(ValueError):
            member_meds.add_plan(anna, None, "X", **kw)
    with pytest.raises(ValueError):
        member_meds.add_plan(anna, "baby", "X", times=["08:00"])


def test_end_date_stops_the_plan(anna):
    member_meds.add_plan(anna, None, "Course", times=["08:00"], end_on="2026-12-26", now=NOW)
    assert member_meds.view(anna, None, NOW)["next"] is None


def test_hide_and_restore_plan(anna):
    p = member_meds.add_plan(anna, None, "Course", times=["08:00"], now=NOW)
    member_meds.set_plan_hidden(anna, None, p["id"], True)
    assert member_meds.view(anna, None, NOW)["plans"] == []
    member_meds.set_plan_hidden(anna, None, p["id"], False)
    assert len(member_meds.view(anna, None, NOW)["plans"]) == 1


def test_reminder_goes_to_the_person_once(anna, jaylin):
    member_meds.add_plan(anna, None, "Ibuprofen", "200 mg", times=["08:00"], now=NOW)
    sent = []
    notify = lambda user, title, body, **kw: sent.append((user, title, body))
    assert member_meds.run_reminders(NOW, notify) == 1
    assert sent == [("Anna", "💊 Ibuprofen", "200 mg due now")]  # only to her, never to Jaylin
    assert member_meds.run_reminders(NOW, notify) == 0  # once per due dose
    member_health.log_dose(anna, None, "Ibuprofen", "200 mg", at="2026-12-27T14:10:00+00:00", now=NOW)
    assert member_meds.run_reminders(NOW, notify) == 0
    late = datetime(2026, 12, 28, 3, 30, tzinfo=timezone.utc)  # 9:30 PM Chicago: no reminders after 9 PM
    member_meds.add_plan(jaylin, None, "Vit", times=["20:00"], now=NOW)
    assert member_meds.run_reminders(late, notify) == 0


# -- the access rule --------------------------------------------------------------------------------------------


def test_spouse_default_on_can_read_add_edit_hide_and_log_doses_for_her(anna, jaylin):
    assert member_health.settings("Jaylin")["spouse_write"] is True
    rec = member_health.log_medicine(anna, "Jaylin", "Iron", "65 mg", now=NOW)
    assert rec["added_by"] == "Added by Anna"
    assert member_health.timeline(anna, "Jaylin")["total"] == 1
    member_health.edit_record(anna, rec["id"], "Jaylin", dose="130 mg")
    row = member_health.timeline(jaylin, "me")["rows"][0]
    assert row["value"] == "130 mg" and row["edited_by"] == "Edited by Anna" and row["added_by"] == "Added by Anna"
    member_health.log_dose(anna, "Jaylin", "Iron", "65 mg", now=NOW)
    assert member_meds.add_plan(anna, "Jaylin", "Iron", "65 mg", times=["09:00"], now=NOW)["added_by"] == "Added by Anna"
    assert member_meds.view(anna, "Jaylin", NOW)["plans"][0]["name"] == "Iron"
    member_health.set_hidden(anna, rec["id"], "Jaylin")
    assert member_health.timeline(anna, "Jaylin", ["medicine"])["total"] == 0


def test_key_is_stamped_via_altair(anna, jaylin):
    key = {**anna, "_api_key": {"id": 1}}
    out = execute("log_member_dose", {"member": "Jaylin", "name": "Iron", "dose": "65 mg", "at": "2026-12-27T09:00"}, key)
    assert out["added_by"] == "Added by Anna (via Altair)"
    assert execute("add_member_medicine_plan", {"member": "Jaylin", "name": "Iron", "times": ["09:00"]}, key)["added_by"].endswith("(via Altair)")
    assert execute("get_member_medicines", {"member": "Jaylin"}, key)["plans"]
    assert execute("log_member_health", {"member": "Jaylin", "kind": "dose", "name": "Iron"}, key)["type"] == "dose"


def test_switch_off_refuses_everything_and_only_the_owner_flips_it(anna, jaylin):
    rec = member_health.log_medicine(jaylin, None, "Iron", "65 mg", now=NOW)
    member_health.log_dose(jaylin, None, "Iron", "65 mg", now=NOW)
    assert member_health.set_spouse_write(jaylin, False)["spouse_write"] is False
    fns = [lambda: member_health.timeline(anna, "Jaylin"), lambda: member_meds.view(anna, "Jaylin", NOW),
           lambda: member_health.log_medicine(anna, "Jaylin", "x", now=NOW), lambda: member_health.log_dose(anna, "Jaylin", "x", now=NOW),
           lambda: member_health.edit_record(anna, rec["id"], "Jaylin", note="x"), lambda: member_health.set_hidden(anna, rec["id"], "Jaylin"),
           lambda: member_meds.add_plan(anna, "Jaylin", "x", times=["08:00"]), lambda: member_health.export_rows(anna, "Jaylin")]
    for fn in fns:
        with pytest.raises(member_health.AccessDenied):
            fn()
    key = {**anna, "_api_key": {"id": 1}}
    assert execute("log_member_dose", {"member": "Jaylin", "name": "x"}, key)["error"]
    assert execute("get_member_medicines", {"member": "Jaylin"}, key)["error"]
    with pytest.raises(HTTPException) as e:
        router.member_medicines("Jaylin", anna)
    assert e.value.status_code == 403
    # she can turn it back on; nobody can flip it for her
    assert execute("set_health_spouse_write", {"allow": True}, {**jaylin, "_api_key": {"id": 2}})["spouse_write"] is True
    assert member_health.timeline(anna, "Jaylin")["total"] == 2


def test_journal_notes_and_non_health_stay_out_of_reach(anna, jaylin):
    """The switch only ever opens the health record: no journal/notes/brain kinds exist in it, and the member
    tools take no path or file name that could point elsewhere."""
    member_health.log_medicine(jaylin, None, "Iron", now=NOW)
    for bad in ("journal", "note", "notes", "memory", "brain"):
        with pytest.raises(ValueError):
            member_health.timeline(anna, "Jaylin", [bad])
    assert not {"journal", "note", "notes", "memory", "brain"} & set(member_health.ADULT_TYPES)
    rid = member_health.log_medicine(anna, None, "Own", now=NOW)["id"]
    with pytest.raises(ValueError):
        member_health.edit_record(anna, rid, "Jaylin", note="x")  # Anna's id is not in Jaylin's record
    names = {t["name"]: t for t in TOOL_SCHEMAS}
    for n in ("log_member_dose", "add_member_medicine_plan", "get_member_medicines"):
        assert not {"path", "file", "folder"} & set(names[n]["input_schema"]["properties"])
        assert n in MODULE.owned_agent_tools
    assert "get_member_medicines" in MODULE.read_only_agent_tools
    assert "log_member_dose" not in MODULE.read_only_agent_tools
    # a guest of the family is never a spouse
    g = auth_service.create_user("g@example.com", "password123", "Gus")
    g["feature_role"] = "guest"
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(g, "Jaylin")
    with pytest.raises(member_health.AccessDenied):
        member_health.log_dose(g, "Jaylin", "x")
