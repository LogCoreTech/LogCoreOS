"""Things (appliances, warranties) and projects (budget, cost from Finance) in
a home, and warranty reminders."""

from datetime import date

import pytest
from fastapi import HTTPException

from module_packages.homes.backend import reminders
from module_packages.homes.backend import router as homes
from services import auth_service, finance_service, mod_store_service
from services.suggestions_service import get_notifications


@pytest.fixture()
def family(brain):
    for module_id in ("homes", "finance"):
        mod_store_service.mark_installed(module_id, by="test")
    auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    auth_service.create_user("dad@example.com", "password1", "Dad")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid", "enabled_modules": ["homes"]})
    return {n: auth_service.get_user_by_name(n) for n in ("Mom", "Dad", "Kid")}


def _family_home(user):
    return homes.create_home(
        homes.HomeCreate(name="Our house", ownership_type="own", pool=True), user
    )


def test_things_are_added_changed_and_validated(family):
    home = _family_home(family["Mom"])
    fridge = homes.add_thing(
        home["id"],
        homes.ThingIn(
            name="Fridge",
            kind="appliance",
            room="Kitchen",
            brand="LG",
            warranty_until="2027-06-01",
            price_cents=129900,
            pool=True,
        ),
        family["Dad"],
    )
    assert fridge["room"] == "Kitchen" and fridge["warranty_until"] == "2027-06-01"
    moved = homes.update_thing(
        home["id"], fridge["id"], homes.ThingIn(room="Garage", pool=True), family["Mom"]
    )
    assert moved["room"] == "Garage" and moved["brand"] == "LG"
    with pytest.raises(HTTPException) as exc:
        homes.add_thing(
            home["id"],
            homes.ThingIn(name="TV", warranty_until="next year", pool=True),
            family["Mom"],
        )
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        homes.add_thing(home["id"], homes.ThingIn(name="TV", pool=True), family["Kid"])
    assert exc.value.status_code == 403
    homes.delete_thing(home["id"], fridge["id"], True, family["Mom"])
    assert homes.get_home(home["id"], True, family["Mom"])["things"] == []


def test_project_cost_adds_up_tagged_expenses_the_viewer_can_see(family):
    mom = family["Mom"]
    home = _family_home(mom)
    deck = homes.add_project(
        home["id"],
        homes.ProjectIn(name="New deck", status="doing", budget_cents=300000, pool=True),
        mom,
    )
    book = finance_service.create_book("_household", name="Family", created_by="Mom")
    account = finance_service.add_account("_household", book["id"], {"name": "Checking"})
    for cents, tags in (
        (-120000, [deck["tag"]]),
        (-30000, [deck["tag"]]),
        (-5000, []),
        (20000, [deck["tag"]]),
    ):
        finance_service.add_transaction(
            "_household",
            book,
            {
                "date": "2026-11-20",
                "amount_cents": cents,
                "account_id": account["id"],
                "tags": tags,
            },
            created_by="Mom",
        )

    assert homes.project_costs(home["id"], True, mom) == {deck["id"]: 150000}
    # A kid can't see the family book, so for them nothing is spent yet.
    assert homes.project_costs(home["id"], True, family["Kid"]) == {deck["id"]: 0}
    done = homes.update_project(
        home["id"], deck["id"], homes.ProjectIn(status="done", pool=True), mom
    )
    assert done["status"] == "done" and done["tag"] == deck["tag"]


def test_warranty_reminders_go_to_parents_a_month_ahead_and_on_the_day(family):
    home = _family_home(family["Mom"])
    homes.add_thing(
        home["id"],
        homes.ThingIn(name="Dishwasher", room="Kitchen", warranty_until="2027-01-01", pool=True),
        family["Mom"],
    )
    assert reminders.run(today=date(2026, 12, 2)) == 2  # Mom and Dad; not the kid
    assert reminders.run(today=date(2026, 12, 2)) == 0
    assert get_notifications("Kid") == []
    assert (
        get_notifications("Dad")[0]["title"] == "🧾 The warranty on the Dishwasher ends in 30 days"
    )
    assert reminders.run(today=date(2027, 1, 1)) == 2
