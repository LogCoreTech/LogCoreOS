"""The Family module: members list, search over family records, dashboard blocks."""

from module_packages.calendar.backend import router as calendar
from module_packages.family.backend import dashboard_block
from module_packages.family.backend.router import list_family_members
from module_packages.family.manifest import MODULE, _search_family_events, _search_family_tasks
from module_packages.tasks.backend import router as tasks
from routers._event_models import EventCreate
from services import auth_service, features_service

MOM = {"name": "Mom", "role": "admin", "feature_role": "member"}
GUEST = {"name": "Gran", "role": "member", "feature_role": "guest"}


def test_family_is_always_on_and_guests_do_not_get_it(brain):
    assert MODULE.uninstallable is True
    assert features_service.GUEST_ON == frozenset()  # deny by default (helper accounts)
    assert "family" in features_service.get_effective_disabled("guest", [], user_name="Gran")


def test_members_list_carries_family_roles(brain):
    auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})

    assert list_family_members(MOM) == [
        {"name": "Mom", "role": "member", "role_label": "Parent", "online": False},
        {"name": "Kid", "role": "kid", "role_label": "Kid", "online": False},
    ]
    assert list_family_members(GUEST) == []


def test_search_finds_family_records_not_private_ones(brain):
    tasks.add_task(tasks.TaskCreate(title="Private groceries", category="Home"), MOM)
    tasks.add_task(
        tasks.TaskCreate(title="Family groceries", category="Home", scope="family", tags=["food"]),
        MOM,
    )
    calendar.add_event(
        EventCreate(title="Grocery run", start_date="2026-12-01", scope="family"), MOM
    )

    found = _search_family_tasks("groceries", [], GUEST)
    assert [r["title"] for r in found] == ["Family groceries"]
    assert found[0]["tags"] == ["food"]
    events = _search_family_events("grocery", [], GUEST)
    assert [(r["title"], r["start_date"]) for r in events] == [("Grocery run", "2026-12-01")]


def test_family_tasks_block_shows_open_family_tasks(brain):
    tasks.add_task(tasks.TaskCreate(title="Mine", category="Home"), MOM)
    shared = tasks.add_task(tasks.TaskCreate(title="Ours", category="Home", scope="family"), MOM)
    done = tasks.add_task(tasks.TaskCreate(title="Finished", category="Home", scope="family"), MOM)
    tasks.update_task(done["id"], tasks.TaskUpdate(status="done"), MOM)

    result = dashboard_block.resolve_family_tasks(None)
    assert result.ok and [t["id"] for t in result.data["tasks"]] == [shared["id"]]
