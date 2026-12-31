"""Advanced sleep for the baby and every grown-up, and ONE path for devices (monitor, watch, mat).

Who: `subject` = "baby" or an account name. Privacy is the same as the History tab (member_health): the baby is
shared by both parents; a grown-up's sleep is private to them until their "share with spouse" switch is on.

Sources, kept apart and merged only when read:
- manual: the baby's sleep entries stay in the baby log (`baby_log_v1`, kind "sleep"); a grown-up's manual sleep
  lives in `sleep_v1` (owner = the member) as entries with source "manual".
- device: a monitor/mat/watch POSTs sessions with its own per-device token (`lcsleep_<id>_<secret>`). Sessions
  are kept in `sleep_v1` (owner = FAMILY_STORE for the baby, else the member), raw payloads in `sleep_raw_v1:<day>`.
- watch: sleep readings already stored by the health module (Apple Watch) are read in as "watch" sessions.
A manual entry ALWAYS wins: a device span that overlaps a manual entry is not counted (it stays stored).
Nothing is deleted: hiding is a flag and can be undone."""

import re
import hashlib
import secrets
import uuid
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from module_packages.daily.backend import baby, member_health, retention
from services import auth_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "sleep_v1"
RAW_KEY = "sleep_raw_v1:"
TOKEN_PREFIX = "lcsleep_"
ROLES = ("night", "day", "both")
MAX_DEVICES = 10
MAX_PER_REQUEST = 500
MIN_MINUTES, MAX_MINUTES = 1, 20 * 60
NIGHT_GAP_MIN = 180  # two night sleeps closer than this are one night with a wake between


def _utc(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _dt(s):
    return datetime.fromisoformat(s)


def _hash(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def _owner(subject):
    return FAMILY_STORE if subject == member_health.BABY else subject


def _tz(viewer_name):
    try:
        return ZoneInfo(auth_service.get_user_timezone(viewer_name))
    except Exception:
        return ZoneInfo("UTC")


def _doc(subject):
    d = user_kv.get(_owner(subject), KEY, None) or {}
    return {"entries": list(d.get("entries", [])), "sessions": list(d.get("sessions", [])), "devices": list(d.get("devices", [])),
            "hidden_watch": list(d.get("hidden_watch", []))}


def _need_read(viewer, subject):
    member_health._need_read(viewer, subject, records=False)


def _need_write(viewer, subject):
    member_health._need_write(viewer, subject, records=False)


# -- devices ------------------------------------------------------------------------------------------------


def _public(d):
    return {k: d.get(k) for k in ("id", "name", "role", "created_at", "created_by", "last_used_at", "revoked_at")}


def list_devices(viewer, subject):
    _need_read(viewer, subject)
    return [_public(d) for d in _doc(subject)["devices"]]


def create_device(viewer, subject, name="", role="night", now=None):
    """One token per device. The secret is returned ONCE; only its hash is kept."""
    _need_write(viewer, subject)
    role = (role or "night").strip().lower()
    if role not in ROLES:
        raise ValueError("role must be night, day or both")
    name = (name or "").strip()[:60] or ("Night monitor" if role == "night" else "Day monitor" if role == "day" else "Monitor")
    secret = secrets.token_urlsafe(32)
    did = uuid.uuid4().hex[:8]
    rec = {"id": did, "name": name, "role": role, "hash": _hash(secret), "created_at": _iso(_utc(now)),
           "created_by": viewer["name"], "last_used_at": None, "revoked_at": None}

    def add(cur):
        cur = dict(cur or {})
        devs = list(cur.get("devices", []))
        if sum(1 for d in devs if not d.get("revoked_at")) >= MAX_DEVICES:
            raise ValueError(f"At most {MAX_DEVICES} active devices; revoke one first.")
        devs.append(rec)
        cur["devices"] = devs
        return cur

    user_kv.update(_owner(subject), KEY, add, {})
    return {**_public(rec), "token": f"{TOKEN_PREFIX}{did}_{secret}"}


def revoke_device(viewer, subject, device_id, now=None):
    _need_write(viewer, subject)
    box = {}

    def mark(cur):
        cur = dict(cur or {})
        for d in cur.get("devices", []):
            if d["id"] == device_id:
                d["revoked_at"] = d.get("revoked_at") or _iso(_utc(now))
                box["d"] = _public(d)
        return cur

    user_kv.update(_owner(subject), KEY, mark, {})
    if "d" not in box:
        raise ValueError("No such device")
    return box["d"]


def authenticate(token):
    """Token -> (subject, device) or None."""
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    try:
        did, secret = token[len(TOKEN_PREFIX):].split("_", 1)
    except ValueError:
        return None
    digest = _hash(secret)
    for owner in user_kv.owners(KEY):
        for d in (user_kv.get(owner, KEY, {}) or {}).get("devices", []):
            if d["id"] == did and not d.get("revoked_at") and secrets.compare_digest(d["hash"], digest):
                subject = member_health.BABY if owner == FAMILY_STORE else owner
                if subject != member_health.BABY and auth_service.get_user_by_name(subject) is None:
                    return None
                return subject, d
    return None


def _parse_time(v, tz):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return datetime.fromtimestamp(v, timezone.utc)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("start and end must be ISO 8601 times")
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"can't read time '{v[:40]}'")
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)
    return d.astimezone(timezone.utc)


def ingest(subject, device, payload, now=None):
    """Store a monitor's sessions. Bad items are listed and skipped; good ones kept; the payload is kept raw."""
    items = payload.get("sessions") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ValueError('send a JSON list of sessions, or {"sessions": [{"start": ..., "end": ...}]}')
    if len(items) > MAX_PER_REQUEST:
        raise ValueError(f"at most {MAX_PER_REQUEST} sessions per request")
    tz = ZoneInfo("UTC")
    t = _utc(now)
    good, rejected = [], []
    for i, it in enumerate(items):
        try:
            if not isinstance(it, dict):
                raise ValueError("each session must be an object")
            s, e = _parse_time(it.get("start"), tz), _parse_time(it.get("end"), tz)
            mins = (e - s).total_seconds() / 60
            if mins < MIN_MINUTES or mins > MAX_MINUTES:
                raise ValueError(f"a session must be {MIN_MINUTES} min to {MAX_MINUTES // 60} h")
            if e > t + timedelta(hours=1):
                raise ValueError("session ends in the future")
            good.append({"start": _iso(s), "end": _iso(e), "note": str(it.get("note") or "")[:200]})
        except ValueError as exc:
            rejected.append({"index": i, "error": str(exc)})
    res = {"stored": 0, "updated": 0, "duplicates": 0}

    def add(cur):
        cur = dict(cur or {})
        lst = [dict(x) for x in cur.get("sessions", [])]
        for g in good:
            same = next((x for x in lst if x["device_id"] == device["id"] and x["start"] == g["start"]), None)
            if same is None:
                lst.append({"id": uuid.uuid4().hex[:10], "device_id": device["id"], "device": device["name"], "role": device["role"],
                            "start": g["start"], "end": g["end"], "note": g["note"], "hidden": False, "received_at": _iso(t)})
                res["stored"] += 1
            elif _dt(g["end"]) > _dt(same["end"]):
                same["end"] = g["end"]  # the monitor sent the same sleep again, longer
                res["updated"] += 1
            else:
                res["duplicates"] += 1
        cur["sessions"] = lst
        return cur

    def add_once(cur):
        res.update(stored=0, updated=0, duplicates=0)  # the store may retry the mutate: count from zero each time
        return add(cur)

    user_kv.update(_owner(subject), KEY, add_once, {})
    result = {"received": len(items), **res, "rejected": rejected}
    user_kv.update(_owner(subject), RAW_KEY + t.date().isoformat(),
                   lambda cur: list(cur or []) + [{"received_at": _iso(t), "device_id": device["id"], "payload": payload, "result": result}], [])

    def touch(cur):
        cur = dict(cur or {})
        for d in cur.get("devices", []):
            if d["id"] == device["id"]:
                d["last_used_at"] = _iso(t)
        return cur

    user_kv.update(_owner(subject), KEY, touch, {})
    return result


# -- manual entries for a grown-up (the baby's stay in the baby log) -------------------------------------------


def toggle(viewer, subject, now=None, at=None, entry_id=None):
    """One tap: stop the open sleep or start one. Same idea as the baby's Sleep button."""
    _need_write(viewer, subject)
    if subject == member_health.BABY:
        return baby.sleep_toggle(viewer, now=now, at=at, entry_id=entry_id)
    t = baby._parse(at, viewer["name"], "at", now, past=True) if at else _utc(now)
    box = {}

    def mutate(cur):
        cur = dict(cur or {})
        lst = [dict(x) for x in cur.get("entries", [])]
        if entry_id:
            for x in lst:
                if x["id"] == entry_id or x.get("stop_id") == entry_id:
                    box["e"], box["state"] = x, ("started" if x["id"] == entry_id else "stopped")
                    return cur
        for x in reversed(lst):
            if x.get("source") == "manual" and not x.get("hidden") and x.get("end") is None:
                x["end"] = _iso(max(t, _dt(x["start"])))
                if entry_id:
                    x["stop_id"] = entry_id
                box["e"], box["state"] = x, "stopped"
                break
        else:
            e = {"id": entry_id or uuid.uuid4().hex[:10], "source": "manual", "start": _iso(t), "end": None,
                 "by": viewer["name"], "note": "", "hidden": False, "created_at": _iso(_utc(now))}
            lst.append(e)
            box["e"], box["state"] = e, "started"
        cur["entries"] = lst
        return cur

    user_kv.update(_owner(subject), KEY, mutate, {})
    return {**box["e"], "state": box["state"]}


def add_manual(viewer, subject, start, end, note="", now=None):
    """A sleep typed in after the fact (3 AM: 'she slept 10:40 to 12:05')."""
    _need_write(viewer, subject)
    name = viewer["name"]
    if subject == member_health.BABY:
        return baby.add_entry(viewer, "sleep", at=start, end_at=end, note=note, now=now)
    s, e = baby._parse(start, name, "start"), baby._parse(end, name, "end")
    if e <= s:
        raise ValueError("Sleep can't end before it starts")
    rec = {"id": uuid.uuid4().hex[:10], "source": "manual", "start": _iso(s), "end": _iso(e), "by": name,
           "note": (note or "").strip(), "hidden": False, "created_at": _iso(_utc(now))}
    user_kv.update(_owner(subject), KEY, lambda cur: {**(cur or {}), "entries": list((cur or {}).get("entries", [])) + [rec]}, {})
    return rec


def _find(subject, sid):
    if subject == member_health.BABY:
        for e in baby._load():
            if e["id"] == sid and e["kind"] == "sleep":
                return "baby"
    d = _doc(subject)
    if subject != member_health.BABY and re.fullmatch(r"w\d{8}T\d{4}", str(sid)):
        return "watch"  # Watch rows are computed from readings: hiding is a flag kept beside them
    if any(x["id"] == sid for x in d["entries"]):
        return "entry"
    if any(x["id"] == sid for x in d["sessions"]):
        return "session"
    raise ValueError("No such sleep entry")


def set_hidden(viewer, subject, sid, hidden=True):
    """Hide or restore any sleep row (manual or device). Never deletes."""
    _need_write(viewer, subject)
    where = _find(subject, sid)
    if where == "baby":
        return baby.set_hidden(viewer, sid, hidden)
    if where == "watch":
        def flag(cur):
            cur = dict(cur or {})
            ids = [i for i in cur.get("hidden_watch", []) if i != sid]
            if hidden:
                ids.append(sid)
            cur["hidden_watch"] = ids
            return cur

        user_kv.update(_owner(subject), KEY, flag, {})
        return {"id": sid, "hidden": bool(hidden)}
    field = "entries" if where == "entry" else "sessions"

    def mutate(cur):
        cur = dict(cur or {})
        lst = [dict(x) for x in cur.get(field, [])]
        for x in lst:
            if x["id"] == sid:
                retention.stamp(x, hidden)
        cur[field] = lst
        return cur

    user_kv.update(_owner(subject), KEY, mutate, {})
    return {"id": sid, "hidden": bool(hidden)}


def edit(viewer, subject, sid, start=None, end=None, note=None):
    """Fix a manual entry. A device reading is not edited: hide it and type the real one (manual wins)."""
    _need_write(viewer, subject)
    where = _find(subject, sid)
    if where == "session":
        raise ValueError("A monitor's reading can't be edited. Hide it and add the real sleep by hand (a hand entry always wins).")
    if where == "baby":
        return baby.edit_entry(viewer, sid, at=start, end_at=end, note=note)
    name = viewer["name"]
    box = {}

    def mutate(cur):
        cur = dict(cur or {})
        lst = [dict(x) for x in cur.get("entries", [])]
        for x in lst:
            if x["id"] != sid:
                continue
            y = dict(x)
            if start:
                y["start"] = _iso(baby._parse(start, name, "start"))
            if end:
                y["end"] = _iso(baby._parse(end, name, "end"))
            if note is not None:
                y["note"] = str(note).strip()
            if y.get("end") and _dt(y["end"]) < _dt(y["start"]):
                raise ValueError("Sleep can't end before it starts")
            x.update(y)
            box["e"] = x
        cur["entries"] = lst
        return cur

    user_kv.update(_owner(subject), KEY, mutate, {})
    return box["e"]


# -- reading: merge the sources into plain sessions ---------------------------------------------------------------


def _manual_rows(subject):
    out = []
    if subject == member_health.BABY:
        for e in baby._load():
            if e["kind"] == "sleep":
                out.append({"id": e["id"], "start": e["at"], "end": e.get("end_at"), "by": e.get("by", ""), "hidden": bool(e.get("hidden")),
                            "note": e.get("note", ""), "source": "manual"})
    else:
        for e in _doc(subject)["entries"]:
            out.append({"id": e["id"], "start": e["start"], "end": e.get("end"), "by": e.get("by", ""), "hidden": bool(e.get("hidden")),
                        "note": e.get("note", ""), "source": "manual"})
    return out


def _watch_rows(subject, lo, hi):
    """Apple Watch sleep readings (health module) joined into sessions; only for grown-ups."""
    if subject == member_health.BABY:
        return []
    try:
        from module_packages.health.backend import store as hstore
    except Exception:
        return []
    rows = [r for r in hstore.readings_between(subject, lo - timedelta(days=1), hi)
            if r["type"] == "sleep" and (r.get("stage") or "") not in hstore.SLEEP_NOT_ASLEEP]
    spans = sorted((_dt(r["start"]), _dt(r["end"])) for r in rows)
    out, cur = [], None
    for s, e in spans:
        if cur and s <= cur[1] + timedelta(minutes=30):
            cur[1] = max(cur[1], e)
        else:
            cur = [s, e]
            out.append(cur)
    off = set(_doc(subject)["hidden_watch"])
    rows_out = []
    for s, e in out:
        wid = "w" + _iso(s)[:16].replace(":", "").replace("-", "")
        rows_out.append({"id": wid, "start": _iso(s), "end": _iso(e), "hidden": wid in off, "note": "", "device": "Watch"})
    return rows_out


def _subtract(span, cuts):
    """span (s, e) minus the cut intervals -> list of (s, e) left (a sliver under a minute is dropped)."""
    parts = [span]
    for cs, ce in cuts:
        nxt = []
        for s, e in parts:
            if ce <= s or cs >= e:
                nxt.append((s, e))
                continue
            if cs > s:
                nxt.append((s, cs))
            if ce < e:
                nxt.append((ce, e))
        parts = nxt
    return [(s, e) for s, e in parts if (e - s).total_seconds() >= 60]


def sessions(subject, lo, hi, t):
    """Sleep spans in [lo, hi), hidden ones included and flagged: manual first, then device spans with manual time
    cut out and overlapping devices joined. A device span fully inside a manual one is kept as `covered`."""
    out = []
    for m in _manual_rows(subject):
        s = _dt(m["start"])
        e = _dt(m["end"]) if m["end"] else t
        if e < lo or s >= hi:
            continue
        out.append({**m, "_s": s, "_e": e, "device": "", "covered": False})
    cuts = [(r["_s"], r["_e"]) for r in out if not r["hidden"]]
    pieces = []
    for d in _doc(subject)["sessions"] + _watch_rows(subject, lo, hi):
        s, e = _dt(d["start"]), _dt(d["end"])
        if e < lo or s >= hi:
            continue
        name = d.get("device", "")
        if d.get("hidden"):
            out.append({"id": d["id"], "start": d["start"], "end": d["end"], "by": name, "hidden": True, "note": d.get("note", ""),
                        "source": "device", "device": name, "_s": s, "_e": e, "covered": False})
            continue
        left = _subtract((s, e), cuts)
        if not left:
            out.append({"id": d["id"], "start": d["start"], "end": d["end"], "by": name, "hidden": False, "note": "",
                        "source": "device", "device": name, "_s": s, "_e": e, "covered": True})
        pieces += [{"id": d["id"], "_s": ls, "_e": le, "device": name, "note": d.get("note", "")} for ls, le in left]
    pieces.sort(key=lambda x: x["_s"])
    merged = []
    for x in pieces:
        if merged and x["_s"] <= merged[-1]["_e"]:
            m = merged[-1]
            m["_e"] = max(m["_e"], x["_e"])
            if x["device"] not in m["devices"]:
                m["devices"].append(x["device"])
        else:
            merged.append({"id": x["id"], "_s": x["_s"], "_e": x["_e"], "devices": [x["device"]], "note": x["note"]})
    for m in merged:
        name = " + ".join(m["devices"])
        out.append({"id": m["id"], "start": _iso(m["_s"]), "end": _iso(m["_e"]), "by": name, "hidden": False, "note": m["note"],
                    "source": "device", "device": name, "_s": m["_s"], "_e": m["_e"], "covered": False})
    out.sort(key=lambda r: r["_s"])
    for r in out:
        r["minutes"] = max(0, round((r["_e"] - r["_s"]).total_seconds() / 60))
        r["open"] = r["source"] == "manual" and r["end"] is None
    return out


def _bucket(s, e, tz):
    """The 'sleep day' a session belongs to: midpoint + 5 h, so a night 8 PM-6 AM counts on the morning's date and the
    naps after it are the same day. Returns (date, is_night)."""
    mid = (s + (e - s) / 2).astimezone(tz)
    return (mid + timedelta(hours=5)).date(), (mid.hour >= 19 or mid.hour < 7)


def _bar(r, day, tz):
    """Place on the day's strip, which runs 7 PM yesterday -> 7 PM today: left and width in percent."""
    start = datetime.combine(day - timedelta(days=1), time(19, 0), tz).astimezone(timezone.utc)
    s, e = max(r["_s"], start), min(r["_e"], start + timedelta(hours=24))
    if e <= s:
        return None
    return {"left": round((s - start).total_seconds() / 864, 2), "width": round(max(0.6, (e - s).total_seconds() / 864), 2)}


def _clock(dt):
    return dt.strftime("%I:%M %p").lstrip("0")


def _hm(m):
    m = int(round(m))
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def view(viewer, subject, days=14, now=None):
    """Everything the Sleep screen draws for `subject`, from the viewer's side (privacy checked first)."""
    _need_read(viewer, subject)
    t = _utc(now)
    tz = _tz(viewer["name"])
    days = max(1, min(int(days or 14), 60))
    today = (t.astimezone(tz) + timedelta(hours=5)).date()
    lo = datetime.combine(today - timedelta(days=days + 1), time(19, 0), tz).astimezone(timezone.utc)
    rows = sessions(subject, lo, t + timedelta(hours=1), t)
    live = [r for r in rows if not r["hidden"] and not r["covered"]]
    age = win = None
    if subject == member_health.BABY:
        age = baby._baby_age_days(t.astimezone(tz).date())
        if age is not None and age >= 0:
            win = baby.wake_window_for(age)
    by_day = {}
    for r in live:
        d, r["night"] = _bucket(r["_s"], r["_e"], tz)
        by_day.setdefault(d, []).append(r)
    out_days = []
    for n in range(days):
        d = today - timedelta(days=n)
        lst = sorted(by_day.get(d, []), key=lambda r: r["_s"])
        nights = [r for r in lst if r["night"]]
        naps = [r for r in lst if not r["night"]]
        wakes = sum(1 for a, b in zip(nights, nights[1:]) if 0 < (b["_s"] - a["_e"]).total_seconds() / 60 <= NIGHT_GAP_MIN)
        gaps = [round(g) for a, b, g in ((a, b, (b["_s"] - a["_e"]).total_seconds() / 60) for a, b in zip(lst, lst[1:]))
                if 10 <= g <= 360 and not (a["night"] and b["night"])]
        off = [g for g in gaps if win and not (win[0] - 15 <= g <= win[1] + 15)]
        shown = [{"id": r["id"], "start": r["start"], "end": r["end"], "minutes": r["minutes"], "source": r["source"], "by": r["by"],
                  "device": r["device"], "night": r["night"], "open": r["open"], "note": r["note"],
                  "local": _clock(r["_s"].astimezone(tz)) + " – " + ("now" if r["open"] else _clock(r["_e"].astimezone(tz))),
                  "bar": _bar(r, d, tz)} for r in lst]
        out_days.append({
            "date": d.isoformat(), "total": sum(r["minutes"] for r in lst), "night": sum(r["minutes"] for r in nights),
            "day": sum(r["minutes"] for r in naps), "naps": len(naps), "longest": max((r["minutes"] for r in lst), default=0),
            "wakes": wakes, "wake_window_avg": round(sum(gaps) / len(gaps)) if gaps else None, "wake_windows_off": len(off),
            "sessions": shown, "has_data": bool(lst)})
    out_days.sort(key=lambda x: x["date"])
    filled = [x for x in out_days if x["has_data"] and x["date"] != today.isoformat()]  # today is still going

    def avg(lst, k):
        return round(sum(x[k] for x in lst) / len(lst)) if lst else None

    last7, prev7 = filled[-7:], filled[-14:-7]
    trend = {"avg7": avg(last7, "total"), "avg14": avg(filled[-14:], "total"), "prev7": avg(prev7, "total"), "night7": avg(last7, "night"),
             "day7": avg(last7, "day"), "wakes7": round(sum(x["wakes"] for x in last7) / len(last7), 1) if last7 else None,
             "longest7": avg(last7, "longest"), "days_with_data": len(filled)}
    hidden = [{"id": r["id"], "minutes": r["minutes"], "source": r["source"], "by": r["by"],
               "local": r["_s"].astimezone(tz).strftime("%a %I:%M %p").replace(" 0", " ")} for r in rows if r["hidden"]]
    open_now = next((r for r in reversed(live) if r["open"]), None)
    return {"subject": subject, "today": today.isoformat(), "age_days": age, "wake_window": ({"lo": win[0], "hi": win[1]} if win else None),
            "days": out_days, "trend": trend, "hidden": hidden, "devices": [_public(d) for d in _doc(subject)["devices"]],
            "sleeping_since": open_now["start"] if open_now else None,
            "summary": f"{_hm(trend['avg7'])} a day over the last {len(last7)} days" if trend["avg7"] else "No finished days yet"}
