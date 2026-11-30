"""AI agent tools owned by the contacts module — TOOL_SCHEMAS is folded into
_get_tools()'s returned list (filtered by disabled_modules first, then
list_contacts/get_contact additionally feed research_tools/_READ_TOOLS via
the manifest's read_only_agent_tools). execute() is what agent_service.py's
tool executor falls back to for any name its own core match/case doesn't
handle. Returning None means "not one of mine" so the dispatcher can try
the next module.

get_profile/update_profile stay core (agent_service.py's own case
statements), not here — Profile is a generic concept independent of
Contacts' module state (the self-contact mechanism is deliberately
reachable regardless of whether Contacts is installed, matching
GET/PATCH /contacts/me's own module-gate-free design), even though both
tools call contacts_service internally. contacts_service itself stays core
regardless either way."""

TOOL_SCHEMAS = [
    {
        "name": "list_contacts",
        "description": (
            "List people in the address book you can see (yours and the family's). "
            "Use `query` to search by name/email/tag. Returns id, name, relationship, emails, tags."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "get_contact",
        "description": "Get one person's address-book details by contact id (their profile page is person_profile_read).",
        "input_schema": {
            "type": "object",
            "properties": {"contact_id": {"type": "string"}},
            "required": ["contact_id"],
        },
    },
    {
        "name": "create_contact",
        "description": (
            "Add a person to the address book. This tool first looks for an existing match by "
            "name/email and returns it instead of making a duplicate. Provide name (required), "
            "optional emails, phones, tags, notes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "emails": {"type": "array", "items": {"type": "string"}},
                "phones": {"type": "array", "items": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "update_contact",
        "description": "Update fields on an existing contact by id (name, emails, phones, tags, notes, birthday, anniversary, relationship).",
        "input_schema": {
            "type": "object",
            "properties": {
                "contact_id": {"type": "string"},
                "fields": {"type": "object"},
            },
            "required": ["contact_id", "fields"],
        },
    },
    {
        "name": "person_profile_read",
        "description": (
            "Read a person's profile page: what the family knows about them, written as markdown "
            "with dated notes. Use it before answering questions about someone."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"contact_id": {"type": "string"}},
            "required": ["contact_id"],
        },
    },
    {
        "name": "person_note_add",
        "description": (
            "Add one short dated note to a person's profile page (a fact worth keeping: a "
            "preference, a size, an allergy, what was talked about). Not for passing chatter."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "contact_id": {"type": "string"},
                "text": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD, default today"},
            },
            "required": ["contact_id", "text"],
        },
    },
]


def execute(name: str, inputs: dict, user: dict):
    if name == "list_contacts":
        from services import contacts_service

        out = contacts_service.list_visible_contacts(
            user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
        )
        q = (inputs.get("query") or "").strip().lower()
        if q:
            out = [
                c
                for c in out
                if q in c.get("name", "").lower()
                or any(q in e.lower() for e in c.get("emails", []))
                or any(q in t.lower() for t in c.get("tags", []))
            ]
        return [
            {
                "id": c["id"],
                "name": c.get("name"),
                "relationship": c.get("relationship"),
                "emails": c.get("emails", []),
                "tags": c.get("tags", []),
            }
            for c in out[:100]
        ]

    if name == "get_contact":
        from services import contacts_service

        found = contacts_service.find_contact(
            user["name"],
            user.get("feature_role", "member"),
            user.get("role") == "admin",
            inputs["contact_id"],
        )
        if not found:
            return {"error": "Contact not found"}
        return {"contact": found[1]}

    if name == "create_contact":
        from services import contacts_service

        email = (inputs.get("emails") or [""])[0] if inputs.get("emails") else ""
        existing = contacts_service.find_match(
            user["name"], name=inputs.get("name", ""), email=email
        )
        if existing:
            return {
                "existing": True,
                "contact_id": existing["id"],
                "message": f"A contact named {existing['name']} already exists — reusing it.",
            }
        contact = contacts_service.create_contact(user["name"], inputs, created_by=user["name"])
        return {"created": True, "contact_id": contact["id"]}

    if name == "update_contact":
        from services import contacts_service

        found = contacts_service.find_contact(
            user["name"],
            user.get("feature_role", "member"),
            user.get("role") == "admin",
            inputs["contact_id"],
        )
        if not found:
            return {"error": "Contact not found"}
        store_user, contact, access = found
        if access != "edit":
            return {"error": "You don't have edit access to this contact"}
        updated = contacts_service.update_contact(
            store_user,
            inputs["contact_id"],
            inputs.get("fields", {}),
            viewer=user["name"],
        )
        return {"updated": bool(updated)}

    if name in ("person_profile_read", "person_note_add"):
        from services import profiles_service

        try:
            if name == "person_profile_read":
                page = profiles_service.read(user, inputs["contact_id"])
                return {"name": page["name"], "content": page["content"] or "(empty page)"}
            profiles_service.add_note(
                user, inputs["contact_id"], inputs.get("text", ""), inputs.get("date")
            )
            return {"added": True}
        except profiles_service.ProfileError as exc:
            return {"error": exc.detail}
        except ValueError as exc:
            return {"error": str(exc)}

    return None
