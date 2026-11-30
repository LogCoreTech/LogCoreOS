"""Mine or Family through the real task and calendar routes: who sees what,
who may change what (services/family_scope.py)."""

import pytest
from fastapi import HTTPException

from module_packages.calendar.backend import router as calendar
from module_packages.tasks.backend import router as tasks
from routers._event_models import EventCreate, EventUpdate

MOM = {"name": "Mom", "role": "admin", "feature_role": "member"}
DAD = {"name": "Dad", "role": "member", "feature_role": "member"}
KID = {"name": "Kid", "role": "member", "feature_role": "kid"}
GUEST = {"name": "Gran", "role": "member", "feature_role": "guest"}


def _add(user, title, scope="private", **extra):
    return tasks.add_task(
        tasks.TaskCreate(title=title, category="Home", scope=scope, **extra), user
    )


def _titles(user, scope):
    return sorted(t["title"] for t in tasks.list_tasks(scope, user))


def _status(exc_info):
    return exc_info.value.status_code


# --- seeing ------------------------------------------------------------------


def test_everyone_sees_family_tasks_and_only_their_own_private_ones(brain):
    _add(MOM, "Mom private")
    _add(KID, "Kid private")
    shared = _add(MOM, "Take out bins", scope="family")

    assert shared["scope"] == "family" and shared["owner"] == "Mom"
    assert shared["created_by"] == "Mom"
    assert _titles(MOM, "mine") == ["Mom private"]
    assert _titles(KID, "mine") == ["Kid private"]
    assert _titles(KID, "family") == ["Take out bins"]
    assert _titles(GUEST, "family") == ["Take out bins"]
    assert _titles(KID, "all") == ["Kid private", "Take out bins"]
    assert "scope" in tasks.list_tasks("mine", MOM)[0]


def test_someone_elses_private_task_does_not_exist_for_me(brain):
    private = _add(MOM, "Mom's secret")
    with pytest.raises(HTTPException) as exc:
        tasks.update_task(private["id"], tasks.TaskUpdate(title="Hacked"), DAD)
    assert _status(exc) == 404
    with pytest.raises(HTTPException) as exc:
        tasks.delete_task(private["id"], DAD)
    assert _status(exc) == 404
    assert _titles(MOM, "mine") == ["Mom's secret"]


# --- changing ----------------------------------------------------------------


def test_a_parent_may_change_any_family_task_a_kid_only_their_own(brain):
    moms = _add(MOM, "Mom's family task", scope="family")
    kids = _add(KID, "Kid's family task", scope="family")

    assert tasks.update_task(kids["id"], tasks.TaskUpdate(title="Edited by Dad"), DAD)["title"] == (
        "Edited by Dad"
    )
    assert tasks.update_task(kids["id"], tasks.TaskUpdate(priority="High"), KID)["priority"] == (
        "High"
    )
    with pytest.raises(HTTPException) as exc:
        tasks.update_task(moms["id"], tasks.TaskUpdate(title="Kid was here"), KID)
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        tasks.delete_task(moms["id"], KID)
    assert _status(exc) == 403
    assert tasks.delete_task(kids["id"], MOM) == {"ok": True}


def test_whoever_a_family_task_is_assigned_to_may_tick_it_off_and_nothing_else(brain):
    chore = _add(MOM, "Feed the dog", scope="family", assigned_to="Kid")

    done = tasks.update_task(chore["id"], tasks.TaskUpdate(status="done"), KID)
    assert done["status"] == "done" and done["completed_by"] == "Kid"
    with pytest.raises(HTTPException) as exc:
        tasks.update_task(chore["id"], tasks.TaskUpdate(status="pending", title="x"), KID)
    assert _status(exc) == 403
    # Not assigned to the guest: no ticking either.
    with pytest.raises(HTTPException) as exc:
        tasks.update_task(chore["id"], tasks.TaskUpdate(status="pending"), GUEST)
    assert _status(exc) == 403


def test_guests_cannot_add_family_tasks(brain):
    with pytest.raises(HTTPException) as exc:
        _add(GUEST, "Guest idea", scope="family")
    assert _status(exc) == 403
    assert _add(GUEST, "Guest's own")["scope"] == "private"


def test_sharing_and_taking_back(brain):
    task = _add(KID, "Science project")

    shared = tasks.update_task(task["id"], tasks.TaskUpdate(scope="family"), KID)
    assert shared["scope"] == "family" and shared["owner"] == "Kid"
    assert _titles(MOM, "family") == ["Science project"]

    # A parent can edit it, but only the owner can take it back.
    with pytest.raises(HTTPException) as exc:
        tasks.update_task(task["id"], tasks.TaskUpdate(scope="private"), MOM)
    assert _status(exc) == 403
    back = tasks.update_task(task["id"], tasks.TaskUpdate(scope="private", title="Mine again"), KID)
    assert back["scope"] == "private" and back["title"] == "Mine again"
    assert _titles(MOM, "family") == []


def test_bulk_delete_checks_each_task(brain):
    mine = _add(KID, "Kid's own")
    family_of_mom = _add(MOM, "Mom's family task", scope="family")
    someone_elses = _add(DAD, "Dad private")

    result = tasks.bulk_delete_tasks(
        tasks.BulkDeleteRequest(ids=[mine["id"], family_of_mom["id"], someone_elses["id"], "nope"]),
        KID,
    )
    assert result["deleted"] == [mine["id"]]
    assert {f["id"]: f["error"] for f in result["failed"]} == {
        family_of_mom["id"]: "You don't have permission to change this.",
        someone_elses["id"]: "Task not found",
        "nope": "Invalid task ID format",
    }


# --- calendar ----------------------------------------------------------------


def _event(user, title, scope="private"):
    return calendar.add_event(EventCreate(title=title, start_date="2026-12-01", scope=scope), user)


def test_family_events_follow_the_same_rules(brain):
    _event(MOM, "Mom's appointment")
    party = _event(KID, "Birthday party", scope="family")

    assert party["scope"] == "family" and party["owner"] == "Kid"
    assert [e["title"] for e in calendar.list_events("mine", MOM)] == ["Mom's appointment"]
    assert [e["title"] for e in calendar.list_events("family", GUEST)] == ["Birthday party"]
    assert calendar.get_event(party["id"], DAD)["title"] == "Birthday party"

    assert calendar.update_event(party["id"], EventUpdate(color="red"), DAD)["color"] == "red"
    with pytest.raises(HTTPException) as exc:
        calendar.update_event(party["id"], EventUpdate(title="Cancelled"), GUEST)
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        _event(GUEST, "Guest event", scope="family")
    assert _status(exc) == 403

    private = calendar.update_event(party["id"], EventUpdate(scope="private"), KID)
    assert private["scope"] == "private"
    with pytest.raises(HTTPException) as exc:
        calendar.get_event(party["id"], DAD)
    assert _status(exc) == 404
    calendar.delete_event(party["id"], KID)
    assert calendar.list_events("all", KID) == []
