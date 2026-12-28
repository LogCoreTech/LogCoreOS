"""Family roles: services/features_service.py + routers/features.py.

Three fixed roles since 2026-11-30 (member = Parent, kid, guest) with
per-account module switches on top; the custom role editor is gone. Router
functions are imported and called directly (bypassing FastAPI's Depends
plumbing).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import HTTPException

from routers.features import FeatureRoleRequest, get_features, set_user_feature_role
from services import auth_service, features_service, mod_store_service


def _admin(brain):
    return auth_service.create_user("admin@example.com", "password123", "Admin", role="admin")


def _member(brain):
    return auth_service.create_user("bob@example.com", "password123", "Bob", role="member")


# --- features_service.py --------------------------------------------------


def test_load_features_lists_the_three_fixed_roles(brain):
    data = features_service.load_features()
    assert set(data["roles"]) == {"member", "kid", "guest"}
    assert data["labels"] == {"member": "Parent", "kid": "Kid", "guest": "Guest"}


def test_role_defaults(brain):
    mod_store_service.mark_installed("finance", by="test")
    mod_store_service.mark_installed("contacts", by="test")
    mod_store_service.mark_installed("notes", by="test")
    roles = features_service.load_features()["roles"]
    assert all(roles["member"].values())
    assert roles["kid"]["finance"] is True and roles["kid"]["notes"] is True  # own book only
    assert roles["kid"]["contacts"] is False
    assert roles["guest"]["tasks"] is False  # deny by default: only toggled helper sections open anything
    assert roles["guest"]["notes"] is False and roles["guest"]["finance"] is False


def test_role_defaults_cover_modules_that_are_not_installed(brain):
    """The admin screen lists every module; one missing here read as "on"."""
    roles = features_service.load_features()["roles"]
    assert roles["kid"]["home_assistant"] is False
    assert roles["guest"]["homes"] is False
    assert roles["member"]["home_assistant"] is True


def test_get_effective_disabled_unknown_role_is_a_parent(brain):
    mod_store_service.mark_installed("finance", by="test")
    disabled = features_service.get_effective_disabled("does-not-exist", [], user_name="A")
    assert "finance" not in disabled


def test_get_effective_disabled_reads_the_personal_list_of_an_old_dict(brain):
    """Accounts saved before the Business workspace was removed hold
    {"personal": [...], "business": [...]} — only the personal list applies."""
    mod_store_service.mark_installed("finance", by="test")
    mod_store_service.mark_installed("notes", by="test")
    per_user = {"personal": ["notes"], "business": ["finance"]}
    disabled = features_service.get_effective_disabled("member", per_user, user_name="A")
    assert "notes" in disabled
    assert "finance" not in disabled


def test_per_account_switches_go_both_ways(brain):
    mod_store_service.mark_installed("finance", by="test")
    mod_store_service.mark_installed("notes", by="test")
    kid = features_service.get_effective_disabled(
        "kid", ["notes"], user_name="A", enabled_modules=["finance"]
    )
    assert "finance" not in kid  # switched on over the Kid default
    assert "notes" in kid  # switched off for this account


def test_init_features_marks_the_instance_as_set_up(brain):
    path = brain / "_system" / "features.json"
    assert not path.exists()
    features_service.init_features()
    assert path.exists()
    features_service.init_features()  # no-op the second time


# --- routers/features.py ---------------------------------------------------


def test_get_features_route(brain):
    assert set(get_features(_admin(brain))["roles"]) == {"member", "kid", "guest"}


def test_set_user_feature_role_end_to_end(brain):
    admin = _admin(brain)
    bob = _member(brain)

    set_user_feature_role(bob["id"], FeatureRoleRequest(feature_role="kid"), admin)

    assert auth_service.get_user_by_id(bob["id"])["feature_role"] == "kid"


def test_set_user_feature_role_accepts_parent_and_mismatched_case(brain):
    admin = _admin(brain)
    bob = _member(brain)

    set_user_feature_role(bob["id"], FeatureRoleRequest(feature_role=" Guest "), admin)
    assert auth_service.get_user_by_id(bob["id"])["feature_role"] == "guest"

    set_user_feature_role(bob["id"], FeatureRoleRequest(feature_role="Parent"), admin)
    assert auth_service.get_user_by_id(bob["id"])["feature_role"] == "member"


def test_set_user_feature_role_rejects_unknown_role(brain):
    admin = _admin(brain)
    bob = _member(brain)
    with pytest.raises(HTTPException) as exc:
        set_user_feature_role(bob["id"], FeatureRoleRequest(feature_role="cleaner"), admin)
    assert exc.value.status_code == 400


def test_set_user_feature_role_rejects_self_change(brain):
    admin = _admin(brain)
    with pytest.raises(HTTPException) as exc:
        set_user_feature_role(admin["id"], FeatureRoleRequest(feature_role="member"), admin)
    assert exc.value.status_code == 400


def test_admin_create_user_always_stores_the_family_role(brain):
    """A new account's family role is written down — including "guest". Until
    2026-11-30 a guest's role was skipped on create, and an account with no
    stored role is treated as a Parent, so new guests quietly got full access."""
    from routers.auth import CreateUserRequest, admin_create_user

    admin = _admin(brain)

    guest = admin_create_user(
        CreateUserRequest(email="g@example.com", password="password123", name="Gran"), admin
    )
    assert auth_service.get_user_by_id(guest["id"])["feature_role"] == "guest"

    kid = admin_create_user(
        CreateUserRequest(
            email="k@example.com", password="password123", name="Kiddo", feature_role="Kid"
        ),
        admin,
    )
    assert auth_service.get_user_by_id(kid["id"])["feature_role"] == "kid"


def test_update_user_modules_takes_on_and_off_lists(brain):
    from routers.auth import ModuleAccessRequest, update_user_modules

    admin = _admin(brain)
    bob = _member(brain)
    mod_store_service.mark_installed("finance", by="test")
    mod_store_service.mark_installed("notes", by="test")

    update_user_modules(
        bob["id"],
        ModuleAccessRequest(disabled_modules=["notes"], enabled_modules=["finance"]),
        admin,
    )
    stored = auth_service.get_user_by_id(bob["id"])
    assert stored["disabled_modules"] == ["notes"]
    assert stored["enabled_modules"] == ["finance"]

    with pytest.raises(HTTPException) as exc:
        update_user_modules(
            bob["id"],
            ModuleAccessRequest(disabled_modules=["notes"], enabled_modules=["notes"]),
            admin,
        )
    assert exc.value.status_code == 400
