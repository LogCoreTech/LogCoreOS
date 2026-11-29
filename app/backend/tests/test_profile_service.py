"""Tests for services/profile_service.py — narrowed to pool priority order
after the Profile/Contacts merge. Real-user profile behavior now lives on the
self-contact and is covered in test_contacts_service.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import services.profile_service as svc
from services.file_service import user_path, write_json

USER = "TestUser"


@pytest.fixture()
def user_dir(brain):
    d = brain / "USERS" / USER
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# get_priority_order — pool pseudo-users (still read profile.json directly)
# ---------------------------------------------------------------------------


def test_get_priority_order_pool_from_json(brain):
    (brain / "USERS" / "_household").mkdir(parents=True, exist_ok=True)
    write_json(user_path("_household") / "profile.json", {"priority_order": ["A", "B"]})
    assert svc.get_priority_order("_household") == ["A", "B"]


def test_get_priority_order_pool_fallback_to_defaults(brain):
    (brain / "USERS" / "_team").mkdir(parents=True, exist_ok=True)
    assert svc.get_priority_order("_household") == svc.DEFAULT_PRIORITY_ORDER


# ---------------------------------------------------------------------------
# get_priority_order — real users (repointed to the self-contact)
# ---------------------------------------------------------------------------


def test_get_priority_order_real_user_creates_self_contact(user_dir):
    from services import contacts_service

    assert contacts_service.get_self_contact(USER) is None
    order = svc.get_priority_order(USER)
    assert order == svc.DEFAULT_PRIORITY_ORDER
    assert contacts_service.get_self_contact(USER) is not None


def test_get_priority_order_real_user_reads_the_flat_list(user_dir):
    from services import contacts_service

    contact = contacts_service.create_self_contact(USER)
    contacts_service.update_contact(
        contacts_service.POOL_HOUSEHOLD,
        contact["id"],
        {"priority_order": ["Health", "Family"]},
    )
    assert svc.get_priority_order(USER) == ["Health", "Family"]


def test_get_priority_order_reads_the_older_per_workspace_shape(user_dir):
    """A contact stored before the Business workspace was removed keeps its
    personal list; the business list is ignored."""
    from services import contacts_service
    from services.file_service import read_json, write_json

    contact = contacts_service.create_self_contact(USER)
    path = contacts_service.contacts_path(contacts_service.POOL_HOUSEHOLD)
    data = read_json(path)
    for c in data["contacts"]:
        if c["id"] == contact["id"]:
            c["priority_order"] = {"personal": ["Health"], "business": ["Revenue"]}
    write_json(path, data)
    assert svc.get_priority_order(USER) == ["Health"]
