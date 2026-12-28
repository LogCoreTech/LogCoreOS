"""
Family roles and per-account module access.

Three fixed roles (2026-11-30, family rework — the custom role editor is gone):

  id        shown as   default access
  member    Parent     every module
  kid       Kid        everything except the address book, homes and smart-home control; in money only their own book
  guest     Guest      nothing, until a parent switches helper sections on (helper_sections.py)

The stored id for a Parent is still "member" (it is the role every existing
non-guest account already has, and `role:member` share targets point at it);
it is renamed when accounts move to the database.

On top of the role, each account can have modules switched off
(`disabled_modules`) or on (`enabled_modules`) individually.

Effective disabled modules for a user:
  1. the role's defaults (unknown or missing role -> Parent/member)
  2. minus the account's `enabled_modules`, plus its `disabled_modules`
  3. plus modules that aren't installed, and private-layer modules limited to
     other people
"""

from pathlib import Path

from services.file_service import read_json, write_json

# Modules not yet converted into module_packages/ format. Empty since 2026-08-28;
# kept as the hook a not-yet-converted module would use.
_CORE_MODULE_IDS: list[str] = []

ROLE_IDS = ("member", "kid", "guest")
ROLE_LABELS = {"member": "Parent", "kid": "Kid", "guest": "Guest"}
_ROLE_ALIASES = {"parent": "member"}

# A Kid gets everything except these (money, people/PII, the house, device control).
# Kids get Finance, but only their own book and only to add expenses there
# (finance_service.KID_CAPS); the family book is for Parents.
KID_OFF = frozenset({"contacts", "homes", "home_assistant"})
# A Guest gets only these.
# Deny by default (2026-12-27): a Guest sees nothing until a parent toggles sections on for them
# (services/helper_sections.py); the modules a section needs go on the account's `enabled_modules`.
GUEST_ON: frozenset = frozenset()


def all_module_ids() -> list[str]:
    """Every valid module id right now: whatever's left of the hardcoded core
    list, unioned with every module_packages/ module currently installed.
    Call this fresh each time rather than caching — it must reflect live
    install state, not a snapshot from import time."""
    from module_registry import active_manifests

    return _CORE_MODULE_IDS + sorted(active_manifests())


def normalize_role(role: str | None) -> str:
    """A stored role id -> one of ROLE_IDS. Anything unknown (a custom role
    from before 2026-11-30, or nothing at all) is a Parent, which is what
    such accounts effectively had."""
    role = (role or "").strip().lower()
    role = _ROLE_ALIASES.get(role, role)
    return role if role in ROLE_IDS else "member"


def role_default_disabled(role: str | None, module_ids) -> set[str]:
    """Which of `module_ids` a role switches off by default."""
    role = normalize_role(role)
    ids = set(module_ids)
    if role == "kid":
        return ids & KID_OFF
    if role == "guest":
        return ids - GUEST_ON
    return set()


def role_defaults() -> dict[str, dict[str, bool]]:
    """{role id: {module id: on?}} for every module this copy knows, installed
    or not: the admin screen lists modules that aren't installed yet, and a
    missing entry read as "on" (a Kid showed Home Assistant ticked until it
    was installed, then it silently went off)."""
    from module_registry import discover_manifests

    ids = list(dict.fromkeys(_CORE_MODULE_IDS + sorted(discover_manifests()[0])))
    return {role: {m: m not in role_default_disabled(role, ids) for m in ids} for role in ROLE_IDS}


def _features_path() -> Path:
    from config import settings

    return settings.brain_path / "_system" / "features.json"


def load_features() -> dict:
    """The fixed roles with their default module access, plus display labels.
    (features.json no longer stores role maps; the file only marks that the
    instance has been set up.)"""
    return {"roles": role_defaults(), "labels": dict(ROLE_LABELS)}


def save_features(data: dict) -> None:
    write_json(_features_path(), data)


def init_features() -> None:
    """Called by the setup wizard on first-user registration. No-op if
    features.json already exists. Several module migrations treat the file's
    existence as "this instance was set up before", so it is still written."""
    path = _features_path()
    if path.exists():
        return
    save_features({"roles_version": 2})


def get_effective_disabled(
    feature_role: str,
    user_disabled_modules,
    user_name: str | None = None,
    enabled_modules=None,
) -> list[str]:
    """Compute the effective list of disabled module IDs for a user.

    user_disabled_modules is a flat list[str] of modules switched off for this
    account; `enabled_modules` is the list switched on for it even though the
    role's default is off. Users saved before the Business workspace was
    removed hold {"personal": [...], "business": [...]} instead of a list —
    only the personal list applies now.

    Also unions in every module_packages/ module that's discovered on disk but
    NOT currently installed — this is the single choke point that makes an
    "uninstalled" module's data actually inaccessible (Brain browser, AI
    tools, dashboard blocks all read disabled_modules through this
    function), rather than every consumer needing its own install-state
    check. Locked (uninstallable) modules are always installed by
    construction, so they never appear here.

    A private layer's `layer.json` may also name who a module is for
    (`{"module_users": {"<module id>": ["<user name>", ...]}}`); everyone else
    gets that module disabled. Pass `user_name` so that applies (without it
    the restriction is applied to everyone, failing closed).
    """
    role_disabled = role_default_disabled(feature_role, all_module_ids())
    if isinstance(enabled_modules, list):
        role_disabled -= set(enabled_modules)

    if isinstance(user_disabled_modules, dict):
        user_disabled = set(user_disabled_modules.get("personal", []))
    else:
        user_disabled = set(user_disabled_modules or [])

    from module_registry import discover_manifests
    from services import mod_store_service

    manifests, _errors = discover_manifests()
    not_installed = set(manifests) - mod_store_service.get_installed_ids()

    layer_only: set[str] = set()
    from services import layer_service

    for module_id, people in (layer_service.layer_config().get("module_users") or {}).items():
        if not isinstance(people, list) or user_name not in people:
            layer_only.add(module_id)

    return sorted(role_disabled | user_disabled | not_installed | layer_only)
