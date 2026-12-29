"""Helper (Guest) accounts: the parent's screen API and the public invite link.
See services/helper_sections.py for the rules (deny by default, sections, one-time invite)."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from services import audit_log, helper_sections
from services.rate_limiter import rate_limit

from .deps import _admin_limit, require_admin

router = APIRouter()
_invite_limit = rate_limit(10, 300, bucket="helper-invite")


class NewHelper(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)


class NewInvite(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    role: Literal["admin", "member", "guest"] = "guest"
    feature_role: str = "member"
    sections: list[str] = []
    members: list[str] = []
    contact_id: str | None = None


class SectionsBody(BaseModel):
    sections: list[str]


class MembersBody(BaseModel):
    members: list[str]


class ActiveBody(BaseModel):
    active: bool


class AcceptBody(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    name: str | None = Field(default=None, max_length=60)


def _err(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/admin/helpers")
def list_helpers(current_user: dict = Depends(require_admin)):
    return {"helpers": helper_sections.list_helpers(), "sections": helper_sections.registry_view(),
            "members": helper_sections.pickable_members()}


@router.get("/admin/access-overview")
def access_overview(current_user: dict = Depends(require_admin)):
    """One page: every helper with what they can reach, plus the last 7 days of who added what."""
    return {"helpers": helper_sections.list_helpers(), "sections": helper_sections.registry_view(),
            "members": helper_sections.pickable_members(), "activity": helper_sections.activity()}


@router.post("/admin/helpers/{user_id}/stop-all")
def stop_all_access(user_id: str, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        out = helper_sections.stop_all(user_id)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "helper.stop_all", helper_sections.auth_service.get_user_by_id(user_id)["name"], {})
    return out


@router.post("/admin/helpers", status_code=201)
def create_helper(req: NewHelper, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        user, token = helper_sections.create_helper(req.name.strip(), current_user)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "helper.create", user["name"], {})
    return {"id": user["id"], "name": user["name"], "invite_path": f"/invite/{token}"}


@router.post("/admin/invites", status_code=201)
def create_invite(req: NewInvite, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    """New account by invite link (role first; a Guest also gets its sections and Health people)."""
    try:
        user, token = helper_sections.create_invited(
            req.name.strip(), current_user, req.role, req.feature_role, req.sections, req.members, req.contact_id)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "invite.create", user["name"], {"role": req.role})
    inv = user.get("helper_invite")
    return {"id": user["id"], "name": user["name"], "invite_path": f"/invite/{token}",
            "expires_at": helper_sections.invite_expires_at(inv).isoformat()}


@router.delete("/admin/users/{user_id}/invite")
def cancel_invite(user_id: str, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        helper_sections.revoke_invite(user_id)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "invite.revoke", user_id, {})
    return {"ok": True}


@router.put("/admin/helpers/{user_id}/sections")
def set_sections(user_id: str, req: SectionsBody, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        out = helper_sections.set_sections(user_id, req.sections)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "helper.sections", user_id, {"sections": out["helper_sections"]})
    return out


@router.put("/admin/helpers/{user_id}/health-members")
def set_health_members(user_id: str, req: MembersBody, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        out = helper_sections.set_health_members(user_id, req.members)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "helper.health_members", user_id, {"members": out["health_members"]})
    return out


@router.put("/admin/helpers/{user_id}/active")
def set_active(user_id: str, req: ActiveBody, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        out = helper_sections.set_active(user_id, req.active)
    except ValueError as exc:
        raise _err(exc)
    audit_log.record(current_user, "helper.active", user_id, {"active": req.active})
    return out


@router.post("/admin/helpers/{user_id}/invite")
def new_invite(user_id: str, current_user: dict = Depends(require_admin), _rl: None = Depends(_admin_limit)):
    try:
        token = helper_sections.new_invite(user_id, current_user)
    except ValueError as exc:
        raise _err(exc)
    u = helper_sections.auth_service.get_user_by_id(user_id)
    return {"invite_path": f"/invite/{token}",
            "expires_at": helper_sections.invite_expires_at(u.get("helper_invite")).isoformat()}


@router.get("/helper-invite/{token}")
def invite_info(token: str, _rl: None = Depends(_invite_limit)):
    u = helper_sections.find_by_invite(token)
    if not u:
        raise HTTPException(status_code=404, detail="This invite link isn't valid any more.")
    return {"name": u["name"], "can_rename": not u.get("invite_keeps_name")}


@router.post("/helper-invite/{token}")
def invite_accept(token: str, req: AcceptBody, _rl: None = Depends(_invite_limit)):
    try:
        helper_sections.accept_invite(token, req.email, req.password, req.name)
    except ValueError as exc:
        raise _err(exc)
    return {"ok": True}
