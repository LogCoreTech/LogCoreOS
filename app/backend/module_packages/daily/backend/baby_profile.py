"""The baby's profile and birth record, shared by the family.

One JSON value in the family store ("baby_profile_v1"). Every field may stay
blank at first and be filled in later. The baby is also made a person in
Contacts (family pool, relationship "child") so there is a profile page and a
history; birthday, blood type, length and weight are copied onto that record.
Plain facts only. Nothing is deleted."""

from typing import Any

from module_packages.daily.backend import baby_medical
from services import contacts_service, family_scope, profiles_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "baby_profile_v1"
TEXT = (
    "name", "sex", "birth_date", "birth_time", "place", "hospital", "pediatrician", "delivery_type",
    "blood_type", "notes",
)
NUMBERS = ("birth_weight_oz", "length_in", "head_circumference_in", "apgar_1", "apgar_5")
FIELDS = TEXT + NUMBERS + ("contact_id", "member_id", "member_name", "feed_unit", "feed_timer_limit", "feed_side_mode", "feed_interval_hours", "day_interval_h", "night_interval_h", "night_start", "night_end", "wet_diaper_min_doctor")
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
    if changes.get("feed_unit") is not None:
        u = str(changes["feed_unit"]).strip().lower()
        if u not in ("oz", "ml"):
            raise ValueError("feed_unit must be oz or ml")
        out["feed_unit"] = u
    if changes.get("feed_side_mode") is not None:
        m = {"both": "both", "l": "L", "left": "L", "r": "R", "right": "R"}.get(str(changes["feed_side_mode"]).strip().lower())
        if not m:
            raise ValueError("feed_side_mode must be both, L or R")
        out["feed_side_mode"] = m
    for k in ("day_interval_h", "night_interval_h", "feed_interval_hours"):
        if changes.get(k) is not None and changes.get(k) != "":
            h = float(changes[k])
            if not 2 <= h <= 6 or (h * 2) != int(h * 2):
                raise ValueError(f"{k} is 2 to 6 hours in half-hour steps")
            out["day_interval_h" if k == "feed_interval_hours" else k] = h
    if "wet_diaper_min_doctor" in changes:  # her doctor's wet-diaper number; blank or null clears it
        v = changes["wet_diaper_min_doctor"]
        if v is None or (isinstance(v, str) and not v.strip()):
            out["wet_diaper_min_doctor"] = None
        else:
            try:
                f = float(v)
            except (TypeError, ValueError):
                raise ValueError("Wet diapers per day (doctor) must be a whole number from 1 to 20") from None
            if isinstance(v, bool) or f != int(f) or not 1 <= f <= 20:
                raise ValueError("Wet diapers per day (doctor) must be a whole number from 1 to 20")
            out["wet_diaper_min_doctor"] = int(f)
    for k in ("night_start", "night_end"):
        if changes.get(k) is not None and changes.get(k) != "":
            try:
                hh, mm = str(changes[k]).split(":")
                out[k] = f"{int(hh):02d}:{int(mm):02d}"
                assert 0 <= int(hh) < 24 and 0 <= int(mm) < 60
            except (ValueError, AssertionError):
                raise ValueError(f"{k} must be a time like 22:00") from None
    if changes.get("feed_timer_limit") is not None:
        n = int(float(changes["feed_timer_limit"]))
        if not 5 <= n <= 240:
            raise ValueError("feed_timer_limit is 5 to 240 minutes")
        out["feed_timer_limit"] = n
    if out.get("birth_date"):
        from datetime import date

        date.fromisoformat(out["birth_date"])  # ValueError if not YYYY-MM-DD
    if out.get("sex"):
        from module_packages.daily.backend import baby_growth

        k = baby_growth.sex_key(out["sex"])
        if not k:
            raise ValueError("sex must be boy or girl (it picks the WHO growth chart)")
        out["sex"] = "boy" if k == "boys" else "girl"
    if out.get("blood_type"):
        out["blood_type"] = baby_medical.pick(out["blood_type"], baby_medical.BLOOD_TYPES, "blood type")
    if out.get("delivery_type"):
        out["delivery_type"] = baby_medical.pick(out["delivery_type"], baby_medical.DELIVERY_TYPES, "delivery")
    return out


def _sync_contact(user: dict, prof: dict) -> bool:
    """Make or update the baby's Contacts record and set prof["contact_id"].
    Runs inside the profile's row lock so two saves can't both create one.
    Returns True when a new record was made."""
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
        return False
    data["tags"] = ["baby"]
    contact = contacts_service.create_contact(pool, data, created_by=user["name"])
    prof["contact_id"] = contact["id"]
    return True


def _birth_note(prof: dict) -> None:
    pool = contacts_service.pool_for()
    contact = contacts_service.get_contact(pool, prof["contact_id"])
    note = "Born" + (f" {prof['birth_date']}" if prof.get("birth_date") else "")
    if prof.get("place") or prof.get("hospital"):
        note += f" at {prof.get('hospital') or prof.get('place')}"
    try:
        profiles_service.add_note_in_store(pool, contact, note + ".", prof.get("birth_date") or "")
    except Exception:  # the profile page must never block the record
        pass


def update(user: dict, changes: dict) -> dict:
    """Create or change the profile; only fields given change."""
    _can_write(user)
    clean = _clean(changes)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = dict(cur or {})
        cur.update(clean)
        cur["updated_by"] = user["name"]
        box["new"] = _sync_contact(user, cur)  # inside the lock: no duplicate contacts
        box["prof"] = cur
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {})
    if box["new"]:
        _birth_note(box["prof"])
    return box["prof"]


def create_birth_record(user: dict, changes: dict) -> dict:
    """The birth record: same as update, but refuses to overwrite an existing record."""
    if get().get("birth_date"):
        raise ValueError("A birth record already exists; use update_baby_profile to change it")
    return update(user, changes)
