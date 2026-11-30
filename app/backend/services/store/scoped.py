"""Records that are either Mine or Family: one row per record with a `scope`.

Tasks, events and goals used to live in per-person lists plus one shared
"_household" list. Here every record is a row

    CREATE TABLE <name> (
        id    text PRIMARY KEY,       -- unique across everyone
        owner text NOT NULL,          -- the account that made / owns it
        scope text NOT NULL,          -- 'private' (only the owner) or 'family' (everyone)
        ord   integer NOT NULL,       -- position within its list
        data  jsonb NOT NULL          -- the whole record, as the service uses it
    );

so "share this with the family" is one column changing, and a family record
still knows whose it is.

Code written against the old lists keeps working through the *store name*:
an account name means that person's private records, and FAMILY_STORE (the
old pool name) means every family record. `ScopedDoc` gives the same
read / write / update calls as collection.ListDoc on those store names.
New code should prefer `visible`, `get`, `set_scope` and `owner_of`.
"""

import copy
from typing import Any, Callable

from psycopg import sql

from services import db
from services.store import collection

FAMILY_STORE = "_household"  # the store name old code uses for family records
PRIVATE = "private"
FAMILY = "family"


def scope_of_store(store: str) -> str:
    return FAMILY if store == FAMILY_STORE else PRIVATE


class ScopedCollection:
    def __init__(self, table: str) -> None:
        self.table = table
        self._t = sql.Identifier(table)
        collection.register_scoped(self)

    # -- store-name view (compatible with collection.Collection) ---------------

    def _where(self, store: str) -> tuple[sql.SQL, tuple]:
        if store == FAMILY_STORE:
            return sql.SQL("scope = 'family'"), ()
        return sql.SQL("owner = %s AND scope = 'private'"), (store,)

    def items(self, store: str) -> list[dict[str, Any]]:
        where, params = self._where(store)
        with db.connection() as conn:
            rows = conn.execute(
                sql.SQL("SELECT data FROM {} WHERE {} ORDER BY ord, id").format(self._t, where),
                params,
            ).fetchall()
        return [r["data"] for r in rows]

    def count(self, store: str) -> int:
        where, params = self._where(store)
        with db.connection() as conn:
            row = conn.execute(
                sql.SQL("SELECT count(*) AS n FROM {} WHERE {}").format(self._t, where), params
            ).fetchone()
        return row["n"]

    def exists(self, store: str) -> bool:
        return self.count(store) > 0

    def owners(self) -> list[str]:
        """Every store name with at least one record."""
        with db.connection() as conn:
            rows = conn.execute(
                sql.SQL(
                    "SELECT DISTINCT CASE WHEN scope = 'family' THEN %s ELSE owner END AS store "
                    "FROM {} ORDER BY 1"
                ).format(self._t),
                (FAMILY_STORE,),
            ).fetchall()
        return [r["store"] for r in rows]

    def _family_owner(self, item: dict[str, Any]) -> str:
        """Who a family record belongs to when it arrives through the old
        store name: the person who created it (old pool records say so in
        `created_by`), else nobody in particular."""
        return str(item.get("created_by") or "")

    def update(
        self, store: str, mutate: Callable[[list[dict[str, Any]]], list[dict[str, Any]] | None]
    ) -> list[dict[str, Any]]:
        """Locked read-change-write of one store's list (see Collection.update)."""
        scope = scope_of_store(store)
        with db.transaction() as conn:
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", (self.table, store)
            )
            old = self.items(store)
            working = copy.deepcopy(old)
            result = mutate(working)
            new = working if result is None else result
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
                    owner = store if scope == PRIVATE else self._family_owner(item)
                    conn.execute(
                        sql.SQL(
                            "INSERT INTO {} (id, owner, scope, ord, data) VALUES (%s, %s, %s, %s, %s)"
                        ).format(self._t),
                        (item_id, owner, scope, pos, db.Jsonb(item)),
                    )
                elif prev[0] != pos or prev[1] != item:
                    conn.execute(
                        sql.SQL("UPDATE {} SET ord = %s, data = %s WHERE id = %s").format(self._t),
                        (pos, db.Jsonb(item), item_id),
                    )
            gone = [item_id for item_id in before if item_id not in seen]
            if gone:
                conn.execute(sql.SQL("DELETE FROM {} WHERE id = ANY(%s)").format(self._t), (gone,))
            return new

    def replace(self, store: str, items: list[dict[str, Any]]) -> None:
        self.update(store, lambda _old: items)

    def append(self, store: str, item: dict[str, Any]) -> None:
        self.update(store, lambda items: items + [item])

    def delete_owner(self, owner: str) -> int:
        """Account deletion: the person's private records go. Family records
        they made stay with the family."""
        with db.connection() as conn:
            return conn.execute(
                sql.SQL("DELETE FROM {} WHERE owner = %s AND scope = 'private'").format(self._t),
                (owner,),
            ).rowcount

    # -- record view (what new code uses) ---------------------------------------

    def row(self, item_id: str) -> dict[str, Any] | None:
        """{"owner", "scope", "data"} for one record, whoever's it is."""
        with db.connection() as conn:
            return conn.execute(
                sql.SQL("SELECT owner, scope, data FROM {} WHERE id = %s").format(self._t),
                (str(item_id),),
            ).fetchone()

    def get(self, store: str, item_id: str) -> dict[str, Any] | None:
        """The record if it is in this store's list, else None."""
        where, params = self._where(store)
        with db.connection() as conn:
            row = conn.execute(
                sql.SQL("SELECT data FROM {} WHERE id = %s AND {}").format(self._t, where),
                (str(item_id), *params),
            ).fetchone()
        return row["data"] if row else None

    def visible(self, owner: str) -> list[dict[str, Any]]:
        """Everything this person sees: their private records, then the
        family's, each with "scope" and "owner" added."""
        with db.connection() as conn:
            rows = conn.execute(
                sql.SQL(
                    "SELECT owner, scope, data FROM {} "
                    "WHERE (owner = %s AND scope = 'private') OR scope = 'family' "
                    "ORDER BY scope DESC, ord, id"
                ).format(self._t),
                (owner,),
            ).fetchall()
        return [{**r["data"], "scope": r["scope"], "owner": r["owner"]} for r in rows]

    def set_scope(self, item_id: str, scope: str) -> bool:
        """Make a record Mine or Family. It goes to the end of its new list."""
        if scope not in (PRIVATE, FAMILY):
            raise ValueError("scope must be 'private' or 'family'")
        with db.connection() as conn:
            return (
                conn.execute(
                    sql.SQL(
                        "UPDATE {t} SET scope = %s, ord = COALESCE("
                        "(SELECT max(ord) + 1 FROM {t} o WHERE o.scope = %s "
                        "AND (%s = 'family' OR o.owner = {t}.owner)), 0) "
                        "WHERE id = %s AND scope <> %s"
                    ).format(t=self._t),
                    (scope, scope, scope, str(item_id), scope),
                ).rowcount
                > 0
            )

    def set_owner(self, item_id: str, owner: str) -> bool:
        with db.connection() as conn:
            return (
                conn.execute(
                    sql.SQL("UPDATE {} SET owner = %s WHERE id = %s").format(self._t),
                    (owner, str(item_id)),
                ).rowcount
                > 0
            )


class ScopedDoc:
    """A ScopedCollection seen as the `{key: [records]}` document old code
    reads and writes per store name (same calls as collection.ListDoc)."""

    def __init__(self, table: str, key: str) -> None:
        self.key = key
        self.rows = ScopedCollection(table)

    def items(self, store: str) -> list[dict[str, Any]]:
        return self.rows.items(store)

    def read(self, store: str) -> dict[str, Any]:
        return {self.key: self.rows.items(store)}

    def write(self, store: str, data: dict[str, Any]) -> None:
        self.rows.replace(store, list((data or {}).get(self.key) or []))

    def update(
        self, store: str, mutate: Callable[[dict[str, Any]], dict[str, Any]]
    ) -> dict[str, Any]:
        result: dict[str, Any] = {}

        def _apply(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            nonlocal result
            doc = {self.key: items}
            out = mutate(doc)
            result = doc if out is None else out
            return list(result.get(self.key) or [])

        self.rows.update(store, _apply)
        return result

    def exists(self, store: str) -> bool:
        return self.rows.exists(store)

    def owners(self) -> list[str]:
        return self.rows.owners()
