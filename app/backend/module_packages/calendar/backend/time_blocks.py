"""Time blocks: a repeating stretch of one person's week, like Google or
Apple Calendar's working hours and focus time ("Available, Mon-Fri
7:00-19:00"). Owner ask 2026-12-12: the family sets the hours a person is
available, and an AI (over MCP) reads them to know when it may reach them.

A block is a record in the `time_blocks` table (Mine or Family, the same
rules as events: services/family_scope.py). Its owner is the person whose
time it is. It repeats every week on the chosen weekdays; nothing is stored
per day. `occurrences()` turns blocks into days for a date range.

Record: {id, title, kind, start_time "HH:MM", end_time "HH:MM",
weekdays [0..6] (0 = Monday), created_at, created_by}.
"""

import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from services.auth_service import get_user_timezone
from services.store.time_blocks import TIME_BLOCKS

KINDS = ("available", "focus", "family")
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MAX_RANGE_DAYS = 62
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _check(block: dict[str, Any]) -> None:
    """Raise ValueError if a (complete) block isn't valid."""
    if not str(block.get("title") or "").strip():
        raise ValueError("A time block needs a title.")
    if block.get("kind") not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    for key in ("start_time", "end_time"):
        if not _TIME_RE.match(str(block.get(key) or "")):
            raise ValueError(f"{key} must be a time like 07:00")
    if block["end_time"] <= block["start_time"]:
        raise ValueError("The block must end after it starts (on the same day).")
    days = block.get("weekdays")
    if not isinstance(days, list) or not days:
        raise ValueError("Pick at least one day of the week.")
    if any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days):
        raise ValueError("weekdays are numbers 0-6 (0 = Monday)")


def _clean_days(days: list[int]) -> list[int]:
    return sorted(set(days))


def list_blocks(store: str) -> list[dict[str, Any]]:
    return TIME_BLOCKS.items(store)


def get_block(store: str, block_id: str) -> dict[str, Any] | None:
    return TIME_BLOCKS.rows.get(store, block_id)


def add_block(store: str, data: dict[str, Any], created_by: str) -> dict[str, Any]:
    tz = ZoneInfo(get_user_timezone(created_by))
    block: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "title": str(data.get("title") or "").strip(),
        "kind": data.get("kind"),
        "start_time": data.get("start_time"),
        "end_time": data.get("end_time"),
        "weekdays": data.get("weekdays"),
        "created_at": datetime.now(tz).isoformat(),
        "created_by": created_by,
    }
    _check(block)
    block["weekdays"] = _clean_days(block["weekdays"])
    TIME_BLOCKS.rows.append(store, block)
    return block


def update_block(store: str, block_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Change a block's fields. Checks the block as it would be after the
    change (so moving only the start past the end is refused)."""
    allowed = {
        k: v
        for k, v in updates.items()
        if k in ("title", "kind", "start_time", "end_time", "weekdays")
    }
    found: dict[str, Any] | None = None

    def _update(data: dict) -> dict:
        nonlocal found
        for i, block in enumerate(data["blocks"]):
            if block["id"] == block_id:
                merged = {**block, **allowed}
                if "title" in allowed:
                    merged["title"] = str(allowed["title"] or "").strip()
                _check(merged)
                merged["weekdays"] = _clean_days(merged["weekdays"])
                data["blocks"][i] = merged
                found = merged
                break
        return data

    TIME_BLOCKS.update(store, _update)
    return found


def delete_block(store: str, block_id: str, deleted_by: str = "") -> bool:
    """Move a block to Trash (restorable for 30 days) and off the calendar."""
    block = get_block(store, block_id)
    if block is None:
        return False

    from module_packages.calendar.backend import trash_handlers
    from services import trash_service

    title, subtitle = trash_handlers.describe("time_block", block)
    trash_service.soft_delete(
        store_user=store,
        module="calendar",
        record_type="time_block",
        original_id=block_id,
        payload=block,
        deleted_by=deleted_by,
        title=title,
        subtitle=subtitle,
    )
    deleted = False

    def _delete(data: dict) -> dict:
        nonlocal deleted
        before = len(data["blocks"])
        data["blocks"] = [b for b in data["blocks"] if b["id"] != block_id]
        deleted = len(data["blocks"]) != before
        return data

    TIME_BLOCKS.update(store, _delete)
    return deleted


def occurrences(blocks: list[dict[str, Any]], start: date, end: date) -> list[dict[str, Any]]:
    """One entry per day from `start` to `end` (both included), each with the
    blocks that fall on it, earliest first. A day with no blocks is listed
    with an empty list, so "nothing set" is explicit."""
    if end < start:
        raise ValueError("end_date must not be before start_date")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"Ask for at most {MAX_RANGE_DAYS} days at a time.")
    days: list[dict[str, Any]] = []
    current = start
    while current <= end:
        wd = current.weekday()
        todays = sorted(
            (b for b in blocks if wd in (b.get("weekdays") or [])),
            key=lambda b: (b["start_time"], b["end_time"], b["title"]),
        )
        days.append(
            {
                "date": current.isoformat(),
                "weekday": WEEKDAY_NAMES[wd],
                "blocks": [
                    {
                        "block_id": b["id"],
                        "title": b["title"],
                        "kind": b["kind"],
                        "start_time": b["start_time"],
                        "end_time": b["end_time"],
                    }
                    for b in todays
                ],
            }
        )
        current += timedelta(days=1)
    return days
