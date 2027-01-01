"""Calendar module — personal tasks and events with calendar module guard."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from module_packages.calendar.backend import busy, time_blocks
from routers._event_models import EventCreate, EventUpdate
from routers.auth import require_module
from services import auth_service, events_service, family_scope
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

BlockKind = Literal["available", "focus", "family", "work", "house"]
_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"
_DATE = r"^\d{4}-\d{2}-\d{2}$"


class BlockCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=80)
    kind: BlockKind = "available"
    # An end earlier than the start runs past midnight into the next day.
    start_time: str = Field(..., pattern=_TIME)
    end_time: str = Field(..., pattern=_TIME)
    weekdays: list[int] = Field(..., min_length=1, max_length=7)  # 0 = Monday
    starts_on: str | None = Field(None, pattern=_DATE)
    ends_on: str | None = Field(None, pattern=_DATE)
    scope: family_scope.Scope = "private"
    # A Parent may put a block on someone else's calendar (then it is Family).
    person: str | None = Field(None, min_length=1, max_length=60)


class BlockUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=80)
    kind: BlockKind | None = None
    start_time: str | None = Field(None, pattern=_TIME)
    end_time: str | None = Field(None, pattern=_TIME)
    weekdays: list[int] | None = Field(None, min_length=1, max_length=7)
    starts_on: str | None = Field(None, pattern=_DATE)
    ends_on: str | None = Field(None, pattern=_DATE)
    scope: family_scope.Scope | None = None


class BlockException(BaseModel):
    """One day's change: `windows` replace the usual hours that day; an
    empty list = off that day."""

    date: str = Field(..., pattern=_DATE)
    windows: list[list[str]] = Field(default_factory=list, max_length=6)
    note: str | None = Field(None, max_length=200)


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
    person = (req.person or current_user["name"]).strip()
    scope = req.scope
    if person != current_user["name"]:
        if not family_scope.is_parent(current_user):
            raise HTTPException(
                status_code=403, detail="Only a Parent can add a block to someone else's calendar."
            )
        if auth_service.get_user_by_name(person) is None:
            raise HTTPException(status_code=400, detail=f"No one in the family is called {person}.")
        scope = "family"  # so both the person and the Parent see it
    family_scope.require_can_add(current_user, scope)
    try:
        block = time_blocks.add_block(
            family_scope.store_for(current_user, scope),
            req.model_dump(exclude={"scope", "person"}),
            created_by=current_user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if person != current_user["name"]:
        TIME_BLOCKS.rows.set_owner(block["id"], person)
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


@router.put("/blocks/{block_id}/exceptions")
def set_block_exception(
    block_id: str,
    req: BlockException,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    """Add or replace one day's change on a block (other hours, or off)."""
    row = _find_block(block_id, current_user)
    family_scope.require_can_edit(current_user, row)
    try:
        block = time_blocks.set_exception(row["store"], block_id, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if block is None:
        raise HTTPException(status_code=404, detail="Time block not found")
    return family_scope.described(TIME_BLOCKS.rows, block)


@router.delete("/blocks/{block_id}/exceptions/{day}")
def remove_block_exception(
    block_id: str,
    day: str,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    """Drop one day's change: that day goes back to the usual hours."""
    row = _find_block(block_id, current_user)
    family_scope.require_can_edit(current_user, row)
    try:
        block = time_blocks.remove_exception(row["store"], block_id, day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if block is None:
        raise HTTPException(status_code=404, detail="Time block not found")
    return family_scope.described(TIME_BLOCKS.rows, block)


# ---------------------------------------------------------------------------
# Busy: another grown-up's filled private time, start and end only
# ---------------------------------------------------------------------------


class BusySharing(BaseModel):
    on: bool


@router.get("/busy")
def list_busy(
    start_date: str = Query(..., pattern=_DATE),
    end_date: str = Query(..., pattern=_DATE),
    current_user: dict = Depends(_require_calendar),
):
    """Other people's Busy stretches (see busy.py). Empty for Guests and Kids."""
    try:
        entries = busy.busy_for(
            current_user["name"], date.fromisoformat(start_date), date.fromisoformat(end_date)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"busy": entries}


@router.get("/busy/sharing")
def get_busy_sharing(current_user: dict = Depends(_require_calendar)):
    """Your own choice only: there is no way to read or set another person's."""
    return {"on": busy.is_sharing(current_user["name"])}


@router.put("/busy/sharing")
def set_busy_sharing(
    req: BusySharing,
    current_user: dict = Depends(_require_calendar),
    _rl: None = Depends(_write_limit),
):
    if not family_scope.is_parent(current_user):
        raise HTTPException(status_code=403, detail="Only a Parent can share Busy time.")
    busy.set_sharing(current_user, req.on)
    return {"on": req.on}
