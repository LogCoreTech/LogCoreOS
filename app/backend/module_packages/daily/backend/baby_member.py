"""Make the baby a real household member (no password, no login), linked to her existing contact.

One idempotent function, `ensure_baby_member()`. It creates (or finds) an account that can never sign in,
marks her existing Contacts record as that member's own (self_of), and writes member_id / member_name
onto the baby profile. Nothing is copied or deleted: the log, medical records and the contact stay where
they are. Re-running changes nothing."""

import json
from datetime import datetime, timezone
from typing import Any

from module_packages.daily.backend import baby_profile
from services import auth_service, contacts_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE


def backup_snapshot() -> dict[str, Any]:
    """Everything this script can touch, as plain data (the caller writes it to a file first)."""
    prof = baby_profile.get()
    pool = contacts_service.pool_for()
    cid = prof.get("contact_id")
    return {
        "taken_at": datetime.now(timezone.utc).isoformat(),
        "users": [{k: v for k, v in u.items() if k != "hashed_password"} for u in auth_service.all_users()],
        "baby_profile": prof,
        "contact": contacts_service.get_contact(pool, cid) if cid else None,
        "baby_log": user_kv.get(FAMILY_STORE, "baby_log_v1"),
    }


def ensure_baby_member(name: str | None = None) -> dict[str, Any]:
    prof = baby_profile.get()
    cid = prof.get("contact_id")
    if not cid:
        raise ValueError("No baby profile / contact yet: nothing to link")
    pool = contacts_service.pool_for()
    contact = contacts_service.get_contact(pool, cid)
    if not contact:
        raise ValueError("The baby's contact is missing")
    member_name = name or contact.get("name") or prof.get("name")
    existing = auth_service.get_user_by_name(member_name)
    created = existing is None
    user = existing or auth_service.create_member_no_login(member_name)
    if not auth_service.is_no_login(user):
        raise ValueError(f"{member_name} is a real login account; refusing to link a baby to it")
    linked = False
    if contact.get("self_of") != user["name"]:
        contacts_service.link_self_contact(cid, user["name"])
        linked = True
    if prof.get("member_id") != user["id"] or prof.get("member_name") != user["name"]:
        def mutate(cur):
            cur = dict(cur or {})
            cur["member_id"], cur["member_name"] = user["id"], user["name"]
            return cur
        user_kv.update(FAMILY_STORE, baby_profile.KEY, mutate, {})
        linked = True
    return {"member": user["name"], "member_id": user["id"], "account_created": created, "linked": linked, "contact_id": cid}


def main(argv: list[str]) -> int:
    """`python -m module_packages.daily.backend.baby_member --backup-dir DIR [--name "Elora Christine Bailey"]`"""
    import argparse
    import pathlib

    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-dir", required=True, help="the data is copied here (JSON) before anything changes")
    ap.add_argument("--name", default=None)
    a = ap.parse_args(argv)
    d = pathlib.Path(a.backup_dir)
    d.mkdir(parents=True, exist_ok=True)
    snap = d / f"baby-member-before-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.json"
    snap.write_text(json.dumps(backup_snapshot(), indent=1, default=str))
    print("backup:", snap)
    print(json.dumps(ensure_baby_member(a.name)))
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
