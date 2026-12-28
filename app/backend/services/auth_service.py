"""User authentication — JWT tokens, password hashing, user registry."""

import logging
import re
import threading
import time
import uuid as uuid_module
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jose import JWTError, jwt
from passlib.context import CryptContext

from config import settings
from services import db
from services.store import collection, documents, finance_docs, kv, user_kv
from services.store import users as users_store

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
logger = logging.getLogger(__name__)

# A fixed dummy bcrypt hash. When authenticate() is called with an unknown email
# we still run a bcrypt verification against this hash so the response time does
# not reveal whether the email exists (constant-time login — blocks timing-based
# user enumeration). It never matches any real password.
_DUMMY_HASH = pwd_context.hash("logcore-dummy-password-never-matches")

# --- Account-scoped login lockout -------------------------------------------
# The per-IP rate limiter (services/rate_limiter.py) throttles a single source
# address, but does nothing against distributed credential-stuffing where many
# IPs each try a few passwords against ONE account. This adds a per-account
# (email-keyed) sliding-window lockout as a second layer.
#
# It is a *temporary* lock, not a permanent one: after _LOCKOUT_THRESHOLD failed
# attempts inside _LOCKOUT_WINDOW seconds the account is refused until the oldest
# failure ages out of the window, then it auto-recovers. Failures are only
# recorded for genuine bad-credential attempts (the router checks the lock BEFORE
# authenticating, so attempts made while already locked never extend it) — so an
# attacker cannot keep a victim permanently locked out by hammering their email.
# In-memory only (resets on restart), consistent with the rate limiter; safe for
# the single-worker uvicorn deployment.
_LOCKOUT_THRESHOLD = 10
_LOCKOUT_WINDOW = 900  # seconds (15 min)
_failed_logins: dict[str, list[float]] = {}
_login_lock = threading.Lock()


def account_lock_remaining(email: str) -> int:
    """Seconds until the account can be tried again, or 0 if not locked."""
    key = email.lower()
    now = time.monotonic()
    with _login_lock:
        fails = [t for t in _failed_logins.get(key, []) if now - t < _LOCKOUT_WINDOW]
        if fails:
            _failed_logins[key] = fails
        else:
            _failed_logins.pop(key, None)
        if len(fails) >= _LOCKOUT_THRESHOLD:
            return max(1, int(_LOCKOUT_WINDOW - (now - fails[0])))
        return 0


def record_failed_login(email: str) -> None:
    """Record a bad-credential attempt for the account's lockout window."""
    key = email.lower()
    now = time.monotonic()
    with _login_lock:
        fails = [t for t in _failed_logins.get(key, []) if now - t < _LOCKOUT_WINDOW]
        fails.append(now)
        _failed_logins[key] = fails


def clear_failed_login(email: str) -> None:
    """Reset the failure counter after a successful login."""
    with _login_lock:
        _failed_logins.pop(email.lower(), None)


def login_attempt(email: str, password: str) -> tuple[dict | None, int]:
    """Authenticate with account-scoped lockout applied.

    Returns (user, lock_remaining_seconds):
      - lock_remaining > 0 → account temporarily locked; user is None. The caller
        must NOT reveal whether the credentials were valid.
      - user is None, lock 0 → bad credentials (a failure has been recorded).
      - user set → success (the failure counter has been cleared).
    """
    remaining = account_lock_remaining(email)
    if remaining > 0:
        return None, remaining
    user = authenticate(email, password)
    if user is None:
        record_failed_login(email)
        return None, 0
    clear_failed_login(email)
    return user, 0


# Allowed characters in user names — prevents path traversal
_NAME_RE = re.compile(r"^(?=.*[A-Za-z0-9])[A-Za-z0-9 '_\-]{1,60}$")

# Runtime settings an admin changes in the app (session length, 2FA policy, ...).
_SETTINGS_KEY = "system_settings"


def user_count() -> int:
    return users_store.count()


def admin_count() -> int:
    return users_store.count(role="admin")


def all_users() -> list[dict]:
    """Every account, complete (password hash included). For server-side use;
    pick fields before returning any of it to a client."""
    return users_store.list_all()


def get_user_by_email(email: str) -> dict | None:
    return users_store.get_by_email(email.lower())


def get_user_by_id(user_id: str) -> dict | None:
    return users_store.get(user_id)


def get_user_by_name(name: str) -> dict | None:
    return users_store.get_by_name(name)


def update_user(user_id: str, updates: dict) -> dict | None:
    return users_store.update(user_id, updates)


def change_email(user_id: str, new_email: str) -> dict:
    """Self-service email change. The unique rule on the email column makes
    the check-and-write one step, so a concurrent registration can't land on
    the same address in between."""
    try:
        user = users_store.update(user_id, {"email": new_email.lower()})
    except users_store.DuplicateUser as exc:
        raise ValueError("Email already in use") from exc
    if user is None:
        raise ValueError("User not found")
    return user


def get_system_settings() -> dict:
    """The runtime settings block (session length, 2FA policy, ...)."""
    return kv.get(_SETTINGS_KEY, {})


def update_system_settings(updates: dict) -> dict:
    """Merge updates into the runtime settings block and persist."""
    return kv.update(_SETTINGS_KEY, lambda current: {**(current or {}), **updates}, default={})


def get_effective_session_minutes() -> int:
    """Instance-wide session length in minutes, admin-configurable via runtime settings."""
    return get_system_settings().get("session_minutes", settings.access_token_expire_minutes)


def personal_value(raw):
    """Per-user settings that used to be stored per workspace
    (`{"personal": x, "business": y}`) are now a single value. Reads either
    shape; only what applied to the personal space survives."""
    if isinstance(raw, dict):
        return raw.get("personal")
    return raw


def get_user_timezone(user_name: str) -> str:
    user = get_user_by_name(user_name)
    return (user or {}).get("timezone", "UTC")


def today_for_user(user_name: str) -> date:
    """Return today's date in the user's local timezone."""
    tz_str = get_user_timezone(user_name)
    try:
        return datetime.now(ZoneInfo(tz_str)).date()
    except (ZoneInfoNotFoundError, Exception):
        logger.warning(
            "Invalid timezone '%s' for user '%s', falling back to UTC",
            tz_str,
            user_name,
        )
        return datetime.now(timezone.utc).date()


# A member who can never sign in (a baby): no password, no usable credential.
NO_LOGIN_HASH = "!no-login"


def verify_password(plain: str, hashed: str) -> bool:
    if not hashed or hashed == NO_LOGIN_HASH:
        return False
    return pwd_context.verify(plain, hashed)


def is_no_login(user: dict | None) -> bool:
    return bool(user) and (bool(user.get("no_login")) or bool(user.get("helper_off")) or user.get("hashed_password") == NO_LOGIN_HASH)


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def household_timezone() -> str:
    """The household's timezone: the oldest admin's valid, non-UTC zone, else "UTC".
    New accounts start with this so invited/helper/guest accounts don't show UTC times."""
    admins = [u for u in users_store.list_all() if u.get("role") == "admin"]
    admins.sort(key=lambda u: u.get("created_at") or "")
    for u in admins:
        tz = u.get("timezone")
        if tz and tz != "UTC":
            try:
                ZoneInfo(tz)
            except Exception:
                continue
            return tz
    return "UTC"


def create_user(
    email: str,
    password: str,
    name: str,
    role: str = "member",
    timezone: str | None = None,
) -> dict:
    if not timezone:
        timezone = household_timezone()
    # Validate name — prevents path traversal and markdown injection
    if not _NAME_RE.match(name):
        raise ValueError(
            "Name must be 1–60 characters and may only contain letters, numbers, "
            "spaces, apostrophes, hyphens, and underscores."
        )

    # Safety net: RegisterRequest/CreateUserRequest already enforce min_length=8
    # at the API layer, but this service function is also called directly (e.g.
    # by tests and other services) — reject an empty password here too, rather
    # than letting a caller that bypasses request validation silently create an
    # account with no real password.
    if not password:
        raise ValueError("Password is required")

    user = {
        "id": str(uuid_module.uuid4()),
        "email": email.lower(),
        "name": name,
        "role": role,
        "hashed_password": hash_password(password),
        "timezone": timezone,
        "created_at": datetime.now(ZoneInfo("UTC")).isoformat(),
    }
    try:
        users_store.insert(user)
    except users_store.DuplicateUser as exc:
        if exc.field == "name":
            raise ValueError("That name is already taken") from exc
        raise ValueError("Email already registered") from exc
    return user


def create_member_no_login(name: str, timezone: str = "UTC", member_id: str | None = None) -> dict:
    """A household member with no password and no way to sign in (a baby). Idempotent by name:
    an existing account of that name is returned unchanged. The email is a reserved
    address that can't receive mail."""
    if not _NAME_RE.match(name):
        raise ValueError("Name must be 1-60 characters: letters, numbers, spaces, apostrophes, hyphens, underscores.")
    existing = users_store.get_by_name(name)
    if existing:
        return existing
    uid = member_id or str(uuid_module.uuid4())
    user = {
        "id": uid,
        "email": f"member-{uid}@no-login.invalid",
        "name": name,
        "role": "member",
        "hashed_password": NO_LOGIN_HASH,
        "no_login": True,
        "timezone": timezone,
        "created_at": datetime.now(ZoneInfo("UTC")).isoformat(),
    }
    users_store.insert(user)
    return user


_SAFE_FIELDS = {"id", "email", "name", "role", "created_at"}


def list_users() -> list[dict]:
    return [{k: v for k, v in u.items() if k in _SAFE_FIELDS} for u in users_store.list_all()]


def update_user_role(user_id: str, role: str) -> dict:
    user = users_store.update(user_id, {"role": role})
    if user is None:
        raise ValueError("User not found")
    return {k: v for k, v in user.items() if k in _SAFE_FIELDS}


def delete_user(user_id: str) -> None:
    """Remove the account and every database record stored under its name, in
    one transaction. (Files in the person's Brain folder are the caller's job:
    see user_deletion_service.)"""
    with db.transaction():
        user = users_store.get(user_id)
        if user is None or not users_store.delete(user_id):
            raise ValueError("User not found")
        user_kv.delete_owner(user["name"])
        collection.delete_owner_everywhere(user["name"])
        documents.delete_store(user["name"])
        finance_docs.delete_owner(user["name"])
    # A deleted account's keys must die with it — require_api_key would already
    # reject them (no user), but revoking makes that explicit and visible in the list.
    from services.api_key_service import revoke_all_for_user

    revoke_all_for_user(user_id)


def authenticate(email: str, password: str) -> dict | None:
    user = get_user_by_email(email)
    # Always run a bcrypt verification — against the real hash if the user exists,
    # otherwise against a fixed dummy hash — so both paths take the same time and
    # an unknown vs. known email can't be distinguished by response latency.
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if is_no_login(user):
        verify_password(password, _DUMMY_HASH)  # same timing as a bad password
        return None
    if not verify_password(password, user["hashed_password"]):
        return None
    return user


def create_token(user: dict) -> str:
    if is_no_login(user):
        raise ValueError("This member cannot sign in")
    session_minutes = get_effective_session_minutes()
    payload = {
        "sub": user["id"],
        "jti": str(uuid_module.uuid4()),
        "name": user["name"],
        "role": user["role"],
        "exp": datetime.now(ZoneInfo("UTC")) + timedelta(minutes=session_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict | None:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != settings.algorithm:
            return None
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        jti = payload.get("jti")
        if jti and is_revoked(jti):
            return None
        return payload
    except JWTError:
        return None


def revoke_token(jti: str, exp: int | None = None) -> None:
    """Sign a session token out for good. It is remembered until the moment it
    would have expired anyway (or for one full session length when the caller
    doesn't know the expiry)."""
    if exp is not None:
        expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
    else:
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=get_effective_session_minutes())
    try:
        users_store.revoke_token(jti, expires_at)
    except Exception as exc:
        logger.warning("Could not persist revoked JTI %s: %s", jti, exc)
        raise


def is_revoked(jti: str) -> bool:
    return users_store.is_token_revoked(jti)


def cleanup_revoked_jtis() -> int:
    """Forget revoked tokens that have expired. Returns how many were removed."""
    return users_store.purge_expired_tokens()
