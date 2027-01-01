"""AI / MCP tools for the Today screen. Everything the screen shows can be read
and changed here: the daily chain, the focus, the seven areas, the 2-minute
list and the settings. Reads are grantable with Today -> read; writes need
Today -> write. Same shape as the Calendar module's agent_tools.py."""

from module_packages.daily.backend import body_catalog, body_record, baby, baby_health, baby_meds, baby_medical, baby_profile, member_health, member_meds, service, sleep_log

_DATE = {"type": "string", "description": "YYYY-MM-DD (default: today)"}
_PROFILE = {
    "name": {"type": "string"}, "sex": {"type": "string", "description": "boy or girl (picks the WHO growth chart)"}, "birth_date": {"type": "string", "description": "YYYY-MM-DD"},
    "birth_time": {"type": "string", "description": "e.g. 3:42 AM"}, "place": {"type": "string"},
    "hospital": {"type": "string"}, "pediatrician": {"type": "string"},
    "delivery_type": {"type": "string", "enum": list(baby_medical.DELIVERY_TYPES)}, "blood_type": {"type": "string", "enum": list(baby_medical.BLOOD_TYPES)},
    "birth_weight_oz": {"type": "number", "description": "ounces (7 lb 4 oz = 116)"},
    "length_in": {"type": "number"}, "head_circumference_in": {"type": "number"},
    "apgar_1": {"type": "number"}, "apgar_5": {"type": "number"}, "notes": {"type": "string"},
    "feed_unit": {"type": "string", "enum": ["oz", "ml"], "description": "The family-wide unit for feed and pump amounts (both phones follow it)"},
    "wet_diaper_min_doctor": {"type": ["integer", "string", "null"], "description": "Wet diapers per day her doctor said (1-20); null or blank clears it (general chart)"},
}
_AT = {"type": "string", "description": "When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}
_NONE = {"type": "object", "properties": {}, "required": []}
_MEMBER = {"type": "string", "description": "Whose record: a family member's name (e.g. Anthony, Jaylin) or 'baby'. Blank = the person using the key."}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


TOOL_SCHEMAS = [
    {
        "name": "get_today",
        "description": (
            "The whole Today screen in one read: date, days to the baby, the right-now focus, "
            "the daily chain with streaks and 14-day dots, the next 3 tasks, the 7 areas and "
            "the 2-minute list."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "list_chain",
        "description": (
            "The daily chain (default items: Workout, Family prayer 8 PM). Rule: never two days "
            "in a row missed. One miss is forgiven; a second miss in a row resets the streak to "
            "0. Returns per item: streak, today_done, at_risk (yesterday missed, so today must "
            "be done) and the last 14 days as dots (yes / missed / today / none)."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "check_off_chain",
        "description": "Mark a chain item done for a day (default today). item = its name, e.g. 'Workout'.",
        "input_schema": _obj({"item": {"type": "string"}, "date": _DATE}, ["item"]),
    },
    {
        "name": "uncheck_chain",
        "description": "Undo a chain check-off for a day (default today).",
        "input_schema": _obj({"item": {"type": "string"}, "date": _DATE}, ["item"]),
    },
    {
        "name": "get_focus",
        "description": "The single 'Right now' focus card (title + short note), or null when none is open.",
        "input_schema": _NONE,
    },
    {
        "name": "set_focus",
        "description": (
            "Set the one 'Right now' thing: a short title and a short note. Replaces the "
            "current focus."
        ),
        "input_schema": _obj({"title": {"type": "string"}, "note": {"type": "string"}}, ["title"]),
    },
    {
        "name": "complete_focus",
        "description": (
            "Mark the current focus done (the DONE button). If its title is a chain item, "
            "that item is checked off today too."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "list_areas",
        "description": (
            "The seven life areas (default Faith, Husband, Dad, Body, Mind, LogCore, Friends): "
            "last-touched date and note, days since, open tasks (tasks whose category or tag "
            "is the area name), this week's 7 dots, and a warning like 'nothing in 9 days'."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "touch_area",
        "description": "Log that you spent time on a life area (optional short note, date default today).",
        "input_schema": _obj(
            {"area": {"type": "string"}, "note": {"type": "string"}, "date": _DATE}, ["area"]
        ),
    },
    {
        "name": "list_two_minute",
        "description": "The '2 minutes' list: small quick actions for when there is almost no time.",
        "input_schema": _NONE,
    },
    {
        "name": "add_two_minute",
        "description": "Add a quick action to the 2-minute list.",
        "input_schema": _obj({"text": {"type": "string"}}, ["text"]),
    },
    {
        "name": "remove_two_minute",
        "description": "Remove a quick action from the 2-minute list (by its id or exact text).",
        "input_schema": _obj({"id": {"type": "string"}}, ["id"]),
    },
    {
        "name": "get_today_settings",
        "description": "Today screen settings: baby due date, chain items and the area names.",
        "input_schema": _NONE,
    },
    {
        "name": "set_today_settings",
        "description": (
            "Change Today settings. baby_due (YYYY-MM-DD) drives the days-to-baby tile. "
            "chain_items = the whole list [{label, time?}] (history of kept items stays). "
            "areas = the whole list of area names."
        ),
        "input_schema": _obj(
            {
                "baby_due": {"type": "string"},
                "clear_baby_due": {"type": "boolean"},
                "chain_items": {"type": "array", "items": {"type": "object"}},
                "areas": {"type": "array", "items": {"type": "string"}},
            }
        ),
    },
    {
        "name": "add_baby_entry",
        "description": (
            "Log something about the baby (shared by the whole family; records who logged it). "
            "kind = feed (needs side: breast or bottle; optional minutes or oz), diaper (needs "
            "diaper: wet, dirty or both), sleep (start at; optional end_at, else the baby is "
            "asleep until stopped) or note (needs note). `at` = when it happened, e.g. '3:10 AM' "
            "(today, or yesterday if that is still ahead) or '2026-12-25T03:10'; default now. "
            "'Fed at 3:10 breast 15 min' = kind feed, side breast, minutes 15, at '3:10 AM'."
        ),
        "input_schema": _obj(
            {
                "kind": {"type": "string", "enum": ["feed", "sleep", "diaper", "note"]},
                "at": {"type": "string"},
                "side": {"type": "string", "enum": ["breast", "bottle", "L", "R"], "description": "breast or bottle (L / R from old callers are saved as breast)"},
                "minutes": {"type": "number"},
                "oz": {"type": "number"},
                "ml": {"type": "number", "description": "Amount in millilitres (kept exactly; use instead of oz)"},
                "left_ml": {"type": "number"},
                "outcome": {"type": "string", "description": "Breast: well, little or none (didn't latch = an attempt, not a feed). Bottle: finished, left_some or refused (an attempt)."},
                "sides": {"type": "object", "description": "Old callers only: minutes per breast, e.g. {\"L\": 8, \"R\": 5}; saved as one breast feed with the total"},
                "milk": {"type": "string", "enum": ["breastmilk", "formula"]},
                "left_oz": {"type": "number"},
                "diaper": {"type": "string", "enum": ["wet", "dirty", "both"]},
                "end_at": {"type": "string"},
                "note": {"type": "string"},
            },
            ["kind"],
        ),
    },
    {
        "name": "stop_baby_sleep",
        "description": "Sleep button: ends the baby's open sleep, or starts one if the baby is awake.",
        "input_schema": _NONE,
    },
    {
        "name": "list_baby_entries",
        "description": "Baby log entries, newest first (feeds, sleep, diapers, notes). Optional date YYYY-MM-DD, limit, include_hidden.",
        "input_schema": _obj(
            {"date": _DATE, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}
        ),
    },
    {
        "name": "baby_summary",
        "description": (
            "The baby card in one read: time since the last feed (breast or bottle; "
            "there is no left/right and no next-side suggestion), last diaper, sleep so far today, whether the baby is asleep now, feeds "
            "and diapers today, and 'next feed around' from the average gap between feeds."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "hide_baby_entry",
        "description": "Hide a wrong baby log entry by id (hidden for 30 days, then deleted for good); restore=true brings it back.",
        "input_schema": _obj({"id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "log_feed",
        "description": "Log a baby feed. side breast (with minutes; old L / R / sides {L:8,R:5} are accepted and saved as one breast feed with the minutes added) or bottle (with oz and milk breastmilk = pumped, or formula). outcome: breast well/little/none, bottle finished/left_some/refused (none or refused = an ATTEMPT: kept in the log but not counted as a feed). A breast feed with oz = then a bottle, same entry. left_oz = bottle left over.",
        "input_schema": _obj({"side": {"type": "string", "enum": ["breast", "bottle", "L", "R"], "description": "breast or bottle. L / R are still accepted from old callers and are saved as breast."}, "minutes": {"type": "number"}, "sides": {"type": "object"}, "outcome": {"type": "string", "enum": ["well", "little", "none", "finished", "left_some", "refused"]}, "left_oz": {"type": "number"}, "oz": {"type": "number"}, "ml": {"type": "number", "description": "millilitres, kept exactly (instead of oz)"}, "left_ml": {"type": "number"}, "milk": {"type": "string", "enum": ["breastmilk", "formula"]}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}, "note": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string", "enum": ["sleepy", "took_poorly", "spit_up", "good_feed"]}}}, ["side"]),
    },
    {
        "name": "log_pump",
        "description": "Log a pumping session: oz, side L, R or both, optional minutes.",
        "input_schema": _obj({"oz": {"type": "number"}, "ml": {"type": "number", "description": "millilitres, kept exactly (instead of oz)"}, "side": {"type": "string", "enum": ["L", "R", "both"]}, "minutes": {"type": "number"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}),
    },
    {
        "name": "log_diaper",
        "description": "Log a diaper: wet, dirty or both; note = color or anything to remember.",
        "input_schema": _obj({"diaper": {"type": "string", "enum": ["wet", "dirty", "both"]}, "note": {"type": "string"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}, ["diaper"]),
    },
    {
        "name": "log_sleep",
        "description": "Baby sleep. With start (at) and end_at it logs a finished sleep; with neither it presses the Sleep button (starts, or stops the open sleep).",
        "input_schema": _obj({"at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}, "end_at": {"type": "string"}}),
    },
    {
        "name": "log_tummy_time",
        "description": "Log tummy time in minutes.",
        "input_schema": _obj({"minutes": {"type": "number"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}, ["minutes"]),
    },
    {
        "name": "get_baby_today",
        "description": "The baby today: time since last feed, next feed estimate, last diaper, wet/dirty counts, sleep total, pumped oz, tummy minutes.",
        "input_schema": _NONE,
    },
    {
        "name": "get_baby_log",
        "description": "Baby log entries, newest first. Optional date YYYY-MM-DD, limit, include_hidden.",
        "input_schema": _obj({"date": _DATE, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}),
    },
    {
        "name": "edit_baby_entry",
        "description": "Fix a baby log entry by id: at, end_at, side (breast or bottle; old L / R entries show as Breast), minutes, oz, milk, diaper or note.",
        "input_schema": _obj({"id": {"type": "string"}, "at": {"type": "string"}, "end_at": {"type": "string"}, "side": {"type": "string"}, "minutes": {"type": "number"}, "oz": {"type": "number"}, "ml": {"type": "number"}, "left_ml": {"type": "number"}, "milk": {"type": "string"}, "diaper": {"type": "string"}, "note": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}}, ["id"]),
    },
    {
        "name": "get_baby_profile",
        "description": "The baby's profile and birth record (blank fields are empty), and the Contacts record id. wet_diaper_min_doctor = the wet diapers per day her doctor said (blank = the general chart).",
        "input_schema": _NONE,
    },
    {
        "name": "update_baby_profile",
        "description": "Change the baby's profile fields (only the ones given). Plain facts only. wet_diaper_min_doctor = wet diapers per day per her doctor (whole number 1-20; the newborn card then shows it as 'N+ per her doctor'); send null or blank to clear it.",
        "input_schema": _obj(_PROFILE),
    },
    {
        "name": "set_feed_side_mode",
        "description": "No longer used: feeds are logged as breast or bottle, with no left/right and no next-side suggestion. The call is accepted and stored for old callers but changes nothing on screen. Logged feeds are never changed.",
        "input_schema": _obj({"mode": {"type": "string", "enum": ["both", "L", "R"]}}, ["mode"]),
    },
    {
        "name": "create_birth_record",
        "description": "Create the birth record and the baby's person in Contacts (name, birth_date, birth_time, place, weight, length, head, APGAR, blood type, delivery type, pediatrician, hospital, notes; any may be blank). Refuses if one exists.",
        "input_schema": _obj(_PROFILE),
    },
    {
        "name": "log_temperature",
        "description": "Log the baby's temperature (unit F or C). Returns the plain AAP fact: under 3 months, 100.4 F / 38 C or higher = call the doctor now (call_doctor_now is true then). No advice beyond that.",
        "input_schema": _obj({"value": {"type": "number"}, "unit": {"type": "string", "enum": ["F", "C"]}, "method": {"type": "string", "enum": list(baby_medical.TEMP_METHODS)}, "note": {"type": "string"}, "at": _AT}, ["value"]),
    },
    {
        "name": "log_baby_weight",
        "description": "Log a weight check: weight_oz, or lb and oz. Also feeds the growth chart (WHO percentile returned when birth date and sex are set).",
        "input_schema": _obj({"weight_oz": {"type": "number"}, "lb": {"type": "number"}, "oz": {"type": "number"}, "on": _DATE, "note": {"type": "string"}}),
    },
    {
        "name": "log_baby_measurement",
        "description": "Log a growth check with weight_oz, length_in and/or head_in (inches). Returns WHO percentiles.",
        "input_schema": _obj({"weight_oz": {"type": "number"}, "length_in": {"type": "number"}, "head_in": {"type": "number"}, "on": _DATE, "note": {"type": "string"}}),
    },
    {
        "name": "log_jaundice",
        "description": "Log a jaundice note (what was seen, optional bilirubin number from a test and where).",
        "input_schema": _obj({"note": {"type": "string"}, "bilirubin": {"type": "number"}, "where": {"type": "string"}, "at": _AT}),
    },
    {
        "name": "log_medicine",
        "description": "Log a medicine given: name, dose, time; next_due or interval_hours sets when the next one is due.",
        "input_schema": _obj({"name": {"type": "string"}, "dose": {"type": "string"}, "interval_hours": {"type": "number"}, "next_due": {"type": "string"}, "note": {"type": "string"}, "at": _AT}, ["name"]),
    },
    {
        "name": "add_baby_medicine_plan",
        "description": "Create a baby medicine dose plan: name, doses = list of {on: YYYY-MM-DD, amount: '4 drops', done_record_id?}, hour/minute of the daily reminder (default 9:00 local), note. Each due dose pushes a reminder to both parents once; logging the medicine (log_medicine, same name, within 3 days) ticks the nearest planned dose. Loading the same plan twice does nothing.",
        "input_schema": _obj({"name": {"type": "string"}, "doses": {"type": "array", "items": {"type": "object", "properties": {"on": {"type": "string"}, "amount": {"type": "string"}, "done_record_id": {"type": "string"}}}}, "hour": {"type": "integer"}, "minute": {"type": "integer"}, "note": {"type": "string"}}, ["name", "doses"]),
    },
    {
        "name": "get_baby_medicine_plan",
        "description": "The baby's medicine plans: each dose done / due (today) / upcoming / missed, plus the 'next:' line (e.g. 'next: Natal K, 2 drops, Fri').",
        "input_schema": _NONE,
    },
    {
        "name": "hide_baby_medicine_plan",
        "description": "Hide a medicine plan (kept, not deleted); restore=true brings it back.",
        "input_schema": _obj({"id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "log_vitamin_d",
        "description": "Log vitamin D drops given (next due in 24 hours).",
        "input_schema": _obj({"dose": {"type": "string"}, "at": _AT}),
    },
    {
        "name": "log_symptom",
        "description": "Log a symptom in plain words (e.g. 'congested', 'spit up a lot') with a free note.",
        "input_schema": _obj({"symptom": {"type": "string"}, "note": {"type": "string"}, "at": _AT}, ["symptom"]),
    },
    {
        "name": "get_baby_health",
        "description": "The health screen in one read: latest temperatures, jaundice notes, medicines and next-due times, symptoms, weights, appointments, firsts, and vaccines due now.",
        "input_schema": _NONE,
    },
    {
        "name": "get_baby_growth",
        "description": "Growth points (birth + checks) with WHO percentiles for weight, length and head, and the latest of each. Needs the birth date and sex in the profile.",
        "input_schema": _NONE,
    },
    {
        "name": "add_baby_appointment",
        "description": "Add a pediatrician visit: at (date/time), title, provider, questions to ask (list), said (what the doctor said, after).",
        "input_schema": _obj({"at": _AT, "title": {"type": "string"}, "provider": {"type": "string"}, "questions": {"type": "array", "items": {"type": "string"}}, "said": {"type": "string"}}, ["at"]),
    },
    {
        "name": "edit_baby_health_record",
        "description": "Fix or add to a health record by id (from get_baby_health_log): e.g. an appointment's questions or said, a medicine's dose, a milestone's note.",
        "input_schema": _obj({"id": {"type": "string"}, "at": {"type": "string"}, "on": {"type": "string"}, "note": {"type": "string"}, "name": {"type": "string"}, "dose": {"type": "string"}, "next_due": {"type": "string"}, "title": {"type": "string"}, "provider": {"type": "string"}, "questions": {"type": "array", "items": {"type": "string"}}, "said": {"type": "string"}, "symptom": {"type": "string"}, "weight_oz": {"type": "number"}, "length_in": {"type": "number"}, "head_in": {"type": "number"}, "bilirubin": {"type": "number"}, "done_on": {"type": "string"}, "duration_s": {"type": "number"}, "repeats": {"type": "integer"}, "gap_s": {"type": "number"}, "lowest_spo2": {"type": "number"}, "heart_rate": {"type": "number"}, "color": {"type": "string"}, "tone": {"type": "string"}, "responsive": {"type": "boolean"}, "breathing": {"type": "string"}, "actions": {"type": "array", "items": {"type": "string"}}, "recovery_s": {"type": "number"}, "state_after": {"type": "string"}, "minutes_since_feed": {"type": "number"}, "spit_up": {"type": "boolean"}, "source": {"type": "string"}, "value": {"type": "number"}, "metric": {"type": "string"}, "unit": {"type": "string"}, "stay_type": {"type": "string"}, "place": {"type": "string"}, "reason": {"type": "string"}, "tests": {"type": "array", "items": {"type": "string"}}, "test_ids": {"type": "array", "items": {"type": "string"}}, "doctors": {"type": "array", "items": {"type": "string"}}, "discharge_instructions": {"type": "string"}, "follow_ups": {"type": "array", "items": {"type": "string"}}, "linked_ids": {"type": "array", "items": {"type": "string"}}}, ["id"]),
    },
    {
        "name": "get_baby_health_log",
        "description": "Health records newest first, with ids. Optional type: temp, measure, jaundice, medicine, symptom, appointment, vaccine, milestone, lab, screen, birth, procedure, body_event, allergy, document, breathing_event, vital_reading, hospital_stay.",
        "input_schema": _obj({"type": {"type": "string"}, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}),
    },
    {
        "name": "hide_baby_health_record",
        "description": "Hide a wrong health record by id (hidden for 30 days, then deleted for good); restore=true brings it back.",
        "input_schema": _obj({"id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "get_baby_vaccines",
        "description": "The CDC vaccine schedule birth to 2 years with due dates from the birth date, status (done, due, overdue, upcoming) and done dates. The pediatrician sets the real schedule.",
        "input_schema": _NONE,
    },
    {
        "name": "mark_baby_vaccine_done",
        "description": "Mark a vaccine dose done by code (like dtap-1, hepb-2; codes are in get_baby_vaccines) on a date.",
        "input_schema": _obj({"code": {"type": "string"}, "done_on": _DATE, "note": {"type": "string"}}, ["code"]),
    },
    {
        "name": "log_baby_lab",
        "description": "Log a lab result (blood test etc.): test (glucose, bilirubin, blood type, coombs, cbc, hematocrit, crp, blood culture, or any name), value (number or words like 'negative'), unit, range = the normal range AS PRINTED by the lab (e.g. '70-99'; only that range is ever shown), where/who, note, flagged. at = when drawn (past time ok). A result outside the printed range is marked 'ask her doctor'. Plain facts only.",
        "input_schema": _obj({"test": {"type": "string"}, "value": {"type": "string", "description": "A number, or words. test=blood_type: ONLY one of " + ", ".join(baby_medical.BLOOD_TYPES) + ". test=coombs: ONLY Positive, Negative or Pending. Anything else is refused."}, "unit": {"type": "string"}, "range": {"type": "string"}, "where": {"type": "string"}, "note": {"type": "string"}, "flagged": {"type": "boolean"}, "at": _AT}, ["test", "value"]),
    },
    {
        "name": "log_baby_screen",
        "description": "Log a newborn screen. kind = blood_spot (status sent, result or retest), hearing (left and right: pass or refer), cchd (heart pulse-ox: pass, fail or repeat), eye or hip (pass or refer). A refer / fail / repeat / retest is marked 'ask her doctor'.",
        "input_schema": _obj({"kind": {"type": "string", "enum": list(baby_medical.SCREEN_KINDS)}, "result": {"type": "string"}, "status": {"type": "string"}, "left": {"type": "string"}, "right": {"type": "string"}, "where": {"type": "string"}, "note": {"type": "string"}, "at": _AT}, ["kind"]),
    },
    {
        "name": "log_baby_breathing_event",
        "description": "Log a breathing / color event (apnea or BRUE spell). Plain facts only, never advice. at = when it started (past ok); duration_s seconds; repeats = how many times in a row (default 1); gap_s = seconds between repeats; lowest_spo2 = lowest oxygen %; heart_rate; color normal/pale/blue/gray; tone normal/limp/stiff/jerking; responsive true/false; breathing normal/paused/gasping/choking; actions (list) any of stimulation, repositioning, back_blows, cpr, called_911; recovery_s = seconds to recover; state_after normal/groggy/sleepy; minutes_since_feed (left out = worked out from the feed log); spit_up true/false; source owlet/hospital_monitor/parent_saw_it/other; note. Oxygen under 90, pale/blue/gray, limp or not responsive is marked 'ask her doctor'. Fix with edit_baby_health_record, remove with hide_baby_health_record.",
        "input_schema": _obj({"at": _AT, "duration_s": {"type": "number"}, "repeats": {"type": "integer"}, "gap_s": {"type": "number"}, "lowest_spo2": {"type": "number"}, "heart_rate": {"type": "number"}, "color": {"type": "string", "enum": list(baby_medical.EVENT_COLORS)}, "tone": {"type": "string", "enum": list(baby_medical.EVENT_TONES)}, "responsive": {"type": "boolean"}, "breathing": {"type": "string", "enum": list(baby_medical.EVENT_BREATHING)}, "actions": {"type": "array", "items": {"type": "string", "enum": list(baby_medical.EVENT_ACTIONS)}}, "recovery_s": {"type": "number"}, "state_after": {"type": "string", "enum": list(baby_medical.EVENT_STATES)}, "minutes_since_feed": {"type": "number"}, "spit_up": {"type": "boolean"}, "source": {"type": "string", "enum": list(baby_medical.EVENT_SOURCES)}, "note": {"type": "string"}}),
    },
    {
        "name": "log_baby_vital_reading",
        "description": "Log one oxygen or heart-rate reading from a monitor: value, metric oxygen (%, default) / heart_rate (bpm) / breathing_rate, unit (default for the metric), source owlet/hospital_monitor/other, note, at. Oxygen under 90 is marked 'ask her doctor'. Shows on her timeline.",
        "input_schema": _obj({"value": {"type": "number"}, "metric": {"type": "string", "enum": list(baby_medical.READING_METRICS)}, "unit": {"type": "string"}, "source": {"type": "string", "enum": list(baby_medical.READING_SOURCES)}, "note": {"type": "string"}, "at": _AT}, ["value"]),
    },
    {
        "name": "log_baby_hospital_stay",
        "description": "Log a hospital stay step: stay_type er_visit/admission/transfer/discharge, place, unit (unit/room), reason, tests (list of words), test_ids (ids of lab records already filed), doctors (names, list), said (what they said), discharge_instructions, follow_ups (list), linked_ids (ids of other records, e.g. the ER appointment or breathing events), note, at. Needs a place or a reason. Fix with edit_baby_health_record, remove with hide_baby_health_record.",
        "input_schema": _obj({"stay_type": {"type": "string", "enum": list(baby_medical.STAY_TYPES)}, "place": {"type": "string"}, "unit": {"type": "string"}, "reason": {"type": "string"}, "tests": {"type": "array", "items": {"type": "string"}}, "test_ids": {"type": "array", "items": {"type": "string"}}, "doctors": {"type": "array", "items": {"type": "string"}}, "said": {"type": "string"}, "discharge_instructions": {"type": "string"}, "follow_ups": {"type": "array", "items": {"type": "string"}}, "linked_ids": {"type": "array", "items": {"type": "string"}}, "note": {"type": "string"}, "at": _AT}),
    },
    {
        "name": "set_baby_birth_record",
        "description": "Make or change THE birth record (one per baby; only the fields given change). at = birth date/time (first call: if not given, uses the birth date, time and weight already in the baby profile), gestational_weeks, gestational_days, delivery_type, apgar_1, apgar_5, weight_oz or weight_g, length_in or length_cm, head_in or head_cm, hospital, doctor, note. Also fills the baby profile (birth date and time, weight, length, head, APGAR, hospital, delivery type).",
        "input_schema": _obj({"at": _AT, "gestational_weeks": {"type": "number"}, "gestational_days": {"type": "number"}, "delivery_type": {"type": "string", "enum": list(baby_medical.DELIVERY_TYPES)}, "apgar_1": {"type": "number"}, "apgar_5": {"type": "number"}, "weight_oz": {"type": "number"}, "weight_g": {"type": "number"}, "length_in": {"type": "number"}, "length_cm": {"type": "number"}, "head_in": {"type": "number"}, "head_cm": {"type": "number"}, "hospital": {"type": "string"}, "doctor": {"type": "string"}, "note": {"type": "string"}}),
    },
    {
        "name": "get_baby_birth_record",
        "description": "The birth record, or the prefill (the baby profile's own birth date, time and weight, if set) when none is saved yet.",
        "input_schema": _NONE,
    },
    {
        "name": "log_baby_procedure",
        "description": "Log something given or done at or near birth: name = vitamin_k, eye_ointment, hepb_birth (the Hepatitis B birth dose; it is linked to the vaccine schedule's hepb-1, not counted twice), oxygen, phototherapy_start, phototherapy_stop, nicu_in, nicu_out, or other (give label). Optional dose, note, at (past time ok).",
        "input_schema": _obj({"name": {"type": "string", "enum": list(baby_medical.PROCEDURES)}, "label": {"type": "string"}, "dose": {"type": "string"}, "note": {"type": "string"}, "at": _AT}, ["name"]),
    },
    {
        "name": "log_baby_body_event",
        "description": "Log a body first or paperwork step: kind = first_pee, first_meconium, cord_fell_off, discharge (left the hospital), birth_cert_filed, ssn_filed (admin note only) or other (give label). NEVER put a Social Security number in any field: such a number is refused.",
        "input_schema": _obj({"kind": {"type": "string", "enum": list(baby_medical.BODY_EVENTS)}, "label": {"type": "string"}, "note": {"type": "string"}, "at": _AT}, ["kind"]),
    },
    {
        "name": "log_baby_allergy",
        "description": "Log an allergy or reaction: what (food, medicine, soap...), reaction in plain words, severity mild/moderate/severe/unknown, note, at (the date it happened).",
        "input_schema": _obj({"what": {"type": "string"}, "reaction": {"type": "string"}, "severity": {"type": "string", "enum": list(baby_medical.SEVERITIES)}, "note": {"type": "string"}, "at": _AT}, ["what"]),
    },
    {
        "name": "get_baby_timeline",
        "description": "Her whole medical history on ONE timeline, newest first from birth: temperatures, growth, jaundice, medicines, symptoms, visits, vaccines, firsts, labs, screens, the birth record, things given at birth, body events, allergies and documents. Feeds, diapers and sleep are left out unless daily=true. kinds narrows it (e.g. ['lab','screen']); before = ISO time for the next page. Rows carry ids for edit_baby_health_record / hide_baby_health_record. Later it also shows daily summaries from continuous metrics (heart rate, oxygen, breathing, temperature, activity).",
        "input_schema": _obj({"kinds": {"type": "array", "items": {"type": "string"}}, "daily": {"type": "boolean"}, "include_hidden": {"type": "boolean"}, "limit": {"type": "integer", "minimum": 1, "maximum": 200}, "before": {"type": "string"}}),
    },
    {
        "name": "get_sleep",
        "description": "Sleep for one person: per day night/day totals, naps, longest stretch, wakes, wake windows (baby, by age), 7/14-day averages, and which monitor or person logged each sleep. member = 'baby', a name, or blank for you. A grown-up's sleep is private unless they share it with their spouse. A hand entry always wins over a monitor's reading; hidden ones are listed separately and deleted for good 30 days after hiding.",
        "input_schema": _obj({"member": _MEMBER, "days": {"type": "integer", "minimum": 1, "maximum": 30}}),
    },
    {
        "name": "get_member_timeline",
        "description": "ONE person's health history on one timeline, newest first. member = a family member's name ('baby', 'Anthony', 'Jaylin'; blank = you). A grown-up's record is private to that grown-up: asking for the other parent's returns an error unless they switched 'share with spouse' on. kinds narrows it (vitals, lab, condition, surgery, medicine, allergy, vaccine, appointment, family_history, postpartum, document); before = ISO time for the next page.",
        "input_schema": _obj({"member": _MEMBER, "kinds": {"type": "array", "items": {"type": "string"}}, "include_hidden": {"type": "boolean"}, "limit": {"type": "integer", "minimum": 1, "maximum": 200}, "before": {"type": "string"}}),
    },
    {
        "name": "log_metric",
        "description": "Log one body-record number (self-reported) for a grown-up: weight, A1C, resting heart rate, a lab value... metric = a catalog key (see get_metrics / add_catalog_entry; about 135 preloaded from the Blueprint list). value = a number. A range printed on the result (range_low / range_high) wins over the typical one; outside it the record says 'Ask your doctor'. Plain facts only, no diagnosis. at = when it was measured.",
        "input_schema": _obj({"member": _MEMBER, "metric": {"type": "string"}, "value": {"type": "number"}, "at": _AT, "unit": {"type": "string"},
                              "range_low": {"type": "number"}, "range_high": {"type": "number"}, "note": {"type": "string"},
                              "source": {"type": "string", "enum": ["self-reported", "band"]}}, ["metric", "value"]),
    },
    {
        "name": "get_metrics",
        "description": "The body record: latest value per metric grouped (Body, Heart & fitness, Blood sugar...), a trend list per metric and an 'ask your doctor' flag when outside the range. Optional metric or group filter. With catalog=true, returns the catalog (all keys) instead.",
        "input_schema": _obj({"member": _MEMBER, "metric": {"type": "string"}, "group": {"type": "string", "enum": body_catalog.GROUPS},
                              "limit": {"type": "integer", "description": "trend points per metric (default 60)"}, "catalog": {"type": "boolean"}}),
    },
    {
        "name": "add_catalog_entry",
        "description": "Add one more thing to track to the body-record catalog (label, group, unit, optional typical low / high). Returns its key for log_metric.",
        "input_schema": _obj({"member": _MEMBER, "label": {"type": "string"}, "key": {"type": "string"}, "group": {"type": "string", "enum": body_catalog.GROUPS},
                              "unit": {"type": "string"}, "low": {"type": "number"}, "high": {"type": "number"}}, ["label"]),
    },
    {
        "name": "log_workout",
        "description": "Log a workout: name + sets [{exercise, reps, weight, secs, rpe}] (jump rope = secs per set). finish=true (default) ticks the 'Workout' chain item for that day (on your own record). at = when.",
        "input_schema": _obj({"member": _MEMBER, "name": {"type": "string"}, "at": _AT, "finish": {"type": "boolean"}, "note": {"type": "string"},
                              "sets": {"type": "array", "items": _obj({"exercise": {"type": "string"}, "reps": {"type": "number"}, "weight": {"type": "number"},
                                                                        "secs": {"type": "number"}, "rpe": {"type": "number", "description": "1-10"}}, ["exercise"])}}, ["sets"]),
    },
    {
        "name": "get_workouts",
        "description": "Past workouts with their sets (newest first) and the exercises used.",
        "input_schema": _obj({"member": _MEMBER, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}),
    },
    {
        "name": "get_program",
        "description": "The training program (Day A push+pull, Day B legs+core, Weekend health+skills with jump rope) and which day is today (or day=YYYY-MM-DD).",
        "input_schema": _obj({"member": _MEMBER, "day": _DATE}),
    },
    {
        "name": "log_member_health",
        "description": "Add a record to a grown-up's own health history (only the person themselves can; the other parent cannot write it). kind: vitals (sys, dia, pulse, where=visit|home cuff; one-off readings only, never continuous wearable data), lab (test: a1c, lipid_panel, cbc, cmp, tsh, vitamin_d, iron, psa or any name; value; unit; range AS PRINTED; a result outside it is marked 'ask your doctor'), condition (name in the doctor's words, status active|resolved, ended_on), surgery (name, where), medicine (name, dose, why, stopped_on), allergy (what, reaction, severity), vaccine (vaccine picker), appointment (title, provider, said), family_history (relative picker + condition), postpartum (postpartum_kind picker; mood_screen takes score as a plain number and the clinic's own wording; NO diagnosis text). at = when it happened (a past time is fine). Blood type is not a record: use set_member_blood_type. Plain facts only.",
        "input_schema": _obj({
            "member": _MEMBER,
            "kind": {"type": "string", "enum": list(member_health.ADD_FUNCS)},
            "at": _AT,
            "sys": {"type": "number"}, "dia": {"type": "number"}, "pulse": {"type": "number"},
            "where": {"type": "string", "description": "vitals: visit or home cuff. lab/surgery: the place"},
            "test": {"type": "string", "description": "lab test: " + ", ".join(member_health.ADULT_LABS)},
            "value": {"type": "string"}, "unit": {"type": "string"}, "range": {"type": "string"}, "flagged": {"type": "boolean"},
            "name": {"type": "string"}, "status": {"type": "string", "enum": list(member_health.CONDITION_STATUS)}, "ended_on": {"type": "string"},
            "dose": {"type": "string"}, "why": {"type": "string"}, "stopped_on": {"type": "string"},
            "what": {"type": "string"}, "reaction": {"type": "string"}, "severity": {"type": "string", "enum": list(baby_medical.SEVERITIES)},
            "vaccine": {"type": "string", "enum": list(member_health.ADULT_VACCINES)},
            "title": {"type": "string"}, "provider": {"type": "string"}, "said": {"type": "string"},
            "relative": {"type": "string", "enum": list(member_health.RELATIVES)}, "condition": {"type": "string"},
            "postpartum_kind": {"type": "string", "enum": list(member_health.POSTPARTUM_KINDS)},
            "score": {"type": "number", "description": "mood screening score, a plain number"}, "wording": {"type": "string", "description": "the clinic's own words for the result"},
            "baby_entry_id": {"type": "string", "description": "postpartum feeding: link to a feed in the baby's log"},
            "note": {"type": "string"},
        }, ["kind"]),
    },
    {
        "name": "edit_member_health_record",
        "description": "Fix a record in a person's own history by id (same checks as adding; a value outside a picker's set is refused). member = whose record.",
        "input_schema": _obj({"member": _MEMBER, "id": {"type": "string"}, "at": {"type": "string"}, "note": {"type": "string"}, "value": {"type": "string"}, "unit": {"type": "string"}, "range": {"type": "string"}, "sys": {"type": "number"}, "dia": {"type": "number"}, "pulse": {"type": "number"}, "name": {"type": "string"}, "status": {"type": "string", "enum": list(member_health.CONDITION_STATUS)}, "dose": {"type": "string"}, "why": {"type": "string"}, "stopped_on": {"type": "string"}, "ended_on": {"type": "string"}, "relative": {"type": "string", "enum": list(member_health.RELATIVES)}, "condition": {"type": "string"}, "vaccine": {"type": "string", "enum": list(member_health.ADULT_VACCINES)}, "score": {"type": "number"}, "wording": {"type": "string"}, "title": {"type": "string"}, "provider": {"type": "string"}, "said": {"type": "string"}, "severity": {"type": "string", "enum": list(baby_medical.SEVERITIES)}}, ["id"]),
    },
    {
        "name": "hide_member_health_record",
        "description": "Hide a wrong record in a person's own history by id (hidden for 30 days, then deleted for good); restore=true brings it back.",
        "input_schema": _obj({"member": _MEMBER, "id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "get_member_blood_type",
        "description": "A person's blood type from their profile (Contacts), the one copy. Blank = not set.",
        "input_schema": _obj({"member": _MEMBER}),
    },
    {
        "name": "set_member_blood_type",
        "description": "Set a person's blood type on their profile (Contacts). Only one of the picker values is accepted.",
        "input_schema": _obj({"member": _MEMBER, "blood_type": {"type": "string", "enum": list(baby_medical.BLOOD_TYPES)}}, ["blood_type"]),
    },
    {
        "name": "log_member_dose",
        "description": "Log one dose a grown-up TOOK (medicine name, amount, when; default now) on their health timeline. member = whose (e.g. Jaylin). Works for your own record, or for your spouse's (parents share health history by default). Shows who added it.",
        "input_schema": _obj({"member": _MEMBER, "name": {"type": "string", "description": "the medicine"}, "dose": {"type": "string", "description": "amount, e.g. 200 mg"}, "at": _AT, "note": {"type": "string"}}, ["name"]),
    },
    {
        "name": "add_member_medicine_plan",
        "description": "Make a dose plan for a grown-up's medicine, with a push reminder to THAT person when a dose is due. Give either set times (times=['08:00','20:00'], their local clock) or every_hours (next dose is due that many hours after the last logged dose). Optional start_on / end_on dates.",
        "input_schema": _obj({"member": _MEMBER, "name": {"type": "string"}, "amount": {"type": "string"}, "times": {"type": "array", "items": {"type": "string"}}, "every_hours": {"type": "number"}, "start_on": _DATE, "end_on": _DATE, "note": {"type": "string"}}, ["name"]),
    },
    {
        "name": "get_member_medicines",
        "description": "A grown-up's medicine view: their dose plans, when the next dose is due (upcoming, due or overdue), and the doses taken lately. member = whose.",
        "input_schema": _obj({"member": _MEMBER}),
    },
    {
        "name": "hide_member_medicine_plan",
        "description": "Hide a grown-up's dose plan by id (restore=true brings it back). Nothing is deleted.",
        "input_schema": _obj({"member": _MEMBER, "id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "add_baby_milestone",
        "description": "Record a milestone or first (first smile, rolled over) with its date and a note. Photos are added on the screen.",
        "input_schema": _obj({"title": {"type": "string"}, "on": _DATE, "note": {"type": "string"}}, ["title"]),
    },
]
_EVENT_KEYS = {"at", "duration_s", "repeats", "gap_s", "lowest_spo2", "heart_rate", "color", "tone", "responsive", "breathing", "actions",
               "recovery_s", "state_after", "minutes_since_feed", "spit_up", "source", "note"}
_STAY_KEYS = {"stay_type", "place", "unit", "reason", "tests", "test_ids", "doctors", "said", "discharge_instructions",
              "follow_ups", "linked_ids", "note", "at"}
READ_TOOLS = [
    "get_metrics",
    "get_workouts",
    "get_program",
    "get_member_medicines",
    "get_baby_medicine_plan",
    "get_sleep",
    "get_member_timeline",
    "get_member_blood_type",
    "get_baby_timeline",
    "get_baby_birth_record",
    "get_baby_health",
    "get_baby_growth",
    "get_baby_health_log",
    "get_baby_vaccines",
    "get_baby_today",
    "get_baby_log",
    "get_baby_profile",
    "baby_summary",
    "list_baby_entries",
    "get_today",
    "list_chain",
    "get_focus",
    "list_areas",
    "list_two_minute",
    "get_today_settings",
]


def _log_member(user: dict, i: dict):
    kind = i.get("kind")
    fn = member_health.ADD_FUNCS.get(kind)
    if fn is None:
        raise ValueError("kind must be one of " + ", ".join(member_health.ADD_FUNCS))
    import inspect
    args = {k: v for k, v in i.items() if k not in ("kind", "member") and v is not None}
    if kind == "postpartum" and "postpartum_kind" in args:
        args["kind"] = args.pop("postpartum_kind")
    bad = sorted(set(args) - set(inspect.signature(fn).parameters))
    if bad:
        raise ValueError("Not allowed for this kind: " + ", ".join(bad))
    return fn(user, i.get("member"), **args)


def execute(name: str, inputs: dict, user: dict):
    u = user["name"]
    i = inputs or {}
    handlers = {
        "get_today": lambda: service.get_today(u),
        "list_chain": lambda: service.list_chain(u),
        "check_off_chain": lambda: service.check_off(u, i.get("item"), i.get("date")),
        "uncheck_chain": lambda: service.uncheck(u, i.get("item"), i.get("date")),
        "get_focus": lambda: service.get_focus(u),
        "set_focus": lambda: service.set_focus(u, i.get("title"), i.get("note") or ""),
        "complete_focus": lambda: service.complete_focus(u),
        "list_areas": lambda: service.list_areas(u),
        "touch_area": lambda: service.touch_area(u, i.get("area"), i.get("note") or "", i.get("date")),
        "list_two_minute": lambda: {"items": service.list_two_min(u)},
        "add_two_minute": lambda: {"items": service.add_two_min(u, i.get("text"))},
        "remove_two_minute": lambda: {"items": service.remove_two_min(u, i.get("id"))},
        "add_baby_entry": lambda: baby.add_entry(
            user, i.get("kind"), at=i.get("at"), side=i.get("side"), minutes=i.get("minutes"),
            oz=i.get("oz"), diaper=i.get("diaper"), end_at=i.get("end_at"), note=i.get("note") or "",
            milk=i.get("milk"), outcome=i.get("outcome"), sides=i.get("sides"), left_oz=i.get("left_oz"),
            ml=i.get("ml"), left_ml=i.get("left_ml"),
        ),
        "stop_baby_sleep": lambda: baby.sleep_toggle(user),
        "list_baby_entries": lambda: baby.list_entries(
            u, i.get("date"), i.get("limit") or 50, bool(i.get("include_hidden"))
        ),
        "baby_summary": lambda: baby.summary(u),
        "hide_baby_entry": lambda: baby.set_hidden(user, i.get("id"), not i.get("restore")),
        "log_feed": lambda: baby.add_entry(user, "feed", at=i.get("at"), side=i.get("side"), minutes=i.get("minutes"), oz=i.get("oz"), milk=i.get("milk"), note=i.get("note") or "", outcome=i.get("outcome"), sides=i.get("sides"), left_oz=i.get("left_oz"), ml=i.get("ml"), left_ml=i.get("left_ml"), tags=i.get("tags")),
        "log_pump": lambda: baby.add_entry(user, "pump", at=i.get("at"), side=i.get("side") or "both", oz=i.get("oz"), ml=i.get("ml"), minutes=i.get("minutes")),
        "log_diaper": lambda: baby.add_entry(user, "diaper", at=i.get("at"), diaper=i.get("diaper"), note=i.get("note") or ""),
        "log_sleep": lambda: baby.add_entry(user, "sleep", at=i["at"], end_at=i.get("end_at")) if i.get("at") else baby.sleep_toggle(user),
        "log_tummy_time": lambda: baby.add_entry(user, "tummy", at=i.get("at"), minutes=i.get("minutes")),
        "get_baby_today": lambda: baby.summary(u),
        "get_baby_log": lambda: baby.list_entries(u, i.get("date"), i.get("limit") or 50, bool(i.get("include_hidden"))),
        "edit_baby_entry": lambda: baby.edit_entry(user, i.get("id"), **{k: v for k, v in i.items() if k != "id"}),
        "get_baby_profile": lambda: baby_profile.get(),
        "update_baby_profile": lambda: baby_profile.update(user, i),
        "set_feed_side_mode": lambda: baby_profile.update(user, {"feed_side_mode": i.get("mode")}),
        "create_birth_record": lambda: baby_profile.create_birth_record(user, i),
        "log_temperature": lambda: baby_health.log_temp(user, i.get("value"), i.get("unit") or "F", at=i.get("at"), note=i.get("note") or "", method=i.get("method") or ""),
        "log_baby_weight": lambda: baby_health.log_weight(user, i.get("weight_oz"), i.get("lb"), i.get("oz"), on=i.get("on"), note=i.get("note") or ""),
        "log_baby_measurement": lambda: baby_health.log_measure(user, i.get("weight_oz"), i.get("length_in"), i.get("head_in"), on=i.get("on"), note=i.get("note") or ""),
        "log_jaundice": lambda: baby_health.log_jaundice(user, i.get("note") or "", i.get("bilirubin"), i.get("where") or "", at=i.get("at")),
        "log_medicine": lambda: baby_health.log_medicine(user, i.get("name"), i.get("dose") or "", at=i.get("at"), interval_hours=i.get("interval_hours"), next_due=i.get("next_due"), note=i.get("note") or ""),
        "add_baby_medicine_plan": lambda: baby_meds.add_plan(user, i.get("name"), i.get("doses") or [], i.get("hour", 9), i.get("minute", 0), i.get("note") or ""),
        "get_baby_medicine_plan": lambda: baby_meds.view(user["name"]),
        "hide_baby_medicine_plan": lambda: baby_meds.set_hidden(user, i.get("id"), not i.get("restore")),
        "log_vitamin_d": lambda: baby_health.log_vitamin_d(user, i.get("dose") or "as directed", at=i.get("at")),
        "log_symptom": lambda: baby_health.log_symptom(user, i.get("symptom"), i.get("note") or "", at=i.get("at")),
        "get_baby_health": lambda: baby_health.overview(),
        "get_baby_growth": lambda: baby_health.growth(),
        "add_baby_appointment": lambda: baby_health.add_appointment(user, i.get("at"), i.get("title") or "Pediatrician visit", i.get("provider") or "", i.get("questions"), i.get("said") or ""),
        "edit_baby_health_record": lambda: baby_health.edit_record(user, i.get("id"), **{k: v for k, v in i.items() if k != "id"}),
        "get_baby_health_log": lambda: baby_health.list_records(i.get("type"), bool(i.get("include_hidden")), i.get("limit") or 100),
        "hide_baby_health_record": lambda: baby_health.set_hidden(user, i.get("id"), not i.get("restore")),
        "get_baby_vaccines": lambda: baby_health.vaccine_schedule(),
        "mark_baby_vaccine_done": lambda: baby_health.mark_vaccine(user, i.get("code"), i.get("done_on"), i.get("note") or ""),
        "add_baby_milestone": lambda: baby_health.add_milestone(user, i.get("title"), i.get("on"), i.get("note") or ""),
        "log_baby_lab": lambda: baby_medical.log_lab(user, i.get("test"), i.get("value"), i.get("unit") or "", i.get("range") or "", i.get("where") or "", i.get("note") or "", flagged=i.get("flagged"), at=i.get("at")),
        "log_baby_screen": lambda: baby_medical.log_screen(user, i.get("kind"), i.get("result") or "", i.get("left") or "", i.get("right") or "", i.get("where") or "", i.get("note") or "", i.get("status") or "", at=i.get("at")),
        "set_baby_birth_record": lambda: baby_medical.set_birth(user, {k: v for k, v in i.items() if k != "at"}, at=i.get("at")),
        "get_baby_birth_record": lambda: baby_medical.birth_state(u),
        "log_baby_procedure": lambda: baby_medical.log_procedure(user, i.get("name"), i.get("label") or "", i.get("dose") or "", i.get("note") or "", at=i.get("at")),
        "log_baby_body_event": lambda: baby_medical.log_body_event(user, i.get("kind"), i.get("label") or "", i.get("note") or "", at=i.get("at")),
        "log_baby_breathing_event": lambda: baby_medical.log_breathing_event(user, **{k: v for k, v in i.items() if k in _EVENT_KEYS}),
        "log_baby_vital_reading": lambda: baby_medical.log_vital_reading(user, i.get("value"), i.get("metric") or "oxygen", i.get("unit") or "", i.get("source") or "owlet", i.get("note") or "", at=i.get("at")),
        "log_baby_hospital_stay": lambda: baby_medical.log_hospital_stay(user, **{k: v for k, v in i.items() if k in _STAY_KEYS}),
        "log_baby_allergy": lambda: baby_medical.log_allergy(user, i.get("what"), i.get("reaction") or "", i.get("severity") or "unknown", i.get("note") or "", at=i.get("at")),
        "get_baby_timeline": lambda: baby_medical.timeline(u, i.get("kinds"), bool(i.get("daily")), bool(i.get("include_hidden")), max(1, min(int(i.get("limit") or 200), 200)), i.get("before")),
        "get_sleep": lambda: sleep_log.view(user, member_health.resolve(user, i.get("member")), max(1, min(int(i.get("days") or 7), 30))),
        "get_member_timeline": lambda: member_health.timeline(user, i.get("member"), i.get("kinds"), bool(i.get("include_hidden")), max(1, min(int(i.get("limit") or 200), 200)), i.get("before")),
        "log_metric": lambda: body_record.log_metric(user, i.get("member"), i.get("metric") or "", i.get("value"), i.get("at"), i.get("note") or "", i.get("unit") or "", i.get("range_low"), i.get("range_high"), i.get("source") or "self-reported"),
        "get_metrics": lambda: body_record.catalog(user, i.get("member")) if i.get("catalog") else body_record.get_metrics(user, i.get("member"), i.get("metric"), i.get("group"), i.get("limit") or 60),
        "add_catalog_entry": lambda: body_record.add_catalog_entry(user, i.get("member"), i.get("key") or "", i.get("label") or "", i.get("group") or "Body", i.get("unit") or "", i.get("low"), i.get("high")),
        "log_workout": lambda: body_record.log_workout(user, i.get("member"), i.get("name") or "", i.get("sets"), i.get("at"), i.get("finish") is not False, i.get("note") or ""),
        "get_workouts": lambda: body_record.get_workouts(user, i.get("member"), i.get("limit") or 30, bool(i.get("include_hidden"))),
        "get_program": lambda: body_record.get_program(user, i.get("member"), i.get("day")),
        "log_member_health": lambda: _log_member(user, i),
        "edit_member_health_record": lambda: member_health.edit_record(user, i.get("id"), i.get("member"), **{k: v for k, v in i.items() if k not in ("id", "member")}),
        "hide_member_health_record": lambda: member_health.set_hidden(user, i.get("id"), i.get("member"), not i.get("restore")),
        "get_member_blood_type": lambda: member_health.get_blood_type(user, i.get("member")),
        "set_member_blood_type": lambda: member_health.set_blood_type(user, i.get("member"), i.get("blood_type") or ""),
        "log_member_dose": lambda: member_health.log_dose(user, i.get("member"), i.get("name") or "", i.get("dose") or "", i.get("note") or "", i.get("at")),
        "add_member_medicine_plan": lambda: member_meds.add_plan(user, i.get("member"), i.get("name") or "", i.get("amount") or "", i.get("times"), i.get("every_hours"), i.get("start_on") or "", i.get("end_on") or "", i.get("note") or ""),
        "get_member_medicines": lambda: member_meds.view(user, i.get("member")),
        "hide_member_medicine_plan": lambda: member_meds.set_plan_hidden(user, i.get("member"), i.get("id"), not i.get("restore")),
        "get_today_settings": lambda: service.get_settings(u),
        "set_today_settings": lambda: service.set_settings(
            u,
            baby_due=i.get("baby_due"),
            clear_baby_due=bool(i.get("clear_baby_due")),
            chain_items=i.get("chain_items"),
            areas=i.get("areas"),
        ),
    }
    handler = handlers.get(name)
    if handler is None:
        return None
    try:
        return handler()
    except (ValueError, TypeError) as exc:
        return {"error": str(exc)}
