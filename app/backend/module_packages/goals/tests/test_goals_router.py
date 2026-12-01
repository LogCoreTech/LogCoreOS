"""Router-level tests for module_packages/goals/backend/router.py — Mine and
Family goals, finding a goal by its own row, the family rules, and moving a
goal tree between Mine and Family. Endpoint functions called directly with a
pre-resolved user dict matching this suite's
established convention (see test_contacts_router.py/test_assets_router.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import HTTPException

from module_packages.goals.backend.router import (
    GoalCreate,
    GoalUpdate,
    MetricLog,
    create_goal,
    delete_goal,
    get_goal,
    list_goals,
    list_metric_providers,
    log_metric_value,
    update_goal,
)


@pytest.fixture()
def users(brain):
    from services import auth_service, mod_store_service

    mod_store_service.mark_installed("goals", by="test-fixture")
    mod_store_service.mark_installed("household", by="test-fixture")
    admin = auth_service.create_user("alice@example.com", "password123", "Alice", role="admin")
    bob = auth_service.create_user("bob@example.com", "password123", "Bob")
    yield {"alice": admin, "bob": bob}


def test_create_and_list_personal_goal(users):
    created = create_goal(GoalCreate(title="Read 20 books"), users["bob"])
    assert created["title"] == "Read 20 books"

    listed = list_goals(users["bob"])
    assert any(g["id"] == created["id"] for g in listed)
    # Not visible to Alice, who didn't create it and it isn't pool
    assert not any(g["id"] == created["id"] for g in list_goals(users["alice"]))


def test_get_goal_returns_detail_with_progress(users):
    created = create_goal(GoalCreate(title="Detail check"), users["bob"])
    detail = get_goal(created["id"], False, users["bob"])
    assert detail["goal"]["id"] == created["id"]
    assert detail["progress"]["pct"] == 0
    assert detail["subgoals"] == []
    assert detail["linked_tasks"] == []


def test_get_goal_404_when_missing(users):
    with pytest.raises(HTTPException) as exc:
        get_goal("11111111-1111-1111-1111-111111111111", False, users["bob"])
    assert exc.value.status_code == 404


def test_update_goal(users):
    created = create_goal(GoalCreate(title="Old"), users["bob"])
    result = update_goal(created["id"], GoalUpdate(title="New"), users["bob"])
    assert result["title"] == "New"


def test_delete_goal_default_choice(users):
    created = create_goal(GoalCreate(title="Temp"), users["bob"])
    result = delete_goal(created["id"], False, False, False, users["bob"])
    assert result["ok"] is True
    assert not any(g["id"] == created["id"] for g in list_goals(users["bob"]))


def test_metric_log_on_manual_goal(users):
    created = create_goal(
        GoalCreate(title="Weight", metric={"provider": "manual", "config": {"target_value": 150}}),
        users["bob"],
    )
    result = log_metric_value(created["id"], MetricLog(value=160, date="2026-01-01"), users["bob"])
    assert result["metric"]["history"][-1]["value"] == 160


def test_list_carries_each_goals_on_pace_check(users):
    paced = create_goal(
        GoalCreate(
            title="Save up",
            due_date="2099-12-31",
            metric={"provider": "manual", "config": {"target_value": 3000}},
        ),
        users["bob"],
    )
    plain = create_goal(GoalCreate(title="No target"), users["bob"])
    by_id = {g["id"]: g for g in list_goals(users["bob"])}
    # created today, due far away: nothing is expected yet, so it is on pace
    assert by_id[paced["id"]]["on_pace"] == "on_pace"
    assert by_id[plain["id"]]["on_pace"] is None
    # the list and the goal's own page agree
    assert get_goal(paced["id"], False, users["bob"])["on_pace"] == "on_pace"


def test_list_metric_providers_includes_manual(users):
    providers = list_metric_providers(users["bob"])
    keys = [p["key"] for p in providers]
    assert "manual" in keys


# ---------------------------------------------------------------------------
# Family goals — the family rules, and Mine / Family moves
# ---------------------------------------------------------------------------


def test_family_goal_rules(users):
    """Family-side goals follow the family rules (services/family_scope.py):
    a Guest can't add one; the person who added it or a Parent can change it;
    a Kid can't change a Parent's."""
    guest = {**users["bob"], "feature_role": "guest"}
    kid = {**users["bob"], "feature_role": "kid"}

    with pytest.raises(HTTPException) as exc:
        create_goal(GoalCreate(title="Guest goal", pool=True), guest)
    assert exc.value.status_code == 403

    parents = create_goal(GoalCreate(title="Save for a trip", pool=True), users["alice"])
    with pytest.raises(HTTPException) as exc:
        update_goal(parents["id"], GoalUpdate(title="Kid edit", pool=True), kid)
    assert exc.value.status_code == 403

    kids = create_goal(GoalCreate(title="Read 10 books", pool=True), kid)
    assert update_goal(kids["id"], GoalUpdate(title="Read 12 books", pool=True), kid)["title"] == (
        "Read 12 books"
    )
    # A Parent may change the kid's family goal.
    assert update_goal(kids["id"], GoalUpdate(category="Growth", pool=True), users["alice"])

    listed = {g["title"]: g for g in list_goals(guest)}
    assert listed["Save for a trip"]["scope"] == "family"
    assert listed["Save for a trip"]["owner"] == users["alice"]["name"]


def test_admin_can_always_create_pool_goal(users):
    created = create_goal(GoalCreate(title="Family goal", pool=True), users["alice"])
    assert created["title"] == "Family goal"

    # Visible to both alice and bob via the merged personal+pool list
    bob_list = list_goals(users["bob"])
    assert any(g["id"] == created["id"] and g["_owner"] == "_household" for g in bob_list)


def test_a_parent_who_is_not_an_admin_can_add_a_family_goal(users):
    """The old per-person "can manage the pool" grant is gone for goals: the
    family role decides, and Bob's (Parent, not admin) is enough."""
    created = create_goal(GoalCreate(title="Granted", pool=True), users["bob"])
    assert created["title"] == "Granted"


def test_scope_on_create_and_routes_find_the_goal_without_pool(users):
    created = create_goal(GoalCreate(title="Camping trip", scope="family"), users["bob"])
    # No pool flag needed on later calls: the goal is found by its id.
    assert get_goal(created["id"], current_user=users["alice"])["goal"]["title"] == "Camping trip"
    updated = update_goal(created["id"], GoalUpdate(notes="Tent"), users["bob"])
    assert updated["scope"] == "family" and updated["notes"] == "Tent"
    mine = create_goal(GoalCreate(title="Private"), users["bob"])
    with pytest.raises(HTTPException) as exc:
        get_goal(mine["id"], current_user=users["alice"])
    assert exc.value.status_code == 404


def test_moving_a_goal_takes_its_sub_goals_and_tasks_along(users):
    from services import task_service
    from services.store.goals import GOALS
    from services.store.tasks import TASKS

    bob = users["bob"]
    top = create_goal(GoalCreate(title="Get fit"), bob)
    sub = create_goal(GoalCreate(title="Run 5k", parent_id=top["id"]), bob)
    task = task_service.add_task(bob["name"], {"title": "Morning run", "goal_id": sub["id"]})

    with pytest.raises(HTTPException) as exc:
        update_goal(sub["id"], GoalUpdate(scope="family"), bob)
    assert exc.value.status_code == 400  # only the top goal moves

    moved = update_goal(top["id"], GoalUpdate(scope="family"), bob)
    assert moved["scope"] == "family"
    assert GOALS.rows.row(sub["id"])["scope"] == "family"
    assert TASKS.rows.row(task["id"])["scope"] == "family"
    detail = get_goal(top["id"], current_user=users["alice"])
    assert [g["id"] for g in detail["subgoals"]] == [sub["id"]]

    # Alice (a Parent) may edit it but not take Bob's goal private.
    with pytest.raises(HTTPException) as exc:
        update_goal(top["id"], GoalUpdate(scope="private"), users["alice"])
    assert exc.value.status_code == 403

    update_goal(top["id"], GoalUpdate(scope="private"), bob)
    for item_id in (top["id"], sub["id"]):
        assert GOALS.rows.row(item_id) | {"data": None} == {
            "owner": "Bob",
            "scope": "private",
            "data": None,
        }
    assert TASKS.rows.row(task["id"])["scope"] == "private"
