"""Money in a family (finance_service._resolve_book_access and the book and
transaction routes): the family book is for Parents, a person's own books
are theirs, a Kid only adds expenses in their own book, Parents can run a
Kid's books."""

import pytest
from fastapi import HTTPException

from module_packages.finance.backend import router as fin
from services import auth_service, finance_service, mod_store_service


@pytest.fixture()
def family(brain):
    mod_store_service.mark_installed("finance", by="test")
    mom = auth_service.create_user("mom@example.com", "password1", "Mom", role="admin")
    dad = auth_service.create_user("dad@example.com", "password1", "Dad")
    kid = auth_service.create_user("kid@example.com", "password1", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    gran = auth_service.create_user("gran@example.com", "password1", "Gran")
    auth_service.update_user(gran["id"], {"feature_role": "guest"})
    return {n: auth_service.get_user_by_name(n) for n in ("Mom", "Dad", "Kid", "Gran")}


def _book(user, name, **kw):
    return fin.create_book(fin.BookCreate(name=name, **kw), user)


def _account(user, book_id):
    return fin.add_account(book_id, fin.AccountCreate(name="Cash", type="cash"), user)


def _tx(user, book_id, account_id, cents, **kw):
    return fin.add_transaction(
        book_id,
        fin.TransactionCreate(date="2026-12-01", amount_cents=cents, account_id=account_id, **kw),
        user,
    )


def _names(user):
    return sorted(b["name"] for b in fin.list_books(False, user))


def _status(exc):
    return exc.value.status_code


def test_who_sees_which_books(family):
    _book(family["Mom"], "Family", pool=True)
    _book(family["Mom"], "Mom's own")
    _book(family["Dad"], "Dad's own")
    _book(family["Dad"], "Kid's allowance", for_user="Kid")

    assert _names(family["Mom"]) == ["Family", "Kid's allowance", "Mom's own"]
    assert _names(family["Dad"]) == ["Dad's own", "Family", "Kid's allowance"]
    assert _names(family["Kid"]) == ["Kid's allowance"]


def test_only_parents_make_family_books_and_books_for_kids(family):
    with pytest.raises(HTTPException) as exc:
        _book(family["Kid"], "Kid family", pool=True)
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        _book(family["Kid"], "Kid's own idea")
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        _book(family["Mom"], "For Dad", for_user="Dad")  # not a kid
    assert _status(exc) == 403


def test_a_kid_only_adds_and_fixes_their_own_expenses(family):
    book = _book(family["Mom"], "Allowance", for_user="Kid")
    account = _account(family["Mom"], book["id"])
    allowance = _tx(family["Mom"], book["id"], account["id"], 1000, payee="Allowance")

    kid = family["Kid"]
    candy = _tx(kid, book["id"], account["id"], -250, payee="Candy")
    assert candy["created_by"] == "Kid"
    with pytest.raises(HTTPException) as exc:
        _tx(kid, book["id"], account["id"], 500, payee="Found money")
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        fin.update_transaction(
            book["id"], allowance["id"], fin.TransactionUpdate(amount_cents=99999), kid
        )
    assert _status(exc) == 403
    fixed = fin.update_transaction(
        book["id"], candy["id"], fin.TransactionUpdate(amount_cents=-300), kid
    )
    assert fixed["amount_cents"] == -300
    with pytest.raises(HTTPException) as exc:
        fin.update_transaction(
            book["id"], candy["id"], fin.TransactionUpdate(amount_cents=300), kid
        )
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        _account(kid, book["id"])
    assert _status(exc) == 403

    seen = fin.list_books(False, kid)[0]
    assert seen["_access"] == "contribute" and seen["total_cents"] == 1000 - 300


def test_guests_have_no_money_and_parents_keep_their_own_private(family):
    _book(family["Mom"], "Mom's own")
    _book(family["Mom"], "Family", pool=True)
    assert _names(family["Gran"]) == []
    mine = [b for b in fin.list_books(False, family["Mom"]) if b["name"] == "Mom's own"][0]
    with pytest.raises(HTTPException) as exc:
        fin.get_book(mine["id"], family["Dad"])
    assert _status(exc) == 404


def test_kids_get_finance_by_default(family):
    from services import features_service

    assert "finance" not in features_service.get_effective_disabled("kid", [], user_name="Kid")
