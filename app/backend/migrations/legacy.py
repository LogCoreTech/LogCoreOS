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


# -- notifications (USERS/<name>/notifications.json) ------------------------------


def add_notification(brain: Path, user_name: str, title: str, body: str, source: str) -> None:
    """Append an in-app notification to a person's file-era inbox (the
    importer carries it into the database afterwards)."""
    import uuid

    path = brain / "USERS" / user_name / "notifications.json"
    data = read_json(path, default={"notifications": []})
    data.setdefault("notifications", []).append(
        {
            "id": str(uuid.uuid4()),
            "title": title,
            "body": body,
            "source": source,
            "delivery": "in_app",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "read": False,
        }
    )
    write_json(path, data)


# -- dashboards (USERS/<store>/Dashboards/dashboards.json) ------------------------


def dashboards_file(brain: Path, store: str) -> Path:
    return brain / "USERS" / store / "Dashboards" / "dashboards.json"


def list_dashboards(brain: Path, store: str) -> list[dict[str, Any]]:
    return read_json(dashboards_file(brain, store), default={"dashboards": []}).get(
        "dashboards", []
    )


def create_dashboard(
    brain: Path, store: str, owner: str, name: str, icon: str, blocks: list[dict[str, Any]]
) -> dict[str, Any]:
    """A dashboard record as the file-era service wrote it."""
    import uuid

    now = datetime.now(timezone.utc).isoformat()
    dashboard = {
        "id": str(uuid.uuid4()),
        "name": name,
        "icon": icon,
        "owner": owner,
        "blocks": blocks,
        "template_id": None,
        "subject_type": None,
        "subject_id": None,
        "shared_with": [],
        "hidden_from": [],
        "contributors": [],
        "share_underlying_data": False,
        "created_at": now,
        "updated_at": now,
    }
    data = read_json(dashboards_file(brain, store), default={"dashboards": []})
    data.setdefault("dashboards", []).append(dashboard)
    write_json(dashboards_file(brain, store), data)
    return dashboard


def set_dashboard_blocks(
    brain: Path, store: str, dashboard_id: str, blocks: list[dict[str, Any]]
) -> None:
    data = read_json(dashboards_file(brain, store), default={"dashboards": []})
    for dashboard in data.get("dashboards", []):
        if dashboard.get("id") == dashboard_id:
            dashboard["blocks"] = blocks
            dashboard["updated_at"] = datetime.now(timezone.utc).isoformat()
            write_json(dashboards_file(brain, store), data)
            return


# -- contacts (USERS/<store>/Contacts/contacts.json) --------------------------------


def contacts_file(brain: Path, store: str) -> Path:
    return brain / "USERS" / store / "Contacts" / "contacts.json"


def get_self_contact(brain: Path, user_name: str) -> dict[str, Any] | None:
    """A person's own contact, which lives in the household pool's file."""
    data = read_json(contacts_file(brain, "_household"), default={"contacts": []})
    return next((c for c in data.get("contacts", []) if c.get("self_of") == user_name), None)


def create_self_contact(
    brain: Path, user_name: str, occupation: str | None = None, updates: dict | None = None
) -> dict[str, Any]:
    """The file-era self contact, as contacts_service created it. `updates`
    are validated the way the service validated them."""
    import uuid

    from services.contacts_service import _validate_contact

    existing = get_self_contact(brain, user_name)
    if existing:
        return existing
    now = datetime.now(timezone.utc).isoformat()
    fields = _validate_contact(
        {**(updates or {}), **({"occupation": occupation} if occupation else {})}, partial=True
    )
    contact = {
        "id": str(uuid.uuid4()),
        "type": "person",
        "name": user_name,
        "emails": [],
        "phones": [],
        "address": "",
        "company_id": None,
        "tags": [],
        "birthday": None,
        "status": "",
        "notes": "",
        "custom": {},
        "shared_with": [],
        "contributors": [],
        "hidden_from": [],
        "affiliated_contact_ids": [],
        "career_history": [],
        "locations": [],
        "hours": [],
        "core_values": [],
        "hidden_sections": [],
        "photo_ext": None,
        "archived": False,
        "created_by": user_name,
        "created_at": now,
        "updated_at": now,
        **fields,
        "self_of": user_name,
    }
    path = contacts_file(brain, "_household")
    data = read_json(path, default={"contacts": []})
    data.setdefault("contacts", []).append(contact)
    write_json(path, data)
    return contact
