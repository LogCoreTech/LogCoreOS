"""Health ingest API (under the health router prefix).

- POST /ingest: the watch's Shortcut. Bearer = a per-member health token (NOT a
  login). Rate limited per IP.
- GET/POST/DELETE /tokens: a member manages their own tokens; an admin (parent)
  can pass ?member=<name> to do it for someone else. The secret shows once.
- GET /summary: the member's own numbers (admin may pass ?member=)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from module_packages.health.backend import store
from routers.auth import require_module
from services import auth_service
from services.rate_limiter import rate_limit

router = APIRouter()
_require = require_module("health")
_bearer = HTTPBearer(auto_error=False)
_ingest_limit = rate_limit(60, 60)


def _target(user: dict, member: str | None) -> str:
    if not member or member == user["name"]:
        return user["name"]
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only a parent (admin) can manage another member's health data.")
    if auth_service.get_user_by_name(member) is None:
        raise HTTPException(status_code=404, detail="No such member.")
    return member


@router.post("/ingest", dependencies=[Depends(_ingest_limit)])
async def ingest(request: Request, credentials: HTTPAuthorizationCredentials = Depends(_bearer)):
    who = store.authenticate(credentials.credentials if credentials else "")
    if who is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked health token")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Body must be JSON")
    member, tid = who
    try:
        return store.ingest(member, payload, tid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


class TokenBody(BaseModel):
    name: str = "Apple Watch"


@router.get("/tokens")
def tokens(member: str | None = None, user: dict = Depends(_require)):
    return {"tokens": store.list_tokens(_target(user, member))}


@router.post("/tokens")
def make_token(body: TokenBody, member: str | None = None, user: dict = Depends(_require)):
    try:
        return store.create_token(_target(user, member), body.name, user["name"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.delete("/tokens/{token_id}")
def revoke(token_id: str, member: str | None = None, user: dict = Depends(_require)):
    rec = store.revoke_token(_target(user, member), token_id, user["name"])
    if rec is None:
        raise HTTPException(status_code=404, detail="No such token")
    return rec


@router.get("/summary")
def summary(member: str | None = None, days: int = 7, user: dict = Depends(_require)):
    who = _target(user, member)
    if not store.can_read(user, who):
        raise HTTPException(status_code=403, detail=f"{who}'s health record is private.")
    return store.summary(who, days=max(1, min(days, 60)))
