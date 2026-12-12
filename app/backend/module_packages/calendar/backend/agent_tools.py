"""AI agent tools owned by the calendar module (2026-12-12).

`list_time_blocks` is read-only, so it runs in every chat mode and an admin
can grant it over MCP (Admin → MCP access → Calendar). It lets an outside AI
acting as a person read that person's weekly time blocks — e.g. to know the
hours someone is available before it notifies them.
"""

from datetime import date, timedelta

from module_packages.calendar.backend import time_blocks
from services.auth_service import get_user_timezone
from services.store.time_blocks import TIME_BLOCKS

TOOL_SCHEMAS = [
    {
        "name": "list_time_blocks",
        "description": (
            "A person's repeating time blocks for a date range, day by day. A time block is "
            "a weekly stretch of their time set on the calendar: kind 'available' (hours they "
            "can be reached), 'focus' (busy, don't interrupt) or 'family' (family time). "
            "Times are HH:MM in the person's own timezone (returned as `timezone`). Every day "
            "in the range is listed; a day with an empty `blocks` list has nothing set. "
            "Defaults: the person is you, the range is 7 days from start_date. Another "
            "person's blocks are visible only when they are shared with the family."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "First day, YYYY-MM-DD"},
                "end_date": {
                    "type": "string",
                    "description": "Last day, YYYY-MM-DD (included; at most 62 days in all)",
                },
                "person": {
                    "type": "string",
                    "description": "Account name of the person (default: you)",
                },
            },
            "required": ["start_date"],
        },
    },
]


def _blocks_of(viewer: str, person: str) -> list[dict]:
    """The blocks `viewer` may see whose time belongs to `person`."""
    return [b for b in TIME_BLOCKS.rows.visible(viewer) if b.get("owner") == person]


def execute(name: str, inputs: dict, user: dict):
    if name != "list_time_blocks":
        return None
    try:
        start = date.fromisoformat(str(inputs.get("start_date") or ""))
        end_raw = inputs.get("end_date")
        end = date.fromisoformat(str(end_raw)) if end_raw else start + timedelta(days=6)
    except ValueError:
        return {"error": "Dates must be YYYY-MM-DD."}
    person = str(inputs.get("person") or user["name"]).strip()
    blocks = _blocks_of(user["name"], person)
    try:
        days = time_blocks.occurrences(blocks, start, end)
    except ValueError as exc:
        return {"error": str(exc)}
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
                "scope": b["scope"],
            }
            for b in blocks
        ],
        "days": days,
    }
