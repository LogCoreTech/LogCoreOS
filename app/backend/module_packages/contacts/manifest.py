"""Contacts module manifest. See module_registry.py for the ModuleManifest
contract and docs/MEMORY.md's 2026-08-28 entry for the full design.

Second of the three largest, most structurally complex remaining modules
(Assets, Contacts, Finance) — deliberately last per the rollout plan, once
the sidecar-share-index pattern (proven by Notes) and the locked-module
pattern (proven by Tasks/Chat/Dashboards) were both already battle-tested.

The family rework (2026-11-30) removed the business parts: company
contacts with their locations and hours, career history, custom fields (and
the number-field Goals metric that read them), CSV import/export, and the
interactions log with its follow-up reminders. A logged interaction became a
dated note on the person's profile page (services/profiles_service.py) and an
open follow-up a task, through the importer's `contacts_cleanup` family.
router.py is the one router left. Unlike
Finance (which has genuinely distinct per-file OpenAPI tags going back to
before its own conversion), every Contacts endpoint always shared one
single "contacts" tag, applied instance-wide via this manifest's own
`router_tags=["contacts"]` at the top-level `app.include_router()` call
(module_registry.py's register_routers()) — so none of the `include_router()`
calls here pass a tag of their own, keeping the OpenAPI grouping
byte-identical to before this split rather than fragmenting it into four
tags nothing before this ever had.

services/contacts_service.py and services/contacts_index.py both
deliberately stay core, never moving into this package — same "real
external consumers keep a service in core" pattern as every prior
conversion, with more dependents than most:
- services/user_deletion_service.py imports both directly and extensively
  (the same four-sharing-capable-stores treatment as assets/finance/
  contacts/notes).
- module_packages/dashboard/backend/router.py — Dashboards' own already-
  converted router — imports contacts_service directly for its Dashboard
  Hero subject resolver (subject_type == "contact"). A sibling module
  package depending on it directly is the strongest possible confirmation
  this has to stay core, the same evidence that kept assets_service core.
- module_packages/chat/backend/router.py imports it (lazily) for the AI
  system-prompt's own profile context (get_self_contact/format_profile_text).
- services/agent_service.py's core get_profile/update_profile tools call it
  directly — Profile is a generic concept independent of Contacts' module
  state, so these two tools stay core rather than moving into this
  package's own agent_tools.py (see that file's own docstring).
- services/profile_service.py, services/profiles_service.py,
  dashboard_blocks/_actions.py and finance_service.py all call it too.
- routers/auth.py (registration self-contact linking), routers/setup.py
  (initial setup), migrations/runner.py, and main.py's _warm_share_index() (which
  unconditionally rebuilds contacts_index at every boot, same as
  assets/finance/notes) all depend on it directly.
- routers/auth.py's DeletionDecision.module Literal already lists
  "contacts" alongside "assets"/"finance"/"notes" — a converted module's
  service staying reachable from this same core enum is expected, not a
  sign it should have moved (notes_service.py already proves this).

Two dashboard blocks (contacts_list, linked_assets) are exclusively
Contacts' own and move into this package's dashboard_block.py, gated
module="contacts" — as does linked_assets (a contact's reverse lookup of
assets referencing it via a `contact`-type field, distinct from Assets'
own `linked_contact` block, which is the asset->contact forward
direction). The custom_fields block that once sat beside them was removed
with custom fields in the family rework (2026-11-30).

Two admin-gated-but-not-module-gated endpoints were found during this
conversion's own research, matching the shape (not the fix) of Assets'
own automation-token finding — each judged independently rather than
reflexively "fixed" the same way:
- PUT /contacts/fields (author custom-field definitions) had require_admin
  but no require_module("contacts"), unlike its own GET sibling — a real,
  narrow inconsistency (an admin whose own account has contacts disabled
  could still edit Contacts' own field schema). Fixed by adding
  require_module("contacts") alongside require_admin, matching GET.
- GET /contacts/available-for-linking (the "link an existing contact to
  a new user account" picker) is DELIBERATELY left ungated on
  require_module, on top of require_admin — same reasoning as
  GET/PATCH /contacts/me: self-contact linking is account-creation
  infrastructure that must keep working regardless of whether Contacts is
  disabled for the acting admin or uninstalled instance-wide, exactly like
  a self-contact itself always resolves. Not a gap, a deliberate match to
  an existing precedent.

No markdown Brain content exists for Contacts at all (contacts/
interactions.json are JSON, photos are binary files under
Contacts/photos/) — same structural category as Tasks/Dashboards/Assets,
not Notes/Chat's conditional owned_brain_paths gap. "Contacts" added to
the unconditional structural skip sets (routers/brain.py's _ALWAYS_SKIP,
agent_service.py's _brain_skip()) for documentation honesty, matching
Assets' own precedent — a no-op today since there's no markdown to
protect (list_brain_files/search_brain are hardcoded to *.md only
regardless), but honest about what this module owns.

The 5 AI agent tools (list_contacts/get_contact/create_contact/
update_contact; log_interaction until 2026-11-30) lived unfiltered in
agent_service.py's static _USER_TOOLS list before this — the same
enforcement-gap shape Chat's/Notes'/Dashboards'/Assets' own conversions
each found and closed in their turn. No admin-only Contacts tool exists
(unlike Assets' 3), so this manifest declares no admin_agent_tools."""

from pathlib import Path

from module_registry import MetricProviderSpec, ModuleManifest, SearchProviderSpec, search_match

# Shared by both metric providers below — same shape as Goals' own "manual"
# provider's config_schema entries (module_packages/goals/backend/router.py)
# so the picker UI behaves identically regardless of which provider it's
# configuring.
_DIRECTION_FIELD = {
    "key": "direction",
    "label": "Direction",
    "kind": "select",
    "options": [
        {"value": "increase", "label": "Increase to target (e.g. pages read, savings)"},
        {"value": "decrease", "label": "Decrease to target (e.g. weight, debt)"},
    ],
}
# Weight gets its OWN direction field with "decrease" listed first — the
# frontend picker (MetricPicker.jsx) pre-selects options[0] whenever the
# config doesn't have an explicit value yet, and _resolve_weight's own
# default is "decrease" (weight LOSS being the more common goal framing).
# Reusing _DIRECTION_FIELD as-is here would show "Increase" pre-selected in
# the UI while the backend was actually already computing "decrease" behind
# the scenes the moment target_value was set without touching this field —
# a real visual/effective mismatch caught before shipping, not after.
_WEIGHT_DIRECTION_FIELD = {
    **_DIRECTION_FIELD,
    "options": [
        {"value": "decrease", "label": "Decrease to target (e.g. weight loss)"},
        {"value": "increase", "label": "Increase to target (e.g. bulking)"},
    ],
}
_START_VALUE_FIELD = {
    "key": "start_value",
    "label": 'Starting value (required for "decrease")',
    "kind": "number",
    "optional": True,
}


def _resolve_weight(config: dict, user: dict) -> dict:
    """Goals metric provider (2026-08-29, owner ask: "the metrics for users
    personal contact data needs to be accessible for their personal goals...
    weight") — weight_kg is a built-in, always-private Contact field (see
    services/contacts_service.py's _PRIVATE_SHORT_FIELDS), NOT part of the
    admin-defined custom-fields system _resolve_number_field reads — hence
    its own dedicated provider rather than folding it into that one. Always
    the caller's own self-contact (no contact_id override — the field is
    private by design, only ever readable by its own owner). Defaults
    direction to "decrease" (weight LOSS is the more common goal framing)
    but the config exposes the same direction toggle as the manual metric
    so a bulking goal isn't stuck with backwards math."""
    from module_registry import directional_pct
    from services import contacts_service

    contact = contacts_service.get_self_contact(user.get("name", ""))
    if contact is None:
        return {"current": 0, "target": None, "pct": 0}

    current = contact.get("weight_kg")
    target = config.get("target_value")
    if not isinstance(current, (int, float)):
        return {"current": 0, "target": target, "pct": 0}
    pct = directional_pct(
        current, target, config.get("direction", "decrease"), config.get("start_value")
    )
    return {"current": current, "target": target, "pct": pct}


def _get_router():
    from fastapi import APIRouter

    from module_packages.contacts.backend import router as _core

    # Unlike Finance's own six files, Contacts' core router.py keeps
    # list_contacts ("") and create_contact ("") at the router's own root —
    # routes that rely entirely on the mount prefix ("/api/v1/contacts") for
    # their real path. FastAPI's include_router() refuses to merge a ""
    # route into a target mounted with no prefix of its own ("Prefix and
    # path cannot be both empty"), so _core.router can't be include_router()'d
    # into a fresh wrapper the way Finance's six files are. Extending
    # `.routes` directly bypasses that specific prefix/path check (it's only
    # enforced inside include_router()) while still producing a genuinely
    # NEW APIRouter object on every call — same idempotency guarantee as
    # Finance's `combined = APIRouter()` pattern. Reassigning
    # `combined = _core.router` instead (mutating that cached singleton
    # in place) was tried and rejected: a second call in the same process
    # (e.g. a test suite building the app more than once) would re-run the
    # three include_router() calls below against the now-already-merged
    # router, silently re-appending duplicate interactions/sharing/automation
    # routes each time.
    combined = APIRouter()
    combined.routes.extend(_core.router.routes)
    return combined


def _search_contacts(query: str, tags: list[str], user: dict) -> list[dict]:
    """Deliberately its own haystack, not a reuse of contacts_service's own
    search_contacts() (the AI tool's function, name+emails+tags only) — a
    different consumer with a narrower, already-shipped contract; widening
    it here would risk an unrelated behavior change to the AI tool."""
    from services import contacts_service

    results = []
    contacts = contacts_service.list_visible_contacts(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
    )
    for c in contacts:
        own_tags = c.get("tags") or []
        haystack = " ".join(
            filter(
                None,
                [
                    c.get("name"),
                    c.get("notes"),
                    c.get("address"),
                    " ".join(c.get("core_values") or []),
                ],
            )
        )
        if search_match(query, tags, haystack, own_tags):
            results.append(
                {
                    "title": c.get("name") or "(unnamed)",
                    "snippet": c.get("notes"),
                    "tags": own_tags,
                    "record_id": c["id"],
                }
            )
    return results


def m029_backfill_contacts_installed_from_existing_data(brain: Path) -> None:
    """Every instance that existed before this migration shipped had contacts
    permanently on — mark it installed so upgrading never silently takes
    the feature away. A genuinely fresh instance has no `_system/features.json`
    yet, so it correctly skips this and starts with contacts NOT installed.
    Same existence-guard idiom as journal's m015/calendar's m020/notes' m026/
    assets' m028."""
    features_file = brain / "_system" / "features.json"
    if not features_file.exists():
        return

    from migrations import legacy
    from services.file_service import brain_path

    if brain != brain_path():
        return

    legacy.mark_installed(brain, "contacts", by="migration:m029")


def _on_new_user(brain: Path, user_name: str) -> None:
    """2026-09-04 UX Polish Batch item #11 — one seeded example contact per
    new user (distinct from their own self-contact), prefixed "Example: " so
    it's obviously safe to delete."""
    from services.seed_data_service import seed_contact

    seed_contact(user_name)


MODULE = ModuleManifest(
    id="contacts",
    display_name="Contacts",
    description="The family address book: people, birthdays, family links, each person's profile page, and your own Profile.",
    icon="👥",  # matches constants.js's existing nav icon and help_section's own pre-existing icon
    version="1.0.0",
    router_prefix="/api/v1/contacts",
    router_tags=["contacts"],
    get_router=_get_router,
    on_new_user=_on_new_user,
    owned_brain_paths=["Contacts"],
    owned_agent_tools=[
        "list_contacts",
        "get_contact",
        "create_contact",
        "update_contact",
        "person_profile_read",
        "person_note_add",
    ],
    read_only_agent_tools=["list_contacts", "get_contact", "person_profile_read"],
    owned_block_types=["contacts_list"],
    owned_trash_types=["contact"],
    owned_metric_providers=[
        MetricProviderSpec(
            key="weight",
            label="Contacts: My Weight",
            config_schema=[
                _WEIGHT_DIRECTION_FIELD,
                _START_VALUE_FIELD,
                {"key": "target_value", "label": "Target weight", "kind": "number"},
            ],
            resolve=_resolve_weight,
        ),
    ],
    owned_search_providers=[
        SearchProviderSpec(key="contacts", label="Contacts", resolve=_search_contacts),
    ],
    migrations=[
        (
            "contacts:m029_backfill_contacts_installed_from_existing_data",
            m029_backfill_contacts_installed_from_existing_data,
        ),
    ],
    help_section={
        "id": "contacts",
        "icon": "👥",
        "title": "Contacts",
        "blurb": "The family address book: the people in your life, their birthdays and anniversaries, how they're related to you, and a profile page for each where you (and the AI) keep what's worth remembering. Your own Profile is a contact too.",
        "howto": [
            "Add a person with phones, emails, address, birthday, anniversary and who they are to you (spouse, child, grandparent, friend, doctor...). New contacts are Family (everyone sees them) unless you keep one as Mine.",
            "Each person has a profile page: write anything worth keeping there, or add a quick dated note (a clothing size, an allergy, what you talked about). The AI can read it and add notes when you ask.",
            'Your own Profile lives here as a self-contact: "My card" at the top of People. It opens as a full page since there\'s a lot more on it than a typical contact.',
            '"Coming up" shows the next birthdays and anniversaries from the dates saved on each person.',
            "You get a reminder the morning of a birthday or anniversary.",
            "Upload a photo for any contact; it replaces the default icon at the top of the card.",
            "The list sorts alphabetically by name; jump straight to a letter with the A-Z strip beside it.",
            "Link two contacts (family, for example); the link shows on both cards.",
            "Move one of your own contacts to Family from its edit screen, or several at once with Move to Family in the ⋯ menu. A 🏠 after a name means the whole family shares that person.",
            "The ⋯ menu also holds Select (to delete several at once), Show archived and the trash.",
            'On your own profile, each of the Personal, Address, Family, Values & Principles, and Priorities sections has a "Hide from others" toggle next to its heading.',
        ],
        "tips": [
            "Link a payee to a contact to see all your spending at and income from them in one place.",
            "Health, finances, and AI-preference fields on your own profile are always private: nobody else sees them.",
            "The profile page of someone with their own account is read only by them and by Parents.",
            "A green dot on a family member's own contact means they're here now; the grey line under their name says when they were last here.",
        ],
        "modules": ["contacts"],
    },
)
