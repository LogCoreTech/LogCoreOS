"""The Family module's own small API. Family tasks, events and goals are read
and changed through the Tasks, Calendar and Goals routes with `scope=family`;
this only adds what the Family page needs on top."""

from fastapi import APIRouter, Depends

from routers.auth import require_module
from services import auth_service, family_scope, features_service

_require_family = require_module("family")

router = APIRouter()


@router.get("/members")
def list_family_members(current_user: dict = Depends(_require_family)):
    """Everyone in the family, for "assign to" lists and "added by" labels.
    Guests get an empty list: they can't assign anything."""
    if family_scope.is_guest(current_user):
        return []
    members = []
    for user in auth_service.all_users():
        role = features_service.normalize_role(user.get("feature_role"))
        members.append(
            {"name": user["name"], "role": role, "role_label": features_service.ROLE_LABELS[role]}
        )
    return members
