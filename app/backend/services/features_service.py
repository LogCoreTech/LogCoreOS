"""
Feature flags and custom role management.

Stores in brain/_system/features.json:
  {
    "roles": {
      "member": { "dashboard": true, "tasks": true, ... },   # built-in, cannot be deleted
      "cleaner": { "dashboard": true, "tasks": true, "journal": false, ... },
      ...
    }
  }

Resolution order for a user's effective disabled modules:
  1. Look up user's feature_role (default: "member"); fall back to "member" if role missing
  2. Disabled = modules where role map says false
  3. Union with user's per-user disabled_modules (additive per-user overrides)
"""

import os
from pathlib import Path

from services.file_service import read_json, write_json

# Modules not yet converted into module_packages/ format — hardcoded here same
# as always. As each one converts, it's removed from this list and supplied
# dynamically by all_module_ids() instead, via its own manifest's install
# state. See module_registry.py.
#
# Empty as of 2026-08-28's Goals conversion — "goals" was the last id here.
# Every module in the app is now either a converted module_packages/ entry
# or permanent cross-cutting infrastructure (dashboard_blocks/,
# agent_service.py's orchestration engine, module_registry.py itself) that
# was never meant to have its own id at all. Kept as a list (not deleted)
# since it's still the mechanism a genuinely new not-yet-converted module
# would use if one is ever added ahead of its own conversion.
_CORE_MODULE_IDS: list[str] = []


def all_module_ids() -> list[str]:
    """Every valid module id right now: whatever's left of the hardcoded core
    list, unioned with every module_packages/ module currently installed.
    Call this fresh each time rather than caching — it must reflect live
    install state, not a snapshot from import time."""
    from module_registry import active_manifests

    return _CORE_MODULE_IDS + sorted(active_manifests())


_PERSONAL_MEMBER = {m: True for m in _CORE_MODULE_IDS}


def _guest_map(base: dict) -> dict:
    """Guests never get finance or contacts by default — money and people/PII
    data are the most sensitive in the app, so they're opt-in per guest
    (m007/m008 apply this to existing installs)."""
    guest = base.copy()
    guest["finance"] = False
    guest["contacts"] = False
    return guest


_DEFAULT_FEATURES: dict = {
    "roles": {
        "member": _PERSONAL_MEMBER.copy(),
        "guest": _guest_map(_PERSONAL_MEMBER),
    },
}


def _features_path() -> Path:
    from config import settings

    return settings.brain_path / "_system" / "features.json"


def load_features() -> dict:
    """Load features.json; merge with defaults so missing keys are always present."""
    data = read_json(_features_path(), default={})
    result: dict = {**_DEFAULT_FEATURES, **data}
    # Ensure built-in roles always exist
    roles = dict(result.get("roles") or {})
    if "member" not in roles:
        roles["member"] = _PERSONAL_MEMBER.copy()
    if "guest" not in roles:
        roles["guest"] = _guest_map(_PERSONAL_MEMBER)
    # Fill in any missing module keys for each role
    for role_name, role_map in roles.items():
        for mod in all_module_ids():
            if mod not in role_map:
                role_map[mod] = True
    result["roles"] = roles
    return result


def save_features(data: dict) -> None:
    write_json(_features_path(), data)


def init_features() -> None:
    """Called by setup wizard on first-user registration. No-op if features.json already exists."""
    path = _features_path()
    if path.exists():
        return
    member_map = _PERSONAL_MEMBER.copy()
    save_features({"roles": {"member": member_map, "guest": _guest_map(member_map)}})


def get_effective_disabled(
    feature_role: str, user_disabled_modules, user_name: str | None = None
) -> list[str]:
    """Compute the effective list of disabled module IDs for a user.

    user_disabled_modules is a flat list[str]. Users saved before the Business
    workspace was removed hold {"personal": [...], "business": [...]} instead —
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
    features = load_features()
    roles = features.get("roles", {})

    role_map = roles.get(feature_role) or roles.get("member") or {}
    role_disabled = {mod for mod, enabled in role_map.items() if not enabled}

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
