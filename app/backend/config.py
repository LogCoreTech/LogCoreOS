from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    brain_path: Path = Path("/data/brain")
    # Private layer folder (own modules, brand, AI family notes) — mounted
    # read-only at /layer by docker-compose; empty = no layer.
    layer_path: str = ""
    # PostgreSQL (records). Set by docker-compose; a unix-socket URL by default,
    # e.g. postgresql://logcore@/logcore?host=/var/run/postgresql
    database_url: str = ""
    database_pool_size: int = Field(10, ge=2, le=50)
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    # Fallback only — per-user session_minutes (set at registration or in Settings) takes precedence
    access_token_expire_minutes: int = 10080  # 7 days

    # AI provider — "anthropic" or "openai" (covers any OpenAI-compatible endpoint)
    ai_provider: str = "anthropic"
    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-4-6"
    ai_api_key: str = ""  # generic key for OpenAI-compatible providers
    ai_base_url: str = ""  # custom endpoint; empty = provider default

    # Web Search — Tavily (https://tavily.com — free tier: 1 000 searches/month)
    # Required for Research mode web search. Leave empty to disable.
    tavily_api_key: str = ""

    # How many days the "What's New" banner stays visible after an app update.
    whats_new_days: int = Field(5, ge=0, le=60)

    # Web Push / VAPID — identifies the sender to a push service if it ever
    # needs to contact you about this instance's pushes (e.g. rate-limit
    # abuse). Set to a real email you control (bare address — wrapped in
    # mailto: automatically) or a full "https://your-domain" URL. The
    # placeholder default is syntactically valid but not a real contact point;
    # some push services (Apple's included) are stricter about honoring an
    # obviously-fake subject, so an unreachable placeholder is a plausible
    # cause of pushes silently not arriving. See docker/.env.example.
    vapid_subject: str = "logcore@localhost"

    # Escape hatch for local development ONLY. When False (default) the app refuses
    # to start with the placeholder/empty SECRET_KEY, because that key lets anyone
    # mint a valid admin token offline. Set to true to run locally without setting a
    # real key. Never set this on a networked/production instance.
    allow_insecure_secret_key: bool = False

    # Escape hatch for local development ONLY. When False (default) the app refuses
    # to start with wildcard CORS (ALLOWED_ORIGINS="*"), because every real deployment
    # binds the port non-loopback (the Docker image always runs `uvicorn --host 0.0.0.0`)
    # and a wildcard origin lets any website read authenticated responses via a
    # victim's browser. Set to true to run locally with the "*" default unset.
    # Never set this on a networked/production instance.
    allow_insecure_cors: bool = False

    # Set to False only for local HTTP development; always True in production
    cookie_secure: bool = True

    # CORS — comma-separated origins, or "*" for development
    allowed_origins: str = "*"

    # Scheduler timezone — must be a valid IANA tz string
    scheduler_timezone: str = "America/Chicago"
    morning_digest_hour: int = Field(6, ge=0, le=23)  # 0–23, in scheduler_timezone
    overdue_check_hour: int = Field(19, ge=0, le=23)  # 0–23, in scheduler_timezone

    # Set to true when running behind a trusted reverse proxy (nginx, Caddy).
    # Allows the rate limiter to read the real client IP from X-Forwarded-For.
    # Leave false when the app is exposed directly — otherwise clients can spoof IPs.
    trust_proxy_headers: bool = False

    # Off by default: FastAPI's auto-generated /docs (Swagger UI), /redoc, and
    # /openapi.json let anyone unauthenticated enumerate the entire API surface
    # (every route, param, and schema) — real reconnaissance value for an
    # attacker, zero value to a normal user. Set to true only for local
    # development or a controlled debugging session, never on a networked
    # instance.
    enable_api_docs: bool = False

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
