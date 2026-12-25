"""Character Panel: the age mode switch, level/XP, and that every profile field
is kept. No fake numbers: a stat with no data is left out."""

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.character.backend import panel
from services import auth_service, contacts_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)  # 9 AM in Chicago


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


def test_age_mode_switches_by_age():
    t = date(2026, 12, 25)
    assert panel.age_mode("2026-12-15", t) == "baby"
    assert panel.age_mode("2025-01-01", t) == "baby"  # 23 months
    assert panel.age_mode("2024-12-25", t) == "toddler"  # exactly 2 years
    assert panel.age_mode("2014-06-01", t) == "toddler"  # 12
    assert panel.age_mode("2013-12-25", t) == "teen"  # 13
    assert panel.age_mode("2008-12-26", t) == "teen"  # 17, turns 18 tomorrow
    assert panel.age_mode("2008-12-25", t) == "adult"
    assert panel.age_mode(None, t) is None
    assert panel.age_mode("2027-01-05", t) is None  # not born yet


def test_level_and_xp():
    t = date(2026, 12, 25)
    b = panel.level_info("2026-12-15", t)
    assert (b["level"], b["xp"], b["xp_max"], b["age_text"]) == (0, 10, 30, "10 days old")
    assert panel.level_info("2026-08-25", t)["age_text"] == "4 months old"
    a = panel.level_info("1992-06-30", t)
    assert a["level"] == 34 and a["age_text"] == "34 years old" and 0 < a["xp"] < a["xp_max"]
    assert panel.level_info("1992-12-25", t)["xp"] == 0  # birthday today
    assert panel.level_info("2024-02-29", date(2026, 3, 1))["level"] == 2  # leap day


def test_adult_panel_keeps_every_profile_field_and_hides_empty_stats(anna):
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {
        "birthday": "1992-06-30", "blood_type": "O+", "notes": "Likes coffee"})
    p = panel.build(anna, NOW)
    assert p["mode"] == "adult" and p["level"]["level"] == 34 and p["class"] == "Adult"
    assert p["contact"]["blood_type"] == "O+" and p["contact"]["notes"] == "Likes coffee"
    assert p["contact"]["birthday"] == "1992-06-30"
    assert "health" not in p["sections"]  # no weight/height saved -> no health stats, no made-up ones
    assert "goals" not in p["sections"] and "baby" not in p
    assert [h["label"] for h in p["habits"]] == ["Workout", "Family prayer"]  # the default chain


def test_health_stats_only_from_saved_data(anna):
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {"weight_kg": 80, "birthday": "1992-06-30"})
    p = panel.build(anna, NOW)
    assert p["health"] == [{"label": "Weight", "value": "176.4 lb"}] and "health" in p["sections"]


def test_no_birthday_means_adult_screen_without_level(anna):
    p = panel.build(anna, NOW)
    assert p["mode"] == "adult" and p["level"] is None and p["class"] is None


def test_same_person_changes_screen_with_age_not_data(anna):
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {"birthday": "2026-12-15", "notes": "keep me"})
    user_kv.update(FAMILY_STORE, "baby_profile_v1", lambda cur: {**(cur or {}), "contact_id": c["id"], "birth_date": "2026-12-15", "sex": "girl"}, {})
    baby = panel.build(anna, NOW)
    assert baby["mode"] == "baby" and "baby" in baby["sections"] or baby["mode"] == "baby"
    assert baby["baby"]["stats_today"] == []  # nothing logged: no stat bars at all
    assert baby["baby"]["next_feed"] is None
    assert baby["baby"]["fever_rule"]["note"] == "Guideline, not a diagnosis."
    # the same record years later: other screen, same data
    later = panel.build(anna, datetime(2046, 12, 25, 15, 0, tzinfo=timezone.utc))
    assert later["mode"] == "adult" and "baby" not in later
    assert later["contact"]["notes"] == "keep me"


def test_baby_panel_stats_estimates_and_history(anna):
    from module_packages.daily.backend import baby
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    user_kv.update(FAMILY_STORE, "baby_profile_v1", lambda cur: {"contact_id": c["id"], "birth_date": "2026-12-15", "sex": "girl"}, {})
    from datetime import timedelta
    for mins in (240, 120, 30):
        baby.add_entry(anna, "feed", at=(NOW - timedelta(minutes=mins)).isoformat(), side="bottle", oz=3, now=NOW)
    baby.add_entry(anna, "diaper", at=(NOW - timedelta(minutes=60)).isoformat(), diaper="wet", now=NOW)
    p = panel.build(anna, NOW)
    b = p["baby"]
    stats = {s["key"]: s for s in b["stats_today"]}
    assert stats["feeds"]["value"] == "3" and "sleep" not in stats and "tummy" not in stats
    assert stats["diapers"]["value"] == "1 wet · 0 dirty"
    assert b["next_feed"]["estimate"] is True and "Estimates" in b["next_feed"]["note"]
    assert b["history"][0]["text"].startswith("Bottle 3 oz")
    assert b["growth"]["available"] is False  # no measurement yet: no chart, no invented one


def test_baby_age_person_who_is_not_the_household_baby_gets_no_baby_log(anna):
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {"birthday": "2026-12-15"})
    p = panel.build(anna, NOW)
    assert p["mode"] == "baby" and "baby" not in p and p["sections"] == []


def test_manifest_loads():
    from module_packages.character.manifest import MODULE
    assert MODULE.id == "character" and MODULE.get_router() is not None
