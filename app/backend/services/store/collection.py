"""A list of records per owner: the database form of one JSON list file.

Most record families were a JSON file per person holding a list of dicts, each
with an "id", changed by "read the list, change it, write it back" under a
lock. A Collection keeps that contract on a table

    CREATE TABLE <name> (
        owner text NOT NULL,          -- account name, or a shared store ("_household")
        id    text NOT NULL,
        ord   integer NOT NULL,       -- position in the list
        data  jsonb NOT NULL,         -- the whole record, as the service uses it
        PRIMARY KEY (owner, id)
    );

so a service moves over line for line:

    read_json(path, default={"tasks": []})["tasks"]   ->  TASKS.items(owner)
    update_json(path, mutate, default=...)            ->  TASKS.update(owner, mutate)

`update` holds a per-owner lock for the whole read-change-write, and writes
back only the rows that changed. Later stages add real columns (scope, owner
ids, dates) next to `data` as the design needs them.
"""

import copy
from typing import Any, Callable

from psycopg import sql

from services import db

_registry: list["Collection"] = []


class Collection:
    def __init__(self, table: str) -> None:
        self.table = table
        self._t = sql.Identifier(table)
        _registry.append(self)

    # -- reading -------------------------------------------------------------

    def items(self, owner: str) -> list[dict[str, Any]]:
        with db.connection() as conn:
            rows = conn.execute(
                sql.SQL("SELECT data FROM {} WHERE owner = %s ORDER BY ord, id").format(self._t),
                (owner,),
            ).fetchall()
        return [r["data"] for r in rows]

    def get(self, owner: str, item_id: str) -> dict[str, Any] | None:
        with db.connection() as conn:
            row = conn.execute(
                sql.SQL("SELECT data FROM {} WHERE owner = %s AND id = %s").format(self._t),
                (owner, str(item_id)),
            ).fetchone()
        return row["data"] if row else None

    def count(self, owner: str) -> int:
        with db.connection() as conn:
            row = conn.execute(
                sql.SQL("SELECT count(*) AS n FROM {} WHERE owner = %s").format(self._t),
                (owner,),
            ).fetchone()
        return row["n"]

    def owners(self) -> list[str]:
        """Every owner with at least one record."""
        with db.connection() as conn:
            rows = conn.execute(
                sql.SQL("SELECT DISTINCT owner FROM {} ORDER BY owner").format(self._t)
            ).fetchall()
        return [r["owner"] for r in rows]

    # -- writing -------------------------------------------------------------

    def _lock(self, conn, owner: str) -> None:
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", (self.table, owner)
        )

    def _write_diff(self, conn, owner: str, old: list[dict], new: list[dict]) -> None:
        before = {str(item["id"]): (pos, item) for pos, item in enumerate(old)}
        seen: set[str] = set()
        for pos, item in enumerate(new):
            if not isinstance(item, dict) or item.get("id") in (None, ""):
                raise ValueError(f"{self.table}: every record needs an 'id'")
            item_id = str(item["id"])
            if item_id in seen:
                raise ValueError(f"{self.table}: two records with id {item_id!r}")
            seen.add(item_id)
            prev = before.get(item_id)
            if prev is None:
                conn.execute(
                    sql.SQL("INSERT INTO {} (owner, id, ord, data) VALUES (%s, %s, %s, %s)").format(
                        self._t
                    ),
                    (owner, item_id, pos, db.Jsonb(item)),
                )
            elif prev[0] != pos or prev[1] != item:
                conn.execute(
                    sql.SQL(
                        "UPDATE {} SET ord = %s, data = %s WHERE owner = %s AND id = %s"
                    ).format(self._t),
                    (pos, db.Jsonb(item), owner, item_id),
                )
        gone = [item_id for item_id in before if item_id not in seen]
        if gone:
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE owner = %s AND id = ANY(%s)").format(self._t),
                (owner, gone),
            )

    def update(
        self, owner: str, mutate: Callable[[list[dict[str, Any]]], list[dict[str, Any]] | None]
    ) -> list[dict[str, Any]]:
        """Locked read-change-write of one owner's list. `mutate(items)` may
        change the list in place or return a new one; the result is stored and
        returned."""
        with db.transaction() as conn:
            self._lock(conn, owner)
            old = self.items(owner)
            working = copy.deepcopy(old)
            result = mutate(working)
            new = working if result is None else result
            self._write_diff(conn, owner, old, new)
            return new

    def replace(self, owner: str, items: list[dict[str, Any]]) -> None:
        """Make the owner's list exactly `items` (the database form of
        write_json on the list file)."""
        self.update(owner, lambda _old: items)

    def append(self, owner: str, item: dict[str, Any]) -> None:
        self.update(owner, lambda items: items + [item])

    def delete_owner(self, owner: str) -> int:
        with db.connection() as conn:
            return conn.execute(
                sql.SQL("DELETE FROM {} WHERE owner = %s").format(self._t), (owner,)
            ).rowcount


def all_collections() -> list[Collection]:
    return list(_registry)


def delete_owner_everywhere(owner: str) -> None:
    """Remove one owner's records from every collection (account deletion)."""
    with db.transaction():
        for coll in _registry:
            coll.delete_owner(owner)
