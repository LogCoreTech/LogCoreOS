"""Time blocks, second round (2026-12-12): past midnight, start/end dates,
one-day changes, blocks on someone else's calendar, the work / house kinds,
events with a kind, and the AI/MCP write tools (through the real key check)."""

import json
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from module_packages.calendar.backend import agent_tools
from module_packages.calendar.backend import router as calendar
from module_packages.calendar.backend import time_blocks
from routers.auth.deps import require_api_key
from services import api_key_service, auth_service, mcp_service, mod_store_service
from services import rate_limiter as rl
from services import trash_service

MOM = {"name": "Mom", "role": "admin", "feature_role": "member"}
DAD = {"name": "Dad", "role": "member", "feature_role": "member"}
KID = {"name": "Kid", "role": "member", "feature_role": "kid"}

MON, TUE, WED, SAT, SUN = (
    date(2026, 12, 14),
    date(2026, 12, 15),
    date(2026, 12, 16),
    date(2026, 12, 19),
    date(2026, 12, 20),
)


@pytest.fixture(autouse=True)
def _clean_rate_limits():
    rl._hits.clear()
    yield
    rl._hits.clear()


def _add(user, title="Available", **extra):
    body = {
        "title": title,
        "kind": "available",
        "start_time": "07:00",
        "end_time": "19:00",
        "weekdays": [0, 1, 2, 3, 4],
        **extra,
    }
    return calendar.add_block(calendar.BlockCreate(**body), user)


def _day(user, day, person=None):
    blocks = [
        b for b in calendar.list_blocks("all", user) if b["owner"] == (person or user["name"])
    ]
    return time_blocks.occurrences(blocks, day, day)[0]["blocks"]


def _tool(name, args, user):
    return agent_tools.execute(name, args, user)


# --- a. past midnight ---------------------------------------------------------------


def test_a_block_can_run_past_midnight(brain):
    _add(DAD, "Night shift", kind="work", start_time="22:00", end_time="06:00", weekdays=[0])
    [entry] = _day(DAD, MON)
    assert (entry["start_time"], entry["end_time"], entry["ends_next_day"]) == (
        "22:00",
        "06:00",
        True,
    )
    assert _day(DAD, TUE) == []  # listed on the day it starts


# --- b. start and end dates ---------------------------------------------------------


def test_start_and_end_dates_limit_the_weeks(brain):
    _add(DAD, weekdays=[0, 1, 2], starts_on="2026-12-15", ends_on="2026-12-15")
    assert _day(DAD, MON) == []
    assert len(_day(DAD, TUE)) == 1
    assert _day(DAD, WED) == []


# --- c. one-day changes -------------------------------------------------------------


def test_a_day_off_and_a_day_with_other_hours(brain):
    block = _add(DAD)
    calendar.set_block_exception(block["id"], calendar.BlockException(date="2026-12-14"), DAD)
    assert _day(DAD, MON) == []

    calendar.set_block_exception(
        block["id"],
        calendar.BlockException(date="2026-12-15", windows=[["09:00", "12:00"]], note="Dentist"),
        DAD,
    )
    [tue] = _day(DAD, TUE)
    assert (tue["start_time"], tue["end_time"], tue["exception"], tue["note"]) == (
        "09:00",
        "12:00",
        True,
        "Dentist",
    )
    assert _day(DAD, WED)[0]["exception"] is False

    # An extra day (a Sunday it doesn't normally run) and two windows.
    calendar.set_block_exception(
        block["id"],
        calendar.BlockException(
            date="2026-12-20", windows=[["14:00", "16:00"], ["09:00", "10:00"]]
        ),
        DAD,
    )
    assert [(b["start_time"], b["end_time"]) for b in _day(DAD, SUN)] == [
        ("09:00", "10:00"),
        ("14:00", "16:00"),
    ]

    back = calendar.remove_block_exception(block["id"], "2026-12-14", DAD)
    assert [e["date"] for e in back["exceptions"]] == ["2026-12-15", "2026-12-20"]
    assert len(_day(DAD, MON)) == 1


def test_one_change_per_day_replaces_the_last_and_bad_hours_are_refused(brain):
    block = _add(DAD)
    for windows in ([["09:00", "12:00"]], [["10:00", "11:00"]]):
        calendar.set_block_exception(
            block["id"], calendar.BlockException(date="2026-12-15", windows=windows), DAD
        )
    [tue] = _day(DAD, TUE)
    assert tue["start_time"] == "10:00"
    with pytest.raises(HTTPException) as exc:
        calendar.set_block_exception(
            block["id"],
            calendar.BlockException(date="2026-12-15", windows=[["10:00", "10:00"]]),
            DAD,
        )
    assert exc.value.status_code == 400


def test_set_available_exception_covers_all_my_available_blocks(brain):
    _add(DAD, "Weekdays")
    _add(DAD, "Saturday", start_time="09:00", end_time="17:00", weekdays=[5], scope="family")
    _add(DAD, "Work", kind="work", start_time="06:00", end_time="14:00")

    out = time_blocks.set_available_exception("Dad", "2026-12-14", [["15:00", "19:00"]], "Late")
    assert out["blocks_changed"] == 2
    monday = _day(DAD, MON)
    available = [b for b in monday if b["kind"] == "available"]
    assert [(b["start_time"], b["end_time"]) for b in available] == [("15:00", "19:00")]
    assert [b["kind"] for b in monday if not b["exception"]] == ["work"]  # work untouched

    time_blocks.set_available_exception("Dad", "2026-12-19", [])
    assert [b["kind"] for b in _day(DAD, SAT)] == []

    time_blocks.clear_available_exception("Dad", "2026-12-14")
    assert [(b["start_time"], b["kind"]) for b in _day(DAD, MON)] == [
        ("06:00", "work"),
        ("07:00", "available"),
    ]


def test_set_available_exception_needs_an_available_block(brain):
    with pytest.raises(ValueError):
        time_blocks.set_available_exception("Dad", "2026-12-14", [])


# --- d. someone else's calendar -----------------------------------------------------


def test_a_parent_adds_a_block_to_someone_elses_calendar(brain):
    auth_service.create_user("dad@example.com", "password123", "Dad", role="member")
    block = _add(MOM, "Dad's hours", person="Dad")
    assert (block["owner"], block["scope"], block["created_by"]) == ("Dad", "family", "Mom")
    assert [b["title"] for b in calendar.list_blocks("family", DAD)] == ["Dad's hours"]
    # Dad can change it (his own), and so can Mom (a Parent, family block).
    assert calendar.update_block(block["id"], calendar.BlockUpdate(end_time="18:00"), DAD)
    assert calendar.update_block(block["id"], calendar.BlockUpdate(end_time="17:00"), MOM)


def test_only_parents_add_to_others_and_only_for_real_people(brain):
    auth_service.create_user("dad@example.com", "password123", "Dad", role="member")
    with pytest.raises(HTTPException) as exc:
        _add(KID, person="Dad")
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        _add(MOM, person="Nobody")
    assert exc.value.status_code == 400


# --- f. kinds -----------------------------------------------------------------------


def test_work_and_house_kinds(brain):
    work = _add(DAD, "Day job", kind="work", start_time="06:00", end_time="14:00")
    house = _add(DAD, "Yard", kind="house", start_time="15:00", end_time="16:00", weekdays=[5])
    assert (work["kind"], house["kind"]) == ("work", "house")


# --- events with a kind, and list_events -----------------------------------------------


def test_add_event_and_list_events_for_assistants(brain):
    added = _tool(
        "add_event",
        {
            "title": "Plumber",
            "date": "2026-12-15",
            "start_time": "10:00",
            "end_time": "11:00",
            "kind": "house",
            "note": "Kitchen sink",
        },
        DAD,
    )
    assert "error" not in added, added
    event = added["event"]
    assert (event["kind"], event["color"], event["notes"], event["all_day"]) == (
        "house",
        "green",
        "Kitchen sink",
        False,
    )
    _tool(
        "add_event",
        {"title": "Trip", "date": "2026-12-19", "kind": "family", "scope": "family"},
        MOM,
    )
    calendar.add_event(calendar.EventCreate(title="Mom private", start_date="2026-12-15"), MOM)

    listed = _tool("list_events", {"start_date": "2026-12-14", "end_date": "2026-12-20"}, DAD)
    assert [(e["date"], e["title"], e["kind"]) for e in listed["events"]] == [
        ("2026-12-15", "Plumber", "house"),
        ("2026-12-19", "Trip", "family"),
    ]
    plumber = listed["events"][0]
    assert (plumber["start_time"], plumber["end_time"], plumber["all_day"]) == (
        "10:00",
        "11:00",
        False,
    )
    assert "error" in _tool("add_event", {"title": "X", "date": "2026-12-15", "kind": "nap"}, DAD)


# --- g. the write tools, and over MCP ---------------------------------------------------


def test_block_write_tools_follow_the_same_rules(brain):
    made = _tool(
        "create_time_block",
        {
            "kind": "work",
            "start_time": "06:00",
            "end_time": "14:00",
            "weekdays": ["Monday", "Tue", "wednesday", "Thu", 4],
        },
        DAD,
    )
    assert made["title"] == "Work" and made["weekdays"] == [0, 1, 2, 3, 4], made
    changed = _tool("update_time_block", {"block_id": made["id"], "end_time": "13:30"}, DAD)
    assert changed["end_time"] == "13:30"
    assert "error" in _tool("update_time_block", {"block_id": made["id"], "title": "x"}, MOM)
    assert "error" in _tool(
        "create_time_block",
        {"kind": "work", "start_time": "06:00", "end_time": "14:00", "weekdays": ["Funday"]},
        DAD,
    )
    mod_store_service.mark_installed("calendar", by="test")
    assert _tool("delete_time_block", {"block_id": made["id"]}, DAD) == {"deleted": True}
    trashed = [
        e for e in trash_service.list_trash_for_user(DAD) if e["record_type"] == "time_block"
    ]
    assert len(trashed) == 1


def _key_user(owner, level):
    grants = {"access": {"calendar": level}, "tool_overrides": {}}
    meta = api_key_service.invite_mcp_key(owner, owner, "Assistant", grants, None)
    _meta, key = api_key_service.accept_invite(meta["id"], owner)
    return require_api_key("mcp")(HTTPAuthorizationCredentials(scheme="Bearer", credentials=key))


def _call(user, name, args):
    reply = mcp_service.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
        user,
    )
    return reply


def test_over_mcp_writes_need_a_write_grant_and_reads_see_the_change(brain):
    mod_store_service.mark_installed("calendar", by="test")
    created = auth_service.create_user("owner@example.com", "password123", "Owner", role="admin")
    owner = auth_service.get_user_by_id(created["id"])
    reader = _key_user(owner, "read")
    writer = _key_user(owner, "write")

    tools = mcp_service.handle_message({"jsonrpc": "2.0", "id": 0, "method": "tools/list"}, writer)
    names = {t["name"] for t in tools["result"]["tools"]}
    assert set(agent_tools.WRITE_TOOLS) | set(agent_tools.READ_TOOLS) <= names

    refused = _call(
        reader,
        "create_time_block",
        {"kind": "available", "start_time": "07:00", "end_time": "19:00", "weekdays": [0]},
    )
    assert "error" in refused or refused["result"].get("isError"), refused

    made = _call(
        writer,
        "create_time_block",
        {
            "kind": "available",
            "start_time": "07:00",
            "end_time": "19:00",
            "weekdays": [0, 1, 2, 3, 4],
        },
    )
    assert not made["result"].get("isError"), made
    off = _call(
        writer,
        "set_available_exception",
        {"date": "2026-12-15", "windows": [["10:00", "12:00"]], "note": "Appointment"},
    )
    assert not off["result"].get("isError"), off

    read = _call(reader, "list_time_blocks", {"start_date": "2026-12-14", "end_date": "2026-12-15"})
    days = json.loads(read["result"]["content"][0]["text"])["days"]
    assert days[0]["blocks"][0]["exception"] is False
    tue = days[1]["blocks"][0]
    assert (tue["start_time"], tue["exception"], tue["note"]) == ("10:00", True, "Appointment")
