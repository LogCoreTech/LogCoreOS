"""Notes module manifest. See module_registry.py for the ModuleManifest
contract and docs/MEMORY.md's 2026-08-26 entry for the full design.

The first conversion to genuinely test the sidecar-share-index sharing
pattern (Notes/_shares.json + notes_index.py's derived owner->targets
cache) — the direct precedent Assets/Contacts/Finance will need for their
own future conversions. services/notes_service.py and
services/notes_index.py both deliberately stay in core, never moving into
this package: services/user_deletion_service.py imports both directly
(alongside the equivalent assets/contacts/finance pairs, treated as one
uniform quartet of sharing-capable stores during account deletion), and
main.py's _warm_share_index() unconditionally rebuilds notes_index at every
boot the same way it does for assets/finance/contacts. Same "real external
consumers keep a service in core" pattern as task_service.py/events_service.py.

Three real, pre-existing enforcement gaps this conversion closes (found
during upfront research, not introduced by it):
1. All 7 note AI tools lived in agent_service.py's unfiltered static
   _USER_TOOLS list, so a user with the Notes module disabled could still
   list/read/create/update/delete/move their notes via chat — module-owned
   tools are the only ones _get_tools() actually filters by disabled_modules.
   Moving them into owned_agent_tools closes this for free.
2. No owned_brain_paths entry meant a disabled user's own Notes/ folder was
   fully readable via the Brain browser and the AI's own
   list_brain_files/read_brain_file/search_brain tools regardless of module
   state — closed by owned_brain_paths=["Notes"].
3. The note_embed dashboard block had no module= gate at all (the exact
   pool_tasks-before-Household situation) — closed by adding module="notes"
   to its BlockSpec.
"""

from pathlib import Path

from module_registry import ModuleManifest, SearchProviderSpec, search_match, search_snippet


def _search_notes(query: str, tags: list[str], user: dict) -> list[dict]:
    """Searches path/name AND real note content (via search_snippet) — not
    just titles, per the owner's own "search for links and data" framing.
    Only notes (not folders) are meaningful search results."""
    from services import notes_service

    results = []
    items = notes_service.list_visible_notes(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
    )
    q = query.strip()
    for item in items:
        if item["type"] != "note":
            continue
        own_tags = item.get("tags") or []
        if tags and not search_match("", tags, "", own_tags):
            continue
        snippet = None
        if q:
            store_user = notes_service.store_for_owner(item.get("_owner"), user["name"])
            note = notes_service.get_note(store_user, item["path"])
            content = (note or {}).get("content") or ""
            if item["name"].lower().find(q.lower()) == -1:
                snippet = search_snippet(content, q)
                if snippet is None:
                    continue
        results.append(
            {"title": item["name"], "snippet": snippet, "tags": own_tags, "record_id": item["path"]}
        )
    return results


def _get_router():
    from module_packages.notes.backend.router import router

    return router


def m026_backfill_notes_installed_from_existing_data(brain: Path) -> None:
    """Every instance that existed before this migration shipped had notes
    permanently on — mark it installed so upgrading never silently takes the
    feature away. Journal, Calendar, Notes, and Goals joined the fresh-install
    default baseline (2026-09-04 UX Polish Batch, item #12) — unlike the
    other optional modules, this migration no longer skips on a genuinely
    fresh instance (no `_system/features.json` yet); it runs unconditionally,
    once, on any instance, fresh or upgrading. See docs/MEMORY.md's
    2026-09-04 entry for the full rationale."""
    from migrations import legacy
    from services.file_service import brain_path

    if brain != brain_path():
        return

    legacy.mark_installed(brain, "notes", by="migration:m026")


def _on_new_user(brain: Path, user_name: str) -> None:
    """2026-09-04 UX Polish Batch item #11 — one seeded example note per new
    user, prefixed "Example: " so it's obviously safe to delete."""
    from services.seed_data_service import seed_note

    seed_note(user_name)


MODULE = ModuleManifest(
    id="notes",
    display_name="Notes",
    description="Markdown notes organized in folders, shareable with people or the household pool.",
    icon="📝",
    version="1.0.0",
    router_prefix="/api/v1/notes",
    router_tags=["notes"],
    get_router=_get_router,
    on_new_user=_on_new_user,
    owned_brain_paths=["Notes"],
    owned_agent_tools=[
        "list_notes",
        "read_note",
        "create_note",
        "update_note",
        "delete_note",
        "move_note",
        "create_note_folder",
    ],
    read_only_agent_tools=["list_notes", "read_note"],
    owned_block_types=["note_embed"],
    owned_trash_types=["note", "folder"],
    owned_search_providers=[
        SearchProviderSpec(key="notes", label="Notes", resolve=_search_notes),
    ],
    migrations=[
        (
            "notes:m026_backfill_notes_installed_from_existing_data",
            m026_backfill_notes_installed_from_existing_data,
        ),
    ],
    help_section={
        "id": "notes",
        "icon": "📝",
        "title": "Notes",
        "blurb": "Markdown notes organized in folders. They save themselves as you type and stay plain, portable files in your Brain.",
        "howto": [
            'Your notes are listed newest first, grouped "This week" and "Earlier", each with when it changed and its first line. 🏠 marks a family note.',
            '"New note" creates one (inside the folder pill you picked); New folder, Select, Show archived and Trash are in the ⋯ menu next to it.',
            "There's no Save button — notes auto-save about a second and a half after you stop typing.",
            'Tap a folder pill to see just that folder. Drag a note onto a folder pill to move it, or use "Move to folder" in the note\'s ⋯ menu.',
            "Open a note and use its ⋯ to rename, move, archive, share with family or delete it; a picked folder has its own ⋯ next to its pill.",
        ],
        "tips": [
            "Sharing a folder cascades to everything inside it.",
            "Shared notes stay plain Markdown — the sharing info is kept separately so your files remain portable.",
            "Archiving a folder cascades to everything inside it too, same as sharing.",
            "Admins can rename, move, share, archive, and delete notes shared into the household pool, same as any other shared module.",
        ],
        "modules": ["notes"],
    },
)
