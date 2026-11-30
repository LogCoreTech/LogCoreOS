"""PostgreSQL access: one connection pool per process, plain SQL, dict rows.

Records live in PostgreSQL (family rework, 2026-11-30); writing (notes,
journal, library pages) stays markdown on disk. Nothing outside
`services/store/` should need this module directly: a service calls its store
module, the store module calls the helpers here.

    from services import db

    rows = db.fetch_all("SELECT * FROM tasks WHERE owner_user_id = %s", (uid,))
    with db.transaction():          # several statements, one commit
        db.execute("UPDATE ...", (...,))
        db.execute("INSERT ...", (...,))

Rules of the road:
- Always pass values as parameters (`%s`), never build SQL from input.
- A `dict` parameter is sent as jsonb. Wrap a list meant for a jsonb column in
  `db.Jsonb([...])` (a bare list is sent as a Postgres array).
- `transaction()` nests: an inner block is a savepoint of the outer one, and
  every helper called inside it runs on that same connection.
- Routes are sync `def`s on Starlette's worker threads, so this is the sync
  driver. Never call these helpers from an `async def` without a thread hop.
"""

import contextvars
import logging
import threading
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb, JsonbDumper
from psycopg_pool import ConnectionPool

from config import settings

logger = logging.getLogger("logcore.db")

__all__ = [
    "Jsonb",
    "close_pool",
    "connection",
    "database_url",
    "execute",
    "fetch_all",
    "fetch_one",
    "fetch_val",
    "open_pool",
    "ping",
    "pool",
    "transaction",
]

# A dict bound to a query is stored as jsonb everywhere in this app.
psycopg.adapters.register_dumper(dict, JsonbDumper)

Params = Sequence[Any] | dict[str, Any] | None

_pool: ConnectionPool | None = None
_pool_url: str | None = None
_pool_lock = threading.Lock()
_current: contextvars.ContextVar[psycopg.Connection | None] = contextvars.ContextVar(
    "logcore_db_connection", default=None
)
# Set whenever a connection is handed out; the test suite reads it to skip the
# per-test cleanup for tests that never touched the database.
_touched = False


class DatabaseNotConfigured(RuntimeError):
    """DATABASE_URL is empty."""


def database_url() -> str:
    url = (settings.database_url or "").strip()
    if not url:
        raise DatabaseNotConfigured(
            "DATABASE_URL is not set. LogCore OS keeps its records in PostgreSQL: "
            "start it through launch.sh / docker compose (which sets it), or point "
            "DATABASE_URL at a PostgreSQL 16+ database."
        )
    return url


def pool() -> ConnectionPool:
    """The process-wide pool, opened on first use (reopened if the URL changed,
    which only happens in tests)."""
    global _pool, _pool_url
    url = database_url()
    if _pool is not None and _pool_url == url:
        return _pool
    with _pool_lock:
        if _pool is not None and _pool_url == url:
            return _pool
        if _pool is not None:
            _pool.close()
        _pool = ConnectionPool(
            url,
            min_size=1,
            max_size=settings.database_pool_size,
            timeout=30,
            kwargs={"row_factory": dict_row, "options": "-c timezone=UTC"},
            open=True,
            name="logcore",
        )
        _pool_url = url
        return _pool


def open_pool(wait_seconds: float = 60) -> None:
    """Open the pool and wait until the database answers. Called once at
    startup; raises if PostgreSQL can't be reached in time, which stops the app
    from starting half-working."""
    pool().wait(timeout=wait_seconds)


def close_pool() -> None:
    global _pool, _pool_url
    with _pool_lock:
        if _pool is not None:
            _pool.close()
        _pool = None
        _pool_url = None


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """The current transaction's connection when inside `transaction()`,
    otherwise a pooled one that commits when the block ends (rolls back on an
    exception)."""
    global _touched
    current = _current.get()
    if current is not None:
        yield current
        return
    _touched = True
    with pool().connection() as conn:
        yield conn


@contextmanager
def transaction() -> Iterator[psycopg.Connection]:
    """Run a block as one transaction. Nested calls become savepoints."""
    global _touched
    current = _current.get()
    if current is not None:
        with current.transaction():
            yield current
        return
    _touched = True
    with pool().connection() as conn:
        token = _current.set(conn)
        try:
            yield conn
        finally:
            _current.reset(token)


def fetch_all(sql: str, params: Params = None) -> list[dict[str, Any]]:
    with connection() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql: str, params: Params = None) -> dict[str, Any] | None:
    with connection() as conn:
        return conn.execute(sql, params).fetchone()


def fetch_val(sql: str, params: Params = None) -> Any:
    """First column of the first row, or None when there is no row."""
    row = fetch_one(sql, params)
    if row is None:
        return None
    return next(iter(row.values()))


def execute(sql: str, params: Params = None) -> int:
    """Run a statement; returns the number of rows it changed."""
    with connection() as conn:
        return conn.execute(sql, params).rowcount


def ping(timeout: float = 2.0) -> bool:
    """True when the database answers a trivial query within `timeout`
    seconds (health checks must answer quickly, so no 30 s pool wait)."""
    try:
        with pool().connection(timeout=timeout) as conn:
            return conn.execute("SELECT 1 AS ok").fetchone()["ok"] == 1
    except Exception:  # noqa: BLE001 — any failure means "not healthy"
        logger.warning("database ping failed", exc_info=True)
        return False


def was_touched() -> bool:
    return _touched


def clear_touched() -> None:
    global _touched
    _touched = False
