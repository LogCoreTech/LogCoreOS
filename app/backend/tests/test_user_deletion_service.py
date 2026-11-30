"""Tests for the admin user-deletion review flow: per-module transfer_ownership/
strip_user_references helpers, and the user_deletion_service orchestrator
(preview, completeness validation, execute, reference cleanup, notifications)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from services import auth_service
from services import contacts_service as crm
from services import finance_service as finance_svc
from services import notes_service as notes_svc
from services import user_deletion_service as uds
from services.file_service import user_path


@pytest.fixture()
def users(brain):
    alice = auth_service.create_user("alice@example.com", "password123", "Alice", role="admin")
    bob = auth_service.create_user("bob@example.com", "password123", "Bob")
    carol = auth_service.create_user("carol@example.com", "password123", "Carol")
    yield {
        "alice": auth_service.get_user_by_id(alice["id"]),
        "bob": auth_service.get_user_by_id(bob["id"]),
        "carol": auth_service.get_user_by_id(carol["id"]),
    }


def _shared_book(owner: str, name: str, target: str) -> dict:
    """A finance book `owner` owns and has shared with `target`: the one
    "owned + shared" item left that still needs a decision when an account is
    deleted (notes and contacts are Mine or Family now and need none)."""
    book = finance_svc.create_book(owner, name=name, created_by=owner)
    finance_svc.update_access(owner, book["id"], shared_with=[{"target": target, "access": "read"}])
    return book


# ---------------------------------------------------------------------------
# Per-module transfer_ownership — Finance
# ---------------------------------------------------------------------------


def test_finance_transfer_moves_directory_and_preserves_shares(users):
    book = finance_svc.create_book("Alice", name="Family", created_by="Alice")
    finance_svc.update_access(
        "Alice", book["id"], shared_with=[{"target": "Carol", "access": "read"}]
    )
    account = finance_svc.add_account(
        "Alice", book["id"], {"name": "Checking", "opening_balance_cents": 100_00}
    )
    finance_svc.add_transaction(
        "Alice",
        book,
        {"date": "2026-07-01", "amount_cents": -500, "account_id": account["id"]},
        created_by="Alice",
    )

    moved = finance_svc.transfer_ownership("Alice", book["id"], new_owner="Bob", by="Alice")
    assert moved["shared_with"][0]["target"] == "Carol"
    assert finance_svc.get_book("Alice", book["id"]) is None
    assert finance_svc.get_book("Bob", book["id"]) is not None
    _txs, total = finance_svc.list_transactions("Bob", book["id"])
    assert total == 1


def test_finance_transfer_to_pool_converts_shares(users):
    book = finance_svc.create_book("Alice", name="Family", created_by="Alice")
    finance_svc.update_access(
        "Alice", book["id"], shared_with=[{"target": "Carol", "access": "read"}]
    )
    moved = finance_svc.transfer_ownership("Alice", book["id"], new_owner="_household", by="Alice")
    assert moved["shared_with"] == []
    assert any(c["target"] == "Carol" for c in moved["contributors"])


# ---------------------------------------------------------------------------
# Per-module transfer_ownership — Contacts
# ---------------------------------------------------------------------------


def test_contacts_transfer_moves_interactions(users):
    contact = crm.create_contact("Alice", {"name": "Acme"}, created_by="Alice")
    crm.add_interaction("Alice", contact["id"], {"summary": "call"}, "Alice")

    crm.transfer_ownership("Alice", contact["id"], new_owner="Bob", by="Alice")
    assert crm.get_contact("Alice", contact["id"]) is None
    assert crm.get_contact("Bob", contact["id"]) is not None
    assert len(crm.list_interactions("Bob", contact["id"])) == 1
    assert crm.list_interactions("Alice", contact["id"]) == []


def test_contacts_need_no_decision_when_an_account_goes(users):
    crm.create_contact("Alice", {"name": "Private"}, created_by="Alice")
    crm.create_contact(crm.POOL_HOUSEHOLD, {"name": "Family plumber"}, created_by="Alice")
    crm.create_self_contact("Alice")
    assert uds._contacts_eligible("Alice") == []


def test_execute_releases_self_contact_instead_of_deleting_it(users):
    """The departing user's self-contact survives account deletion (it
    already lives in the household pool, untouched by deleting Alice's own
    Brain folder) — execute() just clears self_of so it becomes an ordinary,
    unlinked household contact, no "former user" marker (owner's explicit
    choice, no other decision surface involved)."""
    alice = users["alice"]
    self_contact = crm.create_self_contact("Alice")
    crm.add_interaction(crm.POOL_HOUSEHOLD, self_contact["id"], {"summary": "chat"}, "Alice")

    uds.execute(alice, [], executed_by="Admin")

    released = crm.get_contact(crm.POOL_HOUSEHOLD, self_contact["id"])
    assert released is not None
    assert released.get("self_of") is None
    assert len(crm.list_interactions(crm.POOL_HOUSEHOLD, self_contact["id"])) == 1


# ---------------------------------------------------------------------------
# Per-module transfer_ownership — Notes
# ---------------------------------------------------------------------------


def test_notes_transfer_moves_the_files_and_their_index_rows(users):
    notes_svc.create_folder("Alice", "Projects")
    notes_svc.create_note("Alice", "Projects/readme", "hi")
    notes_svc.create_note("Alice", "Projects/Secret/plan", "shh")
    notes_svc.set_note_tags("Alice", "Projects/readme", ["docs"])

    notes_svc.transfer_ownership("Alice", "Projects", "folder", new_owner="Bob", by="Alice")

    assert notes_svc.get_note("Alice", "Projects/readme") is None
    assert notes_svc.get_note("Bob", "Projects/readme")["content"] == "hi"
    assert notes_svc.get_note("Bob", "Projects/Secret/plan")["content"] == "shh"
    assert notes_svc.get_note_tags("Bob", "Projects/readme") == ["docs"]
    assert notes_svc.load_note_tags("Alice") == {}


def test_notes_moved_to_the_family_store_become_family_notes(users):
    notes_svc.create_note("Alice", "Ideas", "stuff")
    notes_svc.transfer_ownership("Alice", "Ideas", "note", new_owner="_household", by="Alice")
    assert notes_svc.note_scope("_household", "Ideas") == "family"
    assert notes_svc.resolve_access("Carol", "kid", False, "_household", "Ideas") == "read"


def test_deleting_an_account_keeps_the_notes_it_shared(users):
    notes_svc.create_note("Alice", "Wifi", "on the fridge")
    notes_svc.create_note("Alice", "Trips/Lake", "pack towels")
    notes_svc.create_note("Alice", "Diary", "private")
    notes_svc.create_note("_household", "Wifi", "an older family note with the same name")
    notes_svc.set_scope("Alice", "Wifi", "family")
    notes_svc.set_scope("Alice", "Trips/Lake", "family")

    assert notes_svc.keep_family_notes("Alice") == 2

    assert notes_svc.get_note("_household", "Trips/Lake")["content"] == "pack towels"
    assert notes_svc.get_note("_household", "Wifi - Alice")["content"] == "on the fridge"
    assert notes_svc.get_note("_household", "Wifi")["content"].startswith("an older")
    assert notes_svc.get_note("Alice", "Diary") is not None  # goes with the account
    assert notes_svc.get_note("Alice", "Wifi") is None


# ---------------------------------------------------------------------------
# Orchestrator — preview + validation
# ---------------------------------------------------------------------------


def test_preview_lists_only_shared_owned_items(users):
    alice = users["alice"]
    shared = _shared_book("Alice", "Shared", "Carol")
    private = finance_svc.create_book("Alice", name="Private", created_by="Alice")

    preview = uds.build_preview(alice)
    ids = {i["item_id"] for i in preview["eligible_items"]}
    assert shared["id"] in ids
    assert private["id"] not in ids


def test_validate_decisions_requires_full_resolution(users):
    alice = users["alice"]
    _shared_book("Alice", "Shared", "Carol")
    with pytest.raises(ValueError, match="Missing a decision"):
        uds.validate_decisions(alice, [])


def test_execute_rejects_missing_target_user_id(users):
    alice = users["alice"]
    shared = _shared_book("Alice", "Shared", "Bob")
    decisions = [
        {
            "module": "finance",
            "item_id": shared["id"],
            "action": "transfer_user",
            "target_user_id": None,
        }
    ]
    with pytest.raises(ValueError, match="Missing target user"):
        uds.execute(alice, decisions, executed_by="Admin")
    assert auth_service.get_user_by_id(alice["id"]) is not None


# ---------------------------------------------------------------------------
# Orchestrator — full execute flow
# ---------------------------------------------------------------------------


def test_execute_transfer_full_flow_batches_one_notification(users):
    alice, bob = users["alice"], users["bob"]
    c1 = _shared_book("Alice", "C1", "Carol")
    c2 = _shared_book("Alice", "C2", "Carol")

    decisions = [
        {
            "module": "finance",
            "item_id": c["id"],
            "action": "transfer_user",
            "target_user_id": bob["id"],
        }
        for c in (c1, c2)
    ]
    uds.execute(alice, decisions, executed_by="Admin")

    moved = finance_svc.get_book("Bob", c1["id"])
    assert moved is not None and finance_svc.get_book("Bob", c2["id"]) is not None
    assert moved["shared_with"][0]["target"] == "Carol"

    from services import suggestions_service

    notifs = suggestions_service.get_notifications("Bob")
    assert len(notifs) == 1
    assert "2 items" in notifs[0]["title"]

    assert auth_service.get_user_by_id(alice["id"]) is None
    assert not user_path("Alice").exists()


def test_execute_deletes_item_when_decision_is_delete(users):
    alice = users["alice"]
    shared = _shared_book("Alice", "Shared", "Bob")

    decisions = [
        {
            "module": "finance",
            "item_id": shared["id"],
            "action": "delete",
            "target_user_id": None,
        }
    ]
    uds.execute(alice, decisions, executed_by="Admin")
    assert auth_service.get_user_by_id(alice["id"]) is None
    assert finance_svc.get_book("Alice", shared["id"]) is None


def test_execute_strips_departing_user_references_everywhere(users):
    alice = users["alice"]
    shared = _shared_book("Bob", "Bob thing", "Alice")

    uds.execute(alice, [], executed_by="Admin")

    book = finance_svc.get_book("Bob", shared["id"])
    assert all(s.get("target") != "Alice" for s in book["shared_with"])


def test_execute_failure_midway_leaves_account_intact(users, monkeypatch):
    alice, bob = users["alice"], users["bob"]
    shared = _shared_book("Alice", "Shared", "Bob")

    def boom(*_a, **_kw):
        raise RuntimeError("disk full")

    monkeypatch.setattr(finance_svc, "transfer_ownership", boom)

    decisions = [
        {
            "module": "finance",
            "item_id": shared["id"],
            "action": "transfer_user",
            "target_user_id": bob["id"],
        }
    ]
    with pytest.raises(RuntimeError):
        uds.execute(alice, decisions, executed_by="Admin")

    assert auth_service.get_user_by_id(alice["id"]) is not None
    assert finance_svc.get_book("Alice", shared["id"]) is not None
