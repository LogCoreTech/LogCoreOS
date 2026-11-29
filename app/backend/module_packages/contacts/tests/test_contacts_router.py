"""Router-level tests for module_packages/contacts/backend/router.py — the
first-ever HTTP-layer coverage of this router (contacts_service.py's own
CRUD/sharing/self-contact/affiliation logic is already covered extensively
by tests/test_contacts.py; this file is about the router's own body logic:
pool-default-True on create, contribute-vs-edit access enforcement,
convert-to-pool being self-service rather than admin-only, pool-delete
being admin-only, and the two admin-gated-but-not-module-gated endpoints
this conversion's own research surfaced).

Endpoint functions are called directly with a pre-resolved user dict,
matching this test suite's established convention
(see test_notes_router.py/test_assets_router.py) — Depends(_require_contacts) is bypassed the same way Depends(require_admin) is
elsewhere; this file tests the endpoints' own body logic, not the
require_module dependency chain itself (untested anywhere in this suite
today, a pre-existing, systemic gap this conversion isn't scoped to
close)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import HTTPException

from module_packages.contacts.backend.router import (
    BulkDeleteRequest,
    ContactCreate,
    ContactUpdate,
    archive_contact,
    bulk_delete_contacts,
    convert_contact_to_pool,
    create_contact,
    delete_contact,
    get_contact,
    list_contacts,
    list_contacts_available_for_linking,
    unarchive_contact,
    update_contact,
)
from module_packages.contacts.backend.router_interactions import InteractionCreate
from module_packages.contacts.backend.router_sharing import (
    AccessRequest,
    ShareEntry,
    update_contact_access,
)


@pytest.fixture()
def users(brain):
    from services import auth_service

    alice = auth_service.create_user("alice@example.com", "password123", "Alice", role="admin")
    bob = auth_service.create_user("bob@example.com", "password123", "Bob")
    yield {"alice": alice, "bob": bob}
    auth_service._revoked_jtis.clear()


def test_create_defaults_into_the_household_pool(users):
    created = create_contact(ContactCreate(name="Household Vendor"), users["alice"])

    assert created["_owner"] == "household"
    result = list_contacts(False, users["bob"])
    assert any(c["name"] == "Household Vendor" for c in result)


def test_create_personal_when_pool_false(users):
    created = create_contact(ContactCreate(name="Just Mine", pool=False), users["alice"])

    assert "_owner" not in created
    result = list_contacts(False, users["bob"])
    assert not any(c["name"] == "Just Mine" for c in result)


def test_get_contact_404_when_missing(users):
    with pytest.raises(HTTPException) as exc:
        get_contact("11111111-1111-1111-1111-111111111111", users["alice"])
    assert exc.value.status_code == 404


def test_update_contact_renames(users):
    created = create_contact(ContactCreate(name="Old Name", pool=False), users["alice"])

    result = update_contact(created["id"], ContactUpdate(name="New Name"), users["alice"])

    assert result["name"] == "New Name"


def test_archive_and_unarchive_contact(users):
    created = create_contact(ContactCreate(name="Seasonal"), users["alice"])

    archive_contact(created["id"], users["alice"])
    result = list_contacts(False, users["alice"])
    assert not any(c["id"] == created["id"] for c in result)

    unarchive_contact(created["id"], users["alice"])
    result = list_contacts(False, users["alice"])
    assert any(c["id"] == created["id"] for c in result)


def test_delete_personal_contact(users):
    created = create_contact(ContactCreate(name="Disposable", pool=False), users["alice"])

    delete_contact(created["id"], users["alice"])

    result = list_contacts(False, users["alice"])
    assert not any(c["id"] == created["id"] for c in result)


def test_delete_pool_contact_blocked_for_non_admin(users):
    created = create_contact(ContactCreate(name="Pool Vendor"), users["alice"])

    with pytest.raises(HTTPException) as exc:
        delete_contact(created["id"], users["bob"])
    assert exc.value.status_code == 403


def test_bulk_delete_success(users):
    a = create_contact(ContactCreate(name="A", pool=False), users["alice"])
    b = create_contact(ContactCreate(name="B", pool=False), users["alice"])

    result = bulk_delete_contacts(BulkDeleteRequest(ids=[a["id"], b["id"]]), users["alice"])

    assert set(result["deleted"]) == {a["id"], b["id"]}
    assert result["failed"] == []


def test_bulk_delete_reports_partial_failure_not_bypassed_or_dropped(users):
    """A pool multi-select shouldn't assume uniform access across every
    selected item — items bob can't delete must come back in `failed`, not
    silently skipped or silently allowed."""
    mine = create_contact(ContactCreate(name="Bob's Own", pool=False), users["bob"])
    pool_contact = create_contact(ContactCreate(name="Pool Vendor"), users["alice"])

    result = bulk_delete_contacts(
        BulkDeleteRequest(ids=[mine["id"], pool_contact["id"]]), users["bob"]
    )

    assert result["deleted"] == [mine["id"]]
    assert result["failed"][0]["id"] == pool_contact["id"]
    assert result["failed"][0]["error"] == "Only admins delete pool contacts"
    # Confirmed not silently allowed either — still exists.
    assert get_contact(pool_contact["id"], users["alice"]) is not None


def test_convert_to_pool_is_self_service_not_admin_only(users):
    """Deliberately NOT admin-gated, unlike Assets' own convert-to-pool —
    see the router's own convert_contact_to_pool docstring for why."""
    created = create_contact(ContactCreate(name="Bob's Contact", pool=False), users["bob"])

    result = convert_contact_to_pool(created["id"], users["bob"])

    assert result["_owner"] == "household"


def test_convert_already_pool_contact_400(users):
    created = create_contact(ContactCreate(name="Already Pool"), users["alice"])

    with pytest.raises(HTTPException) as exc:
        convert_contact_to_pool(created["id"], users["alice"])
    assert exc.value.status_code == 400


def test_contribute_access_can_log_interactions_not_edit_core_fields(users):
    created = create_contact(ContactCreate(name="Shared Lead", pool=False), users["alice"])
    update_contact_access(
        created["id"],
        AccessRequest(shared_with=[ShareEntry(target="Bob", access="contribute")]),
        users["alice"],
    )
    # A named-user share is a handshake, pending until accepted — same shape
    # as Notes'/Assets' own sharing models.
    from services import contacts_service

    contacts_service.respond_share("Bob", "Alice", created["id"], True)

    # Allowed: contribute can log an interaction.
    from module_packages.contacts.backend.router_interactions import add_interaction

    logged = add_interaction(
        created["id"], InteractionCreate(summary="left a voicemail"), users["bob"]
    )
    assert logged["summary"] == "left a voicemail"

    # Blocked: contribute can't rename the contact.
    with pytest.raises(HTTPException) as exc:
        update_contact(created["id"], ContactUpdate(name="Renamed"), users["bob"])
    assert exc.value.status_code == 403


def test_available_for_linking_lists_unclaimed_pool_contacts(users):
    created = create_contact(ContactCreate(name="Unclaimed Person"), users["alice"])

    result = list_contacts_available_for_linking(users["alice"], None)

    assert any(c["id"] == created["id"] for c in result)
