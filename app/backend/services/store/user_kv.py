"""Small named settings and state per person (one JSON value per owner + key).

Replaces the single JSON files that sat in a user's Brain folder. `owner` is
the account's name, or a shared store such as "_household". Same shape as
store/kv.py, with the owner in front.
"""

import copy
from typing import Any, Callable

from services import db

_MISSING = object()


def get(owner: str, key: str, default: Any = None) -> Any:
    row = db.fetch_one("SELECT value FROM user_kv WHERE owner = %s AND key = %s", (owner, key))
    if row is None or row["value"] is None:
        return copy.deepcopy(default)
    return row["value"]


def has(owner: str, key: str) -> bool:
    return (
        db.fetch_one("SELECT 1 FROM user_kv WHERE owner = %s AND key = %s", (owner, key))
        is not None
    )


def set(owner: str, key: str, value: Any) -> None:  # noqa: A001
    db.execute(
        """
        INSERT INTO user_kv (owner, key, value) VALUES (%s, %s, %s)
        ON CONFLICT (owner, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
        """,
        (owner, key, db.Jsonb(value)),
    )


def delete(owner: str, key: str) -> bool:
    return db.execute("DELETE FROM user_kv WHERE owner = %s AND key = %s", (owner, key)) > 0


def update(owner: str, key: str, mutate: Callable[[Any], Any], default: Any = _MISSING) -> Any:
    """Read-modify-write under a row lock; see store/kv.py's update()."""
    with db.transaction():
        db.execute(
            "INSERT INTO user_kv (owner, key, value) VALUES (%s, %s, 'null'::jsonb) "
            "ON CONFLICT (owner, key) DO NOTHING",
            (owner, key),
        )
        row = db.fetch_one(
            "SELECT value FROM user_kv WHERE owner = %s AND key = %s FOR UPDATE", (owner, key)
        )
        current = row["value"] if row else None
        if current is None and default is not _MISSING:
            current = copy.deepcopy(default)
        new = mutate(current)
        db.execute(
            "UPDATE user_kv SET value = %s, updated_at = now() WHERE owner = %s AND key = %s",
            (db.Jsonb(new), owner, key),
        )
        return new


def owners(key: str) -> list[str]:
    """Every owner that has this key."""
    rows = db.fetch_all("SELECT owner FROM user_kv WHERE key = %s ORDER BY owner", (key,))
    return [r["owner"] for r in rows]


def delete_owner(owner: str) -> int:
    """Remove everything stored for one owner (account deletion)."""
    return db.execute("DELETE FROM user_kv WHERE owner = %s", (owner,))
