"""Calendar module — personal tasks and events with calendar module guard."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from module_packages.calendar.backend import time_blocks
from routers._event_models import EventCreate, EventUpdate
from routers.auth import require_module
from services import events_service, family_scope
from services.rate_limiter import rate_limit
from services.store.events import EVENTS
from services.store.tasks import TASKS
from services.store.time_blocks import TIME_BLOCKS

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


# ---------------------------------------------------------------------------
# Time blocks (owner, 2026-12-12): repeating weekly stretches of a person's
# time, like Google / Apple Calendar's working hours and focus time.
# Mine or Family with the same rules as events. Rules: time_blocks.py.
# ---------------------------------------------------------------------------

BlockKind = Literal["available", "focus", "family"]
_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class BlockCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=80)
    kind: BlockKind = "available"
    start_time: str = Field(..., pattern=_TIME)
    end_time: str = Field(..., pattern=_TIME)
    weekdays: list[int] = Field(..., min_length=1, max_length=7)  # 0 = Monday
    scope: family_scope.Scope = "private"


class BlockUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=80)
    kind: BlockKind | None = None
    start_time: str | None = Field(None, pattern=_TIME)
    end_time: str | None = Field(None, pattern=_TIME)
    weekdays: list[int] | None = Field(None, min_length=1, max_length=7)
    scope: family_scope.Scope | None = None


def _find_block(block_id: str, current_user: dict) -> dict:
    try:
        UUID(block_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time block ID format")
    row = family_scope.find(TIME_BLOCKS.rows, current_user, block_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Time block not found")
    return row


@router.get("/blocks")
def list_blocks(
    scope: family_scope.ListScope = "mine",
    current_user: dict = Depends(_require_calendar),
):
    """Time blocks this person can see, each with `scope` and `owner` (the
    person whose time it is): `mine` (default), `family` or `all`."""
    return family_scope.listing(TIME_BLOCKS.rows, current_user, scope)


@router.post("/blocks", status_code=201)
def add_block(
    req: BlockCreate,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    family_scope.require_can_add(current_user, req.scope)
    try:
        block = time_blocks.add_block(
            family_scope.store_for(current_user, req.scope),
            req.model_dump(exclude={"scope"}),
            created_by=current_user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return family_scope.described(TIME_BLOCKS.rows, block)


@router.patch("/blocks/{block_id}")
def update_block(
    block_id: str,
    req: BlockUpdate,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    row = _find_block(block_id, current_user)
    family_scope.require_can_edit(current_user, row)
    updates = req.model_dump(exclude_unset=True)
    new_scope = updates.pop("scope", None)
    block = row["data"]
    if updates:
        try:
            block = time_blocks.update_block(row["store"], block_id, updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if block is None:
            raise HTTPException(status_code=404, detail="Time block not found")
    if new_scope:
        family_scope.change_scope(TIME_BLOCKS.rows, current_user, row, new_scope)
    return family_scope.described(TIME_BLOCKS.rows, block)


@router.delete("/blocks/{block_id}", status_code=204)
def delete_block(
    block_id: str,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    row = _find_block(block_id, current_user)
    family_scope.require_can_edit(current_user, row)
    if not time_blocks.delete_block(row["store"], block_id, deleted_by=current_user["name"]):
        raise HTTPException(status_code=404, detail="Time block not found")
