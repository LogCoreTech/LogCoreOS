# Changelog

All notable changes to LogCore OS are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## Unreleased

## 0.13.33 (2027-01-01, three animations)

- Ticking something off now fills the circle or box and draws the check (Today, Tasks, Calendar, Family, the chain). The row stays about half a second, and a second tap in that time takes the tick back; it is saved at the first tap.
- Counters roll to their new number when they change while you watch: wet, dirty and feeds on the baby card, chain streaks, tasks done this week, the "done today" dashboard block. Only the digits that changed move, never on first load.
- AI Chat shows a card that says "Working" with a softly pulsing edge, in place of "Thinking…".
- With "reduce motion" on, all three are still: the full check at once, the number swaps, a steady ring.

## 0.13.32 (2027-01-01, polish pass)

- Polish pass: plain icons for streak flame and lock, one accent color on body charts, one-ended ranges written in words, larger small text, more space above the bottom button.

## 0.13.31 (2027-01-01, busy blocks)

- Calendar: a Parent can switch on "Show my filled time as Busy" in the ⋯ menu. The other Parents then see that time as a grey Busy stretch, start and end only, never what it is. Off by default.
- All-day, multi-day and no-end-time private events don't show as Busy.

## 0.13.30 (2027-01-01, body record)

- Profile has a new Body tab: Latest, Catalog, Exercise and Add. Body numbers, lab results and workouts are kept on this box, with a value outside its range marked "ask your doctor". Desktop gets two columns, a 12-month trend and Export CSV (every reading).
- New MCP tools: `log_metric`, `get_metrics`, `add_catalog_entry`, `log_workout`, `get_workouts`, `get_program`. A wrong workout can be hidden and restored, never deleted.

## 0.13.29 (2026-12-31, baby log time after midnight)

- Fixed: a baby log time that is still ahead today, sent as a full date-time with no offset (for example 2026-12-31T23:23 at 12:52 AM), now lands on yesterday instead of in the future. Applies to feeds, diapers, sleep and the other past-tense logs; times with an offset and bare clock times behave as before.

## 0.13.28 (2026-12-31, doctor's wet-diaper number)

- Baby profile has a new optional field, "Wet diapers per day, per her doctor" (`wet_diaper_min_doctor`, a whole number 1 to 20; blank clears it). When set, the newborn card's Wet target uses it and reads "3+ per her doctor" instead of the general chart (6+ from day 6). Set or clear it with `update_baby_profile` (null or blank clears); `get_baby_profile` shows it. Babies without a number keep the general chart.

## 0.13.27 (2026-12-30, baby health records)

- Baby health log: three new record types, each with an MCP tool (`log_baby_breathing_event`, `log_baby_vital_reading`, `log_baby_hospital_stay`; fix with `edit_baby_health_record`, remove with `hide_baby_health_record`), an add screen on the History timeline and rows on it. Breathing / color event (BRUE or apnea spell: oxygen, duration, repeats, color, tone, breathing, what was done, minutes since last feed filled from the feed log); oxygen / heart-rate reading (with an oxygen line chart); hospital stay (ER visit / admission / transfer / discharge, linked to existing lab, visit and event records). Oxygen under 90, pale / blue / gray, limp or not responding shows the plain line "Ask her doctor." Plain facts only.

## 0.13.26 (2026-12-30, breast or bottle)

- Feed logger: Breast / Bottle only; no Left/Right, no next-side ring or text, no "Feeding from" setting; old L/R feeds show as Breast; MCP log_feed takes side breast (L/R still accepted).

## 0.13.25 (2026-12-30, next feed)

- Next feed = last feed + a set gap (day 3 h, night 4.5 h, per-baby settings, editable night window); average gap shown as info only; overdue shown.

## 0.13.24 (2026-12-29, AI through Altair)

### Added
- "Use Altair (Claude plan)" AI provider: Altair URL + key in Admin AI settings; chat, suggestions and welcome-back go through Altair, and the previous provider answers if Altair is slow, down or refuses (which one answered is logged).

## 0.13.23 (2026-12-29, simpler family sharing + polish)

### Changed
- Helper health: no consent step; parents share health (sleep and watch data too) by default; a parent grants a helper directly; "Elora" ticks the baby once; plain 403 text for health writes.
- Account page no longer crashes on a missing list; Timezone removed from the Settings subtitle and Account; 4 stale tests fixed.

## 0.13.22 (2026-12-29, feed sheet polish)

### Changed
- "Then a bottle" is a 52 px row with a 32 px box (easier one-handed at 320 and 390 px).
- Tag buttons scroll clear of the floating Save bar.
- "Started at" is hour / minute / AM-PM dropdowns instead of a time input that showed seconds.

## 0.13.21 (2026-12-29, no feed timer + typed feed fields)

### Changed
- No feed timer for anyone (owner's call): one "Log a feed" sheet with side, minutes per side, "Then a bottle", amount, when (chips + exact "Started at" picker; a time later than now saves as last night), outcome, tags and a free note. The running-feed bar and 25-minute nudge are gone; the server's timer routes stay for old data.
- Typed fields beside every quick chip (amount, minutes, start time); a chip fills its field, typing clears the chip. The number box uses the full middle column at 320 px with the unit under it.

### Fixed
- The feed sheet's Save bar now floats above the tab bar instead of behind it, so the note box is never covered.

## 0.13.20 (2026-12-29, baby features from the app study + solid tab bar)

- **Hand-off line on the baby card**: one line for the other parent ("Jaylin fed Left 12 min · 1h 05m ago").
- **Partner push (setting, default off; off / feeds / all)**: when one parent logs, the other parent's phone gets "Jaylin logged: Fed Left 12 min". Never to the person who logged, never to a Guest.
- **Running-feed bar and forgotten-timer nudge**: a running feed shows a bar on other pages; a timer still running after 25 min gets one push with "Stop now". (The timer itself is being removed in the next release, owner 2026-12-29.)
- **Medicine reminders get Given / Skip buttons** on the push.
- **Sharing & access page** (Settings > Admin): everyone with access, their sections on/off, one "Stop all access" per person, last 7 days of who added what.
- **Night mode**: bigger buttons, no Sleep button; the running-feed bar is hidden on Today (the timer card shows it).
- **Solid bottom tab bar** (light and dark): text no longer shows through it.
- daily module 1.3.6. Tests: `module_packages/daily/tests/test_baby_s986.py`, `tests/test_helper_accounts.py`.

## 0.13.19 (2026-12-28, iPhone scroll fix)

- **Helper (Guest) accounts can scroll again (the likely cause of the 2026-12-28 report).** `HelperHome.jsx` and `InviteAccept.jsx` sat outside the app's one scroller with `min-h-screen` inside the locked body, so a helper's whole app could not scroll on any phone. Both now use their own `h-full overflow-y-auto` wrapper; the regression test bans `min-h-screen` in every .jsx.
- **Pages scroll again on newer iPhones (iOS 26, which reports itself as 18.6+).** Reported 2026-12-28: every page froze on an iPhone 16 Pro Max on iOS 26.5 (taps worked). New `lib/iosShell.js` sets `html.ios-26` at start; under it the body scrolls instead of an inner `<main>` inside a locked page; scroll lock and pull-to-refresh follow the real scroller; heights use dvh. Force on/off for testing: `localStorage.lc_ios26 = '1' / '0'`.
- **Set-a-new-password and error screens scroll** (`h-full overflow-y-auto` instead of `min-h-screen`); the scroll lock clears every `<main>` on the last unlock. Test: `tests/test_frontend_no_unscrollable_screens.py`.

## 0.13.18 (2026-12-28, time zone locked to Chicago)

- **Whole app locked to America/Chicago for every account (owner 2026-12-28).** Every account reads and shows times in Central time; the Account page shows "Central (Chicago), set for the family" read-only; the update-time-zone tool and PATCH change nothing; migration 0012 sets every stored zone to America/Chicago on start.

## 0.13.17 (2026-12-28, time zone fix)

- **New accounts start in the household's time zone, not UTC.** Helper and invited accounts used to default to UTC, so a helper saw the baby's next feed as 12:19 AM when it was 6:19 PM. A new account now copies the oldest admin's time zone, and a signed-in account still on UTC gets the device's zone once. Test: `tests/test_auth_service.py`.

## 0.13.16 (2026-12-28, invite links, helpers in Users & Roles, Health sex filter)

- **Invite links for every new account (owner 2026-12-28).** Add User now makes a link instead of asking you to type a password: pick the account type first (a Guest also gets its sections and Health people there), send the link, and the person sets their own name, email and password. One use, stops after 7 days, cancel it from the user's page; a made link is only shown once (only its hash is stored). Existing accounts and helper links keep working (an older link counts 7 days from when it was made). A "New invite link" is only offered for a helper or an account that has not signed in yet. Tests: `tests/test_invites.py`.
- **Helpers moved into Users & Roles.** The separate Helpers page is gone. Picking Guest in Add User opens the helper setup in the same form; a helper's sections, Health people, switch off/on and invite link are on that person's own user page.
- **Health hides items that don't fit the person (screen only).** Postpartum (add button and filter chip) shows only for a woman; the PSA lab choice only for a man, from the sex in their Contacts record. Blank or unknown shows everything, and saved records are never hidden. Tests: `module_packages/daily/tests/test_member_sex_filter.py`.

## 0.13.15 (2026-12-28, helper tabs)

- **Helper tabs (owner 2026-12-28: "make sure to consider how she will navigate on her view between the options. Make them show as separate tabs").** A helper with two or more sections switched on gets a bottom tab bar (Baby care, Health; a later Housework/Food is one more tab), same look as the main phone tabs. Only switched-on sections show; with one section there is no bar, just that screen. The open tab lives in the page address (#health), so the phone's Back button steps between tabs and a reload stays put. Health keeps its person chooser inside the tab (only the people a parent picked). No link leaves the tabs. Test: `tests/test_helper_health.py::test_tabs_follow_switched_on_sections`.

## 0.13.14 (2026-12-28, helper Health section)

- **Helper Health section (owner 2026-12-28: "add medical tracking and stuff as part of the options and picker for one or multiple household members").** New toggle next to Elora's care in Settings > Admin > Helpers. When on, the parent ticks one or more people (Elora, each grown-up, any child account); the helper sees a person chooser and the same health screens (history, health, growth, visits; medicines and doses for grown-ups), read and add only (no edit, hide, sleep, documents or settings). Enforced on the server by the Guest gate (`helper_sections.allowed`, path-based per person) and again inside `member_health` / `baby._can_write`: Health off, or a person not picked = 403 on every health route. A grown-up's record also needs that grown-up's own switch ("Let a helper see and add to my health", `PUT /daily/member/helper-health`, default off, only the grown-up can flip it); the parent's picker shows "Waits for <name> to allow". Records a helper adds show "Added by <name>". Parent API: `PUT /auth/admin/helpers/{id}/health-members`; `GET /auth/admin/helpers` also returns `members`. daily module 1.3.4. Tests: `tests/test_helper_health.py`.

## 0.13.13 (2026-12-28, invite link fix)

- **Helper invite link opens its form (owner 2026-12-28).** A signed-out helper opening `/invite/<token>` was sent to the sign-in page before the form showed: the app's own `/auth/me` check on load got a 401 and `lib/api.js` bounced every 401 to `/login`. `/invite/` pages are now exempt from that bounce, and after "Save and continue" the helper is signed in straight away and lands on her own screen (Login only as the fallback).

## 0.13.12 (2026-12-27, helper accounts)

- **Helper accounts.** The Guest role is now deny-by-default: a Guest sees nothing until a parent switches sections on (Settings > Admin > Helpers). First section built: Elora's care (feeds, diapers, sleep, feed timer). Jaylin's doses, Housework and Food are listed as "coming soon". Invite link per helper (one use, only a hash is stored), helper sets own email + password, parent can switch the account off (login refused, entries kept). Enforced on the server for every /api route (`services/helper_sections.py`, `HelperGateMiddleware` in `main.py`). Migration `m040_helper_sections` puts every existing Guest on all-sections-off and records how many it found. On the helper screen the family settings (oz/ml, Feeding from) and the "hide mine" duplicate offer are hidden, since the server refuses them for a helper.

## 0.13.11 (2026-12-27, ring v2 + grown-up medicines)

- **Baby feed ring (owner 2026-12-27).** The feed timer rings the side that is next (bolder ring plus a NEXT tag). New family setting "Feeding from: Both / Left only / Right only" (profile field `feed_side_mode`, shown as `next_side` / `feed_side_mode` in the summary, MCP `set_feed_side_mode`). With one side only, that side is always next.

- **Grown-up medicines (owner 2026-12-27).** A grown-up's History page gets a medicine view: dose plans (set times like 08:00 and 20:00, or every N hours after the last dose) with "next due" and a push reminder to that person only, a one-tap "Took it now", and a new "Dose taken" record on the timeline. New record type `dose`, new module file `member_meds.py`, routes `/daily/member/{m}/medicines[/plans]`, MCP tools `log_member_dose`, `add_member_medicine_plan`, `get_member_medicines`, `hide_member_medicine_plan`.
- **Spouse can add and fix health records.** New per-person switch "Let my spouse (and Altair on his key) add and fix my health history", ON by default, the owner can turn it off any time (`PUT /daily/member/spouse-write`, tool `set_health_spouse_write`). While on, the other grown-up and his key can read, add, edit and hide HEALTH records only; every record shows "Added by" and edits show "Edited by". Journal, notes and the brain files are never reachable through it. Switch off = the old fully private record.

## 0.13.10 (release, branches hidden-purge-30d + medicine plans)

- **Baby medicine dose plans (owner, 2026-12-26: vitamin K / Natal K schedule).** A plan is a name plus dated doses (`baby_meds.py`, own key `baby_med_plans_v1`). A job every 15 minutes pushes each due dose once to every non-guest parent from the plan hour (default 9:00) until 9 PM. Logging the medicine (`log_medicine`, same name, within 3 days) ticks the nearest planned dose; hiding that entry frees the dose, restoring ticks it again. The Baby card shows a "next:" line (orange when due, red when missed) and Health > Health has a Medicine schedule box with done / due / missed / later per dose. Routes `/api/v1/daily/baby/medicine-plans` (+ hide, restore), MCP tools `add_baby_medicine_plan`, `get_baby_medicine_plan`, `hide_baby_medicine_plan`. Loader data `daily/data/natal_k_plan.json`. 9 new tests.

## Hidden entries purge (merged from branch hidden-purge-30d)

- **Hidden entries are deleted after 30 days (owner, 2026-12-26: "hidden ones are on purpose... have it delete after 30 days").** Hiding a baby log entry, a baby or personal health record or a sleep row now stamps `hidden_at`; a daily job (02:30) deletes rows hidden over 30 days ago (a purged milestone's photos go too). Restoring clears the clock. Rows hidden before this change start their 30 days the first night the job runs. Every Hide button and the MCP hide tools say so.
- **An unset feed unit now means ml, not oz.** A 7 ml bottle was saved as 6.75 oz because the amount box opened in oz. Families that already picked oz keep it.

## 0.13.9 (loop round 5b, branch loop-r5)

- **Less friction on a night feed (real use, day 1).** A feed timer left running now stops itself on the server after 45 minutes (change it in Baby profile > "Stop a running feed timer by itself after"), even if the app was closed: it is saved with the end at start + the limit, tagged "stopped automatically", and fixing the end time in Recent entries (Ended) also fixes the minutes. Amounts go in 1 ml steps (oz in 0.25) with quick chips (5/10/15/20/30 ml) and a typeable number. Every feed takes a note and one-tap tags (Sleepy, Took poorly, Spit up, Good feed) at stop, in "a feed that already happened" and when editing; MCP `log_feed` and `edit_baby_entry` take `tags`. Night-monitor check: no code makes monitor rows by itself (only a tap on "Make its token"); the repeats were a screenshot script.
- **The baby is a real household member.** She gets an account that has no password and can never sign in (login, 2FA and password reset all refuse it), linked to her existing contact (that contact becomes her own profile; nothing is copied or lost). She shows in Household, Family and every member picker, including `list_household_members` and shared-task `assigned_to`. One-time, backed-up, re-runnable box script: `docker exec logcore-app python -m module_packages.daily.backend.baby_member --backup-dir /data/brain/_backups` (copy `docker/backup.sh` first).
- **Feeding in ml or oz, for the whole family.** The unit is one family setting stored on the baby profile (`feed_unit`), so both phones follow it; the finish sheet's toggle changes it for everyone, oz and ml always offered. Feed finish sheet, left over, pump, today's totals, Recent entries, timeline, export and MCP replies all show the chosen unit. ml uses 5 steps and the number can be typed exactly. An amount typed in ml is stored as that exact ml (plus the same amount in oz for totals); old oz rows are untouched and just convert for display. MCP: `ml` / `left_ml` on log_feed, log_pump, add_baby_entry, edit_baby_entry; `feed_unit` on update_baby_profile.

## 0.13.8 (loop round 5, branch loop-r5)

- **Advanced sleep for Elora, Anthony and Jaylin.** A Sleep tab (baby: under Health; grown-ups: on their own page) with one big Start/Stop, last night and naps, day vs night, longest stretch, wakes, wake windows against her age, 7- and 14-day chart and a 7 PM-7 PM strip per day. New `sleep_log.py`, routes under `/api/v1/daily/sleep/...`, MCP tool `get_sleep`.
- **One sleep source path.** A monitor, mat or watch sends sessions to `/api/v1/daily/sleep/ingest` with its own per-device token (hashed, shown once, revocable); same sleep sent twice is stored once, a longer resend extends it, every payload is kept raw. A day and a night monitor per person are fine. A hand entry always wins (device time under it is not counted, still stored); hiding is undoable, nothing is deleted; each row shows who or what logged it. A grown-up's sleep is private unless their "Share with spouse" switch is on (same rule as the History tab). Merges `health-ingest` (Apple Watch sleep readings show as "Watch" sessions).
- Fix: the baby profile asks birth weight in lb + oz (the server still stores total ounces).

## Unreleased (health-ingest, now merged into loop-r5)

- **Health from an Apple Watch (no cloud).** New `health` module: per-member ingest tokens (hashed, revocable), a token-protected ingest endpoint for heart rate, sleep and steps (resting HR and SpO2 too), dedupe on member+type+start+end, every reading and raw payload kept. The Character Panel's Sleep, Steps and Heart rate rings now come from these readings (habit-streak rings only when there are none). Read-only AI/MCP tool `get_health_summary`. Setup: `docs/HEALTH_APPLE_WATCH.md`.

## [Unreleased]

- **"Added by" on health history.** A parent can now ADD entries to the other parent's health history; each shows "Added by <name>" on the timeline (and "(via Altair)" when Altair's key added it, also for the baby's health records). Reading is unchanged: a grown-up's history stays private unless they switch on Share with spouse; editing and hiding stay with the owner.

## [0.13.7] — 2026-12-25

### Added

- **Health history for every grown-up (build loop round 4).** Anthony, Jaylin and any member get the same kind of timeline the baby has, on their own page (Character Panel > History tab) with Print / export for their doctor. Adult records: blood pressure + pulse (one-off readings, not wearable data), labs (A1C, lipids, CBC, CMP, thyroid, vitamin D, iron, PSA, other), conditions, surgeries, medicines (start/stop, why), allergies, adult vaccines, visits, family history, papers, and postpartum items (6-week checkup, BP checks, mood screening score as a plain number with the clinic's own words, bleeding and stitches notes, feeding/pump notes that can link to the baby's feed log). No diagnosis text anywhere; the postpartum screen shows only "If something feels wrong, call her doctor." until a sourced warning-signs page exists in the library.
- **Where it lives.** The baby's records stay exactly where they were (`baby_health_v1`, both parents read and write). A grown-up's records are one list in their own store (`member_health_v1`). No migration, nothing moved or rewritten.
- **Privacy as a setting.** A grown-up's record is private to them by default; each person has a "Share with spouse" switch that lets the other parent READ it (never write it). Only the owner flips their own switch. No admin override. Refused the same way on the screen, the API (403) and the MCP tools. The default is one value, `member_health.DEFAULT_SHARE_WITH_SPOUSE`.
- **Blood type** for a grown-up is the profile's own field in Contacts (one copy), picked on the History tab.
- API: `/daily/member`, `/daily/member/share`, `/daily/member/{name|me|baby}/timeline|export|blood-type|health/{kind}|records/{id}|documents`. MCP: `get_member_timeline`, `log_member_health`, `edit_member_health_record`, `hide_member_health_record`, `get_member_blood_type`, `set_member_blood_type`, `set_health_sharing` (each takes a member by name and a past `at`). The baby tools are unchanged.

### Changed

- **Fixed choices are pickers and the server refuses anything else** (owner, 10:00 PM): blood type (profile and lab result; "Unknown" shows as "Not known yet"), Coombs (Positive / Negative / Pending), delivery (Vaginal, Vaginal (induced), Assisted (vacuum/forceps), C-section (planned), C-section (unplanned), Other), temperature method, baby sex, and every new adult picker. Add and edit share one check (`baby_medical.pick`), and the MCP tools carry the same enums. An old typed delivery value reads as before but must be picked again to save.
- Birth record weight is entered as lb + oz (stored as before: ounces and grams).

## [0.13.6] — 2026-12-25

### Added

- Baby medical history (Today module 1.3.0): record types `lab`, `screen`, `birth`, `procedure`, `body_event`, `allergy`, `document` in the same `baby_health_v1` store; one timeline (`GET /daily/baby/timeline`, medical rows by default, feeds/diapers/sleep behind a chip); birth record upsert (mirrors to the baby profile); Hep B birth dose linked to the vaccine `hepb-1` (counted once); documents (PDF or photo, family box only); print/export page; MCP tools `log_baby_lab`, `log_baby_screen`, `set_baby_birth_record`, `get_baby_birth_record`, `log_baby_procedure`, `log_baby_body_event`, `log_baby_allergy`, `get_baby_timeline`. Social Security-looking numbers are refused. A documented, empty hook for future `daily_summary` rows (docs/BABY_TIMELINE.md).

## [0.13.5] — 2026-12-25

### Added

- **Feed flow (build loop round 2).** One big Start feed button; Left / Right / Bottle are choices on the running timer (switching keeps each side's minutes). The open timer lives on the server (inside the baby log value, `timer`), so the other parent's phone sees it, can switch or stop it, and it survives a reload. API: `GET /daily/baby/feed-timer`, `POST /daily/baby/feed-timer/{start,switch,stop,cancel}`; stop writes the entry and closes the timer in one atomic update (a double stop returns the same entry). Cancel keeps the timer in `timer_history`.
- **Finish sheets and attempts.** Breast: Fed well / Fed a little / Didn't latch, per-side minutes, optional bottle in the same entry. Bottle: amount (oz or ml), formula or pumped, Finished / Left some / Refused. Didn't latch (with no bottle) and Refused are saved as an attempt (`attempt: true`): listed in Recent entries, not counted anywhere else (one rule: `baby.is_feed`). Old entries are all feeds. "Log a feed that already happened" and the MCP/Shortcut feed tools take the same fields (`outcome`, `sides`, `left_oz`, `milk`).
- "Still feeding?" after 60 minutes; nothing ever ends or saves a guessed feed.

### Changed

- The separate Feed left / Feed right / Bottle buttons and the browser-only "Time a feed" timer are gone.

## [0.13.4] — 2026-12-25

### Added

- **Newborn block on the Baby card (build loop round 1).** For the first 14 days: day of life, the last 24 hours (not since midnight) of wet, dirty and feeds against what is usual that day (wet 1,2,3,4,5 then 6+; stools 1,2,3 then 3+; feeds 8+), visit nudges (pediatrician day 3-5, birth weight by 10-14 days) and a "not medical advice" line. `GET /daily/baby` has a new `newborn` object.
- **Two-parent safety.** The card refreshes every 15 s and on focus. A feed, diaper or pump identical to one the other parent logged within 2 minutes is returned with `possible_duplicate` (kept, never dropped); the card says so and offers Hide mine.

### Fixed

- The "waiting to send" line printed a literal `${acc}` class, so it had no colour.

## [0.13.3] — 2026-12-25

### Added

- **Baby card, wave 2 (owner, 2026-12-25).** Sleep lengths shown on each sleep entry and a clearly labelled next-nap *estimate*; Sleep/Wake taps work offline and sync later (safe to retry); Night mode (Off / On / Auto) with a dark, low-glare card and 60 px buttons; a printable Doctor page in Baby health; growth CSV export; steps for logging from an iPhone Shortcut (`docs/BABY_SHORTCUT.md`).

## [0.13.2] — 2026-12-25

### Changed

- **Baby card polish (owner, 2026-12-25).** Feed timer (minutes saved, started-at kept) and a "next side" hint; "Log with details" scrolls into view with Log it pinned; 44 px edit/hide with a 5-second Undo (several hides can be undone); day labels and Show more in Recent entries; a failed save is kept on the phone and retried (a client `entry_id` makes a retry safe, so nothing logs twice) with a "Saved ✓" cue; one-tap Wet + dirty (one entry); durations read "2h 14m"; Feed left/right wording. The offline queue keeps entries on 401/403/429/5xx and network errors and drops only 400/422.
- **Clean-ups:** the More menu no longer repeats tabs, Overview label, `.md` hidden in note names, Next 3 shows friendly dates and an overdue mark, 44 px task and chain taps.

### Fixed

- Today no longer overflows at 1280 px (grid columns use `minmax(0, ...)`), with a source guard test.

## [0.13.1] — 2026-12-25

### Changed

- **Phone fit (owner, 2026-12-25).** Today no longer runs wider than a phone: the Today column is a single `grid-cols-1` track (a wide child, such as the baby form's date field, used to stretch it past the screen), the baby card's stats, buttons and spacing are smaller, and the baby forms (log, profile, health) use smaller inputs and buttons with `min-w-0`. Checked at 320, 360, 390 and 430 px: no sideways scroll on Today, the baby panels, Calendar, Journal or Notes.
- **Phone tab bar:** "Week" is now **Calendar**; the Year tab is gone on phones (desktop never had it in this bar) and Journal and Notes take its place. Goals stay reachable from Calendar and More.
- **Character Panel:** the level badge is now plain age ("10 days", "3 mo", "1 yr", "29 yrs") from the profile's birth date; the adult ring "Days to Level N" reads "Days to next birthday" (or next month for a baby). Data unchanged; `level` is still in the API, plus `age_short`.

## [0.13.0] — 2026-12-25

### Added

- **Character Panel (Profile page, 2026-12-25; "mix" look: gradient hero and 2x2 rings on top, bar cards below).** The Profile page is now a game-style character screen for every member: a level (age in years; a baby's in 30-day months), a class, an XP bar to the next level, and sections that depend on the age mode (baby under 2, toddler 2-12, teen 13-17, adult 18+). Adults, teens and kids see habit streaks (from the Today chain), health stats only where data is saved (weight, height), goal progress (from Goals) and recent history. The household baby's own account shows today's feeds, sleep, diapers and weight percentile as rings, the next-feed estimate, the fever guideline, growth bars with the WHO growth chart (a grey typical-range band between the 3rd and 97th percentile, and a "X at birth → Y now" weight line), a 7-day sleep trend, logged milestones, vaccines and appointments, and recent history. The baby's age uses one birth date (the baby profile's). Adult rings come from real data only (the two best habit streaks, average goal progress, days to the next level); sleep and steps rings wait for a data source. A stat with no data is left out, estimates are labelled, medical lines say guideline, not a diagnosis. One data model for life: nothing was removed; every profile field is under "All details · edit profile". New backend module `character` (`GET /api/v1/character/me`), new page parts in `components/character/`. Tests in `module_packages/character/tests/`. Pictures: `docs/character-panel-{baby,adult,alldetails}-390.png`.

## [0.12.0] — 2026-12-25

### Added

- **Baby log, slice 2: health.** Temperature (under 3 months, 100.4 F or higher says call the doctor now, with or without a birth date), weight and length with WHO growth percentiles and a chart, jaundice and symptoms, medicine and vitamin D with the next time due, appointments with questions, the CDC vaccine schedule from the birth date, and milestones with photos (JPEG, PNG, WebP or HEIC, up to 10 MB, kept on the box; hidden milestones don't serve their photos). The baby profile has a boy/girl field that picks the growth chart. Bad request bodies get a 422, never a 500. Nothing is deleted: Hide and Restore; guests are blocked.
- **For AI and MCP users:** 16 new Today tools: `log_temperature`, `log_baby_weight`, `log_baby_measurement`, `log_jaundice`, `log_medicine`, `log_vitamin_d`, `log_symptom`, `get_baby_health`, `get_baby_growth`, `add_baby_appointment`, `edit_baby_health_record`, `get_baby_health_log`, `hide_baby_health_record`, `get_baby_vaccines`, `mark_baby_vaccine_done`, `add_baby_milestone`. API: `/api/v1/daily/baby/health`, `/growth`, `/vaccines`, `/milestones`.

## [0.11.0] — 2026-12-25

### Added

- **Baby log on the Today screen.** A Baby card shows time since the last feed and side, the next feed estimate, the last diaper and sleep so far today. One tap logs Feed L / Feed R / Bottle / Wet / Dirty / Sleep; Pump, Tummy 5 min and "Log with details" add pumping, tummy time, bottle milk type and notes. Shared by the whole family; a wrong entry is hidden (and can be restored), never deleted. A Baby profile holds the birth record (all optional) and links a child contact. The note `Family/Baby Log` is imported once if it has rows.
- **For AI and MCP users:** new Today tools: `add_baby_entry`, `stop_baby_sleep`, `list_baby_entries`, `baby_summary`, `hide_baby_entry`, `log_feed`, `log_pump`, `log_diaper`, `log_sleep`, `log_tummy_time`, `get_baby_today`, `get_baby_log`, `edit_baby_entry`, `get_baby_profile`, `update_baby_profile`, `create_birth_record` (reads need Today → read). API: `/api/v1/daily/baby*`.

## [0.10.0] — 2026-12-24

### Added

- **Today screen (home).** One calm home: the date, days to the baby (set the due date in Today settings), a single "Right now" card with a DONE button, a daily chain (default Workout and Family prayer 8 PM; rule: never two days in a row missed, one miss forgiven), your next 3 tasks, seven life areas (last touched, open tasks, "nothing in N days") and a 2-minute list. The phone's bottom tabs are now Today, Notes, Journal, Tasks and More; every other page is under More, and the old overview is at `/overview`.
- **For AI and MCP users:** new Today tools: `get_today`, `list_chain`, `check_off_chain`, `uncheck_chain`, `get_focus`, `set_focus`, `complete_focus`, `list_areas`, `touch_area`, `list_two_minute`, `add_two_minute`, `remove_two_minute`, `get_today_settings`, `set_today_settings` (reads need Today → read, changes Today → write). API: `/api/v1/daily`.

## [0.9.0] — 2026-12-12

### Added

- **Time blocks on the calendar.** Set the repeating parts of someone's week, like "Available, Mon–Fri 7 AM–7 PM", "Focus" or "Family" time: Calendar → New → Time block (a title, the kind, the hours and the days). They show as tinted rows in the day list, follow the Mine / Family / All view, and can be shared with the family like events. The ⋯ menu lists them and can hide them. Deleted blocks go to Trash. **For AI and MCP users:** a new read-only tool, `list_time_blocks`, returns a person's blocks day by day for a date range (in the Calendar group of MCP access), so an assistant can tell when someone is available.
- **More from time blocks.** Two new kinds, **Work** (blue) and **House** (green); Family blocks are now orange and Available is a light green shading. A block can run past midnight (an end time before the start ends the next day), can have first and last dates, and can be changed for **one day only**: open the block → "Changes for one day" → take that day off or give it other hours. A Parent can add a block to someone else's calendar ("For"); it is shared with the family. The month grid shows each day's blocks as small coloured dots. Events can have a kind too.
- **For AI and MCP users:** new Calendar tools: `list_events`, and with Calendar → write, `add_event`, `create_time_block`, `update_time_block`, `delete_time_block`, `set_available_exception` (change one date's Available hours, e.g. "I'm off Friday") and `clear_available_exception`. `list_time_blocks` now returns one-day changes already applied (`exception: true`) and blocks that end the next day (`ends_next_day: true`).

### Removed — family rework

- **Contacts' business parts**: company contacts with locations and hours, career history, custom fields, CSV import/export, and the interactions log with follow-up reminders (plus the Goals "Contacts: Number Field" metric and the Custom Fields dashboard block). Nothing is thrown away: on update, each logged interaction becomes a dated note on that person's profile page and each open follow-up becomes a task. **For API users:** `/contacts/fields`, `/contacts/import/csv*`, `/contacts/export/csv` and `/contacts/{id}/interactions*` are gone; the AI tool `log_interaction` became `person_note_add`.
- **Demo mode** (`DEMO_MODE`, the one-click demo login, the nightly demo reset script). The "Example:" starter items every new account gets are unchanged.
- **n8n Automation**: the Automations page and its Inbox, the bundled n8n container, and the shared `X-Automation-Token` API. Outside tools and AI connect through per-person MCP keys (Admin → MCP access). **On update, a running bundled n8n container is stopped and removed; its data volume (`n8n_data`) is left on the server**, and your old workflow records stay in your Automations folder (included in your export). If you rely on n8n, keep running it on its own.
- **The Assets module** (custom, template-built records). A more specialized Homes module will cover the house (rooms, appliances, warranties, maintenance); anything else can be built as a private-layer module. **Export first if you used Assets: Settings → Account → Export** includes your Assets folder (records, templates and attached files), which stays on the server untouched but is no longer shown. Dashboards lose their asset blocks and buttons, tasks and transactions keep working (their old asset link is simply no longer shown), and pending "shared an asset with you" requests are closed.
- **Custom feature roles.** Every account now has one of three family roles: **Parent** (everything), **Kid** (everything except money, contacts, homes and smart-home control) or **Guest** (only the home screen, tasks, calendar and family items), and an admin can switch single modules on or off for one account on top of that. **Nobody's access changes on update:** each account keeps exactly what it could use before, saved as per-account switches, and an account on a custom role moves to the closest of the three. One thing does stop working: an item that was shared with a custom role (rather than with a person or the household) is no longer shared with those people; share it with them again.
- **Infisical secrets integration.** Secrets live in `docker/.env`. **If your instance pulled its secrets from Infisical, copy them into `docker/.env` before updating** (`SECRET_KEY` first, or everyone is signed out and 2FA secrets become unreadable).

### Changed — Mine or Family, and the Family page (family rework)

- **Every task and calendar event is now either Mine or Family.** A switch on the add/edit form decides: *Mine* is seen only by you, *Family* by everyone. Sharing something later, or taking it back, is the same switch.
- **Family tasks can be assigned to someone.** They show up in that person's own Tasks and Calendar with a 🏠 mark, and that person can tick them off.
- **The Household page is now the Family page**, and it is always there (no Mod Store install). It shows the family's calendar and task list.
- **Who can change a family item:** the person who added it and any Parent. Kids can add family items and change their own. Guests can see family tasks and the family calendar but can't add to them. The old per-person "can manage Household" setting no longer applies to tasks and events.
- **A library the AI can read.** Put markdown pages in a `Library` folder (the family's, or your own) and the AI can search and read them when you ask about your family, people, places or routines. To bring in an existing folder of pages: `python -m services.library_service /path/to/folder --owner "Your Name"` (or `--family`).
- **Homes: things and projects.** Keep each appliance or system with its room, model, serial number and warranty (you get a reminder a month before a warranty ends), and plan projects with a budget: tag the project's expenses in Finance and the amount spent adds up on the project. Family homes are run by parents.
- **A Today screen is the new home page**: what's overdue and due today (yours, plus family tasks that are yours to do), the family's week, upcoming birthdays and anniversaries, and the money you can see. Custom dashboards are still there, under Dashboards in the menu.
- **Money for a family.** The family book is for parents. Everyone else's books are their own. A parent can make a book for a kid (New book → "Whose book?"), add allowance to it and see it; the kid sees only their own book and can only add what they spent. Sharing a book with one particular person is gone (on update, those books stay with their owner; old share requests just open Finance).
- **Birthday and anniversary reminders.** Add a birthday (and for couples an anniversary) to a contact and everyone who can see that contact gets a reminder a week before and on the day. Contacts also get "Who they are to the family" (spouse, child, grandparent, friend, doctor…).
- **Contacts are Mine or Family too.** "→ Household" is now "🏠 Share with family". Whoever added a family contact, and any Parent, can change or delete it; a person's own entry stays theirs. Sharing a contact with one particular person is gone (on update, such contacts stay private).
- **Notes are Mine or Family too.** In a note's (or a folder's) menu: "Share with family" or "Make it mine only". Sharing with one particular person is gone. When you update, a note that was shared with everyone becomes a Family note; a note that was shared with only some people becomes private again (so nobody new sees it), and you and they get a notice listing which notes.
- For integrations: the `/api/v1/shared/...` routes are gone. Use `/api/v1/tasks` and `/api/v1/calendar/events` with `scope` (see `docs/API.md`).

### Added — a real database under the hood (family rework)

- **Before updating:** take a backup as usual (`docker/backup.sh`). On the first start the app also packs your whole Brain into `brain/_backups/pre-database-<date>.tar.gz` before copying anything into the database, and writes what it copied to `brain/_system/db_import_log.json`. Your old files are left exactly where they were. Going back to an older version after this means restoring that archive (or your backup), because changes made after the update live in the database.

- **PostgreSQL now runs beside the app** (a second small container, set up for you). Your records live there now (see the entries below); writing (notes, journal, library pages) stays markdown files. It has no password to manage and no network port: only the app container can reach it.
- **Backups include the database**: `docker/backup.sh` adds a database dump to the same archive as your Brain files, and its header shows the restore command.
- The health check now reports a problem when the database is down, so a bad update rolls itself back.
- **Accounts, sign-outs and admin settings now live in the database.** On the first start after updating, your existing accounts are copied over automatically (the old file is left in place, untouched).
- The admin Audit Log now keeps every entry (it used to drop everything past the newest 500).
- Admin → a user's module list showed modules that aren't installed yet (like Home Assistant) as on for a Kid or Guest; it now shows the role's real default. The Kid description no longer says "except money" (a Kid has their own book).
- Admin → a user's "Can Manage → Household" checkbox is gone: the family role (Parent / Kid / Guest) decides who changes family items. **For API users:** `PATCH /auth/admin/users/{id}/pool-edit` is removed and `pool_edit` is no longer in `/auth/me` or the admin user list.
- **Every module redesigned** (from mockups the owner picked): Today opens with what's up next and what matters today; Tasks reads like a reminders list (grouped, round ticks, swipe to finish, "done this week"); Calendar is a week strip over an agenda (month one tap away, a "now" line); Goals shows how many are on pace; Notes lists notes with a first-line preview; Journal has a week strip, saves as you type and shows "On this day"; Chat has calmer bubbles, plan cards and starter ideas; Family shows each person's open things and the next family event; People shows coming birthdays and anniversaries; Homes leads with what needs attention; Money leads with what's left to spend this month. Every old option is still there, often in a ⋯ or View menu. Fixes along the way: opening a note no longer re-saves it, the last moments of typing are saved before switching notes, Homes no longer goes blank after deleting a home.
- **A new look and layout.** Warm paper and navy ink (navy in dark mode, never black), serif page titles, calmer buttons and cards. Six areas (Today, Plan, Notes, Chat, Family with People and Homes, Money) along the bottom of a phone and down the side of a computer; an area with several parts shows them as tabs at the top. + New starts anything from any page; your initials open Profile, Settings, Help, Light/Dark/Auto and Sign out; on a computer ☰ lists every page. Fonts now come with the app instead of from Google. Settings → Shortcuts is gone (the bars are fixed areas).
- **One calendar with a Mine / Family / All view.** The Calendar page switches between your own events and tasks (plus family tasks that are yours to do), everything the family shares, or both, and remembers your choice. The Family page's separate calendar is replaced by a "Family calendar" link that opens this view.
- Finance is quieter about books: most families need one. The book switcher shows only when there's more than one, and "＋ Book" is a small button once your first book exists.
- **Every person in Contacts has a profile page**: write what's worth remembering about them, or add a quick dated note. The AI can read it and add notes when you ask. A family member's own page is seen only by them and the parents.
- **Goals are Mine or Family like tasks.** The goal form has the same switch; moving a top goal takes its sub-goals and their tasks along. The goal form also got the padding it was missing.
- **Money records now live in the database** (books, transactions, rules, budgets, repeating bills, planned items). Receipt pictures stay files. Deleting a book and restoring it from Trash brings back everything in it.
- Home rent, deposit, payment, price and property tax are kept as exact cents (they were floating-point dollars). Typing "$1,617.50" still works. **For API users:** homes now return `monthly_rent_cents` and so on instead of `monthly_rent`.

### Fixed

- `docker/backup.sh` no longer exits with an error after a good backup when there are no encrypted backups, so the updater stops logging a false "Backup warning" on every update.
- On a phone, Settings (and several other settings pages) and the Contacts header no longer run off the side of the screen.
- **Renaming or moving a note (or a folder of notes) no longer loses its tags or un-archives it.**
- Two accounts can no longer be given the same name. (Each person's files are kept under their name, so two accounts sharing a name would have shared one set of files.)

### Added — your own private layer (modules, name and colors, AI family notes)

- Point `LOGCORE_LAYER_DIR` in `docker/.env` at a folder of your own (for example a private git repo) and LogCore loads it alongside the app: **your own modules** (they show in the Mod Store and can be limited to named people), **your app name, colors and icons**, and **family notes your AI reads** in every chat. Your folder is never touched by updates, so there is nothing to merge. How to build one: `docs/MODULE_AUTHORING.md` → "Private layer". Without a layer nothing changes.

### Changed — LogCore is now a home and family app (breaking)

LogCore OS is now software for homes and families only (decided 2026-11-09, built 2026-11-15). **If you used the Business side, download your data first: Settings → Account → Export (it includes your old Business folder); admins can also download the old shared Team data there.** Nothing is deleted — old Business and Team files stay on your server untouched, they just aren't shown any more — and a one-time notice tells anyone who has such data.

- **Removed:** the Business workspace and the workspace switcher; the Team module and shared Team pool; Finance invoices, clients, accounts receivable, P&L and tax reports; the Contacts deals pipeline; the Contact custom-fields editor (existing fields and values stay); open sign-up (only the very first account registers itself — everyone else is added by an admin); the business parts of the n8n integration (business workflow sync and the shared business inbox).
- **n8n is now optional and off by default.** A new install doesn't start it; turn it on with `bash launch.sh --with-n8n` (or `COMPOSE_PROFILES=n8n` in `docker/.env`). Instances that already run n8n keep it automatically on update. Admin → Hosting explains the state.
- **Updating an existing instance** runs three one-time migrations (m034–m036) that tidy settings, dashboards, keys and bank-account mappings that pointed at the removed features; they never touch your old Business/Team files.
- **Internally:** the `workspace` concept was removed from the code entirely; module authors no longer receive a `workspace` argument (see `docs/MODULE_AUTHORING.md`). Tests now run with `docker/test/run.sh`.

### Added

- **MCP server** at `/api/v1/mcp` — connect Claude Desktop, Claude Code, or any other MCP-capable AI app to LogCore, and it can use the same tools the built-in AI uses (tasks, notes, contacts, calendar, and whichever other modules are enabled), acting as you. Admins choose exactly what each MCP key can do — every module set to none, read, or read + write, or individual tools (e.g. read Contacts and manage tasks) — and it can never do more than its person already can. Every change an AI app makes is written to the Audit Log. Admin tools, the built-in chat's own plan/question tools, and anything that spends your AI or web-search allowance are never available. Setup steps are in Help → MCP access.
- **Admin → MCP access**, plus an **MCP** section in Settings → Account. **MCP** access can be set up for anyone: an admin picks the person and the tools, the person gets a notification, reviews exactly what it can do, and accepts with their password — their key is created right then and shown only to them (tapping Copy takes it off the screen; the admin never sees it). Setups expire if not accepted within 7 days. Giving a key more tools later needs the person's approval again; taking tools away is immediate. Anyone can request MCP access from Settings → Account, and revoke their own key there. Keys can expire after 30/90/365 days, an "Allow MCP access" switch turns everything off at once, and every setup, acceptance, change, and revocation is recorded in the Audit Log. A key only works on the endpoint built for it — never on the app's normal pages or admin settings.
- **Admin: reset a user's password.** Generates a random temporary password (shown once, copy it to relay to the user) and requires them to set their own the next time they use it. Also adds the self-service **"Reset Password" popup in Settings → Account** that both this reset flow and any user wanting to rotate a known password now use — no path existed for either before.
- **Self-service email change** — a new "Update Email" popup in Settings → Account lets you change your own login email (confirmed with your current password), with no admin involvement needed.
- **Settings → Account redesign**: email and password are now shown as fixed account facts (email displayed, password masked) with "Update Email"/"Reset Password" buttons that open a focused popup, instead of always-open editable fields on the page itself.
- **Trash gained a back button** — it was previously a dead end with no way back except the browser's own back button. Returns you to wherever you opened it from (Settings, or a module's own "View trash" link), not a fixed destination.
- **A new Admin → Audit Log page** shows the most recent admin actions — user deletions, role changes, module access changes, and module installs/uninstalls — with who did it and when. Nothing was queryable before this.
- **Fixed a real bug**: if an admin disabled the Dashboard module for your account, the dashboard page just looked broken instead of explaining why — it now shows a clear "Dashboard is unavailable" message.
- **New: Homes module.** Manage your rented or owned homes — each one gets its own tag the moment you create it, and anything you tag with it elsewhere (a task, note, calendar event, transaction, asset, or contact) shows up automatically on that home's own page, organized into Overview/Tasks/Notes/Money/Events tabs. Rent and own each have their own relevant fields (lease dates and rent, or purchase details and mortgage payment), and a home can optionally be shared with your whole household or team instead of kept personal.
- **A personal home can now be shared with your household after the fact** — a "Share with Household" button on the home's own page, not just a checkbox at creation time. One-way, same as converting a personal contact or asset to shared.
- **Homes' Events tab (and its Overview preview) now hides tagged calendar events that have already happened**, instead of accumulating every past event forever.
- **Homes: quick maintenance/warranty reminders.** A "+ Reminder" picker on a home's Tasks tab offers common presets (HVAC filter monthly, gutter cleaning and smoke detector batteries every 6 months, water heater flush yearly) that pre-fill a real task for you to review before saving — or pick Custom to start blank, still tagged to the home automatically.
- **A "Home Health" dashboard block** — add it for any one home to see its lease/mortgage countdown, open and overdue task counts, upcoming tagged events, and this month's tagged spending, all in one glance.
- **Homes gained Assets and Contacts tabs.** Tag an asset (including one with an attached PDF — a lease, deed, or insurance policy) or a contact (a preferred plumber, electrician, etc.) with a home's tag and it now shows up right on that home's own page, alongside its tasks, notes, and events.
- **A home is now findable by name or address from the app-wide search bar itself**, not just the reverse direction (tagging other things with it).

### Fixed

- **New guest accounts got full access.** An account added with the Guest role was shown as a guest in Admin but could use every module, because its role was never saved. New accounts now always store their family role. (Existing accounts keep the access they actually had; check Users & Roles if you added guests before this.)
- **The n8n/automation contact upsert could wipe a contact's data.** Sending a contact again with only a name and a new phone erased its existing emails, tags and notes and replaced its phones, because every field the caller left out was treated as "clear this." Updates now merge: emails, phones and tags are added to what's there, notes are appended, and the existing name is kept. It also now recognizes the same person by phone number (in any format) or by an `external_id`, instead of creating a duplicate whenever the name was spelled differently.
- **Phone numbers typed with a country code were silently corrupted** — "+1 501-555-0100" was saved as "1501555010" (the first 10 digits kept, the last one dropped). The leading country code is now split off correctly.
- **Clicking "Add transaction" (or editing one) in Finance crashed outright.** A pre-existing bug, unrelated to anything else in this release — a helper used for the "warn before discarding unsaved changes" feature referenced two fields before they were set up, which JavaScript treats as an error rather than quietly ignoring. Reordered so it works every time now.
- **6 more numeric fields across the app** (a goal's manual progress entry, a recurring task/reminder's day-of-month and repeat-every count, a metric's target value, notification digest hour/day settings, a custom asset field, and a contact's height/weight) **could silently refuse to save if you typed something the field didn't expect** — the exact same class of bug as the Homes comma issue: the browser blocks the whole form the instant the text isn't a plain number, with no error shown at all. All switched to the same safer text-entry pattern.
- **Tagged household calendar events weren't showing up anywhere tags are searched** (including a home's own Tagged Items view) — the shared-pool event search only checked against an empty tag list instead of the event's real tags, so a tag could be applied and confirmed present on the event and still never match. Purely personal calendar events were unaffected.
- **Creating a new landlord/lender contact from a personal home's edit form could fail with "not a contact you have access to"** right after creating it — the contact picker's "create new" action always created in the household pool by default, which didn't match the personal home it was being linked to. It now creates in whichever store the home itself belongs to.
- **A household task, goal, or calendar event tagged with a home's tag showed up in that home's "recent activity" but not in its own Tasks/Events tab.** The tab logic was keying off the wrong field for a shared/pool item; it's now correctly categorized either way.
- **Homes was silently auto-installing itself on every instance**, including brand-new ones, instead of showing up in Mod Store as an opt-in module like every other non-default one. Now matches Assets'/Contacts'/Finance's own behavior — off by default on a fresh instance.

### Security

- **The last remaining admin account can no longer be demoted or deleted** — by anyone, through any of the three paths that could previously do it — which would have permanently locked an instance out of its own admin functions with no way back in.
- **App-level two-factor authentication (2FA).** Turn it on for your own account in Settings → Account — scan a QR code with any authenticator app (Google Authenticator, Authy, etc.), confirm a 6-digit code, and save the 10 one-time recovery codes shown. From then on, logging in asks for that code (or a recovery code) after your password. Admins can also require it instance-wide — off, admins only, or everyone — from Admin → General, and can reset a user's 2FA from their User Detail page if they lose access to their authenticator app. An admin must enroll themselves before they can require it for anyone else, so no one can lock themselves out by flipping the switch. When 2FA is required for you, you can't turn it back off yourself — only an admin reset, or the requirement itself being lifted, can remove it. (2FA originally shipped on its own "Security" settings page; folded into Account the same day per owner feedback that it didn't need a whole separate page.)

## [0.8.0] — 2026-09-17

### Added

- **New accounts now start with a real example item** in Tasks, Notes, Journal, Calendar, Goals, Assets, Contacts, and Finance (whichever of those modules are installed on your instance) — each clearly prefixed "Example" so it's obvious it's safe to delete, instead of every module starting completely blank.
- **App-wide search can now also search your other workspace** (a checkbox appears if you have both Personal and Business) — clicking a result from the other workspace switches you into it automatically. Search results that were silently capped now show a "show more" link per module when there's more to see.
- **Login/Register now has a show/hide toggle on the password field** and real autofill hints, so your browser or password manager fills the form correctly.
- **Fixed a real bug**: the first-run Getting Started checklist could link a restricted account to Tasks or Chat even when those were disabled for their role — it now only shows steps for modules you actually have access to. A dashboard with genuinely nothing to show (limited module access) now says so instead of just looking blank.
- **Empty states on Tasks, Notes, and Contacts** now have a clear call-to-action instead of just a plain message.
- **A "Duplicate" button on Tasks, Calendar events, and Finance transactions** — makes a copy with everything the same except completion status/streaks, in the same personal or shared scope as the original.
- **"Save & add another" on Finance's Add Transaction form** — keeps the account/category/date selected so entering several transactions in a row doesn't mean re-picking them every time.
- **Tasks remembers your filter and sort choice across devices now**, not just in the browser you set it in.
- **A new "Today at a Glance" dashboard block** — a small "3/7 done today" stat, available from Add Block.
- **A welcome-back message greets you after being away.** Configurable how many days counts as "away" (default 7) in Settings → Notifications. If you've turned on the AI summary option and have an AI key configured, it also summarizes what changed across Tasks, Journal, Notes, and Calendar while you were gone (Finance/Contacts/Assets coming in a later pass).
- **"This Week at a Glance"** joins the existing Proactive Suggestions in Settings → Notifications — a digest of tasks completed and upcoming events, off by default, with your choice of daily or weekly delivery.
- **New instances now start with Journal, Calendar, Notes, and Goals already installed**, alongside the always-on Tasks/Chat/Dashboards — previously a fresh instance started with only those 3, leaving every other module to be discovered cold in Admin → Mod Store.
- Every confirmation dialog across the app (delete, leave, disconnect, restart, etc.) now uses one consistent, accessible styled component instead of the browser's plain `confirm()` popup. Every modal in the app can now also be closed by pressing Escape.
- **Admin → AI Settings is now a full picker instead of free-text fields.** Every field except the API key — provider, model, base URL, Azure's endpoint/deployment/API version — is now a dropdown, covering ~25 named providers (Anthropic, OpenAI, Azure OpenAI, Groq, Gemini, Mistral, DeepSeek, xAI, Cerebras, Together AI, Fireworks, OpenRouter, and local runners: Ollama, LM Studio, vLLM, llama.cpp, text-generation-webui, KoboldCpp, Jan.ai) plus a "Custom" entry for anything else OpenAI-compatible. Every model field still allows typing a model id manually. A new opt-in "Load Models" toggle (off by default) lets any provider's real, current model list be pulled live on demand — never automatic — showing whatever spec data (context/output token limits) the provider actually reports, with no fabricated compatibility score. Azure OpenAI gets its own resource-endpoint/deployment-name/API-version fields instead of the generic model picker. Switching the provider dropdown without saving first and clicking "Load Models" before typing that provider's own key now gives a clear "enter an API key first" message instead of a confusing generic failure.
- Fixed a real bug in the previous Groq quick-setup preset: it saved an empty base URL, which silently sent requests to real OpenAI's endpoint using a Groq-shaped key instead of Groq's own API. The new picker is server-authoritative for every known provider's base URL, so this class of misconfiguration can't recur.
- **The PWA "Add to Home Screen" icon now matches your accent color.** Only affects a fresh install going forward — an already-installed icon on a phone/desktop won't retroactively update.
- **A banner now appears when your device loses connectivity**, instead of scattered per-request error messages.
- **Closing a Task, Event, Asset, Contact, Transaction, or Goal form with unsaved changes now asks first** instead of silently discarding what you typed — via Escape, the X button, Cancel, or (for Goals) clicking outside.
- **The search bar can now jump straight to creating something new.** Enable it and pick which quick-create actions you want in Settings → Shortcuts; they show up when you open search with nothing typed yet.
- **Lists no longer flash/disappear when they refresh in the background** (completing a task, saving a dashboard block, etc.) — only what actually changed updates now, across Tasks, Notes, Contacts, Goals, Dashboards, Finance, the Brain browser, and several admin pages.
- Screen readers now announce what icon-only buttons (close, remove, edit) actually do, instead of a bare "button." The toast dismiss button's tap target also grew to the standard accessible minimum size.
- **Pull down to refresh on Tasks, Contacts, Goals, Finance, Dashboards, and the Brain browser** (mobile only — desktop has no equivalent gesture).
- **Keyboard focus now stays inside an open modal/dialog instead of tabbing out into the page behind it**, and pressing Tab from the sidebar/header now offers a "Skip to content" link so keyboard users don't have to tab through the whole nav on every page.
- Replaced the last of the app's old blocking browser popups (Chat, Automations, Contacts, Account, Appearance) with the same non-blocking toast notifications used elsewhere.
- **Fixed a real bug**: confirmation ("are you sure?") popups could scroll away from the center of the screen along with whatever page or form was open behind them, instead of staying fixed in place — and the page underneath kept scrolling while one was open. Both are fixed now, along with the same issue on a few other popups (Assets' archive-confirm and mute-notifications prompts, Finance's recurring-bill forms).
- Journal's history drawer can now be closed with Escape, keeps keyboard focus contained while open, and blocks the page behind it from scrolling — matching every other popup in the app.
- Every popup in the app now consistently blocks background scrolling while open, including a few (the mobile "All Modules" drawer, Chat's own history drawer, Tasks' reorder-priorities popup) that had never gotten any of these protections at all. A second pass over icon-only buttons caught about two dozen more missing screen-reader labels the first pass's narrower search had missed.
- **Fixed a real bug**: on mobile, Settings → Notifications' proactive-suggestion toggles (and a couple of similar rows elsewhere in Settings) could push the whole page wider than the screen instead of wrapping their description text, causing sideways scrolling.
- Fixed the same sideways-scrolling issue on the main Settings page itself — the Shortcuts row's description was the longest in the app and could push the page wider on narrow phones; shortened it and hardened every Settings menu row against this regardless of description length.
- Keyboard users can now navigate between tabs (Goals, Finance, Household, Team, and the admin User Detail page) with the arrow keys, not just Tab-and-Enter one at a time.
- **Deleted items now go to a Trash instead of vanishing immediately** — Tasks, Calendar, Goals, Journal, Notes, Assets, Contacts, Finance, and Dashboards all route through it, including deletions the AI makes in Chat. Restore or permanently delete from Settings → Trash, or jump straight there from the 🗑 icon next to any of those modules' own titles. Items are kept for 30 days before being purged automatically. Admins get a Household/Team tab alongside their own Personal one; everyone else only ever sees their own items.
- **Tasks, Notes, Assets, and Contacts can now select multiple items at once and delete them together** — tap "Select" on mobile (checkboxes are always visible on desktop) to pick several, then delete from the bar that appears. Selecting a folder in Notes doesn't need every note inside it individually picked too. Bulk deletes go to Trash exactly like a single delete, and any item you don't actually have permission to delete is reported back rather than silently skipped or silently allowed.
- **Household and Team now have the same helpful empty state and pull-to-refresh gesture every other list page already had.**
- Keyboard users can now switch between Sign In/Create Account on the login page, and Workflows/Inbox in Automations, with the arrow keys, matching every other tab switcher in the app.
- **Fixed a real bug**: clicking "Run" on a workflow in Automations blanked the whole list back to a loading spinner instead of just refreshing it in place.
- Delete confirmations on Contacts, Assets, and Finance now accurately describe what actually happens (moved to Trash, recoverable for 30 days — and for Contacts, that logged interactions/deals on the contact are NOT recoverable even if you restore the contact itself), instead of a generic "cannot be undone" message that wasn't true anymore.
- More icon-only buttons across the app (including the emoji picker) now have proper screen-reader labels, and several modal titles that could overflow on mobile with a long item name now truncate correctly instead of pushing the layout wider.
- Three new reference docs for anyone extending the app: `docs/MODULE_AUTHORING.md` (how to add a new module today — the old checklist had gone stale), `docs/COMPONENTS.md` (shared hooks/components and the modal-focus pattern that's caused a few repeat bugs), and `docs/DESIGN.md` (button/label/tab conventions).
- **Finance transactions can now select multiple items at once and delete them together**, the same "Select"/bulk-delete pattern Tasks/Notes/Assets/Contacts already had — the last of the list-heavy modules to gain it.

### Fixed

- **Fixed a real deployability bug**: the backend was missing a required dependency (`email-validator`, needed for email validation on register/login) from its own dependency list. Any fresh build — a new deploy, a clean reinstall, an instance that happened to lose its cached image — would crash-loop on startup and never come back up. Only surfaced because an older running image had it some other way; a from-scratch build never would have had it.

### Removed

- **ntfy has been removed entirely.** Web Push is now the app's only push notification channel — it already carried the real notification load in parallel with ntfy since 0.7.0, so this drops a redundant, harder-to-use second channel rather than losing delivery. Settings → Notifications no longer shows an ntfy card; the standalone `ntfy` Docker service, its published port, and its `NTFY_*` env vars are gone from `docker-compose.yml`/`.env.example`. Updating past this release automatically stops and removes the old `logcore-ntfy` container (`docker compose up --remove-orphans`, run by both `launch.sh` and the auto-updater) — its data volume is left alone; remove it yourself with `docker volume rm docker_ntfy_data` if you want the disk space back. A one-time migration strips the now-unused notification-channel fields from `auth.json` on upgrade. **If you rely on a device that can't use Web Push** (no PWA installed, or an old/unsupported browser), you'll only get in-app/chat notifications on that device going forward — there's no fallback channel anymore.

### Security

- Pinned a transitive `browserslist` dependency (pulled in via Autoprefixer/ESLint tooling) to a patched version, closing a Dependabot-flagged crash/prototype-pollution bug. Build-tooling only — never runs inside the deployed app — but a free, zero-risk fix.
- **Fixed a real bug**: accepting a share notification on an Asset or a Dashboard Template could, in a specific scenario (the same item shared with a group you're in AND separately shared with someone else at a higher access level), silently grant you that other person's higher access too — not just your own. Now only ever grants exactly what was actually shared with you.
- Fixed a bug where, once behind a reverse proxy (an optional self-hosted setup), a remote visitor could spoof their own IP address to bypass every rate limit in the app (login attempts, registration, etc.).
- Fixed a bug where an admin account that had just been demoted or deleted could, for a short window, still use its old browser session to create new accounts on an instance with registration closed.
- Fixed two more places (in addition to the ones above) with the same kind of "two things changing at once could silently undo one of them" bug: an admin changing a user's role/deleting them, and revoking someone's access to a shared Note/Asset/Contact/Finance book. Closed out every remaining place in Assets, Finance, and Dashboards with the same class of bug, plus the nightly recurring-task job's own unprotected write.
- The Home Assistant integration's device-control action is now restricted to actual device types (lights, switches, climate, locks, etc.) rather than accepting any Home Assistant service name — including the AI's own version of that same action, which had the identical gap.
- The interactive API documentation (`/docs`, `/redoc`) is now off by default — turn it on with `ENABLE_API_DOCS=true` if you want it for your own integration development.
- A handful of admin actions that were missing the app's standard rate limit now have it; admin-created accounts now require the same minimum password length self-registration does.
- Bumped a dependency that had a known (if low-severity, self-hosted) denial-of-service advisory.

## [0.7.1] — 2026-09-01

### Added

- **Push notifications now work on multiple devices at once.** Enable it separately on your phone, tablet, and computer — a test or a real notification goes to all of them, and Settings → Notifications lists every enabled device with its own Rename and Remove buttons, so dropping an old device you no longer have doesn't touch the others. Previously, enabling push on a second device silently stole notifications from the first with no warning. Capped at 10 devices per account.
- **Recurring tasks now support a real day-of-week/day-of-month picker.** Pick any combination of weekdays, a specific day of the month (or "last day"), a "2nd Tuesday"-style pattern, monthly/yearly cadences, and an every-N-periods interval — not just a plain daily/weekly/monthly choice. A recurring task's due date is now always set automatically (at creation and, if it's ever somehow missing, by the nightly job), and each one keeps a log of which days it was actually completed vs. missed.
- **Tasks and Goals both got a read-first detail view.** Click a task's card (or a goal) to open a clean summary — category, due date, notes, tags, linked goal/asset, and for a recurring task a full calendar of its completion history — with an Edit button to make changes. Recurring-task history and a goal's own logged-metric history (weight, savings, anything tracked by hand) can be viewed as a month/year calendar or, for logged numbers, a trend graph — whichever reads better for what you're tracking. Calendar day cells now show the actual day-of-month number, so it's easier to spot a specific date at a glance.
- **Public demo instances now have real cost protection and a one-click "Try the Demo" account.** `DEMO_MODE` now forces every AI call onto a cheap model regardless of the configured provider model, so a demo can't rack up real inference costs. The demo login page's "Create Account" tab is replaced with a single button that generates a random guest account (no email/password) and drops the visitor straight into the app — everything resets nightly. Both are inert (no effect at all) on a personal or managed instance.
- **The updater can now recover on its own from a "divergent local history" failure**, instead of needing you to SSH in and fix it by hand. If your instance's history no longer shares commits with the latest release (rare — happens if the project's own published history is ever rewritten upstream), Admin → Updates now shows exactly what happened with a "Fix Automatically" button: it explains the situation, links to GitHub's own compare view so you can see exactly what's changing first, and — only once you confirm — resets your instance's copy of the app's code to match the release. Your Brain data is never touched.

### Fixed

- **Push notifications now actually decrypt on the receiving device.** The Web Push payload encryption had a real key-derivation bug since it was first built — the push service itself always reported success (it only relays encrypted bytes, never decrypts them), but no device could ever actually decrypt and display the notification. Fixed the RFC 8291 key derivation to match spec.
- `VAPID_SUBJECT` (the contact address a push provider uses if it needs to flag a delivery problem) now defaults automatically to the domain already configured in Admin → Hosting, instead of requiring a manual `docker/.env` edit and restart.
- **Every scheduled job (morning digest, overdue alerts, weekly review, goal checks, and any custom AI-suggestion schedule) now actually fires at the configured local time.** They were silently running in the server's own system timezone instead of the configured `SCHEDULER_TIMEZONE` — invisible on a server already set to the right zone, but a several-hour miss anywhere else (the usual case: containers default to UTC).
- **A restart no longer waits until midnight to fix an overdue recurring task.** The nightly job that catches a recurring task whose due date slipped (and logs it as missed) now also runs once right after the app starts, instead of only at 00:01 local time — so recovering from a restart (or from the timezone bug above) doesn't leave tasks showing the wrong date/status for up to a day.
- **That boot-time catch-up now actually runs.** It (and four other startup jobs — business workflow sync, bank sync, the n8n status check, and the update-announcement recheck) never fired on any deploy, ever: each one computed its "run shortly after startup" time using the server's own raw clock reading mislabeled as the configured timezone, landing the job hours in the future instead of seconds. Fixed for all five.
- **A recurring task missed only once no longer skips an extra day when it resets.** It used to jump straight to tomorrow even though today itself was still a valid day to do it — now it correctly lands back on today.

### Security

- A push subscription's `endpoint` is now validated (must resolve to a public address over `https://`) before it's accepted, closing a server-side request forgery path where any authenticated account could point notification delivery at an internal-only address and have the server make outbound requests to it on every notification.

## [0.7.0] — 2026-08-30

### Added

- **App-wide search** (magnifying-glass icon in the header, or Ctrl/Cmd+K) — search your whole app
  from one place instead of hunting through each module separately: Tasks, Goals, Household/Team
  shared items, Contacts, Assets, Calendar, Finance transactions, Notes (including note content,
  not just titles), and Journal (including entry content). Filter by tag alongside a text search,
  and click a result to jump straight to it.
- **Tags**, previously only on Tasks and Goals, are now available on Assets, Calendar events,
  Finance transactions, Notes, and Journal entries too — sharing the same tag vocabulary across
  every module, so a tag you use in one place means the same thing everywhere, and it's all
  searchable from the new app-wide search above. Contacts' own tags field now uses the same
  pill-style picker as every other module instead of a plain comma-separated text box.
- **Goals now shows a real hierarchy** — matching Assets, subgoals collapse under their parent with
  a ▸/▾ toggle instead of every goal (parent and child alike) listing flat, and a goal's own linked
  tasks show right underneath it in the same tree, one level deeper.

- **Mod Store** (Admin → Mod Store): install and uninstall first-party LogCoreOS modules. Journal,
  Home Assistant, n8n Automation (renamed from "Automations"), Calendar, Household, Team, Notes,
  Assets, Contacts, and Finance are optional this way — none is a permanent core feature anymore, and a fresh install now ships
  without them by default; existing instances that already used one keep it installed automatically.
  Uninstalling a module never deletes its data — reinstalling picks everything back up untouched.
  Installing/uninstalling requires an admin-triggered restart to take effect (never automatic), with
  a warning if other users currently appear online. Tasks, AI Chat, and Dashboards are also now part
  of this same system, but shown as "Always active" — they're foundational enough that they can't be
  uninstalled. **Finance completes this list** — every module the Mod Store was ever meant to convert
  now has, and this is the last entry this bullet will ever gain.
- Calendar's household/team pool-events toggle (the 🏠/🧑‍🤝‍🧑 pill) now hides itself entirely when
  that pool module isn't installed and active, instead of remaining visible and silently doing
  nothing.
- **Goals is now a real, independent module** (previously just a special kind of Task) — install or
  uninstall it in Admin → Mod Store like anything else. Goals can now nest inside each other to any
  depth, link to as many tasks as you want, and track completion with a real progress bar instead of
  only ever being marked done by hand: pull a goal's percentage live from a Finance budget, from a
  number you track on your own Contacts profile (weight, or any other number), or from a running,
  dated log of manually-entered values against a target — subgoals and linked tasks still list
  underneath for organization even when a metric is driving the number. Due dates are optional now,
  no longer required. Deleting a goal with subgoals or
  linked tasks now asks what should happen to them (keep them, or take them with it) instead of one
  fixed behavior. You'll get notified the moment a goal's progress actually crosses 100%, and a
  goal that's stalled or running out of time now surfaces as its own distinct suggestion. Household
  and Team pool goals are supported the same way pool Finance books/Contacts/Assets already are.
- Goals can now be tagged, sharing the same tag vocabulary as Tasks — add a tag while creating or
  editing a goal or task, click any tag to filter the current list down to it, and pick from tags
  you've used before as you type a new one.
- Goals now has a dedicated Household/Team tab instead of merging pool goals invisibly into your own
  list — "ME" shows everything you personally own at any depth, and the pool tab shows your
  household's or team's goals, appearing only when that module is active for you.
- You can now link an existing goal as a subgoal, not just create a new one — search for a goal and
  move it under another, including re-parenting one that's already nested somewhere else.
- Track a weight goal against your own Contacts profile, with an Increase/Decrease toggle so a
  weight-loss goal actually reads as more complete as your weight goes down, not less.
- A goal linked to a recurring task now tracks real completion history instead of a simple done/not
  done check — its progress reflects how consistently you've completed that task over the last 30
  days.
- Linking a recurring task to a goal now lets you choose whether it counts toward the goal's own
  progress percentage or only shows its own completion rate for visibility — new links start as
  visibility-only until you turn tracking on, so you can link a task to a goal just to see how
  consistently you're doing it without moving the goal's percentage. Goals with recurring tasks
  linked before this change keep counting exactly as they always did.

### Fixed

- A dashboard's Household/Team pool-tasks block could show the wrong pool's data with no warning if
  the dashboard's own workspace was stale or mixed — closed by splitting the shared block into two
  workspace-specific ones that can no longer read the wrong pool at all.
- A user with AI Chat disabled could still read their own past agent tool-use run history through
  two endpoints (`GET /chat/runs`, `GET /chat/runs/{run_id}`) that weren't actually gated on the
  module. Chat's own conversation archives were also fully readable through the Brain file browser
  and the AI's own file-reading tools regardless of Chat's module state — both closed.
- **Compact density mode buried the AI Chat composer behind the fixed mobile bottom nav.** The
  compact-mode CSS rule for `<main>` used a shorthand `padding` that unintentionally overrode the
  reserved space for the mobile nav bar, on every page, for any user with Settings → Appearance →
  Density set to Compact — not just AI Chat, though the composer made it visible there first.
  Scoped the rule to only the sides it's meant to tighten.
- A user with Notes disabled could still list, read, create, update, delete, and move their notes
  through the AI chat, since none of the 7 note tools were actually gated on the module. Notes'
  archive folder was also fully readable through the Brain file browser and the AI's own
  file-reading tools regardless of Notes' module state, and its dashboard block (Note Embed) stayed
  visible in the block picker regardless of module state too — all three closed. A disabled user
  could also still search the *content* of notes shared with them (though not their own) via the AI
  chat's Brain search — closed the same way.
- A user with Dashboards disabled could still list, view, create, and edit dashboards (including
  adding/removing blocks and managing templates) through the AI chat, since none of the 10 dashboard
  tools were actually gated on the module — closed the same way as Chat's/Notes' own tool-gating gaps.
- A user with Assets disabled could still list, create, update, archive, move, search, and delete
  their assets and templates through the AI chat, since none of the 10 asset tools were actually
  gated on the module — closed the same way as Chat's/Notes'/Dashboards' own tool-gating gaps.
- A user with Contacts disabled could still list, create, and update contacts, log interactions, and
  create deals through the AI chat, since none of the 6 contact tools were actually gated on the
  module — closed the same way as Chat's/Notes'/Dashboards'/Assets' own tool-gating gaps.
- An admin with Contacts disabled for their own account could still edit Contacts' own custom-field
  definitions, since that endpoint (`PUT /contacts/fields`) was missing the module gate its own `GET`
  counterpart already had — closed.
- A user with Finance disabled could still list books/transactions, run reports, check budget
  status and balance projections, create invoices, add transactions, categorize transactions, and
  mark invoices paid through the AI chat, since none of the 9 finance tools were actually gated on
  the module — closed the same way as Chat's/Notes'/Dashboards'/Assets'/Contacts' own tool-gating
  gaps.
- An admin with Finance disabled for their own account could still manage every user's bank
  connections — claim, reveal, sync, disconnect, and the pool-level equivalents (13 endpoints in
  total) were gated by admin status alone, never the module itself — closed.
- A goal's own "+ Subgoal"/"+ Task"/delete-confirmation popups, and an asset's own linked-task
  quick-create popup, could render clipped or undersized when opened from inside another already-open
  modal — both now open correctly at full size regardless of nesting.
- Linking or creating a task from a household/team goal's detail view now correctly adds it to that
  pool's own tasks instead of silently creating a personal one.
- Searching for a task in the goal-linking picker could hide an exact-title match entirely once you
  had enough older tasks sharing a word with it — a fixed 8-result limit, applied before ranking
  results by relevance, could bury the one you were looking for. Results are now ranked so exact
  and best matches come first, and neither a search nor browsing the full unfiltered list cuts off
  at 8 anymore — scroll to see the rest either way.

### Changed

- Every module in the app has now been converted into this same self-contained format, including
  foundational ones like Tasks, AI Chat, and Dashboards (marked non-removable, not excluded) —
  journal, Home Assistant, n8n Automation, Calendar, Tasks, Household, Team, AI Chat, Notes,
  Dashboards, Assets, Contacts, and Finance are the first thirteen, and — as of Finance — also the
  last thirteen: no further modules are planned for conversion. Finance's own conversion is the
  first with more than one router file backing a single module (six, composed into one at the
  manifest level, since the module system's `get_router()` only ever supports returning a single
  router per module) — everything else about how a module plugs in stays exactly as it's always
  worked.
- Assets' admin-only n8n automation token reveal/rotate moved from inside the Assets module itself
  to Admin → n8n (now backed by `/auth/admin/automation-token`), so admins keep the ability to
  view/rotate it regardless of whether Assets is installed — Contacts' own separate automation API
  depends on the same token.
- Goals was the last feature in the entire app that couldn't be turned off — with it now a real
  module in its own right, there is no longer any single feature anywhere that can't be disabled per
  role or per user.

## [0.6.4] — 2026-08-22

### Security

- **Closed a critical SSRF gap in SimpleFIN bank-connection setup**: a claim URL decoded from a submitted setup token was accepted for any `https://` host with no domain allowlist, letting a malicious token point the server at an internal-only service. Now restricted to `simplefin.org` (and subdomains).
- **A crafted `javascript:`/`data:` link in AI chat content (e.g. echoed from a web search) could render as a clickable link** in the chat markdown renderer. Now only `http(s)`/`mailto`/in-app relative links render as links; anything else renders as inert text.
- **9 admin-facing endpoints (Home Assistant/n8n connection tests, n8n workflow sync, GitHub release check) no longer return raw exception text in their HTTP response** — full detail still goes to server logs.
- Added `permissions: contents: read` to the CI workflow (previously implicit/unscoped).
- Dependency bumps: `python-multipart` 0.0.18 → 0.0.32, `python-dotenv` 1.0.1 → 1.2.3, `pytest` 8.2.2 → 9.1.1 (+ `pytest-asyncio` → 1.4.0), `black` 24.4.2 → 26.5.1. Clears the GitHub Dependabot/code-scanning alert backlog aside from one CSV-import validation-message alert left as-is (deliberate, safe user-facing text about the user's own file, not a real leak).
- **The Infisical secrets cache and token file (`brain/_system/infisical_cache.json`/`infisical_config.json`) are now encrypted at rest**, closing the last open item from the alert sweep above. Only relevant to managed-hosting instances with Infisical connected — self-hosted instances never create these files. Requires a new `INFISICAL_CACHE_KEY` in `docker/.env` (auto-generated for fresh installs by `launch.sh`, auto-provisioned for existing ones on their next `update.sh` run); falls back to today's plaintext behavior with a one-time warning if it's ever missing, rather than failing to start.

## [0.6.3] — 2026-08-22

### Fixed

- **AI Chat on mobile: the composer could sit noticeably higher than the bottom of the screen, with empty space below it.** The page was reserving clearance for the mobile navigation bar twice over — once as part of the shared page layout, and again inside the chat page itself. Removed the duplicate; the composer now sits where it should.

## [0.6.2] — 2026-08-22

### Fixed

- **The AI Chat page could render with the whole app shell shifted upward and a dead gap at the bottom** — most noticeable with several modules enabled and a shorter browser window. Chat's auto-scroll-to-latest-message was scrolling more than just the message list; now scoped to only the container that actually needs it.
- **The sidebar's module list can now scroll on its own** when there are enough enabled modules to exceed the window height, so Settings/Help/Sign out stay reachable instead of potentially running off the bottom with no way to get to them.
- **Reopening a saved AI chat conversation from the business workspace no longer fails.** It was always looking in the personal workspace's folder regardless of which one the conversation was actually in. While fixing this, also closed a related gap where a personal-workspace request could read or write a business-workspace file directly by path.

## [0.6.1] — 2026-08-22

### Fixed

- **Fixed the actual reason both real deployed instances (the public demo and a managed-hosting client) had silently stopped auto-updating for over a week, and closed it permanently.** The 2026-08-14 CORS hardening release correctly made the app refuse to start with a wildcard `ALLOWED_ORIGINS`, with a shell-script self-heal (`migrate_insecure_cors()` in `launch.sh`/`update.sh`) that auto-derives a real origin from Admin → Hosting's configured domain. Both instances hit this exactly at the hardening commit: the new container crashed at startup, the health check failed, and `update.sh` rolled the whole working tree — including `update.sh` itself — back to the last commit before the self-heal function existed, so the fix could never reach them on its own. **The startup check itself now consults the same live domain the CORS middleware already trusts at request time** (`hosting_service.effective_domain_url()`) before refusing anything — a configured real domain makes the static env var moot, and when nothing is configured yet it falls back to a safe localhost-only default instead of refusing to boot, rather than bricking a fresh instance before its owner can even reach Admin → Hosting. This self-heals every currently-stuck instance automatically on its next update, no manual fix needed — see `docs/MEMORY.md` for the full mechanism.
- The FastAPI app's reported version (visible at `/docs` and in the OpenAPI schema) was hardcoded to `0.1.0` regardless of what was actually installed — now reads the same `installed_version.json` that `update.sh`/`launch.sh` already maintain.
- A flaky test (`test_transfer_leg_never_false_matches_a_recurring_bill`) hardcoded a date that aged out of its own assertion window as real time passed it; now computed relative to today.

### Added

- **Login and registration now link to the Privacy Policy and Terms of Service.**
- **`DEMO_MODE`** — a new, off-by-default instance flag for public demo deployments only. Shows a standing "this is a demo, data resets nightly" banner (with Privacy/Terms links), and is the required safety gate for a new nightly reset script (`demo_reset.py` / `docker/demo_reset.sh`) that wipes non-admin accounts — the script refuses to run at all unless this flag is explicitly set, so it can't be copy-pasted onto a personal or managed instance by mistake.
- `docker/.env.example` now documents using a Haiku model for `AI_MODEL` on a public demo, to control per-message AI cost.

## [0.6.0] — 2026-08-18

### Added

- **Tasks now show the due time next to the due date** on the task card, when one is set — previously only used for sort ordering, never displayed.
- **Dashboard action buttons can now have a color** — a small fixed palette (default/blue/green/red/purple/gray) in the block's config panel, instead of one fixed style for every button.
- **An open dashboard now picks up changes made elsewhere on its own** — polls every 45 seconds while the tab is visible, so a task or record created in another session shows up (with its buttons) without a manual reload.
- **Assets can now be created blank, without picking a template first** — mirrors the "start blank or from a template" choice Dashboards already had; a blank asset gets a name and notes only.
- **Every user's own contact is now permanently visible to their whole household and business team** — no separate "share my profile" step needed, and it's reachable from either workspace, not just the one it lives in. A new contact you create now defaults to shared with your household/team too, with a "keep this personal" option if you'd rather it stay private to you. Any contact can also be flipped to show up in your other workspace as well (one real record, not a copy) via a new toggle in the contact editor.
- **Admins can now link a new user account to an existing household contact when creating it**, instead of always starting that person's profile from scratch — picks up their existing contact info as their profile.
- **A small green/red dot now shows whether a household or team member is currently online**, on their contact card and in the contacts list — click their photo for exactly how long ago they were last seen (minutes for the first hour, hours for the first day, days after that).
- **Assets started without a template can now have their own custom fields** — a "Custom fields" section lets you add your own label/value pairs directly, no template required.
- **A personal contact can now be converted into a shared household/team contact**, from its edit screen — and a new bulk action on the Contacts page converts many at once, with a checklist to include or exclude specific ones (defaults to everything selected).
- **A blank asset's custom fields can now be typed, not just plain text** — pick from the same six field types (text, number, date, yes/no, dropdown, contact) the admin Template editor uses, right on the asset itself. A new "Save as template" button turns those fields into a real, reusable template and switches the asset over to using it.
- **Core Values on a contact are now pill entries** you add one at a time, instead of a single field you had to comma-separate by hand.
- **Career history can now include a past role added directly**, with its own start and end dates, not just by ending your current role and starting a new one — past roles can also be edited after the fact, and the list now sorts with the most recent past role first.
- **Your own profile's sensitive sections can now be hidden from your household or team**, section by section — Values & Principles, Family, Career, Address, Personal, and Priorities each get their own "Hide from others" toggle, visible only to you and settable only by you.
- **Dashboard blocks can now have their card background and header toggled on or off**, individually, from the block's own config panel — both default on. The AI can also set these when building or editing a dashboard on your behalf.
- **A dashboard can now be flagged to show up in both your personal and business workspaces**, instead of only the one it was created in — a "Also show in my [other workspace] workspace" toggle in Dashboard Settings, for anyone with both workspaces. Off by default, so nothing changes unless you turn it on for a specific dashboard.
- **Reopening the Dashboard module now returns you to whichever dashboard you had open last**, as long as it's been less than 30 minutes — switching back and forth between dashboards (or workspaces) no longer resets you to the default every time.
- **You can now pin your favorite modules to the desktop sidebar**, the same way mobile already lets you pin shortcuts to its bottom bar — same settings screen, same list, just also shown on desktop now.
- **Household and Team can now connect a joint/family bank account directly to the pool** — Settings → Admin Settings → Household/Team → Bank Connections → "Connect a joint family account". This is a real SimpleFIN connection owned by the pool itself, not tied to any one member's own connection, for accounts that genuinely aren't one person's. Admin-only to set up (no request/approve handshake needed), with the same connect/reveal/sync/disconnect controls and account-mapping UI members already get for their own connections — feeding straight into this pool's own books. Included in the regular background sync alongside every member's own connection.
- **Finance now has a real Transfer type**, alongside Expense and Income. Moving money between two books — including between your personal and business books, if you have both — no longer has to be logged as a fake expense in one and a fake income in the other; pick "Transfer," then a source book/account and a destination book/account (same currency required — no FX conversion yet), and both sides are created together and stay linked as one unit. A transfer shows with a ⇄ badge and the other side's book/account name instead of a category, is edited or deleted as one unit from either side, and — the actual point of the feature — never counts as income or expense in Monthly Reports, P&L, or budget spent-so-far totals, so moving money between your own books no longer inflates either number. Editing or deleting one side directly, outside the Transfer flow, is blocked to keep both sides in sync. Same-book transfers between two of your own accounts work the same way.
- **Contacts now sorts alphabetically by name with an A-Z jump strip** beside the list, making a long contact list much faster to search. **Company contacts now show different fields than person contacts** — no more gender, pronouns, or career history on a business card. Companies get Locations (one or more addresses) and Hours (open/close per day of the week) instead; the "Family" section is relabeled "Affiliated People" for a company and drops the marital-status/pets fields (the link-a-related-contact feature itself still works the same for both). Your own profile can no longer be switched to a company, through the edit form or a direct API call — it stays a person. **Company contacts can now have their own custom fields, too** — Settings → Admin Settings → Contact Fields is a new screen for defining extra contact fields (previously only reachable through the API, with no in-app way to create one), and each field can be scoped to show on person contacts, company contacts, or both.
- **AI Chat now runs in the background and supports real multiple conversations.** Sending a message no longer blocks the screen — the reply is saved the moment it's ready regardless of whether you're still watching, and you get a notification either when it finishes or when it needs your approval. The "Chats" button now opens straight into a conversation on click (no more preview-then-Continue step), and each row shows a live dot for one still generating and a bolder unread mark for one that finished or needs input while you were elsewhere. Switching to a different conversation — or starting a brand new one — no longer waits on whatever the previous one was doing; both keep working independently. Notification bell taps land you straight in the right conversation.
- **Dashboard blocks can now have their own buttons.** Add one or more small buttons directly onto a Tasks, Assets, Contacts, Notes, or Events block instead of cluttering the dashboard with separate standalone action blocks for every single action — an "Open" button per row jumps straight to that record, and task/asset blocks also offer one-click status buttons (Mark Done/Pending/Skipped, Archive/Unarchive). Configure them from the same block-edit panel every other block setting already uses. New **Contacts List** block type, for a plain list of your visible contacts — there wasn't one before. The Tasks dashboard blocks (Top 3 Tasks, Due Today) also gained a "Sort by" option (Priority, Date/Time, Alphabetical), matching the standalone Tasks page.
- **Finance now remembers the last book you had open**, per workspace, so reopening Finance takes you back to where you left off instead of always defaulting to the first book. A `?book=` link (from a notification, for example) still always wins.
- **The AI can now see where every block on a dashboard actually sits, and move or resize an existing one accordingly** — ask it to make something bigger, move something out of the way, or tidy up the layout, and it can now do that directly instead of only ever adding blocks to the bottom. New blocks still always stack at the bottom by default.
- **AI Chat notifications are now quieter when you're already watching.** A conversation that finishes or needs your input no longer also pings/badges you if you're still sitting right there looking at it — the notification only fires once you've actually stepped away.

### Changed

- **The Settings screen's Shortcuts row is no longer mobile-only** — since it now also configures the new desktop sidebar pins, it shows on every screen size.
- **Frontend build tooling modernized: ESLint 8 → 9 (flat config) and Vite 5.4 → 8.** No user-visible behavior change, but closes a real gap: CI's lint step (`eslint src/`, no `--ext` flag) had been silently checking only the project's 6 `.js` files and skipping all 92 `.jsx` files — effectively the entire React component tree — since ESLint 8's directory default only walks `.js` unless told otherwise. Flat config (required by ESLint 9+) matches files by explicit glob instead, which fixes this as a side effect of the migration. Fixing it for real surfaced 64 previously-invisible issues (mostly unescaped quote characters in JSX text, a few real dead-code/stale-comment cleanups, and some deliberately-scoped `useEffect` dependency arrays now documented inline); all fixed or, where blindly "fixing" a dependency array risked changing real behavior (e.g. an intentional mount-only fetch), left as-is with an explanatory suppressing comment. `react/prop-types` is now explicitly off — never adopted anywhere in this codebase's ~90 components, an established convention rather than oversight. `launch.sh` now checks the actual Node version (not just that `node` exists) before building, since Vite 8 requires Node 20.19+/22.12+.
- **Tasks no longer groups tasks by category with a header and gap above each group** — every task (including ones assigned to you from a shared pool) now sits in one flat, ranked list. A new "Sort by" control above the list switches between Priority score (default), Date/Time, and Alphabetical; your choice is remembered. Priority mode now genuinely ranks every task against every other one regardless of category — a High-priority Family task correctly outranks a Medium-priority Religion task instead of the two only ever being compared within their own category group.

### Fixed

- **An AI Chat message could be lost if you navigated away within 5-10 seconds of sending it.** The user's message was only written to the saved conversation *after* the AI's reply finished — if the request failed or you left too soon, it was never archived at all. It's now saved to the conversation the instant it's sent, before the AI is even asked to respond.
- **The dashboard block-button color picker was unreadable** — a dropdown showing color names crowded out the button-label field next to it in an already-narrow row. Replaced with a small color swatch that opens a compact picker, freeing the label field back up to its full width.
- **The "Thinking…" indicator in AI Chat disappeared if you reloaded the page (or reopened the conversation) while the AI was still working**, even though it genuinely was still working — the indicator only ever lived in that browser tab's own memory, with nothing to bring it back on reload. Reopening a conversation that's still running now shows it again and updates automatically once the reply is ready.
- **A blank (no-template) Asset couldn't be saved again after creation** — any edit failed with a confusing "Template not found" error, because the backend couldn't tell "no template at all" apart from "the template used to exist and was deleted." Fixed as part of adding custom fields to blank assets above.
- **There was no way to delete a contact anywhere in the app** — the delete function always worked correctly on the backend, but no button anywhere in the interface was ever wired up to call it. Added to the contact editor, with the same permission rule Assets already uses: you can delete your own contacts, but a shared household/team contact needs an admin.
- **The online/offline dot could stay wrong for as long as the Contacts page was left open.** It read correctly the moment the page loaded, but Contacts never refreshed itself afterward, so it could keep showing someone as offline well after they came back online. Contacts now quietly refreshes itself every minute while the tab is visible, the same way the Dashboard already does.
- **The last-seen popover could open half off-screen** — it anchored from the photo's right edge, running off the left side of the window for contacts near the left of the list. It now opens toward the right instead.
- **The last-seen popover could still be partially hidden behind the contact below it in the list**, even after the previous fix — a background blur effect on every contact row was quietly creating its own stacking layer, so the row underneath could paint over the popover regardless of which side it opened on. Fixed by raising the open row above its neighbors while its popover is showing.
- **Dashboard block buttons didn't consistently line up on the right side** — some did, some sat flush left, depending on which block type. Buttons now always align to the right, everywhere.
- **The Top 3 Tasks dashboard block's buttons could still sit flush left**, even after the fix above — a different, second cause specific to that one block's row layout. Now aligns right like every other block.
- **Opening the Dashboard module showed a "Dashboard not found" error the very first time, every time** (not when picking any other dashboard afterward) — a loading bug caused the page to check for a dashboard twice in a row, and the second check could run before the URL had settled. Fixed.
- **Switching workspaces while a dashboard was open could leave the previous workspace's dashboard on screen**, or fail to load a valid one for the new workspace, instead of reliably loading the right dashboard (or the default) for wherever you just switched to.
- **Typing in the "Add core value" field, or entering options in an Assets blank custom field, zoomed the page in slightly** on mobile — an iOS quirk triggered by that input rendering a touch too small. Fixed, along with two other inputs found to have the same issue while checking.
- **A blank asset's custom fields didn't show up anywhere outside of edit mode** — they saved correctly and the editor showed them fine, but the read-first view never displayed them at all, including any contact-type field's name or its quick status control.
- **A team dashboard created by asking the AI in chat immediately showed "Dashboard not found," including for whoever just created it** — found while investigating the issue above; the AI's dashboard-creation tool was saving a team dashboard to the wrong internal location. Never affected household dashboards, or anything created through the Dashboard page itself.
- **A newly created custom feature role (Settings → Admin Settings → Users & Roles → Role Definitions) could fail to save further changes or assign to a user right after creation.** Role names are stored lowercased and trimmed (e.g. "Cleaner" is stored as "cleaner"), but editing, deleting, or assigning the role using the as-typed casing shortly after creating it was rejected as "not found." Role lookups are now case/whitespace-normalized everywhere a role name is used, and the Role Definitions page uses the server's saved name instead of its own local copy.
- **Tasks and Goals due today could show a red "OVERDUE" badge hours before they were actually due** — as early as 7 PM local time (6 PM in winter), not midnight. The badge compared each task's due date against a "today" computed from the browser's UTC clock instead of local time, so it silently rolled over to tomorrow's date partway through the evening for anyone west of UTC. Now uses the same locally-computed date the rest of the page already used correctly.
- **`GET /finance/networth` no longer blends balances from books in different currencies into one meaningless total.** A user with both a USD book and a EUR book previously got a single summed number with no currency attached; the response now reports a total per currency (`totals_by_currency`) instead. Not currently surfaced in any UI (no Dashboard block reads this endpoint yet), so this only affects direct API/automation callers today.
- **The Notes "···" menu (rename/move/share/archive/delete) no longer opens off to the side of the sidebar** — it now opens centered on screen (a bottom sheet on mobile), matching every other menu/dialog in the app. Every other Notes dialog (new note/folder, rename, move, delete, share) was also moved off Notes' own one-off popup style onto the same app-wide dialog style everything else already uses, so Notes now looks and behaves consistently with the rest of the app.
- **The AI chat agent can now see and work with notes shared with you** — from another person or a household/team pool — not just your own. It previously could only find, read, edit, or create notes in your own personal notes, so asking it for help with a shared note failed as if the note didn't exist. It now respects the same read/contribute/edit access levels a person gets on the Notes page: it can find and read anything shared with you, but only edits or deletes a note if your access level actually allows it, and says so plainly if it doesn't.
- **After the on-screen keyboard opened and closed, taps could land noticeably above whatever you were actually trying to tap** — the page content visually snapped back to its normal position, but the browser's touch/scroll coordinates stayed mapped to the keyboard-open layout. The page now resizes instead of just panning when the keyboard opens, plus a backstop that forces the scroll position back when the keyboard closes. Could not be verified on a real device in this environment — flagged for on-device confirmation.
- **Attachment images now open in a full-screen viewer instead of a new browser tab** — both on an asset's own page and in the dashboard's Documents block (one shared component, one fix covers both). Other file types (PDFs, etc.) still open in a new tab as before. The viewer now also opens truly centered and full-screen (it previously got trapped inside its own small thumbnail card on some pages, and a square/non-tall image sat in the bottom half of the screen on mobile).
- **AI Chat now actually reopens your last conversation** — including after switching between personal and business workspaces, which previously always landed on a blank new chat instead of that workspace's own last one.
- **A paused approval/question/plan card no longer disappears when you leave and come back to a conversation.** Reopening a chat that was waiting on you previously showed the AI's prompt text ("I need your approval to make these changes...") with no way to actually act on it — the Approve/Deny buttons, the question's answer options, and the plan's confirm/cancel were all gone, and the only way forward was starting over. They now reload correctly.
- **Fixed a real crash: approving a card in AI Chat could permanently break that conversation**, with every message afterward failing with an "unexpected role" error. Approving, declining, or answering a question silently corrupted the saved conversation the first time it happened; the very next time that conversation reloaded (switching workspaces and back, reopening the app), sending any further message in it failed outright. Both sides of the bug are fixed — new conversations are unaffected, and existing broken ones repair themselves the next time you send a message in them.
- **Fixed a second real crash: asking the AI to move or resize a dashboard block could crash the whole Chat page**, and once it did, that conversation crashed again every single time it reopened (including automatically, since Chat reopens your last conversation) — there was no way back into it except starting a new chat. The approval-preview card for a block move/resize had a bug that made it fail every time a position or size change was actually proposed. Also hardened AI messages generally against crashing on an empty reply (a turn that's a pure tool call with no accompanying text) instead of just rendering blank.
- **Finance transfers no longer auto-open the on-screen number keyboard when you switch to "Transfer"** — the Amount field's autofocus (intended for quickly typing an Expense/Income amount) was staying active and covering the book/account picker fields you actually needed next.
- **Deleting a Finance transfer between two accounts in the *same* book now actually removes both sides** — it previously only removed one, silently leaving the other behind. (A transfer between two *different* books already worked correctly.)
- **Push notification failures are now diagnosable instead of a generic crash.** A malformed or expired push subscription could previously escape as an unhandled server error with an opaque, misleading client-side message (worse on Safari specifically). `POST /push/test` now reliably returns its intended distinguishable error (400 vs 502) in every case, and any other unexpected server error now returns a real, readable message instead of a cryptic one.
- **Notes and Journal no longer zoom the whole page in when you tap into the editor on mobile** — you previously had to manually pinch back out to see the full screen again. The editor text was rendering slightly smaller than the size mobile Safari requires to avoid its automatic zoom-on-focus behavior.
- **The on-screen keyboard opening no longer causes a visible double-jump or a repeated auto-scroll-down.** Traced to a viewport setting change that was never actually released — reverted it and the extra correction code layered on top of it back to how keyboard handling worked before.

### Security

- **Two real bugs found and fixed while moving self-contacts into the shared household pool, both about who counts as "the owner" of a profile record.** A profile's private fields (health, schedule, finances, AI preferences) were always meant to be visible only to their own owner — that check used to compare the record's storage location to the viewer's name, which stopped working correctly once profiles moved into a shared pool location. Left alone, this would have made users unable to view or update their own private profile fields (a functionality bug), not a data leak to others — the protection against *other* household/team members seeing this data was never affected and has been directly verified with new tests, from both the household and business-team side.
- **Frontend dev-server advisory closed**: the Vite 5.4.x line couldn't reach a fix for a residual esbuild dev-server advisory (`GHSA-67mh-4wv8-2f99`) without a breaking major bump. Vite 8 closes it. Dev-server-only — production always served from the pre-built `dist/` — so real-world risk was already low.
- **Brain export no longer bundles the SimpleFIN bank-access URL.** `GET /user/export` zips a user's entire Brain folder, and a connected bank's read-only access URL lives inside it at `Finance/simplefin.json` — meaning a self-export let a user pull their own bank credential out through a side door, bypassing the admin-only-reveal design (normally rate-limited and only ever output by a dedicated admin endpoint). Excluded the same way `push_subscription.json` already was.
- **A user without business-workspace access could no longer self-serve unlock it by sending an `X-Workspace: business` header.** The header was only checked for being a literally valid value, never against the admin-controlled `workspaces` grant on the account. Impact was bounded to the user's own directory (never another user's data), but it bypassed a real admin-set boundary. Every endpoint that reads the workspace now gets the already-entitlement-checked value.
- **The server now refuses to start with `ALLOWED_ORIGINS` set to `"*"`** (previously just a log warning), matching the existing refuse-to-start behavior for a placeholder `SECRET_KEY`. A wildcard CORS origin combined with credentialed requests lets any website read authenticated API responses through a visiting user's browser. Local development can still opt in via `ALLOW_INSECURE_CORS=true`. **Note for self-hosters:** if your instance still has the old `ALLOWED_ORIGINS=*` default from before this security pass, it will refuse to start on the next restart/update until you set a real origin (or the escape hatch) — see `docker/.env.example`.
- **The `ALLOWED_ORIGINS=*` refuse-to-start guard above now fixes itself on affected instances instead of just going down.** `launch.sh` and `docker/update.sh` both auto-migrate a leftover `*` value to the real domain already on file in `Admin → Hosting` (`brain/hosting.json`'s `domain_url`) before starting/updating; if no domain is on file yet, they now print the actual cause and fix instead of a generic health-check timeout. Found the hard way: an existing instance relaunched for the first time since the guard above shipped and went down with no clear signal why. The auto-updater's existing rollback-on-failed-health-check already kept instances from actually going down mid-update, but silently re-installed the same old pre-hardening version forever rather than landing the real update — this closes that gap so updates actually land. One caveat: an instance already stuck in that rollback loop needs one manual `git pull && bash launch.sh` (or a one-line `docker/.env` edit) to break out, since the fix itself has to land before it can apply.
- **Fixed a real, demonstrated data-loss bug**: two concurrent requests updating the same user's tasks could silently lose one side's change (confirmed: 20 simultaneous updates against a test file landed as 1). `services/task_service.py`'s writes now go through a proper atomic read-modify-write helper instead of separate read-then-write calls with a race window between them.
- **Deleting a custom feature role now shows who's actually assigned it** ("1 user currently has it — Bob Worker") instead of a generic "users will fall back to member" message, so an admin isn't guessing at the blast radius before confirming.
- **`react-router-dom` bumped 6 → 7 (`^7.18.2`), closing a moderate `npm audit` finding** (open redirect via a backslash-prefixed path in `<Link>`/`useNavigate`, range `6.0.0–7.17.0`). Checked whether this app actually has a reachable path to it: every dynamic navigation target in the codebase is built from an internal template (record ids, route paths) or literal string, never an attacker-controlled full URL or raw redirect query param, so there was no live open-redirect surface here — this closes the audit finding rather than a working exploit. The app only uses React Router's stable declarative API (`BrowserRouter`/`Routes`/`Route`/`Link`/`useNavigate`/`useSearchParams`/`useLocation`/`useParams`) and none of v7's data/framework-mode APIs, so the upgrade needed no route or navigation code changes.
- **Web Push notifications get better diagnostics.** Investigating a report of push notifications not arriving found that Web Push was already fully implemented and already firing for nearly every notification type — not missing. The default VAPID contact address is a placeholder, not a real one, which some push services may reject or deprioritize; it's now a documented, configurable `VAPID_SUBJECT` setting. `POST /push/test`'s error message now distinguishes "no subscription on file" from "a subscription exists but the send itself failed," instead of one generic message that made real diagnosis impossible without server log access.

---

## [0.5.0] — 2026-08-10

### Changed

- **AI Chat has a sleeker, clearer look.** Assistant replies now render real formatting — bold, italic, inline code, code blocks, headings, lists, and links — instead of showing raw markdown symbols. The message box auto-grows as you type instead of staying a single line (Enter sends, Shift+Enter starts a new line). The three separate memory icons are now one "Memory" pill that opens a popup with the short-term/long-term memory links and the cross-workspace toggle, each with a short description. The mode selector, usage badge, Memory pill, and message box now sit together in one bordered composer instead of a loose row of controls. Pending-approval cards now look different depending on what they're asking instead of one orange treatment for everything: a clarifying question is blue, a dashboard-change preview is neutral, and an actual proposed change or plan stays orange. New messages and cards fade in, and the "thinking" indicator is now a shimmering label instead of three bouncing dots.
- **Profile is no longer a separate form — it's your own Contact.** Every user now has one self-contact (marked as "yours," pinned to the top of your Contacts list labeled "ME") that IS their profile: the same read-first card every other contact uses, with an Edit button instead of an always-open form. It's a single record shared across both personal and business workspaces (the one place Contacts intentionally isn't split per workspace), except Life Priorities, which still has its own personal/business lists. Health, finances, and AI-preference fields on your profile are always private — they never become visible to anyone you share your contact with, no matter what access level you grant, and nobody but you can ever be granted edit access to your own contact at all (others can still be given read/contribute access to see basic info or log interactions). The embedded Goals list and the "Big Long-term Goal"/"Savings Goal" text fields are gone from Profile (Goals was always redundant there — use the Goals page). Family fields (`partner`/`children`) are now real linked contacts instead of free text, shown on both sides of the link. Your own profile now opens as a full page (there's a lot more on it than a typical contact); everyone else's contact — including a self-contact someone shared with you — still opens in the compact card. Existing profile data is migrated automatically on next update; nothing is deleted.
- **Every contact — not just your own — now has a compact, easy-to-read profile card** with an Edit button, instead of the previous plain field list. Contacts can now be filtered to just people or just companies.
- **Work & Career is now a real resume**, not a handful of flat fields — add a role with employer (pick an existing company contact or create one), industry, education level, years of experience, and skills; "Archive this role & start a new one" closes it out with an end date and opens a fresh current role, keeping your past roles listed below.
- **Height, weight, and blood type are now pickers** instead of free text — height supports feet/inches or centimeters, weight supports pounds or kilograms, and blood type is a fixed list. Daily Routine's four time fields are now real time pickers, and Work Hours is a start/end pair.
- **Contacts and your profile can now have a photo**, shown at the top of the card in place of the default icon. Added a Gender field (male/female) that also picks a more specific default icon when no photo is set.
- **Phone numbers now support a country code and extension**, and multiple numbers per contact format themselves as you type. Emails are now validated — an invalid address won't save.
- **Journal redesigned to match Chat's layout**: the page itself no longer scrolls — only the entry text box does, so the date navigator and Save button stay fixed on screen instead of drifting off with a long entry. The date navigator, editor, and Save button are now one seamless panel instead of separate boxes with gaps between them. "History" now opens as a slide-in panel (matching Chat's saved-chats drawer) instead of an inline list that pushed the rest of the page down.

- **Settings and Admin merged into one drill-down menu — the standalone Admin page is gone.** Settings is now a menu of icon+label rows (Profile, Appearance, Notifications, Shortcuts, Account, and an admin-only "Admin Settings" row); every row opens its own dedicated page instead of an always-expanded card. Admin Settings is the same pattern one level deeper: Users & Roles, AI, General, Team, Household, Hosting — each its own page, reorganized by the part of the app they configure rather than by setting type. Users & Roles drills further: tap a user for their own full page (role, feature role, workspace access, pool-management grants, module overrides, and their bank connection), or open Role Definitions for the custom feature-role editor. The `/admin` and `/admin/ai-usage` routes are removed with no redirect — bookmarks to them will land on the dashboard; use Settings → Admin Settings instead.
- **Session length is now a single instance-wide setting, not a per-user choice.** Admins set it once in Settings → Admin Settings → General; it applies to every login going forward (existing sessions are unaffected). The per-user session-length picker in Settings is gone, along with the `PATCH /auth/session` endpoint.
- **Team and Household admin pages show a read-only bank-connections summary** — which members currently have a SimpleFIN account mapped into that pool's books — plus a "coming soon" section for connecting a business/joint account directly to the pool (not tied to any one member's own connection). That direct pool-level connection is UI-only for now; the backend for it is tracked as a follow-up.

### Added

- **The AI can now build and manage your Dashboards directly from chat** — create a dashboard, add/update/remove blocks, and create or edit dashboard templates, using the exact same search-based pickers and grid rules the Dashboard page itself uses. Changing a template shared instance-wide always comes with a plain-language warning stated in the chat, since every dashboard built from it updates immediately. When the AI proposes adding or changing a dashboard block, you now see a live preview of your actual dashboard with the change applied, right in the chat, before you approve it.
- **The AI can now ask you a clarifying multiple-choice question mid-conversation** instead of guessing when something's ambiguous — pick one or more options right in the chat and it continues from your answer.
- **Approving (or declining) an AI-proposed change is now guaranteed to do exactly what was shown** — previously, clicking Approve re-asked the AI to decide what to do from scratch, which could occasionally differ from what was actually reviewed. The same fix applies to confirming a proposed plan in Plan mode.
- **Custom Dashboards** — the fixed Dashboard page is replaced with an unlimited, build-it-yourself dashboard system. Create as many dashboards as you want, each a freeform grid (desktop) of blocks pulling live data from almost every module: tasks, goals, streaks, Smart Home, Household/Team, Calendar, Finance, Contacts, Assets, Notes, Journal, Automations, and your own AI usage/recent activity — plus plain text, links, and headings for organizing the layout. The grid is fine-grained — place a block at almost any point and resize it in small increments, including snug side-by-side with another block, without other blocks jumping around when you drop or resize one. Linking a block to a specific task, contact, asset, calendar event, finance book, note, or automation workflow is done by searching and picking it from a real list, never by typing an internal ID — and a block's link can be changed later from its own "✎" edit button without deleting and re-adding it. Share a dashboard with another person or your household/team pool at read, contribute, or edit level; an optional owner-only toggle lets you share the underlying data too, so someone you've shared with sees exactly what you'd see — never more. Your existing dashboard becomes your first "Home" dashboard automatically; your last remaining dashboard in a workspace can't be deleted, so there's always a landing page. "Referenced by" jump-links back from other modules, admin-only usage-analytics blocks, and external data sources (weather, RSS, etc.) are still on the way. A "⚙ Settings" button while editing now consolidates renaming a dashboard, changing its icon, sharing, setting it as default, and deleting it in one place — previously a loose row of buttons that could overflow awkwardly on narrow phone screens. The block resize handle is also now a clearly visible accent-colored corner mark instead of a barely-visible default icon. Sharing a dashboard now offers a real dropdown of household/team members and roles instead of a plain text box, matching every other module's sharing UI. Fixed a real bug where the dashboard grid could get stuck using a narrow 2-column mobile layout on a normal desktop window instead of the intended fine-grained grid. **Dashboard editing — including drag and resize — now works fully on mobile**, with its own independent block arrangement from desktop (the same dashboard can look different, on purpose, on a phone vs. a laptop). Two new block types: **Navigate To…** (a button that jumps to any page — including a specific section or tab within Finance, Automations, or Settings — or a specific task/contact/asset/event/note/finance book/dashboard) and **Status/Archive Action** (a one-click button that marks a task done/pending/skipped, updates a contact's gender or marital status, or archives/unarchives an asset or sets one of its own fields) — every option in both is picked from a real list, never typed, and a custom button label you type now actually shows up on the button. Both now render as a small standalone pill button with no card or label around it, so several fit edge-to-edge in a small space. **Moving a block on mobile now requires a brief press-and-hold before it starts following your finger** — a quick swipe over a block scrolls the page like normal instead of grabbing it, matching how the resize handle already worked. **Removing a block now asks you to confirm first**, instead of deleting it the instant you tap "✕". **Every block's own name/icon label is now edit-mode only** — dashboards look cleaner in normal view, with the label reappearing only while you're arranging things. The Documents/Attachments block now shows real image thumbnails and clickable file previews instead of a plain filename list. A few record-linked block names were tweaked to say where their data actually comes from (e.g. "Contact's Deals", "Asset's Linked Contact"). **Dashboard Templates have arrived** — build a reusable block set once (optionally tied to "a contact" or "an asset" as its subject, e.g. one dashboard template per client), then create as many dashboards from it as you need; editing the template's blocks updates every dashboard made from it automatically, while each dashboard's own layout (position/size) stays yours to arrange independently. Templates are entirely optional, not a requirement to make a dashboard, and mirror Assets' own template system: admins manage global templates for everyone, and anyone can also build and share their own personal ones. A "Detach from template" option lets any dashboard become fully independent later if you need to customize it beyond what the template allows. The dashboard switcher and the "Navigate To…" button's dashboard picker both now group dashboards by their template — handy once you have a large number of them, e.g. many per-client dashboards — with an "Other" section for dashboards not made from a template. **A dashboard with a subject now shows who or what it's about** — an identity banner with a photo/icon and name sits above the blocks automatically. **Blocks now look like what they actually are** instead of every single one being an identical box — a plain list of items no longer sits inside its own bordered card. A new **Collection** block shows a whole list (or a status-grouped board) of records at once — any asset template, optionally narrowed to just the ones linked to the dashboard's own contact — with a one-click status control per item wherever the template has a status-style field, and a Count-only mode for a simple "how many" tile. "+ Add Block" now has a search box so the growing catalog stays easy to scan.
- **AI usage counter + caps** — Settings → Admin Settings → AI shows instance-wide, personal, and business AI usage (messages + input/output tokens), plus a per-user table with each user's live status. Admins can set a global default message/token limit (with per-user overrides) and, per user, pick a cap period (daily/weekly/monthly) and a mode: **off** (unlimited, the default), **soft** (warns, requires an explicit "Continue anyway?" confirmation in Chat once over), or **hard** (blocks the AI outright until the next period or a raised limit). A live usage-percentage badge also appears in the Chat toolbar. Automation (n8n) AI usage is not tracked — it's architecturally invisible to the backend when a workflow holds its own provider credential.
- **Notes can now be archived** — a "Show archived" toggle and Archive/Unarchive action, matching Assets/Finance/Contacts (the one module that didn't have this yet). Archiving a folder cascades to everything inside it (same rule as sharing a folder) and is purely organizational — it has no effect on delete permissions.
- **Deleting a user with shared items now opens a review page instead of a blind confirm.** If the user owns anything already shared with someone else (an Asset tree, Finance book, Contact, or shared Notes folder), Settings → Admin Settings → Users & Roles → a user → Delete User now opens a review page listing every such item; the admin must choose, per item, to transfer it to another user, transfer it to the workspace's household/team pool, or delete it outright, before the account can actually be removed. Existing shares to other people survive a transfer unchanged; transferring to a pool converts those shares into the equivalent pool-contributor grants so they keep working. A read-only section also shows what the departing user will separately lose access to elsewhere. Users with nothing shared still delete instantly, same as before.

### Fixed

- **Adding, editing, or removing a Dashboard block no longer kicks you out of Edit mode.** Previously, every single addition silently returned you to view mode, hiding the toolbar and every block's edit/remove buttons until you clicked "Edit Dashboard" again.
- **The bottom of most pages was hidden behind the mobile footer nav** — nearly every Settings page (and Assets, Automations, Finance, Goals, Help, Home, Team, and the Brain file list) was missing the bottom clearance that Contacts and a few other pages already had. Also hardened the app against the whole page scrolling as one block instead of just the content area — the app shell (sidebar, header, footer) should now stay locked in place no matter what, on every page.
- **The file editor (Brain) and note editor (Notes) could grow taller than their allotted space on mobile**, which could push their own scrolling out of the intended container. Both now size correctly.
- **The new Custom Dashboards page was missing the same mobile bottom clearance** other pages have.
- **Admins couldn't edit, rename, move, share, or delete Notes shared into the household/team pool** — the note/folder context menu treated any pool item the same as a note someone personally shared with you, hiding every management action and offering only "Leave" (which doesn't apply to pool items). Admins can now manage pool notes the same way they already could pool Assets, Finance books, and Contacts.
- **Deleting a user could leave dangling references to them in other people's/pools' share lists and stale derived share-index caches.** The Brain folder itself was already fully removed on delete, but their name could linger in other users' `shared_with`/`contributors`/`hidden_from` entries indefinitely. Deletion now always scrubs every reference to the departing user from every other store as part of the same operation.
- **The last contact in the list was hidden behind the mobile footer nav.** Added bottom clearance so it's always fully visible.
- **The contact editor scrolled sideways.** A single modal-wide fix (no element inside a modal can force horizontal scroll anymore).
- **Linking an affiliated contact ("+ Link") silently did nothing until you closed and reopened the editor.** The link was actually saved immediately — the new pill just failed to appear, so it looked like you had to save all your other edits and go back in to add another one. Fixed.
- **Your own full-page profile and a contact's full-page edit view could hide their own Save/Cancel buttons behind the mobile footer nav**, requiring a manual scroll to reach them. Added the same bottom clearance the contact list already had.
- **Contact photos didn't show up in the Contacts list** — only in the full detail view. They now display everywhere a contact appears.
- **Weight entered in pounds was saved as if it were kilograms** (e.g. entering 155 lbs displayed back as 342 lbs) — the weight field always stores kilograms internally and converts for display, but the editor wasn't converting your typed number into kilograms first when "lbs" was selected. Fixed; if you entered a weight before this fix, open your profile's Edit page and re-enter it once to correct the stored value.
- **Weight drifted by a pound or two on round-trip** (155 lbs would come back as 154) — height/weight conversions were rounded to a whole number on both save and display, and rounding twice compounds. Weight now keeps 1 decimal place throughout.
- **The bottom of Tasks, AI Chat, Journal, Calendar, and Household was hidden behind the mobile footer nav** — the same gap already fixed on Contacts. Each now has the same bottom clearance.
- **On the installed iPhone app, the entire screen (including the top header) could scroll as one block instead of staying put while only a page's own content scrolled** — a long-documented iOS quirk where hiding page overflow isn't always enough to stop the whole screen from dragging. Locked the app shell down so only the intended content area moves.

## [0.4.4] — 2026-07-30

### Fixed

- **Mobile footer nav floating above the true screen bottom on the installed PWA (regular browser tab was always fine)** — four earlier attempts fixed the layout's height-resolution chain, moved the footer to `position: fixed`, and moved it outside every `overflow: hidden` ancestor including `body`; all four verified clean in Chromium and still failed on-device. The actual cause: standalone iOS PWAs (not regular Safari tabs) have a documented WebKit bug where the page renders as if an invisible browser toolbar is still pushing content upward, shorting the bottom of the page by roughly the top safe-area amount — confirmed by testing the same URL in a plain browser tab, where it rendered correctly. `html` now reserves deliberately-oversized `min-height` (100% plus the top safe-area inset) so that phantom shift has somewhere to go instead of shorting the real content
- **Custom background gradient/photo didn't reach the same area** — `body` had `background-attachment: fixed`, a well-known unreliable property on iOS Safari; it served no purpose anyway since `body` never scrolls. Removed, so the chosen background now paints consistently instead of falling back to the plain light/dark background color in some regions

## [0.4.3] — 2026-07-20

### Changed

- **Updates are now atomic: instances install exactly the published release** — the updater previously fetched the tip of `master`, so commits pushed after a release (including half-finished work toward the next one) silently shipped to anyone updating, while the app still reported the release's version number. The updater now asks GitHub for the latest published release and installs exactly the commit its tag points at — work landing on `master` between releases never reaches instances until the next release is published. Dev boxes that *want* to track `master` can set `UPDATE_CHANNEL=edge` in `docker/.env`
- **Never updates backwards** — if an instance is already ahead of the latest release (e.g. a dev box that tracked `master`), the updater treats it as up to date instead of attempting a downgrade

## [0.4.2] — 2026-07-20

### Fixed

- **The updater can no longer report "Update successful" without actually updating** — if `git fetch` failed (e.g. the host clone's SSH remote had no key the update cron could use), the updater silently rebuilt the code it already had and re-recorded the old version as a successful update, leaving Admin → Updates claiming the old version was installed with the new one still "available". A failed fetch now aborts the update immediately with a clear `fetch-failed` status and a log hint about switching the host clone to the public HTTPS remote
- **The recorded version now self-heals** — if a past update deployed new code but died (or failed) before recording the new version, every later check would report "already up to date" while showing the old version forever; the updater now detects the mismatch and re-stamps the running version once the app is confirmed healthy
- **Version recording is verified and loud** — the write to `installed_version.json` is read back and any failure is logged prominently (new `success-stamp-failed` status) instead of being silently swallowed; it also no longer requires `python3` on the host
- **Admin → Updates surfaces every failure** — the card now shows a clear banner for any unsuccessful update result (fetch failed, fast-forward refused, version-record failure, unhealthy rollback), not just automatic rollbacks
- **The updater falls back to HTTPS when an SSH fetch fails** — if the host clone's `git@github.com:` remote can't authenticate (typically because the update cron runs as a different user than the one holding the SSH key, e.g. after a `sudo launch.sh`), the updater now retries the same repository over public HTTPS (no credentials needed) and continues, instead of stranding the instance; the log still recommends fixing the remote permanently. Forks are respected — the fallback URL is derived from the configured remote, never hardcoded

## [0.4.1] — 2026-07-20

### Fixed

- **Mobile footer nav no longer sits above the true screen bottom** — on iOS/PWA the layout's `100dvh` height could stop short of the real screen edge, exposing a strip of the page background below the nav; the root layout now resolves its height through an explicit `height: 100%` chain instead of `dvh`
- **Finance's "+ New book" button is reachable on mobile** — it used to sit in a header button row that overflowed off-screen on narrow viewports; it now also appears beside the Finance title on mobile, while desktop keeps the original layout
- **Saved-chats drawer header no longer hidden behind the notch** — the "Chats" panel in AI Chat now respects the device's top safe-area inset, matching the fix already applied to the main app header

*Note: the notification-channel rotation and optional ntfy publisher auth documented under [0.4.0] below landed on `master` a few hours after the `v0.4.0` tag was cut, so instances updating by tag receive them with this release.*

## [0.4.0] — 2026-07-19

### Added

**Link your deals, assets, and money together**
- **Link assets to a deal** — every deal row in Contacts now has a 🔗 panel: attach the assets a job involves (the client's property, equipment used), see them at a glance, and get a running total of the linked assets' finance activity
- **Tag transactions with an asset** — the transaction form gets an optional "Linked asset" picker, and every asset's page now shows a **Finance activity** section with **income, expenses, and net** for that asset, across every book you can see
- **Create an invoice straight from a Won deal** — the 🧾 button now opens Finance with the invoice pre-filled (the deal's contact as the client, the deal value as a line item); you pick the book, review, and save — the invoice remembers which deal it bills
- **A deal can bill multiple invoices** — deposits, progress billing, final invoices all show under the deal, with a **Job P&L**: invoiced, collected, expenses from the linked assets, and net job profit
- **Change invoice status freely** — a status dropdown (draft/sent/paid/void) on the invoice and in the list replaces the one-way buttons; full payments still auto-mark paid
- **Finish payment transactions on the spot** — recording a payment that logs a ledger transaction now opens that transaction immediately so you can set category, asset, and notes without hunting for it
- **Everything links back** — invoices show the deal (and its assets) they came from; transactions show "from invoice / deal" chips; asset pages, deals, and invoices all click through to each other
- **Contacts on assets** — asset templates get a "contact" field type (pick a person/company from your CRM); the contact's page gains a **References** section showing every asset, invoice, and dollar tied to them, plus per-deal job profit

**In-app Security & Privacy help**
- A new **Help → Security & Privacy** section explains, in plain language *and* technical detail, how your account and data are protected — password hashing, login lockout, data isolation, session cookies, headers, and self-host hardening — plus two new FAQ entries ("Is my data private?" and "Why am I getting 'too many attempts'?")

**Rotate your notification channel**
- Settings → Notifications now shows when your ntfy channel was last rotated and gives you a **Rotate channel** button — regenerates the ID immediately if you ever think it's leaked, no need to touch a config file. LogCore also reminds you here once a channel is over 30 days old

### Fixed

- **What's-New broadcast now fires after in-place updates** — `update.sh` stamps the installed version only after the restarted app passes its health check, so the boot-time announce saw the old version and stayed silent. The scheduler now re-checks 3 minutes after boot and during the daily update check
- **Release tags with a capital V are parsed correctly** (`V0.3.0` previously broke version comparison, hiding updates)
- **Updates card ↺ now really checks** — the refresh button hits a new cache-busting endpoint (`POST /update/check`) instead of re-reading the 4-hour cache, so a fresh release is visible immediately

### Security

- **Login brute-force hardening** — the programmatic token endpoint (`POST /auth/token`) is now rate-limited just like the browser login, and both share one attempt budget so they can't be combined to double the allowance
- **Account lockout** — after 10 failed attempts against one account within 15 minutes, further logins for that account are temporarily refused (HTTP 429) until the old failures age out. This stops distributed credential-stuffing — many IPs each trying a few passwords against one account — that the per-IP rate limit alone misses. The lock is temporary and only counts genuine failed attempts (attempts made while already locked don't extend it), so it can't be used to lock a victim out permanently
- **Constant-time login** — an unknown email now takes the same time to reject as a known one, closing a timing side-channel that could reveal which addresses have accounts
- **Automation Inbox links are scheme-checked** — inbox items may only carry `http(s)` links; a `javascript:`/`data:` URL is now rejected on the way in (and defused in the UI), removing a stored-XSS path a leaked automation token could otherwise use against a reviewing admin
- **Stronger security headers** — responses now send `Strict-Transport-Security` (over HTTPS) and a restrictive `Permissions-Policy`
- **Dependency updates** — `python-jose` → 3.4.0 (algorithm-confusion / JWE advisories) and `python-multipart` → 0.0.18 (multipart-parsing ReDoS); AI/Docker SDK deps gained upper bounds for reproducible installs
- **Scoped automation secret sync** — when Infisical is enabled, only n8n-scoped secrets are written into the n8n container's environment instead of the whole vault (extend via `N8N_ENV_ALLOWLIST`)
- **Backups can be encrypted** — `docker/backup.sh` now supports opt-in GPG encryption (`BACKUP_GPG_RECIPIENT` or `BACKUP_PASSPHRASE`), restricts backup file permissions, and warns that unencrypted archives are secret-grade
- **Automation asset export locked down** — the automation API's asset *read* endpoint now only serves the shared `_team`/`_household` pools, not an arbitrary named user, so a leaked automation token can no longer dump any individual's entire asset store (writes still target a specific user, as before)
- **Content-Security-Policy added** — the app now ships a CSP (`script-src 'self'`, tight defaults, Google Fonts allow-listed) so any future injected script is contained; the one inline script was moved into the bundle to keep the policy strict
- **Refuses to start with an insecure signing key** — a deploy left on the default/empty `SECRET_KEY` (which would let anyone forge an admin token) now fails fast instead of running silently; set a real key (the installer generates one) or `ALLOW_INSECURE_SECRET_KEY=true` for local dev
- **Secure-by-default installer** — fresh installs now default to `COOKIE_SECURE=true` and no wildcard CORS; opt into LAN/plain-HTTP mode explicitly (existing installs are unchanged)
- **Docker socket no longer exposed to the app** — the web app used to bind-mount the host Docker socket (an app compromise ≈ host root). It now reaches Docker through a locked-down `docker-socket-proxy` that permits only the container operations the updater/tunnel need and blocks everything else (exec, volumes, networks, …). **Re-run `launch.sh` on your next deploy so the new `socket-proxy` service starts.**
- **n8n and ntfy ports are now loopback-only** — published to `127.0.0.1` instead of all interfaces; reach the n8n UI via the tunnel or an SSH port-forward. Fresh installs also get strong random `N8N_API_KEY`/`N8N_ENCRYPTION_KEY` instead of shipped defaults
- **ntfy publishing can now require authentication** — if you give ntfy a public hostname (e.g. through the Cloudflare tunnel) for push notifications away from home, `launch.sh` provisions a dedicated publisher account and flips ntfy's default access to read-only: subscribing to your channel stays login-free, but publishing now requires the app's token, closing the open-publish spoofing risk that comes with any internet-reachable ntfy server
- **Pinned third-party images** — `cloudflared`, `ntfy`, `n8n`, and the socket-proxy are pinned to specific versions (no more silent `:latest` pulls), so builds are reproducible and roll-backable
- **Signed-update verification (opt-in)** — the in-place updater (`docker/update.sh`) now *fetches* a new release and verifies it **before** it touches the working tree: with `UPDATE_REQUIRE_SIGNATURE=true` it refuses to build any commit that isn't GPG-signed (commit or annotated tag) by a trusted key, and it fast-forwards only (no silent merge of divergent history). Defends the auto-updater against a compromised origin or MITM. Default off so unsigned deployments are unaffected
- **Vite updated to 5.4.x** — closes the Vite dev-server path-traversal advisories flagged in the audit (dev-tooling; production is served from the built bundle). The remaining esbuild dev-server advisory needs a future major (Vite 8) and is deferred
- **Documented the `--install-deps` bootstrap** — `launch.sh` now warns that `--install-deps` runs the vendors' `curl | sudo sh` scripts as root (trust-on-first-use) and points to the manual-install path for operators who'd rather not

## [0.3.1] — 2026-07-18

### Added

**Help section (with AI-readable guides)**
- New **Help** entry in the sidebar and mobile menu (below Settings) opening a full **Help & Guide** page: what every module does and how to use it, a searchable FAQ, and how to reach support
- Every module page gets an **ⓘ button** next to its title that jumps straight to that module's help section
- **The AI knows the help too** — ask "how do I use Finance?" in Chat and the assistant reads the same guide, answers, and links you to the right section; it also proactively points you to the right module for what you're trying to do
- **Search** the guide, filter to **only your modules**, or press **?** anywhere to open Help
- **Contact & support**: email support@logcoretech.com with pre-filled buttons for bug reports, feature requests, and feedback
- **First-run Getting Started checklist** on the Dashboard to help new users find their way (dismissible)
- **What's New broadcast**: after LogCore updates, every user gets a "what's new" note in their inbox and a dismissible banner for a few days, sourced from an authored release-highlights list

- **`launch.sh --tunnel-token <token>`** — pass your Cloudflare Tunnel token straight into the launch command, so a fresh VPS goes from empty to publicly reachable in two commands (`git clone` + `bash launch.sh --install-deps --tunnel-token <token>`). No UI access needed to bootstrap the tunnel; the Admin → Hosting panel still works for changing it later

### Changed

- **Setup wizard slimmed to a single page** — the Life Priorities step (and the summary page repeating it) is gone. New users just confirm profile type + timezone and launch; priorities start from the sensible default and are fine-tuned anytime on the Profile page (which the wizard now points out)

### Fixed

- **First-user setup now applies the Personal/Business choice instance-wide** — picking Personal (or Business) in the wizard disables the other workspace for the whole instance (`enabled_workspaces`), instead of leaving both visible in Admin. Admins can re-enable the other workspace anytime from Admin → Workspaces
- **Mobile: the app header no longer hides behind the phone notch/bezel** — the top bar now respects the device safe area (matching the bottom nav, which already did); the All Modules drawer also respects the bottom inset
- **launch.sh as root no longer crash-loops the app** — on a fresh VPS the repo is typically cloned by root, leaving `brain/` root-owned while the app container runs as uid 1000; startup died with `PermissionError` on `/data/brain`. `launch.sh` now fixes `brain/` ownership automatically when run as root (and prints the exact `chown` command when run as a non-root user with mismatched ownership)

## [0.3.0] — 2026-07-16

### Added

**Contacts (CRM) module**
- New **Contacts** module (personal & business) for people and organizations — clients, leads, vendors, friends. Rich records (type, multiple emails/phones, address, company link, tags, birthday, status, notes) plus **admin-defined custom fields**
- **Interactions timeline** (call/email/meeting/text/note) and a **deals pipeline** (customizable stages, kanban + list). Optional **follow-up dates** surface as reminders. Marking a deal *Won* links out to create an invoice in Finance
- **Contact-linked payees**: pick or quick-create a contact when logging a transaction; bank/CSV imports auto-suggest a matching contact. A contact's card shows what you've spent/received with them, scoped to the finance books you can actually see
- **Invoicing now uses contacts** — the old add-client form is replaced by a contact picker
- **Sharing** like the rest of the app: share a contact (read/contribute/edit) with a person, the household/team pool, or a role; contribute = log interactions & advance deals without editing the core record; hidden-from beats sharing; personal shares are accept/decline requests
- **AI + automations**: the AI can look up, create, and update contacts, log interactions, and add deals (writes behind the approval prompt, and it searches first to avoid duplicates); n8n workflows get a **write-focused** API (create/append/dedup-lookup, **no bulk export** — a leaked token can't dump your contact list)
- **CSV import/export** to onboard an existing contact list

**Goals**
- Completed goals **no longer disappear** — they stay in Done until you click **Clear completed** (which archives them). A **timeline filter** (Today / Week / Month / Quarter / Year) shows only goals due in that window, and the progress count follows it. Creating a goal now **requires a target date**, and the AI asks for one if you don't give it

**Automations (n8n)**
- The bundled n8n now **only runs when needed** — it starts on your first workflow, stops when idle, and stands aside entirely when you attach an external n8n instance (with an admin override to keep it on)

**Notes**
- **Share notes and folders** (read / edit-content / full) with people, the household/team pool, or a role — sharing a folder shares everything inside it. Household & team shared notes; accept/decline requests; leave anytime; read-only view for view-only shares
- **Drag a note into a folder** on desktop and mobile

**Finance**
- New books seed **workspace-aware** categories and tax buckets (personal vs business), plus more income options than just Salary. Recurring bills and one-off planned items can now carry a **deductible flag + tax bucket**
- **Archived books** are reachable again via a *Show archived* toggle (with Unarchive)
- Household/team books have a clear **＋ Account** affordance

**Setup & misc**
- The Setup **Life Priorities** step now has ↑/↓ reorder buttons (works on touch) and a **Skip** option — fixing a spot where a beta tester got stuck
- Default life priority renamed **God → Religion** (new setups only; existing users unchanged)
- Transaction payee field reads **"Paid to"** for expenses and **"Pay from"** for income
- AI chat: cleaner toolbar (icon memory buttons, fixed-width mode selector with a Plan icon) and a simpler greeting

**Finance module (Phase E — sharing & employee access)**
- **Share a book** with a person, the whole team/household, or a role — as read, edit, or **contribute**. Sharing is a request: each person gets an Accept/Decline notification and the book only appears for them once they accept (and they can Leave later)
- **Contribute access is the employee expense-submission mode**: you pick exactly what the person can do — add expenses and/or income, edit their own entries, see balances, see everyone's entries. Defaults are the tightest: submit expenses only, see only their own entries, **no balances**. All enforced server-side: capped viewers get balance-stripped responses and filtered transaction lists, not hidden UI
- **Per-account overrides**: share the whole book but restrict (or open up) a single account — an entry naming a person always beats a group entry, and an account row always beats the book row, so one member of an edit-shared group can be individually limited
- **Household/Team pool books** take **contributor grants** (no accept step — the pool is already visible to the workspace): let a member log entries in the family book without making them an admin
- **Hide from** specific people or whole roles (e.g. `role:crew`) — hiding beats sharing, and role hides cover future hires automatically
- AI chat gains `add_finance_transaction` and `categorize_transaction` (approval-gated, same caps enforced) — "log $40 gas in the family budget" now works end to end

**Finance module (Phase D — invoicing, clients & taxes)**
- **Invoices**: line items with quantities, optional tax %, due dates, auto-numbered (INV-2026-0001, prefix customizable per book). Lifecycle draft → sent → paid/void; **overdue is always computed** from the due date and open balance — nothing to forget to update
- **Partial payments**: record each payment as it arrives; the invoice flips to *paid* by itself at zero balance. A payment can log a **linked income transaction** straight into the ledger (client name as payee)
- **Clients & who's-behind**: a per-book client list with a rollup answering the owner question directly — invoiced / paid / outstanding / **overdue** per client, worst offender first, with the last payment date. Clients carry a reserved link for the future CRM module
- **Print / PDF invoices**: clean printable invoice view straight from the browser — no server dependencies
- **Tax season, handled**: flag transactions deductible and file them into your own tax buckets ("Schedule C: Supplies"); year-end summary per bucket plus a one-click **CSV export for the accountant**
- **Receipts on transactions**: attach photos/PDFs (10 MB, up to 10 per transaction) — stored with the book, deleted with the transaction
- **P&L / income statement**: income vs expenses with per-category breakdown for any year, quarter or month
- AI chat can draft invoices and record payments — every one behind the approval prompt

**Finance module (Phase C — budgets, bills, forecasting & fraud alerts)**
- **Budgets**: set a monthly limit per category; color bars show where you stand, and you get a bell/push warning at 80% (configurable per book) and again when you go over — each fires once, no nagging
- **Recurring bills & income**: track rent, subscriptions, paychecks with their cadence (weekly/monthly/yearly). Incoming transactions — typed, bank-synced or CSV — **auto-match** to the bill (small amount/date wiggle tolerated), mark it paid and roll the due date forward; a bill 3+ days late with no matching charge notifies you
- **Planned one-offs**: expected items like a tax refund or a car repair, with a check-off when they happen
- **Projected balance** — the "what should I have on day X" number: pick an account and a date, and LogCore adds every scheduled bill, paycheck and planned item to today's balance, with the itemized list of *why*
- **Balance deviation alerts**: set a threshold per account and LogCore compares the bank's reported balance against what your ledger says it should be — after every sync and nightly. A drift beyond the threshold pings you immediately: unrecorded spending or **someone in your account**. (Cash accounts work too — punch in the actual balance via the account API)
- AI chat can now answer "am I over budget?" and "what will checking look like on the 1st?" (new read-only budget + projection tools)

**Finance module (Phase B — bank sync + CSV import)**
- **Bank-linked spending data via SimpleFIN** — a read-only bridge: your bank password is never typed into LogCore and never stored anywhere; the connection can only READ balances and transactions, it can never move money, and it's revocable from SimpleFIN's side at any time
- Connections are **admin-managed**: a member taps "Request bank connection" in Finance → 🏦 Bank (admins get a notification with a jump button), the admin pastes the member's SimpleFIN setup token in the new **Admin → Bank Connections** card (connect / replace / sync now / reveal / disconnect per user)
- Members then map each connected bank account onto an account in their own books; only admins can point a bank feed at a shared Household/Team book
- Auto-sync every 12 hours (+ shortly after startup); imported transactions land as **Uncategorized** for you to file — and LogCore **learns your categorization**: categorize "KROGER #123" as Groceries once and every future Kroger charge files itself
- Re-syncs never duplicate: every bank transaction is tracked by its bank ID; sync failures notify you and the admins at most once a day
- **CSV import** for banks without SimpleFIN (or fully third-party-free tracking): upload a statement export in Book Settings, map the columns once, import — re-importing the same file skips everything it already has

**Finance module (Phase A — ledger core)**
- New **Finance** page: create money **books** (e.g. "Family budget", "LLC books") — each with its own accounts (checking/savings/credit/cash), fully customizable expense & income categories, and running balances computed from the ledger
- Works in both workspaces: personal books are **private to you (not even admins can see them)**; business books live in your business workspace; admins can create shared **Household/Team books** every member can view
- Log income and expenses with payee, category, notes; filter/search transactions; balances, monthly income-vs-expense summary and top spending categories on the book's Overview
- Dashboard **Finance widget** shows each visible book's balance and your net worth per workspace
- AI chat can read your finance data — "what did I spend this month?" works out of the box (read-only; finance write tools come later phases)
- All amounts stored as exact integer cents (no floating-point money), one year of transactions per file so books stay fast for decades
- The **guest** role has Finance disabled by default — money visibility is opt-in per user
- Coming in the next phases (already designed): SimpleFIN bank sync (admin-managed, read-only tokens), CSV import, budgets with overspend alerts, recurring bills, projected balances with deviation alerts, invoices/clients/tax, and asset-style book sharing with per-person caps

## [0.2.0] — 2026-07-13

### Added

**Automation Inbox**
- Workflows (n8n) can now post structured, reviewable results into LogCore — land leads, alerts, anything — reviewed from a new **Inbox** view on the Automations page with one-tap actions: Interested / Pass / Offer Made / Closed (every action records who took it)
- **Named inboxes**: create as many as you need ("Land Leads", "Price Alerts"), route each workflow's output to the right one, and pick per inbox **who gets notified** on new items and **who may act** on them (admins always can). Unrouted results land in an auto-created General inbox
- New items send ONE batched notification (bell + push) with a **View →** button that jumps straight to the right inbox — switching you to the business workspace if needed
- Duplicate protection: re-running a workflow never re-adds items it already submitted, and workflows can ask LogCore what it has already seen before spending AI credits qualifying old listings
- Works in both workspaces: business inboxes are shared with the team (and survive account changes); personal inboxes are yours

**Assets module**
- **Contribute access for employees/crew**: share an asset with a new middle access level where you pick exactly what the person can do — which fields they may change (e.g. just Status) and what they may add (comments, photos/PDFs, items inside). They work from the clean asset view (quick status dropdown, only their granted fields editable, comment box) and never see the full editor
- **Contributors on Team/Household assets**: give a member (or the whole team) the same picked-capability access on pool assets — without handing them full team management rights
- **Comments on assets**: an attributed, append-only note log per asset ("gate fixed, invoice sent") that can't overwrite anyone else's text. Everyone with edit access gets notified when someone comments — the bell notification has a **View →** button (and the push notification a link) that jumps straight to that asset
- Comments are an audit-style log: **only an admin can delete one**. Anyone can **collapse the comments section for themselves** (it reappears next time the asset is opened), and edit-level users can **turn comments off for everyone** on an asset from the edit page (data kept, posting blocked, switch back anytime)
- **🔔 per-asset notification mute**: a bell button in the asset view opens a popup to opt out (or back in) of comment notifications for that asset **and everything inside it** — personal preference, doesn't affect anyone else; muting a parent covers all its children, and the popup tells you when a mute comes from a parent
- **Hide from whole roles**: the Hide-from picker now accepts roles (e.g. `role:crew`) — hides the asset from everyone holding that role, including people assigned to it later
- Workflow (n8n) API can now post asset comments too (attributed "automation", triggers the same notifications); asset edits from workflows were already supported — both are documented in the API reference
- New default **📁 Folder** template out of the box — just a name and notes, for organizing assets into groups without building a template first
- Clicking an asset now opens a clean, read-first overview — fields laid out to read at a glance, attachments, the items inside it, and linked tasks — with an **Edit** button to switch into the editor (shown only if you can edit). Cancelling an edit returns you to the overview
- Anyone can now create their own templates (not just admins); share them with specific people or whole roles. Admins keep global templates and can restrict them to chosen roles
- Sharing is now a request: when you share an asset or template, each person gets an Accept/Decline notification and it only appears for them once they accept — and they can leave a share later
- Track anything ownable — land parcels, vehicles, equipment — as a nestable object tree (subdivision → parcels → …)
- Admin-curated Templates define each object type's premade fields (text/number/date/boolean/select, optional defaults); starts empty with a one-click editable example. Icons via a built-in emoji picker; select options via tag chips
- Search bar and filter (owned / shared / pool / by type), all shown as the real foldered tree; move an asset with a foldered tree-picker (also used when choosing a parent on create)
- Sharing defaults to "everything inside" with a "this one only" option; a new asset created inside a shared one automatically joins the same audience, so you can grow a shared group
- Share an asset (and everything inside it) to Team, Household, or a specific person as read-only or edit; hide specific objects from selected users — all via member pickers
- Admins can convert an asset tree into a shared Team/Household object that survives user account deletion
- Archive a single asset or its whole subtree (you're asked which); delete your own personal assets. Per-asset change history, photo/PDF attachments
- Link tasks to assets from either side (task form asset picker; "＋ Task for this asset" in the asset editor)
- AI chat can list, create, update, and archive assets (writes still require your approval), and admins can manage templates by chat
- n8n automation API: token-authenticated endpoints to list/create/update assets from workflows; token managed in Admin → n8n

**Approve-edits chat mode (new default)**
- The AI now pauses before any data change and shows an approval card; reads run freely
- Plan / Auto / Research modes unchanged and still selectable

### Changed

- Goal-type tasks now live on the Goals page only — removed from the Tasks page, the dashboard's Top 3 and Due Today, and the morning digest (they still show on the calendar when dated; goal-drift check-ins are unchanged)

### Fixed

- **Per-person asset permissions now beat group permissions.** When an asset was shared with the whole household/team AND a specific person had their own contribute grant, the grants were blended — so tightening one member's permissions appeared not to take effect. A by-name entry now fully overrides any group entry (shares and pool contributors alike), so restricting a single member of a group actually works
- **A per-person contributor entry now also restricts a user who holds the "Can manage" (pool) grant.** Previously the blanket household/team management grant gave full edit on every pool asset, silently ignoring contributor permissions — so restricting such a user was impossible. A by-name contributor entry now downgrades them to exactly the picked capabilities on that asset (admins are never restricted; whole-team entries never downgrade managers)
- Saving a just-created Team/Household asset no longer fails with "Pool assets are workspace-visible — use hidden_from instead of shares" — the editor now knows a fresh asset is a pool asset (the share selector is hidden, as it already was when reopening one)
- The login page banner now fades in smoothly instead of painting top-to-bottom, and is preloaded/cached so it appears instantly on return and sign-out
- Fixed a crash ("Something went wrong") that could appear on any page when the notifications list came back in an unexpected shape
- Sign-out now fully resets the theme — the login page always shows the brand orange (the sign-in button no longer takes on the last user's accent color), and your background no longer lingers until a reload
- No longer randomly logged out: a single transient/background 401 (or a blip during the 30-second session refresh) used to clear the session and bounce you to login — the app now re-verifies the session first
- The asset editor no longer crashes to a blank "Something went wrong" page on unusual history data; the error screen gained a Reload button
- Mobile: the asset and template editors no longer extend under the phone status bar (safe-area-aware modals)
- Saved chat archives no longer lose multi-line AI responses (parser kept only the first line; continuing a chat then overwrote the archive with the truncated copy)
- Long AI responses (over 5,000 chars) now auto-save correctly
- Proactive notifications injected into chat no longer break sending messages (422) or create junk chat archives
- AI agent now resolves household member names on task assignment (first-name matching; asks when ambiguous) instead of writing raw strings

## [0.1.0] — 2026-07-06

First tagged release.

### Added

**Branding on login page**
- Login page now shows the LogCoreTech banner as a full-bleed background
- LC logo icon replaces the plain text "LogCore" on Login and Setup pages
- Accent color and background are no longer applied on `/login` and `/setup` — brand orange is always shown on auth pages regardless of user theme settings

### Fixed

- Notifications dropdown now opens to the left on mobile (was opening off-screen to the right when the bell is in the top-right corner)
- Admin user delete now removes the user's Brain folder (`brain/USERS/{name}/`) in addition to the auth record — previously the Brain data was orphaned on disk
- Setup wizard name placeholder changed from a developer's name to "First and Last Name"
- Setup wizard no longer asks for role/occupation (timezone only in step 1)
- Setup wizard skips the life priorities step for business-only instances; business instances get distinct default priorities (Revenue, Team, Clients, Operations, Growth)
- Fixed crash on startup caused by wrong import in `update.py` (`get_current_user` lives in `routers/auth`, not `services/auth_service`)



**Workspace switching (personal / business)**
- Users can be granted access to one or both workspaces (`personal`, `business`) by an admin
- Active workspace persists in `localStorage` and is sent on every API call as `X-Workspace` header
- Tasks, Calendar, Notes, and Journal are fully workspace-scoped — personal data in `brain/USERS/{name}/`, business data in `brain/USERS/{name}/Business/`
- Sidebar workspace toggle pill appears automatically when a user has access to both workspaces
- Per-workspace module control — admins can enable/disable modules independently per workspace in the Admin panel
- `disabled_modules` in auth.json is now a workspace-keyed dict (`{"personal": [...], "business": [...]}`) with backward compat for the flat-list format

**Team module (business workspace)**
- New `Team` page: shared task and event pool for business teams — mirrors Household but backed by `_team` pseudo-user pool, completely isolated from household data
- `team` module defaults enabled for business feature role, disabled for personal
- Team events (admin-only write) and tasks (any team member) follow the same CRUD shape as Household

**Smart Home (Home Assistant) integration**
- New `Home` page: entity tiles by domain, scene control, HA automation on/off, per-user starred favourites
- Starred entities appear as a widget on the Dashboard
- Admin config panel (HA URL + long-lived token) in Admin → Smart Home

**n8n Automations integration**
- New `Automations` page: personal and business workflow cards with run + logs
- Business workflows auto-synced on startup from `automations_stubs/` committed stubs
- Admin config panel (n8n URL + API key) in Admin → n8n

**Admin panel improvements**
- Per-workspace module toggle UI (Personal / Business tabs) per user
- Workspace access checkboxes (personal / business) per user
- n8n and Smart Home configuration cards

**Goals standalone page**
- `/goals` route added and gated by the `tasks` module (goals are task-type tasks)
- 🎯 Goals nav entry added to `ALL_MODULES` — appears in sidebar and shortcuts picker
- Dashboard and Goals pages re-fetch data immediately on workspace switch

**Scheduler workspace notifications**
- Morning digest, overdue alerts, weekly review, and goal drift notifications now run per workspace — a business-workspace user receives notifications about their business tasks separately from personal tasks
- Business workspace notifications include a `[business]` label in the notification title

**Server-side shortcuts**
- Sidebar shortcuts are now persisted in `auth.json` as `{"personal": [...], "business": [...]}` rather than `localStorage`, so they sync across devices and are per-workspace
- `PATCH /auth/me` accepts a `shortcuts` dict; `GET /auth/me` returns it
- Switching workspaces immediately updates the sidebar shortcuts to the saved set for that workspace
- Fixed bug: `workspaces` field was not included in the user object mapped from `/auth/me`, so the workspace toggle pill never appeared for dual-access users — now fixed

---

## [0.1.0] — 2026-06-27

### Added

**Core platform**
- FastAPI backend with JWT authentication, bcrypt passwords, and JTI revocation
- React 18 / Vite / Tailwind CSS frontend, installable as a PWA
- Docker Compose stack with automated health checks
- `launch.sh` one-command startup script with `--install-deps` flag for automatic prerequisite installation on Linux

**AI**
- AI chat with full Brain context injection (priorities, tasks, memory, profile)
- Tool use support within chat
- Automatic chat archiving to Brain files
- Anthropic API integration via pluggable `ai_provider` abstraction

**Modules**
- Tasks — personal task management with life-priority scoring, recurring tasks, streak tracking, and history archival
- Notes — folder-based note editor with auto-save
- Journal — daily entries by date
- Calendar — personal events and dated task view
- Household — shared tasks and events across all household members with admin controls

**Scheduler**
- Nightly recurring task processor and history archival
- Configurable morning digest and overdue notifications via ntfy
- Weekly review summary

**Admin**
- User management
- AI provider settings
- Web search toggle
- Runtime hosting configuration (domain, HTTPS, proxy headers) — no restart required

**User settings**
- Accent colour, dark mode, background image, density, corner style
- Timezone
- Push notification subscription
- Session management

**Data portability**
- All user data stored as Markdown and JSON files in `brain/`
- Brain export as zip download
- No database — the filesystem is the database
