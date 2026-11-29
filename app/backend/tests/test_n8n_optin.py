"""n8n is opt-in (2026-11-15): the bundled container only exists when the `n8n`
compose profile is on. With it off, the app must quietly do nothing — no error
logs, no failed starts — and say so clearly instead of showing a broken
connection."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import docker
import pytest
from fastapi import HTTPException

from services import n8n_service


@pytest.fixture()
def no_container(monkeypatch):
    def _missing():
        raise docker.errors.NotFound("no such container: logcore-n8n")

    monkeypatch.setattr(n8n_service, "_bundled_container", _missing)


@pytest.fixture()
def docker_down(monkeypatch):
    def _down():
        raise docker.errors.DockerException("cannot connect")

    monkeypatch.setattr(n8n_service, "_bundled_container", _down)


def test_state_is_absent_when_there_is_no_container(brain, no_container):
    assert n8n_service.bundled_state() == "absent"
    assert n8n_service.not_enabled() is True


def test_an_unreachable_docker_is_unknown_not_absent(brain, docker_down):
    # Never tell an admin "n8n isn't turned on" just because Docker hiccuped.
    assert n8n_service.bundled_state() == "unknown"
    assert n8n_service.not_enabled() is False


def test_a_present_container_is_enabled(brain, monkeypatch):
    monkeypatch.setattr(n8n_service, "_bundled_container", lambda: object())
    assert n8n_service.bundled_state() == "present"
    assert n8n_service.not_enabled() is False


def test_start_and_stop_quietly_do_nothing_without_a_container(brain, no_container, caplog):
    with caplog.at_level("ERROR", logger="logcore.n8n"):
        n8n_service.start_n8n()
        n8n_service.stop_n8n()
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_reconcile_reports_absent(brain, no_container):
    assert n8n_service.reconcile() == "absent"


def test_status_says_not_enabled(brain, no_container):
    status = n8n_service.test_connection()
    assert status["ok"] is False and status["not_enabled"] is True


def test_an_external_n8n_counts_as_enabled_even_without_the_container(brain, no_container):
    n8n_service.save_config({"url": "https://n8n.example.com", "api_key": "k"})
    assert n8n_service.is_external() is True
    assert n8n_service.not_enabled() is False
    assert "not_enabled" not in n8n_service.test_connection()


@pytest.mark.asyncio
async def test_importing_a_workflow_says_why_it_cant(brain, no_container):
    from fastapi import UploadFile

    from module_packages.automations.backend.router import import_workflow

    upload = UploadFile(filename="wf.json", file=__import__("io").BytesIO(b"{}"))
    with pytest.raises(HTTPException) as exc:
        await import_workflow(
            file=upload, name="", tags="[]", current_user={"name": "Alice"}, _rl=None
        )
    assert exc.value.status_code == 409
    assert "isn't turned on" in exc.value.detail
