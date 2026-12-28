import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings
from migrations.importer import run as run_file_import
from migrations.runner import run_pending as run_migrations
from migrations.schema import run_pending as run_schema_migrations
from module_registry import register_routers
from routers import (
    ai_settings,
    ai_usage,
    auth,
    brain,
    export,
    features,
    health,
    help,
    mcp,
    mod_store,
    presence,
    priorities,
    push,
    pwa,
    search,
    setup,
    suggestions,
    tags,
    today,
    trash,
    update,
    welcome_back,
)
from scheduler import start as start_scheduler
from services import db, documents_service, mod_store_service
from services.hosting_service import effective_domain_url, effective_trust_proxy_headers
from services.update_service import get_installed_version

logger = logging.getLogger("logcore")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _startup_checks()
    # PostgreSQL first: wait for it, then bring the schema up to date. Either
    # failing stops startup (a half-built schema must never serve requests).
    db.open_pool()
    run_schema_migrations()
    # File-era migrations work on the old JSON files; the importer then copies
    # each record family into the database once (see migrations/importer.py).
    run_migrations()
    run_file_import()
    mod_store_service.ensure_locked_installed()
    # Pick up markdown files changed outside the app since the last start.
    documents_service.reconcile()
    # Module routers are wired up here, AFTER migrations — a locked module's
    # installed_modules.json entry is seeded by its own upgrade migration, so
    # registering any earlier (e.g. at plain import time) would silently skip
    # it on a fresh boot. See module_registry.py's register_routers() docstring
    # for the fail-loud-on-locked-module-failure behavior.
    app.state.active_module_ids = register_routers(app)
    # The SPA catch-all must be added AFTER every router above (core and
    # module) — Starlette matches by insertion order, and this wildcard would
    # otherwise shadow any route added after it. See spa_fallback()'s docstring.
    if static_dir.exists():
        app.add_api_route(
            "/{full_path:path}", spa_fallback, methods=["GET"], include_in_schema=False
        )
    _warm_share_index()
    _announce_whats_new()
    start_scheduler()
    yield
    db.close_pool()


def _announce_whats_new() -> None:
    """On a version bump, notify every user's inbox once and open the banner window."""
    try:
        from services.whats_new_service import announce_if_updated

        announce_if_updated()
    except Exception:
        logger.exception("whats-new announcement failed")


def _warm_share_index() -> None:
    """Rebuild the share-routing caches from the Brain on boot."""
    try:
        from services.dashboard_index import rebuild_index as rebuild_dashboard_index

        rebuild_dashboard_index()
    except Exception:
        logger.exception("dashboard index rebuild failed (will lazy-build on first use)")


def _startup_checks() -> None:
    if settings.allowed_origins.strip() == "*":
        # DynamicCORSMiddleware._is_allowed() ignores this env var entirely
        # once a real domain is on file in brain/hosting.json (Admin ->
        # Hosting) — it compares only against that domain in that branch. So
        # an instance with a real domain configured is already safe in
        # practice regardless of this static env var, and refusing to start
        # here would be checking a value the app doesn't even use at request
        # time. This also permanently closes a real deadlock discovered
        # 2026-08-22: two already-deployed instances silently failed every
        # auto-update for over a week because this check (added 2026-08-14)
        # only shipped in a later commit than the one they were stuck on —
        # the shell-script self-heal for exactly this situation existed, but
        # lived in the same stuck commit's future, unreachable by definition.
        # A check that consults the live, already-working config source
        # instead of a static pre-boot env var can't strand itself this way.
        configured_domain = effective_domain_url()
        if configured_domain:
            logger.warning(
                "ALLOWED_ORIGINS is '*', but a real domain (%s) is already "
                "configured via Admin -> Hosting, so CORS is already scoped "
                "to that domain in practice. Set ALLOWED_ORIGINS to match in "
                "docker/.env to silence this warning.",
                configured_domain,
            )
        elif settings.allow_insecure_cors:
            logger.critical(
                "\n"
                "╔══════════════════════════════════════════════════════╗\n"
                "║  SECURITY WARNING: CORS allows all origins ('*').     ║\n"
                "║  Running only because ALLOW_INSECURE_CORS=true.       ║\n"
                "║  NEVER expose this instance to a network in this      ║\n"
                "║  state — any website can read authenticated           ║\n"
                "║  responses via a visiting user's browser.             ║\n"
                "╚══════════════════════════════════════════════════════╝"
            )
        else:
            # No real domain on file yet and no explicit insecure opt-in.
            # Refusing to start here (the original 2026-08-14 behavior) has
            # a real cost: it can brick a fresh instance before the owner
            # can even reach Admin -> Hosting to configure a domain in the
            # first place. Falling back to a narrow, loopback-only default
            # instead is strictly safer than wildcard and doesn't block
            # normal use — same-origin requests (the standard way this app
            # is accessed: frontend and API served from one origin, whether
            # that's localhost, a LAN IP, or a real domain/tunnel) are never
            # subject to CORS at all, so this only ever blocks genuine
            # cross-origin requests, exactly the thing worth blocking by
            # default until a real domain is explicitly configured.
            settings.allowed_origins = "http://localhost:8000,http://127.0.0.1:8000"
            logger.warning(
                "ALLOWED_ORIGINS is '*' and no Admin -> Hosting domain is "
                "configured yet — falling back to localhost-only CORS "
                "instead of refusing to start. Configure Admin -> Hosting "
                "with your real domain, or set ALLOWED_ORIGINS in "
                "docker/.env, to remove this warning."
            )

    if not settings.cookie_secure:
        logger.warning(
            "COOKIE_SECURE is False — auth cookies will be sent over plain HTTP. "
            "Only acceptable for local development. Set COOKIE_SECURE=true in production."
        )

    if settings.secret_key in ("change-me-in-production", ""):
        if settings.allow_insecure_secret_key:
            logger.critical(
                "\n"
                "╔══════════════════════════════════════════════════════╗\n"
                "║  SECURITY WARNING: SECRET_KEY is the default/empty    ║\n"
                "║  insecure value. Running only because                 ║\n"
                "║  ALLOW_INSECURE_SECRET_KEY=true. NEVER expose this     ║\n"
                "║  instance to a network in this state.                 ║\n"
                "╚══════════════════════════════════════════════════════╝"
            )
        else:
            # Fail closed: a default/empty signing key lets anyone forge a valid
            # admin token offline. Refuse to start rather than run silently
            # insecure. launch.sh generates a strong key, so real deploys never
            # hit this; local dev can opt out with ALLOW_INSECURE_SECRET_KEY=true.
            logger.critical(
                "SECRET_KEY is the default/empty insecure value — refusing to start. "
                "Set a strong SECRET_KEY in docker/.env (launch.sh generates one), "
                "or set ALLOW_INSECURE_SECRET_KEY=true for local development only."
            )
            sys.exit(1)

    bp = settings.brain_path
    if not bp.exists():
        logger.error(
            "Brain directory '%s' does not exist. "
            "Check your BRAIN_PATH env var and volume mount — the app will not work correctly.",
            bp,
        )
    else:
        template = bp / "USERS" / "_template"
        if not template.exists():
            logger.error(
                "Brain template missing at '%s'. "
                "The setup wizard will fail for new users. Restore from backup or re-clone the repo.",
                template,
            )
        system_files = ["AGENTS.md", "SOUL.md", "USERS.md"]
        for fname in system_files:
            if not (bp / fname).exists():
                logger.warning("Brain system file missing: '%s/%s'.", bp, fname)

    try:
        ZoneInfo(settings.scheduler_timezone)
    except (ZoneInfoNotFoundError, Exception):
        logger.error(
            "SCHEDULER_TIMEZONE '%s' is not a valid IANA timezone — "
            "the scheduler will fail to start. Check your .env file.",
            settings.scheduler_timezone,
        )


app = FastAPI(
    title="LogCore OS",
    version=get_installed_version(),
    lifespan=lifespan,
    # /docs, /redoc, and /openapi.json are unauthenticated by default in FastAPI —
    # anyone who can reach the instance can enumerate the entire API surface (every
    # route, param, and schema) with no login required. Off by default; opt in with
    # ENABLE_API_DOCS=true for local development or a controlled debugging session.
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    """An uncaught exception anywhere below would otherwise fall through to
    Starlette's default ServerErrorMiddleware, which returns a PLAIN-TEXT
    body ("Internal Server Error") — not JSON. The frontend's request()
    helper calls res.json() unconditionally on every non-401/204 response
    (api.js), so that plain-text body gets fed straight into JSON.parse.
    Safari/WebKit's parse error for non-JSON input is its own opaque
    "The string did not match the expected pattern." — surfaced verbatim as
    the error message with no indication anything went wrong server-side
    (found via a real push-notification bug, 2026-08-15, see docs/MEMORY.md).
    Always return real JSON here so every client gets a parseable error body
    and the actual exception is never swallowed from the server logs.
    """
    logger.error(
        "Unhandled exception on %s %s: %s", request.method, request.url.path, exc, exc_info=exc
    )
    return Response(
        content='{"detail": "Internal server error"}',
        status_code=500,
        media_type="application/json",
    )


def _is_https_request(request: Request) -> bool:
    """True when the response will reach the client over HTTPS.

    Behind the Cloudflare tunnel / a reverse proxy the hop to the app is plain
    HTTP, so we also honour X-Forwarded-Proto and treat any configured public
    domain (Admin → Hosting) as HTTPS. We deliberately do NOT send HSTS on a
    plain-HTTP LAN instance — that would lock the browser into HTTPS-only and
    break a dev/LAN deployment that has no TLS.

    X-Forwarded-Proto is only trusted when TRUST_PROXY_HEADERS is on — same
    gate services/rate_limiter.py's _client_ip() applies to X-Forwarded-For.
    An instance exposed directly (no reverse proxy) must never honor a
    client-supplied header here, since a client can otherwise spoof "https"
    on a plain-HTTP request to have the browser told the connection is secure.
    """
    if request.url.scheme == "https":
        return True
    if effective_trust_proxy_headers():
        if request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https":
            return True
    return bool(effective_domain_url())


# Content-Security-Policy for the bundled SPA.
#   script-src 'self'            — all JS is bundled; the one inline SW-registration
#                                  script was moved into main.jsx so no 'unsafe-inline'
#                                  is needed here (that's the part that actually
#                                  contains an XSS attacker's payload).
#   style-src … 'unsafe-inline'  — React sets element style="" attributes (dynamic
#                                  colors/backgrounds); style attrs can't use a nonce,
#                                  so inline styles are unavoidable. Fonts CSS is
#                                  served from fonts.googleapis.com.
#   font-src fonts.gstatic.com   — the Inter web font files.
#   connect-src 'self'           — the API is same-origin; AI calls happen server-side.
_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "manifest-src 'self'; "
    "worker-src 'self'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = _CSP
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # Disable browser features the app never uses, so an injected script can't
        # reach for the camera/mic/geolocation etc.
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )
        # Only force HTTPS when we're actually being served over HTTPS — never on a
        # plain-HTTP LAN instance (see _is_https_request).
        if _is_https_request(request):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


class DynamicCORSMiddleware(BaseHTTPMiddleware):
    """CORS middleware that reads allowed origins from brain/hosting.json at request time.

    Reflects the request Origin header (never sends '*') so credentials work per the CORS
    spec. When a domain_url is set via Admin → Hosting, only that origin is permitted.
    Falls back to settings.allowed_origins when no domain is configured.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        origin = request.headers.get("origin", "")

        if request.method == "OPTIONS":
            response = Response(status_code=200)
        else:
            response = await call_next(request)

        if origin and self._is_allowed(origin):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )
            response.headers["Access-Control-Allow-Headers"] = "*"
            if request.method == "OPTIONS":
                response.headers["Access-Control-Max-Age"] = "600"

        return response

    @staticmethod
    def _is_allowed(origin: str) -> bool:
        domain = effective_domain_url()
        if domain:
            return origin.rstrip("/") == domain.rstrip("/")
        # No domain configured: fall back to env-var setting
        allowed = settings.allowed_origins.strip()
        if allowed == "*":
            return True
        return origin in {o.strip() for o in allowed.split(",") if o.strip()}


class HelperGateMiddleware:
    """Deny by default for Guest (helper) accounts: on every /api route a Guest may only call what
    their toggled sections allow (services/helper_sections.py). Not signed in, or not a Guest: untouched.
    A pure ASGI middleware so it runs before any route and covers routes added later by modules."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            from services import api_key_service, auth_service, helper_sections

            headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            token = ""
            for part in headers.get("cookie", "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "lc_token":
                    token = v
            bearer = headers.get("authorization", "")
            if not token and bearer.lower().startswith("bearer "):
                token = bearer[7:].strip()
            user = None
            if token.startswith(api_key_service.KEY_PREFIX):
                rec = api_key_service.authenticate(token)
                user = auth_service.get_user_by_id(rec["user_id"]) if rec else None
            elif token:
                payload = auth_service.decode_token(token)
                user = auth_service.get_user_by_id(payload["sub"]) if payload else None
            if user and helper_sections.is_helper(user):
                if not helper_sections.allowed(user, scope["method"], scope["path"]):
                    resp = Response(
                        content='{"detail":"Your account can only use the sections a parent switched on."}',
                        status_code=403,
                        media_type="application/json",
                    )
                    await resp(scope, receive, send)
                    return
        await self.app(scope, receive, send)


app.add_middleware(HelperGateMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(DynamicCORSMiddleware)

app.include_router(health.router, prefix="/api/v1/health", tags=["health"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(priorities.router, prefix="/api/v1/priorities", tags=["priorities"])
app.include_router(tags.router, prefix="/api/v1/tags", tags=["tags"])
app.include_router(today.router, prefix="/api/v1/today", tags=["today"])
app.include_router(search.router, prefix="/api/v1/search", tags=["search"])
app.include_router(setup.router, prefix="/api/v1/setup", tags=["setup"])
app.include_router(brain.router, prefix="/api/v1/brain", tags=["brain"])
app.include_router(export.router, prefix="/api/v1/user", tags=["export"])
app.include_router(push.router, prefix="/api/v1/push", tags=["push"])
app.include_router(suggestions.router, prefix="/api/v1/suggestions", tags=["suggestions"])
app.include_router(ai_settings.router, prefix="/api/v1/auth", tags=["ai-settings"])
app.include_router(features.router, prefix="/api/v1/auth", tags=["features"])
app.include_router(update.router, prefix="/api/v1/update", tags=["update"])
app.include_router(help.router, prefix="/api/v1/help", tags=["help"])
app.include_router(ai_usage.router, prefix="/api/v1/ai-usage", tags=["ai-usage"])
app.include_router(presence.router, prefix="/api/v1/presence", tags=["presence"])
app.include_router(mod_store.router, prefix="/api/v1/mod-store", tags=["mod-store"])
app.include_router(welcome_back.router, prefix="/api/v1/welcome-back", tags=["welcome-back"])
app.include_router(pwa.router, prefix="/api/v1/pwa", tags=["pwa"])
app.include_router(trash.router, prefix="/api/v1/trash", tags=["trash"])
app.include_router(mcp.router, prefix="/api/v1/mcp", tags=["mcp"])

# Serve React frontend — must come last
static_dir = Path(__file__).parent.parent / "frontend" / "dist"
_static_root = static_dir.resolve()

if static_dir.exists():
    # Serve the built JS/CSS bundle. Mounted at /static (Vite assetsDir) — NOT /assets,
    # which is an app page route and must fall through to the SPA handler.
    if (static_dir / "static").exists():
        app.mount("/static", StaticFiles(directory=str(static_dir / "static")), name="static")


async def spa_fallback(full_path: str):
    """SPA catch-all — serve the file if it exists, otherwise index.html for client-side routing.

    Registered from lifespan(), not as a plain @app.get decorator — it must
    land in app.router.routes AFTER every module router (core AND
    dynamically-registered), since Starlette matches routes by insertion
    order and this wildcard would otherwise shadow them. Module routers are
    only registered inside lifespan(), after migrations run (a locked
    module's install state depends on its own upgrade migration having
    already applied) — so the catch-all has to be registered there too, in
    the correct order, rather than at plain import time like the rest of
    this file's routers.
    """
    candidate = (static_dir / full_path).resolve()
    # Containment check prevents path traversal outside the dist directory
    if candidate.is_relative_to(_static_root) and candidate.is_file():
        headers = {}
        # Cache root images (login banner, icons) so re-visits/logout don't
        # re-fetch and re-paint them. Bundle assets live under /static (hashed,
        # cached by their own mount); sw.js must stay revalidated.
        if candidate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".avif", ".svg", ".ico"}:
            headers["Cache-Control"] = "public, max-age=86400"
        return FileResponse(str(candidate), headers=headers)
    # no-cache: always revalidate before serving, but allow storage (needed for iOS PWA)
    return FileResponse(str(static_dir / "index.html"), headers={"Cache-Control": "no-cache"})
