"""Calendar module — personal tasks and events with calendar module guard."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from routers._event_models import EventCreate, EventUpdate
from routers.auth import require_module
from services import events_service, family_scope
from services.rate_limiter import rate_limit
from services.store.events import EVENTS
from services.store.tasks import TASKS

_require_calendar = require_module("calendar")
_write_limit = rate_limit(30, 60)

router = APIRouter()


def _validate_event_id(event_id: str) -> str:
    try:
        UUID(event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID format")
    return event_id


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


@router.get("/tasks")
def calendar_tasks(
    scope: family_scope.ListScope = "mine",
    current_user: dict = Depends(_require_calendar),
):
    """Tasks for calendar display (same `scope` choice as GET /tasks)."""
    return family_scope.listing(TASKS.rows, current_user, scope)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


@router.get("/events")
def list_events(
    scope: family_scope.ListScope = "mine",
    current_user: dict = Depends(_require_calendar),
):
    """Events this person can see, each with `scope` and `owner`: `mine`
    (default) their private ones, `family` the family's, `all` both."""
    return family_scope.listing(EVENTS.rows, current_user, scope)


@router.post("/events", status_code=201)
def add_event(
    req: EventCreate,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    family_scope.require_can_add(current_user, req.scope)
    payload = req.model_dump(exclude={"scope"})
    if req.scope == "family":
        payload["created_by"] = current_user["name"]
    event = events_service.add_event(family_scope.store_for(current_user, req.scope), payload)
    return family_scope.described(EVENTS.rows, event)


def _find(event_id: str, current_user: dict) -> dict:
    row = family_scope.find(EVENTS.rows, current_user, event_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return row


@router.get("/events/{event_id}")
def get_event(event_id: str, current_user: dict = Depends(_require_calendar)):
    _validate_event_id(event_id)
    row = _find(event_id, current_user)
    return {**row["data"], "scope": row["scope"], "owner": row["owner"]}


@router.patch("/events/{event_id}")
def update_event(
    event_id: str,
    req: EventUpdate,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    _validate_event_id(event_id)
    row = _find(event_id, current_user)
    family_scope.require_can_edit(current_user, row)
    updates = req.model_dump(exclude_unset=True)
    new_scope = updates.pop("scope", None)
    if updates and not events_service.update_event(row["store"], event_id, updates):
        raise HTTPException(status_code=404, detail="Event not found")
    if new_scope:
        family_scope.change_scope(EVENTS.rows, current_user, row, new_scope)
    return family_scope.described(EVENTS.rows, row["data"])


@router.delete("/events/{event_id}", status_code=204)
def delete_event(
    event_id: str,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    _validate_event_id(event_id)
    row = _find(event_id, current_user)
    family_scope.require_can_edit(current_user, row)
    if not events_service.delete_event(row["store"], event_id, deleted_by=current_user["name"]):
        raise HTTPException(status_code=404, detail="Event not found")
