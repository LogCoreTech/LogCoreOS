"""Pool (household/team) priority order storage.

Real users' profile data lives on their self-contact (services/contacts_service.py)
since the Profile/Contacts merge — this module only still exists for the
the `_household` pseudo-user, which has no Contact record of its own.
"""

from __future__ import annotations

from services.store import user_kv

DEFAULT_PRIORITY_ORDER = ["Religion", "Family", "Job", "Personal Growth", "Hobbies"]


# A shared pool's own settings (was USERS/_household/profile.json).
POOL_PROFILE_KEY = "pool_profile"


def get_priority_order(user_name: str) -> list[str]:
    """Priority order for a user or pool. Real users: read from their
    self-contact (the merged source of truth, auto-created if missing).
    The household pool pseudo-user (_household): read its own settings
    in user_kv —
    pools have no Contact record."""
    from services import contacts_service

    if contacts_service.is_pool(user_name):
        order = user_kv.get(user_name, POOL_PROFILE_KEY, {}).get("priority_order")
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
