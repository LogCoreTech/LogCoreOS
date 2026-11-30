"""File-era helpers for the old migrations.

The migrations in runner.py and in the module manifests were written when
every record was a JSON file under brain/. They still run, on the files, the
first time an instance from that era starts on a database version; the
importer (migrations/importer.py) then copies the finished files into
PostgreSQL. So these migrations must never call a service that now reads or
writes the database: they use the plain file versions below instead.

Nothing outside the migrations and the importer should import this module.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.file_service import read_json, write_json

# -- accounts (brain/_system/auth.json) ----------------------------------------


def auth_file(brain: Path) -> Path:
    return brain / "_system" / "auth.json"


def load_auth(brain: Path) -> dict[str, Any]:
    data = read_json(auth_file(brain), default={"users": []})
    if not isinstance(data, dict):
        return {"users": []}
    data.setdefault("users", [])
    return data


def list_users(brain: Path) -> list[dict[str, Any]]:
    return load_auth(brain)["users"]


def get_user_by_name(brain: Path, name: str) -> dict[str, Any] | None:
    return next((u for u in list_users(brain) if u.get("name") == name), None)


def all_stores(brain: Path) -> list[str]:
    """Every per-person store name plus the shared household pool: the list
    the file-era services swept when they looked at "everyone's" files."""
    return [u["name"] for u in list_users(brain) if u.get("name")] + ["_household"]


def update_user(brain: Path, user_id: str, updates: dict[str, Any]) -> None:
    data = load_auth(brain)
    for user in data["users"]:
        if user.get("id") == user_id:
            user.update(updates)
            write_json(auth_file(brain), data)
            return


# -- installed modules (brain/_system/installed_modules.json) -------------------


def installed_file(brain: Path) -> Path:
    return brain / "_system" / "installed_modules.json"


def installed_history_file(brain: Path) -> Path:
    return brain / "_system" / "installed_modules_history.json"


def installed_ids(brain: Path) -> set[str]:
    return set(read_json(installed_file(brain), default={"installed": {}}).get("installed", {}))


def is_installed(brain: Path, module_id: str) -> bool:
    return module_id in installed_ids(brain)


def _history(brain: Path, module_id: str, action: str, by: str) -> None:
    data = read_json(installed_history_file(brain), default={"events": []})
    events = data.get("events", [])
    events.append(
        {
            "module_id": module_id,
            "action": action,
            "by": by,
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )
    data["events"] = events[-200:]
    write_json(installed_history_file(brain), data)


def mark_installed(brain: Path, module_id: str, by: str) -> None:
    state = read_json(installed_file(brain), default={"installed": {}})
    state.setdefault("installed", {})[module_id] = {
        "installed_at": datetime.now(timezone.utc).isoformat(),
        "installed_by": by,
    }
    write_json(installed_file(brain), state)
    _history(brain, module_id, "install", by)


def mark_uninstalled(brain: Path, module_id: str, by: str) -> None:
    state = read_json(installed_file(brain), default={"installed": {}})
    state.setdefault("installed", {}).pop(module_id, None)
    write_json(installed_file(brain), state)
    _history(brain, module_id, "uninstall", by)
