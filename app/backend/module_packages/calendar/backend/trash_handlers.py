"""Trash registry contract for the calendar module — see module_registry.py's
trash_dispatch()/owned_trash_types and services/trash_service.py's module
docstring for the shared per-module contract. Covers Calendar's own events
AND Household/Team pool events, since all three call the same core
events_service.delete_event() with different store_users (see
docs/MEMORY.md's 2026-08-25 entry on why events_service.py stayed core).
Time blocks (2026-12-12) go to Trash the same way.
Pure JSON-array record — no associated file.
"""

from services.events_service import get_event
from services.store.events import EVENTS
from services.store.time_blocks import TIME_BLOCKS

RECORD_TYPES = ["event", "time_block"]


def describe(record_type: str, payload: dict | None) -> tuple[str, str]:
    if record_type == "time_block":
        block = payload or {}
        title = block.get("title") or "Untitled time block"
        times = f"{block.get('start_time', '')}–{block.get('end_time', '')}"
        return title, f"Calendar · time block {times}"
    event = payload or {}
    title = event.get("title") or "Untitled event"
    subtitle = f"Calendar · {event['start_date']}" if event.get("start_date") else "Calendar"
    return title, subtitle


def restore(store_user: str, entry: dict) -> dict:
    if entry.get("record_type") == "time_block":
        block = entry["payload"]
        if TIME_BLOCKS.rows.row(block["id"]) is not None:
            raise ValueError(
                "A time block with this ID already exists — it may have already been restored."
            )
        TIME_BLOCKS.rows.append(store_user, block)
        return block

    event = entry["payload"]
    if get_event(store_user, event["id"]) is not None:
        raise ValueError(
            "An event with this ID already exists — it may have already been restored."
        )

    EVENTS.rows.append(store_user, event)
    return event


def access_check(user: dict, entry: dict) -> bool:
    """list_trash_for_user() only ever reads from the caller's own store or
    an enabled pool's store (see trash_service.py), and event visibility has
    no finer per-item permission than that on either surface today — so
    every entry that reaches this point is already visible to `user`."""
    return True
