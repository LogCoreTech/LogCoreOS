"""Baby health, growth, visits, vaccines and firsts, shared by the family.

One JSON value in the family store (`_household`, key "baby_health_v1"): a
list of records, each with a `type`. Same rules as the feed log: nothing is
ever deleted ("remove" hides a record and it can be restored), every record
says who logged it, and guests can neither read nor write. Photos are files in
the family folder of this box (Baby/photos under the family pool); they never
leave it.

Plain facts only. The one safety fact shown is the AAP rule for a baby under
3 months: a temperature of 100.4 F (38 C) or higher means call the doctor now.
Nothing here gives medical advice."""

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from module_packages.daily.backend import baby, baby_growth, baby_meds, baby_medical, baby_profile, baby_vaccines, retention
from services import contacts_service, family_scope
from services.file_service import user_path
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "baby_health_v1"
TYPES = ("temp", "measure", "jaundice", "medicine", "symptom", "appointment", "vaccine", "milestone") + baby_medical.NEW_TYPES
FEVER_F = 100.4
FEVER_RULE = (
    "Under 3 months old: a temperature of 100.4 F (38 C) or higher means call the doctor now. "
    "Source: American Academy of Pediatrics (HealthyChildren.org)."
)
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "image/heif": "heic"}
PHOTO_MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "heic": "image/heic"}
PHOTO_MAX = 10 * 1024 * 1024
_HEIC_BRANDS = (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1")


def photo_kind(data: bytes) -> str | None:
    """The real type of a photo from its first bytes (not the client's claim)."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return "heic"
    return None
EDITABLE = {
    "temp": ("at", "note", "method"),
    "measure": ("on", "weight_oz", "length_in", "head_in", "note"),
    "jaundice": ("at", "note", "bilirubin", "where"),
    "medicine": ("at", "name", "dose", "next_due", "note"),
    "symptom": ("at", "symptom", "note"),
    "appointment": ("at", "title", "provider", "questions", "said", "done"),
    "vaccine": ("done_on", "note"),
    "milestone": ("on", "title", "note"),
    # lab, screen, procedure, body event, allergy, document (the birth record changes through
    # baby_medical.set_birth, which also keeps the baby profile in step)
    **{k: v for k, v in baby_medical.EDITABLE.items() if k != "birth"},
}


def _now(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _load() -> list[dict]:
    return user_kv.get(FAMILY_STORE, KEY, {"records": []}).get("records", [])


def _day(value, user: str, now: datetime, name: str = "on") -> str:
    """A date (YYYY-MM-DD, "today", or a full time) as YYYY-MM-DD in the person's timezone."""
    if value in (None, "", "today"):
        return _now(now).astimezone(baby._tz(user)).date().isoformat()
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        date.fromisoformat(text)
        return text
    return baby._parse(text, user, name).astimezone(baby._tz(user)).date().isoformat()


def _add(user: dict, rtype: str, fields: dict, now: datetime | None, at: str | None = None) -> dict:
    baby._can_write(user)
    t = _now(now)
    rec: dict[str, Any] = {
        "id": uuid.uuid4().hex[:10], "type": rtype, "by": user["name"],
        "created_at": _iso(t), "hidden": False, **fields,
    }
    rec["at"] = _iso(baby._parse(at, user["name"], "at")) if at else _iso(t)
    if user.get("_api_key"):  # an agent key (Altair) did it for this parent
        rec["added_by"] = f"Added by {user['name']} (via Altair)"
    elif family_scope.is_guest(user):  # a helper
        rec["added_by"] = f"Added by {user['name']}"

    def mutate(cur):
        cur = cur or {"records": []}
        cur["records"].append(rec)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"records": []})
    return rec


def _num(v, name: str) -> float | None:
    if v in (None, ""):
        return None
    n = float(v)
    if n <= 0:
        raise ValueError(f"{name} must be more than 0")
    return n


def under_3_months(day: str) -> bool | None:
    b = baby_profile.get().get("birth_date")
    if not b:
        return None
    return date.fromisoformat(day) < baby_vaccines.add_months(date.fromisoformat(b), 3)


# -- a) health log ---------------------------------------------------------------


def log_temp(user, value, unit="F", at=None, note="", method="", now=None) -> dict:
    v = _num(value, "temperature")
    if v is None:
        raise ValueError("A temperature needs a number")
    u = (unit or "F").strip().upper()[:1]
    if u not in ("F", "C"):
        raise ValueError("unit must be F or C")
    f = v if u == "F" else v * 9 / 5 + 32
    if not 85 <= f <= 115:
        raise ValueError("That temperature looks wrong; check the number and unit (F or C)")
    rec = _add(user, "temp", {"f": round(f, 1), "c": round((f - 32) * 5 / 9, 1),
                              "note": (note or "").strip(),
                              "method": baby_medical.pick(method, baby_medical.TEMP_METHODS, "method", allow_blank=True)}, now, at)
    return _decorate(rec, user["name"])


def _temp_facts(f: float, day: str) -> dict:
    young = under_3_months(day)
    # No birth date: be safe and treat a fever as "call now" until the age is known.
    out: dict[str, Any] = {"under_3_months": young,
                           "call_doctor_now": bool((young or young is None) and f >= FEVER_F)}
    if young is None:
        out["fact"] = "Set the birth date in the baby profile so the age rule can be checked. " + FEVER_RULE
    elif young:
        out["fact"] = FEVER_RULE
    return out


def log_weight(user, weight_oz=None, lb=None, oz=None, on=None, note="", now=None) -> dict:
    total = weight_oz
    if total in (None, "") and (lb not in (None, "") or oz not in (None, "")):
        total = float(lb or 0) * 16 + float(oz or 0)
    return log_measure(user, weight_oz=total, on=on, note=note, now=now)


def log_measure(user, weight_oz=None, length_in=None, head_in=None, on=None, note="", now=None) -> dict:
    """A growth check: weight, length and/or head (US units), any one or more."""
    f = {"weight_oz": _num(weight_oz, "weight"), "length_in": _num(length_in, "length"),
         "head_in": _num(head_in, "head"), "note": (note or "").strip()}
    if not any(f[k] is not None for k in ("weight_oz", "length_in", "head_in")):
        raise ValueError("Give a weight, a length or a head measurement")
    if (f["weight_oz"] or 0) > 600 or (f["length_in"] or 0) > 50 or (f["head_in"] or 0) > 30:
        raise ValueError("That measurement looks wrong; weight is in ounces, length and head in inches")
    f["on"] = _day(on, user["name"], _now(now))
    rec = _add(user, "measure", f, now)
    return {**rec, **_growth_point(rec)}


def log_jaundice(user, note="", bilirubin=None, where="", at=None, now=None) -> dict:
    b = _num(bilirubin, "bilirubin")
    if not (note or "").strip() and b is None:
        raise ValueError("A jaundice note needs text or a bilirubin number")
    return _add(user, "jaundice", {"note": (note or "").strip(), "bilirubin": b, "where": (where or "").strip()}, now, at)


def log_medicine(user, name, dose="", at=None, interval_hours=None, next_due=None, note="", now=None) -> dict:
    nm = (name or "").strip()
    if not nm:
        raise ValueError("A medicine needs a name")
    fields: dict[str, Any] = {"name": nm, "dose": (dose or "").strip(), "note": (note or "").strip(), "next_due": None}
    when = baby._parse(at, user["name"], "at") if at else _now(now)
    if next_due:
        fields["next_due"] = _iso(baby._parse(next_due, user["name"], "next_due"))
    elif interval_hours not in (None, ""):
        fields["next_due"] = _iso(when + timedelta(hours=_num(interval_hours, "interval_hours")))
    rec = _add(user, "medicine", fields, now, at)
    planned = baby_meds.tick(user["name"], rec)  # ticks the matching planned dose, if a plan has one
    return {**rec, "planned_dose": planned} if planned else rec


def log_vitamin_d(user, dose="as directed", at=None, now=None) -> dict:
    """Vitamin D drops: next due is 24 hours later."""
    return log_medicine(user, "Vitamin D drops", dose=dose, at=at, interval_hours=24, now=now)


def log_symptom(user, symptom, note="", at=None, now=None) -> dict:
    if not (symptom or "").strip():
        raise ValueError("A symptom needs a few words")
    return _add(user, "symptom", {"symptom": symptom.strip(), "note": (note or "").strip()}, now, at)


# -- c) appointments and vaccines ----------------------------------------------


def _clean_questions(q) -> list[str]:
    if q is None:
        return []
    if isinstance(q, str):
        q = q.splitlines()
    return [str(x).strip() for x in q if str(x).strip()]


def add_appointment(user, at, title="Pediatrician visit", provider="", questions=None, said="", now=None) -> dict:
    if not at:
        raise ValueError("An appointment needs a date and time")
    return _add(user, "appointment", {
        "title": (title or "Pediatrician visit").strip(), "provider": (provider or "").strip(),
        "questions": _clean_questions(questions), "said": (said or "").strip(), "done": bool((said or "").strip()),
    }, now, at)


def mark_vaccine(user, code, done_on=None, note="", now=None) -> dict:
    code = (code or "").strip().lower()
    if code not in baby_vaccines.CODES:
        raise ValueError("Unknown vaccine code; see the schedule for codes like dtap-1")
    day = _day(done_on, user["name"], _now(now), "done_on")
    if any(r["type"] == "vaccine" and r["code"] == code and not r.get("hidden") for r in _load()):
        raise ValueError("That dose is already marked done; edit its date instead")
    return _add(user, "vaccine", {"code": code, "done_on": day, "note": (note or "").strip()}, now)


def vaccine_schedule(today: date | None = None) -> dict:
    done = {r["code"]: r for r in _load() if r["type"] == "vaccine" and not r.get("hidden")}
    return baby_vaccines.build(baby_profile.get().get("birth_date"), done, today or date.today())


# -- d) milestones and photos ----------------------------------------------------


def add_milestone(user, title, on=None, note="", now=None) -> dict:
    if not (title or "").strip():
        raise ValueError("A milestone needs a title, like 'First smile'")
    return _add(user, "milestone", {"title": title.strip(), "on": _day(on, user["name"], _now(now)),
                                    "note": (note or "").strip(), "photos": []}, now)


def photo_dir():
    return user_path(contacts_service.pool_for()) / "Baby" / "photos"


def add_photo(user, record_id: str, data: bytes, content_type: str, on: str | None = None, now=None) -> dict:
    baby._can_write(user)
    ext = PHOTO_TYPES.get(content_type or "")
    if not ext:
        raise ValueError("Only JPEG, PNG, WebP or HEIC photos")
    if len(data) > PHOTO_MAX:
        raise ValueError("A photo must be under 10 MB")
    if photo_kind(data) != ext:
        raise ValueError("That file isn't really a " + ext.upper() + " photo")
    day = _day(on, user["name"], _now(now))
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"records": []}
        for r in cur["records"]:
            if r["id"] == record_id and r["type"] == "milestone":
                n = len(r.setdefault("photos", []))
                r["photos"].append({"file": f"{record_id}-{n}.{ext}", "ext": ext, "on": day, "by": user["name"]})
                box["photo"], box["n"] = r["photos"][-1], n
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"records": []})
    if "photo" not in box:
        raise ValueError("No such milestone")
    d = photo_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / box["photo"]["file"]).write_bytes(data)
    return {"record_id": record_id, "index": box["n"], **box["photo"]}


def photo_file(record_id: str, index: int):
    for r in _load():
        if r["id"] == record_id and r["type"] == "milestone":
            if r.get("hidden"):
                return None, None  # hidden milestone: kept, but its photos aren't served
            ph = r.get("photos", [])
            if 0 <= index < len(ph):
                p = photo_dir() / ph[index]["file"]
                if p.exists():
                    return p, PHOTO_MIME.get(ph[index]["ext"], "application/octet-stream")
    return None, None


# -- reading and editing -------------------------------------------------------------


def _decorate(r: dict, tzname: str | None = None) -> dict:
    if r["type"] in ("lab", "screen"):
        return baby_medical._decorate(r)
    if r["type"] == "temp":
        dt = datetime.fromisoformat(r["at"])
        if tzname:
            dt = dt.astimezone(baby._tz(tzname))
        return {**r, **_temp_facts(r["f"], dt.date().isoformat())}
    return r


def list_records(rtype: str | None = None, include_hidden=False, limit: int = 100) -> dict:
    if rtype and rtype not in TYPES:
        raise ValueError("type must be one of " + ", ".join(TYPES))
    recs = [r for r in _load() if (not rtype or r["type"] == rtype) and (include_hidden or not r.get("hidden"))]
    recs.sort(key=lambda r: r["at"], reverse=True)
    out = [_decorate(r) for r in recs[:limit]]
    return {"records": out, "total": len(recs)}


def set_hidden(user, record_id, hidden=True) -> dict:
    baby._can_write(user)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"records": []}
        for r in cur["records"]:
            if r["id"] == record_id:
                retention.stamp(r, hidden)
                box["r"] = dict(r)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"records": []})
    if "r" not in box:
        raise ValueError("No such record")
    if box["r"]["type"] == "medicine":  # a hidden dose frees its planned dose; a restored one ticks again
        if hidden:
            baby_meds.untick(record_id)
        else:
            baby_meds.tick(user["name"], box["r"])
    return box["r"]


def edit_record(user, record_id, **changes) -> dict:
    baby._can_write(user)
    box: dict[str, Any] = {}
    now = datetime.now(timezone.utc)

    def mutate(cur):
        cur = cur or {"records": []}
        for r in cur["records"]:
            if r["id"] != record_id:
                continue
            ok = EDITABLE.get(r["type"], ())
            new = dict(r)
            for k, v in changes.items():
                if k not in ok or v is None:
                    continue
                if k == "at" and not str(v).strip():
                    raise ValueError("'at' can't be empty; leave it out to keep the old time")
                if k in ("at", "next_due"):
                    v = _iso(baby._parse(v, user["name"], k)) if str(v).strip() else None
                elif k in ("on", "done_on"):
                    v = _day(v, user["name"], now, k)
                elif k == "questions":
                    v = _clean_questions(v)
                elif k in ("weight_oz", "length_in", "head_in", "bilirubin"):
                    v = _num(v, k)
                elif k in ("done", "flagged"):
                    v = bool(v)
                elif k in baby_medical.TRI_FIELDS:
                    v = baby_medical._tri(v, k)
                elif k in baby_medical.NUM_FIELDS:
                    v = baby_medical._num(v, k, lo=0.0001, zero_ok=k in ("minutes_since_feed", "gap_s")) if v != "" else None
                elif k in baby_medical.LIST_FIELDS:
                    v = baby_medical._list(v, k)
                elif k == "method":
                    v = baby_medical.pick(v, baby_medical.TEMP_METHODS, "method", allow_blank=True)
                else:
                    v = str(v).strip()
                    if r["type"] in baby_medical.NEW_TYPES:
                        baby_medical.no_ssn(v)
                new[k] = v
            if new["type"] in baby_medical.NEW_TYPES:
                new = baby_medical.revalidate_edit(new, changes)
            if new["type"] == "procedure" and changes.get("at") and new.get("vaccine_record_id"):
                day = datetime.fromisoformat(new["at"]).astimezone(baby._tz(user["name"])).date().isoformat()
                for v in cur["records"]:
                    if v["id"] == new["vaccine_record_id"]:
                        v["done_on"] = day
            if new["type"] == "appointment" and new.get("said"):
                new["done"] = True
            r.clear()
            r.update(new)
            box["r"] = dict(r)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"records": []})
    if "r" not in box:
        raise ValueError("No such record")
    return box["r"]


# -- screens ----------------------------------------------------------------------------


def _growth_point(m: dict) -> dict:
    p = baby_profile.get()
    pt = {"on": m["on"], "id": m.get("id"),
          **baby_growth.to_metrics(m.get("weight_oz"), m.get("length_in"), m.get("head_in"))}
    return baby_growth.annotate(pt, p.get("birth_date"), p.get("sex"))


def growth() -> dict:
    """Every measurement (birth values from the profile first) with percentiles,
    plus the WHO percentile lines to draw. Needs the birth date; percentiles
    also need the sex (set in the baby profile)."""
    p = baby_profile.get()
    birth = p.get("birth_date")
    key = baby_growth.sex_key(p.get("sex"))
    pts = []
    if birth and any(p.get(k) for k in ("birth_weight_oz", "length_in", "head_circumference_in")):
        pts.append(_growth_point({"on": birth, "id": "birth", "weight_oz": p.get("birth_weight_oz"),
                                  "length_in": p.get("length_in"), "head_in": p.get("head_circumference_in")}))
    for r in sorted((r for r in _load() if r["type"] == "measure" and not r.get("hidden")), key=lambda r: r["on"]):
        pts.append(_growth_point(r))
    out: dict[str, Any] = {"source": baby_growth.SOURCE, "birth_date": birth, "sex": key, "points": pts,
                           "lines": list(baby_growth.LINES), "curves": {}}
    if key:
        out["curves"] = {m: baby_growth.curves(m, key) for m in baby_growth.METRICS}
    out["need"] = [x for x, ok in (("birth date", birth), ("sex", key)) if not ok]
    latest = {}
    for m in baby_growth.METRICS:  # the newest point that has each measurement
        for pt in reversed(pts):
            if pt.get(m) is not None:
                latest[m] = {"value": pt[m], "on": pt["on"], "percentile": pt.get(m + "_pct")}
                if pt.get(m + "_pct") is not None:
                    latest[m]["where"] = baby_growth.band(pt[m + "_pct"])
                break
    out["latest"] = latest
    return out


def overview(now: datetime | None = None) -> dict:
    """The health, visits and firsts screens in one read."""
    t = _now(now)
    recs = [r for r in _load() if not r.get("hidden")]

    def by(ty):
        return sorted((r for r in recs if r["type"] == ty), key=lambda r: r["at"], reverse=True)

    plans = baby_meds.view("", t)
    meds, due, seen = by("medicine"), [], set()
    for r in meds:  # the newest dose of each medicine decides its next due
        k = r["name"].lower()
        if k in seen:
            continue
        seen.add(k)
        if r.get("next_due"):
            due.append({"name": r["name"], "dose": r.get("dose", ""), "last": r["at"], "next_due": r["next_due"],
                        "overdue": r["next_due"] < _iso(t)})
    return {
        "rule": FEVER_RULE, "under_3_months": under_3_months(t.date().isoformat()),
        "temps": [_decorate(r) for r in by("temp")[:5]],
        "jaundice": by("jaundice")[:5], "medicines": meds[:10], "medicine_due": due, "medicine_plans": plans["plans"], "next_medicine": plans["next"],
        "symptoms": by("symptom")[:10],
        "weights": [r for r in by("measure") if r.get("weight_oz")][:5],
        "appointments": by("appointment")[:10],
        "milestones": sorted((r for r in recs if r["type"] == "milestone"), key=lambda r: r["on"], reverse=True)[:30],
        "upcoming_vaccines": [i for i in vaccine_schedule(t.date())["items"] if i["status"] in ("due", "overdue")][:6],
    }
