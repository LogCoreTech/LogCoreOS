"""Generic utilities for reading and writing Brain files (JSON + markdown)."""

import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

from config import settings

# In-process lock per file path — safe for single-worker uvicorn. Reentrant
# so update_json() can hold it across a read-modify-write cycle and still
# call the plain write_json() below (which also locks) without deadlocking.
_path_locks: dict[str, threading.RLock] = {}
_path_locks_mutex = threading.Lock()


def _get_lock(path: Path) -> threading.RLock:
    key = str(path)
    with _path_locks_mutex:
        if key not in _path_locks:
            _path_locks[key] = threading.RLock()
        return _path_locks[key]


def brain_path() -> Path:
    return settings.brain_path


def user_path(user_name: str) -> Path:
    """A user's (or pool pseudo-user's) base folder: brain/USERS/{name}/.

    Never a path under USERS/{name}/Business/ — the Business workspace was
    removed (2026-11-15) and those old folders stay on disk, untouched and
    unread.
    """
    return brain_path() / "USERS" / user_name


def tasks_path(user_name: str) -> Path:
    return user_path(user_name) / "Tasks" / "tasks.json"


def history_path(user_name: str) -> Path:
    return user_path(user_name) / "Tasks" / "tasks_history.json"


def override_path(user_name: str) -> Path:
    return user_path(user_name) / "Tasks" / "daily_override.json"


def events_path(user_name: str) -> Path:
    return user_path(user_name) / "Calendar" / "events.json"


def goals_path(user_name: str) -> Path:
    return user_path(user_name) / "Goals" / "goals.json"


def homes_path(user_name: str) -> Path:
    return user_path(user_name) / "Homes" / "homes.json"


def tags_path(user_name: str) -> Path:
    """Shared tag vocabulary for Goals + Tasks — one list per store (personal
    or pool), since a tag means the same thing on a goal or a task."""
    return user_path(user_name) / "Tags" / "tags.json"


def goal_progress_history_path(user_name: str) -> Path:
    """Daily percent-complete snapshots, one small rolling log per store —
    feeds goal_drift's stalled-progress comparison. Separate from goals.json
    itself so a high-frequency system write never contends with user edits
    to the goals themselves."""
    return user_path(user_name) / "Goals" / "goal_progress_history.json"


def assets_path(user_name: str) -> Path:
    return user_path(user_name) / "Assets" / "assets.json"


def assets_files_path(user_name: str) -> Path:
    return user_path(user_name) / "Assets" / "files"


def asset_templates_path() -> Path:
    return brain_path() / "_system" / "asset_templates.json"


def personal_templates_path(user_name: str) -> Path:
    return user_path(user_name) / "Assets" / "templates.json"


def automations_path(user_name: str) -> Path:
    return user_path(user_name) / "Automations" / "workflows.json"


def automation_inbox_path(user_name: str) -> Path:
    """Inbox store for workflow-written reviewable items. user_name is a real
    user."""
    return user_path(user_name) / "Automations" / "inbox.json"


def contacts_path(user_name: str) -> Path:
    return user_path(user_name) / "Contacts" / "contacts.json"


def contact_interactions_path(user_name: str) -> Path:
    return user_path(user_name) / "Contacts" / "interactions.json"


def contact_fields_path() -> Path:
    """Instance-level admin-defined custom contact field definitions."""
    return brain_path() / "_system" / "contact_fields.json"


def contact_photo_path(user_name: str, contact_id: str, ext: str) -> Path:
    """Uploaded profile/contact photo — one file per contact, extension varies."""
    return user_path(user_name) / "Contacts" / "photos" / f"{contact_id}.{ext}"


def finance_books_path(user_name: str) -> Path:
    return user_path(user_name) / "Finance" / "books.json"


def finance_prefs_path(user_name: str) -> Path:
    """Per-user UI preferences (currently just last-opened book)
    — deliberately separate from books.json so a preference write can never
    collide with a books-registry read-modify-write."""
    return user_path(user_name) / "Finance" / "prefs.json"


def finance_book_dir(user_name: str, book_id: str) -> Path:
    return user_path(user_name) / "Finance" / "books" / book_id


def finance_tx_path(user_name: str, book_id: str, year: int) -> Path:
    return finance_book_dir(user_name, book_id) / f"transactions_{year}.json"


def finance_rules_path(user_name: str, book_id: str) -> Path:
    return finance_book_dir(user_name, book_id) / "rules.json"


def simplefin_path(user_name: str) -> Path:
    """Per-user SimpleFIN connection secret — admin-managed,
    never logged or committed. The access URL grants read-only bank data."""
    return user_path(user_name) / "Finance" / "simplefin.json"


def dashboards_path(user_name: str) -> Path:
    return user_path(user_name) / "Dashboards" / "dashboards.json"


def dashboard_templates_path(user_name: str) -> Path:
    # Per-user template store — mirrors personal_templates_path.
    return user_path(user_name) / "Dashboards" / "templates.json"


def global_dashboard_templates_path() -> Path:
    # Admin-curated, instance-wide — mirrors asset_templates_path.
    return brain_path() / "_system" / "dashboard_templates.json"


def external_sources_path() -> Path:
    """Instance-level admin-configured named external data integrations."""
    return brain_path() / "_system" / "external_sources.json"


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file; return default (or {}) if missing or empty."""
    if not path.exists():
        return default if default is not None else {}
    try:
        with open(path) as f:
            content = f.read().strip()
            return json.loads(content) if content else (default if default is not None else {})
    except (json.JSONDecodeError, OSError):
        return default if default is not None else {}


def write_json(path: Path, data: Any) -> None:
    """Atomic write with in-process locking — prevents partial reads during writes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = _get_lock(path)
    with lock:
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2, default=str)
                f.write("\n")
            os.replace(tmp, path)  # atomic on POSIX
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def update_json(path: Path, mutate: Callable[[Any], Any], default: Any = None) -> Any:
    """Atomic read-modify-write: holds one lock across the full read+mutate+write
    cycle, so two concurrent callers touching the same path can never silently
    lose one side's change (which plain read_json()+write_json() can, since
    write_json()'s lock only covers the write itself, not the read that
    preceded it). `mutate(data)` receives the current value (read_json's
    result, or `default`) and returns the new value to persist; that same
    value is returned to the caller so it doesn't need a separate re-read."""
    lock = _get_lock(path)
    with lock:
        data = read_json(path, default=default)
        new_data = mutate(data)
        write_json(path, new_data)
        return new_data


def read_markdown(path: Path) -> str:
    with open(path) as f:
        return f.read()


def write_markdown(path: Path, content: str) -> None:
    """Atomic write for markdown files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = _get_lock(path)
    with lock:
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(content)
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def resolve_user_md_path(user_name: str, rel_path: str) -> Path:
    """Resolve rel_path inside user's brain folder; raise ValueError on unsafe input.

    Enforces: .md extension only, no path traversal, safe characters.
    Does NOT check if the file exists — callers handle that.
    """
    parts = rel_path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"Invalid path: {rel_path!r}")
    if not rel_path.endswith(".md"):
        raise ValueError("Only .md files are accessible")
    if not all(re.match(r"^[\w \-. ]+$", p) for p in parts):
        raise ValueError(f"Invalid characters in path: {rel_path!r}")

    base = user_path(user_name).resolve()
    target = (user_path(user_name) / rel_path).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise ValueError(f"Access denied: {rel_path!r}")
    return target
