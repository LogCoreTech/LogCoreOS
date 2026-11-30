"""Mine-or-Family records (services/store/scoped.py), through the real task,
event and goal tables."""

import pytest

from services import auth_service, events_service, task_service
from services.store.scoped import FAMILY_STORE
from services.store.tasks import TASKS


def _task(title, **extra):
    return {"title": title, "category": "Home", **extra}


def test_private_and_family_lists_are_separate(brain):
    mine = task_service.add_task("Ann", _task("Mine"))
    shared = task_service.add_task(FAMILY_STORE, _task("Ours", created_by="Ann"))
    task_service.add_task("Bo", _task("Bo's"))

    assert [t["title"] for t in task_service.list_tasks("Ann")] == ["Mine"]
    assert [t["title"] for t in task_service.list_tasks(FAMILY_STORE)] == ["Ours"]
    assert task_service.get_task("Ann", shared["id"]) is None  # not in Ann's private list
    assert task_service.get_task(FAMILY_STORE, shared["id"])["title"] == "Ours"
    assert TASKS.rows.row(shared["id"])["owner"] == "Ann"  # a family record knows whose it is
    assert TASKS.rows.row(mine["id"])["scope"] == "private"
    assert TASKS.owners() == ["Ann", "Bo", FAMILY_STORE]


def test_visible_is_my_private_records_plus_the_familys(brain):
    task_service.add_task("Ann", _task("Ann private"))
    task_service.add_task("Bo", _task("Bo private"))
    task_service.add_task(FAMILY_STORE, _task("Family one", created_by="Bo"))

    seen = TASKS.rows.visible("Ann")
    assert {(t["title"], t["scope"], t["owner"]) for t in seen} == {
        ("Ann private", "private", "Ann"),
        ("Family one", "family", "Bo"),
    }


def test_sharing_is_one_change_and_can_be_undone(brain):
    task = task_service.add_task("Ann", _task("Mow the lawn"))

    assert TASKS.rows.set_scope(task["id"], "family") is True
    assert task_service.list_tasks("Ann") == []
    assert [t["id"] for t in task_service.list_tasks(FAMILY_STORE)] == [task["id"]]
    assert TASKS.rows.row(task["id"])["owner"] == "Ann"
    assert TASKS.rows.set_scope(task["id"], "family") is False  # already family

    assert TASKS.rows.set_scope(task["id"], "private") is True
    assert [t["id"] for t in task_service.list_tasks("Ann")] == [task["id"]]
    with pytest.raises(ValueError):
        TASKS.rows.set_scope(task["id"], "everyone")


def test_updates_through_the_family_list_keep_scope_and_owner(brain):
    shared = task_service.add_task(FAMILY_STORE, _task("Dishes", created_by="Ann"))
    task_service.update_task(FAMILY_STORE, shared["id"], {"status": "done", "completed_by": "Bo"})
    row = TASKS.rows.row(shared["id"])
    assert (row["scope"], row["owner"], row["data"]["status"]) == ("family", "Ann", "done")


def test_deleting_an_account_keeps_what_it_shared(brain):
    ann = auth_service.create_user("ann@example.com", "password1", "Ann")
    private = task_service.add_task("Ann", _task("Private"))
    shared = task_service.add_task(FAMILY_STORE, _task("Shared", created_by="Ann"))
    event = events_service.add_event("Ann", {"title": "Dentist", "start_date": "2026-12-01"})

    auth_service.delete_user(ann["id"])

    assert TASKS.rows.row(private["id"]) is None
    assert events_service.get_event("Ann", event["id"]) is None
    assert TASKS.rows.row(shared["id"])["data"]["title"] == "Shared"


def test_ids_are_unique_across_everyone(brain):
    TASKS.write("Ann", {"tasks": [{"id": "same", "title": "Ann's"}]})
    with pytest.raises(Exception):
        TASKS.write("Bo", {"tasks": [{"id": "same", "title": "Bo's"}]})
    assert [t["title"] for t in TASKS.items("Ann")] == ["Ann's"]
    assert TASKS.items("Bo") == []
