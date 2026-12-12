"""CRUD operations on Calendar/events.json."""

import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from services.auth_service import get_user_timezone
from services.store.events import EVENTS


def list_events(user_name: str) -> list[dict]:
    return EVENTS.items(user_name)


def get_event(user_name: str, event_id: str) -> dict | None:
    return next((e for e in list_events(user_name) if e["id"] == event_id), None)


def add_event(user_name: str, event_data: dict) -> dict:
    tz = ZoneInfo(get_user_timezone(user_name))
    event: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "title": event_data["title"],
        "start_date": event_data["start_date"],
        "end_date": event_data.get("end_date"),
        "start_time": event_data.get("start_time"),
        "end_time": event_data.get("end_time"),
        "all_day": event_data.get("all_day", True),
        "color": event_data.get("color", "blue"),
        "notes": event_data.get("notes"),
        "tags": event_data.get("tags") or [],
        "created_at": datetime.now(tz).isoformat(),
    }
    # kind (2026-12-12, optional): "work" | "house" | "family", for assistants
    # that colour a calendar by kind (time blocks use the same words).
    for extra in ("created_by", "kind"):
        if event_data.get(extra) is not None:
            event[extra] = event_data[extra]
    EVENTS.rows.append(user_name, event)

    if event["tags"]:
        from services.tags_service import register_tags

        register_tags(user_name, event["tags"])

    return event


def update_event(user_name: str, event_id: str, updates: dict) -> dict | None:
    found: dict | None = None

    def _update(data: dict) -> dict:
        nonlocal found
        for i, event in enumerate(data["events"]):
            if event["id"] == event_id:
                data["events"][i] = {**event, **updates}
                found = data["events"][i]
                break
        return data

    EVENTS.update(user_name, _update)
    if found is not None and updates.get("tags"):
        from services.tags_service import register_tags

        register_tags(user_name, updates["tags"])
    return found


def delete_event(user_name: str, event_id: str, deleted_by: str = "") -> bool:
    event = get_event(user_name, event_id)
    if event is None:
        return False

    from module_packages.calendar.backend import trash_handlers
    from services import trash_service

    title, subtitle = trash_handlers.describe("event", event)
    trash_service.soft_delete(
        store_user=user_name,
        module="calendar",
        record_type="event",
        original_id=event_id,
        payload=event,
        deleted_by=deleted_by,
        title=title,
        subtitle=subtitle,
    )

    deleted = False

    def _delete(data: dict) -> dict:
        nonlocal deleted
        original_len = len(data["events"])
        data["events"] = [e for e in data["events"] if e["id"] != event_id]
        deleted = len(data["events"]) != original_len
        return data

    EVENTS.update(user_name, _delete)
    return deleted
