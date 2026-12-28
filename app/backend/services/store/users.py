"""Accounts (the `users` table; was brain/_system/auth.json).

A user is the same dict the app has always passed around: id, email, name,
role, hashed_password, timezone, created_at and whatever settings were added
since. The whole dict is stored in `data`; id / name / email / role are copied
into their own columns for lookups and the unique rules.
"""

from typing import Any

import psycopg

from services import db


# The whole family app runs on one clock (owner, 2026-12-28). Whatever timezone
# an account has stored, every read returns this one and writes of it are dropped.
FAMILY_TIMEZONE = "America/Chicago"


def _fam(user: dict[str, Any] | None) -> dict[str, Any] | None:
    if user is not None:
        user["timezone"] = FAMILY_TIMEZONE
    return user


class DuplicateUser(ValueError):
    """Email or name already taken. `.field` is "email" or "name"."""

    def __init__(self, field: str) -> None:
        super().__init__(f"{field} already in use")
        self.field = field


def _raise_duplicate(exc: psycopg.errors.UniqueViolation) -> None:
    constraint = exc.diag.constraint_name or ""
    raise DuplicateUser("name" if "name" in constraint else "email") from exc


def list_all() -> list[dict[str, Any]]:
    return [_fam(r["data"]) for r in db.fetch_all("SELECT data FROM users ORDER BY ord")]


def get(user_id: str) -> dict[str, Any] | None:
    row = db.fetch_one("SELECT data FROM users WHERE id = %s", (user_id,))
    return _fam(row["data"]) if row else None


def get_by_email(email: str) -> dict[str, Any] | None:
    row = db.fetch_one("SELECT data FROM users WHERE lower(email) = lower(%s)", (email,))
    return _fam(row["data"]) if row else None


def get_by_name(name: str) -> dict[str, Any] | None:
    row = db.fetch_one("SELECT data FROM users WHERE name = %s", (name,))
    return _fam(row["data"]) if row else None


def count(role: str | None = None) -> int:
    if role is None:
        return db.fetch_val("SELECT count(*) FROM users")
    return db.fetch_val("SELECT count(*) FROM users WHERE role = %s", (role,))


def insert(user: dict[str, Any]) -> None:
    user = {**user, "timezone": FAMILY_TIMEZONE}
    try:
        db.execute(
            "INSERT INTO users (id, name, email, role, data) VALUES (%s, %s, %s, %s, %s)",
            (user["id"], user["name"], user["email"], user["role"], db.Jsonb(user)),
        )
    except psycopg.errors.UniqueViolation as exc:
        _raise_duplicate(exc)


def update(user_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Merge `updates` into one account (like dict.update) in a single
    statement, so concurrent updates to different fields both land. Returns
    the account after the change, or None if there is no such account."""
    updates = {k: v for k, v in updates.items() if k != "timezone"}
    if not updates:
        return get(user_id)
    try:
        row = db.fetch_one(
            """
            UPDATE users
               SET data  = data || %(patch)s,
                   name  = (data || %(patch)s) ->> 'name',
                   email = (data || %(patch)s) ->> 'email',
                   role  = (data || %(patch)s) ->> 'role'
             WHERE id = %(id)s
         RETURNING data
            """,
            {"patch": db.Jsonb(updates), "id": user_id},
        )
    except psycopg.errors.UniqueViolation as exc:
        _raise_duplicate(exc)
    return _fam(row["data"]) if row else None


def delete(user_id: str) -> bool:
    return db.execute("DELETE FROM users WHERE id = %s", (user_id,)) > 0


# -- signed-out session tokens -------------------------------------------------


def revoke_token(jti: str, expires_at) -> None:
    db.execute(
        "INSERT INTO revoked_tokens (jti, expires_at) VALUES (%s, %s) ON CONFLICT (jti) DO NOTHING",
        (jti, expires_at),
    )


def is_token_revoked(jti: str) -> bool:
    return db.fetch_one("SELECT 1 FROM revoked_tokens WHERE jti = %s", (jti,)) is not None


def purge_expired_tokens() -> int:
    return db.execute("DELETE FROM revoked_tokens WHERE expires_at <= now()")
