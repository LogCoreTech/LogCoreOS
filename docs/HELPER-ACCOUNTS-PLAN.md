# Helper accounts: plan and test design (2026-12-27, builder s941)

Owner decision Sun 2026-12-27 7:05 PM. Status: PLAN ONLY. Build waits for release 0.13.11 (s932) to land on master
(at 8:06 PM master was 75a3037, no 0.13.11 bump, no tag). Build then goes on its own branch `helper-accounts` off master.

## Why
Family and friends help care for Elora, and for Jaylin (recovery, medicine) when Anthony can't. Each gets an own account to log care.

## Owner answers (his words in short)
1. Per-helper section toggles; each section says what it covers and what the helper can do. Start: Elora's care, Jaylin's doses, housework, food.
2. A helper sees ONLY toggled sections. Not Today, calendar, notes, finance, contacts, chat, other modules. Enforced on the server.
3. Invite link per person; the helper sets a password on their own phone. Every entry records who logged it (Added-by).
4. No expiry. A parent switches the helper off; everything they logged stays (hidden, never deleted).
5. Jaylin's doses section can be toggled on only while her own switch allows it; the helper sees due doses and can mark one given, never history.

## Role choice (SETTLED by owner, Sun 12-27 7:35 PM; no new Helper role)
Owner: "We can change the guest type role to hide everything and modules except the things toggled on for them. Remember this is my family only app not a public shared one anymore."
- The existing **Guest** role itself changes. No separate Helper role. "Helper" in this doc just means a Guest account.
- Guest becomes **deny-by-default**: sees ONLY the sections a parent toggled on for that person. Today, calendar, family tasks, notes, finance, contacts, chat and every other module are hidden and refused on the server. Today's `GUEST_ON = {dashboard, tasks, calendar, family}` becomes empty.
- Bailey Home is family-only: no public or old-Guest compatibility is kept. Bending Guest changes what existing guests see; that is the point.
- Sections (from his 7:05 PM picks), finer than whole modules, built into Guest's own table (`helper_sections`):
  1. `baby_care`: baby feeds, diapers, sleep (log + see today). NOT baby medical history, labs, photos, growth, notes.
  2. `jaylin_meds`: due doses + mark given, only behind Jaylin's own share switch. No history.
  3. `housework`: family chores, check off + add.
  4. `food`: meals brought/cooked + grocery list (add, check off).
- Invite link per person (one-time token, hashed); the guest sets a password on their own phone. No expiry on the account; a parent switches it off, data stays.
- Code touched: features_service.py (guest defaults: empty), family_scope.py, migrations/runner.py (guest seeding), admin_users.py (invite/create), routers that refuse guests (allow only via section gate).

## Migration note: what existing guests see, before vs after (owner checks this)
| | Today (before) | After |
|---|---|---|
| Home screen (dashboard) | yes | no |
| Tasks | yes | no |
| Calendar | yes | no |
| Family pool | yes | no |
| Baby care (feeds, diapers, sleep) | no | only if toggled on |
| Jaylin's meds | no | only if toggled on AND her switch allows |
| Housework, Food | no | only if toggled on |
| Everything else (notes, finance, contacts, chat, health, search, Brain/AI) | no | no |
Every existing guest account starts with all four sections OFF, so on first login it sees an empty page until a parent toggles sections. Entries a guest already made stay, with their Added-by.
Existing guest accounts found 12-27 8:30 PM: 0 visible (the family list shows 3 people: Anthony, Jaylin, Elora). The role column can't be read from here; the build's migration should count guest rows and report the number on the picture sheet.

## Design
- Registry `helper_sections.py`: id, title, covers (text), can_do (text), routes/tools it unlocks, optional gate (`needs_owner_switch`). Adding a section = one registry entry + its checks.
  Helpers are Guests with section toggles. Start ids: `baby_care`, `jaylin_meds`, `housework`, `food`.
- Table `helper_sections(user_id, section_id, enabled, changed_by, changed_at)`; helper active flag on the user (off = login refused, data kept).
- One server gate `require_helper_section(user, section_id)` used by every route/MCP tool/search/Brain path. Rule: a guest account is refused on anything not in an allowed list; sections add to that list. Deny by default, so new modules are closed to helpers automatically.
- `jaylin_doses`: toggle refused unless her switch allows it; if her switch goes off, the section stops working at once. Returns only due doses, one action: mark given (Added-by = helper). No history, no other health data.
- `food`: meals brought/cooked log + grocery list (add, check off). `housework`: family chores check off + add.
- Search and Brain/AI: for a helper return nothing outside the toggled sections' own items.
- Invite: parent creates one-time token link (hashed in DB, single use); helper opens it, sets name + password on their phone; link dead after use. Parent can re-send/revoke.

## Slices (each with tests, commit on branch only)
1. Role + registry + toggles table + admin API + parent settings screen.
2. Server gates: routes, MCP tools, search, Brain.
3. Invite link.
4. Helper screens (mobile-first, 320 and 390 px) and the picture sheet (parent settings, invite flow, helper phone with 2 sections), demo data only.

## Test design
- Registry: every section has covers/can_do text; unknown section id refused.
- Toggle: parent can set; kid/helper cannot; `jaylin_doses` refused while her switch is off, and auto-closes when switched off later.
- Deny matrix: for a helper with NO sections, every router path (iterate the app's route table) except login/me/logout/invite returns 403; same for every MCP tool, search endpoint, Brain/AI endpoint.
- With one section on: only that section's routes pass; the others 403 (e.g. elora_care passes baby log, fails baby medical history, photos, labs, notes, finance).
- Jaylin doses: helper sees only due doses, can mark given, entry Added-by = helper; no history route, no plan edit, no health records.
- Switch off: login refused, entries stay (hidden flag, not deleted), re-enabling restores access.
- Invite: single use, wrong/expired/revoked token refused, password rules, cannot be used to make a parent/kid.
- Added-by on every helper write.
- Frontend: helper nav shows only toggled sections; 320 px no horizontal overflow.
