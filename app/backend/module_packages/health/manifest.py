"""Health module: readings from an Apple Watch (via an iOS Shortcut) posted
straight to the family box, no cloud. Per-member ingest tokens, everything kept
(normalized readings + the raw payloads). Feeds the Character Panel's sleep,
steps and heart-rate rings. Always on; owns no tables (user_kv, see
backend/store.py)."""

from module_registry import ModuleManifest


def _get_router():
    from module_packages.health.backend.router import router

    return router


MODULE = ModuleManifest(
    id="health",
    display_name="Health",
    description="Apple Watch steps, sleep and heart rate sent straight to your own server. No cloud.",
    icon="⌚",
    version="1.0.0",
    router_prefix="/api/v1/health",
    router_tags=["health"],
    get_router=_get_router,
    owned_brain_paths=[],
    owned_agent_tools=["get_health_summary"],
    read_only_agent_tools=["get_health_summary"],
    uninstallable=True,
    help_section={
        "id": "health",
        "icon": "⌚",
        "title": "Health from an Apple Watch",
        "blurb": "Steps, sleep and heart rate go from your watch to this server by an iPhone Shortcut. Nothing goes through a cloud.",
        "howto": [
            "Make a token (a parent can make one for someone else). Copy it right away: it shows once. Revoke it any time.",
            "On the iPhone open Shortcuts and make one: Find Health Samples (Heart Rate, last 1 hour), then the same for Sleep Analysis and Step Count.",
            "Add Get Contents of URL: POST to your box's health ingest address, header Authorization = Bearer <token>, JSON body readings = a list of {type, value, unit, start, end, source}. Types: heart_rate, sleep, steps, resting_hr, spo2.",
            "Shortcuts > Automation > Time of Day, every hour, Run Immediately. The iPhone limits background runs, so expect about hourly, not live.",
            "Leave iCloud Health off if you want it local only. Use the home Wi-Fi address, or our own tunnel when away. Full steps: docs/HEALTH_APPLE_WATCH.md.",
        ],
        "tips": ["Sending the same reading twice is safe: duplicates are skipped and the raw copy is kept."],
        "modules": ["health"],
    },
)
