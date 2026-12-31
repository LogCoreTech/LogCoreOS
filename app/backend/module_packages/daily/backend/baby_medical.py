"""Her medical history from day one: labs, newborn screens, the birth record,
things given at birth, body firsts, allergies and scanned papers, and the one
timeline that shows all of it (plus the older health records).

Same store as baby_health.py (`baby_health_v1`, a list of records with a
`type`). Same rules: nothing is deleted ("remove" hides a record and it can be
restored), every record says who logged it, guests can neither read nor write,
and files stay on this box. Plain facts only: no diagnosis, no "is this
normal". A lab may show the range the lab printed; a result outside that range
(or a screen that says refer / fail / repeat) only says "ask her doctor".

Never stored: anything that looks like a Social Security number. A body event
for "SSN card filed" is an admin note only.

Daily summaries from continuous metrics (heart rate, oxygen, breathing,
temperature, activity) will join the timeline as `daily_summary` rows through
`register_summary_source`; see docs/BABY_TIMELINE.md. No ingest code lives here."""

import re
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any, Callable

from module_packages.daily.backend import baby

NEW_TYPES = ("lab", "screen", "birth", "procedure", "body_event", "allergy", "document",
             "breathing_event", "vital_reading", "hospital_stay")
MEDICAL_TYPES = (
    "temp", "measure", "jaundice", "medicine", "symptom", "appointment", "vaccine", "milestone",
) + NEW_TYPES
DAILY_KINDS = ("feed", "diaper", "sleep", "pump", "tummy", "note")

ASK_DOCTOR = "Ask her doctor."

# Fixed choices (owner 2026-12-25 10:00 PM): pickers on screen, and the server refuses anything else.
# Same list as Contacts (services/contacts_service.BLOOD_TYPES); a test keeps them equal.
BLOOD_TYPES = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "Unknown")
COOMBS_RESULTS = ("Positive", "Negative", "Pending")
DELIVERY_TYPES = ("Vaginal", "Vaginal (induced)", "Assisted (vacuum/forceps)", "C-section (planned)",
                  "C-section (unplanned)", "Other")
TEMP_METHODS = ("rectal", "armpit", "ear", "forehead", "mouth")
LAB_CHOICES = {"blood_type": BLOOD_TYPES, "coombs": COOMBS_RESULTS}


def pick(value, choices, name: str, allow_blank: bool = False) -> str:
    """The canonical choice for what was typed or tapped (case and spacing ignored), or a ValueError
    naming the allowed set. Shared by the add path, the edit path and the MCP tools."""
    raw = str(value if value is not None else "").strip()
    if not raw:
        if allow_blank:
            return ""
        raise ValueError(f"{name} must be one of: " + ", ".join(choices))
    flat = re.sub(r"[\s_]+", " ", raw.lower())
    if choices is BLOOD_TYPES or choices == BLOOD_TYPES:
        flat = flat.replace(" positive", "+").replace(" pos", "+").replace(" negative", "-").replace(" neg", "-")
        flat = flat.replace(" ", "")
        if flat in ("notknownyet", "unknown", "notknown"):
            flat = "unknown"
    for c in choices:
        if re.sub(r"[\s_]+", " ", c.lower()) == flat or c.lower().replace(" ", "") == flat.replace(" ", ""):
            return c
    raise ValueError(f"{name} must be one of: " + ", ".join(choices))

LAB_TESTS = {
    "glucose": ("Glucose", "mg/dL"),
    "bilirubin_serum": ("Bilirubin (blood)", "mg/dL"),
    "bilirubin_skin": ("Bilirubin (skin meter)", "mg/dL"),
    "blood_type": ("Blood type + Rh", ""),
    "coombs": ("Coombs / DAT", ""),
    "cbc": ("CBC", ""),
    "hematocrit": ("Hematocrit", "%"),
    "crp": ("CRP", "mg/L"),
    "blood_culture": ("Blood culture", ""),
    "other": ("Other test", ""),
}
_LAB_ALIASES = {"bilirubin": "bilirubin_serum", "bili": "bilirubin_serum", "blood sugar": "glucose",
                "dat": "coombs", "coombs/dat": "coombs", "hct": "hematocrit", "blood type": "blood_type"}

SCREEN_KINDS = {
    "blood_spot": "Newborn blood spot screen",
    "hearing": "Hearing screen",
    "cchd": "Heart screen (pulse oximetry, CCHD)",
    "eye": "Eye check",
    "hip": "Hip check",
}
_SCREEN_RESULTS = {
    "blood_spot": ("sent", "result", "retest"),
    "cchd": ("pass", "fail", "repeat"),
    "eye": ("pass", "refer"),
    "hip": ("pass", "refer"),
}
_EAR = ("pass", "refer")

PROCEDURES = {
    "vitamin_k": "Vitamin K shot",
    "eye_ointment": "Eye ointment",
    "hepb_birth": "Hepatitis B vaccine (birth dose)",
    "oxygen": "Oxygen",
    "phototherapy_start": "Phototherapy (light) started",
    "phototherapy_stop": "Phototherapy (light) stopped",
    "nicu_in": "Into the NICU",
    "nicu_out": "Out of the NICU",
    "other": "Other",
}
HEPB_CODE = "hepb-1"

BODY_EVENTS = {
    "first_pee": "First pee",
    "first_meconium": "First meconium stool",
    "cord_fell_off": "Umbilical cord fell off",
    "discharge": "Left the hospital",
    "birth_cert_filed": "Birth certificate filed",
    "ssn_filed": "Social Security card requested (admin note only)",
    "other": "Other",
}
SEVERITIES = ("mild", "moderate", "severe", "unknown")

DOC_KINDS = ("discharge_summary", "lab_printout", "screening_result", "birth_paper", "other")
DOC_MAX = 15 * 1024 * 1024
DOC_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp",
             "image/heic": "heic", "image/heif": "heic"}
DOC_MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png", "webp": "image/webp",
            "heic": "image/heic"}

# Breathing / color events, oxygen + heart-rate readings and hospital stays (owner 2026-12-30).
EVENT_COLORS = ("normal", "pale", "blue", "gray")
EVENT_TONES = ("normal", "limp", "stiff", "jerking")
EVENT_BREATHING = ("normal", "paused", "gasping", "choking")
EVENT_ACTIONS = ("stimulation", "repositioning", "back_blows", "cpr", "called_911")
EVENT_STATES = ("normal", "groggy", "sleepy")
EVENT_SOURCES = ("owlet", "hospital_monitor", "parent_saw_it", "other")
READING_METRICS = {"oxygen": ("Oxygen", "%"), "heart_rate": ("Heart rate", "bpm"), "breathing_rate": ("Breathing rate", "breaths/min")}
READING_SOURCES = ("owlet", "hospital_monitor", "other")
STAY_TYPES = ("er_visit", "admission", "transfer", "discharge")
LOW_OXYGEN = 90  # a reading or event below this says "ask her doctor"
LIST_FIELDS = {"actions", "tests", "test_ids", "doctors", "follow_ups", "linked_ids"}
NUM_FIELDS = {"duration_s", "repeats", "gap_s", "lowest_spo2", "heart_rate", "recovery_s", "minutes_since_feed", "num"}
TRI_FIELDS = {"responsive", "spit_up"}
EDITABLE = {
    "breathing_event": ("at", "duration_s", "repeats", "gap_s", "lowest_spo2", "heart_rate", "color", "tone", "responsive",
                        "breathing", "actions", "recovery_s", "state_after", "minutes_since_feed", "spit_up", "source", "note"),
    "vital_reading": ("at", "metric", "value", "unit", "source", "note"),
    "hospital_stay": ("at", "stay_type", "place", "unit", "reason", "tests", "test_ids", "doctors", "said",
                      "discharge_instructions", "follow_ups", "linked_ids", "note"),
    "lab": ("at", "value", "unit", "range", "where", "note", "flagged"),
    "screen": ("at", "status", "result", "left", "right", "where", "note"),
    "birth": ("at", "gestational_weeks", "gestational_days", "delivery_type", "apgar_1", "apgar_5",
              "weight_oz", "weight_g", "length_in", "head_in", "hospital", "doctor", "note"),
    "procedure": ("at", "dose", "label", "note"),
    "body_event": ("at", "label", "note"),
    "allergy": ("at", "what", "reaction", "severity", "note"),
    "document": ("at", "title", "doc_kind", "note"),
}

_SSN = re.compile(r"(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{4}(?!\d)")
_RECORD_ID = re.compile(r"\b[a-z][0-9a-f]{9}\b")  # a record id like b465339963 / d348de0b1c: its digits are not a number
SSN_MESSAGE = ("That looks like a Social Security number. Don't store it here; "
               "just note that the card was requested or filed.")


def no_ssn(*texts) -> None:
    for t in texts:
        if t is not None and _SSN.search(_RECORD_ID.sub(" ", str(t))):
            raise ValueError(SSN_MESSAGE)


def _s(v, limit: int = 2000) -> str:
    return str(v or "").strip()[:limit]


def _key(text: str) -> str:
    return re.sub(r"[\s\-/]+", "_", (text or "").strip().lower()).strip("_")


def _num(v, name: str, lo: float = 0, hi: float | None = None, zero_ok: bool = False) -> float | None:
    if v in (None, ""):
        return None
    n = float(v)
    if n <= lo and lo == 0 and not zero_ok:
        raise ValueError(f"{name} must be more than 0")
    if n < lo or (hi is not None and n > hi):
        raise ValueError(f"{name} looks wrong")
    return n


def _bh():
    from module_packages.daily.backend import baby_health

    return baby_health


# -- labs ------------------------------------------------------------------------


def _range_flag(value: float | None, rng: str) -> bool | None:
    """True when the number is outside the range the lab printed ("70-99", "<5", ">=60").
    None when there is no number or the range isn't one of those shapes: nothing is guessed."""
    if value is None or not rng:
        return None
    t = rng.replace("–", "-").replace("—", "-").replace("to", "-").replace(" ", "")
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)", t)
    if m:
        return not (float(m.group(1)) <= value <= float(m.group(2)))
    m = re.fullmatch(r"(<=|>=|<|>)(-?\d+(?:\.\d+)?)", t)
    if m:
        op, lim = m.group(1), float(m.group(2))
        return not {"<": value < lim, "<=": value <= lim, ">": value > lim, ">=": value >= lim}[op]
    return None


def _truthy(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes", "y")
    return bool(v)


def clean_lab(test, value, unit="", range="", where="", note="", flagged=None) -> dict:
    raw = _s(test, 80)
    if not raw:
        raise ValueError("A lab needs a test name, like glucose")
    k = _key(raw)
    k = _LAB_ALIASES.get(raw.lower(), _LAB_ALIASES.get(k, k))
    if k in LAB_TESTS:
        label, dunit = LAB_TESTS[k]
    else:
        k, label, dunit = "other", raw, ""
    val = _s(value, 200)
    if not val:
        raise ValueError("A lab needs a result (the value, or words like 'negative')")
    if k in LAB_CHOICES:  # a fixed-choice result: a picker on screen, anything else refused
        val = pick(val, LAB_CHOICES[k], label + " result")
        unit = ""
    try:
        vnum: float | None = float(val.replace(",", ""))
    except ValueError:
        vnum = None
    rng = _s(range, 80)
    f = {"test": k, "label": label, "value": val, "value_num": vnum, "unit": _s(unit, 30) or dunit,
         "range": rng, "where": _s(where, 200), "note": _s(note)}
    no_ssn(*f.values())
    auto = _range_flag(vnum, rng)
    f["flagged"] = bool(auto) or _truthy(flagged)  # an out-of-range number is always flagged; only True can be forced
    return f


# -- screens ---------------------------------------------------------------------


def clean_screen(kind, result="", left="", right="", where="", note="", status="") -> dict:
    k = _key(kind)
    k = {"blood_spot_screen": "blood_spot", "newborn_blood_spot": "blood_spot", "pulse_ox": "cchd",
         "pulse_oximetry": "cchd", "heart": "cchd", "eyes": "eye", "hips": "hip"}.get(k, k)
    if k not in SCREEN_KINDS:
        raise ValueError("screen must be one of " + ", ".join(SCREEN_KINDS))
    f: dict[str, Any] = {"kind": k, "label": SCREEN_KINDS[k], "where": _s(where, 200), "note": _s(note),
                         "result": "", "left": "", "right": "", "status": ""}
    if k == "hearing":
        l_, r_ = _s(left, 10).lower(), _s(right, 10).lower()
        if not l_ and not r_ and _s(result, 10).lower() in _EAR:  # one answer for both ears
            l_ = r_ = _s(result, 10).lower()
        for side, v in (("left", l_), ("right", r_)):
            if v and v not in _EAR:
                raise ValueError(f"hearing {side} ear must be pass or refer")
        if not l_ and not r_:
            raise ValueError("A hearing screen needs a result for at least one ear (pass or refer)")
        f["left"], f["right"] = l_, r_
        f["result"] = "refer" if "refer" in (l_, r_) else ("pass" if l_ == r_ == "pass" else "partial")
        f["flagged"] = f["result"] == "refer"
    elif k == "blood_spot":
        st = _s(status or result, 20).lower()
        if st not in _SCREEN_RESULTS[k]:
            raise ValueError("blood spot status must be sent, result or retest")
        f["status"] = f["result"] = st
        f["flagged"] = st == "retest"
    else:
        res = _s(result, 20).lower()
        if res not in _SCREEN_RESULTS[k]:
            raise ValueError(f"{k} result must be " + ", ".join(_SCREEN_RESULTS[k]))
        f["result"] = res
        f["flagged"] = res in ("fail", "repeat", "refer")
    no_ssn(f["where"], f["note"])
    return f


# -- other plain types -----------------------------------------------------------


def clean_procedure(name, label="", dose="", note="") -> dict:
    k = _key(name)
    k = {"hep_b": "hepb_birth", "hepatitis_b": "hepb_birth", "hepb": "hepb_birth", "vit_k": "vitamin_k"}.get(k, k)
    if k not in PROCEDURES:
        raise ValueError("procedure must be one of " + ", ".join(PROCEDURES))
    lab = _s(label, 120)
    if k == "other" and not lab:
        raise ValueError("An 'other' procedure needs a label")
    f = {"name": k, "label": lab or PROCEDURES[k], "dose": _s(dose, 100), "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_body_event(kind, label="", note="") -> dict:
    k = _key(kind)
    k = {"ssn": "ssn_filed", "ssn_card": "ssn_filed", "birth_certificate": "birth_cert_filed",
         "meconium": "first_meconium", "cord": "cord_fell_off", "discharged": "discharge",
         "went_home": "discharge"}.get(k, k)
    if k not in BODY_EVENTS:
        raise ValueError("body event must be one of " + ", ".join(BODY_EVENTS))
    lab = _s(label, 120)
    if k == "other" and not lab:
        raise ValueError("An 'other' event needs a label")
    f = {"event": k, "label": lab or BODY_EVENTS[k], "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_allergy(what, reaction="", severity="unknown", note="") -> dict:
    w = _s(what, 200)
    if not w:
        raise ValueError("An allergy needs what it is (a food, a medicine, a soap...)")
    sev = _s(severity or "unknown", 20).lower()
    if sev not in SEVERITIES:
        raise ValueError("severity must be mild, moderate, severe or unknown")
    f = {"what": w, "reaction": _s(reaction, 300), "severity": sev, "note": _s(note)}
    no_ssn(*f.values())
    return f


def clean_birth(c: dict) -> dict:
    """Only the keys given (so an upsert changes only those)."""
    out: dict[str, Any] = {}
    if c.get("gestational_weeks") not in (None, ""):
        out["gestational_weeks"] = _num(c["gestational_weeks"], "gestational weeks", 20, 45)
    if c.get("gestational_days") not in (None, ""):
        out["gestational_days"] = _num(c["gestational_days"], "gestational days", -1, 6)
    for k in ("apgar_1", "apgar_5"):
        if c.get(k) not in (None, ""):
            out[k] = _num(c[k], k, -1, 10)
    # weight: grams or ounces; length and head: cm or inches. Both forms are kept.
    wo, wg = c.get("weight_oz"), c.get("weight_g")
    if wo not in (None, ""):
        out["weight_oz"] = _num(wo, "weight", 0, 400)
        out["weight_g"] = round(out["weight_oz"] * 28.3495)
    if wg not in (None, ""):
        out["weight_g"] = _num(wg, "weight", 0, 10000)
        out["weight_oz"] = round(out["weight_g"] / 28.3495, 1)
    for base, hi in (("length", 30), ("head", 20)):
        i, cm = c.get(f"{base}_in"), c.get(f"{base}_cm")
        if i not in (None, ""):
            out[f"{base}_in"] = _num(i, base, 0, hi)
        elif cm not in (None, ""):
            out[f"{base}_in"] = round(_num(cm, base, 0, hi * 2.54) / 2.54, 2)
    if c.get("delivery_type") not in (None, ""):  # a blank never erases an older value
        out["delivery_type"] = pick(c["delivery_type"], DELIVERY_TYPES, "delivery", allow_blank=True)
    for k in ("hospital", "doctor", "note"):
        if c.get(k) is not None:
            out[k] = _s(c[k], 2000)
    no_ssn(*[v for v in out.values() if isinstance(v, str)])
    return out


# -- editing: the same checks as adding ---------------------------------------------


def revalidate_edit(new: dict, changes: dict) -> dict:
    """`new` = the record with the edit already applied; `changes` = what the person sent.
    Runs the add path's checks on the touched fields and recomputes what depends on them.
    Raises ValueError like the add path. Returns the record to store."""
    ty = new["type"]
    sent = {k for k, v in changes.items() if v is not None}
    if ty == "lab":
        if "value" in sent:
            val = _s(new.get("value"), 200)
            if not val:
                raise ValueError("A lab needs a result (the value, or words like 'negative')")
            if new.get("test") in LAB_CHOICES:
                val = pick(val, LAB_CHOICES[new["test"]], new.get("label", "result") + " result")
            new["value"] = val
        if "range" in sent:
            new["range"] = _s(new.get("range"), 80)
        if sent & {"value", "range", "flagged"}:  # a note or time edit never changes the flag
            try:
                new["value_num"] = float(str(new["value"]).replace(",", ""))
            except ValueError:
                new["value_num"] = None
            new["flagged"] = bool(_range_flag(new["value_num"], new.get("range", ""))) or _truthy(changes.get("flagged"))
        no_ssn(new.get("value"), new.get("unit"), new.get("range"), new.get("where"), new.get("note"))
    elif ty == "screen":
        if sent & {"status", "result", "left", "right", "where", "note"}:
            st = changes.get("status") or changes.get("result") or new.get("status") or ""
            c = clean_screen(new["kind"], new.get("result", ""), new.get("left", ""), new.get("right", ""),
                             new.get("where", ""), new.get("note", ""), st if new["kind"] == "blood_spot" else "")
            new.update(c)
    elif ty == "breathing_event":
        if "at" in sent and new.get("minutes_since_feed_auto") and "minutes_since_feed" not in sent:
            m = _auto_feed_minutes(None, new["at"])  # the time moved: redo the automatic number
            new["minutes_since_feed"] = m
            if m is None:
                new.pop("minutes_since_feed_auto", None)
        keep = {k: new.get(k) for k in ("minutes_since_feed_auto",)}
        c = clean_breathing_event({**new, **keep})
        if "minutes_since_feed" in sent:
            c.pop("minutes_since_feed_auto", None)  # he typed it: no longer the automatic number
        new.pop("minutes_since_feed_auto", None)
        new.update(c)
    elif ty == "vital_reading":
        new.update(clean_vital_reading(new))
    elif ty == "hospital_stay":
        new.update(clean_hospital_stay(new))
        _check_links(new["test_ids"] + new["linked_ids"], new["id"])
    elif ty == "allergy":
        new.update(clean_allergy(new.get("what"), new.get("reaction", ""), new.get("severity") or "unknown", new.get("note", "")))
    elif ty == "document":
        ttl = _s(new.get("title"), 200)
        if not ttl:
            raise ValueError("A paper needs a title")
        k = _key(new.get("doc_kind") or "other") or "other"
        if k not in DOC_KINDS:
            raise ValueError("document kind must be one of " + ", ".join(DOC_KINDS))
        no_ssn(ttl, new.get("note"))
        new["title"], new["doc_kind"] = ttl, k
    elif ty == "procedure":
        if new.get("name") == "other" and not _s(new.get("label")):
            raise ValueError("An 'other' procedure needs a label")
        no_ssn(new.get("label"), new.get("dose"), new.get("note"))
    elif ty == "body_event":
        if new.get("event") == "other" and not _s(new.get("label")):
            raise ValueError("An 'other' event needs a label")
        no_ssn(new.get("label"), new.get("note"))
    return new


# -- writing -----------------------------------------------------------------------


def log_lab(user, test, value, unit="", range="", where="", note="", flagged=None, at=None, now=None) -> dict:
    return _decorate(_bh()._add(user, "lab", clean_lab(test, value, unit, range, where, note, flagged), now, at))


def log_screen(user, kind, result="", left="", right="", where="", note="", status="", at=None, now=None) -> dict:
    return _decorate(_bh()._add(user, "screen", clean_screen(kind, result, left, right, where, note, status), now, at))


def log_procedure(user, name, label="", dose="", note="", at=None, now=None) -> dict:
    """Something given or done around birth. The Hep B birth dose is the same dose as the
    vaccine schedule's hepb-1: it is linked, not counted twice."""
    bh = _bh()
    f = clean_procedure(name, label, dose, note)
    rec_vaccine = None
    if f["name"] == "hepb_birth":
        f["vaccine_code"] = HEPB_CODE
        existing = [r for r in bh._load() if r["type"] == "vaccine" and r["code"] == HEPB_CODE and not r.get("hidden")]
        if existing:
            rec_vaccine = existing[0]
        else:
            when = baby._parse(at, user["name"], "at") if at else bh._now(now)
            day = when.astimezone(baby._tz(user["name"])).date().isoformat()
            rec_vaccine = bh.mark_vaccine(user, HEPB_CODE, day, note="Given at birth", now=now)
        f["vaccine_record_id"] = rec_vaccine["id"]
    return _decorate(bh._add(user, "procedure", f, now, at))


def log_body_event(user, kind, label="", note="", at=None, now=None) -> dict:
    return _decorate(_bh()._add(user, "body_event", clean_body_event(kind, label, note), now, at))


def log_allergy(user, what, reaction="", severity="unknown", note="", at=None, now=None) -> dict:
    return _decorate(_bh()._add(user, "allergy", clean_allergy(what, reaction, severity, note), now, at))


# -- breathing / color events, readings, hospital stays ------------------------------------------


def _tri(v, name: str):
    """yes / no / not known (None) from a bool or words."""
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "unknown", "?", "not sure")):
        return None
    if isinstance(v, bool):
        return v
    t = str(v).strip().lower()
    if t in ("yes", "y", "true", "1"):
        return True
    if t in ("no", "n", "false", "0"):
        return False
    raise ValueError(f"{name} must be yes or no")


def _list(v, name: str, limit: int = 40) -> list[str]:
    if v in (None, ""):
        return []
    if isinstance(v, str):
        v = [x for x in re.split(r"[\n;]+", v)]
    if not isinstance(v, (list, tuple)):
        raise ValueError(f"{name} must be a list")
    return [t for t in (_s(x, 400) for x in v) if t][:limit]


def _int(v, name: str, lo: float = 0, hi: float | None = None):
    n = _num(v, name, lo=lo, hi=hi, zero_ok=lo == 0) if v not in (None, "") else None
    return None if n is None else int(round(n))


def event_flag(c: dict) -> bool:
    """Plain rule: low oxygen, pale / blue / gray, limp, not responding, gasping / choking, CPR or 911."""
    return bool((c.get("lowest_spo2") is not None and c["lowest_spo2"] < LOW_OXYGEN)
                or c.get("color") in ("pale", "blue", "gray") or c.get("tone") == "limp" or c.get("responsive") is False
                or c.get("breathing") in ("gasping", "choking")
                or bool(set(c.get("actions") or []) & {"cpr", "called_911"}))


def clean_breathing_event(c: dict) -> dict:
    f = {
        "duration_s": _int(c.get("duration_s"), "duration", lo=0, hi=86400),
        "repeats": _int(c.get("repeats") if c.get("repeats") not in (None, "") else 1, "repeats", lo=1, hi=500),
        "gap_s": _int(c.get("gap_s"), "gap between repeats", lo=0, hi=86400),
        "lowest_spo2": _num(c.get("lowest_spo2"), "lowest oxygen", lo=1, hi=100),
        "heart_rate": _int(c.get("heart_rate"), "heart rate", lo=1, hi=400),
        "color": pick(c.get("color") or "normal", EVENT_COLORS, "color"),
        "tone": pick(c.get("tone") or "normal", EVENT_TONES, "body tone"),
        "responsive": _tri(c.get("responsive"), "responsive"),
        "breathing": pick(c.get("breathing") or "normal", EVENT_BREATHING, "breathing"),
        "actions": [], "recovery_s": _int(c.get("recovery_s"), "recovery time", lo=0, hi=86400),
        "state_after": pick(c.get("state_after") or "normal", EVENT_STATES, "state after"),
        "minutes_since_feed": _int(c.get("minutes_since_feed"), "minutes since last feed", lo=0, hi=100000),
        "spit_up": _tri(c.get("spit_up"), "spit-up"),
        "source": pick(c.get("source") or "parent_saw_it", EVENT_SOURCES, "source"),
        "note": _s(c.get("note"), 6000),
    }
    seen: list[str] = []
    for a in _list(c.get("actions"), "what was done"):
        k = pick(a, EVENT_ACTIONS, "what was done")
        if k not in seen:
            seen.append(k)
    f["actions"] = seen
    if c.get("minutes_since_feed_auto") and f["minutes_since_feed"] is not None:
        f["minutes_since_feed_auto"] = True
    no_ssn(f["note"])
    f["flagged"] = event_flag(f)
    return f


def clean_vital_reading(c: dict) -> dict:
    m = _key(c.get("metric") or "oxygen")
    m = {"spo2": "oxygen", "o2": "oxygen", "oxygen_saturation": "oxygen", "hr": "heart_rate", "pulse": "heart_rate",
         "heart": "heart_rate", "resp": "breathing_rate", "respiration": "breathing_rate"}.get(m, m)
    if m not in READING_METRICS:
        raise ValueError("metric must be one of: " + ", ".join(READING_METRICS))
    value = _num(c.get("value"), "value", lo=1, hi=1000)
    if value is None:
        raise ValueError("A reading needs a number")
    if m == "oxygen" and value > 100:
        raise ValueError("value looks wrong")
    label, dunit = READING_METRICS[m]
    f = {"metric": m, "label": label, "value": value, "num": value, "unit": _s(c.get("unit"), 30) or dunit,
         "source": pick(c.get("source") or "owlet", READING_SOURCES, "source"), "note": _s(c.get("note"), 2000)}
    no_ssn(f["note"])
    f["flagged"] = bool(m == "oxygen" and value < LOW_OXYGEN)
    return f


def clean_hospital_stay(c: dict) -> dict:
    f = {
        "stay_type": pick(c.get("stay_type") or "er_visit", STAY_TYPES, "type"),
        "place": _s(c.get("place"), 200), "unit": _s(c.get("unit"), 200), "reason": _s(c.get("reason"), 1000),
        "tests": _list(c.get("tests"), "tests"), "test_ids": _list(c.get("test_ids"), "test_ids"),
        "doctors": _list(c.get("doctors"), "doctors"), "said": _s(c.get("said"), 6000),
        "discharge_instructions": _s(c.get("discharge_instructions"), 6000),
        "follow_ups": _list(c.get("follow_ups"), "follow_ups"), "linked_ids": _list(c.get("linked_ids"), "linked_ids"),
        "note": _s(c.get("note"), 6000),
    }
    if not (f["place"] or f["reason"]):
        raise ValueError("A hospital stay needs a place or a reason")
    no_ssn(*[v for v in f.values() if isinstance(v, str)], *f["tests"], *f["doctors"], *f["follow_ups"])
    return f


def _auto_feed_minutes(user, at_iso: str) -> int | None:
    """Minutes from the last feed in the baby log to the event time (None if no feed in the 24 h before)."""
    t = _ts(at_iso)
    best = None
    for e in baby._load():
        if e.get("kind") != "feed" or e.get("hidden"):
            continue
        et = _ts(e.get("at", ""))
        if et <= t and (best is None or et > best):
            best = et
    if best is None:
        return None
    m = int((t - best).total_seconds() // 60)
    return m if m <= 1440 else None


def _check_links(ids: list[str], self_id: str | None = None) -> None:
    have = {r["id"] for r in _bh()._load()}
    bad = [i for i in ids if i not in have or i == self_id]
    if bad:
        raise ValueError("No such record to link: " + ", ".join(bad))


def log_breathing_event(user, at=None, duration_s=None, repeats=None, gap_s=None, lowest_spo2=None, heart_rate=None,
                        color="normal", tone="normal", responsive=None, breathing="normal", actions=None,
                        recovery_s=None, state_after="normal", minutes_since_feed=None, spit_up=None,
                        source="parent_saw_it", note="", now=None) -> dict:
    bh = _bh()
    c = dict(duration_s=duration_s, repeats=repeats, gap_s=gap_s, lowest_spo2=lowest_spo2, heart_rate=heart_rate,
             color=color, tone=tone, responsive=responsive, breathing=breathing, actions=actions, recovery_s=recovery_s,
             state_after=state_after, minutes_since_feed=minutes_since_feed, spit_up=spit_up, source=source, note=note)
    when = baby._parse(at, user["name"], "at") if at else bh._now(now)
    if c["minutes_since_feed"] in (None, ""):
        m = _auto_feed_minutes(user, bh._iso(when))
        if m is not None:
            c["minutes_since_feed"], c["minutes_since_feed_auto"] = m, True
    return _decorate(bh._add(user, "breathing_event", clean_breathing_event(c), now, at))


def log_vital_reading(user, value, metric="oxygen", unit="", source="owlet", note="", at=None, now=None) -> dict:
    return _decorate(_bh()._add(user, "vital_reading", clean_vital_reading(
        dict(metric=metric, value=value, unit=unit, source=source, note=note)), now, at))


def log_hospital_stay(user, stay_type="er_visit", place="", unit="", reason="", tests=None, test_ids=None, doctors=None,
                      said="", discharge_instructions="", follow_ups=None, linked_ids=None, note="", at=None, now=None) -> dict:
    f = clean_hospital_stay(dict(stay_type=stay_type, place=place, unit=unit, reason=reason, tests=tests, test_ids=test_ids,
                                 doctors=doctors, said=said, discharge_instructions=discharge_instructions,
                                 follow_ups=follow_ups, linked_ids=linked_ids, note=note))
    _check_links(f["test_ids"] + f["linked_ids"])
    return _decorate(_bh()._add(user, "hospital_stay", f, now, at))


def get_birth() -> dict | None:
    for r in _bh()._load():
        if r["type"] == "birth" and not r.get("hidden"):
            return r
    return None


def profile_birth_prefill(user: str | None = None) -> dict | None:
    """What the baby profile already holds about the birth (date + time as a local
    'YYYY-MM-DDTHH:MM', weight). None when the profile has no birth date."""
    from module_packages.daily.backend import baby_profile

    p = baby_profile.get()
    day = (p.get("birth_date") or "").strip()
    if not day:
        return None
    out: dict[str, Any] = {}
    clock = baby._parse_clock(p.get("birth_time") or "")
    out["at"] = f"{day}T{clock.strftime('%H:%M')}" if clock else f"{day}T00:00"
    oz = p.get("birth_weight_oz")
    if oz not in (None, ""):
        out["weight_oz"] = float(oz)
        out["weight_g"] = round(float(oz) * 28.3495)
    return out


def birth_state(user: str | None = None) -> dict:
    """The birth record if there is one, else the prefill the form starts from (the baby
    profile's own birth date, time and weight, if it has them)."""
    r = get_birth()
    return {"record": r, "prefill": None if r else profile_birth_prefill(user)}


def set_birth(user, changes: dict, at=None, now=None) -> dict:
    """One birth record per baby: the first call makes it, later calls change only the
    fields given. The shared fields are copied to the baby profile (birth date and time,
    weight, length, head, APGAR, hospital, delivery type) so ages, growth and the
    fever rule use them."""
    from module_packages.daily.backend import baby_profile

    bh = _bh()
    baby._can_write(user)
    fields = clean_birth(changes or {})
    t = bh._now(now)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"records": []}
        found = next((r for r in cur["records"] if r["type"] == "birth" and not r.get("hidden")), None)
        if found:
            found.update(fields)
            if at:
                found["at"] = bh._iso(baby._parse(at, user["name"], "at"))
            found["updated_by"] = user["name"]
            box["r"] = dict(found)
        else:
            pre = profile_birth_prefill(user["name"]) or {}
            if not (at or pre.get("at")):
                raise ValueError("The birth record needs the birth date and time (or set them in the baby profile first)")
            when = baby._parse(at or pre["at"], user["name"], "at")
            base: dict[str, Any] = {k: None for k in EDITABLE["birth"] if k != "at"}
            if "weight_oz" not in fields and "weight_g" not in fields and pre.get("weight_oz"):
                base.update({"weight_oz": pre["weight_oz"], "weight_g": pre["weight_g"]})
            rec = {"id": uuid.uuid4().hex[:10], "type": "birth", "by": user["name"], "created_at": bh._iso(t),
                   "hidden": False, **base, **fields, "at": bh._iso(when)}
            cur["records"].append(rec)
            box["r"] = dict(rec)
        return cur

    bh.user_kv.update(bh.FAMILY_STORE, bh.KEY, mutate, {"records": []})
    r = box["r"]
    local = datetime.fromisoformat(r["at"]).astimezone(baby._tz(user["name"]))
    prof: dict[str, Any] = {"birth_date": local.date().isoformat(),
                            "birth_time": local.strftime("%I:%M %p").lstrip("0")}
    for src, dst in (("weight_oz", "birth_weight_oz"), ("length_in", "length_in"), ("head_in", "head_circumference_in"),
                     ("apgar_1", "apgar_1"), ("apgar_5", "apgar_5"), ("hospital", "hospital"),
                     ("delivery_type", "delivery_type")):
        if r.get(src) not in (None, ""):
            prof[dst] = r[src]
    baby_profile.update(user, prof)
    return _decorate(r)


# -- documents (a photo or PDF of a paper) -----------------------------------------


def doc_kind(data: bytes) -> str | None:
    if data[:5] == b"%PDF-":
        return "pdf"
    return _bh().photo_kind(data)


def doc_dir():
    from services.file_service import user_path
    from services import contacts_service

    return user_path(contacts_service.pool_for()) / "Baby" / "documents"


def add_document(user, data: bytes, content_type: str, title="", kind="other", attach_to=None,
                 note="", at=None, now=None) -> dict:
    bh = _bh()
    baby._can_write(user)
    ext = DOC_TYPES.get(content_type or "")
    if not ext:
        raise ValueError("Only a PDF, or a JPEG, PNG, WebP or HEIC photo")
    if len(data) > DOC_MAX:
        raise ValueError("A document must be under 15 MB")
    if doc_kind(data) != ext:
        raise ValueError("That file isn't really a " + ext.upper())
    k = _key(kind) or "other"
    if k not in DOC_KINDS:
        raise ValueError("document kind must be one of " + ", ".join(DOC_KINDS))
    ttl = _s(title, 200) or k.replace("_", " ").capitalize()
    no_ssn(ttl, note)
    target = _s(attach_to, 40) or None
    if target and not any(r["id"] == target for r in bh._load()):
        raise ValueError("No such record to attach it to")
    if target:
        t_rec = next(r for r in bh._load() if r["id"] == target)
        if t_rec["type"] == "document":
            raise ValueError("A paper can't be attached to another paper; attach it to the record itself")
    rid = uuid.uuid4().hex[:10]
    name = f"{rid}.{ext}"
    d = doc_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(data)  # the file first: no record ever points at a missing file
    try:
        return bh._add(user, "document", {"title": ttl, "doc_kind": k, "attach_to": target, "note": _s(note),
                                          "file": name, "ext": ext, "size": len(data)}, now, at)
    except Exception:
        (d / name).unlink(missing_ok=True)
        raise


def document_file(record_id: str):
    for r in _bh()._load():
        if r["id"] == record_id and r["type"] == "document":
            if r.get("hidden"):
                return None, None
            p = doc_dir() / r["file"]
            if p.exists():
                return p, DOC_MIME.get(r["ext"], "application/octet-stream")
    return None, None


# -- reading ---------------------------------------------------------------------------


def _decorate(r: dict) -> dict:
    """Plain facts for a record: the 'ask her doctor' line on a flagged result."""
    if r.get("type") in ("breathing_event", "vital_reading") and r.get("flagged"):
        return {**r, "ask_doctor": ASK_DOCTOR}
    if r.get("type") in ("lab", "screen") and r.get("flagged"):
        why = "Outside the range printed on the result." if r["type"] == "lab" and r.get("range") else "Flagged result."
        return {**r, "ask_doctor": f"{why} {ASK_DOCTOR}"}
    return r


# Continuous-metric summaries (heart rate, oxygen, breathing, temperature, activity) plug in
# here later. A source is a function() -> list of rows, each shaped like a timeline row with
# kind "daily_summary" (see docs/BABY_TIMELINE.md). None is registered today.
SUMMARY_SOURCES: list[Callable[[], list[dict]]] = []


def register_summary_source(fn: Callable[[], list[dict]]) -> None:
    if fn not in SUMMARY_SOURCES:
        SUMMARY_SOURCES.append(fn)


def _fmt_g(r: dict) -> str:
    oz = r.get("weight_oz")
    if not oz:
        return ""
    lb, o = divmod(round(float(oz)), 16)
    return f"{int(lb)} lb {int(o)} oz" + (f" ({int(r['weight_g'])} g)" if r.get("weight_g") else "")


def _noon(day: str, tz) -> str:
    d = datetime.fromisoformat(day).date()
    return datetime.combine(d, time(12, 0), tzinfo=tz).astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _row(r: dict, tz) -> dict:
    """One timeline row from a health record."""
    ty = r["type"]
    ts = r.get("at") or ""
    title, value, detail, flag = ty.replace("_", " ").capitalize(), "", "", bool(r.get("flagged"))
    extra: dict[str, Any] = {}
    if ty == "temp":
        title, value = "Temperature", f"{r['f']} F ({r['c']} C)"
        detail = r.get("method", "")
    elif ty == "measure":
        ts = _noon(r["on"], tz)
        bits = []
        if r.get("weight_oz"):
            lb, o = divmod(round(r["weight_oz"]), 16)
            bits.append(f"{int(lb)} lb {int(o)} oz")
        if r.get("length_in"):
            bits.append(f'{r["length_in"]} in long')
        if r.get("head_in"):
            bits.append(f'head {r["head_in"]} in')
        title, value = "Growth check", ", ".join(bits)
    elif ty == "jaundice":
        title = "Jaundice"
        value = f'bilirubin {r["bilirubin"]}' if r.get("bilirubin") is not None else ""
        detail = r.get("where", "")
    elif ty == "medicine":
        title, value = r["name"], r.get("dose", "")
    elif ty == "symptom":
        title, value = "Symptom", r["symptom"]
    elif ty == "appointment":
        title, value = r.get("title", "Visit"), r.get("provider", "")
        detail = r.get("said", "")
    elif ty == "vaccine":
        ts = _noon(r["done_on"], tz)
        title, value = "Vaccine", r["code"].upper()
    elif ty == "milestone":
        ts = _noon(r["on"], tz)
        title, value = "First / milestone", r["title"]
    elif ty == "lab":
        title = r["label"]
        value = " ".join(x for x in (r["value"], r.get("unit", "")) if x)
        extra["edit_value"] = r["value"]
        extra["test"] = r["test"]
        detail = ("range " + r["range"]) if r.get("range") else ""
        detail = " · ".join(x for x in (detail, r.get("where", "")) if x)
    elif ty == "screen":
        title = r["label"]
        if r["kind"] == "hearing":
            value = f'left {r.get("left") or "?"}, right {r.get("right") or "?"}'
        else:
            value = r.get("result", "")
        detail = r.get("where", "")
    elif ty == "birth":
        title = "Born"
        value = ", ".join(x for x in (_fmt_g(r), f'{r["length_in"]} in' if r.get("length_in") else "") if x)
        detail = " · ".join(x for x in (
            f'{int(r["gestational_weeks"])} wk' if r.get("gestational_weeks") else "",
            f'APGAR {int(r["apgar_1"])}/{int(r["apgar_5"])}' if r.get("apgar_1") is not None and r.get("apgar_5") is not None else "",
            r.get("delivery_type") or "", r.get("hospital") or "") if x)
    elif ty == "procedure":
        title, value = r["label"], r.get("dose", "")
    elif ty == "body_event":
        title = r["label"]
    elif ty == "breathing_event":
        title = "Breathing / color event"
        bits = []
        if r.get("lowest_spo2") is not None:
            bits.append(f'oxygen {r["lowest_spo2"]:g}%')
        if r.get("duration_s") is not None:
            bits.append(f'{r["duration_s"]} s')
        if (r.get("repeats") or 1) > 1:
            bits.append(f'{r["repeats"]} times')
        value = ", ".join(bits)
        det = [f'color {r["color"]}', f'tone {r["tone"]}', f'breathing {r["breathing"]}']
        if r.get("responsive") is not None:
            det.append("responsive" if r["responsive"] else "not responsive")
        if r.get("heart_rate") is not None:
            det.append(f'heart rate {r["heart_rate"]}')
        if r.get("minutes_since_feed") is not None:
            det.append(f'{r["minutes_since_feed"]} min after a feed')
        if r.get("actions"):
            det.append("done: " + ", ".join(a.replace("_", " ") for a in r["actions"]))
        det.append("via " + r["source"].replace("_", " "))
        detail = ", ".join(det)
    elif ty == "vital_reading":
        title = r["label"]
        value = f'{r["value"]:g} {r["unit"]}'.strip()
        detail = "via " + r["source"].replace("_", " ")
        extra["metric"], extra["num"] = r["metric"], r["value"]
    elif ty == "hospital_stay":
        title = {"er_visit": "ER visit", "admission": "Hospital admission", "transfer": "Hospital transfer",
                 "discharge": "Hospital discharge"}.get(r.get("stay_type"), "Hospital stay")
        value = r.get("place", "")
        detail = " · ".join(x for x in (r.get("unit", ""), r.get("reason", ""),
                                        ("tests: " + ", ".join(r["tests"])) if r.get("tests") else "",
                                        ("doctors: " + ", ".join(r["doctors"])) if r.get("doctors") else "") if x)
        extra["links"] = list(r.get("test_ids", [])) + list(r.get("linked_ids", []))
        extra["stay_type"] = r.get("stay_type")
    elif ty == "allergy":
        title, value = "Allergy / reaction", r["what"]
        detail = " · ".join(x for x in (r.get("reaction", ""), r.get("severity", "") if r.get("severity") != "unknown" else "") if x)
    elif ty == "document":
        title, value = r["title"], r["ext"].upper()
    if r.get("note"):
        detail = " · ".join(x for x in (detail, r["note"]) if x)
    if ty in ("breathing_event", "vital_reading", "hospital_stay"):
        extra["rec"] = {k: v for k, v in r.items() if k not in ("created_at", "by", "added_by", "hidden", "type")}  # for the edit sheet
    row = {"id": r["id"], "kind": ty, "source": "health", "ts": ts, "title": title, "value": value,
           "detail": detail, "flag": flag, "by": r.get("by", ""), "added_by": r.get("added_by", ""), "hidden": bool(r.get("hidden")), "editable": True, **extra}
    if flag:
        row["ask_doctor"] = _decorate(r).get("ask_doctor", ASK_DOCTOR)
    if ty == "temp":
        facts = _bh()._temp_facts(r["f"], datetime.fromisoformat(ts).astimezone(tz).date().isoformat())
        if facts.get("call_doctor_now"):
            row["flag"], row["ask_doctor"] = True, "Under 3 months: 100.4 F (38 C) or higher means call the doctor now."
    return row


def _log_row(e: dict) -> dict:
    k = e["kind"]
    title = {"feed": "Feed", "diaper": "Diaper", "sleep": "Sleep", "pump": "Pumping", "tummy": "Tummy time",
             "note": "Note"}.get(k, k)
    value = ""
    if k == "diaper":
        value = e.get("diaper", "")
    elif k == "feed":
        value = " ".join(x for x in (e.get("side", ""), f'{e["minutes"]:g} min' if e.get("minutes") else "",
                                     baby.amount_text(e) if e.get("oz") else "") if x)
    elif k == "sleep":
        value = "until " + e["end_at"][11:16] + " UTC" if e.get("end_at") else "asleep"
    elif k in ("pump", "tummy"):
        value = " ".join(x for x in (baby.amount_text(e) if e.get("oz") else "", f'{e["minutes"]:g} min' if e.get("minutes") else "") if x)
    return {"id": e["id"], "kind": k, "source": "log", "ts": e["at"], "title": title, "value": value,
            "detail": e.get("note", ""), "flag": False, "by": e.get("by", ""), "hidden": bool(e.get("hidden")),
            "editable": False}


def _ts(text: str) -> datetime:
    try:
        d = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def timeline(user: str | None = None, kinds: list[str] | None = None, daily: bool = False,
             include_hidden: bool = False, limit: int = 500, before: str | None = None) -> dict:
    """ONE list, newest first, from birth: every medical record type plus (when `daily`) the
    feeds, diapers and sleep log. `kinds` narrows to those row kinds. A Hep B birth dose shows
    once (the procedure row; its linked vaccine record is folded in). A document attached to a
    record is shown as a paperclip on that row, not as its own row."""
    bh = _bh()
    tz = baby._tz(user) if user else timezone.utc
    wanted = set(kinds or [])
    bad = wanted - set(MEDICAL_TYPES) - set(DAILY_KINDS) - {"daily_summary"}
    if bad:
        raise ValueError("unknown kind(s): " + ", ".join(sorted(bad)))
    recs = [r for r in bh._load() if include_hidden or not r.get("hidden")]
    linked = {r["vaccine_record_id"] for r in recs if r["type"] == "procedure" and r.get("vaccine_record_id")}
    # A filter on Vaccines keeps the Hep B birth-dose row (the procedure row that stands for the linked vaccine).
    stands_for_vaccine = {r["id"] for r in recs if r["type"] == "procedure" and r.get("vaccine_record_id")}
    docs: dict[str, list[dict]] = {}
    for r in recs:
        if r["type"] == "document" and r.get("attach_to"):
            docs.setdefault(r["attach_to"], []).append({"id": r["id"], "title": r["title"], "ext": r["ext"]})
    rows = []
    for r in recs:
        if r["id"] in linked or (r["type"] == "document" and r.get("attach_to")):
            continue
        if r["type"] not in MEDICAL_TYPES:
            continue
        if wanted and r["type"] not in wanted and not ("vaccine" in wanted and r["id"] in stands_for_vaccine):
            continue
        row = _row(r, tz)
        if docs.get(r["id"]):
            row["attachments"] = docs[r["id"]]
        rows.append(row)
    if daily or (wanted & set(DAILY_KINDS)):
        for e in baby._load():
            if (include_hidden or not e.get("hidden")) and (not wanted or e["kind"] in wanted):
                rows.append(_log_row(e))
    if not wanted or "daily_summary" in wanted:
        for src in SUMMARY_SOURCES:
            rows.extend(r for r in src() if r.get("kind") == "daily_summary")
    if before:
        cut = baby._parse(before, user or "", "before")
        rows = [r for r in rows if _ts(r["ts"]) < cut]
    rows.sort(key=lambda r: _ts(r["ts"]), reverse=True)
    total = len(rows)
    return {"rows": rows[:limit], "total": total, "daily_included": bool(daily or (wanted & set(DAILY_KINDS))),
            "kinds": sorted(set(MEDICAL_TYPES) | ({"daily_summary"} if SUMMARY_SOURCES else set()))}


def export_rows(user: str | None = None) -> dict:
    """Everything medical, oldest first, for the printable page: the timeline plus the birth
    record, allergies and the vaccine list in one read."""
    tl = timeline(user, limit=100000)
    return {"rows": list(reversed(tl["rows"])), "birth": get_birth(),
            "allergies": [r for r in _bh()._load() if r["type"] == "allergy" and not r.get("hidden")],
            "profile_note": "Plain facts as entered by the family. This is not medical advice."}
