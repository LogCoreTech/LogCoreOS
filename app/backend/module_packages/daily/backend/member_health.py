"""Health history for the grown-ups (and any family member), on the same kind of timeline as the baby's.

Where it lives, per member:
- the BABY keeps her records exactly where they always were (`baby_health_v1` in the family store). Nothing is
  moved or rewritten, so every old record reads as before. Both parents can read and write it.
- a GROWN-UP's records are one list in that person's OWN store (`member_health_v1`, owner = their account name).
  Private to that person by default (`DEFAULT_SHARE_WITH_SPOUSE`); a per-person switch lets the other parent(s)
  READ it. The owner writes it; the OTHER parent may ADD entries (never edit or hide), each stamped
  "Added by <name>" (+ " (via Altair)" when an agent key did it). Adding grants no read access: a parent still
  cannot read the other parent's private records through the screen, the API or the MCP tools.

Same rules as the baby's store: nothing is deleted ("hide" is reversible), each record says who logged it, no
Social Security numbers, plain facts only (no diagnosis text, no advice). Fixed choices are pickers and the server
refuses anything outside the set, on add and on edit alike (`clean_*` run for both).

Blood type is NOT stored here: it is the person's own Contacts record field (`blood_type`), read and written
there, so there is one copy."""

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from module_packages.daily.backend import baby, baby_health, baby_medical, retention
from module_packages.daily.backend.baby_medical import no_ssn, pick, _s, _key
from services import auth_service, contacts_service, family_scope
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "member_health_v1"
SETTINGS_KEY = "member_health_settings_v1"
BABY = "baby"
# The ONE default for privacy. False = each grown-up's record is private to them until they flip their own
# switch. Change this one line if the owner decides "both see both".
DEFAULT_SHARE_WITH_SPOUSE = False
# Owner 2026-12-27: this is a family-only app, so by default the other grown-up (and Altair on his key) may READ and
# ADD / FIX / HIDE a grown-up's HEALTH records. The record owner can turn it off any time. Journal, notes and
# everything outside health are never reachable through this switch.
DEFAULT_SPOUSE_WRITE = True
# A helper (Guest) only gets a grown-up's health once that grown-up switches this on for themselves.
DEFAULT_HELPER_HEALTH = False

ADULT_TYPES = ("vitals", "lab", "condition", "surgery", "medicine", "dose", "allergy", "vaccine", "appointment",
               "family_history", "postpartum", "document")

ADULT_LABS = {
    "a1c": ("A1C", "%"), "lipid_panel": ("Lipid panel", "mg/dL"), "cbc": ("CBC", ""), "cmp": ("CMP", ""),
    "tsh": ("Thyroid (TSH)", "mIU/L"), "vitamin_d": ("Vitamin D", "ng/mL"), "iron": ("Iron / ferritin", ""),
    "psa": ("PSA", "ng/mL"), "other": ("Other test", ""),
}
VITALS_WHERE = ("visit", "home cuff")
CONDITION_STATUS = ("active", "resolved")
ADULT_VACCINES = {"flu": "Flu", "tdap_td": "Tdap / Td", "covid": "COVID", "shingles": "Shingles",
                  "pneumonia": "Pneumonia", "hpv": "HPV", "hep_b": "Hepatitis B", "other": "Other"}
RELATIVES = ("mother", "father", "sister", "brother", "maternal grandmother", "maternal grandfather",
             "paternal grandmother", "paternal grandfather", "aunt", "uncle", "child", "other")
POSTPARTUM_KINDS = {
    "checkup_6wk": "6-week checkup", "bp_check": "Blood pressure check", "mood_screen": "Mood screening score",
    "bleeding": "Bleeding note", "stitches": "Stitches / healing note", "feeding": "Feeding / pumping note",
}
EPDS_MAX = 30
SEVERITIES = baby_medical.SEVERITIES
DOC_KINDS = ("lab_printout", "visit_summary", "imaging", "insurance", "other")

# Only shown where a page in the library backs it. There is no postpartum page in
# library/knowledge/baby-care/ yet (checked 2026-12-25), so the screen shows only this plain line.
POSTPARTUM_WARNING = "If something feels wrong, call her doctor."

EDITABLE = {
    "vitals": ("at", "sys", "dia", "pulse", "where", "note"),
    "lab": ("at", "value", "unit", "range", "where", "note", "flagged"),
    "condition": ("at", "name", "status", "ended_on", "note"),
    "surgery": ("at", "name", "where", "note"),
    "medicine": ("at", "name", "dose", "why", "stopped_on", "note"),
    "dose": ("at", "name", "dose", "note"),
    "allergy": ("at", "what", "reaction", "severity", "note"),
    "vaccine": ("at", "vaccine", "note"),
    "appointment": ("at", "title", "provider", "said", "note"),
    "family_history": ("at", "relative", "condition", "note"),
    "postpartum": ("at", "score", "wording", "sys", "dia", "pulse", "note", "baby_entry_id"),
    "document": ("at", "title", "doc_kind", "note"),
}


class AccessDenied(ValueError):
    """Someone asked for a record that is not theirs to see or change (the router answers 403)."""


# -- who is who -----------------------------------------------------------------------------------


def _spouses_of(owner: str) -> list[dict]:
    """The other grown-ups in the family (not guests, not the owner): the people a 'share' switch means."""
    return [u for u in auth_service.list_users()
            if u["name"] != owner and not family_scope.is_guest(u) and family_scope.is_parent(u)]


def resolve(viewer: dict, member: str | None) -> str:
    """The member a request is about: 'baby', or an account name. Blank / 'me' = the viewer."""
    raw = (member or "").strip()
    if raw.lower() in ("", "me", "mine", "self"):
        return viewer["name"]
    if raw.lower() in (BABY, "the baby"):
        return BABY
    for u in auth_service.list_users():
        if u["name"].lower() == raw.lower():
            return u["name"]
    raise ValueError(f"No family member named '{raw}'")


def settings(owner: str) -> dict:
    s = user_kv.get(owner, SETTINGS_KEY, {}) or {}
    return {"share_with_spouse": bool(s.get("share_with_spouse", DEFAULT_SHARE_WITH_SPOUSE)),
            "spouse_write": bool(s.get("spouse_write", DEFAULT_SPOUSE_WRITE)),
            "helper_health": bool(s.get("helper_health", DEFAULT_HELPER_HEALTH))}


def set_share(viewer: dict, share: bool, member: str | None = None) -> dict:
    """Only the owning grown-up flips their own switch (nobody can flip it for them)."""
    owner = resolve(viewer, member)
    if owner != viewer["name"]:
        raise AccessDenied("Only the person themselves can change who sees their health record.")
    if family_scope.is_guest(viewer):
        raise AccessDenied("Guests have no health record here.")
    user_kv.set(owner, SETTINGS_KEY, {**settings(owner), "share_with_spouse": bool(share)})
    return settings(owner)


def set_spouse_write(viewer: dict, allow: bool) -> dict:
    """'Let my spouse (and Altair on his key) add and fix my health history'. Only the owner flips it, on their own page."""
    if family_scope.is_guest(viewer):
        raise AccessDenied("Guests have no health record here.")
    user_kv.set(viewer["name"], SETTINGS_KEY, {**settings(viewer["name"]), "spouse_write": bool(allow)})
    return settings(viewer["name"])


def set_helper_health(viewer: dict, allow: bool) -> dict:
    """'Let a helper I'm picked for see and add to my health history'. Only the grown-up themselves flips it."""
    if family_scope.is_guest(viewer):
        raise AccessDenied("Guests have no health record here.")
    user_kv.set(viewer["name"], SETTINGS_KEY, {**settings(viewer["name"]), "helper_health": bool(allow)})
    return settings(viewer["name"])


def _helper_ok(viewer: dict, owner: str) -> bool:
    from services import helper_sections

    return helper_sections.health_ok(viewer, owner)


def _helper_members(viewer: dict) -> list[str]:
    from services import helper_sections

    return helper_sections.health_members(viewer)


def _spouse_may_write(viewer: dict, owner: str) -> bool:
    return (not family_scope.is_guest(viewer) and family_scope.is_parent(viewer)
            and any(u["name"] == owner for u in _spouses_of(viewer["name"])) and settings(owner)["spouse_write"])


def can_read(viewer: dict, owner: str, records: bool = True) -> bool:
    """records=True: the health RECORDS (timeline, medicines). The sleep log and wearable data pass records=False and
    keep the old rule (only the read-share switch), because the owner's order covered health records, not those."""
    if family_scope.is_guest(viewer):
        return records and _helper_ok(viewer, owner)
    if owner == BABY or owner == viewer["name"]:
        return True
    if not family_scope.is_parent(viewer):
        return False
    st = settings(owner)
    return st["share_with_spouse"] or (records and st["spouse_write"])


def _need_read(viewer: dict, owner: str, records: bool = True) -> None:
    if not can_read(viewer, owner, records):
        raise AccessDenied(f"{owner}'s health record is private.")


def _need_write(viewer: dict, owner: str, records: bool = True) -> None:
    if family_scope.is_guest(viewer):
        raise AccessDenied("Guests can't add to a health record.")
    if owner != BABY and owner != viewer["name"] and not (records and _spouse_may_write(viewer, owner)):
        raise AccessDenied(f"{owner} has not let a spouse change their health record. Only they can.")


def _need_add(viewer: dict, owner: str) -> None:
    """Adding: the person themselves, either parent for the baby, or the other parent for a grown-up (stamped).
    A helper: only for the people picked for them (and allowed, for a grown-up)."""
    if family_scope.is_guest(viewer):
        if _helper_ok(viewer, owner):
            return
        raise AccessDenied("You can only add to the health records a parent picked for you.")
    if owner == BABY or owner == viewer["name"]:
        return _need_write(viewer, owner)
    if not family_scope.is_parent(viewer):
        raise AccessDenied("Only a parent can add to another grown-up's health record.")
    if not any(u["name"] == owner for u in _spouses_of(viewer["name"])):
        raise AccessDenied(f"{owner} is not a grown-up in this family.")
    if not _spouse_may_write(viewer, owner):
        raise AccessDenied(f"{owner} has not let a spouse add to their health record. Only they can turn that on.")


def stamp_for(viewer: dict, owner: str) -> str:
    """'Added by Anthony' / 'Added by Anthony (via Altair)'; blank when the person added their own entry by hand."""
    via = bool(viewer.get("_api_key"))
    if owner == viewer["name"] and not via:
        return ""
    return f"Added by {viewer['name']}" + (" (via Altair)" if via else "")


# -- storage ---------------------------------------------------------------------------------------


def _load(owner: str) -> list[dict]:
    if owner == BABY:
        return baby_health._load()
    return (user_kv.get(owner, KEY, {"records": []}) or {"records": []}).get("records", [])


def _now(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _add(viewer: dict, owner: str, rtype: str, fields: dict, now=None, at=None) -> dict:
    _need_add(viewer, owner)
    if owner == BABY:
        return baby_health._add(viewer, rtype, fields, now, at)
    t = _now(now)
    rec: dict[str, Any] = {"id": uuid.uuid4().hex[:10], "type": rtype, "by": viewer["name"],
                           "created_at": _iso(t), "hidden": False, **fields}
    if stamp_for(viewer, owner):
        rec["added_by"] = stamp_for(viewer, owner)
    rec["at"] = _iso(baby._parse(at, viewer["name"], "at")) if at else _iso(t)

    def mutate(cur):
        cur = cur or {"records": []}
        cur["records"].append(rec)
        return cur

    user_kv.update(owner, KEY, mutate, {"records": []})
    return rec


# -- cleaners: ONE set of checks, used by add AND edit --------------------------------------------------


def _int(v, name, lo, hi):
    if v in (None, ""):
        return None
    n = float(v)
    if not lo <= n <= hi:
        raise ValueError(f"{name} looks wrong")
    return int(round(n))


def clean_vitals(sys=None, dia=None, pulse=None, where="visit", note="") -> dict:
    s_, d_, p_ = _int(sys, "systolic", 40, 300), _int(dia, "diastolic", 20, 200), _int(pulse, "pulse", 20, 250)
    if s_ is None and d_ is None and p_ is None:
        raise ValueError("Add a blood pressure (top and bottom number) or a pulse")
    if (s_ is None) != (d_ is None):
        raise ValueError("Blood pressure needs both numbers (top and bottom)")
    f = {"sys": s_, "dia": d_, "pulse": p_, "where": pick(where or "visit", VITALS_WHERE, "where"), "note": _s(note)}
    no_ssn(f["note"])
    return f


def clean_adult_lab(test, value, unit="", range="", where="", note="", flagged=None) -> dict:
    raw = _s(test, 80)
    k = _key(raw)
    if k == "blood_type":
        raise ValueError("Blood type lives on the person's profile (Contacts), not here: use set_member_blood_type")
    if k in ("hba1c", "a1c"):
        k = "a1c"
    if k in ("lipid", "lipids", "cholesterol"):
        k = "lipid_panel"
    if k in ("vitamin_d", "vit_d", "vitd"):
        k = "vitamin_d"
    if k in ("thyroid", "tsh"):
        k = "tsh"
    if k in ADULT_LABS:
        label, dunit = ADULT_LABS[k]
    else:
        k, label, dunit = "other", raw or "", ""
    if not label:
        raise ValueError("A lab needs a test name, like A1C")
    # the same cleaning the baby's labs use, so the flag rule is one rule
    f = baby_medical.clean_lab("other" if k == "other" else "glucose", value, unit or dunit, range, where, note, flagged)
    f.update({"test": k, "label": label, "unit": _s(unit, 30) or dunit})
    return f


def clean_condition(name, status="active", ended_on="", note="") -> dict:
    n = _s(name, 200)
    if not n:
        raise ValueError("A condition needs a name, as the doctor's paperwork words it")
    f = {"name": n, "status": pick(status or "active", CONDITION_STATUS, "status"), "ended_on": _s(ended_on, 10), "note": _s(note)}
    if f["status"] == "active":
        f["ended_on"] = ""
    no_ssn(n, f["note"])
    return f


def clean_surgery(name, where="", note="") -> dict:
    n = _s(name, 200)
    if not n:
        raise ValueError("A surgery or procedure needs a name")
    f = {"name": n, "where": _s(where, 200), "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_medicine(name, dose="", why="", stopped_on="", note="") -> dict:
    n = _s(name, 200)
    if not n:
        raise ValueError("A medicine needs a name")
    f = {"name": n, "dose": _s(dose, 100), "why": _s(why, 300), "stopped_on": _s(stopped_on, 10), "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_dose(name, dose="", note="") -> dict:
    n = _s(name, 200)
    if not n:
        raise ValueError("A dose needs the medicine's name")
    f = {"name": n, "dose": _s(dose, 100), "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_adult_vaccine(vaccine, note="") -> dict:
    k = _key(vaccine)
    k = {"tdap": "tdap_td", "td": "tdap_td", "tetanus": "tdap_td", "hepb": "hep_b", "hepatitis_b": "hep_b",
         "covid_19": "covid", "influenza": "flu"}.get(k, k)
    if k not in ADULT_VACCINES:
        raise ValueError("vaccine must be one of " + ", ".join(ADULT_VACCINES))
    f = {"vaccine": k, "label": ADULT_VACCINES[k], "note": _s(note)}
    no_ssn(f["note"])
    return f


def clean_family_history(relative, condition, note="") -> dict:
    rel = pick(relative, RELATIVES, "relative")
    c = _s(condition, 200)
    if not c:
        raise ValueError("Family history needs the condition")
    f = {"relative": rel, "condition": c, "note": _s(note)}
    no_ssn(c, f["note"])
    return f


def clean_appointment(title="Visit", provider="", said="", note="") -> dict:
    f = {"title": _s(title, 200) or "Visit", "provider": _s(provider, 200), "said": _s(said), "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_postpartum(kind, score=None, wording="", sys=None, dia=None, pulse=None, note="", baby_entry_id="") -> dict:
    k = _key(kind)
    k = {"6_week": "checkup_6wk", "six_week": "checkup_6wk", "checkup": "checkup_6wk", "bp": "bp_check", "mood": "mood_screen",
         "epds": "mood_screen", "pump": "feeding", "pumping": "feeding"}.get(k, k)
    if k not in POSTPARTUM_KINDS:
        raise ValueError("postpartum kind must be one of " + ", ".join(POSTPARTUM_KINDS))
    f: dict[str, Any] = {"kind": k, "label": POSTPARTUM_KINDS[k], "score": None, "wording": "", "sys": None, "dia": None,
                         "pulse": None, "note": _s(note)}
    if k == "mood_screen":
        # A plain number the clinic gave, and the clinic's own words. Never a diagnosis from us.
        f["score"] = _int(score, "score", 0, EPDS_MAX)
        if f["score"] is None:
            raise ValueError("A mood screening needs the score as a plain number")
        f["wording"] = _s(wording, 500)
    elif k == "bp_check":
        v = clean_vitals(sys, dia, pulse, "visit", "")
        f.update({"sys": v["sys"], "dia": v["dia"], "pulse": v["pulse"]})
        if f["sys"] is None:
            raise ValueError("A blood pressure check needs both numbers")
    link = _s(baby_entry_id, 40)
    if link and k == "feeding":
        if not any(e["id"] == link for e in baby._load()):
            raise ValueError("No such feed in the baby's log to link to")
        f["baby_entry_id"] = link
    no_ssn(f["wording"], f["note"])
    return f


def clean_document_meta(title, doc_kind="other", note="") -> dict:
    t = _s(title, 200)
    if not t:
        raise ValueError("A paper needs a title")
    return {"title": t, "doc_kind": pick(doc_kind or "other", DOC_KINDS, "document kind"), "note": _s(note)}


# -- writing: every function takes the member (by name) and a past time ----------------------------------


def _log(viewer, member, rtype, fields, at=None, now=None) -> dict:
    owner = resolve(viewer, member)
    if owner == BABY:
        raise ValueError("That record type is for grown-ups. For the baby use her own tools (log_baby_*).")
    return _add(viewer, owner, rtype, fields, now, at)


def log_vitals(viewer, member=None, sys=None, dia=None, pulse=None, where="visit", note="", at=None, now=None):
    return _log(viewer, member, "vitals", clean_vitals(sys, dia, pulse, where, note), at, now)


def log_lab(viewer, member=None, test="", value="", unit="", range="", where="", note="", flagged=None, at=None, now=None):
    owner = resolve(viewer, member)
    if owner == BABY:
        return baby_medical.log_lab(viewer, test, value, unit, range, where, note, flagged, at, now)
    return _add(viewer, owner, "lab", clean_adult_lab(test, value, unit, range, where, note, flagged), now, at)


def log_condition(viewer, member=None, name="", status="active", ended_on="", note="", at=None, now=None):
    return _log(viewer, member, "condition", clean_condition(name, status, ended_on, note), at, now)


def log_surgery(viewer, member=None, name="", where="", note="", at=None, now=None):
    return _log(viewer, member, "surgery", clean_surgery(name, where, note), at, now)


def log_medicine(viewer, member=None, name="", dose="", why="", stopped_on="", note="", at=None, now=None):
    return _log(viewer, member, "medicine", clean_medicine(name, dose, why, stopped_on, note), at, now)


def log_dose(viewer, member=None, name="", dose="", note="", at=None, now=None):
    """One dose taken, at a time (default now). Shows on the timeline; the medicine view works out 'next due'."""
    return _log(viewer, member, "dose", clean_dose(name, dose, note), at, now)


def log_allergy(viewer, member=None, what="", reaction="", severity="unknown", note="", at=None, now=None):
    owner = resolve(viewer, member)
    if owner == BABY:
        return baby_medical.log_allergy(viewer, what, reaction, severity, note, at, now)
    return _add(viewer, owner, "allergy", baby_medical.clean_allergy(what, reaction, severity, note), now, at)


def log_vaccine(viewer, member=None, vaccine="", note="", at=None, now=None):
    return _log(viewer, member, "vaccine", clean_adult_vaccine(vaccine, note), at, now)


def log_appointment(viewer, member=None, title="Visit", provider="", said="", note="", at=None, now=None):
    return _log(viewer, member, "appointment", clean_appointment(title, provider, said, note), at, now)


def log_family_history(viewer, member=None, relative="", condition="", note="", at=None, now=None):
    return _log(viewer, member, "family_history", clean_family_history(relative, condition, note), at, now)


def log_postpartum(viewer, member=None, kind="", score=None, wording="", sys=None, dia=None, pulse=None, note="",
                   baby_entry_id="", at=None, now=None):
    return _log(viewer, member, "postpartum", clean_postpartum(kind, score, wording, sys, dia, pulse, note, baby_entry_id), at, now)


ADD_FUNCS = {
    "vitals": log_vitals, "lab": log_lab, "condition": log_condition, "surgery": log_surgery, "medicine": log_medicine,
    "dose": log_dose, "allergy": log_allergy, "vaccine": log_vaccine, "appointment": log_appointment,
    "family-history": log_family_history, "postpartum": log_postpartum,
}


# -- blood type: the profile's own field, one copy -------------------------------------------------------


def get_blood_type(viewer: dict, member: str | None = None) -> dict:
    owner = resolve(viewer, member)
    _need_read(viewer, owner)
    if owner == BABY:
        from module_packages.daily.backend import baby_profile
        return {"member": BABY, "blood_type": baby_profile.get().get("blood_type") or ""}
    c = contacts_service.get_self_contact(owner)
    return {"member": owner, "blood_type": (c or {}).get("blood_type") or ""}


def set_blood_type(viewer: dict, member: str | None = None, blood_type: str = "") -> dict:
    owner = resolve(viewer, member)
    _need_write(viewer, owner)
    bt = pick(blood_type, baby_medical.BLOOD_TYPES, "blood type")
    if owner == BABY:
        from module_packages.daily.backend import baby_profile
        baby_profile.update(viewer, {"blood_type": bt})
    else:
        c = contacts_service.get_self_contact(owner, create_if_missing=True)
        contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {"blood_type": bt}, viewer=owner)
    return {"member": owner, "blood_type": bt}


# -- editing: same checks as adding, only the owner (or a parent for the baby) -----------------------------


def edit_record(viewer: dict, record_id: str, member: str | None = None, **changes) -> dict:
    owner = resolve(viewer, member)
    _need_write(viewer, owner)
    if owner == BABY:
        return baby_health.edit_record(viewer, record_id, **changes)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"records": []}
        for r in cur["records"]:
            if r["id"] != record_id:
                continue
            ok = EDITABLE.get(r["type"], ())
            new = dict(r)
            if viewer["name"] != owner:
                new["edited_by"] = f"Edited by {viewer['name']}" + (" (via Altair)" if viewer.get("_api_key") else "")
            for k, v in changes.items():
                if k not in ok or v is None:
                    continue
                if k == "at":
                    if not str(v).strip():
                        raise ValueError("'at' can't be empty; leave it out to keep the old time")
                    v = _iso(baby._parse(v, viewer["name"], "at"))
                elif k in ("sys", "dia", "pulse", "score"):
                    v = _int(v, k, 0, 300) if v != "" else None
                elif k == "flagged":
                    v = bool(v)
                else:
                    v = str(v).strip()
                new[k] = v
            _revalidate(new, changes)
            r.clear()
            r.update(new)
            box["r"] = dict(r)
        return cur

    user_kv.update(owner, KEY, mutate, {"records": []})
    if "r" not in box:
        raise ValueError("No such record")
    return box["r"]


def _revalidate(n: dict, changes: dict | None = None) -> None:
    """The add path's checks, run on the edited record (so an edit can't slip in a value add would refuse)."""
    t = n["type"]
    if t == "vitals":
        n.update(clean_vitals(n.get("sys"), n.get("dia"), n.get("pulse"), n.get("where") or "visit", n.get("note", "")))
    elif t == "lab":
        keep_label = n.get("label") if n.get("test") == "other" else None
        c = clean_adult_lab(n.get("test"), n.get("value"), n.get("unit", ""), n.get("range", ""), n.get("where", ""),
                            n.get("note", ""), (changes or {}).get("flagged"))  # an old forced flag never sticks
        if not ({"value", "range", "flagged"} & set(changes or {})):
            c["flagged"] = bool(n.get("flagged"))  # a note/time edit keeps a hand-set flag, as the baby labs do
        n.update(c)
        if keep_label:
            n["label"] = keep_label
    elif t == "condition":
        n.update(clean_condition(n.get("name"), n.get("status"), n.get("ended_on", ""), n.get("note", "")))
    elif t == "surgery":
        n.update(clean_surgery(n.get("name"), n.get("where", ""), n.get("note", "")))
    elif t == "medicine":
        n.update(clean_medicine(n.get("name"), n.get("dose", ""), n.get("why", ""), n.get("stopped_on", ""), n.get("note", "")))
    elif t == "dose":
        n.update(clean_dose(n.get("name"), n.get("dose", ""), n.get("note", "")))
    elif t == "allergy":
        n.update(baby_medical.clean_allergy(n.get("what"), n.get("reaction", ""), n.get("severity") or "unknown", n.get("note", "")))
    elif t == "vaccine":
        n.update(clean_adult_vaccine(n.get("vaccine"), n.get("note", "")))
    elif t == "appointment":
        n.update(clean_appointment(n.get("title"), n.get("provider", ""), n.get("said", ""), n.get("note", "")))
    elif t == "family_history":
        n.update(clean_family_history(n.get("relative"), n.get("condition"), n.get("note", "")))
    elif t == "postpartum":
        n.update(clean_postpartum(n.get("kind"), n.get("score"), n.get("wording", ""), n.get("sys"), n.get("dia"), n.get("pulse"), n.get("note", ""), n.get("baby_entry_id", "")))
    elif t == "document":
        n.update(clean_document_meta(n.get("title"), n.get("doc_kind"), n.get("note", "")))


def set_hidden(viewer: dict, record_id: str, member: str | None = None, hidden: bool = True) -> dict:
    owner = resolve(viewer, member)
    _need_write(viewer, owner)
    if owner == BABY:
        return baby_health.set_hidden(viewer, record_id, hidden)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"records": []}
        for r in cur["records"]:
            if r["id"] == record_id:
                retention.stamp(r, hidden)
                box["r"] = dict(r)
        return cur

    user_kv.update(owner, KEY, mutate, {"records": []})
    if "r" not in box:
        raise ValueError("No such record")
    return box["r"]


# -- reading: the same timeline row shape the baby's screen already draws ------------------------------------


def _bp(r):
    return f'{r["sys"]}/{r["dia"]}' if r.get("sys") is not None else ""


def _row(r: dict) -> dict:
    ty = r["type"]
    title, value, detail, flag = ty.replace("_", " ").capitalize(), "", "", bool(r.get("flagged"))
    extra: dict[str, Any] = {}
    if ty == "vitals":
        title = "Blood pressure / pulse"
        value = " · ".join(x for x in (_bp(r), f'pulse {r["pulse"]}' if r.get("pulse") else "") if x)
        detail = r.get("where", "")
    elif ty == "lab":
        title = r["label"]
        value = " ".join(x for x in (r["value"], r.get("unit", "")) if x)
        extra["edit_value"] = r["value"]
        detail = " · ".join(x for x in (("range " + r["range"]) if r.get("range") else "", r.get("where", "")) if x)
    elif ty == "condition":
        title, value = "Condition", r["name"]
        detail = r.get("status", "") + (f' · ended {r["ended_on"]}' if r.get("ended_on") else "")
    elif ty == "surgery":
        title, value, detail = "Surgery / procedure", r["name"], r.get("where", "")
    elif ty == "medicine":
        title, value = r["name"], r.get("dose", "")
        detail = " · ".join(x for x in (r.get("why", ""), f'stopped {r["stopped_on"]}' if r.get("stopped_on") else "ongoing") if x)
    elif ty == "dose":
        title, value, detail = "Dose: " + r["name"], r.get("dose", ""), "taken"
    elif ty == "allergy":
        title, value = "Allergy / reaction", r["what"]
        detail = " · ".join(x for x in (r.get("reaction", ""), r.get("severity", "") if r.get("severity") != "unknown" else "") if x)
    elif ty == "vaccine":
        title, value = "Vaccine", r.get("label", r.get("vaccine", ""))
    elif ty == "appointment":
        title, value, detail = r.get("title", "Visit"), r.get("provider", ""), r.get("said", "")
    elif ty == "family_history":
        title, value = "Family history", f'{r["relative"]}: {r["condition"]}'
    elif ty == "postpartum":
        title = r["label"]
        if r["kind"] == "mood_screen":
            value = f'score {r["score"]}'
            detail = r.get("wording", "")
        elif r["kind"] == "bp_check":
            value = _bp(r)
    elif ty == "document":
        title, value = r["title"], r.get("doc_kind", "")
    if r.get("note"):
        detail = " · ".join(x for x in (detail, r["note"]) if x)
    row = {"id": r["id"], "kind": ty, "source": "health", "ts": r.get("at", ""), "title": title, "value": value,
           "detail": detail, "flag": flag, "by": r.get("by", ""), "added_by": r.get("added_by", ""), "edited_by": r.get("edited_by", ""), "hidden": bool(r.get("hidden")), "editable": True, **extra}
    if flag:
        row["ask_doctor"] = "Outside the range printed on the result. Ask your doctor." if r.get("range") else "Flagged result. Ask your doctor."
    return row


# Screen-only filter: items that only fit one sex are not offered for the other. Saved records are never
# touched or hidden by this. Key = a Health add-button / filter chip ("postpartum") or a lab test ("lab:psa").
SEX_ONLY = {"postpartum": "female", "lab:psa": "male"}


def sex_of(owner: str) -> str:
    """"female", "male" or "" (unknown: show everything), from the person's own Contacts record."""
    try:
        from services import contacts_service

        g = ((contacts_service.get_self_contact(owner) or {}).get("gender") or "").strip().lower()
    except Exception:
        return ""
    return g if g in ("female", "male") else ""


def timeline(viewer: dict, member: str | None = None, kinds: list[str] | None = None, include_hidden: bool = False,
             limit: int = 500, before: str | None = None) -> dict:
    """ONE list for a member, newest first. The baby's goes through her own timeline (all her old records
    read as before); a grown-up's is built here. Refuses someone else's private record."""
    owner = resolve(viewer, member)
    _need_read(viewer, owner)
    include_hidden = bool(include_hidden) and (owner == BABY or owner == viewer["name"]) and not family_scope.is_guest(viewer)  # hidden rows stay the owner's
    if owner == BABY:
        out = baby_medical.timeline(viewer["name"], kinds, False, include_hidden, limit, before)
        return {"member": BABY, **out}
    wanted = set(kinds or [])
    bad = wanted - set(ADULT_TYPES)
    if bad:
        raise ValueError("unknown kind(s): " + ", ".join(sorted(bad)))
    rows = [_row(r) for r in _load(owner) if (include_hidden or not r.get("hidden")) and r["type"] in ADULT_TYPES
            and (not wanted or r["type"] in wanted)]
    if before:
        cut = baby._parse(before, viewer["name"], "before")
        rows = [r for r in rows if baby_medical._ts(r["ts"]) < cut]
    rows.sort(key=lambda r: baby_medical._ts(r["ts"]), reverse=True)
    return {"member": owner, "rows": rows[:limit], "total": len(rows), "kinds": list(ADULT_TYPES),
            "blood_type": (get_blood_type(viewer, owner)["blood_type"]),
            "spouse_write": settings(owner)["spouse_write"], "is_owner": owner == viewer["name"],
            "sex": sex_of(owner), "sex_only": SEX_ONLY,
            "warning": POSTPARTUM_WARNING if any(r["type"] == "postpartum" for r in _load(owner)) else ""}


def export_rows(viewer: dict, member: str | None = None) -> dict:
    owner = resolve(viewer, member)
    _need_read(viewer, owner)
    if owner == BABY:
        return {"member": BABY, **baby_medical.export_rows(viewer["name"])}
    tl = timeline(viewer, owner, limit=100000)
    return {"member": owner, "rows": list(reversed(tl["rows"])), "blood_type": tl["blood_type"],
            "allergies": [r for r in _load(owner) if r["type"] == "allergy" and not r.get("hidden")],
            "profile_note": "Plain facts as entered by the person. This is not medical advice."}


def members_for(viewer: dict) -> list[dict]:
    """Whose history this person can open: the baby, themselves, and a grown-up who shared with them.
    A helper gets only the people picked for them."""
    if family_scope.is_guest(viewer):
        from module_packages.daily.backend import baby_profile

        return [{"member": m, "me": False, "helper": True,
                 "label": ((baby_profile.get() or {}).get("name") or "Baby") if m == BABY else m}
                for m in _helper_members(viewer)]
    out = [{"member": viewer["name"], "me": True, "share_with_spouse": settings(viewer["name"])["share_with_spouse"],
            "spouse_write": settings(viewer["name"])["spouse_write"],
            "helper_health": settings(viewer["name"])["helper_health"]},
           {"member": BABY, "me": False}]
    for u in _spouses_of(viewer["name"]):
        if can_read(viewer, u["name"]):
            out.append({"member": u["name"], "me": False, "shared": True})
    return out


# -- documents (a photo or PDF of a paper): kept in the person's own folder on this box ----------------------


def _doc_dir(owner: str):
    from services.file_service import user_path

    return user_path(owner) / "Health" / "documents"


def add_document(viewer, member, data: bytes, content_type: str, title="", kind="other", note="", at=None, now=None) -> dict:
    owner = resolve(viewer, member)
    if owner == BABY:
        return baby_medical.add_document(viewer, data, content_type, title, kind, None, note, at, now)
    _need_write(viewer, owner)
    ext = baby_medical.DOC_TYPES.get(content_type or "")
    if not ext:
        raise ValueError("Only a PDF, or a JPEG, PNG, WebP or HEIC photo")
    if len(data) > baby_medical.DOC_MAX:
        raise ValueError("A document must be under 15 MB")
    if baby_medical.doc_kind(data) != ext:
        raise ValueError("That file isn't really a " + ext.upper())
    meta = clean_document_meta(title or "Paper", kind, note)
    no_ssn(meta["title"], meta["note"])
    name = f"{uuid.uuid4().hex[:10]}.{ext}"
    d = _doc_dir(owner)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(data)  # the file first: no record ever points at a missing file
    try:
        return _add(viewer, owner, "document", {**meta, "file": name, "ext": ext, "size": len(data)}, now, at)
    except Exception:
        (d / name).unlink(missing_ok=True)
        raise


def document_file(viewer: dict, member: str | None, record_id: str):
    owner = resolve(viewer, member)
    _need_read(viewer, owner)
    if owner == BABY:
        return baby_medical.document_file(record_id)
    for r in _load(owner):
        if r["id"] == record_id and r["type"] == "document" and not r.get("hidden"):
            p = _doc_dir(owner) / r["file"]
            if p.exists():
                return p, baby_medical.DOC_MIME.get(r["ext"], "application/octet-stream")
    return None, None
