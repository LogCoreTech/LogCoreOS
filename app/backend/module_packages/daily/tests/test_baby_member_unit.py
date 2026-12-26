"""Tests for the baby as a real household member (no login) and the family-wide ml/oz unit."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_member, baby_profile
from module_packages.daily.backend.agent_tools import execute
from services import auth_service, contacts_service

NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)


@pytest.fixture()
def anna(brain):
    auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    u = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    baby_profile.update(u, {"feed_unit": "oz"})  # these tests read labels in oz; an unset unit means ml (test_hidden_purge.py)
    return u


@pytest.fixture()
def baby_set(anna):
    baby_profile.update(anna, {"name": "Elora Christine Bailey", "birth_date": "2026-12-25"})
    return anna


def test_member_is_created_once_and_linked(baby_set):
    before = len(contacts_service.list_contacts(contacts_service.pool_for()))
    r1 = baby_member.ensure_baby_member()
    r2 = baby_member.ensure_baby_member()  # re-run: nothing changes
    assert r1["account_created"] and r1["linked"]
    assert not r2["account_created"] and not r2["linked"] and r2["member_id"] == r1["member_id"]
    names = [u["name"] for u in auth_service.list_users()]
    assert names.count("Elora Christine Bailey") == 1
    assert len(contacts_service.list_contacts(contacts_service.pool_for())) == before  # no duplicate contact
    prof = baby_profile.get()
    assert prof["member_name"] == "Elora Christine Bailey" and prof["contact_id"] == r1["contact_id"]
    assert contacts_service.get_self_contact("Elora Christine Bailey")["id"] == r1["contact_id"]


def test_member_cannot_sign_in(baby_set):
    baby_member.ensure_baby_member()
    u = auth_service.get_user_by_name("Elora Christine Bailey")
    assert auth_service.is_no_login(u)
    for pw in ("", "!no-login", "password123", "x" * 20):
        assert auth_service.authenticate(u["email"], pw) is None
    user, locked = auth_service.login_attempt(u["email"], "!no-login")
    assert user is None
    with pytest.raises(ValueError):
        auth_service.create_token(u)


def test_member_appears_in_pickers_and_log_stays(baby_set):
    anna = baby_set
    baby.add_entry(anna, "feed", side="L", minutes=10, now=NOW)
    n = len(baby.list_entries("Anna")["entries"])
    baby_member.ensure_baby_member()
    assert len(baby.list_entries("Anna")["entries"]) == n
    assert "Elora Christine Bailey" in [u["name"] for u in auth_service.list_users()]  # what list_household_members returns


def test_refuses_to_link_to_a_real_login(baby_set):
    auth_service.create_user("e@example.com", "password123", "Elora Christine Bailey")
    with pytest.raises(ValueError):
        baby_member.ensure_baby_member()


def test_backup_snapshot_has_no_password_hashes(baby_set):
    snap = baby_member.backup_snapshot()
    assert snap["baby_profile"]["name"] and snap["contact"]
    assert all("hashed_password" not in u for u in snap["users"])


# -- ml / oz ----------------------------------------------------------------------------


def test_ml_is_kept_exactly_and_converted_only_for_display(anna):
    e = baby.add_entry(anna, "feed", side="bottle", ml=83, milk="formula", outcome="finished", now=NOW)
    assert e["ml"] == 83 and e["unit"] == "ml" and e["oz"] == pytest.approx(83 / baby.ML_PER_OZ, abs=0)
    row = baby.list_entries("Anna")["entries"][0]
    assert "2.81 oz" in row["label"]  # family unit is oz by default
    baby_profile.update(anna, {"feed_unit": "ml"})
    row = baby.list_entries("Anna")["entries"][0]
    assert "83 ml" in row["label"] and row["amount_text"] == "83 ml"  # the typed number, not a rounded round-trip


def test_oz_rows_stay_as_they_were_and_show_in_ml(anna):
    e = baby.add_entry(anna, "feed", side="bottle", oz=3, milk="formula", outcome="finished", now=NOW)
    assert e["oz"] == 3 and "ml" not in e
    baby_profile.update(anna, {"feed_unit": "ml"})
    assert "89 ml" in baby.list_entries("Anna")["entries"][0]["label"]
    baby_profile.update(anna, {"feed_unit": "oz"})
    assert "3 oz" in baby.list_entries("Anna")["entries"][0]["label"]


def test_unit_is_family_wide_and_validated(anna):
    assert baby.family_unit() == "oz"
    baby_profile.update(anna, {"feed_unit": "ml"})
    assert baby.family_unit() == "ml" and baby_profile.get()["feed_unit"] == "ml"
    with pytest.raises(ValueError):
        baby_profile.update(anna, {"feed_unit": "cups"})


def test_totals_pump_and_left_over_follow_the_unit(anna):
    baby.add_entry(anna, "pump", side="both", ml=120, now=NOW)
    baby.add_entry(anna, "feed", side="bottle", ml=90, left_ml=15, outcome="left_some", milk="formula", now=NOW)
    baby_profile.update(anna, {"feed_unit": "ml"})
    s = baby.summary("Anna", NOW)
    assert s["unit"] == "ml" and s["pumped_today_text"] == "120 ml"
    feed = next(r for r in baby.list_entries("Anna")["entries"] if r["kind"] == "feed")
    assert "90 ml" in feed["label"] and "15 ml left" in feed["label"]
    baby_profile.update(anna, {"feed_unit": "oz"})
    assert baby.summary("Anna", NOW)["pumped_today_text"] == "4.1 oz"


def test_edit_replaces_amount_in_both_units(anna):
    e = baby.add_entry(anna, "feed", side="bottle", ml=60, milk="formula", outcome="finished", now=NOW)
    e = baby.edit_entry(anna, e["id"], oz=4)
    assert e["oz"] == 4 and "ml" not in e and e["unit"] == "oz"
    e = baby.edit_entry(anna, e["id"], ml=100)
    assert e["ml"] == 100 and e["oz"] == pytest.approx(100 / baby.ML_PER_OZ)


def test_timer_stop_and_mcp_take_ml(anna):
    baby.feed_timer_start(anna, type="bottle", timer_id="timerone1", now=NOW)
    r = baby.feed_timer_stop(anna, outcome="finished", ml=75, milk="formula", timer_id="timerone1", now=NOW)
    assert r["entry"]["ml"] == 75
    out = execute("log_feed", {"side": "bottle", "ml": 45, "milk": "formula", "outcome": "finished"}, anna)
    assert out["ml"] == 45
    out = execute("log_pump", {"ml": 30}, anna)
    assert out["ml"] == 30
    execute("update_baby_profile", {"feed_unit": "ml"}, anna)
    assert baby.family_unit() == "ml"
