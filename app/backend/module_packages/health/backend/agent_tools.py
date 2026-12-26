"""Read-only AI / MCP tool for Health: a summary of the readings the watch sent
(steps, sleep, heart rate). No write tools: readings come only from the member's
own token. Returning None means "not one of mine"."""

from module_packages.health.backend import store

TOOL_SCHEMAS = [
    {
        "name": "get_health_summary",
        "description": (
            "Apple Watch health readings sent to the family box (no cloud): today's steps, last night's sleep, "
            "heart rate today / latest / resting, blood oxygen, and a per-day list for the last `days` days. "
            "Your own data; a parent may pass `member`. Missing keys mean no readings yet."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"days": {"type": "integer", "description": "1-60, default 7"}, "member": {"type": "string"}},
            "required": [],
        },
    }
]


def execute(name: str, inputs: dict, user: dict):
    if name != "get_health_summary":
        return None
    i = inputs or {}
    member = i.get("member") or user["name"]
    if member != user["name"] and user.get("role") != "admin":
        return {"error": "Only a parent can read another member's health data."}
    if not store.can_read(user, member):
        return {"error": f"{member}'s health record is private."}
    return store.summary(member, days=max(1, min(int(i.get("days") or 7), 60)))
