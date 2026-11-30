"""PostgreSQL ground work: services/db.py, migrations/schema.py, the kv store
and the test kit (seed / dump / per-test cleanup)."""

import threading

import pytest

import testkit
from migrations import schema
from services import db
from services.store import kv

# --- db helpers -------------------------------------------------------------


def test_fetch_helpers_and_jsonb_round_trip():
    kv.set("a", {"n": 1, "tags": ["x", "y"]})
    kv.set("b", [1, 2, 3])
    assert db.fetch_val("SELECT count(*) FROM kv") == 2
    assert db.fetch_one("SELECT value FROM kv WHERE key = %s", ("a",)) == {
        "value": {"n": 1, "tags": ["x", "y"]}
    }
    rows = db.fetch_all("SELECT key FROM kv ORDER BY key")
    assert [r["key"] for r in rows] == ["a", "b"]
    assert db.fetch_one("SELECT 1 FROM kv WHERE key = %s", ("nope",)) is None
    assert db.fetch_val("SELECT value FROM kv WHERE key = %s", ("nope",)) is None
    assert db.execute("DELETE FROM kv WHERE key = %s", ("a",)) == 1
    assert db.ping() is True


def test_tables_are_empty_again_for_the_next_test():
    """Runs after the test above in this file: its rows must be gone."""
    assert testkit.dump("kv") == []


def test_transaction_commits_together_and_rolls_back_together():
    with db.transaction():
        kv.set("one", 1)
        kv.set("two", 2)
    assert kv.get("one") == 1 and kv.get("two") == 2

    with pytest.raises(RuntimeError):
        with db.transaction():
            kv.set("three", 3)
            raise RuntimeError("boom")
    assert kv.get("three") is None


def test_nested_transaction_is_a_savepoint():
    with db.transaction():
        kv.set("outer", 1)
        with pytest.raises(ValueError):
            with db.transaction():
                kv.set("inner", 2)
                raise ValueError("inner only")
        kv.set("after", 3)
    assert kv.get("outer") == 1
    assert kv.get("inner") is None
    assert kv.get("after") == 3


def test_helpers_inside_a_transaction_share_its_connection():
    with db.transaction() as conn:
        with db.connection() as same:
            assert same is conn
        kv.set("seen", True)
        # Not committed yet: another connection can't see it.
        seen_elsewhere = []

        def look():
            seen_elsewhere.append(kv.get("seen"))

        t = threading.Thread(target=look)
        t.start()
        t.join()
        assert seen_elsewhere == [None]
    assert kv.get("seen") is True


def test_database_url_must_be_set(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "database_url", "")
    with pytest.raises(db.DatabaseNotConfigured):
        db.database_url()


# --- kv store ---------------------------------------------------------------


def test_kv_get_set_delete_update():
    assert kv.get("missing") is None
    assert kv.get("missing", {"d": 1}) == {"d": 1}
    kv.set("k", {"a": 1})
    kv.set("k", {"a": 2})  # overwrite
    assert kv.get("k") == {"a": 2}
    assert kv.update("k", lambda old: {**old, "b": 3}) == {"a": 2, "b": 3}
    assert kv.update("counter", lambda old: old + 1, default=0) == 1
    assert kv.update("counter", lambda old: old + 1, default=0) == 2
    assert kv.delete("k") is True
    assert kv.delete("k") is False


def test_kv_update_is_safe_under_concurrent_writers():
    def bump():
        for _ in range(10):
            kv.update("hits", lambda old: old + 1, default=0)

    threads = [threading.Thread(target=bump) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert kv.get("hits") == 40


# --- test kit ---------------------------------------------------------------


def test_seed_and_dump():
    testkit.seed("kv", [{"key": "b", "value": [1, 2]}, {"key": "a", "value": {"x": 1}}])
    testkit.seed("kv", {"key": "c", "value": "plain"})
    rows = testkit.dump("kv", order_by="key")
    assert [(r["key"], r["value"]) for r in rows] == [
        ("a", {"x": 1}),
        ("b", [1, 2]),
        ("c", "plain"),
    ]
    assert len(testkit.dump("kv", where="key > %s", params=("a",))) == 2


# --- schema runner ----------------------------------------------------------


def _write(folder, name, body):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(body)


def test_core_schema_is_applied_and_recorded():
    rows = schema.applied()
    assert ("core", 1) in {(r["namespace"], r["version"]) for r in rows}
    assert schema.run_pending() == 0  # nothing left to do


def test_runner_applies_in_order_once(tmp_path):
    _write(tmp_path, "0002_second.sql", "ALTER TABLE t_demo ADD COLUMN note text;")
    _write(
        tmp_path,
        "0001_first.sql",
        "CREATE TABLE t_demo (id integer PRIMARY KEY);\nINSERT INTO t_demo VALUES (1), (2);",
    )
    migs = schema._files("demo", tmp_path)
    assert [m.version for m in migs] == [1, 2]
    with testkit.empty_database():
        assert schema.run_pending(migs) == 2
        assert db.fetch_val("SELECT count(*) FROM t_demo WHERE note IS NULL") == 2
        assert schema.run_pending(migs) == 0
        assert [(r["namespace"], r["version"], r["name"]) for r in schema.applied()] == [
            ("demo", 1, "first"),
            ("demo", 2, "second"),
        ]


def test_a_failed_migration_raises_and_leaves_nothing_behind(tmp_path):
    _write(tmp_path, "0001_ok.sql", "CREATE TABLE t_ok (id integer);")
    _write(
        tmp_path,
        "0002_broken.sql",
        "CREATE TABLE t_half (id integer);\nSELECT * FROM no_such_table;",
    )
    _write(tmp_path, "0003_never.sql", "CREATE TABLE t_never (id integer);")
    migs = schema._files("demo", tmp_path)
    with testkit.empty_database():
        with pytest.raises(schema.SchemaMigrationError, match="demo:0002_broken"):
            schema.run_pending(migs)
        tables = {
            r["tablename"]
            for r in db.fetch_all("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        }
        assert "t_ok" in tables
        assert "t_half" not in tables  # the broken file rolled back whole
        assert "t_never" not in tables  # and the runner stopped there
        assert [r["version"] for r in schema.applied()] == [1]
        # The lock was released: a later run can try again.
        (tmp_path / "0002_broken.sql").write_text("CREATE TABLE t_half (id integer);")
        assert schema.run_pending(schema._files("demo", tmp_path)) == 2


def test_namespaces_keep_their_own_numbering(tmp_path):
    _write(tmp_path / "a", "0001_a.sql", "CREATE TABLE t_a (id integer);")
    _write(tmp_path / "b", "0001_b.sql", "CREATE TABLE t_b (id integer);")
    migs = schema._files("mod_a", tmp_path / "a") + schema._files("mod_b", tmp_path / "b")
    with testkit.empty_database():
        assert schema.run_pending(migs) == 2
        assert {(r["namespace"], r["version"]) for r in schema.applied()} == {
            ("mod_a", 1),
            ("mod_b", 1),
        }


def test_bad_file_names_and_duplicate_numbers_are_refused(tmp_path):
    _write(tmp_path / "bad", "1_short.sql", "SELECT 1;")
    with pytest.raises(schema.SchemaMigrationError, match="NNNN_lower_snake"):
        schema._files("demo", tmp_path / "bad")
    _write(tmp_path / "dup", "0001_a.sql", "SELECT 1;")
    _write(tmp_path / "dup", "0001_b.sql", "SELECT 1;")
    with pytest.raises(schema.SchemaMigrationError, match="two schema migrations numbered 0001"):
        schema._files("demo", tmp_path / "dup")
    (tmp_path / "ok").mkdir()
    (tmp_path / "ok" / "README.md").write_text("not a migration")
    assert schema._files("demo", tmp_path / "ok") == []


def test_a_module_sql_folder_is_picked_up(fake_module):
    manifest = """
from module_registry import ModuleManifest

def _get_router():
    from module_packages.t_sql_mod.backend.router import router
    return router

MODULE = ModuleManifest(
    id="t_sql_mod", display_name="SQL Test", description="x", icon="S", version="0.0.1",
    router_prefix="/api/v1/t_sql_mod", router_tags=["t_sql_mod"], get_router=_get_router,
)
"""
    pkg = fake_module("t_sql_mod", manifest)
    _write(pkg / "sql", "0001_things.sql", "CREATE TABLE t_sql_mod_things (id integer);")
    found = [m for m in schema.all_migrations() if m.namespace == "t_sql_mod"]
    assert [(m.version, m.name) for m in found] == [(1, "things")]
    assert schema.all_migrations()[0].namespace == "core"  # core always first
