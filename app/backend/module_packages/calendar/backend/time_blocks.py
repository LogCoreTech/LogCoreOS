"""Time blocks: a repeating stretch of one person's week, like Google or
Apple Calendar's working hours and focus time ("Available, Mon-Fri
7:00-19:00"). Owner ask 2026-12-12: the family sets the hours a person is
available, and an AI (over MCP) reads them to know when it may reach them.

A block is a record in the `time_blocks` table (Mine or Family, the same
rules as events: services/family_scope.py). Its owner is the person whose
time it is. It repeats every week on the chosen weekdays; nothing is stored
per day. `occurrences()` turns blocks into days for a date range.

Record: {id, title, kind, start_time "HH:MM", end_time "HH:MM",
weekdays [0..6] (0 = Monday), starts_on?, ends_on?, exceptions [...],
created_at, created_by}.

- An end time earlier than the start time runs past midnight: the block
  starts on its weekday and ends on the next day (`ends_next_day`).
- `starts_on` / `ends_on` (YYYY-MM-DD, both optional) limit the weeks it
  repeats in.
- `exceptions` change single days: `{"date": D, "windows": [["HH:MM",
  "HH:MM"], ...], "note"?}`. `windows: []` = off that day; otherwise those
  hours replace the usual ones that day (also on a day it doesn't normally
  run: an extra day). One entry per date.
- `set_available_exception()` changes one date for ALL of a person's
  Available blocks at once (what an assistant over MCP calls when someone
  says "I'm off Friday"): the windows go on their first Available block,
  the others are off that day.
"""

import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from services.auth_service import get_user_timezone
from services.store.time_blocks import TIME_BLOCKS

KINDS = ("available", "focus", "family", "work", "house")
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MAX_RANGE_DAYS = 62
MAX_EXCEPTIONS = 400
FIELDS = ("title", "kind", "start_time", "end_time", "weekdays", "starts_on", "ends_on")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _is_time(value: Any) -> bool:
    return isinstance(value, str) and bool(_TIME_RE.match(value))


def _parse_date(value: Any, label: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"{label} must be a date like 2026-12-14")


def _check_hours(start: Any, end: Any, label: str = "") -> None:
    for key, value in (("start_time", start), ("end_time", end)):
        if not _is_time(value):
            raise ValueError(f"{label}{key} must be a time like 07:00")
    if start == end:
        raise ValueError(f"{label}the block must not start and end at the same time")


def _clean_exception(exc: Any) -> dict[str, Any]:
    """{date, windows: [[start, end], ...], note?}. Also takes a single
    start_time/end_time pair (= one window) or neither (= off that day)."""
    if not isinstance(exc, dict):
        raise ValueError("Each one-day change is {date, windows, note?}.")
    day = _parse_date(exc.get("date"), "A one-day change's date").isoformat()
    windows = exc.get("windows")
    if windows is None:
        start, end = exc.get("start_time"), exc.get("end_time")
        windows = [] if start is None and end is None else [[start, end]]
    if not isinstance(windows, list) or len(windows) > 6:
        raise ValueError("windows is a list of at most 6 [start, end] pairs.")
    clean_windows = []
    for w in windows:
        if not isinstance(w, (list, tuple)) or len(w) != 2:
            raise ValueError('Each window is ["HH:MM", "HH:MM"].')
        _check_hours(w[0], w[1], f"The change on {day}: ")
        clean_windows.append([w[0], w[1]])
    out: dict[str, Any] = {"date": day, "windows": sorted(clean_windows)}
    note = str(exc.get("note") or "").strip()[:200]
    if note:
        out["note"] = note
    return out


def _check(block: dict[str, Any]) -> dict[str, Any]:
    """Raise ValueError if a (complete) block isn't valid; return it cleaned."""
    if not str(block.get("title") or "").strip():
        raise ValueError("A time block needs a title.")
    if block.get("kind") not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    _check_hours(block.get("start_time"), block.get("end_time"))
    days = block.get("weekdays")
    if not isinstance(days, list) or not days:
        raise ValueError("Pick at least one day of the week.")
    if any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days):
        raise ValueError("weekdays are numbers 0-6 (0 = Monday)")
    starts = block.get("starts_on") or None
    ends = block.get("ends_on") or None
    if starts is not None:
        starts = _parse_date(starts, "starts_on").isoformat()
    if ends is not None:
        ends = _parse_date(ends, "ends_on").isoformat()
    if starts and ends and ends < starts:
        raise ValueError("The block must not end before it starts.")
    exceptions = [_clean_exception(e) for e in block.get("exceptions") or []]
    if len({e["date"] for e in exceptions}) != len(exceptions):
        raise ValueError("Only one change per day.")
    if len(exceptions) > MAX_EXCEPTIONS:
        raise ValueError(f"At most {MAX_EXCEPTIONS} one-day changes per block.")
    return {
        **block,
        "title": str(block["title"]).strip(),
        "weekdays": sorted(set(days)),
        "starts_on": starts,
        "ends_on": ends,
        "exceptions": sorted(exceptions, key=lambda e: e["date"]),
    }


def list_blocks(store: str) -> list[dict[str, Any]]:
    return TIME_BLOCKS.items(store)


def get_block(store: str, block_id: str) -> dict[str, Any] | None:
    return TIME_BLOCKS.rows.get(store, block_id)


def add_block(store: str, data: dict[str, Any], created_by: str) -> dict[str, Any]:
    tz = ZoneInfo(get_user_timezone(created_by))
    block: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        **{key: data.get(key) for key in FIELDS},
        "exceptions": data.get("exceptions") or [],
        "created_at": datetime.now(tz).isoformat(),
        "created_by": created_by,
    }
    block = _check(block)
    TIME_BLOCKS.rows.append(store, block)
    return block


def _change(store: str, block_id: str, change) -> dict[str, Any] | None:
    """Locked read-change-write of one block; `change(block)` returns the new
    record, which is checked whole before it is saved."""
    found: dict[str, Any] | None = None

    def _update(data: dict) -> dict:
        nonlocal found
        for i, block in enumerate(data["blocks"]):
            if block["id"] == block_id:
                found = _check(change(dict(block)))
                data["blocks"][i] = found
                break
        return data

    TIME_BLOCKS.update(store, _update)
    return found


def update_block(store: str, block_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Change a block's fields. Checks the block as it would be after the
    change (so moving only the start onto the end is refused)."""
    allowed = {k: v for k, v in updates.items() if k in FIELDS}
    return _change(store, block_id, lambda block: {**block, **allowed})


def set_exception(store: str, block_id: str, exc: dict[str, Any]) -> dict[str, Any] | None:
    """Add or replace the one-day change for exc["date"]."""
    clean = _clean_exception(exc)

    def _apply(block: dict[str, Any]) -> dict[str, Any]:
        others = [e for e in block.get("exceptions") or [] if e["date"] != clean["date"]]
        return {**block, "exceptions": others + [clean]}

    return _change(store, block_id, _apply)


def remove_exception(store: str, block_id: str, day: str) -> dict[str, Any] | None:
    """Drop the one-day change for `day` (no-op if there is none)."""
    target = _parse_date(day, "date").isoformat()

    def _apply(block: dict[str, Any]) -> dict[str, Any]:
        return {
            **block,
            "exceptions": [e for e in block.get("exceptions") or [] if e["date"] != target],
        }

    return _change(store, block_id, _apply)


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


def exception_on(block: dict[str, Any], iso: str) -> dict[str, Any] | None:
    return next((e for e in block.get("exceptions") or [] if e.get("date") == iso), None)


def hours_on(block: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """The block's windows on one day after its one-day change: a list of
    {"start_time", "end_time", "exception", "note"?} (empty = not that day)."""
    iso = day.isoformat()
    exc = exception_on(block, iso)
    if exc is not None:
        windows = exc.get("windows")
        if windows is None and exc.get("start_time"):  # tolerate the single-pair shape
            windows = [[exc["start_time"], exc["end_time"]]]
        out = [{"start_time": s, "end_time": e, "exception": True} for s, e in windows or []]
        if exc.get("note"):
            for o in out:
                o["note"] = exc["note"]
        return out
    if day.weekday() not in (block.get("weekdays") or []):
        return []
    if block.get("starts_on") and iso < block["starts_on"]:
        return []
    if block.get("ends_on") and iso > block["ends_on"]:
        return []
    return [{"start_time": block["start_time"], "end_time": block["end_time"], "exception": False}]


def set_available_exception(
    person: str, day: str, windows: list, note: str | None = None
) -> dict[str, Any]:
    """Replace one date's Available hours for `person` (their own Available
    blocks, Mine or Family): `windows` go on the first block, every other
    Available block is off that day. `windows: []` = not available."""
    if not isinstance(windows, list):
        raise ValueError('windows is required: [["HH:MM", "HH:MM"], ...], or [] for none.')
    clean = _clean_exception({"date": day, "windows": windows, "note": note})
    mine = _available_blocks(person)
    if not mine:
        raise ValueError("There is no Available time block to change yet: add one first.")
    for i, (store, block) in enumerate(mine):
        exc = clean if i == 0 else {**clean, "windows": []}
        set_exception(store, block["id"], exc)
    return {"date": clean["date"], "windows": clean["windows"], "blocks_changed": len(mine)}


def clear_available_exception(person: str, day: str) -> dict[str, Any]:
    """Undo set_available_exception for one date (no-op if nothing was set)."""
    iso = _parse_date(day, "date").isoformat()
    cleared = 0
    for store, block in _available_blocks(person):
        if exception_on(block, iso) is not None:
            remove_exception(store, block["id"], iso)
            cleared += 1
    return {"date": iso, "blocks_changed": cleared}


def _available_blocks(person: str) -> list[tuple[str, dict[str, Any]]]:
    """(store, block) for every Available block that is `person`'s own,
    oldest first."""
    from services.store.scoped import FAMILY_STORE

    rows = [b for b in TIME_BLOCKS.rows.visible(person) if b.get("owner") == person]
    rows = [b for b in rows if b.get("kind") == "available"]
    rows.sort(key=lambda b: (b.get("created_at") or "", b["id"]))
    out = []
    for b in rows:
        store = FAMILY_STORE if b["scope"] == "family" else person
        record = {k: v for k, v in b.items() if k not in ("scope", "owner")}
        out.append((store, record))
    return out


def occurrences(blocks: list[dict[str, Any]], start: date, end: date) -> list[dict[str, Any]]:
    """One entry per day from `start` to `end` (both included), each with the
    blocks that fall on it after their one-day changes, earliest first. A
    block that runs past midnight is listed on the day it starts, with
    `ends_next_day`. A day with no blocks has an empty list, so "nothing
    set" is explicit."""
    if end < start:
        raise ValueError("end_date must not be before start_date")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"Ask for at most {MAX_RANGE_DAYS} days at a time.")
    days: list[dict[str, Any]] = []
    current = start
    while current <= end:
        todays = []
        for b in blocks:
            for hours in hours_on(b, current):
                entry = {
                    "block_id": b["id"],
                    "title": b["title"],
                    "kind": b["kind"],
                    "start_time": hours["start_time"],
                    "end_time": hours["end_time"],
                    "ends_next_day": hours["end_time"] < hours["start_time"],
                    "exception": hours["exception"],
                }
                if hours.get("note"):
                    entry["note"] = hours["note"]
                todays.append(entry)
        todays.sort(key=lambda o: (o["start_time"], o["end_time"], o["title"]))
        days.append(
            {
                "date": current.isoformat(),
                "weekday": WEEKDAY_NAMES[current.weekday()],
                "blocks": todays,
            }
        )
        current += timedelta(days=1)
    return days
