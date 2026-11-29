"""Pool (household/team) priority order storage.

Real users' profile data lives on their self-contact (services/contacts_service.py)
since the Profile/Contacts merge — this module only still exists for the
the `_household` pseudo-user, which has no Contact record of its own.
"""

from __future__ import annotations

from pathlib import Path

from services.file_service import read_json, user_path

DEFAULT_PRIORITY_ORDER = ["Religion", "Family", "Job", "Personal Growth", "Hobbies"]


def _json_path(user_name: str) -> Path:
    return user_path(user_name) / "profile.json"


def get_priority_order(user_name: str) -> list[str]:
    """Priority order for a user or pool. Real users: read from their
    self-contact (the merged source of truth, auto-created if missing).
    The household pool pseudo-user (_household): read its own profile.json
    directly — pools have no Contact record."""
    from services import contacts_service

    if contacts_service.is_pool(user_name):
        json_path = _json_path(user_name)
        if json_path.exists():
            data = read_json(json_path, default={})
            order = data.get("priority_order")
            if order and isinstance(order, list):
                return order
        return list(DEFAULT_PRIORITY_ORDER)

    self_contact = contacts_service.get_self_contact(user_name, create_if_missing=True)
    order = self_contact.get("priority_order")
    if isinstance(order, dict):  # stored before the Business workspace was removed
        order = order.get("personal")
    if order:
        return order
    return list(DEFAULT_PRIORITY_ORDER)
