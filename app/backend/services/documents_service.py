"""Keeps the documents index (services/store/documents.py) in step with the
markdown files, and reads the little structure a markdown file can carry.

Files are the source of truth for text. The app indexes a file whenever it
saves one; `reconcile()` catches everything else (a file edited by hand, by
the AI's file tools, restored from a backup, or written before the index
existed) and runs at startup and nightly.
"""

import logging
import re
from pathlib import Path
from typing import Any

from services.file_service import brain_path
from services.store import documents

logger = logging.getLogger("logcore.documents")

NOTE_KINDS = ("note", "folder")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.S)
_KEY_VALUE_RE = re.compile(r"^([A-Za-z_][\w\- ]*):\s*(.*)$")


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split a leading `--- ... ---` block off a markdown text.

    Returns (fields, body). Only the plain subset people write by hand is
    read: `key: value` lines, with `[a, b]` or following `- item` lines for
    lists. Anything it doesn't understand is skipped, never an error: a file
    is still a perfectly good note without front matter the app can read."""
    match = _FRONT_MATTER_RE.match(text or "")
    if not match:
        return {}, text or ""
    fields: dict[str, Any] = {}
    current_list: str | None = None
    for raw in match.group(1).splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if current_list and line.lstrip().startswith("- "):
            fields[current_list].append(_scalar(line.lstrip()[2:]))
            continue
        kv = _KEY_VALUE_RE.match(line)
        if not kv:
            current_list = None
            continue
        key, value = kv.group(1).strip().lower().replace(" ", "_"), kv.group(2).strip()
        if value == "":
            fields[key] = []
            current_list = key
        elif value.startswith("[") and value.endswith("]"):
            fields[key] = [_scalar(v) for v in value[1:-1].split(",") if v.strip()]
            current_list = None
        else:
            fields[key] = _scalar(value)
            current_list = None
    # A key that opened a list but got no items was just an empty value.
    return {k: (None if v == [] else v) for k, v in fields.items()}, text[match.end() :]


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def title_of(path: str, body: str, fields: dict[str, Any] | None = None) -> str:
    """A document's display title: front matter `title`, else its first
    `# Heading`, else the file name."""
    if fields and isinstance(fields.get("title"), str) and fields["title"].strip():
        return fields["title"].strip()
    for line in (body or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
        if stripped:
            break
    return path.rsplit("/", 1)[-1]


def index_note(store: str, path: str, content: str, file: Path | None = None) -> str:
    fields, body = parse_front_matter(content)
    stat = file.stat() if file is not None and file.exists() else None
    return documents.index_file(
        "note",
        store,
        path,
        title=path.rsplit("/", 1)[-1],
        body=body,
        size=stat.st_size if stat else len(content.encode()),
        mtime=stat.st_mtime if stat else None,
        meta=fields,
    )


def index_journal(store: str, date: str, content: str, file: Path | None = None) -> str:
    stat = file.stat() if file is not None and file.exists() else None
    return documents.index_file(
        "journal",
        store,
        date,
        title=date,
        body=content,
        size=stat.st_size if stat else len(content.encode()),
        mtime=stat.st_mtime if stat else None,
        journal_date=date,
    )


LIBRARY_FOLDER = "Library"
MEMORY_FILES = ("Long_Term_Memory.md", "Short_Term_Memory.md")


def index_library(store: str, path: str, content: str, file: Path | None = None) -> str:
    """A library page: reference writing the AI can search (USERS/<store>/Library/)."""
    fields, body = parse_front_matter(content)
    stat = file.stat() if file is not None and file.exists() else None
    status = fields.get("status") if isinstance(fields.get("status"), str) else None
    return documents.index_file(
        "library",
        store,
        path,
        title=title_of(path, body, fields),
        body=body,
        size=stat.st_size if stat else len(content.encode()),
        mtime=stat.st_mtime if stat else None,
        meta=fields,
        status=status,
    )


def index_memory(store: str, path: str, content: str, file: Path | None = None) -> str:
    """The AI's own memory files at the top of a person's folder."""
    stat = file.stat() if file is not None and file.exists() else None
    return documents.index_file(
        "memory",
        store,
        path,
        title=path.replace("_", " "),
        body=content,
        size=stat.st_size if stat else len(content.encode()),
        mtime=stat.st_mtime if stat else None,
    )


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def reconcile_store(store: str, brain: Path | None = None) -> dict[str, int]:
    """Make the index match one person's Notes, Journal, Library, memory and People pages."""
    root = (brain or brain_path()) / "USERS" / store
    counts = {"indexed": 0, "removed": 0}

    def _sync(kind: str, found: dict[str, Path], index_one) -> None:
        known = {r["path"]: r for r in documents.rows(store, (kind,))}
        for path, file in found.items():
            stat = file.stat()
            row = known.get(path)
            if row is None or row["mtime"] != stat.st_mtime or row["size"] != stat.st_size:
                index_one(store, path, _read(file), file)
                counts["indexed"] += 1
        for path in known:
            if path not in found:
                documents.remove(kind, store, path)
                counts["removed"] += 1

    notes_root = root / "Notes"
    notes: dict[str, Path] = {}
    folders: set[str] = set()
    if notes_root.is_dir():
        for file in notes_root.rglob("*"):
            rel = file.relative_to(notes_root)
            if any(part.startswith(("_", ".")) for part in rel.parts):
                continue
            if file.is_dir():
                folders.add(rel.as_posix())
            elif file.suffix == ".md":
                notes[rel.with_suffix("").as_posix()] = file
    _sync("note", notes, index_note)
    for row in documents.rows(store, ("folder",)):
        if row["path"] not in folders:
            documents.remove("folder", store, row["path"])
            counts["removed"] += 1

    journal_root = root / "Journal"
    entries = {}
    if journal_root.is_dir():
        entries = {
            f.stem: f
            for f in journal_root.iterdir()
            if f.is_file() and f.suffix == ".md" and _DATE_RE.match(f.stem)
        }
    _sync("journal", entries, index_journal)

    library_root = root / LIBRARY_FOLDER
    pages: dict[str, Path] = {}
    if library_root.is_dir():
        for file in library_root.rglob("*.md"):
            rel = file.relative_to(library_root)
            if any(part.startswith(".") for part in rel.parts):
                continue
            pages[rel.with_suffix("").as_posix()] = file
    _sync("library", pages, index_library)

    memory = {name[:-3]: root / name for name in MEMORY_FILES if (root / name).is_file()}
    _sync("memory", memory, index_memory)

    from services import profiles_service

    for key, value in profiles_service.reconcile_store(
        store, root, documents.rows(store, ("profile",))
    ).items():
        counts[key] += value
    return counts


def reconcile(brain: Path | None = None) -> dict[str, int]:
    """Reconcile every person's (and the family store's) documents. Never
    raises: a problem with one store is logged and the rest still run."""
    from services.auth_service import list_users
    from services.store.scoped import FAMILY_STORE

    totals = {"indexed": 0, "removed": 0}
    for store in [u["name"] for u in list_users()] + [FAMILY_STORE]:
        try:
            counts = reconcile_store(store, brain)
            totals["indexed"] += counts["indexed"]
            totals["removed"] += counts["removed"]
        except Exception:
            logger.exception("documents reconcile failed for %r", store)
    if totals["indexed"] or totals["removed"]:
        logger.info("documents reconcile: %s", totals)
    return totals
