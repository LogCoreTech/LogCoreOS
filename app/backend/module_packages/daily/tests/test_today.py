"""Tests for the Today module: the chain's streak rule, focus, areas, the
2-minute list, settings, the MCP tools and the API."""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import service
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from services import auth_service, task_service

T = date(2026, 12, 23)


def iso(back: int) -> str:
    return (T - timedelta(days=back)).isoformat()


@pytest.fixture()
def user(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna Bailey", role="admin")


# -- streak rule (pure) --------------------------------------------------------


def s(done_days_back, start_back=13, today_done=False):
    done = {iso(b) for b in done_days_back}
    if today_done:
        done.add(T.isoformat())
    return service.streak_for(done, T - timedelta(days=start_back), T)


def test_all_days_done_counts_every_day():
    r = s(range(1, 8), start_back=7)
    assert r["streak"] == 7 and not r["at_risk"]


def test_today_pending_does_not_break_or_add():
    r = s(range(1, 6), start_back=5)
    assert r["streak"] == 5 and r["today_done"] is False and r["at_risk"] is False


def test_today_done_adds_one():
    assert s(range(1, 6), start_back=5, today_done=True)["streak"] == 6


def test_one_miss_is_forgiven():
    r = s([1, 2, 4, 5], start_back=5)  # day 3 missed
    assert r["streak"] == 4


def test_two_misses_in_a_row_reset_to_zero():
    r = s([1, 2, 5], start_back=5)  # days 3 and 4 missed
    assert r["streak"] == 2  # only the days after the double miss count
    r = s([5, 4], start_back=5)  # days 3,2,1 missed
    assert r["streak"] == 0


def test_miss_yesterday_with_today_pending_is_at_risk_not_reset():
    r = s([2, 3, 4], start_back=4)  # yesterday missed
    assert r["streak"] == 3 and r["at_risk"] is True


def test_yesterday_missed_then_today_missed_never_resets_until_day_ends():
    # day before yesterday done, yesterday missed, today pending -> still alive
    assert s([2], start_back=2)["streak"] == 1
    # two misses (yesterday and day before) -> reset
    assert s([3], start_back=3)["streak"] == 0


def test_streak_resumes_after_reset():
    r = s([1, 2], start_back=6)  # days 3-6 missed
    assert r["streak"] == 2


def test_nothing_before_start_counts_as_missed():
    r = s([0], start_back=0, today_done=True)
    assert r["streak"] == 1


# -- chain through the service ---------------------------------------------------


def test_fresh_chain_is_empty_with_default_items(user):
    c = service.list_chain("Anna Bailey", T)
    assert [i["label"] for i in c["items"]] == ["Workout", "Family prayer"]
    assert c["items"][1]["time"] == "8 PM"
    for i in c["items"]:
        assert i["streak"] == 0 and len(i["dots"]) == 14
        assert i["dots"][-1]["status"] == "today"
        assert all(d["status"] in ("none", "today") for d in i["dots"])  # no fake history


def test_check_off_and_uncheck(user):
    c = service.check_off("Anna Bailey", "workout", today=T)
    w = c["items"][0]
    assert w["streak"] == 1 and w["today_done"] and w["dots"][-1]["status"] == "yes"
    c = service.uncheck("Anna Bailey", "Workout", today=T)
    assert c["items"][0]["streak"] == 0 and c["items"][0]["dots"][-1]["status"] == "today"


def test_backfill_moves_start_and_dots_show_missed(user):
    service.check_off("Anna Bailey", "Workout", iso(5), today=T)
    service.check_off("Anna Bailey", "Workout", iso(3), today=T)
    w = service.list_chain("Anna Bailey", T)["items"][0]
    by = {d["date"]: d["status"] for d in w["dots"]}
    assert by[iso(5)] == "yes" and by[iso(4)] == "missed" and by[iso(6)] == "none"
    assert by[iso(2)] == "missed" and by[iso(1)] == "missed"  # two in a row after day 3
    assert w["streak"] == 0


def test_future_day_and_unknown_item_are_refused(user):
    with pytest.raises(ValueError):
        service.check_off("Anna Bailey", "Workout", (T + timedelta(days=1)).isoformat(), today=T)
    with pytest.raises(ValueError):
        service.check_off("Anna Bailey", "Juggling", today=T)


def test_chain_is_per_person(user):
    auth_service.create_user("bob@example.com", "password123", "Bob Jones")
    service.check_off("Anna Bailey", "Workout", today=T)
    assert service.list_chain("Bob Jones", T)["items"][0]["streak"] == 0


# -- focus ---------------------------------------------------------------------


def test_focus_set_get_complete(user):
    assert service.get_focus("Anna Bailey", T)["focus"] is None
    f = service.set_focus("Anna Bailey", "Workout", "20 min counts", T)["focus"]
    assert f["title"] == "Workout" and f["note"] == "20 min counts"
    done = service.complete_focus("Anna Bailey", T)
    assert done["focus"] is None and done["last_done"]["done_on"] == T.isoformat()
    # a focus named like a chain item checks it off
    assert service.list_chain("Anna Bailey", T)["items"][0]["today_done"] is True
    with pytest.raises(ValueError):
        service.complete_focus("Anna Bailey", T)
    with pytest.raises(ValueError):
        service.set_focus("Anna Bailey", "  ", "", T)


# -- areas ---------------------------------------------------------------------


def test_areas_default_and_touch_and_warning(user):
    a = service.list_areas("Anna Bailey", T)["areas"]
    assert [x["area"] for x in a] == service.DEFAULT_AREAS
    assert a[0]["last_touched"] is None and a[0]["warning"] == "nothing yet"
    service.touch_area("Anna Bailey", "faith", "read psalm", iso(9), T)
    service.touch_area("Anna Bailey", "Husband", "", iso(1), T)
    a = {x["area"]: x for x in service.list_areas("Anna Bailey", T)["areas"]}
    assert a["Faith"]["days_since"] == 9 and a["Faith"]["warning"] == "nothing in 9 days"
    assert a["Faith"]["last_note"] == "read psalm"
    assert a["Husband"]["warning"] is None and a["Husband"]["week"][-2]["status"] == "yes"
    assert len(a["Husband"]["week"]) == 7
    with pytest.raises(ValueError):
        service.touch_area("Anna Bailey", "Hobbies", today=T)


def test_areas_open_count_uses_task_category_and_tags(user):
    task_service.add_task("Anna Bailey", {"title": "Call Dad", "category": "Dad"})
    task_service.add_task("Anna Bailey", {"title": "Site visit", "tags": ["logcore"]})
    a = {x["area"]: x for x in service.list_areas("Anna Bailey", T)["areas"]}
    assert a["Dad"]["open"] == 1 and a["LogCore"]["open"] == 1 and a["Faith"]["open"] == 0


# -- 2 minutes and settings ------------------------------------------------------


def test_two_minute_no_duplicates(user):
    service.add_two_min("Anna Bailey", "Wipe the kitchen counters")
    items = service.add_two_min("Anna Bailey", "  wipe the Kitchen counters ")
    assert [i["text"].lower() for i in items].count("wipe the kitchen counters") == 1


def test_two_minute_list(user):
    items = service.list_two_min("Anna Bailey")
    assert [i["text"] for i in items] == service.DEFAULT_TWO_MIN
    items = service.add_two_min("Anna Bailey", "Stretch")
    assert items[-1]["text"] == "Stretch"
    items = service.remove_two_min("Anna Bailey", items[-1]["id"])
    assert len(items) == 3
    with pytest.raises(ValueError):
        service.remove_two_min("Anna Bailey", "nope")


def test_baby_date_is_a_setting_not_hardcoded(user):
    assert service.get_today("Anna Bailey", T)["days_to_baby"] is None
    service.set_settings("Anna Bailey", baby_due="2027-01-05", today=T)
    t = service.get_today("Anna Bailey", T)
    assert t["baby_due"] == "2027-01-05" and t["days_to_baby"] == 13
    service.set_settings("Anna Bailey", clear_baby_due=True, today=T)
    assert service.get_today("Anna Bailey", T)["days_to_baby"] is None
    with pytest.raises(ValueError):
        service.set_settings("Anna Bailey", baby_due="soon", today=T)


def test_settings_chain_items_keep_history(user):
    service.check_off("Anna Bailey", "Workout", today=T)
    service.set_settings(
        "Anna Bailey",
        chain_items=[{"label": "Workout"}, {"label": "Read", "time": "9 PM"}],
        today=T,
    )
    c = service.list_chain("Anna Bailey", T)["items"]
    assert [i["label"] for i in c] == ["Workout", "Read"]
    assert c[0]["streak"] == 1  # kept its history


# -- MCP tools ---------------------------------------------------------------------


def test_every_tool_has_a_schema_and_a_handler(user):
    from module_packages.daily.manifest import MODULE

    names = {t["name"] for t in TOOL_SCHEMAS}
    assert names == set(MODULE.owned_agent_tools)
    assert set(READ_TOOLS) == set(MODULE.read_only_agent_tools) <= names
    assert execute("not_mine", {}, user) is None


def test_tools_round_trip(user):
    u = {"name": "Anna Bailey"}
    assert execute("set_today_settings", {"baby_due": "2027-01-05"}, u)["baby_due"] == "2027-01-05"
    assert execute("check_off_chain", {"item": "Workout"}, u)["items"][0]["today_done"]
    assert not execute("uncheck_chain", {"item": "Workout"}, u)["items"][0]["today_done"]
    assert execute("set_focus", {"title": "Plan tomorrow"}, u)["focus"]["title"] == "Plan tomorrow"
    assert execute("get_focus", {}, u)["focus"]
    assert execute("complete_focus", {}, u)["focus"] is None
    assert execute("touch_area", {"area": "Mind", "note": "book"}, u)["areas"][4]["last_note"] == "book"
    assert len(execute("list_areas", {}, u)["areas"]) == 7
    assert execute("add_two_minute", {"text": "Water the plants"}, u)["items"][-1]["text"]
    assert len(execute("list_two_minute", {}, u)["items"]) == 4
    assert execute("remove_two_minute", {"id": "Water the plants"}, u)["items"]
    assert "streak" in execute("list_chain", {}, u)["items"][0]
    assert execute("get_today", {}, u)["next3"] == []
    assert execute("get_today_settings", {}, u)["areas"]
    assert "error" in execute("check_off_chain", {"item": "Nope"}, u)
    assert "error" in execute("touch_area", {"area": "Nope"}, u)


def test_tools_reach_the_agent_executor(user):
    from services.agent_service import _execute_tool

    out = _execute_tool("list_chain", {}, user)
    assert "items" in (out if isinstance(out, dict) else __import__("json").loads(out))
