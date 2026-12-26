"""Hidden entries are deleted for good 30 days after they were hidden.

"Remove" on a baby log entry, a health record or a sleep row only hides it
(`hidden: true`). Hiding also stamps `hidden_at`; restoring clears it. The daily
purge (scheduler `job_hidden_purge`) deletes anything hidden more than
HIDDEN_DAYS ago. A hidden row with no `hidden_at` (hidden before this existed)
gets the stamp the first time the purge sees it, so its 30 days start then and
nothing is purged at once."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from services.store import user_kv
from services.store.scoped import FAMILY_STORE

logger = logging.getLogger(__name__)

HIDDEN_DAYS = 30
HIDE_NOTE = f"Hidden entries are deleted for good after {HIDDEN_DAYS} days; restore one before then to keep it."


def _iso(now: datetime | None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()


def stamp(row: dict, hidden: bool, now: datetime | None = None) -> None:
    """Call where a row's `hidden` flag is set: starts or clears the 30-day clock."""
    row["hidden"] = bool(hidden)
    if hidden:
        if not row.get("hidden_at"):
            row["hidden_at"] = _iso(now)
    else:
        row.pop("hidden_at", None)


def _parse(s: Any) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(s))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _sweep(rows: list[dict], now: datetime, gone: list[dict]) -> list[dict]:
    keep = []
    cutoff = now - timedelta(days=HIDDEN_DAYS)
    for r in rows:
        if not r.get("hidden"):
            keep.append(r)
            continue
        at = _parse(r.get("hidden_at")) if r.get("hidden_at") else None
        if at is None:
            r["hidden_at"] = _iso(now)  # hidden before the stamp existed: the clock starts now
            keep.append(r)
        elif at <= cutoff:
            gone.append(r)
        else:
            keep.append(r)
    return keep


def _purge_store(owner: str, key: str, fields: tuple[str, ...], now: datetime) -> list[dict]:
    gone: list[dict] = []

    def mutate(cur):
        cur = dict(cur or {})
        for f in fields:
            if isinstance(cur.get(f), list):
                cur[f] = _sweep(cur[f], now, gone)
        return cur

    user_kv.update(owner, key, mutate, {})
    return gone


def purge_hidden(now: datetime | None = None) -> dict:
    """Run the purge over the family baby log, baby health records, every
    person's own health records and every person's sleep rows."""
    from services.auth_service import list_users

    from . import baby, baby_health, member_health, sleep_log

    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    out = {"baby_log": 0, "baby_health": 0, "member_health": 0, "sleep": 0}
    out["baby_log"] = len(_purge_store(FAMILY_STORE, baby.KEY, ("entries",), now))
    gone = _purge_store(FAMILY_STORE, baby_health.KEY, ("records",), now)
    out["baby_health"] = len(gone)
    for r in gone:  # a purged milestone's photos go with it
        for p in r.get("photos") or []:
            try:
                (baby_health.photo_dir() / p["file"]).unlink(missing_ok=True)
            except Exception:
                logger.exception("could not remove purged photo %s", p.get("file"))
    for u in list_users():
        out["member_health"] += len(_purge_store(u["name"], member_health.KEY, ("records",), now))
        out["sleep"] += len(_purge_store(u["name"], sleep_log.KEY, ("entries", "sessions"), now))
    return out
