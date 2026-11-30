from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from routers._task_models import TaskCreateBase, TaskUpdateBase
from routers.auth import get_current_user, require_module
from services import family_scope, priority_service, task_service
from services.store.tasks import TASKS

_require_tasks = require_module("tasks")

router = APIRouter()


class TaskCreate(TaskCreateBase):
    pass


class TaskUpdate(TaskUpdateBase):
    pass


@router.get("")
def list_tasks(
    scope: family_scope.ListScope = "mine",
    current_user: dict = Depends(_require_tasks),
):
    """Tasks this person can see, each with its `scope` ("private" / "family")
    and `owner`. `scope=mine` (default) is their private list, `family` the
    family's, `all` both."""
    return family_scope.listing(TASKS.rows, current_user, scope)


@router.get("/top3")
def top3(current_user: dict = Depends(_require_tasks)):
    return priority_service.get_top3(current_user["name"])


@router.get("/scored")
def all_scored(current_user: dict = Depends(_require_tasks)):
    return priority_service.get_all_scored(current_user["name"])


@router.get("/assigned")
def assigned_tasks(current_user: dict = Depends(_require_tasks)):
    """Return pool tasks assigned to the current user.

    Household pool tasks assigned to this user.
    """
    user_name = current_user["name"]
    pool, source = "_household", "household"

    all_tasks = TASKS.read(pool).get("tasks", [])
    assigned = [
        {**t, "_source": source}
        for t in all_tasks
        if t.get("assigned_to") == user_name and t.get("status") == "pending"
    ]
    return assigned


@router.get("/history")
def history(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(_require_tasks),
):
    return task_service.list_history(current_user["name"], limit=limit, offset=offset)


@router.post("")
def add_task(req: TaskCreate, current_user: dict = Depends(_require_tasks)):
    family_scope.require_can_add(current_user, req.scope)
    payload = req.model_dump(exclude={"scope"})
    if req.scope == "family":
        payload["created_by"] = current_user["name"]
    task = task_service.add_task(family_scope.store_for(current_user, req.scope), payload)
    return family_scope.described(TASKS.rows, task)


def _validate_task_id(task_id: str) -> str:
    try:
        UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid task ID format")
    return task_id


def _find(task_id: str, current_user: dict) -> dict:
    row = family_scope.find(TASKS.rows, current_user, task_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return row


@router.patch("/{task_id}")
def update_task(task_id: str, req: TaskUpdate, current_user: dict = Depends(_require_tasks)):
    _validate_task_id(task_id)
    row = _find(task_id, current_user)
    updates = req.model_dump(exclude_unset=True)
    new_scope = updates.pop("scope", None)

    if not family_scope.can_edit(current_user, row):
        # Someone a family task is assigned to may tick it off, nothing more.
        only_status = set(updates) <= {"status"} and new_scope is None
        if not (only_status and family_scope.can_complete(current_user, row)):
            raise HTTPException(status_code=403, detail="You don't have permission to change this.")

    if updates:
        if row["scope"] == "family" and updates.get("status") in ("done", "skipped"):
            updates["completed_by"] = current_user["name"]
        result = task_service.update_task(row["store"], task_id, updates)
        if not result:
            raise HTTPException(status_code=404, detail="Task not found")
    if new_scope:
        family_scope.change_scope(TASKS.rows, current_user, row, new_scope)
    return family_scope.described(TASKS.rows, row["data"])


def _delete_one(task_id: str, current_user: dict) -> str | None:
    """Delete one task this person may delete. Returns an error text, or None."""
    row = family_scope.find(TASKS.rows, current_user, task_id)
    if row is None:
        return "Task not found"
    if not family_scope.can_edit(current_user, row):
        return "You don't have permission to change this."
    if not task_service.delete_task(row["store"], task_id, deleted_by=current_user["name"]):
        return "Task not found"
    return None


@router.delete("/{task_id}")
def delete_task(task_id: str, current_user: dict = Depends(_require_tasks)):
    _validate_task_id(task_id)
    error = _delete_one(task_id, current_user)
    if error == "Task not found":
        raise HTTPException(status_code=404, detail=error)
    if error:
        raise HTTPException(status_code=403, detail=error)
    return {"ok": True}


class BulkDeleteRequest(BaseModel):
    ids: list[str]


@router.post("/bulk-delete")
def bulk_delete_tasks(req: BulkDeleteRequest, current_user: dict = Depends(_require_tasks)):
    """Bulk delete goes through the same soft-delete and the same permission
    check as deleting one task (private or family)."""
    deleted: list[str] = []
    failed: list[dict] = []
    for task_id in req.ids:
        try:
            UUID(task_id)
        except ValueError:
            failed.append({"id": task_id, "error": "Invalid task ID format"})
            continue
        error = _delete_one(task_id, current_user)
        if error:
            failed.append({"id": task_id, "error": error})
        else:
            deleted.append(task_id)
    return {"deleted": deleted, "failed": failed}
