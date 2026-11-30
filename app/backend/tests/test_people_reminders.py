"""Birthday and anniversary reminders (services/people_reminders.py)."""

from datetime import date

import pytest

from services import auth_service, contacts_service, people_reminders
from services.suggestions_service import get_notifications

TODAY = date(2026, 12, 1)


@pytest.fixture()
def family(brain):
    from services import mod_store_service

    mod_store_service.mark_installed("contacts", by="test")
    mom = auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    return {
        "mom": auth_service.get_user_by_id(mom["id"]),
        "kid": auth_service.get_user_by_id(kid["id"]),
    }


def _family_contact(name, **fields):
    return contacts_service.create_contact(
        contacts_service.POOL_HOUSEHOLD, {"name": name, **fields}, created_by="Mom"
    )


def test_new_fields_are_validated(brain):
    c = contacts_service.create_contact(
        "Mom", {"name": "Gran", "relationship": "Grandparent", "anniversary": "1970-06-20"}, "Mom"
    )
    assert c["relationship"] == "grandparent" and c["anniversary"] == "1970-06-20"
    with pytest.raises(ValueError, match="relationship"):
        contacts_service.update_contact("Mom", c["id"], {"relationship": "boss"})
    with pytest.raises(ValueError, match="anniversary"):
        contacts_service.update_contact("Mom", c["id"], {"anniversary": "June 20"})


def test_upcoming_lists_birthdays_and_anniversaries_in_order(family):
    _family_contact(
        "Gran", birthday="1950-12-08", anniversary="1970-12-01", relationship="grandparent"
    )
    _family_contact("Cousin", birthday="2010-02-14")
    contacts_service.create_contact("Mom", {"name": "Old friend", "birthday": "1990-12-03"}, "Mom")

    items = people_reminders.upcoming(family["mom"], days=30, today=TODAY)
    assert [(i["name"], i["kind"], i["in_days"], i["years"]) for i in items] == [
        ("Gran", "anniversary", 0, 56),
        ("Old friend", "birthday", 2, 36),
        ("Gran", "birthday", 7, 76),
    ]
    # Mom's private contact is not on the kid's list.
    assert [i["name"] for i in people_reminders.upcoming(family["kid"], days=30, today=TODAY)] == [
        "Gran",
        "Gran",
    ]


def test_leap_day_birthdays_fall_on_the_28th(family):
    _family_contact("Leap", birthday="2004-02-29")
    item = people_reminders.upcoming(family["mom"], days=120, today=date(2027, 1, 1))[0]
    assert item["date"] == "2027-02-28"


def test_run_sends_a_week_ahead_and_on_the_day_once_each(family):
    _family_contact("Gran", birthday="1950-12-08")

    assert people_reminders.run(today=TODAY) == 1  # 7 days ahead, Mom only (kids have no Contacts)
    assert people_reminders.run(today=TODAY) == 0  # not twice
    titles = [n["title"] for n in get_notifications("Mom")]
    assert titles == ["🎂 Gran's birthday is in 7 days (76)"]
    assert get_notifications("Kid") == []

    assert people_reminders.run(today=date(2026, 12, 8)) == 1
    assert get_notifications("Mom")[0]["title"] == "🎂 Gran's birthday is today (76)"


def test_a_kid_with_contacts_switched_on_gets_family_reminders(family):
    auth_service.update_user(family["kid"]["id"], {"enabled_modules": ["contacts"]})
    _family_contact("Gran", birthday="1950-12-08")
    assert people_reminders.run(today=TODAY) == 2
    assert [n["title"] for n in get_notifications("Kid")] == [
        "🎂 Gran's birthday is in 7 days (76)"
    ]
