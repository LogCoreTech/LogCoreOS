"""Per-book money documents (the `finance_docs` table): one row per
(owner, book, name), where name is "transactions_<year>", "rules",
"budgets", "recurring" or "planned". `data` is the document exactly as the
old JSON file held it, so finance_service's read/change/write code moves
over unchanged. See migrations/sql/0011_finance.sql."""

import copy
from typing import Any

from services import db

BOOKS_KEY = "finance_books"  # user_kv: {"books": [...]}, one per store
PREFS_KEY = "finance_prefs"  # user_kv: {"last_book_id": ...}, one per person


def get(owner: str, book_id: str, name: str, default: Any = None) -> Any:
    row = db.fetch_one(
        "SELECT data FROM finance_docs WHERE owner = %s AND book_id = %s AND name = %s",
        (owner, book_id, name),
    )
    return copy.deepcopy(default) if row is None else row["data"]


def put(owner: str, book_id: str, name: str, data: Any) -> None:
    db.execute(
        """
        INSERT INTO finance_docs (owner, book_id, name, data) VALUES (%s, %s, %s, %s)
        ON CONFLICT (owner, book_id, name)
        DO UPDATE SET data = EXCLUDED.data, updated_at = now()
        """,
        (owner, book_id, name, db.Jsonb(data)),
    )


def names(owner: str, book_id: str, prefix: str = "") -> list[str]:
    rows = db.fetch_all(
        "SELECT name FROM finance_docs WHERE owner = %s AND book_id = %s "
        "AND left(name, %s) = %s ORDER BY name",
        (owner, book_id, len(prefix), prefix),
    )
    return [r["name"] for r in rows]


def take_book(owner: str, book_id: str) -> dict[str, Any]:
    """Remove every document of one book and return them {name: data}
    (book deletion keeps them in its trash entry)."""
    rows = db.fetch_all(
        "DELETE FROM finance_docs WHERE owner = %s AND book_id = %s RETURNING name, data",
        (owner, book_id),
    )
    return {r["name"]: r["data"] for r in rows}


def restore_book(owner: str, book_id: str, docs: dict[str, Any]) -> None:
    for name, data in (docs or {}).items():
        put(owner, book_id, name, data)


def move_book(owner: str, book_id: str, new_owner: str) -> int:
    return db.execute(
        "UPDATE finance_docs SET owner = %s WHERE owner = %s AND book_id = %s",
        (new_owner, owner, book_id),
    )


def delete_owner(owner: str) -> int:
    return db.execute("DELETE FROM finance_docs WHERE owner = %s", (owner,))
