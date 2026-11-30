"""Login/logout/register/token/status — the unauthenticated (or
self-authenticating) session-lifecycle endpoints, split out of the old
routers/auth.py. See routers/auth/__init__.py's docstring for the full
rationale of this package split."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field

from services import auth_service, totp_service
from services.features_service import get_effective_disabled
from services.rate_limiter import rate_limit

from .deps import _COOKIE, _clear_auth_cookie, _set_auth_cookie, bearer_optional, get_current_user

router = APIRouter()

# Rate limits
_login_limit = rate_limit(
    5, 300, bucket="auth-login"
)  # 5 credential checks / 5 min, shared by /login + /token
_register_limit = rate_limit(3, 3600)  # 3 registrations per hour
_status_limit = rate_limit(20, 60)  # 20 /status checks per minute (public)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    name: str = Field(..., min_length=1, max_length=60)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.get("/status")
def registration_status(_rl: None = Depends(_status_limit)):
    """Public endpoint — lets the login page (and the app shell) know if
    self-registration is open (only for the very first account — everyone
    after that is added by an admin)."""
    return {"registration_open": auth_service.user_count() == 0}


@router.post("/register")
def register(
    req: RegisterRequest,
    response: Response,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_optional),
    _rl: None = Depends(_register_limit),
):
    is_first_user = auth_service.user_count() == 0

    if not is_first_user:
        # Allow cookie-based admin auth as well
        admin_token = request.cookies.get(_COOKIE)
        if not admin_token and credentials:
            admin_token = credentials.credentials
        if not admin_token:
            raise HTTPException(
                status_code=403, detail="Registration is closed. An admin must add new users."
            )
        # Never trust the token's own embedded `role` claim here — nothing revokes a
        # token on role change or account deletion (only logout() does), so a demoted
        # or deleted admin's still-unexpired token would otherwise keep this endpoint
        # open indefinitely (found 2026-09-07). Re-fetch the user fresh from disk, the
        # same way get_current_user()/require_admin do for every other admin-gated path.
        payload = auth_service.decode_token(admin_token)
        admin_user = auth_service.get_user_by_id(payload["sub"]) if payload else None
        if not admin_user or admin_user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Only admins can register new users.")

    role = "admin" if is_first_user else "member"
    try:
        user = auth_service.create_user(
            req.email,
            req.password,
            req.name,
            role=role,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    token = auth_service.create_token(user)
    _set_auth_cookie(response, token, auth_service.get_effective_session_minutes())
    effective = get_effective_disabled(
        user.get("feature_role", "member"),
        user.get("disabled_modules", []),
        user_name=user.get("name"),
        enabled_modules=user.get("enabled_modules"),
    )
    return {
        "id": user["id"],
        "name": user["name"],
        "role": user["role"],
        "disabled_modules": effective,
        "timezone": user.get("timezone", "UTC"),
        "accent_color": user.get("accent_color"),
        "dark_mode": user.get("dark_mode", "system"),
        "background": user.get("background"),
        "density": user.get("density", "comfortable"),
        "corner_style": user.get("corner_style", "rounded"),
    }


def _login_response(user: dict) -> dict:
    """The user-profile shape returned on a successful /login (and, via
    2fa/verify-login, the equivalent shape once the second factor clears) —
    pulled out so both call sites stay byte-for-byte identical rather than
    two hand-copied dicts drifting apart."""
    effective = get_effective_disabled(
        user.get("feature_role", "member"),
        user.get("disabled_modules", []),
        user_name=user.get("name"),
        enabled_modules=user.get("enabled_modules"),
    )
    return {
        "id": user["id"],
        "name": user["name"],
        "role": user["role"],
        "disabled_modules": effective,
        "timezone": user.get("timezone", "UTC"),
        "accent_color": user.get("accent_color"),
        "dark_mode": user.get("dark_mode", "system"),
        "background": user.get("background"),
        "density": user.get("density", "comfortable"),
        "corner_style": user.get("corner_style", "rounded"),
    }


@router.post("/login")
def login(req: LoginRequest, response: Response, _rl: None = Depends(_login_limit)):
    user, locked = auth_service.login_attempt(req.email, req.password)
    if locked:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {locked} seconds.",
        )
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.get("totp_enabled"):
        return {
            "totp_required": True,
            "pending_token": totp_service.create_pending_token(user, mode="cookie"),
        }
    token = auth_service.create_token(user)
    _set_auth_cookie(response, token, auth_service.get_effective_session_minutes())
    return _login_response(user)


@router.post("/logout")
def logout(response: Response, current_user: dict = Depends(get_current_user)):
    jti = current_user.get("_jti")
    exp = current_user.get("_exp")
    if jti:
        auth_service.revoke_token(jti, exp)
    _clear_auth_cookie(response)
    return {"ok": True}


@router.post("/token")
def get_token(req: LoginRequest, _rl: None = Depends(_login_limit)):
    """Return a plain Bearer token for CLI / programmatic clients.
    Browser sessions should use /login (sets HttpOnly cookie instead)."""
    user, locked = auth_service.login_attempt(req.email, req.password)
    if locked:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {locked} seconds.",
        )
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.get("totp_enabled"):
        return {
            "totp_required": True,
            "pending_token": totp_service.create_pending_token(user, mode="bearer"),
        }
    return {"token": auth_service.create_token(user)}
