"""Mod Store — catalog of first-party downloadable modules, plus install state.

Two values in the database (store/kv.py):
  installed_modules          — current truth: {"installed": {id: {installed_at, installed_by}}}
  installed_modules_history  — append-only, capped log of every install/uninstall event

The catalog (content/mod_store_catalog.json) is marketing metadata (name/description/
icon/category/status), shipped with core releases, hand-authored — not user-editable.
The manifest (module_packages/<id>/manifest.py, via module_registry.py) is the
technical contract. get_catalog() merges the two: a catalog entry with no matching
manifest stays "coming_soon"; one whose manifest failed to import/register shows
"error"; everything else reflects live installed/uninstallable state.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services import audit_log, db
from services.store import kv

logger = logging.getLogger("logcore.mod_store")

_CONTENT_PATH = Path(__file__).parent.parent / "content" / "mod_store_catalog.json"
_cache: dict[str, Any] | None = None
_EMPTY_CATALOG: dict[str, Any] = {"modules": []}

_HISTORY_CAP = 200


def _load_catalog_file() -> dict[str, Any]:
    """Static catalog content (cached — shipped with the release, not user-editable)."""
    global _cache
    if _cache is None:
        try:
            with open(_CONTENT_PATH) as f:
                _cache = json.load(f)
        except (OSError, json.JSONDecodeError):
            logger.exception("mod store catalog failed to load from %s", _CONTENT_PATH)
            _cache = _EMPTY_CATALOG
    return _cache


_STATE_KEY = "installed_modules"
_HISTORY_KEY = "installed_modules_history"


def get_installed_ids() -> set[str]:
    return set(kv.get(_STATE_KEY, {"installed": {}}).get("installed", {}))


def is_installed(module_id: str) -> bool:
    return module_id in get_installed_ids()


def _append_history(module_id: str, action: str, by: str) -> None:
    def _add(data: dict) -> dict:
        events = data.get("events", [])
        events.append(
            {
                "module_id": module_id,
                "action": action,
                "by": by,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )
        data["events"] = events[-_HISTORY_CAP:]
        return data

    kv.update(_HISTORY_KEY, _add, default={"events": []})


def mark_installed(module_id: str, by: str) -> None:
    def _do(state: dict) -> dict:
        state.setdefault("installed", {})[module_id] = {
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "installed_by": by,
        }
        return state

    with db.transaction():
        kv.update(_STATE_KEY, _do, default={"installed": {}})
        _append_history(module_id, "install", by)
    audit_log.record({"id": None, "name": by}, "module.install", module_id)


def mark_uninstalled(module_id: str, by: str) -> None:
    def _do(state: dict) -> dict:
        state.setdefault("installed", {}).pop(module_id, None)
        return state

    with db.transaction():
        kv.update(_STATE_KEY, _do, default={"installed": {}})
        _append_history(module_id, "uninstall", by)
    audit_log.record({"id": None, "name": by}, "module.uninstall", module_id)


def ensure_locked_installed() -> list[str]:
    """Make sure every locked (always-on) module is marked installed. Runs at
    every startup, so a new locked module needs no migration of its own.
    Returns the ids it had to add."""
    from module_registry import discover_manifests

    manifests, _errors = discover_manifests()
    installed = get_installed_ids()
    added = []
    for module_id, manifest in sorted(manifests.items()):
        if manifest.uninstallable and module_id not in installed:
            mark_installed(module_id, by="startup")
            added.append(module_id)
    return added


def install_history() -> list[dict[str, Any]]:
    return kv.get(_HISTORY_KEY, {"events": []}).get("events", [])


def get_catalog() -> list[dict[str, Any]]:
    """Every catalog entry, merged with live discovery/install state.

    status precedence: an entry whose manifest failed to import/register is
    "error" regardless of what the static catalog says; otherwise a manifest
    that's actually present flips "coming_soon" to "available"; everything
    else keeps the catalog's own authored status.
    """
    from module_registry import discover_manifests

    manifests, errors = discover_manifests()
    installed_ids = get_installed_ids()

    out: list[dict[str, Any]] = []
    for entry in _load_catalog_file().get("modules", []):
        module_id = entry["id"]
        manifest = manifests.get(module_id)
        status = entry.get("status", "coming_soon")
        if module_id in errors:
            status = "error"
        elif manifest is not None and status == "coming_soon":
            status = "available"

        merged = {
            **entry,
            "status": status,
            "installed": module_id in installed_ids,
            "uninstallable": bool(manifest.uninstallable) if manifest else False,
            "version": manifest.version if manifest else entry.get("version"),
            "error": errors.get(module_id),
        }
        out.append(merged)

    # Modules on disk with no catalog entry (the instance owner's private
    # layer modules) are listed from their own manifest, so they can be seen,
    # installed and uninstalled like any other.
    listed = {e["id"] for e in out}
    from module_registry import module_source

    for module_id in sorted(set(manifests) - listed):
        manifest = manifests[module_id]
        out.append(
            {
                "id": module_id,
                "name": manifest.display_name,
                "description": manifest.description,
                "category": "family",
                "icon": manifest.icon,
                "status": "error" if module_id in errors else "available",
                "installed": module_id in installed_ids,
                "uninstallable": bool(manifest.uninstallable),
                "version": manifest.version,
                "error": errors.get(module_id),
                "source": module_source(module_id),
            }
        )
    return out
