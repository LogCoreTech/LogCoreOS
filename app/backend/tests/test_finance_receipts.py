"""Finance receipts: attach/read/delete a transaction's receipt files."""

import pytest

from services import finance_service as fin


@pytest.fixture()
def book(brain):
    return fin.create_book("Alice", name="Household", created_by="Alice")


@pytest.fixture()
def checking(brain, book):
    return fin.add_account("Alice", book["id"], {"name": "Checking", "type": "checking"})


def _tx(book, checking, amount, day, category="", **kw):
    return fin.add_transaction(
        "Alice",
        book,
        {
            "date": day,
            "amount_cents": amount,
            "account_id": checking["id"],
            "category": category,
            **kw,
        },
        "Alice",
    )


def test_receipt_lifecycle(brain, book, checking):
    tx = _tx(fin.get_book("Alice", book["id"]), checking, -45_00, "2026-07-01")
    meta = fin.add_receipt(
        "Alice", book["id"], tx["id"], "lunch ../receipt.jpg", "image/jpeg", b"JPEGDATA"
    )
    # Disk name is the uuid, original name sanitized in metadata only
    assert "/" not in meta["filename"] and ".." not in meta["filename"]
    found = fin.get_receipt("Alice", book["id"], tx["id"], meta["id"])
    assert found is not None
    path, mime, _fname = found
    assert path.name == f"{meta['id']}.jpg"
    assert path.read_bytes() == b"JPEGDATA"

    fresh_tx = fin.get_transaction("Alice", book["id"], tx["id"])
    assert len(fresh_tx["attachments"]) == 1

    assert fin.delete_receipt("Alice", book["id"], tx["id"], meta["id"])
    assert fin.get_receipt("Alice", book["id"], tx["id"], meta["id"]) is None
    assert fin.get_transaction("Alice", book["id"], tx["id"])["attachments"] == []


def test_receipt_validation(brain, book, checking):
    tx = _tx(fin.get_book("Alice", book["id"]), checking, -45_00, "2026-07-01")
    with pytest.raises(ValueError):
        fin.add_receipt("Alice", book["id"], tx["id"], "x.exe", "application/x-exe", b"nope")
    with pytest.raises(ValueError):
        fin.add_receipt(
            "Alice",
            book["id"],
            tx["id"],
            "big.jpg",
            "image/jpeg",
            b"x" * (fin.MAX_RECEIPT_BYTES + 1),
        )


def test_delete_transaction_removes_receipts(brain, book, checking):
    tx = _tx(fin.get_book("Alice", book["id"]), checking, -45_00, "2026-07-01")
    meta = fin.add_receipt("Alice", book["id"], tx["id"], "r.pdf", "application/pdf", b"PDF")
    receipt_dir = fin._receipts_dir("Alice", book["id"], tx["id"])
    assert receipt_dir.exists()
    fin.delete_transaction("Alice", book["id"], tx["id"])
    assert not receipt_dir.exists()
    assert meta["id"]  # (referenced to satisfy lints)
