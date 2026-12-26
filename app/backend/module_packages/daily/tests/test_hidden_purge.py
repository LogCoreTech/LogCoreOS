"""Hidden rows are deleted for good 30 days after hiding (retention.py), and an unset feed unit means ml."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_health, baby_profile, retention
from services import auth_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

NOW = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


def _feed(anna):
    return baby.add_entry(anna, "feed", side="bottle", ml=60, milk="formula", outcome="finished", now=NOW)


def _ids():
    return {e["id"] for e in baby._load()}


def _age(entry_id, days):
    """Pretend the entry was hidden `days` ago (or, days=None, hidden before the stamp existed)."""
    def mutate(cur):
        for e in cur["entries"]:
            if e["id"] == entry_id:
                if days is None:
                    e.pop("hidden_at", None)
                else:
                    e["hidden_at"] = (NOW - timedelta(days=days)).isoformat()
        return cur
    user_kv.update(FAMILY_STORE, baby.KEY, mutate, {"entries": []})


def test_hiding_stamps_and_restoring_clears(anna):
    e = _feed(anna)
    h = baby.set_hidden(anna, e["id"], True)
    assert h["hidden"] and h["hidden_at"]
    r = baby.set_hidden(anna, e["id"], False)
    assert not r["hidden"] and "hidden_at" not in r


def test_hidden_over_30_days_is_purged(anna):
    e = _feed(anna)
    baby.set_hidden(anna, e["id"], True)
    _age(e["id"], 31)
    assert retention.purge_hidden(NOW)["baby_log"] == 1
    assert e["id"] not in _ids()


def test_hidden_under_30_days_is_kept(anna):
    e = _feed(anna)
    baby.set_hidden(anna, e["id"], True)
    _age(e["id"], 29)
    assert retention.purge_hidden(NOW)["baby_log"] == 0
    assert e["id"] in _ids()


def test_restored_entry_is_never_purged(anna):
    e = _feed(anna)
    baby.set_hidden(anna, e["id"], True)
    _age(e["id"], 40)
    baby.set_hidden(anna, e["id"], False)
    retention.purge_hidden(NOW + timedelta(days=100))
    assert e["id"] in _ids()


def test_hidden_before_the_stamp_existed_gets_its_clock_started_not_purged(anna):
    e = _feed(anna)
    baby.set_hidden(anna, e["id"], True)
    _age(e["id"], None)  # an old hidden row: hidden: true, no hidden_at
    assert retention.purge_hidden(NOW)["baby_log"] == 0
    assert e["id"] in _ids()
    row = next(x for x in baby._load() if x["id"] == e["id"])
    assert row["hidden_at"] == NOW.isoformat()
    assert retention.purge_hidden(NOW + timedelta(days=29))["baby_log"] == 0  # clock runs from NOW
    assert retention.purge_hidden(NOW + timedelta(days=31))["baby_log"] == 1


def test_unhidden_entries_untouched(anna):
    e = _feed(anna)
    retention.purge_hidden(NOW + timedelta(days=500))
    assert e["id"] in _ids()


def test_baby_health_records_follow_the_same_rule(anna):
    keep = baby_health.log_temp(anna, 98.6, "F", now=NOW)
    gone = baby_health.log_temp(anna, 99.1, "F", now=NOW)
    baby_health.set_hidden(anna, keep["id"], True)
    baby_health.set_hidden(anna, gone["id"], True)

    def age(cur):
        for r in cur["records"]:
            r["hidden_at"] = (NOW - timedelta(days=(31 if r["id"] == gone["id"] else 5))).isoformat()
        return cur
    user_kv.update(FAMILY_STORE, baby_health.KEY, age, {"records": []})
    assert retention.purge_hidden(NOW)["baby_health"] == 1
    ids = {r["id"] for r in baby_health._load()}
    assert keep["id"] in ids and gone["id"] not in ids


def test_unset_feed_unit_is_ml_and_oz_stays_a_choice(anna):
    assert baby.family_unit() == "ml"
    baby_profile.update(anna, {"feed_unit": "oz"})
    assert baby.family_unit() == "oz"
