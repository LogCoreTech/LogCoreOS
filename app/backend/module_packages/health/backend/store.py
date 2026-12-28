"""Health readings from an Apple Watch (or anything that can POST JSON), no cloud.

Storage (user_kv, no new tables):
- `health:tokens` (owner = the member): their ingest tokens. Only a SHA-256 hash
  of each secret is kept; revoking marks `revoked_at`, nothing is deleted.
- `health:readings:<YYYY-MM-DD>` (owner = the member, day = the reading's UTC
  start date): the normalized readings of that day. One shard a day keeps each
  row small and makes (type, start, end) dedupe a lookup inside one shard.
- `health:raw:<YYYY-MM-DD>` (day received): every payload exactly as it arrived,
  with what we made of it. Never trimmed.
Nothing here deletes data."""

import hashlib
import math
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services import auth_service
from services.store import user_kv

TOKEN_PREFIX = "lchealth_"
KEY_TOKENS = "health:tokens"
MAX_PER_REQUEST = 2000
MAX_TOKENS = 10

# type -> (default unit, min, max). Values outside are rejected, not clipped.
TYPES = {
    "heart_rate": ("bpm", 20, 260),
    "resting_hr": ("bpm", 20, 200),
    "spo2": ("%", 50, 100),
    "steps": ("count", 0, 200000),
    "sleep": ("min", 0, 1440),
}
SLEEP_NOT_ASLEEP = {"awake", "inbed", "in bed"}


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# -- tokens ----------------------------------------------------------------------


def _public(t: dict) -> dict:
    return {k: t.get(k) for k in ("id", "name", "created_at", "created_by", "last_used_at", "revoked_at", "revoked_by")}


def list_tokens(member: str) -> list[dict]:
    return [_public(t) for t in user_kv.get(member, KEY_TOKENS, []) or []]


def create_token(member: str, name: str, created_by: str) -> dict:
    """Make a token for `member`. The secret is returned ONCE and never stored."""
    name = (name or "Apple Watch").strip()[:60] or "Apple Watch"
    secret = secrets.token_urlsafe(32)
    tid = uuid.uuid4().hex[:8]
    rec = {"id": tid, "name": name, "hash": _hash(secret), "created_at": _now().isoformat(),
           "created_by": created_by, "last_used_at": None, "revoked_at": None, "revoked_by": None}

    def add(cur):
        cur = list(cur or [])
        if sum(1 for t in cur if not t.get("revoked_at")) >= MAX_TOKENS:
            raise ValueError(f"At most {MAX_TOKENS} active tokens; revoke one first.")
        cur.append(rec)
        return cur

    user_kv.update(member, KEY_TOKENS, add, default=[])
    return {**_public(rec), "token": f"{TOKEN_PREFIX}{tid}_{secret}"}


def revoke_token(member: str, token_id: str, by: str) -> dict | None:
    found = {}

    def mark(cur):
        cur = list(cur or [])
        for t in cur:
            if t["id"] == token_id:
                if not t.get("revoked_at"):
                    t["revoked_at"] = _now().isoformat()
                    t["revoked_by"] = by
                found.update(_public(t))
        return cur

    user_kv.update(member, KEY_TOKENS, mark, default=[])
    return found or None


def authenticate(token: str) -> tuple[str, str] | None:
    """Token -> (member name, token id), or None. Constant-time hash compare."""
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    try:
        tid, secret = token[len(TOKEN_PREFIX):].split("_", 1)
    except ValueError:
        return None
    digest = _hash(secret)
    for owner in user_kv.owners(KEY_TOKENS):
        for t in user_kv.get(owner, KEY_TOKENS, []) or []:
            if t["id"] == tid and not t.get("revoked_at") and secrets.compare_digest(t["hash"], digest):
                if auth_service.get_user_by_name(owner) is None:
                    return None
                return owner, tid
    return None


def _touch(member: str, tid: str) -> None:
    def mark(cur):
        for t in cur or []:
            if t["id"] == tid:
                t["last_used_at"] = _now().isoformat()
        return cur

    user_kv.update(member, KEY_TOKENS, mark, default=[])


# -- ingest ----------------------------------------------------------------------


def _tz(member: str) -> ZoneInfo:
    try:
        return ZoneInfo(auth_service.get_user_timezone(member))
    except Exception:
        return ZoneInfo("UTC")


def _parse_time(v, tz: ZoneInfo) -> datetime:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return datetime.fromtimestamp(v, timezone.utc)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("start/end must be an ISO 8601 time")
    s = v.strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"can't read time '{v[:40]}'")
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)  # no offset sent: the member's own clock
    return d.astimezone(timezone.utc)


def normalize(item, tz: ZoneInfo) -> dict:
    """One reading -> the stored shape, or ValueError saying why not."""
    if not isinstance(item, dict):
        raise ValueError("each reading must be an object")
    typ = str(item.get("type") or "").strip().lower().replace(" ", "_")
    typ = {"heartrate": "heart_rate", "hr": "heart_rate", "resting_heart_rate": "resting_hr", "step": "steps",
           "step_count": "steps", "oxygen": "spo2", "blood_oxygen": "spo2"}.get(typ, typ)
    if typ not in TYPES:
        raise ValueError(f"type must be one of {', '.join(TYPES)}")
    unit0, lo, hi = TYPES[typ]
    start = _parse_time(item.get("start"), tz)
    end = _parse_time(item.get("end") or item.get("start"), tz)
    if end < start:
        raise ValueError("end is before start")
    stage = None
    raw_value = item.get("value")
    unit = str(item.get("unit") or "").strip()[:16]
    if typ == "sleep":
        if isinstance(raw_value, str) and not _isnum(raw_value):
            stage = raw_value.strip().lower()[:24]  # Shortcuts gives the stage name (Core, REM, Awake...)
            value, unit = (end - start).total_seconds() / 60, "min"
        else:
            value = _num(raw_value if raw_value is not None else (end - start).total_seconds() / 60)
            unit = {"hr": "hr", "h": "hr", "hours": "hr", "hour": "hr", "s": "s", "sec": "s"}.get(unit.lower(), "min")
            value = {"hr": value * 60, "s": value / 60}.get(unit, value)
            unit = "min"
            stage = str(item.get("stage") or "").strip().lower()[:24] or None
    else:
        value = _num(raw_value)
        unit = unit or unit0
        if typ == "spo2" and value <= 1:
            value, unit = value * 100, "%"  # Health gives a fraction (0.97)
    if not (lo <= value <= hi):
        raise ValueError(f"{typ} value {value:g} is out of range ({lo}-{hi})")
    out = {"type": typ, "value": round(value, 2), "unit": unit, "start": start.isoformat(), "end": end.isoformat(),
           "source": str(item.get("source") or "")[:60]}
    if stage:
        out["stage"] = stage
    return out


def _isnum(s) -> bool:
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def _num(v) -> float:
    if isinstance(v, bool) or v is None:
        raise ValueError("value must be a number")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("value must be a number")
    if not math.isfinite(f):
        raise ValueError("value must be a finite number")
    return f


def _shard(start_iso: str) -> str:
    return f"health:readings:{start_iso[:10]}"


def ingest(member: str, payload, token_id: str | None = None) -> dict:
    """Validate and store. Bad items are listed back and skipped, good ones kept,
    the whole payload is kept raw either way. Returns counts."""
    items = payload.get("readings") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ValueError('send a JSON list of readings, or {"readings": [...]}')
    if len(items) > MAX_PER_REQUEST:
        raise ValueError(f"at most {MAX_PER_REQUEST} readings per request")
    tz = _tz(member)
    received = _now()
    good, rejected = [], []
    for i, it in enumerate(items):
        try:
            good.append(normalize(it, tz))
        except ValueError as exc:
            rejected.append({"index": i, "error": str(exc)})
    by_shard: dict[str, list[dict]] = {}
    for r in good:
        by_shard.setdefault(_shard(r["start"]), []).append(r)
    stored = duplicates = 0
    for key, rows in by_shard.items():
        res = {"s": 0, "d": 0}

        def add(cur, rows=rows, res=res):
            cur = dict(cur or {"readings": []})
            have = {(x["type"], x["start"], x["end"]) for x in cur["readings"]}
            lst = list(cur["readings"])
            for r in rows:
                k = (r["type"], r["start"], r["end"])
                if k in have:
                    res["d"] += 1
                    continue
                have.add(k)
                lst.append({"id": uuid.uuid4().hex[:12], **r, "received_at": received.isoformat()})
                res["s"] += 1
            cur["readings"] = lst
            return cur

        user_kv.update(member, key, add, default={"readings": []})
        stored += res["s"]
        duplicates += res["d"]
    result = {"received": len(items), "stored": stored, "duplicates": duplicates, "rejected": rejected}

    def keep_raw(cur):
        return list(cur or []) + [{"received_at": received.isoformat(), "token_id": token_id, "payload": payload, "result": result}]

    user_kv.update(member, f"health:raw:{received.date().isoformat()}", keep_raw, default=[])
    if token_id:
        _touch(member, token_id)
    return result


# -- reading back ----------------------------------------------------------------


def readings_between(member: str, start: datetime, end: datetime) -> list[dict]:
    """Stored readings whose start falls in [start, end), oldest first."""
    out = []
    d = start.astimezone(timezone.utc).date() - timedelta(days=0)
    last = end.astimezone(timezone.utc).date()
    while d <= last:
        doc = user_kv.get(member, f"health:readings:{d.isoformat()}", None)
        for r in (doc or {}).get("readings", []):
            s = datetime.fromisoformat(r["start"])
            if start <= s < end:
                out.append(r)
        d += timedelta(days=1)
    out.sort(key=lambda r: (r["start"], r["type"]))
    return out


def _asleep_minutes(rows: list[dict]) -> float:
    """Union of the asleep intervals (several sources must not double count)."""
    spans = sorted((datetime.fromisoformat(r["start"]), datetime.fromisoformat(r["end"])) for r in rows
                   if r["type"] == "sleep" and (r.get("stage") or "") not in SLEEP_NOT_ASLEEP)
    total, cur_s, cur_e = 0.0, None, None
    for s, e in spans:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += (cur_e - cur_s).total_seconds()
            cur_s, cur_e = s, e
        elif e > cur_e:
            cur_e = e
    if cur_e is not None:
        total += (cur_e - cur_s).total_seconds()
    return total / 60


def can_read(viewer: dict, member: str) -> bool:
    """Reading ANOTHER member's numbers (sleep included) follows their "Share with spouse" switch,
    the same rule as their health history; being an admin is not enough."""
    if member == viewer["name"]:
        return True
    from module_packages.daily.backend import member_health
    return member_health.can_read(viewer, member, records=False)


def summary(member: str, now: datetime | None = None, days: int = 7) -> dict:
    """What the Character Panel rings and the MCP tool show. A key is present only
    when there is data behind it."""
    t = now or _now()
    tz = _tz(member)
    local = t.astimezone(tz)
    midnight = datetime.combine(local.date(), datetime.min.time(), tz).astimezone(timezone.utc)
    out: dict = {"as_of": t.isoformat(), "days": days}
    rows = readings_between(member, midnight - timedelta(days=days), t + timedelta(hours=1))
    out["readings_in_window"] = len(rows)

    # steps today: per source, the biggest source wins (phone + watch both count the same steps)
    per_source: dict[str, float] = {}
    for r in rows:
        if r["type"] == "steps" and datetime.fromisoformat(r["start"]) >= midnight:
            per_source[r["source"]] = per_source.get(r["source"], 0) + r["value"]
    if per_source:
        out["steps_today"] = round(max(per_source.values()))
    # sleep: asleep time that ended since 6 PM yesterday (last night, or a nap today)
    cut = midnight - timedelta(hours=6)
    sl = [r for r in rows if r["type"] == "sleep" and datetime.fromisoformat(r["end"]) >= cut]
    if sl:
        mins = _asleep_minutes(sl)
        if mins > 0:
            out["sleep_minutes_last_night"] = round(mins)
    # heart rate
    hr_today = [r["value"] for r in rows if r["type"] == "heart_rate" and datetime.fromisoformat(r["start"]) >= midnight]
    if hr_today:
        out["heart_rate_avg_today"] = round(sum(hr_today) / len(hr_today))
        out["heart_rate_min_today"] = round(min(hr_today))
        out["heart_rate_max_today"] = round(max(hr_today))
    allhr = [r for r in rows if r["type"] == "heart_rate"]
    if allhr:
        out["heart_rate_latest"] = {"value": round(allhr[-1]["value"]), "at": allhr[-1]["start"]}
    rest = [r for r in rows if r["type"] == "resting_hr" and datetime.fromisoformat(r["start"]) >= midnight - timedelta(days=2)]
    if rest:
        out["resting_hr"] = round(rest[-1]["value"])
    ox = [r for r in rows if r["type"] == "spo2"]
    if ox:
        out["spo2_latest"] = {"value": round(ox[-1]["value"], 1), "at": ox[-1]["start"]}
    # per-day history for the MCP read (steps total, sleep minutes, avg hr)
    hist = []
    for n in range(days):
        d0 = midnight - timedelta(days=n)
        d1 = d0 + timedelta(days=1)
        day = [r for r in rows if d0 <= datetime.fromisoformat(r["start"]) < d1]
        if not day:
            continue
        ps: dict[str, float] = {}
        for r in day:
            if r["type"] == "steps":
                ps[r["source"]] = ps.get(r["source"], 0) + r["value"]
        hrs = [r["value"] for r in day if r["type"] == "heart_rate"]
        hist.append({"date": d0.astimezone(tz).date().isoformat(), "steps": round(max(ps.values())) if ps else None,
                     "sleep_minutes": round(_asleep_minutes(day)) or None, "heart_rate_avg": round(sum(hrs) / len(hrs)) if hrs else None})
    out["daily"] = hist
    out["has_data"] = any(k in out for k in ("steps_today", "sleep_minutes_last_night", "heart_rate_avg_today", "heart_rate_latest", "resting_hr"))
    return out
