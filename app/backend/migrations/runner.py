"""
Schema migration runner for the LogCore Brain file store.

Migrations are plain functions registered in MIGRATIONS below.
Each runs exactly once; completion is tracked in brain/_system/migrations.json.
"""

import fcntl
import logging
from pathlib import Path
from typing import Callable

from migrations import legacy
from services.file_service import brain_path, read_json, write_json

logger = logging.getLogger("logcore.migrations")

MigrationFn = Callable[[Path], None]

# ── Migration definitions ──────────────────────────────────────────────────────


def m001_task_type_field(brain: Path) -> None:
    """Ensure every active task has a `type` field (default: 'todo')."""
    users_dir = brain / "USERS"
    if not users_dir.exists():
        return
    for user_dir in users_dir.iterdir():
        if not user_dir.is_dir():
            continue
        tasks_file = user_dir / "Tasks" / "tasks.json"
        if not tasks_file.exists():
            continue
        data = read_json(tasks_file, default={"tasks": []})
        changed = False
        for task in data.get("tasks", []):
            if "type" not in task:
                task["type"] = "todo"
                changed = True
        if changed:
            write_json(tasks_file, data)


def m002_task_notes_field(brain: Path) -> None:
    """Ensure every task has a `notes` field (default: None)."""
    users_dir = brain / "USERS"
    if not users_dir.exists():
        return
    for user_dir in users_dir.iterdir():
        if not user_dir.is_dir():
            continue
        for fname in ("tasks.json", "tasks_history.json"):
            tasks_file = user_dir / "Tasks" / fname
            if not tasks_file.exists():
                continue
            data = read_json(tasks_file, default={"tasks": []})
            changed = False
            for task in data.get("tasks", []):
                if "notes" not in task:
                    task["notes"] = None
                    changed = True
            if changed:
                write_json(tasks_file, data)


def m003_user_disabled_modules(brain: Path) -> None:
    """Ensure every user record has a `disabled_modules` list."""
    auth_file = brain / "_system" / "auth.json"
    if not auth_file.exists():
        return
    data = read_json(auth_file, default={"users": []})
    changed = False
    for user in data.get("users", []):
        if "disabled_modules" not in user:
            user["disabled_modules"] = []
            changed = True
    if changed:
        write_json(auth_file, data)


def m004_task_due_time_field(brain: Path) -> None:
    """Ensure every task has a `due_time` field (default: None)."""
    users_dir = brain / "USERS"
    if not users_dir.exists():
        return
    for user_dir in users_dir.iterdir():
        if not user_dir.is_dir():
            continue
        for fname in ("tasks.json", "tasks_history.json"):
            tasks_file = user_dir / "Tasks" / fname
            if not tasks_file.exists():
                continue
            data = read_json(tasks_file, default={"tasks": []})
            changed = False
            for task in data.get("tasks", []):
                if "due_time" not in task:
                    task["due_time"] = None
                    changed = True
            if changed:
                write_json(tasks_file, data)


def m005_asset_template_ids(brain: Path) -> None:
    """Backfill a stable `id` (+ owner/shared_with/restrict_roles) on existing global
    asset templates so they can be referenced by id alongside per-user templates."""
    import uuid

    tpl_file = brain / "_system" / "asset_templates.json"
    if not tpl_file.exists():
        return
    data = read_json(tpl_file, default={"templates": []})
    changed = False
    for t in data.get("templates", []):
        if not t.get("id"):
            t["id"] = str(uuid.uuid4())
            changed = True
        for key, default in (("owner", "_global"), ("shared_with", []), ("restrict_roles", [])):
            if key not in t:
                t[key] = default if not isinstance(default, list) else list(default)
                changed = True
    if changed:
        write_json(tpl_file, data)


def m006_seed_folder_template(brain: Path) -> None:
    """Seed a default global 'Folder' asset template (name + notes only, no
    custom fields) so users can organize assets without building a template
    first. Seeded once — an admin who deletes it won't see it come back."""
    import uuid
    from datetime import datetime, timezone

    tpl_file = brain / "_system" / "asset_templates.json"
    data = read_json(tpl_file, default={"templates": []})
    templates = data.setdefault("templates", [])
    if any(t.get("key") == "folder" for t in templates):
        return
    templates.append(
        {
            "id": str(uuid.uuid4()),
            "key": "folder",
            "label": "Folder",
            "icon": "📁",
            "fields": [],
            "owner": "_global",
            "shared_with": [],
            "restrict_roles": [],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    write_json(tpl_file, data)


def m007_finance_guest_disabled(brain: Path) -> None:
    """Disable the new finance module for the built-in guest role on existing
    installs. Money data is the most sensitive in the app — guests must be
    granted access explicitly. Runs once; an admin re-enabling it sticks."""
    features_file = brain / "_system" / "features.json"
    if not features_file.exists():
        return  # fresh install — init_features() seeds guest with finance off
    data = read_json(features_file, default={})
    roles = data.get("roles") or {}
    guest = roles.get("guest")
    if guest is None or "finance" in guest:
        return
    guest["finance"] = False
    write_json(features_file, data)


def m009_migrate_profiles_to_self_contacts(brain: Path) -> None:
    """Merge each real user's Profile (profile.json) into a new self-contact —
    a Contact record marked self_of=<user>, the single source of truth going
    forward. Idempotent per-user (skips if a self-contact already exists) and
    never touches/deletes the old profile.json/Profile.md files. One user's
    failure never blocks the rest."""
    from services import contacts_service
    from services.file_service import read_json, user_path

    users_dir = brain / "USERS"
    if not users_dir.exists():
        return

    field_map = {
        "pronouns": "pronouns",
        "city": "city",
        "state": "state",
        "country": "country",
        "occupation": "occupation",
        "marital_status": "marital_status",
        "pets": "pets",
        "life_mission": "life_mission",
        "core_values": "core_values",
        "key_constraints": "key_constraints",
        "wake_weekday": "wake_weekday",
        "wake_weekend": "wake_weekend",
        "bedtime": "bedtime",
        "blood_type": "blood_type",
        "conditions": "conditions",
        "medications": "medications",
        "diet": "diet",
        "exercise": "exercise",
        "income_range": "income_range",
        "budget_style": "budget_style",
        "communication_style": "communication_style",
        "tone": "tone",
        "response_language": "response_language",
        "topics_to_emphasize": "topics_to_emphasize",
        "topics_to_avoid": "topics_to_avoid",
        "notes": "notes",
    }
    # Not migrated: old free-text `height`/`weight`/`work_hours` — the new
    # schema needs structured numbers/times (height_cm, work_start/end) and
    # there's no reliable way to parse "5'11", 175 lbs" or "8 AM - 5 PM" into
    # that shape. No real installs have used the merged Profile yet (shipped
    # this same day), so this is an acceptable one-time loss, not a
    # regression against real user data.

    migrated = 0
    for user_dir in users_dir.iterdir():
        if not user_dir.is_dir() or user_dir.name.startswith("_"):
            continue
        name = user_dir.name
        try:
            if legacy.get_self_contact(brain, name) is not None:
                continue  # already migrated (or lazily created) — never overwrite

            personal = read_json(user_path(name) / "profile.json", default={})

            updates: dict = {}
            for src_key, dst_key in field_map.items():
                if personal.get(src_key):
                    updates[dst_key] = personal[src_key]
            if personal.get("dob") and not updates.get("birthday"):
                updates["birthday"] = personal["dob"]
            if personal.get("phone"):
                updates["phones"] = [str(personal["phone"])]

            # Old flat employer/industry/education/years_experience/skills
            # become a single "current" career_history entry, if any are set.
            career_fields = {
                k: personal[k]
                for k in ("employer", "industry", "education", "years_experience", "skills")
                if personal.get(k)
            }
            if career_fields:
                education = career_fields.get("education", "")
                if education not in contacts_service.EDUCATION_LEVELS:
                    education = ""  # legacy free text didn't match the new fixed list
                updates["career_history"] = [
                    {
                        "title": personal.get("occupation") or "",
                        "industry": career_fields.get("industry", ""),
                        "education": education,
                        "years_experience": career_fields.get("years_experience", ""),
                        "skills": career_fields.get("skills", ""),
                        "archived": False,
                    }
                ]

            if personal.get("priority_order"):
                updates["priority_order"] = personal["priority_order"]

            occupation = updates.pop("occupation", None)
            legacy.create_self_contact(brain, name, occupation=occupation, updates=updates)
            migrated += 1
        except Exception:
            logger.exception("m009: failed to migrate profile for user %r — skipping", name)

    if migrated:
        logger.info("m009: migrated %d user profile(s) into self-contacts", migrated)


def m010_seed_home_dashboards(brain: Path) -> None:
    """Seed one 'Home' dashboard per existing user, replicating today's fixed
    Dashboard.jsx widgets as blocks, and set it as that user's
    default_dashboard_id. Idempotent per user (skips if they already have any
    dashboard); one user's failure never blocks the rest. (Originally seeded
    one per workspace; the Business workspace was removed 2026-11-15, so
    only the personal Home dashboard is ever created now.)"""
    import uuid

    from services import auth_service
    from services.file_service import brain_path as _brain_path

    # Route dashboards_service's file I/O through the SAME brain root the
    # migration runner was invoked with (matters for tests using a temp brain).
    if brain != _brain_path():
        return

    users_dir = brain / "USERS"
    if not users_dir.exists():
        return

    def _lg(x, y, w, h):
        return {"x": x, "y": y, "w": w, "h": h}

    def _sm(y):
        return {"x": 0, "y": y, "w": 2, "h": 3}

    seeded = 0
    for user in legacy.list_users(brain):
        name = user["name"]
        record = legacy.get_user_by_name(brain, name) or {}
        try:
            if legacy.list_dashboards(brain, name):
                continue  # already has one — never overwrite

            blocks = [
                {
                    "id": str(uuid.uuid4()),
                    "type": "top3_tasks",
                    "config": {"scope": "viewer"},
                    "layout": {"lg": _lg(0, 0, 4, 3), "sm": _sm(0)},
                },
                {
                    "id": str(uuid.uuid4()),
                    "type": "due_today",
                    "config": {"scope": "viewer"},
                    "layout": {"lg": _lg(4, 0, 4, 3), "sm": _sm(3)},
                },
                {
                    "id": str(uuid.uuid4()),
                    "type": "streaks",
                    "config": {"scope": "viewer"},
                    "layout": {"lg": _lg(8, 0, 4, 3), "sm": _sm(6)},
                },
                {
                    "id": str(uuid.uuid4()),
                    "type": "home_assistant_favourites",
                    "config": {"scope": "viewer"},
                    "layout": {"lg": _lg(0, 3, 6, 3), "sm": _sm(9)},
                },
                {
                    "id": str(uuid.uuid4()),
                    "type": "my_assets_summary",
                    "config": {"scope": "viewer"},
                    "layout": {"lg": _lg(6, 3, 6, 3), "sm": _sm(12)},
                },
            ]
            dashboard = legacy.create_dashboard(brain, name, name, "Home", "🏠", blocks)
            if not auth_service.personal_value(record.get("default_dashboard_id")):
                legacy.update_user(brain, user["id"], {"default_dashboard_id": dashboard["id"]})
            seeded += 1
        except Exception:
            logger.exception("m010: failed to seed Home dashboard for %r — skipping", name)

    if seeded:
        logger.info("m010: seeded %d Home dashboard(s)", seeded)


def m008_contacts_guest_disabled(brain: Path) -> None:
    """Disable the new Contacts (CRM) module for the built-in guest role on
    existing installs — contacts hold PII, so guests must be granted access
    explicitly. Runs once; an admin re-enabling it sticks."""
    features_file = brain / "_system" / "features.json"
    if not features_file.exists():
        return  # fresh install — init_features() seeds guest with contacts off
    data = read_json(features_file, default={})
    roles = data.get("roles") or {}
    guest = roles.get("guest")
    if guest is None or "contacts" in guest:
        return
    guest["contacts"] = False
    write_json(features_file, data)


# Ordered list — append new migrations here; never reorder or remove
def m011_rescale_dashboard_grid_units(brain: Path) -> None:
    """Dashboard grid moved from 12 cols/80px rows to 36 cols/24px rows (finer
    positioning/resizing). Every already-saved block layout predates this and
    is expressed in the OLD units — reinterpreted against the new grid they'd
    render as tiny slivers clustered in the top-left corner. Multiply every
    saved block's layout.lg/layout.sm x/y/w/h by 3 (the scale factor) so
    existing dashboards keep their visual position/size. Covers every user
    store AND the household pool via _all_stores() — m010's
    narrower per-user loop would miss pool dashboards entirely."""
    from services.file_service import brain_path as _brain_path

    if brain != _brain_path():
        return

    SCALE = 3

    def _scale(v: dict) -> dict:
        return {k: (v[k] * SCALE if k in ("x", "y", "w", "h") else v[k]) for k in v}

    rescaled = 0
    for store_user in legacy.all_stores(brain):
        try:
            dashboards = legacy.list_dashboards(brain, store_user)
            for d in dashboards:
                new_blocks = []
                changed = False
                for b in d.get("blocks", []):
                    layout = b.get("layout") or {}
                    new_layout = dict(layout)
                    if "lg" in layout:
                        new_layout["lg"] = _scale(layout["lg"])
                        changed = True
                    if "sm" in layout:
                        new_layout["sm"] = _scale(layout["sm"])
                        changed = True
                    new_blocks.append({**b, "layout": new_layout})
                if changed:
                    legacy.set_dashboard_blocks(brain, store_user, d["id"], new_blocks)
                    rescaled += 1
        except Exception:
            logger.exception("m011: failed to rescale dashboards for %r — skipping", store_user)

    if rescaled:
        logger.info("m011: rescaled %d dashboard(s) to the new grid units", rescaled)


def m012_rescale_dashboard_mobile_grid_units(brain: Path) -> None:
    """Mobile dashboard grid moved from 2 cols (never actually read — layout.sm
    was always ignored at render time, ever since Custom Dashboards shipped;
    the frontend hardcoded an auto-stack instead) to 12 cols (real mobile
    drag/resize, layout.sm now genuinely read/written).

    Deliberately NOT a multiply like m011 — every stored sm.x/w's provenance
    is ambiguous by the time this runs: some predate m011 (x:0, w:2), some
    were blindly ×3'd BY m011 itself (x:0, w:6, since m011 rescaled whatever
    layout.sm dict it found without knowing it was dead data), and any block
    added through the UI between m011 shipping and this migration shipping
    used addBlock()'s then-current hardcoded w:2 default again. All three
    are pre-real-mobile-editing artifacts with the same one true meaning —
    "full width, stacked" was the ONLY value the UI ever showed, since mobile
    was never actually interactive — so normalizing x/w to a fixed full-width
    value is correct regardless of which artifact a given block has, and
    sidesteps needing to know which. y/h are untouched: rowHeight didn't
    change again here, so m011's earlier ×3 on those is still correct.

    Bonus property this approach has that m011's multiply doesn't: setting a
    fixed value is idempotent. Running this twice is harmless.
    """
    from services.file_service import brain_path as _brain_path

    if brain != _brain_path():
        return

    MOBILE_COLS = 12

    rescaled = 0
    for store_user in legacy.all_stores(brain):
        try:
            dashboards = legacy.list_dashboards(brain, store_user)
            for d in dashboards:
                new_blocks = []
                changed = False
                for b in d.get("blocks", []):
                    layout = b.get("layout") or {}
                    sm = layout.get("sm")
                    if sm and (sm.get("x") != 0 or sm.get("w") != MOBILE_COLS):
                        new_layout = dict(layout)
                        new_layout["sm"] = {**sm, "x": 0, "w": MOBILE_COLS}
                        new_blocks.append({**b, "layout": new_layout})
                        changed = True
                    else:
                        new_blocks.append(b)
                if changed:
                    legacy.set_dashboard_blocks(brain, store_user, d["id"], new_blocks)
                    rescaled += 1
        except Exception:
            logger.exception("m012: failed to rescale mobile layout for %r — skipping", store_user)

    if rescaled:
        logger.info("m012: normalized mobile grid units for %d dashboard(s)", rescaled)


def m013_move_self_contacts_to_household_pool(brain: Path) -> None:
    """Self-contacts move from each user's own personal store into the shared
    _household pool (2026-08-17) — "always on household" and "survives
    account deletion" both become free once storage itself lives there, and
    every user's contact becomes reachable from the pool.
    Idempotent per-user
    (skipped if already found via the now-household-scanning
    get_self_contact()); relocates the contact record, its own interactions/
    deals entries, and its photo file. Hand-rolled, NOT transfer_ownership()
    — that explicitly rejects self_of contacts, since a self-contact's
    identity/lock invariants don't match an ordinary ownership transfer.
    Mirrors transfer_ownership()'s own share-field conversion (shared_with ->
    contributors) since the destination is a pool. One user's failure never
    blocks the rest."""
    from services import contacts_service
    from services.file_service import brain_path as _brain_path
    from services.file_service import (
        contact_interactions_path,
        contact_photo_path,
        contacts_path,
        user_path,
    )

    def contact_deals_path(user_name: str):
        # The deals pipeline was removed 2026-11-15; this inlines the old path
        # helper so an old instance's leftover deals.json still travels with its
        # self-contact when this (long-ago) migration runs on it.
        return user_path(user_name) / "Contacts" / "deals.json"

    if brain != _brain_path():
        return

    users_dir = brain / "USERS"
    if not users_dir.exists():
        return

    moved = 0
    for user_dir in users_dir.iterdir():
        if not user_dir.is_dir() or user_dir.name.startswith("_"):
            continue
        name = user_dir.name
        try:
            if legacy.get_self_contact(brain, name) is not None:
                continue  # already in the household pool — nothing to do

            own_path = contacts_path(name)
            own_data = read_json(own_path, default={"contacts": []})
            own_list = own_data.get("contacts", [])
            idx = next((i for i, c in enumerate(own_list) if c.get("self_of") == name), None)
            if idx is None:
                continue  # never completed setup / never had one — nothing to migrate

            contact = own_list.pop(idx)
            converted_contributors = list(contact.get("contributors") or [])
            for share in contact.get("shared_with") or []:
                converted_contributors.append(
                    {"target": share["target"], "access": share.get("access", "read")}
                )
            contact["contributors"] = converted_contributors
            contact["shared_with"] = []
            write_json(own_path, {"contacts": own_list})

            household_path = contacts_path(contacts_service.POOL_HOUSEHOLD)
            household_data = read_json(household_path, default={"contacts": []})
            household_list = household_data.get("contacts", [])
            household_list.append(contact)
            write_json(household_path, {"contacts": household_list})

            for path_fn, key in (
                (contact_interactions_path, "interactions"),
                (contact_deals_path, "deals"),
            ):
                src_path = path_fn(name)
                src_data = read_json(src_path, default={key: []})
                src_items = src_data.get(key, [])
                moving = [x for x in src_items if x.get("contact_id") == contact["id"]]
                if not moving:
                    continue
                remaining = [x for x in src_items if x.get("contact_id") != contact["id"]]
                write_json(src_path, {key: remaining})
                dest_path = path_fn(contacts_service.POOL_HOUSEHOLD)
                dest_data = read_json(dest_path, default={key: []})
                write_json(dest_path, {key: dest_data.get(key, []) + moving})

            ext = contact.get("photo_ext")
            if ext:
                src_photo = contact_photo_path(name, contact["id"], ext)
                if src_photo.exists():
                    dest_photo = contact_photo_path(
                        contacts_service.POOL_HOUSEHOLD, contact["id"], ext
                    )
                    dest_photo.parent.mkdir(parents=True, exist_ok=True)
                    src_photo.replace(dest_photo)

            moved += 1
        except Exception:
            logger.exception(
                "m013: failed to move self-contact to household pool for %r — skipping", name
            )

    if moved:
        logger.info("m013: moved %d self-contact(s) into the household pool", moved)


def m014_core_values_to_list(brain: Path) -> None:
    """`core_values` changed from a comma-separated string to a list of pill
    entries (2026-08-17) — split any existing string value the same way
    contacts_service._validate_core_values() now would, across every contact
    store: every real user's own personal + business stores, and both pool
    stores (_household/_team, self-contacts included since m013 moved them
    there). Already-list values (nothing to do, including a from-scratch
    install with no legacy data) and non-string/falsy values are left alone.
    One store's failure never blocks the rest."""
    from services import contacts_service
    from services.file_service import brain_path as _brain_path
    from services.file_service import contacts_path

    if brain != _brain_path():
        return

    def _convert(owner: str) -> int:
        path = contacts_path(owner)
        data = read_json(path, default=None)
        if data is None:
            return 0
        contacts = data.get("contacts", [])
        changed = False
        for c in contacts:
            v = c.get("core_values")
            if isinstance(v, str):
                deduped: list[str] = []
                for s in v.split(","):
                    s = s.strip()
                    if s and s not in deduped:
                        deduped.append(s)
                c["core_values"] = deduped
                changed = True
        if changed:
            write_json(path, {"contacts": contacts})
        return 1 if changed else 0

    users_dir = brain / "USERS"
    stores = [contacts_service.POOL_HOUSEHOLD]
    if users_dir.exists():
        for user_dir in users_dir.iterdir():
            if not user_dir.is_dir() or user_dir.name.startswith("_"):
                continue
            stores.append(user_dir.name)

    converted = 0
    for owner in stores:
        try:
            converted += _convert(owner)
        except Exception:
            logger.exception("m014: failed to convert core_values for %r — skipping", owner)

    if converted:
        logger.info("m014: converted core_values to a list in %d contact store(s)", converted)


def m015_remove_ntfy_fields(brain: Path) -> None:
    """Strip the ntfy-era fields off every user record (ntfy removed entirely,
    2026-09-06 — see docs/MEMORY.md). `notification_channel`/`channel_rotated_at`/
    `channel_reminder_at` were the ntfy channel ID and its rotation-reminder
    bookkeeping; nothing reads them anymore, so an upgrading instance's
    auth.json shouldn't keep carrying them forward as dead weight."""
    auth_file = brain / "_system" / "auth.json"
    if not auth_file.exists():
        return
    data = read_json(auth_file, default={"users": []})
    changed = False
    for user in data.get("users", []):
        for field in ("notification_channel", "channel_rotated_at", "channel_reminder_at"):
            if user.pop(field, None) is not None:
                changed = True
    if changed:
        write_json(auth_file, data)


# ── Family-only conversion (2026-11-15, docs/FAMILY-CONVERSION-PLAN.md) ─────────
# m034-m036 tidy what the removed Business workspace / Team pool left in the
# instance-wide files. NONE of them reads, writes or deletes anything under
# USERS/{name}/Business/ or USERS/_team/ — those stay on disk, untouched
# (tests/test_family_only_migrations.py hashes them before and after).

_REMOVED_MODULE_IDS = {"team", "field_ops", "automations_business"}
_REMOVED_BLOCK_TYPES = {"team_tasks", "team_goals", "linked_deals"}


def m034_family_only_settings(brain: Path) -> None:
    """Flatten the per-workspace settings left in auth.json/features.json and
    drop what no longer exists: the `enabled_workspaces`/`allow_open_registration`
    instance settings, each user's `workspaces` list, per-workspace
    `disabled_modules`/`shortcuts`/`default_dashboard_id` dicts (only the
    personal half survives), the `team` pool-edit grant, the features.json
    `profile` choice, and the removed Team module's ids in role maps,
    users' disabled_modules and the Mod Store install list."""
    auth_file = brain / "_system" / "auth.json"
    if auth_file.exists():
        data = read_json(auth_file, default={"users": []})
        changed = False
        settings = data.get("settings")
        if isinstance(settings, dict):
            for key in ("enabled_workspaces", "allow_open_registration"):
                if key in settings:
                    del settings[key]
                    changed = True
        for user in data.get("users", []):
            if "workspaces" in user:
                del user["workspaces"]
                changed = True
            dm = user.get("disabled_modules")
            if isinstance(dm, dict):
                dm = list(dm.get("personal") or [])
                changed = True
            if isinstance(dm, list):
                kept = [m for m in dm if m not in _REMOVED_MODULE_IDS]
                if kept != user.get("disabled_modules"):
                    user["disabled_modules"] = kept
                    changed = True
            for key in ("shortcuts", "default_dashboard_id"):
                if isinstance(user.get(key), dict):
                    flat = user[key].get("personal")
                    if flat is not None:
                        user[key] = flat
                    else:
                        del user[key]
                    changed = True
            pool_edit = user.get("pool_edit")
            if isinstance(pool_edit, list) and "team" in pool_edit:
                user["pool_edit"] = [p for p in pool_edit if p != "team"]
                changed = True
        if changed:
            write_json(auth_file, data)

    features_file = brain / "_system" / "features.json"
    if features_file.exists():
        data = read_json(features_file, default={})
        changed = data.pop("profile", None) is not None
        for role_map in (data.get("roles") or {}).values():
            if isinstance(role_map, dict):
                for module_id in _REMOVED_MODULE_IDS & set(role_map):
                    del role_map[module_id]
                    changed = True
        if changed:
            write_json(features_file, data)

    if brain == brain_path():

        for module_id in ("team", "field_ops"):
            if legacy.is_installed(brain, module_id):
                legacy.mark_uninstalled(brain, module_id, by="family-only conversion")


def m035_family_only_cleanup(brain: Path) -> None:
    """Remove the saved references to features that no longer exist, so
    nothing breaks on the first save afterwards:
    - dashboards (every real user + the household pool) and dashboard
      templates lose their team_tasks/team_goals/linked_deals blocks — an
      unknown block type makes a dashboard unsaveable;
    - integration (lead-intake) API keys are revoked, and MCP keys are
      rewritten to the single grant set (a key whose grants were
      Business-only is revoked);
    - bank-account mappings that fed a Business/Team book are switched off;
    - paused AI turns from the Business workspace are dropped."""
    if brain != brain_path():
        return
    from services.file_service import (
        dashboard_templates_path,
        dashboards_path,
        global_dashboard_templates_path,
        simplefin_path,
        user_path,
    )

    names = [u["name"] for u in legacy.list_users(brain)]

    def _strip(blocks):
        return [b for b in blocks or [] if b.get("type") not in _REMOVED_BLOCK_TYPES]

    for store in names + ["_household"]:
        try:
            path = dashboards_path(store)
            data = read_json(path, default=None)
            if data:
                changed = False
                for d in data.get("dashboards", []):
                    kept = _strip(d.get("blocks"))
                    if len(kept) != len(d.get("blocks") or []):
                        d["blocks"] = kept
                        changed = True
                if changed:
                    write_json(path, data)
        except Exception:
            logger.exception("m035: failed to clean dashboards for %r — skipping", store)
    for path in [dashboard_templates_path(n) for n in names] + [global_dashboard_templates_path()]:
        try:
            data = read_json(path, default=None)
            if data:
                changed = False
                for t in data.get("templates", []):
                    kept = _strip(t.get("blocks"))
                    if len(kept) != len(t.get("blocks") or []):
                        t["blocks"] = kept
                        changed = True
                if changed:
                    write_json(path, data)
        except Exception:
            logger.exception("m035: failed to clean dashboard templates at %s — skipping", path)

    keys_file = brain / "_system" / "api_keys.json"
    if keys_file.exists():
        from datetime import datetime, timezone

        from services import api_key_service

        data = read_json(keys_file, default={"keys": [], "requests": []})
        now = datetime.now(timezone.utc).isoformat()
        changed = False
        for key in data.get("keys", []):
            if key.get("revoked_at"):
                continue
            if key.get("kind") != "mcp":  # integration (lead-intake) keys
                key["revoked_at"] = now
                changed = True
                continue
            grants = api_key_service.grants_of(key)
            if not grants:
                key["revoked_at"] = now
            if key.get("grants") != (grants or None) or any(
                old_field in key for old_field in ("workspace", "access", "tool_overrides")
            ):
                key["grants"] = grants
                for old_field in ("workspace", "access", "tool_overrides"):
                    key.pop(old_field, None)
            proposed = key.get("proposed_grants")
            if proposed is not None:
                flat = api_key_service.grants_of({"grants": proposed})
                key["proposed_grants"] = flat or None
            changed = True
        if changed:
            write_json(keys_file, data)

    for name in names:
        try:
            path = simplefin_path(name)
            data = read_json(path, default=None)
            if data and data.get("account_map"):
                changed = False
                for entry in data["account_map"]:
                    target = entry.get("target") or {}
                    if (
                        target.get("workspace", "personal") != "personal"
                        or target.get("store") == "team"
                    ) and entry.get("enabled", True):
                        entry["enabled"] = False
                        changed = True
                if changed:
                    write_json(path, data)
            turns_path = user_path(name) / "agent" / "pending_turns.json"
            turns = read_json(turns_path, default=None)
            if turns and turns.get("pending"):
                kept = [t for t in turns["pending"] if t.get("workspace", "personal") == "personal"]
                if len(kept) != len(turns["pending"]):
                    turns["pending"] = kept
                    write_json(turns_path, turns)
        except Exception:
            logger.exception("m035: failed to clean bank mapping/pending turns for %r", name)


def m036_family_only_notice(brain: Path) -> None:
    """One-time heads-up, with no data touched: anyone whose old Business/
    folder holds real data (and admins, if the old shared _team pool does) is
    told that data is no longer shown and how to download a copy
    (Settings → Account)."""
    if brain != brain_path():
        return
    from services.legacy_data import has_real_data

    users_dir = brain / "USERS"
    if not users_dir.exists():
        return
    users = legacy.list_users(brain)
    for user in users:
        try:
            if has_real_data(users_dir / user["name"] / "Business"):
                legacy.add_notification(
                    brain,
                    user["name"],
                    "Your old Business data is no longer shown",
                    "LogCore is now a home and family app. Your old Business workspace data is "
                    "still stored safely, but it isn't shown any more. Download a copy from "
                    "Settings → Account → Export.",
                    source="system",
                )
        except Exception:
            logger.exception("m036: failed to notify %r", user.get("name"))
    if has_real_data(users_dir / "_team"):
        for user in users:
            if user.get("role") != "admin":
                continue
            try:
                legacy.add_notification(
                    brain,
                    user["name"],
                    "The old shared Team data is no longer shown",
                    "LogCore is now a home and family app. The old shared Team data is still "
                    "stored safely, but it isn't shown any more. Download a copy from "
                    "Settings → Account → Export old Team data.",
                    source="system",
                )
            except Exception:
                logger.exception("m036: failed to notify admin %r", user.get("name"))


# ── Family rework (2026-11-29, docs/FAMILY-REWORK-PLAN.md) ─────────────────────
# Each removal step tidies what the removed module left in instance-wide files.
# None of them deletes a user's own data folder: old Automations/ etc. stay on
# disk, hidden from the Brain browser and the AI by the permanent skip lists.


def _retire_modules(
    brain: Path,
    module_ids: set[str],
    block_types: set[str],
    tool_names: set[str] | None = None,
    label: str = "family rework",
) -> None:
    """Drop every saved reference to removed modules, so nothing breaks on the
    first save afterwards: users' disabled_modules/shortcuts, role maps, the
    Mod Store install list, dashboards + dashboard templates (the modules' own
    block types and any nav_button pointing at them — an unknown block type
    makes a dashboard unsaveable), and MCP key grants (editing a key that
    names an unknown group or tool errors)."""
    tool_names = tool_names or set()

    auth_file = brain / "_system" / "auth.json"
    names: list[str] = []
    if auth_file.exists():
        data = read_json(auth_file, default={"users": []})
        changed = False
        for user in data.get("users", []):
            if user.get("name"):
                names.append(user["name"])
            for key in ("disabled_modules", "shortcuts"):
                value = user.get(key)
                if isinstance(value, list):
                    kept = [m for m in value if m not in module_ids]
                    if kept != value:
                        user[key] = kept
                        changed = True
        if changed:
            write_json(auth_file, data)

    features_file = brain / "_system" / "features.json"
    if features_file.exists():
        data = read_json(features_file, default={})
        changed = False
        for role_map in (data.get("roles") or {}).values():
            if isinstance(role_map, dict):
                for module_id in module_ids & set(role_map):
                    del role_map[module_id]
                    changed = True
        if changed:
            write_json(features_file, data)

    def _strip(blocks):
        return [
            b
            for b in blocks or []
            if b.get("type") not in block_types
            and not (
                b.get("type") == "nav_button"
                and (b.get("config") or {}).get("module") in module_ids
            )
        ]

    def _clean(path: Path, list_key: str) -> None:
        try:
            data = read_json(path, default=None)
            if not data:
                return
            changed = False
            for item in data.get(list_key, []):
                kept = _strip(item.get("blocks"))
                if len(kept) != len(item.get("blocks") or []):
                    item["blocks"] = kept
                    changed = True
            if changed:
                write_json(path, data)
        except Exception:
            logger.exception("%s: failed to clean %s — skipping", label, path)

    users_dir = brain / "USERS"
    for store in names + ["_household"]:
        _clean(users_dir / store / "Dashboards" / "dashboards.json", "dashboards")
        _clean(users_dir / store / "Dashboards" / "templates.json", "templates")
    _clean(brain / "_system" / "dashboard_templates.json", "templates")

    keys_file = brain / "_system" / "api_keys.json"
    if keys_file.exists():
        data = read_json(keys_file, default={"keys": [], "requests": []})
        changed = False
        for entry in list(data.get("keys", [])) + list(data.get("requests", [])):
            grants = entry.get("grants")
            if not isinstance(grants, dict):
                continue
            access = grants.get("access")
            if isinstance(access, dict):
                for group in module_ids & set(access):
                    del access[group]
                    changed = True
            overrides = grants.get("tool_overrides")
            if isinstance(overrides, dict):
                for tool in tool_names & set(overrides):
                    del overrides[tool]
                    changed = True
        if changed:
            write_json(keys_file, data)

    if brain == brain_path():

        for module_id in sorted(module_ids):
            if legacy.is_installed(brain, module_id):
                legacy.mark_uninstalled(brain, module_id, by=label)


def m037_remove_automations(brain: Path) -> None:
    """n8n, the Automations module and the shared automation token are gone.
    Tidy the references, and delete the two secret-bearing settings files they
    used (the token and any external n8n API key). Users' own
    Automations/ folders and the old n8n data volume are left alone."""
    _retire_modules(
        brain,
        module_ids={"automations"},
        block_types={"workflow_status", "inbox_summary"},
        label="n8n removal",
    )
    for name in ("automations_config.json", "n8n_config.json"):
        path = brain / "_system" / name
        if path.exists():
            path.unlink()


_ASSET_BLOCK_TYPES = {
    "documents",
    "linked_tasks",
    "linked_contact",
    "my_assets_summary",
    "collection",
    "linked_assets",
}
_ASSET_TOOLS = {
    "list_asset_templates",
    "list_assets",
    "create_asset",
    "update_asset",
    "archive_asset",
    "search_assets",
    "move_asset",
    "delete_asset",
    "create_asset_template",
    "update_asset_template",
}


def m038_remove_assets(brain: Path) -> None:
    """The Assets module is gone (a more specialized Homes module covers the
    house; anything else can be a private-layer module). Tidy what pointed at
    it. Each person's Assets/ folder (records, templates, attached files) and
    the instance's asset templates stay on disk, untouched and export-only;
    `asset_id` left on old tasks and transactions is harmless, unread data.

    On top of the usual references this also fixes dashboards: action buttons
    and custom-field blocks that targeted an asset are dropped, a Finance
    Activity block loses its asset filter, and a dashboard or template whose
    subject was an asset becomes a plain one. Pending "shared an asset with
    you" requests are closed, since nothing can answer them any more."""
    _retire_modules(
        brain,
        module_ids={"assets"},
        block_types=_ASSET_BLOCK_TYPES,
        tool_names=_ASSET_TOOLS,
        label="Assets removal",
    )

    auth_file = brain / "_system" / "auth.json"
    names = [
        u["name"]
        for u in read_json(auth_file, default={"users": []}).get("users", [])
        if u.get("name")
    ]
    users_dir = brain / "USERS"

    def _fix_blocks(blocks: list) -> tuple[list, bool]:
        kept, changed = [], False
        for b in blocks or []:
            config = b.get("config") or {}
            if b.get("type") == "status_button" and config.get("record_type") == "asset":
                changed = True
                continue
            if b.get("type") == "custom_fields" and not config.get("contact_id"):
                changed = True
                continue
            if "asset_id" in config:
                config.pop("asset_id", None)
                changed = True
            kept.append(b)
        return kept, changed

    def _fix(path: Path, list_key: str) -> None:
        try:
            data = read_json(path, default=None)
            if not data:
                return
            changed = False
            for item in data.get(list_key, []):
                blocks, touched = _fix_blocks(item.get("blocks"))
                if touched:
                    item["blocks"] = blocks
                    changed = True
                if item.get("subject_type") == "asset":
                    item["subject_type"] = None
                    if "subject_id" in item:
                        item["subject_id"] = None
                    changed = True
            if changed:
                write_json(path, data)
        except Exception:
            logger.exception("Assets removal: failed to clean %s — skipping", path)

    for store in names + ["_household"]:
        _fix(users_dir / store / "Dashboards" / "dashboards.json", "dashboards")
        _fix(users_dir / store / "Dashboards" / "templates.json", "templates")
    _fix(brain / "_system" / "dashboard_templates.json", "templates")

    for name in names:
        path = users_dir / name / "notifications.json"
        try:
            data = read_json(path, default=None)
            if not data:
                continue
            items = data.get("notifications", []) if isinstance(data, dict) else data
            changed = False
            for n in items:
                if n.get("source") != "assets":
                    continue
                if n.pop("action", None) is not None:
                    changed = True
                if n.get("status") == "pending":
                    n["status"] = "resolved"
                    changed = True
            if changed:
                write_json(path, data)
        except Exception:
            logger.exception("Assets removal: failed to clean %s — skipping", path)

    stale_index = brain / "_system" / "assets_share_index.json"
    if stale_index.exists():
        stale_index.unlink()  # a rebuildable cache nothing reads any more


def m039_fixed_family_roles(brain: Path) -> None:
    """Custom feature roles are gone: three fixed roles (member = Parent, kid,
    guest) plus per-account switches. Nobody's access changes here.

    For each account this works out what it could use under the old role map
    (features.json) and stores the difference from its new role's defaults as
    `disabled_modules` (off) and `enabled_modules` (on). member and guest keep
    their role; an account on a custom role moves to whichever fixed role is
    closest to what it had. An account with no stored role was being treated
    as a member, so that is now written down. The role maps are then dropped
    from features.json (the file stays: its existence marks a set-up instance).

    Not changed: items shared with `role:<custom name>` — nobody has that role
    any more, so those shares stop applying until re-shared with people."""
    from module_registry import discover_manifests
    from services.features_service import ROLE_IDS, role_default_disabled

    features_file = brain / "_system" / "features.json"
    features = read_json(features_file, default={}) if features_file.exists() else {}
    if features.get("roles_version", 0) >= 2:
        return  # set up on (or already moved to) fixed roles
    old_roles = features.get("roles") if isinstance(features.get("roles"), dict) else {}

    manifests, _errors = discover_manifests()
    universe = set(manifests)
    for role_map in old_roles.values():
        if isinstance(role_map, dict):
            universe |= set(role_map)

    def _old_role_disabled(role: str) -> set[str]:
        role_map = old_roles.get(role)
        if not isinstance(role_map, dict):
            role_map = old_roles.get("member")
        if not isinstance(role_map, dict):
            # No stored map at all: the built-in defaults of the time.
            return {"finance", "contacts"} if role == "guest" else set()
        return {m for m, on in role_map.items() if not on}

    auth_file = brain / "_system" / "auth.json"
    if auth_file.exists():
        data = read_json(auth_file, default={"users": []})
        changed = False
        for user in data.get("users", []):
            stored = (user.get("feature_role") or "member").strip().lower()
            old_role_off = _old_role_disabled(stored)
            own_off = user.get("disabled_modules")
            own_off = set(own_off) if isinstance(own_off, list) else set()
            old_off = old_role_off | own_off

            if stored in ROLE_IDS:
                new_role = stored
            else:  # a custom role: the closest fixed one, judged on the
                # modules its old map actually spoke about
                role_map = old_roles.get(stored)
                scope = set(role_map) if isinstance(role_map, dict) else universe
                new_role = min(
                    ROLE_IDS,
                    key=lambda r: len(role_default_disabled(r, scope) ^ (old_role_off & scope)),
                )
            new_default_off = role_default_disabled(new_role, universe)
            updates = {
                "feature_role": new_role,
                "disabled_modules": sorted(old_off - new_default_off),
                "enabled_modules": sorted(new_default_off - old_off),
            }
            for key, value in updates.items():
                if user.get(key) != value:
                    user[key] = value
                    changed = True
        if changed:
            write_json(auth_file, data)

    if features_file.exists():
        features.pop("roles", None)
        features["roles_version"] = 2
        write_json(features_file, features)


def m040_helper_sections(brain: Path) -> None:
    """Guest becomes deny-by-default (helper accounts, 2026-12-27). Every existing Guest account
    starts with every section OFF (`helper_sections: []`, no extra modules). Entries they already
    made stay. The number of Guest accounts found is written to _system/helper_migration.json."""
    from services.store import users as users_store

    guests = [
        u for u in users_store.list_all()
        if u.get("role") != "admin" and (u.get("role") == "guest" or u.get("feature_role") == "guest")
    ]
    for u in guests:
        users_store.update(u["id"], {"feature_role": "guest", "helper_sections": [], "enabled_modules": []})
    write_json(brain / "_system" / "helper_migration.json", {"guests_found": len(guests)})


MIGRATIONS: list[tuple[str, MigrationFn]] = [
    ("m001_task_type_field", m001_task_type_field),
    ("m002_task_notes_field", m002_task_notes_field),
    ("m003_user_disabled_modules", m003_user_disabled_modules),
    ("m004_task_due_time_field", m004_task_due_time_field),
    ("m005_asset_template_ids", m005_asset_template_ids),
    ("m006_seed_folder_template", m006_seed_folder_template),
    ("m007_finance_guest_disabled", m007_finance_guest_disabled),
    ("m008_contacts_guest_disabled", m008_contacts_guest_disabled),
    ("m009_migrate_profiles_to_self_contacts", m009_migrate_profiles_to_self_contacts),
    ("m010_seed_home_dashboards", m010_seed_home_dashboards),
    ("m011_rescale_dashboard_grid_units", m011_rescale_dashboard_grid_units),
    ("m012_rescale_dashboard_mobile_grid_units", m012_rescale_dashboard_mobile_grid_units),
    ("m013_move_self_contacts_to_household_pool", m013_move_self_contacts_to_household_pool),
    ("m014_core_values_to_list", m014_core_values_to_list),
    ("m015_remove_ntfy_fields", m015_remove_ntfy_fields),
    ("m034_family_only_settings", m034_family_only_settings),
    ("m035_family_only_cleanup", m035_family_only_cleanup),
    ("m036_family_only_notice", m036_family_only_notice),
    ("m037_remove_automations", m037_remove_automations),
    ("m038_remove_assets", m038_remove_assets),
    ("m039_fixed_family_roles", m039_fixed_family_roles),
    ("m040_helper_sections", m040_helper_sections),
]

# ── Runner ─────────────────────────────────────────────────────────────────────


def _state_path(brain: Path) -> Path:
    p = brain / "_system" / "migrations.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def run_pending(brain: Path | None = None) -> int:
    """Run all pending migrations. Returns the number of migrations applied."""
    if brain is None:
        brain = brain_path()

    lock_path = brain / "_system" / "migrations.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    with open(lock_path, "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            return _run_pending_locked(brain)
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _run_list(brain: Path, migrations: list[tuple[str, MigrationFn]]) -> int:
    """Run every not-yet-applied migration in `migrations` against `brain`,
    tracking completion in the same shared migrations.json state file
    regardless of which list (core or a module's) a migration came from.
    Namespacing (a module's own "modid:m001_..." naming convention) is what
    keeps two lists' names from colliding — see module_registry.py's
    boot-time collision check, which excludes a module before it ever gets
    here if that convention was violated."""
    state_path = _state_path(brain)
    state = read_json(state_path, default={"applied": []})
    applied: list[str] = state.get("applied", [])
    applied_set = set(applied)

    count = 0
    for name, fn in migrations:
        if name in applied_set:
            continue
        try:
            logger.info("Running migration: %s", name)
            fn(brain)
            applied.append(name)
            state["applied"] = applied
            write_json(state_path, state)
            count += 1
            logger.info("Migration completed: %s", name)
        except Exception as exc:
            logger.error(
                "Migration %s FAILED: %s — skipping and continuing", name, exc, exc_info=True
            )

    return count


def _module_migrations() -> list[tuple[str, MigrationFn]]:
    """Migrations from every DISCOVERED module_packages/ module — present on
    disk, not just installed. A module's migration must run at every boot
    regardless of install state, same as core migrations always run
    regardless of which features are toggled (e.g. a locked module's own
    upgrade migration is what MARKS it installed in the first place)."""
    from module_registry import discover_manifests

    manifests, _errors = discover_manifests()
    out: list[tuple[str, MigrationFn]] = []
    for manifest in manifests.values():
        out.extend(manifest.migrations)
    return out


def _run_pending_locked(brain: Path) -> int:
    count = _run_list(brain, MIGRATIONS)
    count += _run_list(brain, _module_migrations())
    if count:
        logger.info("Applied %d migration(s).", count)
    return count
