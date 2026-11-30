"""One-time copy of file-era records into PostgreSQL.

An instance that ran a file-era version has its records as JSON files under
brain/. At startup, after the old file migrations have brought those files up
to date (migrations/runner.py), this copies each record family into the
database once. A fresh install goes through the same path: its files are just
the few the old migrations create on a first boot.

- Each family is imported at most once; what has been done is recorded in the
  database (kv key "import_state"), in the same transaction as the rows.
- All families pending at one startup go in ONE transaction: either the whole
  step lands or none of it, and a failure stops startup.
- The files are never changed or removed. After the import the app no longer
  reads them.

Adding a family: write `_import_<family>(brain) -> dict[str, int]` (what it
copied, for the log) and add it to FAMILIES. Read files only through
migrations/legacy.py or read_json; write only through services/store.
"""

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from migrations import legacy
from services import db
from services.file_service import brain_path, read_json
from services.store import kv, user_kv
from services.store import users as users_store

logger = logging.getLogger("logcore.importer")

STATE_KEY = "import_state"


class ImportFailed(RuntimeError):
    """The file-to-database import could not finish; nothing was written."""


# The Household module became the always-on Family module (2026-11-30), and
# its dashboard blocks were renamed with it. Stored references are carried
# over here, once, as the data comes in.
_MODULE_RENAMES = {"household": "family"}
_BLOCK_RENAMES = {
    "pool_tasks": "family_tasks",
    "household_tasks": "family_tasks",
    "household_goals": "family_goals",
}
_PATH_RENAMES = {"/household": "/family"}
# Block types whose module part was removed in the family rework: dropped on
# the way in (a dashboard holding an unknown block type can't be saved).
_REMOVED_BLOCKS = {"custom_fields"}


def _rename_modules(ids) -> list:
    """A list of module ids with retired ids renamed (no duplicates)."""
    out: list = []
    for module_id in ids if isinstance(ids, list) else []:
        module_id = _MODULE_RENAMES.get(module_id, module_id)
        if module_id not in out:
            out.append(module_id)
    return out


def _rename_in_blocks(blocks) -> list:
    out = []
    for block in blocks if isinstance(blocks, list) else []:
        if isinstance(block, dict):
            if block.get("type") in _REMOVED_BLOCKS:
                continue
            block = dict(block)
            block["type"] = _BLOCK_RENAMES.get(block.get("type"), block.get("type"))
            config = block.get("config")
            if isinstance(config, dict):
                block["config"] = {
                    k: _PATH_RENAMES.get(v, v) if isinstance(v, str) else v
                    for k, v in config.items()
                }
        out.append(block)
    return out


def _user_dirs(brain: Path) -> list[Path]:
    root = brain / "USERS"
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and p.name != "_template")


def _copy_system_doc(brain: Path, filename: str, key: str) -> int:
    path = brain / "_system" / filename
    if not path.exists():
        return 0
    data = read_json(path, default=None)
    if data in (None, {}):
        return 0
    kv.set(key, data)
    return 1


def _import_system(brain: Path) -> dict[str, int]:
    installed = read_json(brain / "_system" / "installed_modules.json", default=None)
    if isinstance(installed, dict) and isinstance(installed.get("installed"), dict):
        # Retired ids are dropped; their replacements are always-on modules
        # that startup marks installed by itself.
        installed["installed"] = {
            k: v for k, v in installed["installed"].items() if k not in _MODULE_RENAMES
        }
        kv.set("installed_modules", installed)
    api_keys = read_json(brain / "_system" / "api_keys.json", default=None)
    if isinstance(api_keys, dict) and (api_keys.get("keys") or api_keys.get("requests")):
        for key in api_keys.get("keys", []):
            for field in ("grants", "proposed_grants"):
                access = (key.get(field) or {}).get("access")
                if isinstance(access, dict):
                    key[field]["access"] = {_MODULE_RENAMES.get(k, k): v for k, v in access.items()}
        kv.set("api_keys", api_keys)
    counts = {
        "installed_modules": 1 if installed else 0,
        "installed_modules_history": _copy_system_doc(
            brain, "installed_modules_history.json", "installed_modules_history"
        ),
        "api_keys": len((api_keys or {}).get("keys", [])) if isinstance(api_keys, dict) else 0,
        "ai_usage": _copy_system_doc(brain, "ai_usage.json", "ai_usage"),
        "whats_new_state": _copy_system_doc(brain, "whats_new_state.json", "whats_new_state"),
    }
    entries = read_json(brain / "_system" / "audit_log.json", default={"entries": []}).get(
        "entries", []
    )
    for entry in entries:
        actor = entry.get("actor") or {}
        db.execute(
            "INSERT INTO audit_log (id, at, actor_id, actor_name, action, target, details) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING",
            (
                entry["id"],
                entry["at"],
                actor.get("id"),
                actor.get("name"),
                entry.get("action", ""),
                entry.get("target", ""),
                db.Jsonb(entry.get("details") or {}),
            ),
        )
    counts["audit_log"] = len(entries)
    return counts


def _import_accounts(brain: Path) -> dict[str, int]:
    auth = legacy.load_auth(brain)
    for user in auth["users"]:
        for field in ("disabled_modules", "enabled_modules", "shortcuts"):
            if isinstance(user.get(field), list):
                user[field] = _rename_modules(user[field])
        # A pinned "Dashboard" shortcut meant "home"; home is the Today screen now
        # (dashboards are still in the menu, at /dashboards).
        if isinstance(user.get("shortcuts"), list) and "dashboard" in user["shortcuts"]:
            user["shortcuts"] = _rename_modules(
                ["today" if s == "dashboard" else s for s in user["shortcuts"]]
            )
        try:
            users_store.insert(user)
        except users_store.DuplicateUser as exc:
            raise ImportFailed(
                f"two accounts share the same {exc.field} ({user.get(exc.field)!r}); "
                "fix brain/_system/auth.json so each account has its own, then start again"
            ) from exc
    if auth.get("settings"):
        kv.set("system_settings", auth["settings"])
    revoked = 0
    now = datetime.now(timezone.utc)
    for jti, expires in (auth.get("revoked_jtis") or {}).items():
        try:
            expires_at = datetime.fromisoformat(expires)
        except (TypeError, ValueError):
            continue
        if expires_at > now:
            users_store.revoke_token(jti, expires_at)
            revoked += 1
    devices = 0
    for folder in _user_dirs(brain):
        subs = read_json(folder / "push_subscription.json", default=None)
        if isinstance(subs, dict):
            subs = [subs] if subs.get("endpoint") else []
        if subs:
            user_kv.set(folder.name, "push_subscriptions", subs)
            devices += len(subs)
    return {"users": len(auth["users"]), "revoked_tokens": revoked, "push_devices": devices}


def _with_family_owner(records: list[dict], store: str, fallback: str) -> list[dict]:
    """Old pool records say who made them in `created_by`; one that doesn't
    (or names someone who has since left) is given to the first admin, so
    every family record has an owner who can still change it."""
    if store != "_household":
        return records
    for record in records:
        if not record.get("created_by"):
            record["created_by"] = fallback
    return records


def _first_admin(brain: Path) -> str:
    users = legacy.list_users(brain)
    admin = next((u for u in users if u.get("role") == "admin"), None)
    return (admin or (users[0] if users else {})).get("name", "")


def _stores(brain: Path) -> list[str]:
    """Whose record files to import: every account plus the household pool.
    Other folders under USERS/ (`_template`, the long-removed `_team`) and a
    folder with no account are left on disk and not imported."""
    return legacy.all_stores(brain)


def _records(
    path: Path, key: str, label: str, counts: dict[str, int], seen: set[str] | None = None
) -> list[dict]:
    """The record list inside a `{key: [...]}` file, made safe to store: only
    objects, and only the first of any records sharing an id (a later twin
    was unreachable in the app anyway). What was dropped is counted.

    Pass one `seen` set across every store of a family whose ids must be
    unique across everyone (tasks, events, goals)."""
    data = read_json(path, default={})
    raw = data.get(key, []) if isinstance(data, dict) else []
    out: list[dict] = []
    if seen is None:
        seen = set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            counts["skipped_not_a_record"] = counts.get("skipped_not_a_record", 0) + 1
            continue
        item_id = item.get("id")
        if (
            item_id in (None, "")
            and seen is not None
            and key in ("tasks", "events", "goals", "contacts", "homes")
        ):
            import uuid

            item["id"] = item_id = str(uuid.uuid4())
            counts["given_an_id"] = counts.get("given_an_id", 0) + 1
        if item_id not in (None, ""):
            if str(item_id) in seen:
                counts["skipped_duplicate_id"] = counts.get("skipped_duplicate_id", 0) + 1
                logger.warning("import %s: second record with id %r skipped", label, item_id)
                continue
            seen.add(str(item_id))
        out.append(item)
    return out


def _import_tasks(brain: Path) -> dict[str, int]:
    from services.store.tasks import DAILY_OVERRIDE_KEY, HISTORY, TASKS

    counts = {"tasks": 0, "history": 0, "daily_overrides": 0}
    seen: set[str] = set()
    admin = _first_admin(brain)
    for store in _stores(brain):
        folder = brain / "USERS" / store / "Tasks"
        tasks = _records(folder / "tasks.json", "tasks", f"{store} tasks", counts, seen)
        tasks = _with_family_owner(tasks, store, admin)
        if tasks:
            TASKS.write(store, {"tasks": tasks})
            counts["tasks"] += len(tasks)
        # History is kept by position, so duplicates and missing ids are fine there.
        history = read_json(folder / "tasks_history.json", default={}).get("tasks", [])
        history = [t for t in history if isinstance(t, dict)]
        if history:
            HISTORY.write(store, {"tasks": history})
            counts["history"] += len(history)
        override = read_json(folder / "daily_override.json", default=None)
        if isinstance(override, dict) and override:
            user_kv.set(store, DAILY_OVERRIDE_KEY, override)
            counts["daily_overrides"] += 1
    return counts


def _import_events(brain: Path) -> dict[str, int]:
    from services.store.events import EVENTS

    counts = {"events": 0}
    seen: set[str] = set()
    admin = _first_admin(brain)
    for store in _stores(brain):
        path = brain / "USERS" / store / "Calendar" / "events.json"
        events = _records(path, "events", f"{store} events", counts, seen)
        events = _with_family_owner(events, store, admin)
        if events:
            EVENTS.write(store, {"events": events})
            counts["events"] += len(events)
    return counts


def _import_goals(brain: Path) -> dict[str, int]:
    from services.store.goals import GOALS, PROGRESS_KEY

    counts = {"goals": 0, "progress_histories": 0}
    seen: set[str] = set()
    admin = _first_admin(brain)
    for store in _stores(brain):
        folder = brain / "USERS" / store / "Goals"
        goals = _records(folder / "goals.json", "goals", f"{store} goals", counts, seen)
        goals = _with_family_owner(goals, store, admin)
        if goals:
            GOALS.write(store, {"goals": goals})
            counts["goals"] += len(goals)
        history = read_json(folder / "goal_progress_history.json", default=None)
        if isinstance(history, dict) and history.get("entries"):
            user_kv.set(store, PROGRESS_KEY, history)
            counts["progress_histories"] += 1
    return counts


def _import_tags(brain: Path) -> dict[str, int]:
    counts = {"vocabularies": 0}
    for store in _stores(brain):
        data = read_json(brain / "USERS" / store / "Tags" / "tags.json", default=None)
        if isinstance(data, dict) and data.get("tags"):
            user_kv.set(store, "tags", {"tags": [t for t in data["tags"] if isinstance(t, str)]})
            counts["vocabularies"] += 1
    return counts


def _import_inbox(brain: Path) -> dict[str, int]:
    from services.store.inbox import NOTIFICATIONS, SUGGESTIONS_KEY, TRASH

    counts = {"notifications": 0, "suggestion_settings": 0, "trash": 0}
    for store in _stores(brain):
        folder = brain / "USERS" / store
        notes = _records(
            folder / "notifications.json", "notifications", f"{store} notifications", counts
        )
        if notes:
            NOTIFICATIONS.write(store, {"notifications": notes})
            counts["notifications"] += len(notes)
        settings = read_json(folder / "suggestions.json", default=None)
        if isinstance(settings, dict) and settings:
            user_kv.set(store, SUGGESTIONS_KEY, settings)
            counts["suggestion_settings"] += 1
        entries = _records(folder / "Trash" / "trash.json", "entries", f"{store} trash", counts)
        if entries:
            TRASH.write(store, {"entries": entries})
            counts["trash"] += len(entries)
    return counts


def _import_dashboards(brain: Path) -> dict[str, int]:
    from services.profile_service import POOL_PROFILE_KEY
    from services.store.dashboards import DASHBOARDS, TEMPLATES

    counts = {"dashboards": 0, "templates": 0, "pool_profiles": 0}
    for store in _stores(brain):
        folder = brain / "USERS" / store / "Dashboards"
        dashboards = _records(
            folder / "dashboards.json", "dashboards", f"{store} dashboards", counts
        )
        for dashboard in dashboards:
            dashboard["blocks"] = _rename_in_blocks(dashboard.get("blocks"))
        if dashboards:
            DASHBOARDS.write(store, {"dashboards": dashboards})
            counts["dashboards"] += len(dashboards)
        templates = _records(folder / "templates.json", "templates", f"{store} templates", counts)
        for template in templates:
            template["blocks"] = _rename_in_blocks(template.get("blocks"))
        if templates:
            TEMPLATES.write(store, {"templates": templates})
            counts["templates"] += len(templates)
    shared = _records(
        brain / "_system" / "dashboard_templates.json", "templates", "global templates", counts
    )
    for template in shared:
        template["blocks"] = _rename_in_blocks(template.get("blocks"))
    if shared:
        TEMPLATES.write("_global", {"templates": shared})
        counts["templates"] += len(shared)
    pool_profile = read_json(brain / "USERS" / "_household" / "profile.json", default=None)
    if isinstance(pool_profile, dict) and pool_profile:
        user_kv.set("_household", POOL_PROFILE_KEY, pool_profile)
        counts["pool_profiles"] = 1
    return counts


def _import_agent(brain: Path) -> dict[str, int]:
    from services.store.agent import PENDING, RUNS, SESSIONS

    counts = {"runs": 0, "pending_turns": 0, "chat_sessions": 0}
    for store in _stores(brain):
        folder = brain / "USERS" / store / "agent"
        # All kept by position (see services/store/agent.py), so no id checks.
        for filename, key, doc, count_key in (
            ("runs.json", "runs", RUNS, "runs"),
            ("pending_turns.json", "pending", PENDING, "pending_turns"),
            ("chat_sessions.json", "sessions", SESSIONS, "chat_sessions"),
        ):
            rows = read_json(folder / filename, default={})
            rows = rows.get(key, []) if isinstance(rows, dict) else []
            rows = [r for r in rows if isinstance(r, dict)]
            if rows:
                doc.write(store, {key: rows})
                counts[count_key] += len(rows)
    return counts


def _tell_about_unshared_notes(unshared: dict[str, list[str]], lost: dict[str, list[str]]) -> None:
    from services.suggestions_service import add_notification

    def _list(items: list[str]) -> str:
        shown = ", ".join(items[:5])
        return shown + (f" and {len(items) - 5} more" if len(items) > 5 else "")

    for owner, paths in unshared.items():
        add_notification(
            owner,
            "Some of your notes are private again",
            "Notes are now either Mine or Family. These were shared with only some people, so "
            f"they are private again: {_list(paths)}. Open one and choose Family to share it "
            "with everyone.",
            "system",
            "in_app",
        )
    for person, items in lost.items():
        add_notification(
            person,
            "Some notes are no longer shared with you",
            "Notes are now either Mine or Family, and these were shared with only some people: "
            f"{_list(items)}. Ask the person who wrote them to make them Family if you still "
            "need them.",
            "system",
            "in_app",
        )


def _import_documents(brain: Path) -> dict[str, int]:
    """Index every note and journal entry, and carry over what the side files
    held: note/folder tags and archived paths, journal entry tags."""
    from services import documents_service
    from services.store import documents

    counts = {"notes": 0, "journal_entries": 0, "tagged": 0, "archived": 0}
    account_names = {u["name"] for u in legacy.list_users(brain)}
    unshared: dict[str, list[str]] = {}  # owner -> their notes that are private again
    lost: dict[str, list[str]] = {}  # person -> "owner: note" they no longer see
    for store in _stores(brain):
        documents_service.reconcile_store(store, brain)
        notes_root = brain / "USERS" / store / "Notes"
        rows = {r["path"]: r for r in documents.rows(store, ("note", "journal"))}
        counts["notes"] += sum(1 for r in rows.values() if r["kind"] == "note")
        journal = documents.rows(store, ("journal",))
        counts["journal_entries"] += len(journal)

        def _kind(path: str) -> str:
            return "note" if (notes_root / f"{path}.md").is_file() else "folder"

        tags = read_json(notes_root / "_tags.json", default={}).get("tags", {})
        for path, values in (tags if isinstance(tags, dict) else {}).items():
            clean = [t for t in values if isinstance(t, str) and t.strip()] if values else []
            if clean and ((notes_root / f"{path}.md").is_file() or (notes_root / path).is_dir()):
                documents.set_tags(_kind(path), store, path, clean)
                counts["tagged"] += 1
        archived = read_json(notes_root / "_archive.json", default={}).get("archived", [])
        for path in archived if isinstance(archived, list) else []:
            if (notes_root / f"{path}.md").is_file() or (notes_root / path).is_dir():
                documents.set_archived(_kind(path), store, path, True)
                counts["archived"] += 1
        # Old per-person sharing becomes Mine or Family, and never shows a
        # note to more people than could see it before: shared with the whole
        # household -> family; shared with named people or a role -> private
        # again, and everyone involved is told.
        shares = read_json(notes_root / "_shares.json", default={}).get("shares", {})
        for path, entry in (shares if isinstance(shares, dict) else {}).items():
            is_note = (notes_root / f"{path}.md").is_file()
            if not is_note and not (notes_root / path).is_dir():
                continue
            targets = [
                t.get("target")
                for t in (entry.get("shared_with") or [])
                if isinstance(t, dict) and t.get("target")
            ]
            if store == "_household" or not targets:
                continue
            if "household" in targets:
                if is_note:
                    documents.set_scope("note", store, path, "family")
                else:
                    documents.set_scope_tree(store, path, "family", ("note",))
                counts["made_family"] = counts.get("made_family", 0) + 1
                continue
            counts["unshared"] = counts.get("unshared", 0) + 1
            unshared.setdefault(store, []).append(path)
            for target in targets:
                if target in account_names and target != store:
                    lost.setdefault(target, []).append(f"{store}: {path}")
        journal_dates = {r["path"] for r in journal}
        jtags = read_json(brain / "USERS" / store / "Journal" / "_tags.json", default={}).get(
            "tags", {}
        )
        for date, values in (jtags if isinstance(jtags, dict) else {}).items():
            clean = [t for t in values if isinstance(t, str) and t.strip()] if values else []
            if clean and date in journal_dates:
                documents.set_tags("journal", store, date, clean)
                counts["tagged"] += 1
    _tell_about_unshared_notes(unshared, lost)
    return counts


def _import_contacts(brain: Path) -> dict[str, int]:
    """Contacts as they were: each person's own list stays theirs (private),
    the household pool's become family records. Per-person sharing is
    carried over by the People rework (stage 5), not here."""
    from services.store.contacts import CONTACTS, CUSTOM_FIELDS_KEY, INTERACTIONS

    counts = {"contacts": 0, "interactions": 0, "custom_fields": 0}
    seen: set[str] = set()
    admin = _first_admin(brain)
    family_from_people: list[dict] = []  # shared-with-everyone contacts from people's lists
    # The family store is imported last, so it can take those in.
    stores = [s for s in _stores(brain) if s != "_household"] + ["_household"]
    for store in stores:
        folder = brain / "USERS" / store / "Contacts"
        contacts = _records(folder / "contacts.json", "contacts", f"{store} contacts", counts, seen)
        if store != "_household":
            # Per-person sharing becomes Mine or Family without showing a
            # contact to more people than before: shared with the whole
            # household -> family; shared with only some -> stays private.
            for contact in list(contacts):
                targets = [
                    t.get("target")
                    for t in (contact.get("shared_with") or [])
                    if isinstance(t, dict) and t.get("target")
                ]
                if "household" in targets and not contact.get("hidden_from"):
                    contacts.remove(contact)
                    contact.setdefault("created_by", store)
                    family_from_people.append(contact)
                    counts["made_family"] = counts.get("made_family", 0) + 1
                elif targets:
                    counts["unshared"] = counts.get("unshared", 0) + 1
        if store == "_household":
            contacts = contacts + family_from_people
            for contact in contacts:
                # A person's own entry belongs to that person; others to whoever added them.
                if contact.get("self_of") and not contact.get("created_by"):
                    contact["created_by"] = contact["self_of"]
            contacts = _with_family_owner(contacts, store, admin)
        if contacts:
            CONTACTS.write(store, {"contacts": contacts})
            counts["contacts"] += len(contacts)
        logged = _records(
            folder / "interactions.json", "interactions", f"{store} interactions", counts
        )
        if logged:
            INTERACTIONS.write(store, {"interactions": logged})
            counts["interactions"] += len(logged)
    fields = read_json(brain / "_system" / "contact_fields.json", default=None)
    if isinstance(fields, dict) and fields.get("fields"):
        kv.set(CUSTOM_FIELDS_KEY, fields)
        counts["custom_fields"] = len(fields["fields"])
    return counts


def _import_homes(brain: Path) -> dict[str, int]:
    """Homes, with their rent/own money turned from float dollars into cents."""
    from module_packages.homes.backend.service import money_to_cents
    from services.store.homes import HOMES

    counts = {"homes": 0}
    seen: set[str] = set()
    admin = _first_admin(brain)
    for store in _stores(brain):
        homes = _records(
            brain / "USERS" / store / "Homes" / "homes.json",
            "homes",
            f"{store} homes",
            counts,
            seen,
        )
        homes = _with_family_owner(homes, store, admin)
        for home in homes:
            for variant in ("rent", "own"):
                if isinstance(home.get(variant), dict):
                    home[variant] = money_to_cents(home[variant])
        if homes:
            HOMES.write(store, {"homes": homes})
            counts["homes"] += len(homes)
    return counts


def _import_finance(brain: Path) -> dict[str, int]:
    """Each store's book list and preferences, and every book's documents
    (yearly transactions, rules, budgets, repeating bills, planned items).
    Receipts stay where they are."""
    from services.store import finance_docs

    counts = {"books": 0, "transactions": 0, "documents": 0}
    per_book = {
        "rules.json": "rules",
        "budgets.json": "budgets",
        "recurring.json": "recurring",
        "planned.json": "planned",
    }
    for store in _stores(brain):
        folder = brain / "USERS" / store / "Finance"
        books = read_json(folder / "books.json", default=None)
        if isinstance(books, dict) and books.get("books"):
            user_kv.set(store, finance_docs.BOOKS_KEY, books)
            counts["books"] += len(books["books"])
        prefs = read_json(folder / "prefs.json", default=None)
        if isinstance(prefs, dict) and prefs:
            user_kv.set(store, finance_docs.PREFS_KEY, prefs)
        books_dir = folder / "books"
        if not books_dir.is_dir():
            continue
        for book_dir in sorted(p for p in books_dir.iterdir() if p.is_dir()):
            for file in sorted(book_dir.glob("transactions_*.json")):
                shard = read_json(file, default=None)
                if isinstance(shard, dict):
                    finance_docs.put(store, book_dir.name, file.stem, shard)
                    counts["transactions"] += len(shard.get("transactions") or [])
                    counts["documents"] += 1
            for filename, name in per_book.items():
                doc = read_json(book_dir / filename, default=None)
                if isinstance(doc, dict):
                    finance_docs.put(store, book_dir.name, name, doc)
                    counts["documents"] += 1
    return counts


def _import_contacts_cleanup(brain: Path) -> dict[str, int]:
    """The interactions log and its follow-ups were removed (family rework 5c).
    Each logged interaction becomes a dated note on that person's profile page;
    a follow-up not yet done becomes a task due that day, in the same store
    (a family contact's follow-up becomes a family task). The old rows stay in
    `contact_interactions`, untouched. Interactions whose contact is gone are
    only counted."""
    from services import profiles_service, task_service
    from services.store.contacts import CONTACTS, INTERACTIONS

    counts = {"notes": 0, "tasks": 0, "orphaned": 0}
    for store in _stores(brain):
        items = INTERACTIONS.items(store)
        if not items:
            continue
        contacts = {c["id"]: c for c in CONTACTS.items(store)}
        for item in sorted(items, key=lambda x: (x.get("date") or "", x.get("created_at") or "")):
            contact = contacts.get(item.get("contact_id"))
            if contact is None:
                counts["orphaned"] += 1
                continue
            when, text = profiles_service.interaction_note(item)
            profiles_service.add_note_in_store(store, contact, text, when)
            counts["notes"] += 1
            if item.get("follow_up") and not item.get("follow_up_done"):
                task_service.add_task(
                    store,
                    {
                        "title": f"Follow up with {contact.get('name') or 'someone'}",
                        "due_date": item["follow_up"],
                        "notes": (item.get("summary") or "").strip() or None,
                        "created_by": item.get("created_by") or contact.get("created_by") or "",
                    },
                )
                counts["tasks"] += 1
    return counts


# Order matters only where one family's rows point at another's.
FAMILIES: list[tuple[str, Callable[[Path], dict[str, int]]]] = [
    ("system", _import_system),
    ("accounts", _import_accounts),
    ("tasks", _import_tasks),
    ("events", _import_events),
    ("goals", _import_goals),
    ("tags", _import_tags),
    ("inbox", _import_inbox),
    ("dashboards", _import_dashboards),
    ("agent", _import_agent),
    ("documents", _import_documents),
    ("contacts", _import_contacts),
    ("homes", _import_homes),
    ("finance", _import_finance),
    ("contacts_cleanup", _import_contacts_cleanup),
]


def state() -> dict:
    return kv.get(STATE_KEY, {"families": {}})


ARCHIVE_DIR = "_backups"
LOG_FILE = "db_import_log.json"


def _has_old_records(brain: Path) -> bool:
    """True when the Brain holds records from before the database (anything
    in a person's folder besides the starter template)."""
    users = brain / "USERS"
    if not users.is_dir():
        return False
    return any(
        p.is_file()
        for folder in users.iterdir()
        if folder.is_dir() and folder.name != "_template"
        for p in folder.rglob("*.json")
    )


def archive_brain(brain: Path) -> Path:
    """Pack the whole Brain into brain/_backups/pre-database-<time>.tar.gz
    (owner-only) before the first import, so the files as they were can
    always be brought back. Earlier archives in that folder are left out."""
    import os
    import tarfile

    folder = brain / ARCHIVE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    target = folder / f"pre-database-{stamp}.tar.gz"

    def _skip(info: tarfile.TarInfo):
        parts = Path(info.name).parts
        return None if len(parts) > 1 and parts[1] == ARCHIVE_DIR else info

    with tarfile.open(target, "w:gz") as tar:
        tar.add(brain, arcname="brain", filter=_skip)
    os.chmod(target, 0o600)
    return target


def _write_log(brain: Path, entry: dict) -> None:
    from services.file_service import write_json

    path = brain / "_system" / LOG_FILE
    log = read_json(path, default={"runs": []})
    log.setdefault("runs", []).append(entry)
    write_json(path, log)


def run(brain: Path | None = None) -> list[str]:
    """Import every family not yet imported. Returns the families done now.

    The first time old records are found, the whole Brain is archived first
    (brain/_backups/) and each run is written to brain/_system/db_import_log.json."""
    if brain is None:
        brain = brain_path()
    done_before = state().get("families", {})
    pending = [(name, fn) for name, fn in FAMILIES if name not in done_before]
    if not pending:
        return []
    archive = None
    if not done_before and _has_old_records(brain):
        archive = archive_brain(brain)
        logger.info("Archived the Brain before the first import: %s", archive)
    try:
        with db.transaction():
            families = dict(state().get("families", {}))
            for name, fn in pending:
                counts = fn(brain)
                families[name] = {
                    "at": datetime.now(timezone.utc).isoformat(),
                    "counts": counts,
                }
                logger.info("Imported %s from files: %s", name, counts)
            kv.set(STATE_KEY, {"families": families})
    except Exception as exc:
        _write_log(
            brain,
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "ok": False,
                "error": str(exc),
                "archive": str(archive) if archive else None,
            },
        )
        if isinstance(exc, ImportFailed):
            raise
        raise ImportFailed(f"file-to-database import failed: {exc}") from exc
    _write_log(
        brain,
        {
            "at": datetime.now(timezone.utc).isoformat(),
            "ok": True,
            "archive": str(archive) if archive else None,
            "families": {name: families[name]["counts"] for name, _fn in pending},
        },
    )
    return [name for name, _fn in pending]
