"""Body record: catalog, metrics (range flag, trend), workouts (chain tick), program, privacy, MCP tools."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import body_catalog, body_record, member_health, service
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

NOW = datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc)


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def jaylin(anna):
    return auth_service.create_user("jay@example.com", "password123", "Jaylin", role="admin", timezone="America/Chicago")


@pytest.fixture()
def guest(anna):
    g = auth_service.create_user("g@example.com", "password123", "Gus")
    g["feature_role"] = "guest"
    return g


def test_catalog_has_about_120_unique_entries_all_self_reported():
    assert 100 <= len(body_catalog.CATALOG) <= 160
    assert {c["source"] for c in body_catalog.CATALOG} == {"self-reported"}
    assert all(c["group"] in body_catalog.GROUPS for c in body_catalog.CATALOG)


def test_log_metric_latest_trend_and_range_flag(anna):
    body_record.log_metric(anna, None, "a1c", 5.2, at="2026-11-01T08:00", now=NOW)
    body_record.log_metric(anna, None, "a1c", 5.9, at="2026-12-01T08:00", now=NOW)
    r = body_record.log_metric(anna, None, "weight", 180, now=NOW)
    assert r["flag"] is False and r["source"] == "self-reported"
    out = body_record.get_metrics(anna)
    a1c = next(i for g in out["groups"] for i in g["items"] if i["metric"] == "a1c")
    assert a1c["value"] == 5.9 and [p["value"] for p in a1c["trend"]] == [5.2, 5.9]
    assert a1c["flag"] is True and "Ask your doctor" in a1c["ask_doctor"]
    assert out["flagged"] == 1 and "diagnosis" in out["note"].lower()
    assert [g["group"] for g in out["groups"]] == ["Body", "Blood sugar"]


def test_printed_range_wins_over_typical(anna):
    ok = body_record.log_metric(anna, None, "a1c", 5.9, range_low=4.0, range_high=6.5, now=NOW)
    assert ok["flag"] is False and ok["range_kind"] == "printed"
    bad = body_record.log_metric(anna, None, "weight", 300, range_low=120, range_high=200, now=NOW)
    assert bad["flag"] is True


def test_bad_values_refused(anna):
    for args in (("nope", 1), ("a1c", "abc"), ("a1c", None)):
        with pytest.raises(ValueError):
            body_record.log_metric(anna, None, *args, now=NOW)
    with pytest.raises(ValueError):
        body_record.log_metric(anna, None, "a1c", 5, source="guess", now=NOW)
    with pytest.raises(ValueError):
        body_record.log_metric(anna, "baby", "weight", 9, now=NOW)


def test_metric_is_on_the_health_timeline_and_editable_and_hideable(anna):
    r = body_record.log_metric(anna, None, "a1c", 5.2, now=NOW)
    rows = member_health.timeline(anna, None, ["metric"])["rows"]
    assert rows[0]["title"] == "A1C" and rows[0]["value"] == "5.2 %" and rows[0]["flag"] is False
    member_health.edit_record(anna, r["id"], None, value="6.0")
    assert member_health.timeline(anna, None, ["metric"])["rows"][0]["flag"] is True
    with pytest.raises(ValueError):
        member_health.edit_record(anna, r["id"], None, value="")
    member_health.set_hidden(anna, r["id"], None, True)
    assert body_record.get_metrics(anna)["total"] == 0


def test_custom_catalog_entry(anna):
    e = body_record.add_catalog_entry(anna, None, label="Neck strength", group="Body", unit="lb", low=10, high=90)
    assert e["key"] == "neck_strength" and e["custom"]
    with pytest.raises(ValueError):
        body_record.add_catalog_entry(anna, None, label="Neck strength")
    with pytest.raises(ValueError):
        body_record.add_catalog_entry(anna, None, key="weight", label="Weight")
    assert body_record.log_metric(anna, None, "neck_strength", 100, now=NOW)["flag"] is True
    assert any(c["key"] == "neck_strength" for c in body_record.catalog(anna)["items"])


def test_workout_ticks_chain_and_keeps_sets(anna):
    w = body_record.log_workout(anna, None, "Day A", [
        {"exercise": "Parallette push-up", "reps": 15, "rpe": 8},
        {"exercise": "Jump rope", "secs": 60}], now=NOW)
    assert w["finished"] and w["chain_ticked"]
    item = next(i for i in service.list_chain("Anna")["items"] if i["label"] == "Workout")
    assert item["today_done"] is True
    got = body_record.get_workouts(anna)
    assert got["total"] == 1 and len(got["workouts"][0]["sets"]) == 2
    assert {e["name"] for e in got["exercises"]} == {"Parallette push-up", "Jump rope"}


def test_unfinished_workout_does_not_tick(anna):
    w = body_record.log_workout(anna, None, "Half", [{"exercise": "Squat", "reps": 10}], finish=False, now=NOW)
    assert w["chain_ticked"] is False
    item = next(i for i in service.list_chain("Anna")["items"] if i["label"] == "Workout")
    assert item["today_done"] is False


def test_workout_validation(anna):
    for sets in ([], [{"exercise": "x"}], [{"reps": 5}], [{"exercise": "x", "rpe": 11}], [{"exercise": "x", "reps": -1}], ["bad"]):
        with pytest.raises(ValueError):
            body_record.log_workout(anna, None, "w", sets, now=NOW)


@pytest.fixture()
def anthony(anna):
    return auth_service.create_user("ant@example.com", "password123", "Anthony", role="admin", timezone="America/Chicago")


def test_program_is_only_on_anthonys_record(anna, anthony):
    other = body_record.get_program(anna)
    assert other["today"] is None and other["days"] == {}
    assert body_record.get_program(anna, "Anthony")["today"]


def test_program_day_and_chain_tick_use_the_local_date(anthony, monkeypatch):
    seen = []
    monkeypatch.setattr(service, "check_off", lambda user, item, day=None: seen.append(day))
    body_record.log_workout(anthony, None, "w", [{"exercise": "x", "reps": 5}], at="2026-12-28T20:00", now=NOW)
    assert seen == ["2026-12-28"]
    monkeypatch.setattr(auth_service, "today_for_user", lambda user: datetime(2026, 12, 27).date())
    assert body_record.get_program(anthony)["today"]["letter"] == "W"


def test_wrong_workout_can_be_hidden_and_restored(anna, guest):
    w = body_record.log_workout(anna, None, "w", [{"exercise": "x", "reps": 5}], now=NOW)
    with pytest.raises(member_health.AccessDenied):
        body_record.set_workout_hidden(guest, w["id"], "Anna")
    body_record.set_workout_hidden(anna, w["id"])
    assert body_record.get_workouts(anna)["total"] == 0
    assert body_record.get_workouts(anna, include_hidden=True)["total"] == 1
    body_record.set_workout_hidden(anna, w["id"], hidden=False)
    assert body_record.get_workouts(anna)["total"] == 1


def test_full_metrics_keep_every_point(anna):
    for i in range(65):
        body_record.log_metric(anna, None, "weight", 180 + i, now=NOW)
    assert len(body_record.get_metrics(anna)["groups"][0]["items"][0]["trend"]) == 60
    assert len(body_record.get_metrics(anna, full=True)["groups"][0]["items"][0]["trend"]) == 65


def test_program_has_jump_rope_and_today(anthony):
    anna = anthony
    p = body_record.get_program(anna, None, "2026-12-27")  # a Sunday
    assert p["today"]["letter"] == "W" and any(i["exercise"] == "Jump rope" for i in p["today"]["items"])
    assert body_record.get_program(anna, None, "2026-12-28")["today"]["letter"] == "A"


def test_privacy_guest_and_helper_cannot_reach(anna, guest):
    body_record.log_metric(anna, None, "weight", 180, now=NOW)
    body_record.log_workout(anna, None, "w", [{"exercise": "x", "reps": 5}], now=NOW)
    for fn, args in ((body_record.get_metrics, ()), (body_record.get_workouts, ()), (body_record.get_program, ()), (body_record.catalog, ())):
        with pytest.raises(member_health.AccessDenied):
            fn(guest, "Anna", *args)
    with pytest.raises(member_health.AccessDenied):
        body_record.log_metric(guest, "Anna", "weight", 1, now=NOW)
    with pytest.raises(member_health.AccessDenied):
        body_record.log_workout(guest, "Anna", "w", [{"exercise": "x", "reps": 5}], now=NOW)
    with pytest.raises(member_health.AccessDenied):
        body_record.add_catalog_entry(guest, "Anna", label="X")


def test_records_are_separate_per_person_and_spouse_entry_is_stamped(anna, jaylin):
    body_record.log_metric(anna, None, "weight", 180, now=NOW)
    assert body_record.get_metrics(jaylin)["total"] == 0  # her own record starts empty
    r = body_record.log_metric(jaylin, "Anna", "weight", 181, now=NOW)  # family-only app: parents share health records
    assert r["added_by"] == "Added by Jaylin"
    assert body_record.get_metrics(anna)["groups"][0]["items"][0]["count"] == 2
    # a workout for someone else never ticks MY chain
    w = body_record.log_workout(jaylin, "Anna", "w", [{"exercise": "x", "reps": 5}], now=NOW)
    assert w["chain_ticked"] is False


def test_mcp_tools_registered_and_work(anna, guest):
    names = {t["name"] for t in TOOL_SCHEMAS}
    new = {"log_metric", "get_metrics", "add_catalog_entry", "log_workout", "get_workouts", "get_program"}
    assert new <= names and new <= set(MODULE.owned_agent_tools)
    assert {"get_metrics", "get_workouts", "get_program"} <= set(READ_TOOLS) <= set(MODULE.read_only_agent_tools)
    assert not ({"log_metric", "log_workout", "add_catalog_entry"} & set(READ_TOOLS))
    assert execute("log_metric", {"metric": "resting_hr", "value": 110}, anna)["flag"] is True
    assert execute("get_metrics", {}, anna)["flagged"] == 1
    assert len(execute("get_metrics", {"catalog": True}, anna)["items"]) >= 100
    assert execute("add_catalog_entry", {"label": "Ankle mobility", "unit": "deg"}, anna)["key"] == "ankle_mobility"
    assert execute("log_workout", {"name": "A", "sets": [{"exercise": "Jump rope", "secs": 600}]}, anna)["chain_ticked"] is True
    assert execute("get_workouts", {}, anna)["total"] == 1
    assert execute("get_program", {}, anna)["days"] == {}
    assert execute("log_metric", {"metric": "zzz", "value": 1}, anna)["error"]
