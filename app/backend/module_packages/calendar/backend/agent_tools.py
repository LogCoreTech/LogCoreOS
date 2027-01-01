"""AI agent tools owned by the calendar module (2026-12-12).

Read tools (`list_time_blocks`, `list_events`) run in every chat mode and an
admin can grant them over MCP (Admin → MCP access → Calendar → read). The
write tools need write access there (and an approval in the in-app chat).
They let an outside AI acting as a person read and change that person's
calendar — e.g. to know the hours someone is available before it notifies
them, and to change one day's hours when they say "I'm off Friday".

Every write goes through the same route functions the screens use, so the
Mine / Family rules (services/family_scope.py) apply unchanged; a refused
change comes back as {"error": "plain words"}.
"""

from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from module_packages.calendar.backend import busy
from module_packages.calendar.backend import router as calendar
from module_packages.calendar.backend import time_blocks
from routers._event_models import EventCreate
from services import family_scope
from services.auth_service import get_user_timezone
from services.store.events import EVENTS
from services.store.time_blocks import TIME_BLOCKS

_KIND_COLOR = {"work": "blue", "house": "green", "family": "orange"}
_DAY_WORDS = {
    **{name.lower(): i for i, name in enumerate(time_blocks.WEEKDAY_NAMES)},
    **{name[:3].lower(): i for i, name in enumerate(time_blocks.WEEKDAY_NAMES)},
}

_RANGE = {
    "start_date": {"type": "string", "description": "First day, YYYY-MM-DD"},
    "end_date": {
        "type": "string",
        "description": "Last day, YYYY-MM-DD (included; at most 62 days in all)",
    },
}
_TIME = {"type": "string", "description": "HH:MM, 24-hour"}
_BLOCK_FIELDS = {
    "title": {"type": "string", "description": "Defaults to the kind's name"},
    "kind": {"type": "string", "enum": list(time_blocks.KINDS)},
    "start_time": _TIME,
    "end_time": {
        "type": "string",
        "description": "HH:MM, 24-hour; earlier than start_time = runs past midnight",
    },
    "weekdays": {
        "type": "array",
        "items": {"type": ["string", "integer"]},
        "description": 'Days it repeats on: names ("Monday", "Mon") or 0-6 (0 = Monday)',
    },
    "starts_on": {"type": "string", "description": "Optional first date, YYYY-MM-DD"},
    "ends_on": {"type": "string", "description": "Optional last date, YYYY-MM-DD"},
}
_WINDOWS = {
    "type": "array",
    "items": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2},
    "description": '[["HH:MM", "HH:MM"], ...]; [] = not available that day',
}

TOOL_SCHEMAS = [
    {
        "name": "list_time_blocks",
        "description": (
            "A person's repeating time blocks for a date range, day by day. A time block is "
            "a weekly stretch of their time set on the calendar: kind 'available' (hours they "
            "can be reached / notified), 'work', 'focus' (busy, don't interrupt), 'house' or "
            "'family'. Times are HH:MM in the person's own timezone (returned as `timezone`). "
            "One-day changes are already applied: such entries have `exception: true` (and a "
            "`note` if one was given); a day taken off simply has no entry for that block. A "
            "block that runs past midnight is listed on the day it starts with "
            "`ends_next_day: true`. Every day in the range is listed; an empty `blocks` list "
            "means nothing is set. Defaults: the person is you, the range is 7 days from "
            "start_date. Another person's blocks are visible only when they are shared with "
            "the family. If they chose to share it, a day may also have `busy`: their "
            "other filled time, as start and end only (what it is stays private)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **_RANGE,
                "person": {
                    "type": "string",
                    "description": "Account name of the person (default: you)",
                },
            },
            "required": ["start_date"],
        },
    },
    {
        "name": "list_events",
        "description": (
            "Calendar events you can see (your own and the family's) for a date range, one "
            "entry per day an event covers: {id, title, date, start_time, end_time, all_day, "
            "kind ('work' | 'house' | 'family' | null), scope, owner}. At most 62 days; "
            "default 7 days from start_date."
        ),
        "input_schema": {"type": "object", "properties": _RANGE, "required": ["start_date"]},
    },
    {
        "name": "add_event",
        "description": (
            "Add a calendar event for you. Without times it is an all-day event. kind sets "
            "its colour (work = blue, house = green, family = orange). scope 'family' shares "
            "it with the family (default: private, only you)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "start_time": _TIME,
                "end_time": _TIME,
                "kind": {"type": "string", "enum": ["work", "house", "family"]},
                "note": {"type": "string"},
                "scope": {"type": "string", "enum": ["private", "family"]},
            },
            "required": ["title", "date"],
        },
    },
    {
        "name": "create_time_block",
        "description": (
            "Add a repeating weekly time block to your calendar (or, for a Parent, to a "
            "family member's: give `person`; it is then shared with the family). scope "
            "'family' shares it (default: private)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **_BLOCK_FIELDS,
                "scope": {"type": "string", "enum": ["private", "family"]},
                "person": {"type": "string", "description": "Account name (default: you)"},
            },
            "required": ["kind", "start_time", "end_time", "weekdays"],
        },
    },
    {
        "name": "update_time_block",
        "description": "Change a time block by its id (only the fields you send).",
        "input_schema": {
            "type": "object",
            "properties": {
                "block_id": {"type": "string"},
                **_BLOCK_FIELDS,
                "scope": {"type": "string", "enum": ["private", "family"]},
            },
            "required": ["block_id"],
        },
    },
    {
        "name": "delete_time_block",
        "description": "Delete a time block by its id (it goes to Trash for 30 days).",
        "input_schema": {
            "type": "object",
            "properties": {"block_id": {"type": "string"}},
            "required": ["block_id"],
        },
    },
    {
        "name": "set_available_exception",
        "description": (
            "Change your Available hours for one date only: `windows` replace that day's "
            "Available hours (windows: [] = not available that day). The usual weekly hours "
            "stay as they are for every other day. Needs at least one Available time block."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "windows": _WINDOWS,
                "note": {"type": "string"},
            },
            "required": ["date", "windows"],
        },
    },
    {
        "name": "clear_available_exception",
        "description": "Undo set_available_exception for one date (back to the usual hours).",
        "input_schema": {
            "type": "object",
            "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["date"],
        },
    },
]

WRITE_TOOLS = [
    "add_event",
    "create_time_block",
    "update_time_block",
    "delete_time_block",
    "set_available_exception",
    "clear_available_exception",
]
READ_TOOLS = ["list_time_blocks", "list_events"]


def _range(inputs: dict) -> tuple[date, date]:
    start = date.fromisoformat(str(inputs.get("start_date") or ""))
    end_raw = inputs.get("end_date")
    end = date.fromisoformat(str(end_raw)) if end_raw else start + timedelta(days=6)
    if end < start:
        raise ValueError("end_date must not be before start_date")
    if (end - start).days + 1 > time_blocks.MAX_RANGE_DAYS:
        raise ValueError(f"Ask for at most {time_blocks.MAX_RANGE_DAYS} days at a time.")
    return start, end


def _weekdays(raw: Any) -> list[int]:
    if raw is None:
        return raw
    out = []
    for d in raw if isinstance(raw, list) else [raw]:
        if isinstance(d, int) and not isinstance(d, bool):
            out.append(d)
            continue
        key = str(d).strip().lower()
        if key.isdigit():
            out.append(int(key))
        elif key in _DAY_WORDS:
            out.append(_DAY_WORDS[key])
        else:
            raise ValueError(f"Unknown weekday {d!r}")
    return out


def _block_fields(inputs: dict) -> dict:
    fields = {k: inputs[k] for k in _BLOCK_FIELDS if inputs.get(k) is not None}
    if "weekdays" in fields:
        fields["weekdays"] = _weekdays(fields["weekdays"])
    return fields


def _error_text(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first.get("loc", ()))
        return f"{where}: {first.get('msg')}" if where else str(first.get("msg"))
    return str(exc)


def _list_time_blocks(inputs: dict, user: dict) -> dict:
    start, end = _range(inputs)
    person = str(inputs.get("person") or user["name"]).strip()
    blocks = [b for b in TIME_BLOCKS.rows.visible(user["name"]) if b.get("owner") == person]
    days = time_blocks.occurrences(blocks, start, end)
    if person != user["name"]:
        taken = busy.busy_for(user["name"], start, end, person=person)
        for day in days:
            entries = [
                {k: e[k] for k in ("start_time", "end_time", "ends_next_day")}
                for e in taken
                if e["date"] == day["date"]
            ]
            if entries:
                day["busy"] = entries
    return {
        "person": person,
        "timezone": get_user_timezone(person),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "blocks": [
            {
                "id": b["id"],
                "title": b["title"],
                "kind": b["kind"],
                "start_time": b["start_time"],
                "end_time": b["end_time"],
                "weekdays": [time_blocks.WEEKDAY_NAMES[d] for d in b.get("weekdays") or []],
                "starts_on": b.get("starts_on"),
                "ends_on": b.get("ends_on"),
                "exceptions": b.get("exceptions") or [],
                "scope": b["scope"],
            }
            for b in blocks
        ],
        "days": days,
    }


def _list_events(inputs: dict, user: dict) -> dict:
    start, end = _range(inputs)
    out = []
    for ev in family_scope.listing(EVENTS.rows, user, "all"):
        try:
            first = date.fromisoformat(ev["start_date"])
            last = date.fromisoformat(ev.get("end_date") or ev["start_date"])
        except (KeyError, TypeError, ValueError):
            continue
        day = max(first, start)
        while day <= min(last, end):
            timed = not ev.get("all_day", True) and day == first and ev.get("start_time")
            out.append(
                {
                    "id": ev["id"],
                    "title": ev["title"],
                    "date": day.isoformat(),
                    "start_time": ev.get("start_time") if timed else None,
                    "end_time": ev.get("end_time") if timed else None,
                    "all_day": not timed,
                    "kind": ev.get("kind"),
                    "scope": ev["scope"],
                    "owner": ev["owner"],
                }
            )
            day += timedelta(days=1)
    out.sort(key=lambda e: (e["date"], e["start_time"] or "", e["title"]))
    return {"start_date": start.isoformat(), "end_date": end.isoformat(), "events": out}


def _add_event(inputs: dict, user: dict) -> dict:
    timed = bool(inputs.get("start_time"))
    kind = inputs.get("kind")
    req = EventCreate(
        title=inputs.get("title") or "",
        start_date=inputs.get("date") or "",
        start_time=inputs.get("start_time") if timed else None,
        end_time=inputs.get("end_time") if timed else None,
        all_day=not timed,
        color=_KIND_COLOR.get(kind, "blue"),
        notes=inputs.get("note"),
        kind=kind,
        scope=inputs.get("scope") or "private",
    )
    event = calendar.add_event(req, user)
    return {"id": event["id"], "event": event}


def _create_block(inputs: dict, user: dict) -> dict:
    fields = _block_fields(inputs)
    kind = fields.get("kind") or "available"
    fields.setdefault("title", kind.capitalize())
    req = calendar.BlockCreate(
        **fields,
        scope=inputs.get("scope") or "private",
        person=inputs.get("person"),
    )
    return calendar.add_block(req, user)


def _update_block(inputs: dict, user: dict) -> dict:
    fields = _block_fields(inputs)
    if inputs.get("scope"):
        fields["scope"] = inputs["scope"]
    return calendar.update_block(
        str(inputs.get("block_id") or ""), calendar.BlockUpdate(**fields), user
    )


def _delete_block(inputs: dict, user: dict) -> dict:
    calendar.delete_block(str(inputs.get("block_id") or ""), user)
    return {"deleted": True}


def execute(name: str, inputs: dict, user: dict):
    handlers = {
        "list_time_blocks": _list_time_blocks,
        "list_events": _list_events,
        "add_event": _add_event,
        "create_time_block": _create_block,
        "update_time_block": _update_block,
        "delete_time_block": _delete_block,
        "set_available_exception": lambda i, u: time_blocks.set_available_exception(
            u["name"], i.get("date"), i.get("windows"), i.get("note")
        ),
        "clear_available_exception": lambda i, u: time_blocks.clear_available_exception(
            u["name"], i.get("date")
        ),
    }
    handler = handlers.get(name)
    if handler is None:
        return None
    try:
        return handler(inputs or {}, user)
    except (HTTPException, ValidationError, ValueError, TypeError) as exc:
        return {"error": _error_text(exc)}
