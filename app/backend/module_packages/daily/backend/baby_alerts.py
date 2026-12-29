"""Baby log nudges and the hand-off line.

- `handoff(card)`: one line + one sub-line for the other parent ("Jaylin fed Left 12 min · 1h 05m ago").
- Partner push (a setting, default OFF; mode off / feeds / all): when one parent logs, the other parent's phone
  gets "Jaylin logged: Fed Left 12 min". Never to the person who logged, never to a Guest.
- Forgotten-timer nudge: `run_timer_nudge()` (scheduler, every 5 min) pushes once when a feed timer has been
  running NUDGE_MINUTES, with a "Stop now" button (and the app opens for "It ended at...").
Plain facts only."""

import logging
from datetime import datetime, timezone

from module_packages.daily.backend import baby
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

logger = logging.getLogger("logcore.baby_alerts")

PUSH_KEY = "baby_push_v1"
MODES = ("off", "feeds", "all")
NUDGE_MINUTES = 25  # a feed timer still running after this gets one nudge


def push_mode() -> str:
    m = (user_kv.get(FAMILY_STORE, PUSH_KEY, {}) or {}).get("mode", "off")
    return m if m in MODES else "off"


def set_push_mode(user: dict, mode: str) -> dict:
    baby._can_write(user)
    if mode not in MODES:
        raise ValueError("mode must be off, feeds or all")
    user_kv.update(FAMILY_STORE, PUSH_KEY, lambda cur: {"mode": mode}, {})
    return {"mode": mode}


def handoff(card: dict) -> dict | None:
    """Two short lines from the baby card: the last feed (who, what, how long ago), then the rest."""
    lf, ld = card.get("last_feed"), card.get("last_diaper")
    if not lf and not ld and not card.get("sleeping"):
        return None
    head = f"{lf['by']} · {lf['label']} · {lf['ago']} ago" if lf else "No feed logged yet"
    bits = []
    if ld:
        bits.append(f"{'Wet + dirty' if ld['diaper'] == 'both' else ld['diaper'].capitalize()} diaper {ld['ago']} ago ({ld['by']})")
    ns = card.get("next_side") or (lf or {}).get("next_side")
    if ns in ("L", "R"):
        bits.append(f"Next: {'Left' if ns == 'L' else 'Right'}")
    sl = card.get("sleeping")
    if sl:
        bits.append(f"Asleep {baby._ago(sl.get('minutes', 0))}")
    elif card.get("sleep_today"):
        bits.append(f"Slept {card['sleep_today']} today")
    return {"head": head, "sub": " · ".join(bits)}


def _others(name: str) -> list[str]:
    from services import auth_service, family_scope

    return [u["name"] for u in auth_service.all_users() if u["name"] != name and not family_scope.is_guest(u)]


def after_log(user: dict, kind: str, text: str, notify=None) -> int:
    """Partner push for one logged entry. Returns pushes sent. Never raises."""
    try:
        mode = push_mode()
        if mode == "off" or (mode == "feeds" and kind != "feed"):
            return 0
        if notify is None:
            from services.suggestions_service import notify_user as notify
        n = 0
        for other in _others(user["name"]):
            notify(other, f"{user['name']} logged: {text}", "Baby log", source="baby_log", url="/")
            n += 1
        return n
    except Exception:
        logger.exception("partner push failed")
        return 0


def run_timer_nudge(now=None, notify=None) -> int:
    """One push per running feed timer once it passes the nudge time. Returns pushes sent. Never raises."""
    try:
        from services import auth_service, family_scope

        t = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        box: dict = {}
        limit = baby.timer_limit()
        mins = min(NUDGE_MINUTES, max(5, limit - 10))

        def mutate(cur):
            tm = (cur or {}).get("timer")
            if not tm or tm.get("nudged_at"):
                return cur
            started = datetime.fromisoformat(tm["started_at"])
            if (t - started).total_seconds() / 60 < mins:
                return cur
            tm["nudged_at"] = t.replace(microsecond=0).isoformat()
            box["tm"] = dict(tm)
            box["mins"] = round((t - started).total_seconds() / 60)
            return cur

        user_kv.update(FAMILY_STORE, baby.KEY, mutate, {"entries": []})
        if "tm" not in box:
            return 0
        tm = box["tm"]
        side = {"L": "Left", "R": "Right", "bottle": "Bottle"}.get(tm["segments"][-1]["type"], "Feed")
        if notify is None:
            from services.suggestions_service import notify_user as notify
        actions = [
            {"action": "stop", "title": "Stop now", "post": "/api/v1/daily/baby/feed-timer/stop", "body": {"timer_id": tm["id"]}},
            {"action": "ended", "title": "Ended at…"},
        ]
        n = 0
        for u in auth_service.all_users():
            if family_scope.is_guest(u):
                continue
            notify(u["name"], f"🍼 {side} feed still running ({box['mins']} min)",
                   'Tap Stop, or "Ended at…" to type when it really ended.', source="baby_timer", url="/",
                   push_actions=actions, tag=f"feed-timer-{tm['id']}")
            n += 1
        return n
    except Exception:
        logger.exception("feed timer nudge failed")
        return 0
