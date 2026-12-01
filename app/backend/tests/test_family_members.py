"""GET /family/members: everyone in the family with their role and whether
they are here now (the faces at the top of the Family page)."""

from module_packages.family.backend import router as family
from services import auth_service, presence_service


def _people(brain):
    mom = auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    gran = auth_service.create_user("gran@example.com", "password1", "Gran")
    auth_service.update_user(gran["id"], {"feature_role": "guest"})
    return {
        "mom": auth_service.get_user_by_id(mom["id"]),
        "kid": auth_service.get_user_by_id(kid["id"]),
        "gran": auth_service.get_user_by_id(gran["id"]),
    }


def test_members_carry_role_and_online(brain):
    people = _people(brain)
    presence_service.record_presence("Kid")

    members = {m["name"]: m for m in family.list_family_members(people["mom"])}

    assert set(members) == {"Mom", "Kid", "Gran"}
    assert members["Kid"]["online"] is True
    assert members["Mom"]["online"] is False
    assert members["Gran"]["role"] == "guest" and members["Gran"]["role_label"] == "Guest"
    assert members["Kid"]["role_label"] == "Kid"


def test_guests_get_no_members(brain):
    people = _people(brain)
    assert family.list_family_members(people["gran"]) == []
