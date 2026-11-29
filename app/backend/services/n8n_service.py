"""n8n service — API client and Brain metadata management for the Automations module."""

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import docker as docker_sdk
import httpx

from config import settings
from services.file_service import automations_path, brain_path, read_json, write_json

logger = logging.getLogger("logcore.n8n")

_CONFIG_PATH = lambda: brain_path() / "_system" / "n8n_config.json"


def get_config() -> dict:
    """Read n8n config from Brain; fall back to settings defaults."""
    cfg = read_json(_CONFIG_PATH(), default={})
    return {
        "url": cfg.get("url") or settings.n8n_url,
        "api_key": cfg.get("api_key") or settings.n8n_api_key,
    }


def save_config(cfg: dict) -> None:
    """Merge into the stored config (preserves force_on unless supplied)."""
    existing = read_json(_CONFIG_PATH(), default={})
    existing.update({k: v for k, v in cfg.items() if v is not None})
    write_json(_CONFIG_PATH(), existing)


def is_configured() -> bool:
    return bool(get_config().get("api_key"))


# ── Bundled-container lifecycle ────────────────────────────────────────────────
# n8n is OPT-IN: the bundled logcore-n8n container only exists when the `n8n`
# compose profile is on (COMPOSE_PROFILES=n8n in docker/.env — see
# docker/docker-compose.yml). When it exists it is only kept running when it is
# needed: when at least one workflow is stored, or the admin forces it on.
# Attaching an external n8n instance stops the bundled one. The app controls the
# container via the Docker socket (same mechanism as restart_n8n / the tunnel
# container). With the profile off there is no container, and everything below
# quietly does nothing.

_BUNDLED_HOSTS = ("n8n:5678", "logcore-n8n:5678", "localhost:5678", "127.0.0.1:5678")


def is_external() -> bool:
    """True when the configured URL points at an EXTERNAL n8n (not the bundled one)."""
    cfg = read_json(_CONFIG_PATH(), default={})
    url = (cfg.get("url") or "").strip()
    if not url:
        return False
    return not any(h in url for h in _BUNDLED_HOSTS)


def force_on() -> bool:
    return bool(read_json(_CONFIG_PATH(), default={}).get("force_on"))


def count_workflows() -> int:
    """Total stored workflows across all users."""
    total = 0
    users_dir = brain_path() / "USERS"
    if users_dir.exists():
        for d in users_dir.iterdir():
            if d.is_dir() and not d.name.startswith("_"):
                total += len(read_json(automations_path(d.name), default=[]) or [])
    return total


def _bundled_container():
    return docker_sdk.from_env().containers.get("logcore-n8n")


def bundled_state() -> str:
    """ "present" (the bundled container exists), "absent" (n8n isn't turned on
    for this instance — the compose profile is off), or "unknown" (Docker
    can't be reached right now)."""
    try:
        _bundled_container()
        return "present"
    except docker_sdk.errors.NotFound:
        return "absent"
    except Exception:
        return "unknown"


def not_enabled() -> bool:
    """True when this instance has no bundled n8n (its compose profile is off)
    and no external n8n attached — nothing a workflow could run on."""
    return not is_external() and bundled_state() == "absent"


def start_n8n() -> None:
    try:
        c = _bundled_container()
        if c.status != "running":
            c.start()
    except docker_sdk.errors.NotFound:
        logger.info("n8n isn't turned on for this instance — nothing to start")
    except Exception:
        logger.exception("could not start logcore-n8n container")


def stop_n8n() -> None:
    try:
        c = _bundled_container()
        if c.status == "running":
            c.stop()
    except docker_sdk.errors.NotFound:
        pass  # not turned on — nothing to stop
    except Exception:
        logger.exception("could not stop logcore-n8n container")


def reconcile() -> str:
    """Start/stop the bundled n8n from the two signals + the admin override.
    Returns a short decision string. Never raises."""
    try:
        if is_external():
            stop_n8n()
            return "stopped:external"
        if bundled_state() == "absent":
            return "absent"
        if force_on() or count_workflows() > 0:
            start_n8n()
            return "started"
        stop_n8n()
        return "stopped:idle"
    except Exception:
        logger.exception("n8n reconcile failed")
        return "error"


def _client() -> httpx.Client:
    cfg = get_config()
    return httpx.Client(
        base_url=cfg["url"].rstrip("/"),
        headers={"X-N8N-API-KEY": cfg["api_key"]},
        timeout=15.0,
    )


def test_connection() -> dict:
    """Test n8n connectivity. Returns {ok, url, error?, not_enabled?}.
    `not_enabled` means the bundled n8n isn't turned on for this instance (and
    no external n8n is configured) — the UI explains how to turn it on."""
    cfg = get_config()
    if not_enabled():
        return {
            "ok": False,
            "url": cfg["url"],
            "not_enabled": True,
            "error": "n8n isn't turned on for this instance.",
        }
    try:
        with _client() as c:
            r = c.get("/api/v1/workflows")
            ok = r.status_code < 400
            return {"ok": ok, "url": cfg["url"]}
    except Exception as exc:
        logger.warning("n8n connection test failed: %s", exc)
        return {
            "ok": False,
            "url": cfg["url"],
            "error": "Connection test failed. Check the URL and API key.",
        }


def import_workflow(
    wf_json: dict,
    owner: str,
    name: str | None = None,
    tags: list | None = None,
) -> dict:
    """Import a workflow JSON into n8n and store Brain metadata."""
    wf_json = dict(wf_json)
    if name:
        wf_json["name"] = name

    with _client() as c:
        r = c.post("/api/v1/workflows", json=wf_json)
        r.raise_for_status()
        n8n_data = r.json()

    n8n_id = str(n8n_data.get("id", ""))
    record: dict = {
        "id": str(uuid4()),
        "n8n_id": n8n_id,
        "name": name or wf_json.get("name", "Untitled"),
        "tags": tags or [],
        "active": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_run": None,
    }

    _add_user_record(owner, record)

    return record


def delete_workflow(record_id: str, owner: str) -> None:
    """Delete a workflow from n8n and remove Brain metadata."""
    path = automations_path(owner)
    records = read_json(path, default=[])
    record = next((r for r in records if r["id"] == record_id), None)
    if not record:
        raise ValueError("Workflow not found")
    write_json(path, [r for r in records if r["id"] != record_id])

    n8n_id = record.get("n8n_id")
    if n8n_id:
        try:
            with _client() as c:
                c.delete(f"/api/v1/workflows/{n8n_id}")
        except Exception as exc:
            logger.warning("Failed to delete n8n workflow %s: %s", n8n_id, exc)


def execute_workflow(n8n_id: str) -> dict:
    with _client() as c:
        r = c.post(f"/api/v1/workflows/{n8n_id}/run")
        r.raise_for_status()
        return r.json()


def activate_workflow(n8n_id: str) -> None:
    with _client() as c:
        r = c.post(f"/api/v1/workflows/{n8n_id}/activate")
        r.raise_for_status()


def deactivate_workflow(n8n_id: str) -> None:
    with _client() as c:
        r = c.post(f"/api/v1/workflows/{n8n_id}/deactivate")
        r.raise_for_status()


def get_executions(n8n_id: str, limit: int = 10) -> list:
    with _client() as c:
        r = c.get("/api/v1/executions", params={"workflowId": n8n_id, "limit": limit})
        r.raise_for_status()
        return r.json().get("data", [])


def get_all_workflows(user_name: str) -> list:
    """List a user's workflows from Brain metadata."""
    return read_json(automations_path(user_name), default=[])


def find_workflow(record_id: str, user_name: str) -> dict | None:
    for r in read_json(automations_path(user_name), default=[]):
        if r["id"] == record_id:
            return r
    return None


def update_active_status(record_id: str, user_name: str, active: bool) -> None:
    """Update active flag on a workflow record."""
    path = automations_path(user_name)
    records = read_json(path, default=[])
    for r in records:
        if r["id"] == record_id:
            r["active"] = active
    write_json(path, records)


def update_last_run(record_id: str, user_name: str, timestamp: str) -> None:
    """Update last_run timestamp on a workflow record."""
    path = automations_path(user_name)
    records = read_json(path, default=[])
    for r in records:
        if r["id"] == record_id:
            r["last_run"] = timestamp
    write_json(path, records)


# Only these keys are ever written into docker/n8n.env. The n8n container's
# env is readable by every n8n workflow and n8n admin, so fanning the WHOLE
# secret vault (SECRET_KEY, ANTHROPIC_API_KEY, …) into it would leak app-wide
# secrets to workflow authors. Keys are allowed through only when they're clearly
# n8n-scoped: an N8N_ prefix, or an explicit operator allow-list.
_N8N_ENV_PREFIXES = ("N8N_",)


def _n8n_env_allowed(key: str) -> bool:
    if key.startswith(_N8N_ENV_PREFIXES):
        return True
    extra = {k.strip() for k in os.environ.get("N8N_ENV_ALLOWLIST", "").split(",") if k.strip()}
    return key in extra


def write_n8n_env(secrets: dict) -> None:
    """Write n8n-scoped Infisical secrets to docker/n8n.env for the n8n container.

    Only keys that pass ``_n8n_env_allowed()`` are written — the rest of the vault
    stays out of the workflow-readable env. Set N8N_ENV_ALLOWLIST (comma-separated)
    to pass through any additional non-N8N_-prefixed keys a workflow genuinely needs.
    """
    repo_root = Path(__file__).parent.parent.parent.parent
    env_path = repo_root / "docker" / "n8n.env"
    env_path.parent.mkdir(parents=True, exist_ok=True)
    allowed = {k: v for k, v in secrets.items() if _n8n_env_allowed(k)}
    skipped = len(secrets) - len(allowed)
    lines = [f"{k}={v}" for k, v in allowed.items()]
    env_path.write_text("\n".join(lines) + "\n")
    logger.info(
        "Wrote %d n8n-scoped secret(s) to %s (%d non-n8n key(s) withheld)",
        len(allowed),
        env_path,
        skipped,
    )


def restart_n8n() -> None:
    """Restart logcore-n8n container via Docker SDK."""
    client = docker_sdk.from_env()
    container = client.containers.get("logcore-n8n")
    container.restart()


# ── Internal helpers ───────────────────────────────────────────────────────────


def _add_user_record(user_name: str, record: dict) -> None:
    path = automations_path(user_name)
    records = read_json(path, default=[])
    records.append(record)
    write_json(path, records)
