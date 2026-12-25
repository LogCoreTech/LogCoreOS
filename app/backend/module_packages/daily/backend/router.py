"""The Today screen's API (/api/v1/daily). Same operations as the AI tools in
agent_tools.py: one thin route per tool, all on the signed-in person's own data."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from module_packages.daily.backend import baby, baby_profile, service
from routers.auth import require_module

_require = require_module("daily")
router = APIRouter()


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


class ChainBody(BaseModel):
    item: str
    date: str | None = None


class FocusBody(BaseModel):
    title: str
    note: str = ""


class TouchBody(BaseModel):
    area: str
    note: str = ""
    date: str | None = None


class TextBody(BaseModel):
    text: str


class SettingsBody(BaseModel):
    baby_due: str | None = None
    clear_baby_due: bool = False
    chain_items: list[dict] | None = None
    areas: list[str] | None = None


@router.get("")
def today(user: dict = Depends(_require)):
    return service.get_today(user["name"])


@router.get("/chain")
def chain(user: dict = Depends(_require)):
    return service.list_chain(user["name"])


@router.post("/chain/check")
def chain_check(body: ChainBody, user: dict = Depends(_require)):
    return _run(service.check_off, user["name"], body.item, body.date)


@router.post("/chain/uncheck")
def chain_uncheck(body: ChainBody, user: dict = Depends(_require)):
    return _run(service.uncheck, user["name"], body.item, body.date)


@router.get("/focus")
def focus(user: dict = Depends(_require)):
    return service.get_focus(user["name"])


@router.put("/focus")
def focus_set(body: FocusBody, user: dict = Depends(_require)):
    return _run(service.set_focus, user["name"], body.title, body.note)


@router.post("/focus/complete")
def focus_complete(user: dict = Depends(_require)):
    return _run(service.complete_focus, user["name"])


@router.get("/areas")
def areas(user: dict = Depends(_require)):
    return service.list_areas(user["name"])


@router.post("/areas/touch")
def areas_touch(body: TouchBody, user: dict = Depends(_require)):
    return _run(service.touch_area, user["name"], body.area, body.note, body.date)


@router.get("/two-minute")
def two_min(user: dict = Depends(_require)):
    return {"items": service.list_two_min(user["name"])}


@router.post("/two-minute")
def two_min_add(body: TextBody, user: dict = Depends(_require)):
    return {"items": _run(service.add_two_min, user["name"], body.text)}


@router.delete("/two-minute/{item_id}")
def two_min_remove(item_id: str, user: dict = Depends(_require)):
    return {"items": _run(service.remove_two_min, user["name"], item_id)}


@router.get("/settings")
def settings_get(user: dict = Depends(_require)):
    return service.get_settings(user["name"])


@router.put("/settings")
def settings_set(body: SettingsBody, user: dict = Depends(_require)):
    return _run(
        service.set_settings,
        user["name"],
        baby_due=body.baby_due,
        clear_baby_due=body.clear_baby_due,
        chain_items=body.chain_items,
        areas=body.areas,
    )


# -- baby log (shared by the family) -------------------------------------------


class BabyBody(BaseModel):
    kind: str
    at: str | None = None
    side: str | None = None
    minutes: float | None = None
    oz: float | None = None
    diaper: str | None = None
    end_at: str | None = None
    note: str = ""
    milk: str | None = None


class BabyEdit(BaseModel):
    at: str | None = None
    end_at: str | None = None
    side: str | None = None
    minutes: float | None = None
    oz: float | None = None
    milk: str | None = None
    diaper: str | None = None
    note: str | None = None


@router.get("/baby")
def baby_card(user: dict = Depends(_require)):
    return baby.card(user)


@router.get("/baby/entries")
def baby_entries(
    date: str | None = None, limit: int = 50, include_hidden: bool = False, user: dict = Depends(_require)
):
    return baby.list_entries(user["name"], date, limit, include_hidden)


@router.post("/baby/entries")
def baby_add(body: BabyBody, user: dict = Depends(_require)):
    return _run(baby.add_entry, user, **body.model_dump())


@router.post("/baby/sleep")
def baby_sleep(user: dict = Depends(_require)):
    return _run(baby.sleep_toggle, user)


@router.post("/baby/entries/{entry_id}/hide")
def baby_hide(entry_id: str, user: dict = Depends(_require)):
    return _run(baby.set_hidden, user, entry_id, True)


@router.post("/baby/entries/{entry_id}/restore")
def baby_restore(entry_id: str, user: dict = Depends(_require)):
    return _run(baby.set_hidden, user, entry_id, False)


@router.patch("/baby/entries/{entry_id}")
def baby_edit(entry_id: str, body: BabyEdit, user: dict = Depends(_require)):
    return _run(baby.edit_entry, user, entry_id, **body.model_dump(exclude_unset=True))


@router.get("/baby/profile")
def baby_profile_get(user: dict = Depends(_require)):
    return baby_profile.get()


@router.put("/baby/profile")
def baby_profile_put(body: dict, user: dict = Depends(_require)):
    return _run(baby_profile.update, user, body)
