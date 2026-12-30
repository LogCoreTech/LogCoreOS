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
from datetime import datetime, timedelta, timezone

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
    "health": {
        "title": "Health",
        "covers": "Health timeline, temps, medicines and doses, symptoms, appointments, vaccines, growth and labs, for the people you pick.",
        "can_do": "See and add records for the picked people only. Can't edit or hide, or see anyone you didn't pick. A grown-up's record also needs that grown-up's own OK.",
        "modules": ["daily"],
        "built": True,
        "routes": [],  # decided per person in _health_allowed below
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

# Health routes a helper with the Health section may call. Baby routes need Elora ("baby") picked; the
# /member/<name>/ routes need that person picked (and, for a grown-up, their own OK). Read and add only: no
# edit, hide, share or settings routes, no documents, no sleep.
_D = r"/api/v1/daily"
HEALTH_BABY = [
    ("GET", _D + r"/baby/(health|health/records|medicine-plans|growth|vaccines|timeline)"),
    ("POST", _D + r"/baby/health/[^/]+"),
    ("POST", _D + r"/baby/medicine-plans"),
    ("POST", _D + r"/baby/vaccines/[^/]+/done"),
]
HEALTH_MEMBER = [
    ("GET", _D + r"/member/(?P<member>[^/]+)/(timeline|medicines)"),
    ("POST", _D + r"/member/(?P<member>[^/]+)/health/[^/]+"),
    ("POST", _D + r"/member/(?P<member>[^/]+)/medicines/plans"),
]
HEALTH_LIST = ("GET", _D + r"/member")  # the picker list; the server only returns the picked people
BABY = "baby"


def is_helper(user: dict) -> bool:
    """A Guest account (deny-by-default). Admins are never helpers."""
    return user.get("role") != "admin" and (
        user.get("role") == "guest" or family_scope.is_guest(user)
    )


def sections_of(user: dict) -> list[str]:
    return [s for s in user.get("helper_sections") or [] if s in SECTIONS and SECTIONS[s]["built"]]


def has(user: dict, section: str) -> bool:
    return is_helper(user) and not user.get("helper_off") and section in sections_of(user)


def _norm_member(raw: str) -> str:
    r = (raw or "").strip().lower()
    return BABY if r in (BABY, "the baby", "elora") else r


def picked_members(user: dict) -> list[str]:
    """What the parent ticked for this helper ("baby" = Elora, else an account name). Not yet the effective list."""
    return [m for m in user.get("helper_health_members") or [] if isinstance(m, str)]


def grownup_consent(name: str) -> bool:
    """Family-only app (owner, 2026-12-29): no grown-up is asked. A parent ticks a helper for any family member and it
    works at once. The old per-person "helper_health" switch is still stored, but nothing reads it any more.
    Only a Guest account can't be ticked."""
    u = auth_service.get_user_by_name(name)
    return u is not None and not family_scope.is_guest(u)


def _is_baby_account(u: dict, baby_name: str) -> bool:
    """Elora can also exist as an account of her own (her member account). She is ONE person: the 'baby' entry."""
    return (u.get("name") or "").strip().lower() in {baby_name.strip().lower(), "baby", "the baby", "elora"}


def health_members(user: dict) -> list[str]:
    """The people whose health this helper may see and add to: whoever a parent ticked (Elora once, by 'baby')."""
    if not has(user, "health"):
        return []
    out: list[str] = []
    for m in picked_members(user):
        n = BABY if _norm_member(m) == BABY else m
        if n != BABY and not grownup_consent(n):
            continue
        if n not in out:
            out.append(n)
    return out


def health_ok(user: dict, owner: str) -> bool:
    """May this helper see/add health for `owner` ("baby" or an account name)?"""
    want = _norm_member(owner)
    return any(_norm_member(m) == want for m in health_members(user))


def _health_allowed(user: dict, method: str, path: str) -> bool:
    if not has(user, "health"):
        return False
    if method == HEALTH_LIST[0] and re.fullmatch(HEALTH_LIST[1], path):
        return True
    for m, p in HEALTH_BABY:
        if m == method and re.fullmatch(p, path):
            return health_ok(user, BABY)
    for m, p in HEALTH_MEMBER:
        hit = re.fullmatch(p, path) if m == method else None
        if hit:
            return health_ok(user, hit.group("member"))
    return False


def allowed(user: dict, method: str, path: str) -> bool:
    """May this Guest call this route? False unless an ALWAYS or toggled-section route matches."""
    if user.get("helper_off"):
        return False
    rules = list(ALWAYS)
    for sid in sections_of(user):
        rules += SECTIONS[sid]["routes"]
    method = method.upper()
    path = path.rstrip("/") or "/"
    if any(m == method and re.fullmatch(p, path) for m, p in rules):
        return True
    return _health_allowed(user, method, path)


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


def pickable_members() -> list[dict]:
    """Who a parent can tick for Health: Elora, then every grown-up / child account (not Guests)."""
    from module_packages.daily.backend import baby_profile

    try:
        baby_name = (baby_profile.get() or {}).get("name") or "Elora"
    except Exception:
        baby_name = "Elora"
    out = [{"id": BABY, "name": baby_name, "kind": "baby"}]
    for u in auth_service.all_users():
        if family_scope.is_guest(u) or _is_baby_account(u, baby_name):
            continue  # Elora's own account is hidden here (not deleted): she is already the 'baby' entry
        adult = family_scope.is_parent(u)
        out.append({"id": u["name"], "name": u["name"], "kind": "adult" if adult else "child"})
    return out


def set_health_members(user_id: str, members: list[str]) -> dict:
    """Parent ticks the people this helper may see and add to. It takes effect at once; nobody else is asked."""
    u = _helper_or_error(user_id)
    ok = {m["id"] for m in pickable_members()}
    clean: list[str] = []
    for m in members:
        m = _norm_member(m) if _norm_member(m) == BABY else m
        if m not in ok:
            raise ValueError(f"Unknown family member '{m}'")
        if m not in clean:
            clean.append(m)
    users_store.update(u["id"], {"helper_health_members": clean})
    return {"id": u["id"], "health_members": clean}


def set_active(user_id: str, active: bool) -> dict:
    u = _helper_or_error(user_id)
    users_store.update(u["id"], {"helper_off": not active})
    return {"id": u["id"], "active": active}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


INVITE_DAYS = 7  # a link works for 7 days, once


def _inv_pending(inv: dict | None) -> bool:
    return bool(inv and inv.get("hash"))


def invite_expires_at(inv: dict | None) -> datetime | None:
    """When the link stops working. Links made before expiry existed count from their creation."""
    if not inv:
        return None
    try:
        if inv.get("expires_at"):
            return datetime.fromisoformat(inv["expires_at"])
        return datetime.fromisoformat(inv["created_at"]) + timedelta(days=INVITE_DAYS)
    except (KeyError, ValueError, TypeError):
        return None


def invite_live(inv: dict | None) -> bool:
    exp = invite_expires_at(inv)
    return _inv_pending(inv) and exp is not None and datetime.now(timezone.utc) < exp


def create_invited(name: str, parent: dict, role: str = "guest", feature_role: str = "guest",
                   sections: list[str] | None = None, members: list[str] | None = None,
                   contact_id: str | None = None) -> tuple[dict, str]:
    """A new account made by invite link: the parent picks the role first (a Guest also gets its sections and
    Health people here); the person opens the link and sets their own name, email and password.
    Until then the account has a throwaway email and a random password nobody knows."""
    from services.features_service import normalize_role

    if role not in ("admin", "member", "guest"):
        raise ValueError("Unknown account type")
    fr = "guest" if role == "guest" else normalize_role(feature_role)
    tail = secrets.token_hex(4)
    user = auth_service.create_user(
        f"pending-{tail}@invite.example.com", secrets.token_urlsafe(24), name, role=role
    )
    if contact_id:
        from services import contacts_service

        try:
            contacts_service.link_self_contact(contact_id, user["name"])
        except ValueError:
            contact_id = None
    users_store.update(user["id"], {"feature_role": fr, "invite_keeps_name": bool(contact_id)})
    if role == "guest":
        users_store.update(user["id"], {"helper_sections": [], "enabled_modules": [], "helper_off": False})
        try:
            set_sections(user["id"], sections or [])
            set_health_members(user["id"], members or [])
        except ValueError:
            users_store.delete(user["id"])  # never leave a half-made account behind
            raise
    token = _make_invite(user["id"], parent)
    return auth_service.get_user_by_id(user["id"]), token


def create_helper(name: str, parent: dict) -> tuple[dict, str]:
    """A new Guest account with nothing switched on, plus its one-time invite token."""
    return create_invited(name, parent, role="guest")


def new_invite(user_id: str, parent: dict) -> str:
    """(Re)make the invite link token; the old one stops working. Only the hash is stored. A helper can always
    get a new link; any other account only while it has never signed in (it still holds an invite record)."""
    u = auth_service.get_user_by_id(user_id)
    if not u or not (is_helper(u) or u.get("helper_invite")):
        raise ValueError("No invite can be made for this account")
    return _make_invite(user_id, parent)


def _make_invite(user_id: str, parent: dict) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    users_store.update(
        user_id,
        {"helper_invite": {"hash": _hash(token), "created_at": now.isoformat(),
                           "expires_at": (now + timedelta(days=INVITE_DAYS)).isoformat(), "by": parent["name"]}},
    )
    return token


def stop_all(user_id: str) -> dict:
    """The one 'Stop all access' button: switch the helper off (sign-in refused) and cancel any open invite link.
    Their ticks stay saved (switching on again restores them) and everything they logged stays, marked with their name."""
    u = _helper_or_error(user_id)
    users_store.update(u["id"], {"helper_off": True})
    if invite_live(u.get("helper_invite")):
        revoke_invite(u["id"])
    return {"id": u["id"], "active": False}


def activity(days: int = 7, limit: int = 30) -> list[dict]:
    """Who added what and who changed access, newest first: baby entries by helper accounts plus the access changes
    parents made. Read-only; the data is already stamped when it is written."""
    from module_packages.daily.backend import baby
    from services import audit_log

    names = {u["name"] for u in auth_service.all_users() if is_helper(u)}
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows: list[dict] = []
    try:
        for e in baby._load():
            if e.get("by") in names and (e.get("created_at") or e["at"]) >= since:
                what = baby.feed_label(e) if e["kind"] == "feed" else (f"{e['diaper']} diaper" if e["kind"] == "diaper" else e["kind"])
                rows.append({"at": e.get("created_at") or e["at"], "who": e["by"], "text": f"added {what}"})
    except Exception:
        pass
    labels = {"helper.sections": "changed what {t} can reach", "helper.health_members": "changed whose health {t} can reach",
              "helper.active": "switched {t}'s access", "helper.stop_all": "stopped all access for {t}",
              "invite.create": "made an invite link for {t}", "invite.revoke": "cancelled an invite link"}
    for a in audit_log.list_entries(200):
        if a["action"] in labels and a["at"] >= since:
            rows.append({"at": a["at"], "who": a["actor"]["name"] or "A parent", "text": labels[a["action"]].format(t=a["target"])})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows[:limit]


def revoke_invite(user_id: str) -> None:
    u = auth_service.get_user_by_id(user_id)
    if not u:
        raise ValueError("No such account")
    inv = u.get("helper_invite")
    if inv is None and not is_helper(u):
        raise ValueError("No invite to cancel")
    # keep a marker so a never-used account can still get a fresh link later
    users_store.update(user_id, {"helper_invite": {"hash": "", "revoked_at": datetime.now(timezone.utc).isoformat()}})


def find_by_invite(token: str) -> dict | None:
    if not token:
        return None
    h = _hash(token)
    for u in users_store.list_all():
        inv = u.get("helper_invite")
        if inv and inv.get("hash") and secrets.compare_digest(inv["hash"], h):
            return u if invite_live(inv) else None
    return None


def accept_invite(token: str, email: str, password: str, name: str | None = None) -> dict:
    """The person opens the link and sets their own name, email and password. Single use."""
    u = find_by_invite(token)
    if not u:
        raise ValueError("This invite link isn't valid any more.")
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters.")
    fields = {"email": email.strip().lower(), "hashed_password": auth_service.hash_password(password), "helper_invite": None}
    nm = (name or "").strip()
    if nm and nm != u["name"] and not u.get("invite_keeps_name"):
        if not auth_service._NAME_RE.match(nm):
            raise ValueError("Name must be 1–60 characters: letters, numbers, spaces, apostrophes, hyphens, underscores.")
        fields["name"] = nm
    try:
        users_store.update(u["id"], fields)
    except users_store.DuplicateUser as exc:
        raise ValueError("That name is already taken." if getattr(exc, "field", "") == "name" else "That email is already used.")
    return auth_service.get_user_by_id(u["id"])


def list_helpers() -> list[dict]:
    out = []
    for u in auth_service.all_users():
        if not is_helper(u):
            continue
        out.append({
            "id": u["id"], "name": u["name"], "email": u.get("email", ""),
            "sections": u.get("helper_sections") or [], "health_members": u.get("helper_health_members") or [],
            "active": not u.get("helper_off"),
            "invite_pending": invite_live(u.get("helper_invite")),
            "invite_expires_at": (invite_expires_at(u.get("helper_invite")).isoformat() if invite_live(u.get("helper_invite")) else None),
            "created_at": u.get("created_at"),
        })
    return out
