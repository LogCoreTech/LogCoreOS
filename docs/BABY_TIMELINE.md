# Baby medical timeline (0.13.6)

One list, newest first from birth: `baby_medical.timeline()` (`GET /daily/baby/timeline`, MCP `get_baby_timeline`). Code: `app/backend/module_packages/daily/backend/baby_medical.py`; page: `BabyTimeline.jsx`; print page: `BabyExport.jsx` (print-CSS; there is no PDF library, so "Save as PDF" is the phone's print dialog).

## Row shape
`{id, kind, source, ts, title, value, detail, flag, by, hidden, editable, attachments?, ask_doctor?}`. `source` = `health` (the `baby_health_v1` store; edit with `PATCH /baby/health/records/{id}`, hide with `.../hide`), `log` (feeds/diapers/sleep from `baby_log_v1`; hide with the baby-entry routes) or `summary`.

## What is in it
Health types: temp, measure, jaundice, medicine, symptom, appointment, vaccine, milestone, lab, screen, birth, procedure, body_event, allergy, document. Daily-log kinds (feed, diaper, sleep, pump, tummy, note) only when `daily=true` or named in `kinds`. A Hep B birth dose is a `procedure` row linked to vaccine `hepb-1`: the vaccine record is folded in, so it shows and counts once. A document attached to a record is a paperclip on that row; a standalone one is its own row. Hidden rows are kept and only shown with `include_hidden`.

## Plain facts rule
A lab shows only the range the lab printed. A row is flagged when the number is outside that range, when a screen says refer / fail / repeat / retest, or when a temperature is 100.4 F+ under 3 months; the row then says "ask her doctor" (the fever row keeps the AAP call-now rule). No generic reference ranges live in the code. Any future "is this normal" text must cite a page in `ALTAIR/library/knowledge/baby-care/`.

## Never stored
Anything that looks like a Social Security number (`baby_medical.no_ssn`, applied to every free-text field of the new types and to edits). The "SSN card requested" body event is an admin note only.

## How continuous metrics join later (not built)
Heart rate, oxygen, breathing, temperature and activity are continuous metrics (health-ingest, branch 18d285b) and do NOT become one row per reading. Each day they produce ONE summary row. The ingest side calls `baby_medical.register_summary_source(fn)` once at start-up; `fn()` returns rows with `kind: "daily_summary"`, `source: "summary"`, `ts` = end of that day (UTC ISO), `title: "Daily summary"`, `value` = a short line like "HR 118-152, SpO2 96-99", `detail` = anything else, `editable: false`, `id: "ds-YYYY-MM-DD"`. The timeline then merges them in order, the filter `kinds=daily_summary` shows only them, and `kinds` in the response lists `daily_summary` once a source is registered. Charts and raw readings live on their own screen; the timeline row links there. `SUMMARY_SOURCES` is empty today and `test_timeline_daily_summary_hook_is_empty_and_ready` pins the contract.

## Demo data (for screenshots)
`app/backend/module_packages/daily/tests/baby_demo_seed.py` has `seed(user)`: ~16 mixed rows (birth record, vitamin K, eye ointment, Hep B, glucose 88 mg/dL at 9:30 PM, a flagged glucose with a printed range, bilirubin, first pee and meconium, hearing, heart screen, blood spot sent, an allergy, a temperature, a weight, a feed, a diaper, a paper). It is for a throwaway test brain only: never call it on the family's real data. `test_demo_seed_makes_a_mixed_timeline` runs it.

## Everyone's history (0.13.7)
`member_health.py` makes the same idea per member. The baby's store is untouched; a grown-up's records are `member_health_v1` in their own store, private by default, with a per-person `share_with_spouse` switch (read-only for the other parent; default = `DEFAULT_SHARE_WITH_SPOUSE`). Blood type is the person's Contacts field, not a record. Fixed choices go through `baby_medical.pick()` on add AND edit. Tests: `daily/tests/test_member_health.py`.
