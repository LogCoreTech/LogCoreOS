"""Tests for contacts/backend/trash_handlers.py — the per-module side of the
trash registry contract (see services/trash_service.py's module docstring
and module_registry.py's trash_dispatch()/owned_trash_types). An entry
trashed before the family rework may carry the old interactions log; a
restore turns it into notes on the person's profile page."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.contacts.backend import trash_handlers
from module_packages.contacts.manifest import MODULE
from services import auth_service, mod_store_service
from services.contacts_service import create_contact, delete_contact, get_contact, list_contacts

USER = "TestUser"


@pytest.fixture()
def user_brain(brain):
    mod_store_service.mark_installed("contacts", by="test-fixture")
    user_dir = brain / "USERS" / USER / "Contacts"
    user_dir.mkdir(parents=True, exist_ok=True)
    auth_service.create_user("user@example.com", "password123", USER)
    return brain


def test_record_types_match_manifest():
    assert trash_handlers.RECORD_TYPES == MODULE.owned_trash_types


def test_describe_plain_contact_no_sub_records():
    title, subtitle = trash_handlers.describe("contact", {"name": "Jane Doe"})
    assert title == "Jane Doe"
    assert subtitle == "Contacts"


def test_restore_reinserts_contact(user_brain):
    contact = create_contact(USER, {"name": "Jane Doe"}, created_by=USER)

    delete_contact(USER, contact["id"], deleted_by=USER)
    assert get_contact(USER, contact["id"]) is None

    from services import trash_service

    entries = trash_service.list_trash_for_user({"name": USER, "disabled_modules": []})
    entry = next(e for e in entries if e["original_id"] == contact["id"])

    restored = trash_handlers.restore(USER, entry)
    assert restored["id"] == contact["id"]
    assert get_contact(USER, contact["id"]) is not None


def test_restore_of_an_old_entry_turns_its_interactions_into_page_notes(user_brain):
    from services import profiles_service

    contact = {"id": "c-old", "name": "Jane Doe"}
    entry = {
        "payload": {
            **contact,
            "_trashed_interactions": [
                {"id": "i1", "summary": "Called", "type": "call", "date": "2026-01-03"}
            ],
        }
    }
    restored = trash_handlers.restore(USER, entry)
    assert "_trashed_interactions" not in restored
    page = profiles_service.page_file(USER, "c-old").read_text()
    assert "- 2026-01-03: (call) Called" in page


def test_restore_conflict_raises_when_id_already_present(user_brain):
    contact = create_contact(USER, {"name": "Jane Doe"}, created_by=USER)
    entry = {"payload": dict(contact)}

    with pytest.raises(ValueError):
        trash_handlers.restore(USER, entry)


def test_access_check_always_true():
    assert trash_handlers.access_check({"name": USER}, {}) is True
