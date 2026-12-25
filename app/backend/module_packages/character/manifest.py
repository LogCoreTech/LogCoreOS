"""Character Panel module: the Profile page as a game-style character screen
for every member (baby, kid, teen, adult). Owns no data: it reads the
person's own Contact record, the Today chain, Goals, Tasks and (for the
household baby) the baby log, and shapes them by age mode. Always on."""

from module_registry import ModuleManifest


def _get_router():
    from module_packages.character.backend.router import router

    return router


MODULE = ModuleManifest(
    id="character",
    display_name="Character Panel",
    description="Your profile as a character screen: level, streaks, stats, goals and history. The screen changes with age; the data stays.",
    icon="🧙",
    version="1.0.0",
    router_prefix="/api/v1/character",
    router_tags=["character"],
    get_router=_get_router,
    owned_brain_paths=[],
    owned_agent_tools=[],
    read_only_agent_tools=[],
    uninstallable=True,
    help_section={
        "id": "character",
        "icon": "🧙",
        "title": "Character Panel",
        "blurb": "Your Profile is a character screen: level and XP from your age, streaks, stats, goals and recent history.",
        "howto": [
            "Open Profile (or Me). The top card shows your level (your age: for a baby, months), a class and an XP bar to the next level.",
            "Adults see habit streaks, goal progress and recent history. A baby sees today's feeds, sleep and diapers, the next-feed estimate, the WHO growth chart and the fever guideline.",
            "A stat shows only when there is data behind it. Estimates are labeled as estimates; medical lines are guidelines, not a diagnosis.",
            "All details at the bottom holds every field of the profile (phone, birthday, blood type, notes...). Nothing is removed; tap Edit there to change it.",
        ],
        "tips": [],
        "modules": ["character"],
    },
)
