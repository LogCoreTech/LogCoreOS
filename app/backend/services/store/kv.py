"""Small named settings and state (one JSON value per key).

Replaces the one-file-per-setting JSON under brain/_system/ for values that
are records, not box config or secrets (those stay files).
"""

from typing import Any

from services import db

_MISSING = object()


def get(key: str, default: Any = None) -> Any:
    row = db.fetch_one("SELECT value FROM kv WHERE key = %s", (key,))
    return default if row is None else row["value"]


def set(key: str, value: Any) -> None:  # noqa: A001 — mirrors dict.get/set naming
    db.execute(
        """
        INSERT INTO kv (key, value) VALUES (%s, %s)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
        """,
        (key, db.Jsonb(value)),
    )


def delete(key: str) -> bool:
    return db.execute("DELETE FROM kv WHERE key = %s", (key,)) > 0


def update(key: str, fn, default: Any = _MISSING) -> Any:
    """Read-modify-write one key under a row lock: `fn(old) -> new`. Returns
    the new value. `default` is what `fn` receives when the key is new."""
    with db.transaction():
        # Take the lock even when the row doesn't exist yet.
        db.execute(
            "INSERT INTO kv (key, value) VALUES (%s, 'null'::jsonb) ON CONFLICT (key) DO NOTHING",
            (key,),
        )
        row = db.fetch_one("SELECT value FROM kv WHERE key = %s FOR UPDATE", (key,))
        old = row["value"] if row else None
        if old is None and default is not _MISSING:
            old = default
        new = fn(old)
        db.execute(
            "UPDATE kv SET value = %s, updated_at = now() WHERE key = %s",
            (db.Jsonb(new), key),
        )
        return new
