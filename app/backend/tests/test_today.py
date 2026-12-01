"""The Today summary (services/today_service.py, GET /api/v1/today)."""

from datetime import date

import pytest

from module_packages.calendar.backend import router as calendar
from module_packages.tasks.backend import router as tasks
from routers._event_models import EventCreate
from routers.today import get_today
from services import (
    auth_service,
    contacts_service,
    finance_service,
    mod_store_service,
    today_service,
)

TODAY = date(2026, 12, 1)


@pytest.fixture()
def family(brain):
    for module_id in ("finance", "contacts", "calendar"):
        mod_store_service.mark_installed(module_id, by="test")
    auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    return {
        "mom": {**auth_service.get_user_by_name("Mom"), "disabled_modules": []},
        "kid": {**auth_service.get_user_by_name("Kid"), "disabled_modules": ["contacts"]},
    }


def _task(user, title, **kw):
    return tasks.add_task(tasks.TaskCreate(title=title, category="Home", **kw), user)


def test_tasks_overdue_today_coming_and_family_ones_that_are_mine(family):
    mom, kid = family["mom"], family["kid"]
    _task(mom, "Late bill", due_date="2026-11-28", priority="High")
    _task(mom, "Call school", due_date="2026-12-01")
    _task(mom, "Plan trip", due_date="2026-12-05")
    _task(mom, "Someday", due_date="2027-03-01")
    _task(mom, "Big idea", priority="High")
    _task(mom, "Bins", due_date="2026-12-01", scope="family", assigned_to="Kid")
    _task(mom, "Dentist for all", due_date="2026-12-01", scope="family")

    out = today_service.summary(mom, today=TODAY)["tasks"]
    assert [t["title"] for t in out["overdue"]] == ["Late bill"]
    assert [t["title"] for t in out["today"]] == ["Call school", "Dentist for all"]
    assert [t["title"] for t in out["coming"]] == ["Plan trip"]
    assert [t["title"] for t in out["important"]] == ["Big idea"]

    kids = today_service.summary(kid, today=TODAY)["tasks"]
    assert [t["title"] for t in kids["today"]] == ["Bins"]


def test_events_this_week_mine_and_the_familys(family):
    mom = family["mom"]
    calendar.add_event(EventCreate(title="Gone by", start_date="2026-11-20"), mom)
    calendar.add_event(
        EventCreate(title="Trip", start_date="2026-11-30", end_date="2026-12-02"), mom
    )
    calendar.add_event(EventCreate(title="Party", start_date="2026-12-06", scope="family"), mom)
    calendar.add_event(EventCreate(title="Too far", start_date="2026-12-20"), mom)

    titles = [e["title"] for e in today_service.summary(family["kid"], today=TODAY)["events"]]
    assert titles == ["Party"]
    titles = [e["title"] for e in today_service.summary(mom, today=TODAY)["events"]]
    assert titles == ["Trip", "Party"]


def test_up_next_lists_timed_events_from_today_soonest_first(family):
    mom = family["mom"]

    def timed(title, day, at, **kw):
        calendar.add_event(
            EventCreate(title=title, start_date=day, start_time=at, all_day=False, **kw), mom
        )

    timed("Soccer", "2026-12-01", "17:30", scope="family")
    timed("Pick up Sam", "2026-12-01", "15:15", end_time="15:45")
    timed("Oil change", "2026-12-02", "08:00")
    timed("Yesterday's", "2026-11-30", "09:00")
    timed("Too far", "2026-12-20", "09:00")
    calendar.add_event(EventCreate(title="All day thing", start_date="2026-12-01"), mom)

    out = today_service.summary(mom, today=TODAY)["up_next"]
    assert [e["title"] for e in out] == ["Pick up Sam", "Soccer", "Oil change"]
    assert out[1]["scope"] == "family"
    # the Kid sees the family's event only
    kids = today_service.summary(family["kid"], today=TODAY)["up_next"]
    assert [e["title"] for e in kids] == ["Soccer"]


def test_tasks_due_the_same_day_go_by_their_time(family):
    mom = family["mom"]
    _task(mom, "Evening", due_date="2026-12-01", due_time="19:00")
    _task(mom, "Morning", due_date="2026-12-01", due_time="08:00")
    _task(mom, "Any time", due_date="2026-12-01")
    out = today_service.summary(mom, today=TODAY)["tasks"]["today"]
    assert [t["title"] for t in out] == ["Morning", "Evening", "Any time"]


def test_no_up_next_when_the_calendar_is_off(family):
    mom = {**family["mom"], "disabled_modules": ["calendar"]}
    out = today_service.summary(mom, today=TODAY)
    assert "up_next" not in out and "events" not in out


def test_dates_and_money_follow_the_family_rules(family):
    mom, kid = family["mom"], family["kid"]
    contacts_service.create_contact("_household", {"name": "Gran", "birthday": "1950-12-08"}, "Mom")
    family_book = finance_service.create_book("_household", name="Family", created_by="Mom")
    kids_book = finance_service.create_book("Kid", name="Allowance", created_by="Mom")
    finance_service.add_account(
        "Kid", kids_book["id"], {"name": "Cash", "opening_balance_cents": 500}
    )

    mom_view = today_service.summary(mom, today=TODAY)
    assert [d["name"] for d in mom_view["dates"]] == ["Gran"]
    assert {m["name"] for m in mom_view["money"]} == {"Family", "Allowance"}

    kid_view = today_service.summary(kid, today=TODAY)
    assert "dates" not in kid_view  # contacts are off for kids
    assert [(m["name"], m["total_cents"]) for m in kid_view["money"]] == [("Allowance", 500)]
    assert family_book["id"] not in {m["id"] for m in kid_view["money"]}


def test_the_route_uses_the_signed_in_person(family):
    out = get_today(family["mom"])
    assert out["name"] == "Mom" and "tasks" in out
