"""Journal module manifest. See module_registry.py for the ModuleManifest
contract and docs/MEMORY.md's 2026-08-24 entry for the full design."""

from pathlib import Path

from module_registry import ModuleManifest, SearchProviderSpec, search_match, search_snippet


def _search_journal(query: str, tags: list[str], user: dict) -> list[dict]:
    """Searches entry content (via search_snippet), not just the date —
    dates aren't meaningfully "searchable" text the way a title is."""
    from module_packages.journal.backend import service as journal_service

    results = []
    q = query.strip()
    for entry in journal_service.list_entries(user["name"]):
        own_tags = entry.get("tags") or []
        if tags and not search_match("", tags, "", own_tags):
            continue
        snippet = None
        if q:
            full = journal_service.get_entry(user["name"], entry["date"])
            snippet = search_snippet((full or {}).get("content") or "", q)
            if snippet is None:
                continue
        results.append(
            {
                "title": entry["date"],
                "snippet": snippet or entry.get("preview"),
                "tags": own_tags,
                "record_id": entry["date"],
            }
        )
    return results


def _get_router():
    from module_packages.journal.backend.router import router

    return router


def m015_backfill_journal_installed_from_existing_data(brain: Path) -> None:
    """Every instance that existed before this migration shipped had journal
    permanently on — mark it installed so upgrading never silently takes the
    feature away. Journal, Calendar, Notes, and Goals joined the fresh-install
    default baseline (2026-09-04 UX Polish Batch, item #12) — unlike the other
    optional modules, this migration no longer skips on a genuinely fresh
    instance (no `_system/features.json` yet); it runs unconditionally, once,
    on any instance, fresh or upgrading. See docs/MEMORY.md's 2026-09-04 entry
    for the full rationale (a fresh instance previously started with only the
    3 locked modules installed, leaving a new self-hoster to discover the Mod
    Store cold)."""
    from migrations import legacy
    from services.file_service import brain_path

    if brain != brain_path():
        return  # test/alternate brain root — mod_store_service always reads the live one

    legacy.mark_installed(brain, "journal", by="migration:m015")


def _ensure_journal_folder(user_name: str) -> None:
    from services.file_service import user_path

    folder = user_path(user_name) / "Journal"
    folder.mkdir(parents=True, exist_ok=True)


def _on_install(brain: Path) -> None:
    """Backfill a Journal/ folder for every existing user who doesn't already
    have one — replaces the old unconditional _template/Journal/ copy."""
    from services.file_service import brain_path

    if brain != brain_path():
        return
    users_dir = brain / "USERS"
    if not users_dir.exists():
        return
    for user_dir in users_dir.iterdir():
        if user_dir.is_dir() and not user_dir.name.startswith("_"):
            _ensure_journal_folder(user_dir.name)


def _on_new_user(brain: Path, user_name: str) -> None:
    """Called by routers/setup.py for every currently-active module when a
    new user is provisioned — the other half of _on_install's backfill, so
    a signup that happens weeks after journal was installed still gets a
    Journal/ folder, not just users who existed at install time."""
    _ensure_journal_folder(user_name)
    from services.seed_data_service import seed_journal_entry

    seed_journal_entry(user_name)


MODULE = ModuleManifest(
    id="journal",
    display_name="Journal",
    description="A private daily journal — one Markdown entry per day.",
    icon="📖",  # matches constants.js's existing nav icon; help_section below keeps its own (📔, pre-existing)
    version="1.0.0",
    router_prefix="/api/v1/journal",
    router_tags=["journal"],
    get_router=_get_router,
    owned_brain_paths=["Journal"],
    owned_agent_tools=["read_journal_entry", "write_journal_entry", "list_journal_entries"],
    owned_trash_types=["journal_entry"],
    read_only_agent_tools=["read_journal_entry", "list_journal_entries"],
    owned_block_types=["journal_entry"],
    owned_search_providers=[
        SearchProviderSpec(key="journal", label="Journal", resolve=_search_journal),
    ],
    migrations=[
        (
            "journal:m015_backfill_journal_installed_from_existing_data",
            m015_backfill_journal_installed_from_existing_data,
        )
    ],
    on_install=_on_install,
    on_new_user=_on_new_user,
    help_section={
        "id": "journal",
        "icon": "📔",
        "title": "Journal",
        "blurb": "A private daily journal — one Markdown entry per day, stored by date in your Brain.",
        "howto": [
            "Tap a day in the week strip (a dot marks the days you wrote; today is orange), or tap the month name to pick any date. The arrows move a week at a time.",
            'Just write: the entry saves itself a second after you stop typing and shows when it last saved. If a save fails, "Try again" appears.',
            'Add tags under the entry with "+ Tag". "All entries" lists every day you wrote.',
            'When you wrote on the same date a year ago, "On this day" shows it under today\'s entry.',
            "Your AI can read journal entries when you ask it to reflect on patterns or summarize a period.",
        ],
        "tips": [],
        "modules": ["journal"],
    },
)
