"""Goals: hierarchy CRUD + progress + metric picker. Serves BOTH personal and
household pool goals from this one router (the same "a single owning
module serves personal + pool" shape Finance/Contacts/Assets/Notes already
use — not the older per-pool-router shape Tasks/Calendar predate that split
by), so pool-goal availability correctly ties to Goals' OWN install state
rather than needing Household to import a sibling module's service.

Every non-list endpoint takes an explicit `pool: bool` (default False)
rather than trying to infer "which store does this id belong to" —
mirrors the existing precedent on POST /notes/file's own `pool: true` flag.
Reads require only require_module("goals"); family-side WRITES follow the
family rules in services/family_scope.py (2026-11-30): anyone but a Guest
adds, the person who added a goal or a Parent changes it.

Mine or Family (2026-11-30): a new goal takes `scope` ("private" / "family")
like tasks; the older `pool: true` still means family. Every other route finds
the goal by its own row, so `pool` there is accepted and ignored. Changing a
goal's `scope` moves a top-level goal with all its sub-goals and the tasks
linked to any of them, so a goal tree never ends up split across the two."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from module_packages.goals.backend import service as goals_service
from routers.auth import require_module
from services import family_scope
from services.rate_limiter import rate_limit
from services.store.goals import GOALS
from services.store.scoped import scope_of_store

_require_goals = require_module("goals")
_write_limit = rate_limit(30, 60)

router = APIRouter()


def _find(current_user: dict, goal_id: str) -> dict:
    """The goal's row ({"owner", "scope", "data", "store"}) if this person can
    see it; a private goal of someone else's is a 404."""
    row = family_scope.find(GOALS.rows, current_user, goal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return row


def _require_write(current_user: dict, row: dict) -> None:
    """A family goal is changed by the person who added it or by a Parent."""
    if row["scope"] == "family":
        family_scope.require_can_edit(current_user, row)


def _move_goal(current_user: dict, row: dict, new_scope: str) -> None:
    """Move a top-level goal, its sub-goals and their linked tasks between Mine
    and Family in one transaction. Taking them private makes the mover their
    owner (only the person who added the top goal may do that)."""
    from services import db
    from services.store.tasks import TASKS

    goal = row["data"]
    if new_scope == row["scope"]:
        return
    if goal.get("parent_id"):
        raise HTTPException(
            status_code=400,
            detail="Move the top goal instead; its sub-goals and tasks move with it.",
        )
    old_store = row["store"]
    goal_ids = goals_service.collect_subtree_ids(goals_service.list_goals(old_store), goal["id"])
    task_ids = [
        t["id"] for t in TASKS.items(old_store) if t.get("goal_id") in goal_ids and t.get("id")
    ]
    with db.transaction():
        family_scope.change_scope(GOALS.rows, current_user, row, new_scope)
        for goal_id in sorted(goal_ids - {goal["id"]}):
            GOALS.rows.set_scope(goal_id, new_scope)
        for task_id in task_ids:
            TASKS.rows.set_scope(task_id, new_scope)
        if new_scope == "private":
            for item_id in goal_ids:
                GOALS.rows.set_owner(item_id, current_user["name"])
            for task_id in task_ids:
                TASKS.rows.set_owner(task_id, current_user["name"])


def _validate_id(goal_id: str) -> str:
    try:
        UUID(goal_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid goal ID format")
    return goal_id


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    notes: str | None = Field(None, max_length=5000)
    category: str = Field("", max_length=50)
    parent_id: str | None = None
    due_date: str | None = None
    metric: dict | None = None
    tags: list[str] | None = None
    scope: Literal["private", "family"] | None = None
    pool: bool = False  # older form of scope="family"


class GoalUpdate(BaseModel):
    title: str | None = Field(None, max_length=255)
    notes: str | None = Field(None, max_length=5000)
    category: str | None = Field(None, max_length=50)
    parent_id: str | None = None
    due_date: str | None = None
    status: Literal["pending", "done"] | None = None
    metric: dict | None = None
    tags: list[str] | None = None
    scope: Literal["private", "family"] | None = None
    pool: bool = False  # ignored: the goal is found by its id


class MetricLog(BaseModel):
    value: float
    date: str | None = None
    pool: bool = False  # ignored: the goal is found by its id


def _annotate_with_progress(goals: list[dict], store_user: str, owner_label: str) -> list[dict]:
    """Each goal with its progress and on-pace check, the older `_owner` list
    label, and (like tasks and events) its `scope` and the `owner` who added it."""
    user = {"name": store_user}
    scope = scope_of_store(store_user)
    out = []
    for g in goals:
        progress = goals_service.compute_progress(store_user, g, user, goals)
        out.append(
            {
                **g,
                "_owner": owner_label,
                "scope": scope,
                "owner": store_user if scope == "private" else (g.get("created_by") or ""),
                "progress": progress,
                # "on_pace" / "behind_pace" / None, the same check the goal's
                # own page shows; the list's "4 / 5 on pace" summary counts it.
                "on_pace": goals_service.on_pace(g, progress),
            }
        )
    return out


@router.get("")
def list_goals(current_user: dict = Depends(_require_goals)):
    """The caller's own goals, then the family's (everyone sees family goals,
    like family tasks)."""
    own = _annotate_with_progress(
        goals_service.list_goals(current_user["name"]),
        current_user["name"],
        current_user["name"],
    )
    family = family_scope.FAMILY_STORE
    return own + _annotate_with_progress(goals_service.list_goals(family), family, family)


@router.get("/metric-providers")
def list_metric_providers(current_user: dict = Depends(_require_goals)):
    """Every metric source currently available to configure on a goal — the
    built-in "manual" entry plus whatever module_registry.metric_providers()
    discovers from active modules. config_schema drives the frontend picker
    the same way blockRegistry.js's CONFIG_FIELD_SCHEMAS already does."""
    from module_registry import metric_providers

    providers = [
        {
            "key": "manual",
            "label": "Manual number entry",
            "config_schema": [
                {
                    "key": "direction",
                    "label": "Direction",
                    "kind": "select",
                    "options": [
                        {
                            "value": "increase",
                            "label": "Increase to target (e.g. pages read, savings)",
                        },
                        {"value": "decrease", "label": "Decrease to target (e.g. weight, debt)"},
                    ],
                },
                {
                    "key": "start_value",
                    "label": 'Starting value (required for "decrease")',
                    "kind": "number",
                    "optional": True,
                },
                {"key": "target_value", "label": "Target value", "kind": "number"},
            ],
        }
    ]
    for key, spec in metric_providers().items():
        providers.append({"key": key, "label": spec.label, "config_schema": spec.config_schema})
    return providers


@router.post("", status_code=201)
def create_goal(
    req: GoalCreate,
    current_user: dict = Depends(_require_goals),
    _rl: None = Depends(_write_limit),
):
    scope = req.scope or ("family" if req.pool else "private")
    family_scope.require_can_add(current_user, scope)
    store_user = family_scope.store_for(current_user, scope)
    payload = req.model_dump(exclude={"pool", "scope"})
    payload["created_by"] = current_user["name"]
    try:
        return goals_service.create_goal(store_user, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{goal_id}")
def get_goal(goal_id: str, pool: bool = False, current_user: dict = Depends(_require_goals)):
    _validate_id(goal_id)
    store_user = _find(current_user, goal_id)["store"]
    goal = goals_service.get_goal(store_user, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    progress = goals_service.compute_progress(store_user, goal, current_user)
    linked_tasks = goals_service.get_linked_tasks(store_user, goal_id)
    for t in linked_tasks:
        if t.get("type") == "recurring":
            t["recurring_rate"] = round(goals_service.recurring_completion_rate(t))
    return {
        "goal": goal,
        "subgoals": goals_service.get_subgoals(store_user, goal_id),
        "linked_tasks": linked_tasks,
        "progress": progress,
        "on_pace": goals_service.on_pace(goal, progress),
    }


@router.patch("/{goal_id}")
def update_goal(
    goal_id: str,
    req: GoalUpdate,
    current_user: dict = Depends(_require_goals),
    _rl: None = Depends(_write_limit),
):
    _validate_id(goal_id)
    row = _find(current_user, goal_id)
    _require_write(current_user, row)
    updates = req.model_dump(exclude_unset=True, exclude={"pool", "scope"})
    result = row["data"]
    if updates:
        try:
            result = goals_service.update_goal(row["store"], goal_id, updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if result is None:
            raise HTTPException(status_code=404, detail="Goal not found")
    if req.scope:
        _move_goal(current_user, {**row, "data": result}, req.scope)
    return family_scope.described(GOALS.rows, result)


@router.delete("/{goal_id}")
def delete_goal(
    goal_id: str,
    pool: bool = False,  # ignored: the goal is found by its id
    cascade: bool = False,
    delete_linked_tasks: bool = False,
    current_user: dict = Depends(_require_goals),
    _rl: None = Depends(_write_limit),
):
    """Query params, not a request body — DELETE-with-body is awkward on the
    frontend (the shared lib/api.js `del()` helper doesn't pass one), and
    these three flags are simple enough booleans that query params are the
    more idiomatic REST shape anyway."""
    _validate_id(goal_id)
    row = _find(current_user, goal_id)
    _require_write(current_user, row)
    store_user = row["store"]
    result = goals_service.delete_goal(
        store_user,
        goal_id,
        cascade=cascade,
        delete_linked_tasks=delete_linked_tasks,
        deleted_by=current_user["name"],
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"ok": True, **result}


@router.post("/{goal_id}/metric/log")
def log_metric_value(
    goal_id: str,
    req: MetricLog,
    current_user: dict = Depends(_require_goals),
    _rl: None = Depends(_write_limit),
):
    """Log a dated value for a manual-metric goal (weight, pages read, ...).
    On a family goal only the person who added it or a Parent logs values,
    like any other change to it."""
    _validate_id(goal_id)
    row = _find(current_user, goal_id)
    _require_write(current_user, row)
    store_user = row["store"]
    result = goals_service.log_manual_value(store_user, goal_id, req.value, req.date)
    if result is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return result
