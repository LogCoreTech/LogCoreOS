"""The baby's profile and birth record, shared by the family.

One JSON value in the family store ("baby_profile_v1"). Every field may stay
blank at first and be filled in later. The baby is also made a person in
Contacts (family pool, relationship "child") so there is a profile page and a
history; birthday, blood type, length and weight are copied onto that record.
Plain facts only. Nothing is deleted."""

from typing import Any

from services import contacts_service, family_scope, profiles_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "baby_profile_v1"
TEXT = (
    "name", "birth_date", "birth_time", "place", "hospital", "pediatrician", "delivery_type",
    "blood_type", "notes",
)
NUMBERS = ("birth_weight_oz", "length_in", "head_circumference_in", "apgar_1", "apgar_5")
FIELDS = TEXT + NUMBERS + ("contact_id",)
LB = 0.45359237 / 16  # kg per oz


def get() -> dict:
    return {k: v for k, v in (user_kv.get(FAMILY_STORE, KEY) or {}).items()}


def _can_write(user: dict) -> None:
    if family_scope.is_guest(user):
        raise ValueError("Guests can't change the baby profile.")


def _clean(changes: dict) -> dict:
    out: dict[str, Any] = {}
    for k, v in changes.items():
        if k in ("contact_id",) or v is None:
            continue
        if k in TEXT:
            out[k] = str(v).strip()[:2000]
        elif k in NUMBERS:
            if v == "":
                out[k] = None
                continue
            n = float(v)
            if k.startswith("apgar") and not 0 <= n <= 10:
                raise ValueError("APGAR is 0 to 10")
            if n < 0:
                raise ValueError(f"{k} can't be negative")
            out[k] = n
    if out.get("birth_date"):
        from datetime import date

        date.fromisoformat(out["birth_date"])  # ValueError if not YYYY-MM-DD
    if out.get("blood_type") and out["blood_type"] not in contacts_service.BLOOD_TYPES:
        raise ValueError("Unknown blood type")
    return out


def _sync_contact(user: dict, prof: dict, is_new: bool) -> dict:
    """Make or update the baby's Contacts record; returns the profile with contact_id."""
    data: dict[str, Any] = {"relationship": "child"}
    data["name"] = prof.get("name") or "Baby"
    if prof.get("birth_date"):
        data["birthday"] = prof["birth_date"]
    if prof.get("blood_type"):
        data["blood_type"] = prof["blood_type"]
    if prof.get("length_in"):
        data["height_cm"] = round(prof["length_in"] * 2.54, 1)
    if prof.get("birth_weight_oz"):
        data["weight_kg"] = round(prof["birth_weight_oz"] * LB, 2)
    pool = contacts_service.pool_for()
    cid = prof.get("contact_id")
    if cid and contacts_service.get_contact(pool, cid):
        contacts_service.update_contact(pool, cid, data)
        return prof
    data["tags"] = ["baby"]
    contact = contacts_service.create_contact(pool, data, created_by=user["name"])
    prof["contact_id"] = contact["id"]
    note = "Born" + (f" {prof['birth_date']}" if prof.get("birth_date") else "")
    if prof.get("place") or prof.get("hospital"):
        note += f" at {prof.get('hospital') or prof.get('place')}"
    try:
        profiles_service.add_note_in_store(pool, contact, note + ".", prof.get("birth_date") or "")
    except Exception:  # the profile page must never block the record
        pass
    return prof


def update(user: dict, changes: dict) -> dict:
    """Create or change the profile; only fields given change."""
    _can_write(user)
    clean = _clean(changes)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = dict(cur or {})
        box["new"] = "contact_id" not in cur
        cur.update(clean)
        cur["updated_by"] = user["name"]
        box["prof"] = cur
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {})
    prof = _sync_contact(user, dict(box["prof"]), box["new"])
    if prof.get("contact_id") != box["prof"].get("contact_id"):
        user_kv.update(FAMILY_STORE, KEY, lambda cur: {**(cur or {}), "contact_id": prof["contact_id"]}, {})
    return prof


def create_birth_record(user: dict, changes: dict) -> dict:
    """The birth record: same as update, but refuses to overwrite an existing record."""
    if get().get("birth_date"):
        raise ValueError("A birth record already exists; use update_baby_profile to change it")
    return update(user, changes)
