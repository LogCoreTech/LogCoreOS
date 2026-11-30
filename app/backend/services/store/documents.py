"""The index of markdown documents (the `documents` table).

The file on disk is the source of truth for a document's text. A row here
adds what the file can't hold: a stable id, Mine or Family, tags, archived,
and a search index. Rows are addressed the way the files are: by kind, the
USERS/<store>/ folder they live in, and their path inside that kind's folder.

Kinds: "note" and "folder" (Notes), "journal" (path = the date); "library",
"profile" and "memory" arrive with their own stages.
"""

import uuid
from typing import Any

from services import db
from services.store.scoped import FAMILY_STORE

_FIELDS = (
    "id, kind, store, path, owner, scope, title, tags, archived, journal_date, person_id, "
    "status, meta, size, mtime"
)


def _defaults(store: str) -> tuple[str, str]:
    """(owner, scope) for a document first seen in this store."""
    if store == FAMILY_STORE:
        return "", "family"
    return store, "private"


def index_file(
    kind: str,
    store: str,
    path: str,
    *,
    title: str,
    body: str = "",
    size: int | None = None,
    mtime: float | None = None,
    meta: dict[str, Any] | None = None,
    journal_date: str | None = None,
    owner: str | None = None,
    status: str | None = None,
) -> str:
    """Create or refresh the row for one file. Tags, scope, archived and the
    id of an existing row are kept. Returns the document's id."""
    default_owner, scope = _defaults(store)
    row = db.fetch_one(
        """
        INSERT INTO documents
            (id, kind, store, path, owner, scope, title, meta, size, mtime, journal_date, status,
             tsv)
        VALUES
            (%(id)s, %(kind)s, %(store)s, %(path)s, %(owner)s, %(scope)s, %(title)s, %(meta)s,
             %(size)s, %(mtime)s, %(journal_date)s, %(status)s,
             to_tsvector('simple', %(title)s || ' ' || %(body)s))
        ON CONFLICT (kind, store, path) DO UPDATE SET
            title = EXCLUDED.title, meta = EXCLUDED.meta, size = EXCLUDED.size,
            mtime = EXCLUDED.mtime, journal_date = EXCLUDED.journal_date,
            status = EXCLUDED.status, tsv = EXCLUDED.tsv, indexed_at = now()
        RETURNING id
        """,
        {
            "id": str(uuid.uuid4()),
            "kind": kind,
            "store": store,
            "path": path,
            "owner": default_owner if owner is None else owner,
            "scope": scope,
            "title": title,
            "meta": db.Jsonb(meta or {}),
            "size": size,
            "mtime": mtime,
            "journal_date": journal_date,
            "status": status,
            # The search index needs text only, and a bounded amount of it.
            "body": body[:200_000],
        },
    )
    return row["id"]


def get(kind: str, store: str, path: str) -> dict[str, Any] | None:
    return db.fetch_one(
        f"SELECT {_FIELDS} FROM documents WHERE kind = %s AND store = %s AND path = %s",
        (kind, store, path),
    )


def rows(store: str, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
    return db.fetch_all(
        f"SELECT {_FIELDS} FROM documents WHERE store = %s AND kind = ANY(%s) ORDER BY path",
        (store, list(kinds)),
    )


def _ensure(kind: str, store: str, path: str) -> None:
    """A bare row for something that has no file of its own to index (a
    folder), or whose file hasn't been indexed yet."""
    owner, scope = _defaults(store)
    db.execute(
        """
        INSERT INTO documents (id, kind, store, path, owner, scope, title)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (kind, store, path) DO NOTHING
        """,
        (str(uuid.uuid4()), kind, store, path, owner, scope, path.rsplit("/", 1)[-1]),
    )


def set_tags(kind: str, store: str, path: str, tags: list[str]) -> None:
    with db.transaction():
        _ensure(kind, store, path)
        db.execute(
            "UPDATE documents SET tags = %s WHERE kind = %s AND store = %s AND path = %s",
            (db.Jsonb(tags), kind, store, path),
        )


def set_archived(kind: str, store: str, path: str, archived: bool) -> None:
    with db.transaction():
        _ensure(kind, store, path)
        db.execute(
            "UPDATE documents SET archived = %s WHERE kind = %s AND store = %s AND path = %s",
            (archived, kind, store, path),
        )


def set_scope(kind: str, store: str, path: str, scope: str) -> int:
    return db.execute(
        "UPDATE documents SET scope = %s "
        "WHERE kind = %s AND store = %s AND path = %s AND scope <> %s",
        (scope, kind, store, path, scope),
    )


def set_scope_tree(store: str, path: str, scope: str, kinds: tuple[str, ...]) -> int:
    """Every document under a folder."""
    return db.execute(
        "UPDATE documents SET scope = %s "
        "WHERE store = %s AND kind = ANY(%s) AND left(path, %s) = %s AND scope <> %s",
        (scope, store, list(kinds), len(path) + 1, path + "/", scope),
    )


def remove(kind: str, store: str, path: str) -> bool:
    return (
        db.execute(
            "DELETE FROM documents WHERE kind = %s AND store = %s AND path = %s",
            (kind, store, path),
        )
        > 0
    )


def remove_tree(store: str, path: str, kinds: tuple[str, ...]) -> int:
    """Remove a folder's own row and everything under it."""
    return db.execute(
        "DELETE FROM documents WHERE store = %s AND kind = ANY(%s) "
        "AND (path = %s OR left(path, %s) = %s)",
        (store, list(kinds), path, len(path) + 1, path + "/"),
    )


def move(kind: str, store: str, from_path: str, to_path: str) -> None:
    """A renamed or moved file keeps its row: same id, tags, scope."""
    db.execute(
        "UPDATE documents SET path = %s, title = %s WHERE kind = %s AND store = %s AND path = %s",
        (to_path, to_path.rsplit("/", 1)[-1], kind, store, from_path),
    )


def move_tree(store: str, from_path: str, to_path: str, kinds: tuple[str, ...]) -> None:
    """A renamed or moved folder: its own row and every row under it follow."""
    with db.transaction():
        db.execute(
            "UPDATE documents SET path = %s, title = %s "
            "WHERE store = %s AND kind = 'folder' AND path = %s",
            (to_path, to_path.rsplit("/", 1)[-1], store, from_path),
        )
        db.execute(
            "UPDATE documents SET path = %s || substr(path, %s) "
            "WHERE store = %s AND kind = ANY(%s) AND left(path, %s) = %s",
            (to_path, len(from_path) + 1, store, list(kinds), len(from_path) + 1, from_path + "/"),
        )


def change_store(from_store: str, to_store: str, path: str, kinds: tuple[str, ...]) -> None:
    """A note or folder handed to someone else (or to the family store): the
    rows for it and everything under it move with the files. The new store's
    default owner and scope apply."""
    owner, scope = _defaults(to_store)
    db.execute(
        "UPDATE documents SET store = %s, owner = %s, scope = %s "
        "WHERE store = %s AND kind = ANY(%s) AND (path = %s OR left(path, %s) = %s)",
        (to_store, owner, scope, from_store, list(kinds), path, len(path) + 1, path + "/"),
    )


def delete_store(store: str) -> int:
    """Account deletion: every row for files in this person's folder."""
    return db.execute("DELETE FROM documents WHERE store = %s", (store,))


def search(
    query: str, stores: list[str], kinds: tuple[str, ...], limit: int = 50
) -> list[dict[str, Any]]:
    """Documents in these stores whose title or text matches: whole words via
    the text index, plus titles that merely contain the query."""
    query = (query or "").strip()
    if not query or not stores:
        return []
    return db.fetch_all(
        f"""
        SELECT {_FIELDS},
               ts_rank(tsv, websearch_to_tsquery('simple', %(q)s)) AS rank
          FROM documents
         WHERE store = ANY(%(stores)s) AND kind = ANY(%(kinds)s)
           AND (tsv @@ websearch_to_tsquery('simple', %(q)s) OR title ILIKE %(like)s)
         ORDER BY rank DESC, title
         LIMIT %(limit)s
        """,
        {
            "q": query,
            "stores": stores,
            "kinds": list(kinds),
            "like": "%" + query.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%",
            "limit": limit,
        },
    )
