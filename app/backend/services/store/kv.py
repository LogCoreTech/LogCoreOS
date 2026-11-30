"""Small named settings and state for the whole instance (one JSON value per key).

Replaces the one-file-per-setting JSON under brain/_system/ for values that
are records, not box config or secrets (those stay files). The functions
mirror file_service's read_json / write_json / update_json so a service moves
over line for line.
"""

import copy
from typing import Any, Callable

from services import db

_MISSING = object()


def get(key: str, default: Any = None) -> Any:
    row = db.fetch_one("SELECT value FROM kv WHERE key = %s", (key,))
    if row is None or row["value"] is None:
        return copy.deepcopy(default)
    return row["value"]


def set(key: str, value: Any) -> None:  # noqa: A001 — reads as kv.set(...)
    db.execute(
        """
        INSERT INTO kv (key, value) VALUES (%s, %s)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
        """,
        (key, db.Jsonb(value)),
    )


def delete(key: str) -> bool:
    return db.execute("DELETE FROM kv WHERE key = %s", (key,)) > 0


def update(key: str, mutate: Callable[[Any], Any], default: Any = _MISSING) -> Any:
    """Read-modify-write one key under a row lock, so two writers can't lose
    each other's change. `mutate(current)` gets the stored value (or a copy of
    `default` when the key is new) and returns the value to store, which is
    also returned here."""
    with db.transaction():
        # Create the row first so there is something to lock.
        db.execute(
            "INSERT INTO kv (key, value) VALUES (%s, 'null'::jsonb) ON CONFLICT (key) DO NOTHING",
            (key,),
        )
        row = db.fetch_one("SELECT value FROM kv WHERE key = %s FOR UPDATE", (key,))
        current = row["value"] if row else None
        if current is None and default is not _MISSING:
            current = copy.deepcopy(default)
        new = mutate(current)
        db.execute(
            "UPDATE kv SET value = %s, updated_at = now() WHERE key = %s",
            (db.Jsonb(new), key),
        )
        return new
