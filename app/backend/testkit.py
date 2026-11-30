"""Test support for the database (used by conftest.py and by tests).

The test runner (docker/test/run.sh) starts a throwaway PostgreSQL next to the
test container and sets TEST_DATABASE_URL to its admin connection. Each pytest
worker then gets its own database (`lc_test_<worker>`), migrated once, and
emptied after every test that touched it.

    import testkit

    testkit.seed("tasks", [{"id": "t1", "title": "Mow", "data": {"points": 2}}])
    assert testkit.dump("tasks", order_by="id")[0]["title"] == "Mow"

`seed` and `dump` are for arranging and checking stored rows directly, the way
older tests wrote and read the JSON files. Prefer going through the service
under test when the stored shape isn't the point of the test.
"""

import os
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from config import settings
from services import db

ADMIN_URL_ENV = "TEST_DATABASE_URL"


def admin_url() -> str | None:
    return os.environ.get(ADMIN_URL_ENV, "").strip() or None


def _worker() -> str:
    return os.environ.get("PYTEST_XDIST_WORKER", "main")


def _create_database(name: str) -> str:
    admin = admin_url()
    if admin is None:
        raise RuntimeError(f"{ADMIN_URL_ENV} is not set (run tests through docker/test/run.sh)")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return make_conninfo(admin, dbname=name)


def _drop_database(name: str) -> None:
    admin = admin_url()
    if admin is None:
        return
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def create_worker_database() -> str | None:
    """A fresh, empty database for this pytest worker; None when the runner
    gave us no PostgreSQL (database tests then fail with a clear message)."""
    if admin_url() is None:
        return None
    return _create_database(f"lc_test_{_worker()}")


@contextmanager
def empty_database() -> Iterator[str]:
    """Point the app at a brand-new database with NO schema for the length of
    the block (for testing the schema runner itself), then drop it."""
    name = f"lc_scratch_{_worker()}"
    url = _create_database(name)
    previous = settings.database_url
    settings.database_url = url
    try:
        yield url
    finally:
        db.close_pool()
        settings.database_url = previous
        _drop_database(name)


def reset_database() -> None:
    """Empty every table (keeps the schema and the migration record)."""
    tables = [
        row["tablename"]
        for row in db.fetch_all(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
        )
    ]
    if not tables:
        return
    # Plain DELETEs with foreign-key checks off: far cheaper than TRUNCATE for
    # the handful of rows a test leaves behind, and one round trip.
    parts = [sql.SQL("SET session_replication_role = replica")]
    parts += [sql.SQL("DELETE FROM {}").format(sql.Identifier(t)) for t in tables]
    parts.append(sql.SQL("SET session_replication_role = DEFAULT"))
    with db.connection() as conn:
        conn.execute(sql.SQL("; ").join(parts))


def _json_columns(table: str) -> set[str]:
    return {
        row["column_name"]
        for row in db.fetch_all(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s "
            "AND data_type IN ('json', 'jsonb')",
            (table,),
        )
    }


def seed(table: str, rows: list[dict[str, Any]] | dict[str, Any]) -> None:
    """Insert rows as given (column name -> value). Values for json/jsonb
    columns may be any JSON-able Python value."""
    if isinstance(rows, dict):
        rows = [rows]
    json_cols = _json_columns(table)
    with db.transaction() as conn:
        for row in rows:
            cols = list(row)
            values = [db.Jsonb(row[c]) if c in json_cols else row[c] for c in cols]
            conn.execute(
                sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(sql.Identifier(c) for c in cols),
                    sql.SQL(", ").join(sql.Placeholder() for _ in cols),
                ),
                values,
            )


def dump(
    table: str,
    order_by: str | None = None,
    where: str | None = None,
    params: tuple | None = None,
) -> list[dict[str, Any]]:
    """Every row of a table as dicts. `order_by` is one column name; `where`
    is a SQL condition with %s placeholders filled from `params`."""
    query = sql.SQL("SELECT * FROM {}").format(sql.Identifier(table))
    if where:
        query += sql.SQL(" WHERE ") + sql.SQL(where)
    if order_by:
        query += sql.SQL(" ORDER BY {}").format(sql.Identifier(order_by))
    with db.connection() as conn:
        return conn.execute(query, params).fetchall()


def legacy_user(brain, name: str, email: str | None = None, **fields: Any) -> dict[str, Any]:
    """Add an account to the FILE-era registry (brain/_system/auth.json), for
    tests of the old file migrations and of the importer. Not visible to the
    app until the importer runs."""
    from migrations import legacy
    from services.file_service import write_json

    data = legacy.load_auth(brain)
    user = {
        "id": fields.pop("id", f"legacy-{len(data['users']) + 1}"),
        "email": email or f"{name.lower().replace(' ', '.')}@example.com",
        "name": name,
        "role": fields.pop("role", "member"),
        "hashed_password": "x",
        "timezone": "UTC",
        "created_at": "2026-01-01T00:00:00+00:00",
        **fields,
    }
    data["users"].append(user)
    write_json(legacy.auth_file(brain), data)
    return user
