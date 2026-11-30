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
    """`keyed=False` is for append-style logs whose entries have no stable,
    unique id (a task can be archived twice): rows are then identified by
    their position only."""

    def __init__(self, table: str, keyed: bool = True) -> None:
        self.table = table
        self.keyed = keyed
        self._t = sql.Identifier(table)
        _registry.append(self)

    def _row_key(self, pos: int, item: dict[str, Any]) -> str:
        """The row's id column. A record without an "id" (or any record in an
        unkeyed collection) is stored under its position; the "#" keeps that
        from ever colliding with a real id."""
        if self.keyed and item.get("id") not in (None, ""):
            return str(item["id"])
        return f"#{pos:09d}"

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
        before = {self._row_key(pos, item): (pos, item) for pos, item in enumerate(old)}
        seen: set[str] = set()
        for pos, item in enumerate(new):
            if not isinstance(item, dict):
                raise ValueError(f"{self.table}: every record must be an object")
            key = self._row_key(pos, item)
            if key in seen:
                raise ValueError(f"{self.table}: two records with id {key!r}")
            seen.add(key)
            prev = before.get(key)
            if prev is None:
                conn.execute(
                    sql.SQL("INSERT INTO {} (owner, id, ord, data) VALUES (%s, %s, %s, %s)").format(
                        self._t
                    ),
                    (owner, key, pos, db.Jsonb(item)),
                )
            elif prev[0] != pos or prev[1] != item:
                conn.execute(
                    sql.SQL(
                        "UPDATE {} SET ord = %s, data = %s WHERE owner = %s AND id = %s"
                    ).format(self._t),
                    (pos, db.Jsonb(item), owner, key),
                )
        gone = [key for key in before if key not in seen]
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

    def extend(self, owner: str, new_items: list[dict[str, Any]]) -> None:
        self.update(owner, lambda items: items + list(new_items))

    def exists(self, owner: str) -> bool:
        """True when the owner has at least one record."""
        return self.count(owner) > 0

    def delete_owner(self, owner: str) -> int:
        with db.connection() as conn:
            return conn.execute(
                sql.SQL("DELETE FROM {} WHERE owner = %s").format(self._t), (owner,)
            ).rowcount


_scoped_registry: list[Any] = []


def register_scoped(coll: Any) -> None:
    """Called by store/scoped.py's ScopedCollection (kept here so account
    deletion sweeps both kinds without an import cycle)."""
    _scoped_registry.append(coll)


def all_collections() -> list[Any]:
    return list(_registry) + list(_scoped_registry)


def delete_owner_everywhere(owner: str) -> None:
    """Remove one owner's records from every collection (account deletion).
    Scoped collections drop the person's private records only: what they
    shared with the family stays."""
    with db.transaction():
        for coll in all_collections():
            coll.delete_owner(owner)


class ListDoc:
    """A Collection seen as the JSON document it used to be: `{key: [records]}`.

    Lets code written against a list file move over without reshaping its
    mutate functions:

        TASKS.read(u)            -> TASKS.read(u)
        TASKS.update(u, mutate)  -> TASKS.update(u, mutate)
        TASKS.write(u, data)                            -> TASKS.write(u, data)
    """

    def __init__(self, table: str, key: str, keyed: bool = True) -> None:
        self.key = key
        self.rows = Collection(table, keyed=keyed)

    def items(self, owner: str) -> list[dict[str, Any]]:
        return self.rows.items(owner)

    def read(self, owner: str) -> dict[str, Any]:
        return {self.key: self.rows.items(owner)}

    def write(self, owner: str, data: dict[str, Any]) -> None:
        self.rows.replace(owner, list((data or {}).get(self.key) or []))

    def update(
        self, owner: str, mutate: Callable[[dict[str, Any]], dict[str, Any]]
    ) -> dict[str, Any]:
        """Locked read-change-write; `mutate(doc)` returns the document to
        store (as update_json's mutate does)."""
        result: dict[str, Any] = {}

        def _apply(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            nonlocal result
            doc = {self.key: items}
            out = mutate(doc)
            result = doc if out is None else out
            return list(result.get(self.key) or [])

        self.rows.update(owner, _apply)
        return result

    def exists(self, owner: str) -> bool:
        return self.rows.exists(owner)

    def owners(self) -> list[str]:
        return self.rows.owners()
