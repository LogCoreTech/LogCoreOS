"""AI agent tools owned by the Family module: reading and changing the
family's tasks. TOOL_SCHEMAS is folded into _get_tools()'s list (filtered by
disabled modules), and execute() is what agent_service.py's tool executor
falls back to for any name its own match/case doesn't handle. Returning None
means "not one of mine" so the dispatcher can try the next module.

The tool names still say "shared" / "household" (they are stored in MCP
grants and in saved chats); they work on family records and follow the same
rules as the app, enforced inside execute() (services/family_scope.py)."""

from services import auth_service, family_scope, task_service
from services.store.scoped import FAMILY_STORE
from services.store.tasks import TASKS

TOOL_SCHEMAS = [
    {
        "name": "library_search",
        "description": (
            "Search the library: reference pages about this family and its life (the family's "
            "shared pages, plus the person's own). Use it before answering questions about the "
            "family, its people, places, routines or past decisions. Returns paths, titles and a "
            "matching snippet; read a page with library_read."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Words to look for"}},
            "required": ["query"],
        },
    },
    {
        "name": "library_read",
        "description": "Read one library page by the path library_search returned.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "family": {
                    "type": "boolean",
                    "description": "true = the family's page, false = the person's own; leave out to try both",
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "complete_shared_task",
        "description": "Mark a family task as done. Works for the person it is assigned to, the person who added it, or a parent.",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": "ID of the shared task to mark complete",
                },
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "list_household_members",
        "description": "List the names of family members a family task can be assigned to. Call this before assigning a shared task if you are not certain of the exact member name.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_shared_tasks",
        "description": "List all family tasks (the ones everyone in the family sees).",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "add_shared_task",
        "description": "Add a family task (one everyone in the family sees). Guests can't.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "category": {"type": "string"},
                "priority": {"type": "string", "enum": ["High", "Medium", "Low"]},
                "due_date": {"type": "string"},
                "notes": {"type": "string"},
                "assigned_to": {
                    "type": "string",
                    "description": "Name of the member responsible for this task. Must match a real family member — first names are matched automatically; if the name is ambiguous or unknown the tool returns an error listing valid members, and you should ask the user which member they meant.",
                },
            },
            "required": ["title", "category"],
        },
    },
    {
        "name": "update_shared_task",
        "description": "Update a family task. Only the person who added it or a parent can; someone it is assigned to checks it off with complete_shared_task.",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task ID to update"},
                "title": {"type": "string"},
                "category": {"type": "string"},
                "priority": {"type": "string", "enum": ["High", "Medium", "Low"]},
                "due_date": {"type": "string"},
                "due_time": {"type": "string"},
                "notes": {"type": "string"},
                "assigned_to": {
                    "type": "string",
                    "description": "Reassign to a different member. Must match a real family member; ambiguous or unknown names return an error listing valid members.",
                },
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "delete_shared_task",
        "description": "Delete a family task. Only the person who added it or a parent can.",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task ID to delete"},
            },
            "required": ["task_id"],
        },
    },
]


def _resolve_member_name(raw: str) -> tuple[str | None, str | None]:
    """Resolve a (possibly partial) name against real member names.

    Returns (resolved_name, error). Exactly one of the two is set.
    Matching order: exact full name, exact first name, then first-name prefix —
    all case-insensitive. Ambiguous or unknown names return an error message
    that lists the candidates so the agent can ask the user.
    """
    query = raw.strip().lower()
    names = [u["name"] for u in auth_service.list_users()]
    if not query:
        return None, "assigned_to cannot be empty. Members: " + ", ".join(names)

    exact = [n for n in names if n.lower() == query]
    if len(exact) == 1:
        return exact[0], None

    first_name = [n for n in names if n.split()[0].lower() == query]
    if len(first_name) == 1:
        return first_name[0], None

    prefix = [n for n in names if n.split()[0].lower().startswith(query)]
    if len(prefix) == 1:
        return prefix[0], None

    candidates = exact or first_name or prefix
    if candidates:
        return None, (
            f"Ambiguous member name {raw!r} — matches: "
            + ", ".join(sorted(candidates))
            + ". Ask the user which member they meant."
        )
    return None, (
        f"No family member matching {raw!r}. Members: "
        + ", ".join(sorted(names))
        + ". Ask the user which member they meant — do not guess."
    )


def _family_row(task_id: str):
    row = TASKS.rows.row(task_id)
    if row is None or row["scope"] != "family":
        return None
    return {**row, "store": FAMILY_STORE}


def execute(name: str, inputs: dict, user: dict):
    """Family tasks for the AI, under the same rules as the app
    (services/family_scope.py): everyone reads, anyone but a Guest adds, the
    owner or a Parent changes and removes, the assignee may tick it off."""
    if name == "library_search":
        from services import library_service

        return library_service.search(user, inputs.get("query", ""))

    if name == "library_read":
        from services import library_service

        try:
            page = library_service.read(user, inputs.get("path", ""), inputs.get("family"))
        except ValueError as exc:
            return {"error": str(exc)}
        return page or {"error": f"No library page {inputs.get('path')!r}"}

    if name == "complete_shared_task":
        row = _family_row(inputs["task_id"])
        if row is None:
            return {"error": f"Shared task {inputs['task_id']!r} not found"}
        if not family_scope.can_complete(user, row):
            return {"error": "Not authorized — you can only complete tasks assigned to you"}
        result = task_service.update_task(
            FAMILY_STORE,
            inputs["task_id"],
            {
                "status": "done",
                "completed_by": user["name"],
            },
        )
        return result or {"error": "Update failed"}

    if name == "list_household_members":
        if family_scope.is_guest(user):
            return {"error": "Guests can't see the member list"}
        return [{"name": u["name"]} for u in auth_service.list_users()]

    if name == "list_shared_tasks":
        return task_service.list_tasks(FAMILY_STORE)

    if name == "add_shared_task":
        if family_scope.is_guest(user):
            return {"error": "Guests can't add family items"}
        if inputs.get("assigned_to") is not None:
            resolved, err = _resolve_member_name(inputs["assigned_to"])
            if err:
                return {"error": err}
            inputs = {**inputs, "assigned_to": resolved}
        return task_service.add_task(FAMILY_STORE, {**inputs, "created_by": user["name"]})

    if name == "update_shared_task":
        task_id = inputs["task_id"]
        row = _family_row(task_id)
        if row is None:
            return {"error": f"Shared task {task_id!r} not found"}
        if not family_scope.can_edit(user, row):
            return {
                "error": "Not authorized — only the person who added it or a parent can change it"
            }
        updates = {k: v for k, v in inputs.items() if k != "task_id"}
        if updates.get("assigned_to") is not None:
            resolved, err = _resolve_member_name(updates["assigned_to"])
            if err:
                return {"error": err}
            updates["assigned_to"] = resolved
        result = task_service.update_task(FAMILY_STORE, task_id, updates)
        if result is None:
            return {"error": f"Shared task {task_id!r} not found"}
        return result

    if name == "delete_shared_task":
        row = _family_row(inputs["task_id"])
        if row is None:
            return {"deleted": False}
        if not family_scope.can_edit(user, row):
            return {
                "error": "Not authorized — only the person who added it or a parent can remove it"
            }
        ok = task_service.delete_task(FAMILY_STORE, inputs["task_id"], deleted_by=user["name"])
        return {"deleted": ok}

    return None
