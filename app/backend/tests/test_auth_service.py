"""Tests for auth_service — user creation, authentication, token operations."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from services import auth_service


@pytest.fixture(autouse=True)
def reset_auth(brain):
    """Each test gets a fresh brain directory with no users."""
    yield
    # Clear in-memory revocation set + login-lockout state between tests
    auth_service._failed_logins.clear()


def test_create_and_retrieve_user(brain):
    user = auth_service.create_user("test@example.com", "password123", "Test User", role="admin")
    assert user["email"] == "test@example.com"
    assert user["name"] == "Test User"
    assert user["role"] == "admin"


def test_email_normalized_to_lowercase(brain):
    auth_service.create_user("USER@EXAMPLE.COM", "password123", "Alice")
    found = auth_service.get_user_by_email("user@example.com")
    assert found is not None
    assert found["email"] == "user@example.com"


def test_duplicate_email_raises(brain):
    auth_service.create_user("dupe@example.com", "password123", "First")
    with pytest.raises(ValueError, match="already registered"):
        auth_service.create_user("dupe@example.com", "password456", "Second")


def test_duplicate_email_case_insensitive(brain):
    auth_service.create_user("dupe@example.com", "password123", "First")
    with pytest.raises(ValueError, match="already registered"):
        auth_service.create_user("DUPE@EXAMPLE.COM", "password456", "Second")


def test_second_user_is_member(brain):
    auth_service.create_user("admin@example.com", "password123", "Admin", role="admin")
    member = auth_service.create_user("member@example.com", "password123", "Member")
    assert member["role"] == "member"


def test_invalid_name_raises(brain):
    with pytest.raises(ValueError):
        auth_service.create_user("x@example.com", "password123", "../../etc/passwd")


def test_authenticate_success(brain):
    auth_service.create_user("auth@example.com", "mypassword", "Auth User")
    user = auth_service.authenticate("auth@example.com", "mypassword")
    assert user is not None
    assert user["email"] == "auth@example.com"


def test_authenticate_wrong_password(brain):
    auth_service.create_user("auth@example.com", "mypassword", "Auth User")
    assert auth_service.authenticate("auth@example.com", "wrongpassword") is None


def test_authenticate_unknown_email(brain):
    assert auth_service.authenticate("nobody@example.com", "password") is None


def test_authenticate_unknown_email_still_runs_bcrypt(brain, monkeypatch):
    """Constant-time login: an unknown email must still trigger a bcrypt verify
    (against the dummy hash) so response timing can't be used to enumerate users."""
    calls: list[str] = []
    real_verify = auth_service.verify_password

    def _spy(plain, hashed):
        calls.append(hashed)
        return real_verify(plain, hashed)

    monkeypatch.setattr(auth_service, "verify_password", _spy)
    assert auth_service.authenticate("nobody@example.com", "password") is None
    assert calls == [auth_service._DUMMY_HASH]


def test_token_round_trip(brain):
    user = auth_service.create_user("tok@example.com", "password123", "Token User")
    token = auth_service.create_token(user)
    payload = auth_service.decode_token(token)
    assert payload is not None
    assert payload["sub"] == user["id"]


def test_revoked_token_rejected(brain):
    user = auth_service.create_user("rev@example.com", "password123", "Rev User")
    token = auth_service.create_token(user)
    payload = auth_service.decode_token(token)
    jti = payload["jti"]
    auth_service.revoke_token(jti)
    assert auth_service.decode_token(token) is None


def test_update_user(brain):
    user = auth_service.create_user("upd@example.com", "password123", "Update User")
    updated = auth_service.update_user(user["id"], {"role": "admin"})
    assert updated["role"] == "admin"
    refetched = auth_service.get_user_by_id(user["id"])
    assert refetched["role"] == "admin"


def test_system_settings_persist(brain):
    auth_service.update_system_settings({"session_minutes": 1440})
    settings = auth_service.get_system_settings()
    assert settings["session_minutes"] == 1440


# --- Account-scoped login lockout -------------------------------------------


def test_login_attempt_success(brain):
    auth_service.create_user("lock@example.com", "rightpass", "Lock User")
    user, remaining = auth_service.login_attempt("lock@example.com", "rightpass")
    assert remaining == 0
    assert user is not None and user["email"] == "lock@example.com"


def test_login_attempt_bad_password_records_failure(brain):
    auth_service.create_user("lock@example.com", "rightpass", "Lock User")
    user, remaining = auth_service.login_attempt("lock@example.com", "nope")
    assert user is None and remaining == 0
    assert len(auth_service._failed_logins["lock@example.com"]) == 1


def test_account_locks_after_threshold(brain):
    auth_service.create_user("lock@example.com", "rightpass", "Lock User")
    for _ in range(auth_service._LOCKOUT_THRESHOLD):
        user, remaining = auth_service.login_attempt("lock@example.com", "wrong")
        assert user is None
    # Next attempt is refused with a positive cooldown, even with the RIGHT password
    user, remaining = auth_service.login_attempt("lock@example.com", "rightpass")
    assert user is None
    assert remaining > 0


def test_lockout_is_case_insensitive_on_email(brain):
    auth_service.create_user("lock@example.com", "rightpass", "Lock User")
    for _ in range(auth_service._LOCKOUT_THRESHOLD):
        auth_service.login_attempt("LOCK@EXAMPLE.COM", "wrong")
    assert auth_service.account_lock_remaining("lock@example.com") > 0


def test_successful_login_clears_failure_counter(brain):
    auth_service.create_user("lock@example.com", "rightpass", "Lock User")
    for _ in range(auth_service._LOCKOUT_THRESHOLD - 1):
        auth_service.login_attempt("lock@example.com", "wrong")
    # One short of the threshold, a success resets the counter to empty
    user, remaining = auth_service.login_attempt("lock@example.com", "rightpass")
    assert user is not None and remaining == 0
    assert "lock@example.com" not in auth_service._failed_logins


def test_lock_remaining_zero_when_no_failures(brain):
    assert auth_service.account_lock_remaining("nobody@example.com") == 0


# ---------------------------------------------------------------------------
# update_user_role / delete_user — race-safety (fixed 2026-09-07)
# ---------------------------------------------------------------------------


def test_concurrent_role_changes_all_land(brain):
    """N writers each changing a DIFFERENT account at once: none may be lost.
    (As one JSON file this needed a lock around every writer; each change is
    now a single UPDATE on its own row.)"""
    import threading

    users = [
        auth_service.create_user(f"user{i}@example.com", "password1", f"User{i}") for i in range(20)
    ]

    threads = [
        threading.Thread(target=auth_service.update_user_role, args=(u["id"], "admin"))
        for u in users
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    reloaded = {u["id"]: u["role"] for u in auth_service.all_users()}
    assert all(reloaded[u["id"]] == "admin" for u in users)


def test_concurrent_updates_to_one_account_keep_both_fields(brain):
    """Two settings saved for the same account at the same moment must both
    survive (the old read-change-write of the whole file could drop one)."""
    import threading

    user = auth_service.create_user("solo@example.com", "password1", "Solo")
    fields = [{f"setting_{i}": i} for i in range(20)]
    threads = [
        threading.Thread(target=auth_service.update_user, args=(user["id"], f)) for f in fields
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    stored = auth_service.get_user_by_id(user["id"])
    assert all(stored[f"setting_{i}"] == i for i in range(20))


def test_concurrent_deletes_all_land(brain):
    import threading

    users = [
        auth_service.create_user(f"user{i}@example.com", "password1", f"User{i}") for i in range(20)
    ]

    threads = [threading.Thread(target=auth_service.delete_user, args=(u["id"],)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert auth_service.all_users() == []


def test_names_are_unique(brain):
    """Two accounts with one name would share one Brain folder."""
    auth_service.create_user("a@example.com", "password1", "Sam")
    with pytest.raises(ValueError, match="name is already taken"):
        auth_service.create_user("b@example.com", "password1", "Sam")


def test_update_user_keeps_lookup_columns_in_step(brain):
    user = auth_service.create_user("old@example.com", "password1", "Pat")
    auth_service.update_user(user["id"], {"email": "new@example.com", "role": "admin"})
    assert auth_service.get_user_by_email("new@example.com")["id"] == user["id"]
    assert auth_service.get_user_by_email("old@example.com") is None
    assert auth_service.admin_count() == 1


def test_change_email_refuses_a_taken_address(brain):
    auth_service.create_user("taken@example.com", "password1", "One")
    two = auth_service.create_user("two@example.com", "password1", "Two")
    with pytest.raises(ValueError, match="Email already in use"):
        auth_service.change_email(two["id"], "Taken@Example.com")


def test_revoked_token_is_remembered_and_expired_ones_are_forgotten(brain):
    import time

    auth_service.revoke_token("live-jti", exp=int(time.time()) + 3600)
    auth_service.revoke_token("old-jti", exp=int(time.time()) - 10)
    auth_service.revoke_token("no-exp-jti")
    assert auth_service.is_revoked("live-jti") and auth_service.is_revoked("no-exp-jti")
    assert auth_service.cleanup_revoked_jtis() == 1
    assert not auth_service.is_revoked("old-jti")
    assert auth_service.is_revoked("live-jti")


def test_delete_user_removes_everything_stored_under_the_name(brain):
    from services import presence_service

    gone = auth_service.create_user("gone@example.com", "password1", "Gone")
    stays = auth_service.create_user("stays@example.com", "password1", "Stays")
    presence_service.record_presence("Gone")
    presence_service.record_presence("Stays")

    auth_service.delete_user(gone["id"])

    assert presence_service.last_seen_iso("Gone") is None
    assert presence_service.last_seen_iso("Stays") is not None
    assert [u["id"] for u in auth_service.all_users()] == [stays["id"]]
    with pytest.raises(ValueError, match="User not found"):
        auth_service.delete_user(gone["id"])


def test_everyone_is_on_family_timezone():
    """One clock for the family (owner 2026-12-28): a UTC or unset zone, or a
    stored other zone, still reads as America/Chicago, and writes can't change it."""
    ann = auth_service.create_user("a@example.com", "password123", "Ann")
    assert ann["timezone"] == "America/Chicago"
    assert auth_service.get_user_timezone("Ann") == "America/Chicago"
    nina = auth_service.create_user("n@example.com", "password123", "Nina", timezone="Europe/London")
    assert auth_service.get_user_by_name("Nina")["timezone"] == "America/Chicago"
    # a row stored with UTC or no zone at all (old accounts) still reads as Chicago
    from services import db
    db.execute("UPDATE users SET data = data || '{\"timezone\": \"UTC\"}'::jsonb WHERE name = 'Ann'")
    db.execute("UPDATE users SET data = data - 'timezone' WHERE name = 'Nina'")
    assert auth_service.get_user_by_name("Ann")["timezone"] == "America/Chicago"
    assert auth_service.get_user_by_name("Nina")["timezone"] == "America/Chicago"
    assert auth_service.get_user_timezone("Nobody") == "America/Chicago"
    out = auth_service.update_user(ann["id"], {"timezone": "Asia/Tokyo"})
    assert out["timezone"] == "America/Chicago"
    assert db.fetch_val("SELECT data ->> 'timezone' FROM users WHERE name = 'Ann'") == "UTC"
