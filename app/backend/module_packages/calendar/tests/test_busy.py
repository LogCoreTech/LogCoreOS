"""Busy (2027-01-01): other Parents see a person's private time as start and
end only, once that person switches it on. Nothing else may leave the server."""

from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from module_packages.calendar.backend import agent_tools, busy
from module_packages.calendar.backend import router as calendar
from routers._event_models import EventCreate
from routers.auth.deps import require_api_key
from services import api_key_service, auth_service, mcp_service, mod_store_service
from services import rate_limiter as rl

MON = "2026-12-14"
ENTRY = {"person", "date", "start_time", "end_time", "ends_next_day"}
SECRET = "SECRET"


@pytest.fixture(autouse=True)
def _clean_rate_limits():
    rl._hits.clear()
    yield
    rl._hits.clear()


def _person(name, role="member", feature_role="member"):
    made = auth_service.create_user(f"{name.lower()}@example.com", "password123", name, role=role)
    auth_service.update_user(made["id"], {"feature_role": feature_role})
    return auth_service.get_user_by_id(made["id"])


@pytest.fixture
def family(brain):
    return {
        "dad": _person("Dad", role="admin"),
        "mom": _person("Mom"),
        "kid": _person("Kid", feature_role="kid"),
        "guest": _person("Gran", feature_role="guest"),
    }


def _block(user, start, end, kind="work", scope="private", title=SECRET, weekdays=(0,)):
    return calendar.add_block(
        calendar.BlockCreate(
            title=title,
            kind=kind,
            start_time=start,
            end_time=end,
            weekdays=list(weekdays),
            scope=scope,
        ),
        user,
    )


def _event(user, title=SECRET, **extra):
    body = {"title": title, "start_date": MON, "all_day": False, "notes": SECRET, **extra}
    return calendar.add_event(EventCreate(**body), user)


def _share(user, on=True):
    calendar.set_busy_sharing(calendar.BusySharing(on=on), user, None)


def _busy(user, start=MON, end=MON):
    return calendar.list_busy(start, end, user)["busy"]


def _hours(entries):
    return [(e["start_time"], e["end_time"], e["ends_next_day"]) for e in entries]


def test_off_by_default(family):
    _block(family["dad"], "08:00", "10:00")
    _event(family["dad"], start_time="12:00", end_time="13:00")
    assert calendar.get_busy_sharing(family["dad"]) == {"on": False}
    assert _busy(family["mom"]) == []
    assert "busy" not in _mcp_day(family["mom"])


def test_only_start_and_end_leave_the_server(family):
    made = _block(family["dad"], "08:00", "10:00")
    _event(family["dad"], start_time="12:00", end_time="13:00")
    _share(family["dad"])
    entries = _busy(family["mom"])
    assert _hours(entries) == [("08:00", "10:00", False), ("12:00", "13:00", False)]
    assert all(set(e) == ENTRY for e in entries)
    assert SECRET not in str(entries) and made["id"] not in str(entries)
    assert calendar.list_blocks("all", family["mom"]) == []
    assert calendar.list_events("all", family["mom"]) == []
    with pytest.raises(HTTPException):
        calendar.delete_block(made["id"], family["mom"], None)
    # My own time is never listed back to me as Busy.
    assert _busy(family["dad"]) == []


def test_guests_and_kids_get_nothing_and_cannot_switch_it_on(family):
    _block(family["dad"], "08:00", "10:00")
    _share(family["dad"])
    for who in ("kid", "guest"):
        assert _busy(family[who]) == []
        with pytest.raises(HTTPException):
            _share(family[who])


def test_only_your_own_calendar_follows_your_switch(family):
    _block(family["mom"], "08:00", "10:00")
    _share(family["dad"])
    assert _busy(family["kid"]) == []
    assert _busy(family["dad"]) == []  # Mom never switched hers on
    _share(family["dad"], False)
    assert calendar.get_busy_sharing(family["dad"]) == {"on": False}


def test_family_records_stay_in_full_and_are_not_doubled(family):
    _block(family["dad"], "17:00", "21:30", kind="family", scope="family", title="Dinner")
    _event(family["dad"], title="Party", start_time="12:00", end_time="13:00", scope="family")
    _share(family["dad"])
    assert [b["title"] for b in calendar.list_blocks("all", family["mom"])] == ["Dinner"]
    assert [e["title"] for e in calendar.list_events("all", family["mom"])] == ["Party"]
    assert _busy(family["mom"]) == []


def test_available_and_all_day_are_not_busy(family):
    _block(family["dad"], "07:00", "19:00", kind="available")
    _event(family["dad"], all_day=True)
    _share(family["dad"])
    assert _busy(family["mom"]) == []


def test_past_midnight_overlaps_and_one_day_changes(family):
    night = _block(family["dad"], "22:00", "06:00")
    _block(family["dad"], "08:00", "10:00", weekdays=(0, 1))
    _block(family["dad"], "09:00", "11:00", weekdays=(0,))
    _share(family["dad"])
    assert _hours(_busy(family["mom"])) == [("08:00", "11:00", False), ("22:00", "06:00", True)]
    calendar.set_block_exception(
        night["id"], calendar.BlockException(date=MON, windows=[]), family["dad"], None
    )
    assert _hours(_busy(family["mom"], "2026-12-15", "2026-12-15")) == [("08:00", "10:00", False)]
    assert _hours(_busy(family["mom"])) == [("08:00", "11:00", False)]


def test_range_is_limited(family):
    with pytest.raises(HTTPException):
        _busy(family["mom"], "2026-01-01", "2026-12-31")
    with pytest.raises(ValueError):
        busy.busy_for("Mom", date(2026, 12, 15), date(2026, 12, 14))


def _mcp_day(viewer):
    out = agent_tools.execute(
        "list_time_blocks", {"person": "Dad", "start_date": MON, "end_date": MON}, viewer
    )
    return out["days"][0]


def test_over_mcp_busy_is_start_and_end_only(family):
    mod_store_service.mark_installed("calendar", by="test")
    _block(family["dad"], "08:00", "10:00")
    _event(family["dad"], start_time="12:00", end_time="13:00")
    _share(family["dad"])
    assert _mcp_day(family["mom"])["busy"] == [
        {"start_time": "08:00", "end_time": "10:00", "ends_next_day": False},
        {"start_time": "12:00", "end_time": "13:00", "ends_next_day": False},
    ]
    assert "busy" not in _mcp_day(family["kid"])

    mom = family["mom"]
    grants = {"access": {"calendar": "read"}, "tool_overrides": {}}
    meta = api_key_service.invite_mcp_key(mom, mom, "Assistant", grants, None)
    _meta, key = api_key_service.accept_invite(meta["id"], mom)
    principal = require_api_key("mcp")(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=key)
    )
    for name, args in (
        ("list_time_blocks", {"person": "Dad", "start_date": MON}),
        ("list_events", {"start_date": MON}),
    ):
        reply = mcp_service.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            },
            principal,
        )
        assert not reply["result"].get("isError"), reply
        assert SECRET not in str(reply)
        if name == "list_time_blocks":
            assert "12:00" in str(reply)
