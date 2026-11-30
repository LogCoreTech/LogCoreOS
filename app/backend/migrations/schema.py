"""Database schema migrations: numbered .sql files, applied once, in order.

    migrations/sql/0001_core.sql            core, namespace "core"
    module_packages/<id>/sql/0001_x.sql     a module's own tables, namespace "<id>"
                                            (private-layer modules too)

Each file runs in its own transaction and is recorded in `schema_migrations`.
A session-level advisory lock keeps two processes from migrating at once.

Unlike the file-era migrations in runner.py (which log a failure and carry
on), a failed schema migration RAISES and stops startup: running the app on a
half-built schema would corrupt data quietly.

Rules for a migration file:
- Never edit one that has shipped; add the next number.
- No BEGIN/COMMIT inside (the runner wraps the file), so nothing that can't
  run in a transaction (e.g. CREATE INDEX CONCURRENTLY).
- Schema only. Starter rows belong in code, where tests can see them.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from services import db

logger = logging.getLogger("logcore.schema")

CORE_SQL_DIR = Path(__file__).parent / "sql"
_FILE_RE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")
# Any fixed 64-bit number works; this one spells "LCOS".
_LOCK_KEY = 0x4C434F53


class SchemaMigrationError(RuntimeError):
    """A schema migration failed or the migration files are inconsistent."""


@dataclass(frozen=True)
class SchemaMigration:
    namespace: str
    version: int
    name: str
    path: Path


def _files(namespace: str, folder: Path) -> list[SchemaMigration]:
    if not folder.is_dir():
        return []
    found: dict[int, SchemaMigration] = {}
    for path in sorted(folder.iterdir()):
        if path.suffix != ".sql":
            continue
        match = _FILE_RE.match(path.name)
        if not match:
            raise SchemaMigrationError(
                f"{path}: schema migration files are named NNNN_lower_snake.sql"
            )
        version = int(match.group(1))
        if version in found:
            raise SchemaMigrationError(
                f"{folder}: two schema migrations numbered {version:04d} "
                f"({found[version].path.name}, {path.name})"
            )
        found[version] = SchemaMigration(namespace, version, match.group(2), path)
    return [found[v] for v in sorted(found)]


def _module_sql_dirs() -> list[tuple[str, Path]]:
    """(module id, its sql/ folder) for every discovered module that has one,
    core and private layer alike, installed or not (same rule as the file
    migrations: a module's storage is prepared at every boot)."""
    import module_packages
    from module_registry import discover_manifests

    manifests, _errors = discover_manifests()
    out: list[tuple[str, Path]] = []
    for module_id in sorted(manifests):
        for root in module_packages.__path__:
            folder = Path(root) / module_id / "sql"
            if folder.is_dir() and (Path(root) / module_id / "manifest.py").is_file():
                out.append((module_id, folder))
                break
    return out


def all_migrations(include_modules: bool = True) -> list[SchemaMigration]:
    """Every migration on disk: core first, then each module by id."""
    out = _files("core", CORE_SQL_DIR)
    if include_modules:
        for module_id, folder in _module_sql_dirs():
            out.extend(_files(module_id, folder))
    return out


def run_pending(migrations: list[SchemaMigration] | None = None) -> int:
    """Apply every migration not yet recorded. Returns how many ran."""
    if migrations is None:
        migrations = all_migrations()
    applied_now = 0
    with db.pool().connection() as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_KEY,))
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    namespace  text NOT NULL,
                    version    integer NOT NULL,
                    name       text NOT NULL,
                    applied_at timestamptz NOT NULL DEFAULT now(),
                    PRIMARY KEY (namespace, version)
                )
                """)
            conn.commit()
            done = {
                (row["namespace"], row["version"])
                for row in conn.execute("SELECT namespace, version FROM schema_migrations")
            }
            conn.commit()
            for mig in migrations:
                if (mig.namespace, mig.version) in done:
                    continue
                label = f"{mig.namespace}:{mig.version:04d}_{mig.name}"
                logger.info("Schema migration: %s", label)
                try:
                    with conn.transaction():
                        # No parameters: the file may hold several statements.
                        conn.execute(mig.path.read_text(encoding="utf-8"))
                        conn.execute(
                            "INSERT INTO schema_migrations (namespace, version, name) "
                            "VALUES (%s, %s, %s)",
                            (mig.namespace, mig.version, mig.name),
                        )
                except Exception as exc:
                    raise SchemaMigrationError(f"schema migration {label} failed: {exc}") from exc
                applied_now += 1
        finally:
            conn.rollback()
            conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
            conn.commit()
    return applied_now


def applied() -> list[dict]:
    return db.fetch_all(
        "SELECT namespace, version, name, applied_at FROM schema_migrations "
        "ORDER BY namespace, version"
    )
