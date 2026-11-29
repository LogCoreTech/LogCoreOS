"""Contacts (CRM) interactions: logging calls/emails/meetings/notes against a
contact, with optional follow-up dates.

Split out of services/contacts_service.py (2026-09-16, cleanup — that file had
grown to ~2100 lines); this file was contacts_deals_service.py until the
2026-11-15 family-only conversion removed the deals pipeline and renamed it.
Storage mirrors the parent module: brain-native JSON, per user,
one flat file (interactions.json) — see contacts_service's own module
docstring for the full contacts storage model (pools, sharing, visibility).

An interaction has no access of its own — it always inherits the parent
contact's resolve_access() result. contacts_service re-exports every public
name below for backward compatibility — see its module docstring /
bottom-of-file import for why.
"""

import uuid
from datetime import date

from services.file_service import contact_interactions_path, read_json, write_json

INTERACTION_TYPES = {"call", "email", "meeting", "text", "note"}


def _list_interactions(store_user: str) -> list[dict]:
    return read_json(contact_interactions_path(store_user), default={"interactions": []}).get(
        "interactions", []
    )


def _save_interactions(store_user: str, items: list[dict]) -> None:
    write_json(contact_interactions_path(store_user), {"interactions": items})


# ---------------------------------------------------------------------------
# Interactions
# ---------------------------------------------------------------------------


def list_interactions(store_user: str, contact_id: str) -> list[dict]:
    items = [x for x in _list_interactions(store_user) if x.get("contact_id") == contact_id]
    return sorted(items, key=lambda x: x.get("date", ""), reverse=True)


def add_interaction(store_user: str, contact_id: str, data: dict, created_by: str) -> dict:
    from services.contacts_service import _now

    itype = data.get("type", "note")
    if itype not in INTERACTION_TYPES:
        raise ValueError(f"Invalid interaction type: {itype!r}")
    when = (data.get("date") or "").strip() or date.today().isoformat()
    try:
        date.fromisoformat(when)
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD")
    follow_up = (data.get("follow_up") or "").strip() or None
    if follow_up:
        try:
            date.fromisoformat(follow_up)
        except ValueError:
            raise ValueError("follow_up must be YYYY-MM-DD")
    item = {
        "id": str(uuid.uuid4()),
        "contact_id": contact_id,
        "type": itype,
        "summary": (data.get("summary") or "").strip()[:5000],
        "date": when,
        "follow_up": follow_up,
        "follow_up_done": False,
        "created_by": created_by,
        "created_at": _now(),
    }
    items = _list_interactions(store_user)
    items.append(item)
    _save_interactions(store_user, items)
    return item


def update_interaction(store_user: str, interaction_id: str, updates: dict) -> dict | None:
    items = _list_interactions(store_user)
    for i, x in enumerate(items):
        if x["id"] != interaction_id:
            continue
        if "summary" in updates:
            x["summary"] = (updates["summary"] or "").strip()[:5000]
        if "follow_up" in updates:
            fu = (updates["follow_up"] or "").strip() or None
            if fu:
                date.fromisoformat(fu)
            x["follow_up"] = fu
        if "follow_up_done" in updates:
            x["follow_up_done"] = bool(updates["follow_up_done"])
        items[i] = x
        _save_interactions(store_user, items)
        return x
    return None


def delete_interaction(store_user: str, interaction_id: str) -> bool:
    items = _list_interactions(store_user)
    remaining = [x for x in items if x["id"] != interaction_id]
    if len(remaining) == len(items):
        return False
    _save_interactions(store_user, remaining)
    return True
