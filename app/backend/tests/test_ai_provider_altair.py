"""Altair provider: dispatch, reply mapping, fallback, and key hygiene."""

import logging

import httpx
import pytest

from config import settings
from services import ai_provider as ap
from services.file_service import read_json, write_json

URL = "http://altair.test:8000"
KEY = "ALTAIR-SECRET-KEY-123"


def _write(brain, **extra):
    cfg = {"ai_provider": "altair", "ai_base_url": URL, "ai_api_key": KEY}
    cfg.update(extra)
    write_json(settings.brain_path / "ai_settings.json", cfg)


def _fb(**kw):
    d = {
        "ai_fallback_provider": "openai",
        "ai_fallback_api_key": "fbkey",
        "ai_fallback_base_url": "",
        "ai_fallback_model": "gpt-4o",
    }
    d.update(kw)
    return d


class _Resp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._d = data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)

    def json(self):
        return self._d


def test_altair_kind_in_catalog():
    assert ap._dispatch_kind("altair") == "altair"


def test_is_configured_needs_url_and_key(brain):
    _write(brain)
    assert ap.is_ai_configured() is True
    _write(brain, ai_api_key="")
    assert ap.is_ai_configured() is False


def test_chat_dispatches_contract_body(brain, monkeypatch):
    _write(brain)
    seen = {}

    def post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, json=json, headers=headers, timeout=timeout)
        return _Resp(data={"text": "hi", "input_tokens": 5, "output_tokens": 7})

    monkeypatch.setattr(httpx, "post", post)
    out = ap._dispatch("sys", [{"role": "user", "content": "yo"}], 99, "Anthony")
    assert out == ("hi", 5, 7)
    assert seen["url"] == URL + "/api/model/turn"
    assert seen["json"] == {
        "system": "sys",
        "messages": [{"role": "user", "content": "yo"}],
        "max_tokens": 99,
        "user_name": "Anthony",
    }
    assert seen["headers"]["Authorization"] == f"Bearer {KEY}"
    assert seen["timeout"] == 60.0


def test_agent_maps_text_and_tool_calls(brain, monkeypatch):
    _write(brain)
    seen = {}

    def post(url, json=None, headers=None, timeout=None):
        seen.update(json)
        return _Resp(
            data={
                "text": "checking",
                "tool_calls": [{"id": "t1", "name": "add_task", "input": {"title": "milk"}}],
                "usage": {"input_tokens": 11, "output_tokens": 3},
            }
        )

    monkeypatch.setattr(httpx, "post", post)
    tools = [{"name": "add_task", "description": "d", "input_schema": {"type": "object"}}]
    r = ap._dispatch_agent("s", [{"role": "user", "content": "x"}], tools, 50, "Jaylin")
    assert seen["tools"] == tools
    assert r.stop_reason == "tool_use"
    assert r.text == "checking"
    assert r.tool_calls == [ap.ToolCall(id="t1", name="add_task", input={"title": "milk"})]
    assert r.raw_content[-1]["type"] == "tool_use"
    assert (r.input_tokens, r.output_tokens) == (11, 3)


def test_agent_end_turn_without_tools(brain, monkeypatch):
    _write(brain)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(data={"text": "done"}))
    r = ap._dispatch_agent("s", [], [], 50, "A")
    assert r.stop_reason == "end_turn" and r.tool_calls == []


@pytest.mark.parametrize("failure", ["503", "timeout", "refused", "401"])
def test_chat_falls_back_and_logs_who_answered(brain, monkeypatch, caplog, failure):
    _write(brain, **_fb())

    def post(*a, **k):
        if failure == "timeout":
            raise httpx.ReadTimeout("slow")
        if failure == "refused":
            raise httpx.ConnectError("down")
        return _Resp(status=int(failure))

    monkeypatch.setattr(httpx, "post", post)
    got = {}

    def fake_plain(system, messages, max_tokens, cfg):
        got["cfg"] = cfg
        return ("from fallback", 1, 2)

    monkeypatch.setattr(ap, "_dispatch_plain", fake_plain)
    with caplog.at_level(logging.INFO, logger="logcore.ai_provider"):
        out = ap._dispatch("s", [], 10, "A")
    assert out == ("from fallback", 1, 2)
    assert got["cfg"]["ai_provider"] == "openai"
    assert got["cfg"]["ai_api_key"] == "fbkey"
    assert "provider=openai (fallback" in caplog.text
    assert KEY not in caplog.text and "fbkey" not in caplog.text


def test_agent_falls_back_on_503(brain, monkeypatch):
    _write(brain, **_fb())
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(status=503))
    sentinel = ap.AgentResponse("end_turn", "fb", [], [])
    monkeypatch.setattr(ap, "_dispatch_agent_plain", lambda *a: sentinel)
    assert ap._dispatch_agent("s", [], [], 5, "A") is sentinel


def test_no_fallback_raises(brain, monkeypatch):
    _write(brain)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(status=503))
    with pytest.raises(httpx.HTTPStatusError):
        ap._dispatch("s", [], 5, "A")


def test_success_does_not_touch_fallback(brain, monkeypatch, caplog):
    _write(brain, **_fb())
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp(data={"text": "ok"}))
    monkeypatch.setattr(ap, "_dispatch_plain", lambda *a: pytest.fail("fallback used"))
    with caplog.at_level(logging.INFO, logger="logcore.ai_provider"):
        assert ap._dispatch("s", [], 5, "A")[0] == "ok"
    assert "provider=altair" in caplog.text


# --- settings router ---


def test_switch_to_altair_saves_fallback_and_hides_keys(brain):
    from routers import ai_settings as r

    write_json(
        settings.brain_path / "ai_settings.json",
        {"ai_provider": "anthropic", "ai_api_key": "OLD-ANTHROPIC-KEY", "ai_model": "m1"},
    )
    req = r.AiSettingsRequest(ai_provider="altair", ai_base_url=URL, ai_api_key=KEY)
    resp = r.update_ai_settings(req, current_user={"role": "admin"})
    stored = read_json(settings.brain_path / "ai_settings.json", default={})
    assert stored["ai_provider"] == "altair"
    assert stored["ai_api_key"] == KEY
    assert stored["ai_base_url"] == URL
    assert stored["ai_fallback_provider"] == "anthropic"
    assert stored["ai_fallback_api_key"] == "OLD-ANTHROPIC-KEY"
    assert stored["ai_fallback_model"] == "m1"
    dumped = str(resp) + str(r.get_ai_settings(current_user={"role": "admin"}))
    assert KEY not in dumped and "OLD-ANTHROPIC-KEY" not in dumped
    assert resp["ai_fallback_provider"] == "anthropic"
    assert resp["ai_api_key_set"] is True


def test_switch_to_altair_without_key_does_not_reuse_old_key(brain):
    from routers import ai_settings as r

    write_json(
        settings.brain_path / "ai_settings.json",
        {"ai_provider": "anthropic", "ai_api_key": "OLD-ANTHROPIC-KEY"},
    )
    r.update_ai_settings(
        r.AiSettingsRequest(ai_provider="altair", ai_base_url=URL), current_user={}
    )
    stored = read_json(settings.brain_path / "ai_settings.json", default={})
    assert stored["ai_api_key"] == ""
