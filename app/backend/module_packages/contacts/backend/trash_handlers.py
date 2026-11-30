"""Trash registry contract for the contacts module — see module_registry.py's
trash_dispatch()/owned_trash_types and services/trash_service.py's module
docstring for the shared per-module contract. Interactions stay
hard-deleted (2026-09-05 owner decision) — a restored contact comes back
without them; their count is snapshotted into the payload purely so the
Trash preview and the restore response can say so plainly, not so they can
be brought back.
"""

from services.contacts_service import _save_contacts, list_contacts
from services.file_service import contact_photo_path, user_path

RECORD_TYPES = ["contact"]


def describe(record_type: str, payload: dict | None) -> tuple[str, str]:
    contact = payload or {}
    name = contact.get("name") or "Untitled contact"
    return name, "Contacts"


def restore(store_user: str, entry: dict) -> dict:
    payload = dict(entry["payload"])
    trashed_interactions = payload.pop("_trashed_interactions", [])
    payload.pop("_trashed_deals", None)  # legacy key from before deals were removed
    contact = payload

    contacts = list_contacts(store_user)
    if any(c["id"] == contact["id"] for c in contacts):
        raise ValueError(
            "A contact with this ID already exists — it may have already been restored."
        )

    file_ref = entry.get("file_ref")
    if file_ref and contact.get("photo_ext"):
        src = user_path(store_user) / file_ref
        dest = contact_photo_path(store_user, contact["id"], contact["photo_ext"])
        if src.exists() and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dest)

    contacts.append(contact)
    _save_contacts(store_user, contacts)

    # Entries trashed before the family rework carry the person's old
    # interactions log; it comes back as dated notes on their profile page.
    if trashed_interactions:
        from services import profiles_service

        for item in sorted(trashed_interactions, key=lambda x: x.get("date") or ""):
            when, text = profiles_service.interaction_note(item)
            profiles_service.add_note_in_store(store_user, contact, text, when)
    return contact


def access_check(user: dict, entry: dict) -> bool:
    """list_trash_for_user() only ever reads from the caller's own store or
    an enabled (admin-only) pool's store, and pool contact deletion is
    already admin-only (see the router's own is_pool gate) — so every entry
    that reaches this point is already something `user` is entitled to
    see."""
    return True
