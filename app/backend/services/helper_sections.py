"""Helper (Guest) accounts: a Guest sees ONLY the sections a parent switched on for that person.

Deny by default (owner, 2026-12-27: "change the guest type role to hide everything and modules
except the things toggled on"). One registry of sections; one server gate (`allowed`) that the
request middleware in main.py applies to every /api route for a Guest; a new module or route is
closed to Guests automatically because only listed routes are ever allowed.

Stored on the user record: `helper_sections` (list of section ids), `helper_off` (true = switched
off: login refused, everything they logged stays), `helper_invite` ({hash, created_at, by}).
"""

import hashlib
import re
import secrets
from datetime import datetime, timezone

from services import auth_service, family_scope
from services.store import users as users_store

# id -> what it is. `routes` are (METHOD, regex) pairs a helper with the section may call.
# `modules` are the app modules the section needs switched on for the account.
# `built` False = listed for the parent screen but can't be switched on yet.
SECTIONS: dict[str, dict] = {
    "baby_care": {
        "title": "Elora's care",
        "covers": "Feeds, diapers and sleep: the log and today's totals.",
        "can_do": "Log a feed, a diaper or a sleep, and use the feed timer. Can't see her medical history, labs, photos, growth or notes.",
        "modules": ["daily"],
        "built": True,
        "routes": [
            ("GET", r"/api/v1/daily/baby"),
            ("GET", r"/api/v1/daily/baby/entries"),
            ("POST", r"/api/v1/daily/baby/entries"),
            ("GET", r"/api/v1/daily/baby/feed-timer"),
            ("POST", r"/api/v1/daily/baby/feed-timer/(start|switch|stop|cancel)"),
            ("POST", r"/api/v1/daily/baby/sleep"),
        ],
    },
    "jaylin_meds": {
        "title": "Jaylin's doses",
        "covers": "Due doses only, never history.",
        "can_do": "Mark a due dose given. Only works while Jaylin's own switch allows it.",
        "modules": [],
        "built": False,
        "routes": [],
    },
    "housework": {
        "title": "Housework",
        "covers": "Family chores.",
        "can_do": "Check chores off and add one.",
        "modules": [],
        "built": False,
        "routes": [],
    },
    "food": {
        "title": "Food",
        "covers": "Meals brought or cooked, and the grocery list.",
        "can_do": "Add to the list and check items off.",
        "modules": [],
        "built": False,
        "routes": [],
    },
}

# Any signed-in helper may always do these (sign in/out, see who they are, change own password).
ALWAYS = [
    ("GET", r"/api/v1/auth/me"),
    ("POST", r"/api/v1/auth/logout"),
    ("POST", r"/api/v1/auth/me/password"),
    ("GET", r"/api/v1/health(/.*)?"),
]

_NOT_BUILT = "That section isn't built yet."


def is_helper(user: dict) -> bool:
    """A Guest account (deny-by-default). Admins are never helpers."""
    return user.get("role") != "admin" and (
        user.get("role") == "guest" or family_scope.is_guest(user)
    )


def sections_of(user: dict) -> list[str]:
    return [s for s in user.get("helper_sections") or [] if s in SECTIONS and SECTIONS[s]["built"]]


def has(user: dict, section: str) -> bool:
    return is_helper(user) and not user.get("helper_off") and section in sections_of(user)


def allowed(user: dict, method: str, path: str) -> bool:
    """May this Guest call this route? False unless an ALWAYS or toggled-section route matches."""
    if user.get("helper_off"):
        return False
    rules = list(ALWAYS)
    for sid in sections_of(user):
        rules += SECTIONS[sid]["routes"]
    method = method.upper()
    path = path.rstrip("/") or "/"
    return any(m == method and re.fullmatch(p, path) for m, p in rules)


def modules_for(sections: list[str]) -> list[str]:
    out: list[str] = []
    for s in sections:
        for m in SECTIONS[s]["modules"]:
            if m not in out:
                out.append(m)
    return out


def registry_view() -> list[dict]:
    return [
        {"id": k, "title": v["title"], "covers": v["covers"], "can_do": v["can_do"], "built": v["built"]}
        for k, v in SECTIONS.items()
    ]


def _helper_or_error(user_id: str) -> dict:
    u = auth_service.get_user_by_id(user_id)
    if not u or not is_helper(u):
        raise ValueError("Not a helper account")
    return u


def set_sections(user_id: str, sections: list[str]) -> dict:
    """Parent sets the toggles. Unknown ids and not-yet-built sections are refused."""
    u = _helper_or_error(user_id)
    clean: list[str] = []
    for s in sections:
        if s not in SECTIONS:
            raise ValueError(f"Unknown section '{s}'")
        if not SECTIONS[s]["built"]:
            raise ValueError(_NOT_BUILT)
        if s not in clean:
            clean.append(s)
    # modules the sections need are switched on for the account; everything else stays on the Guest default (off)
    users_store.update(u["id"], {"helper_sections": clean, "enabled_modules": modules_for(clean)})
    return {"id": u["id"], "helper_sections": clean}


def set_active(user_id: str, active: bool) -> dict:
    u = _helper_or_error(user_id)
    users_store.update(u["id"], {"helper_off": not active})
    return {"id": u["id"], "active": active}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_helper(name: str, parent: dict) -> tuple[dict, str]:
    """A new Guest account with nothing switched on, plus its one-time invite token."""
    uid_tail = secrets.token_hex(4)
    user = auth_service.create_user(
        f"helper-{uid_tail}@helpers.example.com", secrets.token_urlsafe(24), name, role="guest"
    )
    token = new_invite(user["id"], parent)
    users_store.update(
        user["id"],
        {"feature_role": "guest", "helper_sections": [], "enabled_modules": [], "helper_off": False},
    )
    return user, token


def new_invite(user_id: str, parent: dict) -> str:
    """(Re)make the invite link token; the old one stops working. Only the hash is stored."""
    _helper_or_error(user_id)
    token = secrets.token_urlsafe(32)
    users_store.update(
        user_id,
        {"helper_invite": {"hash": _hash(token), "created_at": datetime.now(timezone.utc).isoformat(), "by": parent["name"]}},
    )
    return token


def revoke_invite(user_id: str) -> None:
    users_store.update(user_id, {"helper_invite": None})


def find_by_invite(token: str) -> dict | None:
    if not token:
        return None
    h = _hash(token)
    for u in users_store.list_all():
        inv = u.get("helper_invite")
        if inv and secrets.compare_digest(inv.get("hash", ""), h) and is_helper(u):
            return u
    return None


def accept_invite(token: str, email: str, password: str) -> dict:
    """The helper opens the link and sets their own sign-in. Single use."""
    u = find_by_invite(token)
    if not u:
        raise ValueError("This invite link isn't valid any more.")
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters.")
    try:
        users_store.update(
            u["id"],
            {"email": email.strip().lower(), "hashed_password": auth_service.hash_password(password), "helper_invite": None},
        )
    except users_store.DuplicateUser:
        raise ValueError("That email is already used.")
    return auth_service.get_user_by_id(u["id"])


def list_helpers() -> list[dict]:
    out = []
    for u in auth_service.all_users():
        if not is_helper(u):
            continue
        out.append({
            "id": u["id"], "name": u["name"], "email": u.get("email", ""),
            "sections": u.get("helper_sections") or [], "active": not u.get("helper_off"),
            "invite_pending": bool(u.get("helper_invite")),
            "created_at": u.get("created_at"),
        })
    return out
