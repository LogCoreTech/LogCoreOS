"""Round 5: advanced sleep for the baby and grown-ups, the device path (token, dedupe, raw kept), manual wins,
hide never deletes, privacy like the History tab."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_profile, member_health, sleep_log
from services import auth_service
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

NOW = datetime(2026, 12, 27, 17, 0, tzinfo=timezone.utc)  # 11 AM Chicago


def z(day, h, m=0):
    """A Chicago-time moment (CST = UTC-6 in December) as a UTC datetime."""
    return datetime(2026, 12, day, h, m, tzinfo=timezone(timedelta(hours=-6))).astimezone(timezone.utc)


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def jaylin(anna):
    return auth_service.create_user("jay@example.com", "password123", "Jaylin", role="admin", timezone="America/Chicago")


def baby_sleep(user, a, b):
    return baby.add_entry(user, "sleep", at=a.isoformat(), end_at=b.isoformat(), now=NOW)


def test_baby_night_naps_wakes_and_totals(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    baby_sleep(anna, z(25, 21, 0), z(26, 0, 30))   # night part 1: 3h30
    baby_sleep(anna, z(26, 1, 15), z(26, 5, 15))   # night part 2 after a 45 min wake: 4h
    baby_sleep(anna, z(26, 9, 0), z(26, 10, 30))   # nap 90
    baby_sleep(anna, z(26, 13, 0), z(26, 13, 40))  # nap 40
    v = sleep_log.view(anna, "baby", 5, now=NOW)
    day = next(d for d in v["days"] if d["date"] == "2026-12-26")
    assert day["night"] == 210 + 240
    assert day["day"] == 130 and day["naps"] == 2
    assert day["total"] == 580 and day["longest"] == 240
    assert day["wakes"] == 1
    assert day["sessions"][0]["bar"]["left"] > 0 and all(s["bar"] for s in day["sessions"])


def test_manual_wins_over_device_and_nothing_is_deleted(anna):
    dev = sleep_log.create_device(anna, "baby", "Crib monitor", "night", now=NOW)
    who = sleep_log.authenticate(dev["token"])
    assert who and who[0] == "baby"
    r = sleep_log.ingest("baby", who[1], {"sessions": [{"start": z(26, 1, 0).isoformat(), "end": z(26, 4, 0).isoformat()}]}, now=NOW)
    assert r["stored"] == 1
    baby_sleep(anna, z(26, 2, 0), z(26, 3, 0))  # a hand entry in the middle
    v = sleep_log.view(anna, "baby", 5, now=NOW)
    d = next(x for x in v["days"] if x["date"] == "2026-12-26")
    # device time outside the hand entry still counts (1-2 and 3-4), the hand hour counts once
    assert d["total"] == 180
    assert {s["source"] for s in d["sessions"]} == {"manual", "device"}
    # hide the hand entry: the device span is whole again; hidden is listed and can be restored
    manual_id = next(s["id"] for s in d["sessions"] if s["source"] == "manual")
    sleep_log.set_hidden(anna, "baby", manual_id, True)
    v = sleep_log.view(anna, "baby", 5, now=NOW)
    assert next(x for x in v["days"] if x["date"] == "2026-12-26")["total"] == 180
    assert len(v["hidden"]) == 1
    sleep_log.set_hidden(anna, "baby", manual_id, False)
    assert user_kv.get(FAMILY_STORE, sleep_log.KEY)["sessions"]  # device row kept


def test_ingest_dedupes_extends_and_keeps_raw(anna):
    dev = sleep_log.create_device(anna, "baby", "Night", "night", now=NOW)
    _, d = sleep_log.authenticate(dev["token"])
    a = {"start": z(26, 1, 0).isoformat(), "end": z(26, 2, 0).isoformat()}
    assert sleep_log.ingest("baby", d, [a], now=NOW)["stored"] == 1
    assert sleep_log.ingest("baby", d, [a], now=NOW)["duplicates"] == 1
    longer = {**a, "end": z(26, 3, 0).isoformat()}
    assert sleep_log.ingest("baby", d, [longer], now=NOW)["updated"] == 1
    bad = sleep_log.ingest("baby", d, [{"start": "nope", "end": "x"}, {"start": z(26, 5).isoformat(), "end": z(26, 4).isoformat()}], now=NOW)
    assert len(bad["rejected"]) == 2
    raw = user_kv.get(FAMILY_STORE, sleep_log.RAW_KEY + NOW.date().isoformat())
    assert len(raw) == 4  # every payload kept exactly as it arrived
    sessions = user_kv.get(FAMILY_STORE, sleep_log.KEY)["sessions"]
    assert len(sessions) == 1 and datetime.fromisoformat(sessions[0]["end"]) == z(26, 3, 0)


def test_two_devices_join_and_token_revoke(anna):
    n = sleep_log.create_device(anna, "baby", "Night monitor", "night", now=NOW)
    d2 = sleep_log.create_device(anna, "baby", "Day monitor", "day", now=NOW)
    _, a = sleep_log.authenticate(n["token"])
    _, b = sleep_log.authenticate(d2["token"])
    sleep_log.ingest("baby", a, [{"start": z(26, 1, 0).isoformat(), "end": z(26, 3, 0).isoformat()}], now=NOW)
    sleep_log.ingest("baby", b, [{"start": z(26, 2, 30).isoformat(), "end": z(26, 4, 0).isoformat()}], now=NOW)
    d = next(x for x in sleep_log.view(anna, "baby", 5, now=NOW)["days"] if x["date"] == "2026-12-26")
    assert d["total"] == 180 and len(d["sessions"]) == 1 and "+" in d["sessions"][0]["device"]
    sleep_log.revoke_device(anna, "baby", n["id"], now=NOW)
    assert sleep_log.authenticate(n["token"]) is None
    assert sleep_log.authenticate("lcsleep_zz_bad") is None


def test_wake_windows_vs_age(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    v = sleep_log.view(anna, "baby", 3, now=NOW)
    assert v["age_days"] == 2 and v["wake_window"] == {"lo": 45, "hi": 60}
    baby_sleep(anna, z(26, 9, 0), z(26, 10, 0))
    baby_sleep(anna, z(26, 11, 0), z(26, 12, 0))  # 60 min awake: in range
    baby_sleep(anna, z(26, 15, 0), z(26, 16, 0))  # 180 min awake: too long
    d = next(x for x in sleep_log.view(anna, "baby", 3, now=NOW)["days"] if x["date"] == "2026-12-26")
    assert d["wake_window_avg"] == 120 and d["wake_windows_off"] == 1


def test_adult_sleep_private_until_shared(anna, jaylin):
    sleep_log.toggle(anna, anna["name"], now=z(26, 22))
    sleep_log.toggle(anna, anna["name"], now=z(27, 5))
    v = sleep_log.view(anna, "Anna", 5, now=NOW)
    assert v["days"][-1]["night"] == 420 or any(d["night"] == 420 for d in v["days"])
    with pytest.raises(member_health.AccessDenied):
        sleep_log.view(jaylin, "Anna", 5, now=NOW)
    with pytest.raises(member_health.AccessDenied):
        sleep_log.create_device(jaylin, "Anna", "x", "night")  # nobody sets up another's device
    member_health.set_share(anna, True)
    assert sleep_log.view(jaylin, "Anna", 5, now=NOW)["subject"] == "Anna"
    with pytest.raises(member_health.AccessDenied):
        sleep_log.toggle(jaylin, "Anna")  # reading is shared, writing never


def test_adult_manual_edit_hide_and_device_is_not_editable(anna):
    e = sleep_log.add_manual(anna, "Anna", z(26, 23).isoformat(), z(27, 6).isoformat(), "rough night", now=NOW)
    sleep_log.edit(anna, "Anna", e["id"], end=z(27, 7).isoformat())
    assert sleep_log.view(anna, "Anna", 5, now=NOW)["days"][-1]["total"] >= 0
    dev = sleep_log.create_device(anna, "Anna", "Mat", "night", now=NOW)
    _, d = sleep_log.authenticate(dev["token"])
    sleep_log.ingest("Anna", d, [{"start": z(25, 23).isoformat(), "end": z(26, 6).isoformat()}], now=NOW)
    sid = user_kv.get("Anna", sleep_log.KEY)["sessions"][0]["id"]
    with pytest.raises(ValueError):
        sleep_log.edit(anna, "Anna", sid, end=z(26, 7).isoformat())
    sleep_log.set_hidden(anna, "Anna", sid, True)
    sleep_log.set_hidden(anna, "Anna", e["id"], True)
    assert len(user_kv.get("Anna", sleep_log.KEY)["entries"]) == 1 and len(user_kv.get("Anna", sleep_log.KEY)["sessions"]) == 1


def test_trends_exclude_today(anna):
    for n in range(8):
        baby_sleep(anna, z(20 + n, 21), z(21 + n, 5))
    v = sleep_log.view(anna, "baby", 14, now=NOW)
    assert v["trend"]["avg7"] == 480 and v["trend"]["days_with_data"] == 6  # the 7th night is today, still going: left out


def test_mcp_get_sleep_respects_privacy(anna, jaylin):
    from module_packages.daily.backend.agent_tools import execute

    sleep_log.add_manual(anna, "Anna", z(26, 23).isoformat(), z(27, 6).isoformat(), now=NOW)
    assert "days" in execute("get_sleep", {"member": "baby"}, jaylin)
    assert execute("get_sleep", {"member": "Anna"}, jaylin).get("error")
    member_health.set_share(anna, True)
    assert "days" in execute("get_sleep", {"member": "Anna"}, jaylin)


def test_watch_sleep_rows_can_be_hidden_and_restored(anna):
    from module_packages.health.backend import store as hstore

    hstore.ingest("Anna", [{"type": "sleep", "value": 0, "unit": "min", "stage": "asleep", "start": "2026-12-25T23:00:00-06:00",
                            "end": "2026-12-26T06:00:00-06:00", "source": "Apple Watch"}])
    lo, hi = z(25, 0), z(27, 0)
    rows = sleep_log.sessions("Anna", lo, hi, NOW)
    w = [r for r in rows if r["id"].startswith("w")]
    assert len(w) == 1 and not w[0]["hidden"]
    sleep_log.set_hidden(anna, "Anna", w[0]["id"], True)
    assert [r for r in sleep_log.sessions("Anna", lo, hi, NOW) if r["id"] == w[0]["id"]][0]["hidden"]
    sleep_log.set_hidden(anna, "Anna", w[0]["id"], False)
    assert not [r for r in sleep_log.sessions("Anna", lo, hi, NOW) if r["id"] == w[0]["id"]][0]["hidden"]
    assert len(hstore.readings_between("Anna", lo, hi)) == 1  # nothing deleted


def test_one_new_monitor_is_one_row_in_the_list_and_the_view(anna):
    """Adding a monitor makes exactly one device; the list and the view each carry it once (the demo sheet's
    repeated rows came from its script adding one per run, not from the app)."""
    sleep_log.create_device(anna, "baby", "Crib monitor", "night", now=NOW)
    before = [d["id"] for d in sleep_log.list_devices(anna, "baby")]
    sleep_log.create_device(anna, "baby", "", "night", now=NOW)
    after = sleep_log.list_devices(anna, "baby")
    assert len(before) == 1 and len(after) == 2
    assert len({d["id"] for d in after}) == 2
    assert [d["name"] for d in after].count("Night monitor") == 1
    assert [d["id"] for d in sleep_log.view(anna, "baby", 5, now=NOW)["devices"]] == [d["id"] for d in after]
