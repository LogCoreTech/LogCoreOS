"""Admin action audit log (2026-09-18, TASKS.md backlog item): a queryable
trail for the sensitive admin actions that previously left none — user
deletion, role changes, and module toggles (both per-user disabled_modules
edits and instance-wide Mod Store install/uninstall — the latter already had
its own write-only installed_modules_history.json via mod_store_service.py;
this is the first thing to actually read it back, merged in below rather than
replacing that file's existing format).

One append-only table, `audit_log` (was brain/_system/audit_log.json). An entry
reads {id, at (ISO), actor: {id, name}, action, target, details}. Not per-user:
this is instance-wide admin activity. Nothing is ever trimmed.
"""

import uuid
from datetime import datetime, timezone

from services import db

_LIST_CAP = 500


def record(actor: dict, action: str, target: str, details: dict | None = None) -> None:
    """Append one entry. `actor` is a user dict (only id/name are kept);
    `action` is a short dotted verb (e.g. "user.delete", "user.role_change");
    `target` is a human-readable description of what was acted on."""
    entry = {
        "id": str(uuid.uuid4()),
        "at": datetime.now(timezone.utc).isoformat(),
        "actor": {"id": actor.get("id"), "name": actor.get("name")},
        "action": action,
        "target": target,
        "details": details or {},
    }

    db.execute(
        "INSERT INTO audit_log (id, at, actor_id, actor_name, action, target, details) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            entry["id"],
            entry["at"],
            entry["actor"]["id"],
            entry["actor"]["name"],
            action,
            target,
            db.Jsonb(entry["details"]),
        ),
    )


def list_entries(limit: int = 100) -> list[dict]:
    """Most-recent-first, capped at `limit` (default 100, max 500)."""
    limit = max(1, min(limit, _LIST_CAP))
    rows = db.fetch_all(
        "SELECT id, at, actor_id, actor_name, action, target, details "
        "FROM audit_log ORDER BY seq DESC LIMIT %s",
        (limit,),
    )
    return [
        {
            "id": r["id"],
            "at": r["at"].isoformat(),
            "actor": {"id": r["actor_id"], "name": r["actor_name"]},
            "action": r["action"],
            "target": r["target"],
            "details": r["details"],
        }
        for r in rows
    ]
