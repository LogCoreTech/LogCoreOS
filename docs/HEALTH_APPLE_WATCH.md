# Health from an Apple Watch (no cloud)

Steps, sleep and heart rate go from the watch, through the iPhone's Shortcuts app, straight to the family box.
iCloud Health sharing can stay off; nothing goes through a third party. Module: `health`.

## What you get
- Character Panel rings for **Sleep** (last night, goal 8 h), **Steps** (today, goal 10,000) and **Heart rate** (resting, else today's average). With no readings the panel shows the habit-streak rings as before.
- Everything is kept: each reading, plus every raw payload as it arrived. Nothing is deleted. Sending the same reading twice is safe (deduped on member + type + start + end; the first one stays).
- Altair/MCP can read a summary with the read-only tool `get_health_summary`.

## One-time setup
1. In Bailey Home open **Profile > Health from your watch > New token**. Copy the token now (it shows once; only a hash is stored). A parent (admin) can make or revoke a token for another member through the API (`?member=<name>`). Revoke any time; revoked tokens stay on record.
2. The address is `https://<box>` plus the path `/api/v1/health/ingest`. Use the home network address while home; away from home use our own tunnel to the box. iOS limits background runs, so this is about hourly, not second-by-second.

## The Shortcut (iPhone > Shortcuts > +)
1. **Find Health Samples** where Type = Heart Rate, Start Date is in the last 1 hour, sorted by Start Date. Name its output *HR*.
2. **Find Health Samples** Type = Sleep Analysis, Start Date in the last 1 day (a night spans hours). Output *Sleep*.
3. **Find Health Samples** Type = Step Count, last 1 hour. Output *Steps*.
4. For each list, **Repeat with Each** item and build a dictionary: `type` (heart_rate / sleep / steps), `value` (the sample's Value; for sleep the stage name such as Core, REM, Deep or Awake is fine), `unit` (bpm / min / count), `start` (Start Date, ISO 8601), `end` (End Date, ISO 8601), `source` (Source). Add each to a list *Readings*.
5. **Get Contents of URL**: the URL above, Method **POST**, Headers `Authorization` = `Bearer <your token>` and `Content-Type` = `application/json`, Request Body **JSON** with one field `readings` = *Readings*.
6. Optional: **Show Result** at the end to see `received / stored / duplicates / rejected`.

## Make it run by itself
Shortcuts > **Automation** > New > **Time of Day** (one per hour you want, or a few a day) > Run Shortcut > **Run Immediately** (not "Ask Before Running"). Health data is only readable while the phone is unlocked or nearby, so a run can miss; make steps 1 and 3 look back 3 hours so the next run fills the gap. Duplicates are skipped.

## Payload reference
POST to the ingest path with `Authorization: Bearer lchealth_...` and body `{"readings": [...]}` (a bare list also works, at most 2000 per request).

| field | meaning |
|---|---|
| `type` | `heart_rate`, `sleep`, `steps`, `resting_hr`, `spo2` |
| `value` | number (bpm, count, %, minutes). Sleep: a stage name or minutes |
| `unit` | optional: `bpm`, `count`, `%`, `min` (sleep also `hr`, `s`) |
| `start`, `end` | ISO 8601; no offset = the member's own timezone; `end` defaults to `start` |
| `source` | e.g. `Apple Watch` |

Bad items come back in `rejected` with the reason; the rest are stored. Out-of-range values are rejected, not clipped. Awake and In Bed sleep stages are stored but not counted as sleep. If the phone and the watch both report steps, the bigger source is used so steps are not counted twice.

## Safety
The token only lets someone **add** readings for that one member. It can't read anything or log in. Treat it like a password: revoke it if the phone is lost. These are wellness numbers, not medical advice.
