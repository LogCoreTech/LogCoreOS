"""Homes CRUD + tag generation. Deliberately kept fully inside this package
(nothing outside module_packages/homes/ needs a Home record directly) —
same "no real external consumer" reasoning module_packages/goals/backend/
service.py's own docstring uses. Pool (household/team) homes live under the
existing `_household` pseudo-user, exactly like pool goals/tasks —
no separate pool store, just this same service pointed at the pseudo-user's
name; pool resolution itself lives in router.py, mirroring Goals' own
service/router split exactly.

Every mutation goes through HOMES.update() (a locked read-change-write in
the database). A family home is a row with scope "family"; the old store
name "_household" still addresses those."""

import re
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from services import contacts_service, db, tags_service, trash_service
from services.store.homes import HOMES

_NAME_MAX_LEN = 100
_TEXT_MAX_LEN = 2000
_MONEY_MAX = (
    100_000_000  # sane upper bound, not a real-world limit — rejects fat-fingered/garbage input
)
_TAG_SLUG_LEN = 14

_RENT_FIELDS = {
    "landlord_name",
    "landlord_contact_id",
    "monthly_rent",
    "lease_start",
    "lease_end",
    "security_deposit",
}
_OWN_FIELDS = {
    "lender_name",
    "lender_contact_id",
    "monthly_payment",
    "purchase_date",
    "purchase_price",
    "property_tax_annual",
}
_MONEY_FIELDS = {
    "monthly_rent",
    "security_deposit",
    "monthly_payment",
    "purchase_price",
    "property_tax_annual",
}
_DATE_FIELDS = {"lease_start", "lease_end", "purchase_date"}
_CONTACT_ID_FIELDS = {"landlord_contact_id", "lender_contact_id"}


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (slug or "home")[:_TAG_SLUG_LEN]


def _generate_tag(name: str) -> str:
    """Frozen at creation — renaming a home never changes its tag, so
    nothing already tagged with it goes orphaned. Stays comfortably under
    tags_service._TAG_MAX_LEN (30): 14-char slug + '-' + 8 hex chars = 23."""
    return f"home:{_slugify(name)}-{uuid.uuid4().hex[:8]}"


def _dollars_to_cents(value, key: str) -> int:
    """Tolerant of how a human actually types money ("$1,617", "1,617.50",
    stray whitespace), since the forms and the AI pass typed text (a real gap
    found live 2026-09-18: a number input silently blocked the form on a comma).
    Rounds to whole cents."""
    cleaned = str(value).strip().replace(",", "").replace("$", "")
    try:
        amount = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{key} must be a number")
    if not amount.is_finite() or amount < 0 or amount > _MONEY_MAX:
        raise ValueError(f"{key} must be between 0 and {_MONEY_MAX}")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _variant_money(key: str, variant: dict) -> int | None:
    """A money field arrives as typed dollars under its plain name
    (`monthly_rent`, from the forms and the AI) or as whole cents under
    `<name>_cents`; the typed dollars win when both are sent (an edit form
    carries the stored cents along). Stored and returned as `<name>_cents`."""
    typed = variant.get(key)
    if typed not in (None, ""):
        return _dollars_to_cents(typed, key)
    return _cents_or_none(variant.get(f"{key}_cents"), f"{key}_cents")


def _validate_variant_fields(ownership_type: str, variant: dict, store_user: str) -> dict:
    """Validates and returns a clean variant dict for the given
    ownership_type. Raises ValueError (the router converts to 400) on any
    bad field — unknown keys are dropped silently (never persisted), not
    just ignored, since this is the one place a client-supplied dict gets
    written almost verbatim. Money is stored as `<field>_cents`."""
    allowed = _RENT_FIELDS if ownership_type == "rent" else _OWN_FIELDS
    variant = variant or {}
    clean: dict = {}
    for key in sorted(allowed & _MONEY_FIELDS):
        cents = _variant_money(key, variant)
        if cents is not None:
            clean[f"{key}_cents"] = cents
    for key, value in variant.items():
        if key not in allowed or key in _MONEY_FIELDS or value is None or value == "":
            continue
        if key in _DATE_FIELDS:
            try:
                clean[key] = date.fromisoformat(str(value)).isoformat()
            except ValueError:
                raise ValueError(f"{key} must be a valid date (YYYY-MM-DD)")
        elif key in _CONTACT_ID_FIELDS:
            contact_id = str(value)
            if contacts_service.get_contact(store_user, contact_id) is None:
                raise ValueError(f"{key} does not reference a contact you have access to")
            clean[key] = contact_id
        else:
            text = str(value).strip()[:_NAME_MAX_LEN]
            if text:
                clean[key] = text
    return clean


def money_to_cents(variant: dict) -> dict:
    """File-era homes kept money as float dollars under the plain names; the
    import turns them into `<field>_cents` (a value that can't be read is
    dropped rather than failing the whole import)."""
    out = {k: v for k, v in (variant or {}).items() if k not in _MONEY_FIELDS}
    for key in _MONEY_FIELDS:
        if key in (variant or {}) and f"{key}_cents" not in out:
            try:
                out[f"{key}_cents"] = _dollars_to_cents(variant[key], key)
            except ValueError:
                pass
    return out


def list_homes(store_user: str) -> list[dict]:
    return HOMES.items(store_user)


def get_home(store_user: str, home_id: str) -> dict | None:
    return next((h for h in list_homes(store_user) if h["id"] == home_id), None)


def find_home(viewer: str, home_id: str) -> tuple[str, dict] | None:
    """Locates a home the viewer can access — own store first, then the
    household pool store. Two-tier only (Homes has no
    peer-sharing concept, unlike Assets'/Finance's three-tier own->pool->
    sharers finders). Returns (store_user, home); pool
    homes are already open to every pool member with the homes module
    active (same policy list_homes()/get_home() already apply), so no
    additional per-viewer gating happens here.

    Used by the home_health dashboard block resolver, whose config only
    ever carries a bare home_id and no already-resolved pool flag — unlike
    router.py's _store_for(pool: bool, ...), which requires the caller to
    already know personal-vs-pool up front."""
    home = get_home(viewer, home_id)
    if home is not None:
        return viewer, home
    pool_user = "_household"
    pool_home = get_home(pool_user, home_id)
    if pool_home is not None:
        return pool_user, pool_home
    return None


def create_home(store_user: str, data: dict) -> dict:
    name = (data.get("name") or "").strip()[:_NAME_MAX_LEN]
    if not name:
        raise ValueError("name is required")

    ownership_type = data.get("ownership_type")
    if ownership_type not in ("rent", "own"):
        raise ValueError("ownership_type must be 'rent' or 'own'")

    variant = _validate_variant_fields(ownership_type, data.get(ownership_type) or {}, store_user)
    now = datetime.now(timezone.utc).isoformat()
    tag = _generate_tag(name)

    home = {
        "id": str(uuid.uuid4()),
        "name": name,
        "icon": (data.get("icon") or "🏘️")[:8],
        "tag": tag,
        "ownership_type": ownership_type,
        "address": (data.get("address") or "").strip()[:_TEXT_MAX_LEN],
        "notes": (data.get("notes") or "").strip()[:_TEXT_MAX_LEN],
        "rent": variant if ownership_type == "rent" else None,
        "own": variant if ownership_type == "own" else None,
        "archived": False,
        "created_by": data.get("created_by"),
        "created_at": now,
        "updated_at": now,
    }

    def _add(store: dict) -> dict:
        store.setdefault("homes", []).append(home)
        return store

    HOMES.update(store_user, _add)

    # Registered immediately (not lazily on first tagged item) so the tag is
    # selectable in every other module's tag picker right away — same call
    # Goals already makes on create.
    tags_service.register_tags(store_user, [tag])

    return home


def update_home(store_user: str, home_id: str, updates: dict) -> dict | None:
    """`tag` is never accepted here even if present in `updates` — it is
    server-generated once at creation and immutable. `ownership_type` MAY
    change (rent<->own), in which case the now-inactive variant is cleared
    to null rather than left stale."""
    found: dict | None = None

    def _update(store: dict) -> dict:
        nonlocal found
        for h in store.get("homes", []):
            if h["id"] != home_id:
                continue
            if "name" in updates:
                name = (updates["name"] or "").strip()[:_NAME_MAX_LEN]
                if not name:
                    raise ValueError("name cannot be empty")
                h["name"] = name
            if "icon" in updates:
                h["icon"] = (updates["icon"] or "🏘️")[:8]
            if "address" in updates:
                h["address"] = (updates["address"] or "").strip()[:_TEXT_MAX_LEN]
            if "notes" in updates:
                h["notes"] = (updates["notes"] or "").strip()[:_TEXT_MAX_LEN]

            ownership_type = updates.get("ownership_type", h["ownership_type"])
            if ownership_type not in ("rent", "own"):
                raise ValueError("ownership_type must be 'rent' or 'own'")
            variant_key = ownership_type
            if variant_key in updates or ownership_type != h["ownership_type"]:
                variant = _validate_variant_fields(
                    ownership_type, updates.get(variant_key) or h.get(variant_key) or {}, store_user
                )
                h["rent"] = variant if ownership_type == "rent" else None
                h["own"] = variant if ownership_type == "own" else None
            h["ownership_type"] = ownership_type

            h["updated_at"] = datetime.now(timezone.utc).isoformat()
            found = h
            break
        return store

    HOMES.update(store_user, _update)
    return found


def convert_to_pool(store_user: str, home_id: str, pool_user: str) -> dict | None:
    """One-way move of a home from `store_user`'s own store into
    `pool_user`'s pool store — same "move the record, don't regenerate
    anything" shape as assets_service.convert_to_pool(), simplified since
    homes are a flat single-file record with no subtree/attachments to
    carry along. `id` AND `tag` are both preserved: the tag is already
    embedded on whatever else has been tagged with it, so regenerating it
    here would orphan every one of those items."""
    home = get_home(store_user, home_id)
    if home is None:
        return None

    def _remove(store: dict) -> dict:
        store["homes"] = [h for h in store.get("homes", []) if h["id"] != home_id]
        return store

    def _add(store: dict) -> dict:
        store.setdefault("homes", []).append(
            {**home, "created_by": home.get("created_by") or store_user}
        )
        return store

    with db.transaction():
        HOMES.update(store_user, _remove)
        HOMES.update(pool_user, _add)

    # Already registered in store_user's own vocabulary at creation time —
    # register it into the pool's own vocabulary too, so every other pool
    # member's tag picker offers it immediately (same call create_home()
    # already makes for the original owner).
    tags_service.register_tags(pool_user, [home["tag"]])

    return home


def delete_home(store_user: str, home_id: str, deleted_by: str = "") -> bool:
    home = get_home(store_user, home_id)
    if home is None:
        return False

    trash_service.soft_delete(
        store_user=store_user,
        module="homes",
        record_type="home",
        original_id=home_id,
        payload=home,
        deleted_by=deleted_by,
        title=home["name"],
        subtitle="Homes",
    )

    def _remove(store: dict) -> dict:
        store["homes"] = [h for h in store.get("homes", []) if h["id"] != home_id]
        return store

    HOMES.update(store_user, _remove)
    return True


# ---------------------------------------------------------------------------
# Things in a home (appliances, systems) and projects (family rework, 2026-11-30)
#
# Both live inside the home's own record: `things` and `projects` lists.
# A project gets its own tag (like the home's), so expenses tagged with it in
# Finance add up to the project's cost.
# ---------------------------------------------------------------------------

THING_KINDS = ("appliance", "system", "electronics", "furniture", "vehicle", "other")
PROJECT_STATUSES = ("idea", "planned", "doing", "done")
_THING_TEXT = ("name", "room", "brand", "model", "serial", "notes")
_THING_DATES = ("purchased_on", "warranty_until")


def _date_or_none(value, field: str) -> str | None:
    value = (value or "").strip() if isinstance(value, str) else value
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be YYYY-MM-DD")


def _clean_thing(data: dict, existing: dict | None = None) -> dict:
    out = dict(existing or {})
    for key in _THING_TEXT:
        if key in data or existing is None:
            out[key] = (data.get(key) or "").strip()[: _TEXT_MAX_LEN if key == "notes" else 120]
    if not out.get("name"):
        raise ValueError("A thing needs a name")
    if "kind" in data or existing is None:
        kind = data.get("kind") or "appliance"
        if kind not in THING_KINDS:
            raise ValueError(f"kind must be one of: {', '.join(THING_KINDS)}")
        out["kind"] = kind
    for key in _THING_DATES:
        if key in data or existing is None:
            out[key] = _date_or_none(data.get(key), key)
    if "price_cents" in data or existing is None:
        out["price_cents"] = _cents_or_none(data.get("price_cents"), "price_cents")
    return out


def _cents_or_none(value, field: str) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a whole number of cents, 0 or more")
    if value > _MONEY_MAX * 100:
        raise ValueError(f"{field} is too large")
    return value


def _mutate_home(store_user: str, home_id: str, change) -> dict | None:
    """Locked change of one home's record; `change(home)` edits it in place
    and may return a value, which this returns (None when no such home)."""
    result: dict = {}

    def _apply(store: dict) -> dict:
        for home in store.get("homes", []):
            if home["id"] == home_id:
                result["value"] = change(home)
                home["updated_at"] = datetime.now(timezone.utc).isoformat()
                result["found"] = True
                break
        return store

    HOMES.update(store_user, _apply)
    if not result.get("found"):
        return None
    return result.get("value")


def add_thing(store_user: str, home_id: str, data: dict) -> dict | None:
    thing = {"id": str(uuid.uuid4()), **_clean_thing(data)}

    def change(home):
        home.setdefault("things", []).append(thing)
        return thing

    return _mutate_home(store_user, home_id, change)


def update_thing(store_user: str, home_id: str, thing_id: str, data: dict) -> dict | None:
    def change(home):
        for i, thing in enumerate(home.get("things") or []):
            if thing["id"] == thing_id:
                home["things"][i] = {**_clean_thing(data, thing), "id": thing_id}
                return home["things"][i]
        return None

    return _mutate_home(store_user, home_id, change)


def delete_thing(store_user: str, home_id: str, thing_id: str) -> bool:
    def change(home):
        before = len(home.get("things") or [])
        home["things"] = [t for t in home.get("things") or [] if t["id"] != thing_id]
        return len(home["things"]) != before

    return bool(_mutate_home(store_user, home_id, change))


def _clean_project(data: dict, existing: dict | None = None) -> dict:
    out = dict(existing or {})
    if "name" in data or existing is None:
        out["name"] = (data.get("name") or "").strip()[:_NAME_MAX_LEN]
    if not out.get("name"):
        raise ValueError("A project needs a name")
    if "status" in data or existing is None:
        status = data.get("status") or "idea"
        if status not in PROJECT_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(PROJECT_STATUSES)}")
        out["status"] = status
    if "notes" in data or existing is None:
        out["notes"] = (data.get("notes") or "").strip()[:_TEXT_MAX_LEN]
    if "budget_cents" in data or existing is None:
        out["budget_cents"] = _cents_or_none(data.get("budget_cents"), "budget_cents")
    for key in ("started_on", "finished_on"):
        if key in data or existing is None:
            out[key] = _date_or_none(data.get(key), key)
    return out


def add_project(store_user: str, home_id: str, data: dict) -> dict | None:
    project = {
        "id": str(uuid.uuid4()),
        **_clean_project(data),
        "tag": _generate_tag(data.get("name") or "project"),
    }

    def change(home):
        home.setdefault("projects", []).append(project)
        return project

    created = _mutate_home(store_user, home_id, change)
    if created:
        tags_service.register_tags(store_user, [created["tag"]])
    return created


def update_project(store_user: str, home_id: str, project_id: str, data: dict) -> dict | None:
    def change(home):
        for i, project in enumerate(home.get("projects") or []):
            if project["id"] == project_id:
                home["projects"][i] = {
                    **_clean_project(data, project),
                    "id": project_id,
                    "tag": project["tag"],
                }
                return home["projects"][i]
        return None

    return _mutate_home(store_user, home_id, change)


def delete_project(store_user: str, home_id: str, project_id: str) -> bool:
    def change(home):
        before = len(home.get("projects") or [])
        home["projects"] = [p for p in home.get("projects") or [] if p["id"] != project_id]
        return len(home["projects"]) != before

    return bool(_mutate_home(store_user, home_id, change))


def project_costs(user: dict, home: dict) -> dict[str, int]:
    """Spent so far per project: the expenses tagged with the project's tag in
    the books this person can see (cents, a positive number)."""
    from services import finance_service

    tags = {p["tag"]: p["id"] for p in home.get("projects") or []}
    if not tags:
        return {}
    spent = {pid: 0 for pid in tags.values()}
    for book in finance_service.list_visible_books(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
    ):
        store = finance_service.store_for_annotated(book, user["name"])
        items, _total = finance_service.list_transactions(store, book["id"], limit=100_000)
        for tx in items:
            if (tx.get("amount_cents") or 0) >= 0:
                continue
            for tag in tx.get("tags") or []:
                if tag in tags:
                    spent[tags[tag]] += -tx["amount_cents"]
    return spent
