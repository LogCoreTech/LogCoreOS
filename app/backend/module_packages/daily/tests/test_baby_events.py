"""Breathing / color events, oxygen + heart-rate readings and hospital stays (owner 2026-12-30):
validation, the plain 'ask her doctor' line, edit, hide + restore (never delete), the timeline,
the feed-minutes auto-fill, the MCP tools and the routes. Plain facts only: no advice."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_health, baby_medical, router
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

NOW = datetime(2026, 12, 31, 3, 0, tzinfo=timezone.utc)  # 9:00 PM in Chicago


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def guest(brain):
    g = auth_service.create_user("g@example.com", "password123", "Gus")
    g["feature_role"] = "guest"
    return g


def _ev(anna, **kw):
    kw.setdefault("at", "2026-12-30T19:00")
    return baby_medical.log_breathing_event(anna, now=NOW, **kw)


# -- breathing / color event --------------------------------------------------------------


def test_event_full_record(anna):
    r = _ev(anna, duration_s=5, repeats=4, gap_s=120, lowest_spo2=78, heart_rate=150, color="pale", tone="limp",
            responsive=False, breathing="paused", actions=["stimulation", "Back blows", "called 911", "stimulation"],
            recovery_s=20, state_after="sleepy", minutes_since_feed=10, spit_up=False, source="owlet", note="after a feed")
    assert r["type"] == "breathing_event" and r["repeats"] == 4 and r["lowest_spo2"] == 78
    assert r["actions"] == ["stimulation", "back_blows", "called_911"]  # canonical, no duplicates
    assert r["responsive"] is False and r["spit_up"] is False and r["source"] == "owlet"
    assert r["flagged"] is True and r["ask_doctor"] == "Ask her doctor."
    assert r["at"] == "2026-12-31T01:00:00+00:00"


def test_event_defaults_and_unknowns(anna):
    r = _ev(anna)
    assert r["repeats"] == 1 and r["color"] == "normal" and r["tone"] == "normal" and r["breathing"] == "normal"
    assert r["responsive"] is None and r["spit_up"] is None and r["flagged"] is False and "ask_doctor" not in r


@pytest.mark.parametrize("kw", [{"lowest_spo2": 89}, {"color": "pale"}, {"color": "blue"}, {"color": "gray"},
                                {"tone": "limp"}, {"responsive": False}, {"responsive": "no"}])
def test_event_ask_her_doctor_triggers(anna, kw):
    r = _ev(anna, **kw)
    assert r["flagged"] is True and "Ask her doctor" in r["ask_doctor"]


@pytest.mark.parametrize("kw", [{"lowest_spo2": 90}, {"lowest_spo2": 97, "tone": "stiff"}, {"responsive": True}, {"breathing": "paused"}])
def test_event_no_flag_otherwise(anna, kw):
    assert _ev(anna, **kw)["flagged"] is False


@pytest.mark.parametrize("kw", [{"color": "green"}, {"tone": "floppy"}, {"breathing": "loud"}, {"state_after": "angry"},
                                {"source": "neighbor"}, {"actions": ["hugs"]}, {"lowest_spo2": 120}, {"lowest_spo2": -3},
                                {"repeats": 0}, {"duration_s": -1}, {"responsive": "maybe"}, {"note": "SSN 123-45-6789"}])
def test_event_validation(anna, kw):
    with pytest.raises(ValueError):
        _ev(anna, **kw)


def test_event_minutes_since_feed_auto_and_editable(anna):
    baby.add_entry(anna, "feed", at="2026-12-30T18:30", side="breast", minutes=10, now=NOW)
    r = _ev(anna)  # 7:00 PM, last feed 6:30 PM
    assert r["minutes_since_feed"] == 30 and r["minutes_since_feed_auto"] is True
    given = _ev(anna, minutes_since_feed=5)
    assert given["minutes_since_feed"] == 5 and "minutes_since_feed_auto" not in given
    e = baby_health.edit_record(anna, r["id"], minutes_since_feed=12)
    assert e["minutes_since_feed"] == 12 and "minutes_since_feed_auto" not in e
    none = baby_medical.log_breathing_event(anna, at="2026-12-29T01:00", now=NOW)  # no feed before it
    assert none["minutes_since_feed"] is None


def test_event_edit_recomputes_flag_and_validates(anna):
    r = _ev(anna, lowest_spo2=78, color="pale")
    e = baby_health.edit_record(anna, r["id"], lowest_spo2=95, color="normal")
    assert e["flagged"] is False
    e = baby_health.edit_record(anna, r["id"], tone="limp", actions=["cpr"], responsive="no")
    assert e["flagged"] is True and e["actions"] == ["cpr"] and e["responsive"] is False
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, r["id"], color="purple")
    assert baby_health.edit_record(anna, r["id"], note="x")["tone"] == "limp"  # a note edit keeps the rest


def test_event_hide_restore_never_deleted(anna):
    r = _ev(anna, color="blue")
    baby_health.set_hidden(anna, r["id"])
    assert r["id"] not in {x["id"] for x in baby_medical.timeline("Anna")["rows"]}
    hidden = {x["id"]: x for x in baby_medical.timeline("Anna", include_hidden=True)["rows"]}
    assert hidden[r["id"]]["hidden"] is True
    baby_health.set_hidden(anna, r["id"], False)
    assert r["id"] in {x["id"] for x in baby_medical.timeline("Anna")["rows"]}


def test_event_on_timeline_with_plain_line(anna):
    r = _ev(anna, lowest_spo2=78, duration_s=5, repeats=3, color="pale", actions=["stimulation"], source="owlet", note="long note")
    row = next(x for x in baby_medical.timeline("Anna", kinds=["breathing_event"])["rows"] if x["id"] == r["id"])
    assert row["title"] == "Breathing / color event" and "oxygen 78%" in row["value"] and "3 times" in row["value"]
    assert row["flag"] is True and row["ask_doctor"] == "Ask her doctor." and "long note" in row["detail"]
    assert "color pale" in row["detail"] and "stimulation" in row["detail"] and row["rec"]["lowest_spo2"] == 78
    assert baby_medical.timeline("Anna", kinds=["lab"])["rows"] == []


def test_guest_cannot_write(guest):
    with pytest.raises(Exception):
        baby_medical.log_breathing_event(guest, now=NOW)


# -- readings -----------------------------------------------------------------------------


def test_reading_oxygen_and_heart_rate(anna):
    o = baby_medical.log_vital_reading(anna, 97, at="2026-12-30T20:00", now=NOW)
    assert o["metric"] == "oxygen" and o["unit"] == "%" and o["source"] == "owlet" and o["flagged"] is False
    h = baby_medical.log_vital_reading(anna, 148, metric="heart rate", source="hospital monitor", now=NOW)
    assert h["metric"] == "heart_rate" and h["unit"] == "bpm" and h["source"] == "hospital_monitor"
    low = baby_medical.log_vital_reading(anna, 84, now=NOW)
    assert low["flagged"] is True and low["ask_doctor"] == "Ask her doctor."
    assert baby_medical.log_vital_reading(anna, 160, metric="heart_rate", now=NOW)["flagged"] is False  # no heart-rate rule
    rows = baby_medical.timeline("Anna", kinds=["vital_reading"])["rows"]
    assert {x["metric"] for x in rows} == {"oxygen", "heart_rate"} and any(x["flag"] for x in rows)
    assert next(x for x in rows if x["id"] == o["id"])["value"] == "97 %"


@pytest.mark.parametrize("kw", [{"value": ""}, {"value": 0}, {"value": 140}, {"value": 95, "metric": "mood"},
                                {"value": 95, "source": "guess"}])
def test_reading_validation(anna, kw):
    with pytest.raises(ValueError):
        baby_medical.log_vital_reading(anna, kw.pop("value"), now=NOW, **kw)


def test_reading_edit_hide_restore(anna):
    r = baby_medical.log_vital_reading(anna, 97, now=NOW)
    e = baby_health.edit_record(anna, r["id"], value=82)
    assert e["value"] == 82 and e["flagged"] is True
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, r["id"], value=500)
    baby_health.set_hidden(anna, r["id"])
    assert r["id"] not in {x["id"] for x in baby_medical.timeline("Anna")["rows"]}
    baby_health.set_hidden(anna, r["id"], False)
    assert r["id"] in {x["id"] for x in baby_medical.timeline("Anna")["rows"]}


# -- hospital stay ------------------------------------------------------------------------


def test_stay_links_existing_records(anna):
    lab = baby_medical.log_lab(anna, "glucose", "90", now=NOW)
    appt = baby_health.add_appointment(anna, "2026-12-30T21:00", "ER", "Dr. Lee", [], "", now=NOW)
    s = baby_medical.log_hospital_stay(anna, "ER visit", place="Children's ER", unit="Bay 4", reason="oxygen alarm",
                                       tests=["glucose", "chest x-ray"], test_ids=[lab["id"]], doctors=["Dr. Lee"],
                                       said="observing", discharge_instructions="none yet", follow_ups="pediatrician in 2 days",
                                       linked_ids=[appt["id"]], note="moved from b465339963", now=NOW)
    assert s["type"] == "hospital_stay" and s["stay_type"] == "er_visit" and s["follow_ups"] == ["pediatrician in 2 days"]
    row = next(x for x in baby_medical.timeline("Anna", kinds=["hospital_stay"])["rows"] if x["id"] == s["id"])
    assert row["title"] == "ER visit" and row["value"] == "Children's ER" and set(row["links"]) == {lab["id"], appt["id"]}
    assert "glucose" in row["detail"] and "moved from" in row["detail"]
    e = baby_health.edit_record(anna, s["id"], stay_type="admission", doctors=["Dr. Lee", "Dr. Park"])
    assert e["stay_type"] == "admission" and e["doctors"] == ["Dr. Lee", "Dr. Park"]


def test_stay_validation(anna):
    with pytest.raises(ValueError):
        baby_medical.log_hospital_stay(anna, "er_visit", now=NOW)  # no place or reason
    with pytest.raises(ValueError):
        baby_medical.log_hospital_stay(anna, "clinic", place="x", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_hospital_stay(anna, "er_visit", place="x", linked_ids=["nope"], now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_hospital_stay(anna, "er_visit", place="x", note="123-45-6789", now=NOW)


def test_stay_hide_restore_and_linked_stay_untouched(anna):
    lab = baby_medical.log_lab(anna, "glucose", "90", now=NOW)
    s = baby_medical.log_hospital_stay(anna, place="ER", test_ids=[lab["id"]], now=NOW)
    baby_health.set_hidden(anna, s["id"])
    ids = {x["id"] for x in baby_medical.timeline("Anna")["rows"]}
    assert s["id"] not in ids and lab["id"] in ids  # the lab stays on its own
    baby_health.set_hidden(anna, s["id"], False)
    assert s["id"] in {x["id"] for x in baby_medical.timeline("Anna")["rows"]}


# -- tools and routes ---------------------------------------------------------------------


def test_mcp_tools_registered_and_writing(anna):
    names = {t["name"] for t in TOOL_SCHEMAS}
    new = ["log_baby_breathing_event", "log_baby_vital_reading", "log_baby_hospital_stay"]
    for n in new:
        assert n in names and n in MODULE.owned_agent_tools
        assert n not in READ_TOOLS and n not in MODULE.read_only_agent_tools
    for t in TOOL_SCHEMAS:
        if t["name"] in new:
            assert "at" in t["input_schema"]["properties"]
    ev = execute("log_baby_breathing_event", {"at": "2026-12-30T19:00", "lowest_spo2": 78, "color": "pale", "actions": ["stimulation"], "now": "x"}, anna)
    assert ev["flagged"] is True and ev["ask_doctor"]
    assert execute("log_baby_breathing_event", {"color": "mauve"}, anna)["error"]
    rd = execute("log_baby_vital_reading", {"value": 96, "source": "owlet"}, anna)
    assert rd["metric"] == "oxygen"
    st = execute("log_baby_hospital_stay", {"place": "ER", "linked_ids": [ev["id"]]}, anna)
    assert st["linked_ids"] == [ev["id"]]
    assert execute("edit_baby_health_record", {"id": ev["id"], "color": "normal", "tone": "normal", "lowest_spo2": 95}, anna)["flagged"] is False
    assert execute("hide_baby_health_record", {"id": ev["id"]}, anna)["hidden"] is True
    assert execute("hide_baby_health_record", {"id": ev["id"], "restore": True}, anna)["hidden"] is False
    kinds = {r["kind"] for r in execute("get_baby_timeline", {}, anna)["rows"]}
    assert {"vital_reading", "hospital_stay"} <= kinds
    assert {r["type"] for r in execute("get_baby_health_log", {"type": "breathing_event"}, anna)["records"]} == {"breathing_event"}


def test_routes_accept_the_new_kinds():
    assert {"breathing-event", "reading", "hospital-stay"} <= set(router._LOGGERS)
