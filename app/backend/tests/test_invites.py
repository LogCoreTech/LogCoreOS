"""Invite links for every new account (0.13.16): single use, 7-day expiry, revoke, role first, a Guest's scope."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from services import auth_service, helper_sections
from services.store import users as users_store

from .test_helper_accounts import _login, app_client, parent  # noqa: F401  (fixtures)


def _c(app_client):
    return TestClient(app_client.app, base_url="https://testserver")


def _age(user_id, days):
    """Pretend the link was made `days` ago."""
    u = auth_service.get_user_by_id(user_id)
    inv = dict(u["helper_invite"])
    inv["created_at"] = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    inv["expires_at"] = (datetime.now(timezone.utc) - timedelta(days=days) + timedelta(days=helper_sections.INVITE_DAYS)).isoformat()
    users_store.update(user_id, {"helper_invite": inv})


def test_default_expiry_is_seven_days(parent):
    assert helper_sections.INVITE_DAYS == 7
    user, token = helper_sections.create_invited("Aunt Sue", parent, role="member", feature_role="member")
    exp = helper_sections.invite_expires_at(user["helper_invite"])
    assert timedelta(days=6, hours=23) < exp - datetime.now(timezone.utc) <= timedelta(days=7)
    assert "hash" in user["helper_invite"] and token not in str(user)  # only a hash is stored


def test_any_role_signs_up_by_link_once_and_picks_own_name(app_client, parent):
    c = _login(_c(app_client), "mom@example.com", "password123")
    r = c.post("/api/v1/auth/admin/invites", json={"name": "Dad Two", "role": "member", "feature_role": "member"})
    assert r.status_code == 201 and r.json()["invite_path"].startswith("/invite/") and r.json()["expires_at"]
    token = r.json()["invite_path"].rsplit("/", 1)[1]
    pub = _c(app_client)
    assert pub.get(f"/api/v1/auth/helper-invite/{token}").json()["name"] == "Dad Two"
    ok = pub.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "dad@example.com", "password": "password123", "name": "Daniel"})
    assert ok.status_code == 200
    u = auth_service.get_user_by_name("Daniel")
    assert u["role"] == "member" and u["email"] == "dad@example.com"
    # single use
    again = pub.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "x@example.com", "password": "password123"})
    assert again.status_code == 400
    assert pub.get(f"/api/v1/auth/helper-invite/{token}").status_code == 404
    _login(_c(app_client), "dad@example.com", "password123")  # existing flow: the new account signs in


def test_expired_link_is_dead(app_client, parent):
    user, token = helper_sections.create_invited("Late", parent, role="member")
    _age(user["id"], 8)
    pub = _c(app_client)
    assert pub.get(f"/api/v1/auth/helper-invite/{token}").status_code == 404
    assert pub.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "l@example.com", "password": "password123"}).status_code == 400
    _age(user["id"], 6)
    assert pub.get(f"/api/v1/auth/helper-invite/{token}").status_code == 200


def test_old_links_without_expiry_count_from_creation(parent):
    user, token = helper_sections.create_invited("Old", parent, role="guest")
    inv = {"hash": user["helper_invite"]["hash"], "created_at": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(), "by": "Mom"}
    users_store.update(user["id"], {"helper_invite": inv})
    assert helper_sections.find_by_invite(token) is None


def test_revoke_kills_link_and_new_link_replaces(app_client, parent):
    c = _login(_c(app_client), "mom@example.com", "password123")
    r = c.post("/api/v1/auth/admin/invites", json={"name": "Kid Two", "role": "member", "feature_role": "kid"}).json()
    token, uid = r["invite_path"].rsplit("/", 1)[1], r["id"]
    row = next(u for u in c.get("/api/v1/auth/admin/users").json()["users"] if u["id"] == uid)
    assert row["invite_pending"] and row["invite_expires_at"] and "helper_invite" not in row
    assert c.delete(f"/api/v1/auth/admin/users/{uid}/invite").status_code == 200
    assert _c(app_client).get(f"/api/v1/auth/helper-invite/{token}").status_code == 404
    row = next(u for u in c.get("/api/v1/auth/admin/users").json()["users"] if u["id"] == uid)
    assert not row["invite_pending"]
    t2 = c.post(f"/api/v1/auth/admin/helpers/{uid}/invite").json()["invite_path"].rsplit("/", 1)[1]
    assert t2 != token and _c(app_client).get(f"/api/v1/auth/helper-invite/{t2}").status_code == 200


def test_cannot_invite_over_a_signed_in_account(parent):
    other = auth_service.create_user("kid@example.com", "password123", "Kid", role="member")
    with pytest.raises(ValueError):
        helper_sections.new_invite(other["id"], parent)  # no password-reset-by-link on a live parent/kid account
    with pytest.raises(ValueError):
        helper_sections.revoke_invite(other["id"])


def test_only_a_parent_can_make_or_cancel_links(app_client, parent):
    kid = auth_service.create_user("kid@example.com", "password123", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    k = _login(_c(app_client), "kid@example.com", "password123")
    assert k.post("/api/v1/auth/admin/invites", json={"name": "Z", "role": "member"}).status_code == 403
    assert k.delete(f"/api/v1/auth/admin/users/{kid['id']}/invite").status_code == 403


def test_guest_invite_scope_is_exactly_what_was_ticked(app_client, parent):
    c = _login(_c(app_client), "mom@example.com", "password123")
    r = c.post("/api/v1/auth/admin/invites", json={"name": "Nana", "role": "guest", "sections": ["baby_care", "health"], "members": ["baby"]}).json()
    u = auth_service.get_user_by_id(r["id"])
    assert u["role"] == "guest" and u["feature_role"] == "guest"
    assert u["helper_sections"] == ["baby_care", "health"] and u["helper_health_members"] == ["baby"]
    # bad picks are refused and leave no half-made account
    bad = c.post("/api/v1/auth/admin/invites", json={"name": "Bad One", "role": "guest", "sections": ["food"]})
    assert bad.status_code == 400 and auth_service.get_user_by_name("Bad One") is None
    bad = c.post("/api/v1/auth/admin/invites", json={"name": "Bad Two", "role": "guest", "sections": ["health"], "members": ["nobody"]})
    assert bad.status_code == 400 and auth_service.get_user_by_name("Bad Two") is None
    # signed up, the guest reaches only the ticked routes
    token = r["invite_path"].rsplit("/", 1)[1]
    assert _c(app_client).post(f"/api/v1/auth/helper-invite/{token}", json={"email": "nana@example.com", "password": "password123"}).status_code == 200
    g = _login(_c(app_client), "nana@example.com", "password123")
    assert g.get("/api/v1/daily/baby").status_code != 403
    assert g.get("/api/v1/today").status_code == 403
    assert g.get("/api/v1/auth/admin/users").status_code == 403
    assert g.post("/api/v1/auth/admin/invites", json={"name": "Evil", "role": "admin"}).status_code == 403


def test_guest_with_nothing_ticked_sees_nothing(app_client, parent):
    user, token = helper_sections.create_invited("Blank", parent, role="guest", sections=[], members=[])
    assert helper_sections.sections_of(auth_service.get_user_by_id(user["id"])) == []


def test_taken_name_and_bad_name_refused(app_client, parent):
    helper_sections.create_invited("Taken Name", parent, role="member")
    with pytest.raises(ValueError):
        helper_sections.create_invited("Taken Name", parent, role="member")
    user, token = helper_sections.create_invited("Fresh", parent, role="member")
    with pytest.raises(ValueError):
        helper_sections.accept_invite(token, "f@example.com", "password123", name="Taken Name")
    with pytest.raises(ValueError):
        helper_sections.accept_invite(token, "f@example.com", "password123", name="<script>")
