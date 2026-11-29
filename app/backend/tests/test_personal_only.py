"""LogCoreOS is a home and family app: the Business workspace and the shared
team pool were removed (2026-11-15, docs/FAMILY-CONVERSION-PLAN.md).

Old `Business/` folders and the `_team` pool stay on disk, untouched and
unread. These tests pin that down at the choke points every request and
service path goes through, so nothing can quietly start reading or writing
that data again.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from starlette.requests import Request

from routers.auth import get_current_user
from services import auth_service, contacts_service, task_service
from services.file_service import read_json, user_path, write_json

PW = "password123"


@pytest.fixture()
def alice(brain):
    user = auth_service.create_user("alice@example.com", PW, "Alice", role="admin")
    return auth_service.get_user_by_id(user["id"])


def test_user_path_never_points_into_a_business_folder(brain):
    assert "Business" not in user_path("Alice").parts
    assert user_path("Alice").name == "Alice"


def test_a_user_who_had_business_just_gets_the_normal_flat_session(alice):
    """Old user records may still carry a `workspaces` list and a per-workspace
    `disabled_modules` dict — neither changes how a request resolves."""
    from services import mod_store_service

    mod_store_service.mark_installed("finance", by="test")
    auth_service.update_user(
        alice["id"],
        {
            "workspaces": ["personal", "business"],
            "disabled_modules": {"personal": ["journal"], "business": ["finance"]},
        },
    )
    token = auth_service.create_token(auth_service.get_user_by_id(alice["id"]))
    request = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
    request._cookies = {"lc_token": token}
    user = get_current_user(request, None)
    assert "journal" in user["disabled_modules"]
    assert "finance" not in user["disabled_modules"]


def test_old_business_tasks_are_never_read_or_written(alice):
    old = user_path("Alice") / "Business" / "Tasks" / "tasks.json"
    old.parent.mkdir(parents=True)
    write_json(old, {"tasks": [{"id": "old1", "title": "Old business task"}]})
    before = old.read_text()

    assert task_service.list_tasks("Alice") == []
    task_service.add_task("Alice", {"title": "New task", "category": "Home", "priority": "medium"})

    assert [t["title"] for t in task_service.list_tasks("Alice")] == ["New task"]
    assert old.read_text() == before  # byte-identical: never touched


def test_old_business_contacts_and_the_team_pool_are_invisible(alice):
    old_contacts = user_path("Alice") / "Business" / "Contacts" / "contacts.json"
    old_contacts.parent.mkdir(parents=True)
    write_json(old_contacts, {"contacts": [{"id": "c1", "name": "Old client", "type": "person"}]})
    team = user_path("_team") / "Business" / "Contacts" / "contacts.json"
    team.parent.mkdir(parents=True)
    write_json(team, {"contacts": [{"id": "c2", "name": "Team lead", "type": "person"}]})
    before = (old_contacts.read_text(), team.read_text())

    assert contacts_service.list_contacts("Alice") == []
    visible = contacts_service.list_visible_contacts("Alice", "admin", True)
    assert "Old client" not in {c["name"] for c in visible}
    assert "Team lead" not in {c["name"] for c in visible}
    assert (old_contacts.read_text(), team.read_text()) == before
    assert read_json(old_contacts)["contacts"][0]["name"] == "Old client"


def test_the_team_pool_is_not_a_pool_any_more(brain):
    assert contacts_service.is_pool("_household") is True
    assert contacts_service.is_pool("_team") is False
    assert not hasattr(contacts_service, "POOL_TEAM")
