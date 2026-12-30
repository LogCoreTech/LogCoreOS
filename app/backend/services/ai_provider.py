"""AI provider abstraction — swap providers without restarting the server.

Runtime config is read from {brain_path}/ai_settings.json on every call,
so admin UI changes take effect immediately without a restart.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from config import settings
from services import ai_provider_catalog as catalog

logger = logging.getLogger("logcore.ai_provider")


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class AgentResponse:
    stop_reason: str  # "tool_use" | "end_turn" | "max_tokens"
    text: str
    tool_calls: list[ToolCall]
    raw_content: list  # Anthropic-format blocks; used to continue message history
    input_tokens: int = 0
    output_tokens: int = 0


# ---------------------------------------------------------------------------
# Runtime config helpers
# ---------------------------------------------------------------------------


def _load_ai_settings() -> dict:
    """Load runtime AI config from brain/ai_settings.json; returns {} if absent."""
    path = settings.brain_path / "ai_settings.json"
    if not path.exists():
        return {}
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def _get_config() -> dict:
    """Merge static settings with runtime overrides (runtime wins)."""
    base = vars(settings).copy()
    # vars(settings) may include Path objects — convert brain_path for safety
    base["brain_path"] = str(base.get("brain_path", ""))
    merged = {**base, **_load_ai_settings()}
    return merged


def is_ai_configured() -> bool:
    cfg = _get_config()
    provider = cfg.get("ai_provider", "anthropic")
    kind = catalog.get_provider(provider).kind
    if kind == "anthropic":
        return bool(cfg.get("anthropic_api_key") or cfg.get("ai_api_key"))
    if kind == "azure_openai":
        return (
            bool(cfg.get("ai_api_key"))
            and bool(cfg.get("azure_endpoint"))
            and bool(cfg.get("azure_deployment"))
        )
    if kind == "altair":
        return bool(cfg.get("ai_api_key")) and bool(cfg.get("ai_base_url"))
    # openai-compatible: key is optional when a local base_url is set (e.g. Ollama)
    return bool(cfg.get("ai_api_key")) or bool(cfg.get("ai_base_url"))


# ---------------------------------------------------------------------------
# Public async API
# ---------------------------------------------------------------------------


async def chat_completion(
    system: str,
    messages: list[dict],
    max_tokens: int = 1024,
    *,
    user_name: str,
) -> str:
    """Send a chat request and return the text response."""
    text, input_tokens, output_tokens = await asyncio.to_thread(
        _dispatch, system, messages, max_tokens, user_name
    )
    _record(user_name, input_tokens, output_tokens)
    return text


async def agent_completion(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int = 4096,
    *,
    user_name: str,
) -> AgentResponse:
    """Send a tool-enabled request and return an AgentResponse."""
    response = await asyncio.to_thread(_dispatch_agent, system, messages, tools, max_tokens, user_name)
    _record(user_name, response.input_tokens, response.output_tokens)
    return response


def _record(user_name: str, input_tokens: int, output_tokens: int) -> None:
    """Best-effort usage metering — must never break a real AI call."""
    try:
        from services.ai_usage_service import record_tokens

        record_tokens(user_name, input_tokens, output_tokens)
    except Exception:
        logger.exception("ai_usage_service.record_tokens failed for %s", user_name)


# ---------------------------------------------------------------------------
# Synchronous dispatch
# ---------------------------------------------------------------------------


def _dispatch_kind(provider: str) -> str:
    """Unlike catalog.get_provider() (which resolves any unrecognized id to
    "custom" — the right behavior for settings storage/display, never a hard
    error), dispatch must still reject a genuinely bogus ai_provider value
    loudly rather than silently treating a typo as a working custom endpoint."""
    if provider not in catalog.PROVIDERS:
        raise ValueError(f"Unsupported ai_provider: '{provider}'")
    return catalog.PROVIDERS[provider].kind


ALTAIR_TIMEOUT_SECONDS = 60.0

FALLBACK_FIELDS = (
    "ai_provider",
    "ai_api_key",
    "ai_base_url",
    "ai_model",
    "azure_endpoint",
    "azure_deployment",
    "azure_api_version",
)


def fallback_key(field_name: str) -> str:
    """ai_provider -> ai_fallback_provider; azure_endpoint -> ai_fallback_azure_endpoint."""
    return "ai_fallback_" + (field_name[3:] if field_name.startswith("ai_") else field_name)


def _fallback_cfg(cfg: dict) -> dict | None:
    """The provider settings that were in use before "altair" was chosen
    (stored as ai_fallback_*), laid over the current config. None if unset."""
    prov = cfg.get("ai_fallback_provider")
    if not prov or prov not in catalog.PROVIDERS or catalog.PROVIDERS[prov].kind == "altair":
        return None
    out = dict(cfg)
    for f in FALLBACK_FIELDS:
        out[f] = cfg.get(fallback_key(f), "")
    return out


def _run_with_fallback(cfg: dict, label: str, primary, fallback):
    """Run primary(cfg); if the Altair door fails (timeout, 5xx, refusal, dead
    connection) answer with the saved fallback provider and log who answered.
    Never logs keys or message text."""
    try:
        result = primary(cfg)
        logger.info("ai answered by provider=altair (%s)", label)
        return result
    except Exception as exc:
        fb = _fallback_cfg(cfg)
        if fb is None:
            logger.warning("altair failed (%s: %s) and no fallback provider is set", label, type(exc).__name__)
            raise
        logger.warning(
            "altair failed (%s: %s); answering with fallback provider=%s",
            label,
            type(exc).__name__,
            fb["ai_provider"],
        )
        result = fallback(fb)
        logger.info("ai answered by provider=%s (fallback, %s)", fb["ai_provider"], label)
        return result


def _dispatch(
    system: str, messages: list[dict], max_tokens: int, user_name: str = ""
) -> tuple[str, int, int]:
    cfg = _get_config()
    kind = _dispatch_kind(cfg.get("ai_provider", "anthropic"))
    if kind == "altair":
        return _run_with_fallback(
            cfg,
            "chat",
            lambda c: _altair(system, messages, max_tokens, None, user_name, c),
            lambda fb: _dispatch_plain(system, messages, max_tokens, fb),
        )
    return _dispatch_plain(system, messages, max_tokens, cfg)


def _dispatch_plain(system: str, messages: list[dict], max_tokens: int, cfg: dict):
    kind = _dispatch_kind(cfg.get("ai_provider", "anthropic"))
    if kind == "anthropic":
        return _anthropic(system, messages, max_tokens, cfg)
    if kind == "azure_openai":
        return _azure_openai(system, messages, max_tokens, cfg)
    return _openai(system, messages, max_tokens, cfg)  # openai_compatible, custom


def _dispatch_agent(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
    user_name: str = "",
) -> AgentResponse:
    cfg = _get_config()
    kind = _dispatch_kind(cfg.get("ai_provider", "anthropic"))
    if kind == "altair":
        return _run_with_fallback(
            cfg,
            "agent",
            lambda c: _altair_agent(system, messages, tools, max_tokens, user_name, c),
            lambda fb: _dispatch_agent_plain(system, messages, tools, max_tokens, fb),
        )
    return _dispatch_agent_plain(system, messages, tools, max_tokens, cfg)


def _dispatch_agent_plain(
    system: str, messages: list[dict], tools: list[dict], max_tokens: int, cfg: dict
) -> AgentResponse:
    kind = _dispatch_kind(cfg.get("ai_provider", "anthropic"))
    if kind == "anthropic":
        return _anthropic_agent(system, messages, tools, max_tokens, cfg)
    if kind == "azure_openai":
        return _azure_openai_agent(system, messages, tools, max_tokens, cfg)
    return _openai_agent(system, messages, tools, max_tokens, cfg)  # openai_compatible, custom


# ---------------------------------------------------------------------------
# Altair door (Claude plan through the owner's Altair app) — one model turn per
# POST /api/model/turn. Bailey keeps running its own tools; see
# ALTAIR/projects/bailey-home/ai-via-altair/PLAN.md for the contract.
# ---------------------------------------------------------------------------


def _altair_post(
    system: str,
    messages: list[dict],
    max_tokens: int,
    tools: list[dict] | None,
    user_name: str,
    cfg: dict,
) -> dict:
    import httpx

    base = (cfg.get("ai_base_url") or "").rstrip("/")
    if not base:
        raise RuntimeError("Altair URL is not set")
    url = base if base.endswith("/api/model/turn") else base + "/api/model/turn"
    body: dict = {
        "system": system,
        "messages": messages,
        "max_tokens": max_tokens,
        "user_name": user_name,
    }
    if tools:
        body["tools"] = tools
    headers = {"Authorization": f"Bearer {cfg.get('ai_api_key') or ''}"}
    resp = httpx.post(url, json=body, headers=headers, timeout=ALTAIR_TIMEOUT_SECONDS)
    resp.raise_for_status()  # 5xx / refusal (401/403/429) -> fallback
    data = resp.json()
    if not isinstance(data, dict):
        raise RuntimeError("Altair reply was not an object")
    return data


def _altair_tokens(data: dict) -> tuple[int, int]:
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    i = data.get("input_tokens", usage.get("input_tokens", 0)) or 0
    o = data.get("output_tokens", usage.get("output_tokens", 0)) or 0
    return int(i), int(o)


def _altair(
    system: str,
    messages: list[dict],
    max_tokens: int,
    tools: list[dict] | None,
    user_name: str,
    cfg: dict,
) -> tuple[str, int, int]:
    data = _altair_post(system, messages, max_tokens, tools, user_name, cfg)
    i, o = _altair_tokens(data)
    return str(data.get("text") or ""), i, o


def _altair_agent(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
    user_name: str,
    cfg: dict,
) -> AgentResponse:
    data = _altair_post(system, messages, max_tokens, tools, user_name, cfg)
    text = str(data.get("text") or "")
    tool_calls: list[ToolCall] = []
    raw_content: list = []
    if text:
        raw_content.append({"type": "text", "text": text})
    for tc in data.get("tool_calls") or []:
        inp = tc.get("input") or {}
        tool_calls.append(ToolCall(id=tc["id"], name=tc["name"], input=inp))
        raw_content.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": inp})
    stop = data.get("stop_reason") or ("tool_use" if tool_calls else "end_turn")
    if tool_calls:
        stop = "tool_use"
    i, o = _altair_tokens(data)
    return AgentResponse(
        stop_reason=stop,
        text=text,
        tool_calls=tool_calls,
        raw_content=raw_content,
        input_tokens=i,
        output_tokens=o,
    )


# ---------------------------------------------------------------------------
# Anthropic implementation
# ---------------------------------------------------------------------------


def _anthropic(
    system: str, messages: list[dict], max_tokens: int, cfg: dict
) -> tuple[str, int, int]:
    import anthropic

    key = cfg.get("ai_api_key") or cfg.get("anthropic_api_key")
    client = anthropic.Anthropic(api_key=key)
    response = client.messages.create(
        model=cfg.get("ai_model", "claude-sonnet-4-6"),
        max_tokens=max_tokens,
        system=system,
        messages=messages,
    )
    usage = getattr(response, "usage", None)
    input_tokens = getattr(usage, "input_tokens", 0) or 0
    output_tokens = getattr(usage, "output_tokens", 0) or 0
    return response.content[0].text, input_tokens, output_tokens


def _anthropic_agent(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
    cfg: dict,
) -> AgentResponse:
    import anthropic

    key = cfg.get("ai_api_key") or cfg.get("anthropic_api_key")
    client = anthropic.Anthropic(api_key=key)
    response = client.messages.create(
        model=cfg.get("ai_model", "claude-sonnet-4-6"),
        max_tokens=max_tokens,
        system=system,
        messages=messages,
        tools=tools,
    )

    text = ""
    tool_calls: list[ToolCall] = []
    raw_content: list = []

    for block in response.content:
        if block.type == "text":
            text = block.text
            raw_content.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            tool_calls.append(ToolCall(id=block.id, name=block.name, input=block.input))
            raw_content.append(
                {
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                }
            )

    usage = getattr(response, "usage", None)
    return AgentResponse(
        stop_reason=response.stop_reason,
        text=text,
        tool_calls=tool_calls,
        raw_content=raw_content,
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
    )


# ---------------------------------------------------------------------------
# OpenAI-compatible implementation
# ---------------------------------------------------------------------------


def _openai(system: str, messages: list[dict], max_tokens: int, cfg: dict) -> tuple[str, int, int]:
    import openai as _openai

    client = _openai.OpenAI(
        api_key=cfg.get("ai_api_key") or "ollama",
        base_url=cfg.get("ai_base_url") or None,
    )
    oai_messages = [{"role": "system", "content": system}] + messages
    response = client.chat.completions.create(
        model=cfg.get("ai_model", "gpt-4o"),
        max_tokens=max_tokens,
        messages=oai_messages,
    )
    usage = getattr(response, "usage", None)
    input_tokens = getattr(usage, "prompt_tokens", 0) or 0
    output_tokens = getattr(usage, "completion_tokens", 0) or 0
    return response.choices[0].message.content or "", input_tokens, output_tokens


def _openai_agent(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
    cfg: dict,
) -> AgentResponse:
    import openai as _openai

    client = _openai.OpenAI(
        api_key=cfg.get("ai_api_key") or "ollama",
        base_url=cfg.get("ai_base_url") or None,
    )

    # Translate Anthropic-format messages → OpenAI format
    oai_messages = [{"role": "system", "content": system}]
    for msg in messages:
        oai_messages.extend(_anthropic_msg_to_openai(msg))

    # Translate tool schema: input_schema → parameters
    oai_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]

    response = client.chat.completions.create(
        model=cfg.get("ai_model", "gpt-4o"),
        max_tokens=max_tokens,
        messages=oai_messages,
        tools=oai_tools,
        tool_choice="auto",
    )

    choice = response.choices[0]
    msg = choice.message

    text = msg.content or ""
    tool_calls: list[ToolCall] = []
    raw_content: list = []

    if text:
        raw_content.append({"type": "text", "text": text})

    if msg.tool_calls:
        for tc in msg.tool_calls:
            try:
                input_data = json.loads(tc.function.arguments)
            except (json.JSONDecodeError, TypeError):
                input_data = {}
            tool_calls.append(ToolCall(id=tc.id, name=tc.function.name, input=input_data))
            raw_content.append(
                {
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.function.name,
                    "input": input_data,
                }
            )

    stop_reason = "end_turn"
    if choice.finish_reason == "tool_calls":
        stop_reason = "tool_use"
    elif choice.finish_reason == "length":
        stop_reason = "max_tokens"

    usage = getattr(response, "usage", None)
    return AgentResponse(
        stop_reason=stop_reason,
        text=text,
        tool_calls=tool_calls,
        raw_content=raw_content,
        input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        output_tokens=getattr(usage, "completion_tokens", 0) or 0,
    )


# ---------------------------------------------------------------------------
# Azure OpenAI implementation — wire-compatible with vanilla OpenAI's chat-
# completions API (same response shape, same tool-schema translation reused
# from _openai_agent() below), just a different client-construction/auth
# shape: a resource endpoint + a deployment name instead of a base_url.
# ---------------------------------------------------------------------------

_AZURE_DEFAULT_API_VERSION = "2024-06-01"  # conservative GA guess — confirm against
# Microsoft's current docs before shipping; azure_api_version always overrides this
# when the admin has set one.


def _azure_openai(
    system: str, messages: list[dict], max_tokens: int, cfg: dict
) -> tuple[str, int, int]:
    import openai as _openai

    client = _openai.AzureOpenAI(
        api_key=cfg.get("ai_api_key") or "",
        azure_endpoint=cfg.get("azure_endpoint") or "",
        azure_deployment=cfg.get("azure_deployment") or "",
        api_version=cfg.get("azure_api_version") or _AZURE_DEFAULT_API_VERSION,
    )
    oai_messages = [{"role": "system", "content": system}] + messages
    response = client.chat.completions.create(
        model=cfg.get("azure_deployment") or "",
        max_tokens=max_tokens,
        messages=oai_messages,
    )
    usage = getattr(response, "usage", None)
    input_tokens = getattr(usage, "prompt_tokens", 0) or 0
    output_tokens = getattr(usage, "completion_tokens", 0) or 0
    return response.choices[0].message.content or "", input_tokens, output_tokens


def _azure_openai_agent(
    system: str,
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
    cfg: dict,
) -> AgentResponse:
    import openai as _openai

    client = _openai.AzureOpenAI(
        api_key=cfg.get("ai_api_key") or "",
        azure_endpoint=cfg.get("azure_endpoint") or "",
        azure_deployment=cfg.get("azure_deployment") or "",
        api_version=cfg.get("azure_api_version") or _AZURE_DEFAULT_API_VERSION,
    )

    oai_messages = [{"role": "system", "content": system}]
    for msg in messages:
        oai_messages.extend(_anthropic_msg_to_openai(msg))

    oai_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]

    response = client.chat.completions.create(
        model=cfg.get("azure_deployment") or "",
        max_tokens=max_tokens,
        messages=oai_messages,
        tools=oai_tools,
        tool_choice="auto",
    )

    choice = response.choices[0]
    msg = choice.message

    text = msg.content or ""
    tool_calls: list[ToolCall] = []
    raw_content: list = []

    if text:
        raw_content.append({"type": "text", "text": text})

    if msg.tool_calls:
        for tc in msg.tool_calls:
            try:
                input_data = json.loads(tc.function.arguments)
            except (json.JSONDecodeError, TypeError):
                input_data = {}
            tool_calls.append(ToolCall(id=tc.id, name=tc.function.name, input=input_data))
            raw_content.append(
                {
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.function.name,
                    "input": input_data,
                }
            )

    stop_reason = "end_turn"
    if choice.finish_reason == "tool_calls":
        stop_reason = "tool_use"
    elif choice.finish_reason == "length":
        stop_reason = "max_tokens"

    usage = getattr(response, "usage", None)
    return AgentResponse(
        stop_reason=stop_reason,
        text=text,
        tool_calls=tool_calls,
        raw_content=raw_content,
        input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
        output_tokens=getattr(usage, "completion_tokens", 0) or 0,
    )


def _anthropic_msg_to_openai(msg: dict) -> list[dict]:
    """Translate one Anthropic-format message → one or more OpenAI-format messages."""
    role = msg["role"]
    content = msg["content"]

    if isinstance(content, str):
        return [{"role": role, "content": content}]

    if isinstance(content, list):
        if role == "assistant":
            text_parts = [b["text"] for b in content if b.get("type") == "text" and b.get("text")]
            oai_tool_calls = [
                {
                    "id": b["id"],
                    "type": "function",
                    "function": {
                        "name": b["name"],
                        "arguments": json.dumps(b["input"]),
                    },
                }
                for b in content
                if b.get("type") == "tool_use"
            ]
            oai_msg: dict = {
                "role": "assistant",
                "content": " ".join(text_parts) or None,
            }
            if oai_tool_calls:
                oai_msg["tool_calls"] = oai_tool_calls
            return [oai_msg]

        if role == "user":
            result = []
            for block in content:
                if block.get("type") == "tool_result":
                    rc = block["content"]
                    if not isinstance(rc, str):
                        rc = json.dumps(rc)
                    result.append(
                        {
                            "role": "tool",
                            "tool_call_id": block["tool_use_id"],
                            "content": rc,
                        }
                    )
                elif block.get("type") == "text":
                    result.append({"role": "user", "content": block["text"]})
            return result

    return [{"role": role, "content": str(content)}]
