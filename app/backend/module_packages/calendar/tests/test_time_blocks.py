"""Time blocks (2026-12-12): repeating weekly stretches of a person's time.
Through the real calendar routes (Mine / Family rules), the day expansion,
Trash, and the read-only AI tool that the MCP door exposes."""

from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError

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
GUEST = {"name": "Gran", "role": "member", "feature_role": "guest"}

WEEKDAYS = [0, 1, 2, 3, 4]


@pytest.fixture(autouse=True)
def _clean_rate_limits():
    rl._hits.clear()
    yield
    rl._hits.clear()


def _add(user, title="Available", scope="private", **extra):
    body = {
        "title": title,
        "kind": "available",
        "start_time": "07:00",
        "end_time": "19:00",
        "weekdays": WEEKDAYS,
        "scope": scope,
        **extra,
    }
    return calendar.add_block(calendar.BlockCreate(**body), user)


def _status(exc_info):
    return exc_info.value.status_code


# --- the record ----------------------------------------------------------------


def test_a_new_block_is_stored_whole_and_comes_back_with_scope_and_owner(brain):
    block = _add(DAD, weekdays=[4, 0, 2, 0])
    assert block["title"] == "Available"
    assert block["kind"] == "available"
    assert (block["start_time"], block["end_time"]) == ("07:00", "19:00")
    assert block["weekdays"] == [0, 2, 4]  # sorted, no repeats
    assert block["scope"] == "private" and block["owner"] == "Dad"
    assert block["created_by"] == "Dad"
    assert [b["id"] for b in calendar.list_blocks("mine", DAD)] == [block["id"]]


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "nap"},
        {"start_time": "7:00"},
        {"end_time": "24:00"},
        {"weekdays": []},
        {"title": ""},
    ],
)
def test_the_request_shape_is_checked_at_the_door(brain, bad):
    with pytest.raises(ValidationError):
        _add(DAD, **bad)


def test_a_block_needs_two_different_times_and_real_weekdays(brain):
    with pytest.raises(HTTPException) as exc:
        _add(DAD, start_time="07:00", end_time="07:00")
    assert _status(exc) == 400
    with pytest.raises(HTTPException) as exc:
        _add(DAD, weekdays=[7])
    assert _status(exc) == 400
    with pytest.raises(HTTPException) as exc:
        _add(DAD, starts_on="2026-12-20", ends_on="2026-12-01")
    assert _status(exc) == 400


def test_an_update_is_checked_against_the_whole_block(brain):
    block = _add(DAD)
    with pytest.raises(HTTPException) as exc:
        calendar.update_block(block["id"], calendar.BlockUpdate(start_time="19:00"), DAD)
    assert _status(exc) == 400  # 19:00-19:00
    changed = calendar.update_block(
        block["id"], calendar.BlockUpdate(end_time="17:00", weekdays=[5], kind="focus"), DAD
    )
    assert (changed["end_time"], changed["weekdays"], changed["kind"]) == ("17:00", [5], "focus")
    assert changed["scope"] == "private"


# --- Mine or Family ------------------------------------------------------------


def test_a_private_block_is_only_its_owners_a_family_block_everyones(brain):
    mine = _add(DAD, "Dad focus", kind="focus")
    shared = _add(DAD, "Dad available", scope="family")

    assert [b["title"] for b in calendar.list_blocks("mine", DAD)] == ["Dad focus"]
    assert [b["title"] for b in calendar.list_blocks("family", KID)] == ["Dad available"]
    assert shared["owner"] == "Dad"
    assert calendar.list_blocks("mine", MOM) == []
    with pytest.raises(HTTPException) as exc:
        calendar.update_block(mine["id"], calendar.BlockUpdate(title="Mom was here"), MOM)
    assert _status(exc) == 404


def test_a_parent_may_change_a_family_block_a_kid_may_not(brain):
    shared = _add(DAD, scope="family")
    assert (
        calendar.update_block(shared["id"], calendar.BlockUpdate(end_time="18:00"), MOM)["end_time"]
        == "18:00"
    )
    with pytest.raises(HTTPException) as exc:
        calendar.update_block(shared["id"], calendar.BlockUpdate(end_time="23:00"), KID)
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        calendar.delete_block(shared["id"], KID)
    assert _status(exc) == 403


def test_guests_cannot_add_family_blocks(brain):
    with pytest.raises(HTTPException) as exc:
        _add(GUEST, scope="family")
    assert _status(exc) == 403
    assert _add(GUEST)["scope"] == "private"


def test_sharing_a_block_and_taking_it_back(brain):
    block = _add(DAD)
    shared = calendar.update_block(block["id"], calendar.BlockUpdate(scope="family"), DAD)
    assert shared["scope"] == "family"
    with pytest.raises(HTTPException) as exc:  # only the owner makes it private again
        calendar.update_block(block["id"], calendar.BlockUpdate(scope="private"), MOM)
    assert _status(exc) == 403
    back = calendar.update_block(block["id"], calendar.BlockUpdate(scope="private"), DAD)
    assert back["scope"] == "private"


def test_bad_ids(brain):
    with pytest.raises(HTTPException) as exc:
        calendar.delete_block("not-a-uuid", DAD)
    assert _status(exc) == 400
    with pytest.raises(HTTPException) as exc:
        calendar.delete_block("00000000-0000-0000-0000-000000000000", DAD)
    assert _status(exc) == 404


# --- Trash -----------------------------------------------------------------------


def test_deleting_a_block_moves_it_to_trash_and_it_restores(brain):
    mod_store_service.mark_installed("calendar", by="test")  # Trash covers installed modules
    shared = _add(DAD, scope="family")
    calendar.delete_block(shared["id"], MOM)
    assert calendar.list_blocks("all", DAD) == []

    entries = [
        e for e in trash_service.list_trash_for_user(MOM) if e["record_type"] == "time_block"
    ]
    assert len(entries) == 1
    assert entries[0]["title"] == "Available" and entries[0]["scope"] == "pool"
    trash_service.restore(store_user="_household", entry_id=entries[0]["id"], actor="Mom")
    back = calendar.list_blocks("family", DAD)
    assert [b["id"] for b in back] == [shared["id"]]
    assert back[0]["owner"] == "Dad"  # still Dad's hours after the round trip


# --- days --------------------------------------------------------------------------


def test_occurrences_list_every_day_with_its_blocks_in_order(brain):
    week = _add(DAD, "Work hours")
    sat = _add(DAD, "Saturday", start_time="09:00", end_time="17:00", weekdays=[5])
    focus = _add(DAD, "Deep work", kind="focus", start_time="06:00", end_time="07:00")
    blocks = calendar.list_blocks("mine", DAD)

    # 2026-12-14 is a Monday.
    days = time_blocks.occurrences(blocks, date(2026, 12, 14), date(2026, 12, 20))
    assert [d["weekday"] for d in days] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    monday = days[0]["blocks"]
    assert [b["block_id"] for b in monday] == [focus["id"], week["id"]]  # earliest first
    assert [b["block_id"] for b in days[5]["blocks"]] == [sat["id"]]
    assert days[6] == {"date": "2026-12-20", "weekday": "Sunday", "blocks": []}


def test_occurrences_refuse_backwards_or_huge_ranges(brain):
    with pytest.raises(ValueError):
        time_blocks.occurrences([], date(2026, 12, 20), date(2026, 12, 14))
    with pytest.raises(ValueError):
        time_blocks.occurrences([], date(2026, 1, 1), date(2026, 6, 1))


# --- the AI tool / MCP door --------------------------------------------------------------


def test_the_tool_returns_my_blocks_day_by_day(brain):
    _add(DAD)
    result = agent_tools.execute("list_time_blocks", {"start_date": "2026-12-14"}, DAD)
    assert result["person"] == "Dad"
    assert result["start_date"] == "2026-12-14" and result["end_date"] == "2026-12-20"
    assert len(result["days"]) == 7
    assert result["blocks"][0]["weekdays"] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
    ]
    assert result["days"][0]["blocks"][0]["start_time"] == "07:00"
    assert result["days"][6]["blocks"] == []
    assert "timezone" in result


def test_the_tool_shows_another_persons_family_blocks_only(brain):
    _add(DAD, "Dad private focus", kind="focus")
    _add(DAD, "Dad available", scope="family")
    result = agent_tools.execute(
        "list_time_blocks",
        {"start_date": "2026-12-14", "end_date": "2026-12-14", "person": "Dad"},
        MOM,
    )
    assert [b["title"] for b in result["blocks"]] == ["Dad available"]
    assert [b["title"] for b in result["days"][0]["blocks"]] == ["Dad available"]


def test_the_tool_answers_bad_input_with_an_error_not_a_crash(brain):
    assert "error" in agent_tools.execute("list_time_blocks", {"start_date": "soon"}, DAD)
    assert "error" in agent_tools.execute(
        "list_time_blocks", {"start_date": "2026-01-01", "end_date": "2026-12-31"}, DAD
    )
    assert agent_tools.execute("something_else", {}, DAD) is None


def test_the_tool_is_offered_over_mcp_as_a_calendar_read_tool(brain):
    mod_store_service.mark_installed("calendar", by="test")
    created = auth_service.create_user("owner@example.com", "password123", "Owner", role="admin")
    owner = auth_service.get_user_by_id(created["id"])
    groups = {g["id"]: g for g in mcp_service.catalog()}
    assert "list_time_blocks" in {t["name"] for t in groups["calendar"]["tools"]}

    grants = {"access": {"calendar": "read"}, "tool_overrides": {}}
    meta = api_key_service.invite_mcp_key(owner, owner, "Assistant", grants, None)
    _meta, key = api_key_service.accept_invite(meta["id"], owner)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=key)
    key_user = require_api_key("mcp")(creds)
    listed = mcp_service.handle_message(
        {"jsonrpc": "2.0", "id": 0, "method": "tools/list"}, key_user
    )
    # A read grant offers only the two read tools, never the writes.
    assert {t["name"] for t in listed["result"]["tools"]} == {"list_time_blocks", "list_events"}

    _add({"name": "Owner", "role": "admin", "feature_role": "member"})
    reply = mcp_service.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "list_time_blocks", "arguments": {"start_date": "2026-12-14"}},
        },
        key_user,
    )
    assert "error" not in reply, reply
    text = reply["result"]["content"][0]["text"]
    assert '"07:00"' in text and '"Owner"' in text
