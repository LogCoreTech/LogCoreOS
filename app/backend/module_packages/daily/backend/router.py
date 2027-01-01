"""The Today screen's API (/api/v1/daily). Same operations as the AI tools in
agent_tools.py: one thin route per tool, all on the signed-in person's own data."""

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from module_packages.daily.backend import baby_alerts, baby, body_record, baby_health, baby_meds, baby_medical, baby_profile, member_health, member_meds, service, sleep_log
from routers.auth import require_module
from services import family_scope, helper_sections
from services.rate_limiter import rate_limit

_require = require_module("daily")
router = APIRouter()


def _not_guest(user: dict = Depends(_require)) -> dict:
    """The baby log is family-only: guests get 403 on reads as well as writes, except a helper
    with the Elora's care section switched on (the route allow-list in helper_sections.py is the
    outer gate; this is the second check)."""
    if family_scope.is_guest(user) and not (helper_sections.has(user, "baby_care") or helper_sections.has(user, "health")):
        raise HTTPException(status_code=403, detail="Guests can't see the baby log.")
    return user


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (ValueError, TypeError, AttributeError) as exc:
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
    outcome: str | None = None       # breast: well/little/none; bottle: finished/left_some/refused
    sides: dict[str, float] | None = None   # {"L": 8, "R": 5} minutes per breast
    left_oz: float | None = None
    ml: float | None = None
    left_ml: float | None = None
    tags: list[str] | None = None
    # Client-made id so a retried save (bad Wi-Fi) can never log twice.
    entry_id: str | None = Field(default=None, pattern=r"^[a-z0-9]{6,32}$")


class BabyEdit(BaseModel):
    at: str | None = None
    end_at: str | None = None
    side: str | None = None
    minutes: float | None = None
    oz: float | None = None
    milk: str | None = None
    outcome: str | None = None
    left_oz: float | None = None
    ml: float | None = None
    left_ml: float | None = None
    diaper: str | None = None
    note: str | None = None
    tags: list[str] | None = None


@router.get("/baby")
def baby_card(user: dict = Depends(_not_guest)):
    return {**baby.card(user), "next_medicine": baby_meds.view(user["name"])["next"]}


@router.get("/baby/entries")
def baby_entries(
    date: str | None = None, limit: int = 50, include_hidden: bool = False, unit: str | None = None, user: dict = Depends(_not_guest)
):
    return baby.list_entries(user["name"], date, limit, include_hidden, unit=unit if unit in ("oz", "ml") else None)


@router.post("/baby/entries")
def baby_add(body: BabyBody, user: dict = Depends(_require)):
    e = _run(baby.add_entry, user, **body.model_dump())
    if e.get("kind") in ("feed", "diaper", "sleep", "pump", "tummy"):
        label = baby.feed_label(e) if e["kind"] == "feed" else (f"{e['diaper']} diaper" if e["kind"] == "diaper" else e["kind"].capitalize())
        baby_alerts.after_log(user, e["kind"], label)
    return e


class PushMode(BaseModel):
    mode: str


@router.get("/baby/push-setting")
def baby_push_get(user: dict = Depends(_not_guest)):
    return {"mode": baby_alerts.push_mode()}


@router.put("/baby/push-setting")
def baby_push_put(body: PushMode, user: dict = Depends(_not_guest)):
    return _run(baby_alerts.set_push_mode, user, body.mode)


class TimerStart(BaseModel):
    type: str | None = None  # breast or bottle (L / R from old callers = breast); left out = breast
    at: str | None = None
    timer_id: str | None = Field(default=None, pattern=r"^[a-z0-9]{6,32}$")


class TimerSwitch(BaseModel):
    type: str
    timer_id: str | None = None


class TimerStop(BaseModel):
    outcome: str | None = None
    oz: float | None = None
    milk: str | None = None
    left_oz: float | None = None
    ml: float | None = None
    left_ml: float | None = None
    note: str = ""
    tags: list[str] | None = None
    timer_id: str | None = None
    stopped_at: str | None = None  # the real Stop tap (the Save tap comes later)


class TimerId(BaseModel):
    timer_id: str | None = None


@router.get("/baby/feed-timer")
def feed_timer(user: dict = Depends(_not_guest)):
    return baby.feed_timer_get(user)


@router.post("/baby/feed-timer/start")
def feed_timer_start(body: TimerStart, user: dict = Depends(_require)):
    return _run(baby.feed_timer_start, user, **body.model_dump())


@router.post("/baby/feed-timer/switch")
def feed_timer_switch(body: TimerSwitch, user: dict = Depends(_require)):
    return _run(baby.feed_timer_switch, user, **body.model_dump())


@router.post("/baby/feed-timer/stop")
def feed_timer_stop(body: TimerStop, user: dict = Depends(_require)):
    r = _run(baby.feed_timer_stop, user, **body.model_dump())
    if r.get("state") == "stopped":
        baby_alerts.after_log(user, "feed", r["entry"].get("label") or "Feed")
    return r


@router.post("/baby/feed-timer/cancel")
def feed_timer_cancel(body: TimerId | None = None, user: dict = Depends(_require)):
    return _run(baby.feed_timer_cancel, user, timer_id=(body.timer_id if body else None))


class SleepBody(BaseModel):
    at: str | None = None  # when the button was really tapped (sent later from the phone's queue)
    entry_id: str | None = Field(default=None, pattern=r"^[a-z0-9]{6,32}$")


@router.post("/baby/sleep")
def baby_sleep(body: SleepBody | None = None, user: dict = Depends(_require)):
    b = body or SleepBody()
    return _run(baby.sleep_toggle, user, at=b.at, entry_id=b.entry_id)


@router.get("/baby/report")
def baby_report(days: int = 7, user: dict = Depends(_not_guest)):
    """The pediatrician page: per-day totals + profile + growth + visits in one read."""
    return {
        "report": baby.day_report(user["name"], days),
        "profile": baby_profile.get(),
        "growth": baby_health.growth(),
        "overview": baby_health.overview(),
        "vaccines": baby_health.vaccine_schedule(),
    }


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
def baby_profile_get(user: dict = Depends(_not_guest)):
    return baby_profile.get()


@router.put("/baby/profile")
def baby_profile_put(body: dict, user: dict = Depends(_require)):
    return _run(baby_profile.update, user, body)


# -- baby health, growth, visits, vaccines, firsts (slice 2) ----------------------

_LOGGERS = {
    "temp": baby_health.log_temp, "weight": baby_health.log_weight, "measure": baby_health.log_measure,
    "jaundice": baby_health.log_jaundice, "medicine": baby_health.log_medicine,
    "vitamin-d": baby_health.log_vitamin_d, "symptom": baby_health.log_symptom,
    "appointment": baby_health.add_appointment, "milestone": baby_health.add_milestone,
    "lab": baby_medical.log_lab, "screen": baby_medical.log_screen, "procedure": baby_medical.log_procedure,
    "body-event": baby_medical.log_body_event, "allergy": baby_medical.log_allergy,
    "breathing-event": baby_medical.log_breathing_event, "reading": baby_medical.log_vital_reading,
    "hospital-stay": baby_medical.log_hospital_stay,
}


@router.get("/baby/health")
def baby_health_get(user: dict = Depends(_not_guest)):
    return baby_health.overview()


@router.get("/baby/health/records")
def baby_health_records(type: str | None = None, include_hidden: bool = False, limit: int = 100,
                        user: dict = Depends(_not_guest)):
    include_hidden = include_hidden and not family_scope.is_guest(user)  # a helper never sees removed records
    return _run(baby_health.list_records, type, include_hidden, limit)


_RESERVED = {"now", "user", "record_id"}


def _check_body(body: dict, allowed) -> None:
    """Unknown keys and the server-only 'now' are a 422, never a 500."""
    bad = sorted(k for k in body if not isinstance(k, str) or k in _RESERVED or (allowed is not None and k not in allowed))
    if bad:
        raise HTTPException(status_code=422, detail="Not allowed: " + ", ".join(map(str, bad)))


@router.post("/baby/health/{kind}")
def baby_health_add(kind: str, body: dict, user: dict = Depends(_require)):
    fn = _LOGGERS.get(kind)
    if fn is None:
        raise HTTPException(status_code=404, detail="Unknown kind: " + ", ".join(_LOGGERS))
    import inspect
    _check_body(body, set(inspect.signature(fn).parameters) - {"user"})
    return _run(fn, user, **body)


@router.patch("/baby/health/records/{record_id}")
def baby_health_edit(record_id: str, body: dict, user: dict = Depends(_require)):
    _check_body(body, {f for fields in baby_health.EDITABLE.values() for f in fields})
    return _run(baby_health.edit_record, user, record_id, **body)


@router.post("/baby/health/records/{record_id}/hide")
def baby_health_hide(record_id: str, user: dict = Depends(_require)):
    return _run(baby_health.set_hidden, user, record_id, True)


@router.post("/baby/health/records/{record_id}/restore")
def baby_health_restore(record_id: str, user: dict = Depends(_require)):
    return _run(baby_health.set_hidden, user, record_id, False)


@router.get("/baby/medicine-plans")
def baby_med_plans(user: dict = Depends(_not_guest)):
    return baby_meds.view(user["name"])


@router.post("/baby/medicine-plans")
def baby_med_plan_add(body: dict, user: dict = Depends(_require)):
    return _run(baby_meds.add_plan, user, body.get("name"), body.get("doses") or [],
                body.get("hour", 9), body.get("minute", 0), body.get("note") or "")


class DoseAnswer(BaseModel):
    on: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    result: str


@router.post("/baby/medicine-plans/{plan_id}/dose")
def baby_med_dose(plan_id: str, body: DoseAnswer, user: dict = Depends(_not_guest)):
    """The Given / Skip buttons in the medicine push."""
    return _run(baby_meds.respond, user, plan_id, body.on, body.result)


@router.post("/baby/medicine-plans/{plan_id}/hide")
def baby_med_plan_hide(plan_id: str, user: dict = Depends(_require)):
    return _run(baby_meds.set_hidden, user, plan_id, True)


@router.post("/baby/medicine-plans/{plan_id}/restore")
def baby_med_plan_restore(plan_id: str, user: dict = Depends(_require)):
    return _run(baby_meds.set_hidden, user, plan_id, False)


@router.get("/baby/growth")
def baby_growth_get(user: dict = Depends(_not_guest)):
    return baby_health.growth()


@router.get("/baby/vaccines")
def baby_vaccines_get(user: dict = Depends(_not_guest)):
    return baby_health.vaccine_schedule()


class VaccineBody(BaseModel):
    done_on: str | None = None
    note: str = ""


@router.post("/baby/vaccines/{code}/done")
def baby_vaccine_done(code: str, body: VaccineBody, user: dict = Depends(_require)):
    return _run(baby_health.mark_vaccine, user, code, body.done_on, body.note)


@router.post("/baby/milestones/{record_id}/photo")
async def baby_photo_add(record_id: str, file: UploadFile = File(...), on: str | None = Form(None),
                         user: dict = Depends(_require)):
    data = await file.read(baby_health.PHOTO_MAX + 1)  # never read more than the cap
    return _run(baby_health.add_photo, user, record_id, data, file.content_type or "", on)


@router.get("/baby/milestones/{record_id}/photo/{index}")
def baby_photo_get(record_id: str, index: int, user: dict = Depends(_not_guest)):
    path, mime = baby_health.photo_file(record_id, index)
    if path is None:
        raise HTTPException(status_code=404, detail="No such photo")
    return FileResponse(str(path), media_type=mime)


# -- one medical timeline, the birth record, documents, the print page --------------


@router.get("/baby/timeline")
def baby_timeline(kinds: str | None = None, daily: bool = False, include_hidden: bool = False, limit: int = 500,
                  before: str | None = None, user: dict = Depends(_not_guest)):
    """Newest first from birth. `kinds` = comma list of row kinds; `daily` adds feeds, diapers and sleep."""
    if family_scope.is_guest(user):  # a helper never sees removed records or the daily feeds/diapers/sleep
        include_hidden = daily = False
    ks = [k for k in (kinds or "").split(",") if k.strip()]
    return _run(baby_medical.timeline, user["name"], [k.strip() for k in ks] or None, daily, include_hidden,
                max(1, min(limit, 5000)), before)


@router.get("/baby/export")
def baby_export(user: dict = Depends(_not_guest)):
    """Everything medical, oldest first, plus the profile and vaccines: the data of the print page."""
    return {**baby_medical.export_rows(user["name"]), "profile": baby_profile.get(),
            "vaccines": baby_health.vaccine_schedule(), "growth": baby_health.growth(), "unit": baby.family_unit()}


@router.get("/baby/birth")
def baby_birth_get(user: dict = Depends(_not_guest)):
    return baby_medical.birth_state(user["name"])


@router.put("/baby/birth")
def baby_birth_put(body: dict, user: dict = Depends(_not_guest)):
    allowed = set(baby_medical.EDITABLE["birth"]) | {"length_cm", "head_cm"}
    _check_body(body, allowed)
    return _run(baby_medical.set_birth, user, {k: v for k, v in body.items() if k != "at"}, body.get("at"))


@router.post("/baby/documents")
async def baby_document_add(file: UploadFile = File(...), title: str = Form(""), doc_kind: str = Form("other"),
                            attach_to: str | None = Form(None), note: str = Form(""), at: str | None = Form(None),
                            user: dict = Depends(_not_guest)):
    data = await file.read(baby_medical.DOC_MAX + 1)  # never read more than the cap
    return _run(baby_medical.add_document, user, data, file.content_type or "", title, doc_kind, attach_to, note, at)


@router.get("/baby/documents/{record_id}")
def baby_document_get(record_id: str, user: dict = Depends(_not_guest)):
    path, mime = baby_medical.document_file(record_id)
    if path is None:
        raise HTTPException(status_code=404, detail="No such document")
    return FileResponse(str(path), media_type=mime)


# -- everyone's health history: /member/{name}/... ("baby", a grown-up's name, or "me") -------------------------
# A grown-up's record is private to them unless they switch "share with spouse" on; the baby's is shared by
# both parents. Someone else's private record is a 403 here, the same as in the MCP tools.


def _run_member(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except member_health.AccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/member")
def member_list(user: dict = Depends(_not_guest)):
    return {"members": member_health.members_for(user), "adult_kinds": list(member_health.ADULT_TYPES)}


@router.get("/member/{member}/medicines")
def member_medicines(member: str, user: dict = Depends(_not_guest)):
    return _run_member(member_meds.view, user, member)


@router.post("/member/{member}/medicines/plans")
def member_med_plan_add(member: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {"name", "amount", "times", "every_hours", "start_on", "end_on", "note"})
    return _run_member(member_meds.add_plan, user, member, **body)


@router.post("/member/{member}/medicines/plans/{plan_id}/hide")
def member_med_plan_hide(member: str, plan_id: str, user: dict = Depends(_not_guest)):
    return _run_member(member_meds.set_plan_hidden, user, member, plan_id, True)


@router.post("/member/{member}/medicines/plans/{plan_id}/restore")
def member_med_plan_restore(member: str, plan_id: str, user: dict = Depends(_not_guest)):
    return _run_member(member_meds.set_plan_hidden, user, member, plan_id, False)


@router.get("/member/{member}/timeline")
def member_timeline(member: str, kinds: str | None = None, include_hidden: bool = False, limit: int = 500,
                    before: str | None = None, user: dict = Depends(_not_guest)):
    include_hidden = include_hidden and not family_scope.is_guest(user)
    ks = [k.strip() for k in (kinds or "").split(",") if k.strip()]
    return _run_member(member_health.timeline, user, member, ks or None, include_hidden, max(1, min(limit, 5000)), before)


@router.get("/member/{member}/export")
def member_export(member: str, user: dict = Depends(_not_guest)):
    return _run_member(member_health.export_rows, user, member)


@router.get("/member/{member}/blood-type")
def member_blood_type_get(member: str, user: dict = Depends(_not_guest)):
    return _run_member(member_health.get_blood_type, user, member)


@router.put("/member/{member}/blood-type")
def member_blood_type_put(member: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {"blood_type"})
    return _run_member(member_health.set_blood_type, user, member, body.get("blood_type", ""))


@router.post("/member/{member}/health/{kind}")
def member_health_add(member: str, kind: str, body: dict, user: dict = Depends(_not_guest)):
    fn = member_health.ADD_FUNCS.get(kind)
    if fn is None:
        raise HTTPException(status_code=404, detail="Unknown kind: " + ", ".join(member_health.ADD_FUNCS))
    import inspect
    _check_body(body, set(inspect.signature(fn).parameters) - {"viewer", "member"})
    return _run_member(fn, user, member, **body)


@router.patch("/member/{member}/records/{record_id}")
def member_record_edit(member: str, record_id: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {f for fields in member_health.EDITABLE.values() for f in fields} | {f for fields in baby_health.EDITABLE.values() for f in fields})
    return _run_member(member_health.edit_record, user, record_id, member, **body)


@router.post("/member/{member}/records/{record_id}/hide")
def member_record_hide(member: str, record_id: str, user: dict = Depends(_not_guest)):
    return _run_member(member_health.set_hidden, user, record_id, member, True)


@router.post("/member/{member}/records/{record_id}/restore")
def member_record_restore(member: str, record_id: str, user: dict = Depends(_not_guest)):
    return _run_member(member_health.set_hidden, user, record_id, member, False)

# -- body record: /member/{member}/body/... (metrics, catalog, workouts, program). Same privacy as the health records. --------


@router.get("/member/{member}/body")
def body_get(member: str, metric: str | None = None, group: str | None = None, limit: int = 60,
             full: bool = False, user: dict = Depends(_not_guest)):
    return _run_member(body_record.get_metrics, user, member, metric, group, limit, full)


@router.get("/member/{member}/body/catalog")
def body_catalog_get(member: str, user: dict = Depends(_not_guest)):
    return _run_member(body_record.catalog, user, member)


@router.post("/member/{member}/body/catalog")
def body_catalog_add(member: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {"key", "label", "group", "unit", "low", "high"})
    return _run_member(body_record.add_catalog_entry, user, member, **body)


@router.post("/member/{member}/body/metric")
def body_metric_add(member: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {"metric", "value", "at", "note", "unit", "range_low", "range_high"})
    return _run_member(body_record.log_metric, user, member, **body)


@router.get("/member/{member}/body/workouts")
def body_workouts_get(member: str, limit: int = 30, include_hidden: bool = False, user: dict = Depends(_not_guest)):
    return _run_member(body_record.get_workouts, user, member, limit, include_hidden)


@router.post("/member/{member}/body/workouts")
def body_workout_add(member: str, body: dict, user: dict = Depends(_not_guest)):
    _check_body(body, {"name", "sets", "at", "finish", "note"})
    return _run_member(body_record.log_workout, user, member, **body)


@router.post("/member/{member}/body/workouts/{workout_id}/hide")
def body_workout_hide(member: str, workout_id: str, user: dict = Depends(_not_guest)):
    return _run_member(body_record.set_workout_hidden, user, workout_id, member, True)


@router.post("/member/{member}/body/workouts/{workout_id}/restore")
def body_workout_restore(member: str, workout_id: str, user: dict = Depends(_not_guest)):
    return _run_member(body_record.set_workout_hidden, user, workout_id, member, False)


@router.get("/member/{member}/body/program")
def body_program_get(member: str, day: str | None = None, user: dict = Depends(_not_guest)):
    return _run_member(body_record.get_program, user, member, day)



@router.post("/member/{member}/documents")
async def member_document_add(member: str, file: UploadFile = File(...), title: str = Form(""), doc_kind: str = Form("other"),
                              note: str = Form(""), at: str | None = Form(None), user: dict = Depends(_not_guest)):
    data = await file.read(baby_medical.DOC_MAX + 1)
    return _run_member(member_health.add_document, user, member, data, file.content_type or "", title, doc_kind, note, at)


@router.get("/member/{member}/documents/{record_id}")
def member_document_get(member: str, record_id: str, user: dict = Depends(_not_guest)):
    path, mime = _run_member(member_health.document_file, user, member, record_id)
    if path is None:
        raise HTTPException(status_code=404, detail="No such document")
    return FileResponse(str(path), media_type=mime)


# -- sleep: one view for the baby and every grown-up, and one door for monitors ---------------------------------
# /sleep/{member}/... ("baby", a name, or "me"). Same privacy as the History tab. A monitor posts to /sleep/ingest
# with its own device token (not a login).

_bearer = HTTPBearer(auto_error=False)
_sleep_limit = rate_limit(60, 60)


class SleepAddBody(BaseModel):
    start: str
    end: str
    note: str = ""


class SleepEditBody(BaseModel):
    start: str | None = None
    end: str | None = None
    note: str | None = None


class DeviceBody(BaseModel):
    name: str = ""
    role: str = "night"


def _subject(user, member):
    return _run_member(member_health.resolve, user, member)


@router.post("/sleep/ingest", dependencies=[Depends(_sleep_limit)])
async def sleep_ingest(request: Request, credentials: HTTPAuthorizationCredentials = Depends(_bearer)):
    who = sleep_log.authenticate(credentials.credentials if credentials else "")
    if who is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked sleep device token")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Body must be JSON")
    try:
        return sleep_log.ingest(who[0], who[1], payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/sleep/{member}")
def sleep_view(member: str, days: int = 14, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.view(user, _subject(user, member), days))


@router.post("/sleep/{member}/toggle")
def sleep_toggle(member: str, body: SleepBody | None = None, user: dict = Depends(_not_guest)):
    b = body or SleepBody()
    return _run_member(lambda: sleep_log.toggle(user, _subject(user, member), at=b.at, entry_id=b.entry_id))


@router.post("/sleep/{member}/add")
def sleep_add(member: str, body: SleepAddBody, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.add_manual(user, _subject(user, member), body.start, body.end, body.note))


@router.patch("/sleep/{member}/rows/{sid}")
def sleep_edit(member: str, sid: str, body: SleepEditBody, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.edit(user, _subject(user, member), sid, body.start, body.end, body.note))


@router.post("/sleep/{member}/rows/{sid}/hide")
def sleep_hide(member: str, sid: str, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.set_hidden(user, _subject(user, member), sid, True))


@router.post("/sleep/{member}/rows/{sid}/restore")
def sleep_restore(member: str, sid: str, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.set_hidden(user, _subject(user, member), sid, False))


@router.get("/sleep/{member}/devices")
def sleep_devices(member: str, user: dict = Depends(_not_guest)):
    return {"devices": _run_member(lambda: sleep_log.list_devices(user, _subject(user, member)))}


@router.post("/sleep/{member}/devices")
def sleep_device_new(member: str, body: DeviceBody, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.create_device(user, _subject(user, member), body.name, body.role))


@router.delete("/sleep/{member}/devices/{device_id}")
def sleep_device_revoke(member: str, device_id: str, user: dict = Depends(_not_guest)):
    return _run_member(lambda: sleep_log.revoke_device(user, _subject(user, member), device_id))
