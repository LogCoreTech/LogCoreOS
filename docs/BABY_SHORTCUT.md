# Log the baby from an iPhone Shortcut (or Siri)

No new server code: a Shortcut talks to the same tool door the AI apps use (the `mcp` address of the
family app) with a key that can only use the baby tools. The key is a long secret: it goes into the
Shortcut once and stays on your phone; never paste it anywhere else.

## One-time: get a key limited to the baby log
1. In the app, as an admin: Settings, Admin, MCP access, New key. Pick yourself as the person it acts as.
2. Tools: turn on Today (daily) with write access, and nothing else (the baby tools live there).
3. Open Settings, Account, MCP, review the tools, type your password, Accept. The secret
   (starts `lcos_`) shows once: copy it into the Shortcut (step 3 below). Lost it? Revoke and make a new one.

## Build one Shortcut (repeat per button: Wet, Dirty, Fed left, Fed right, Sleep/Wake)
1. Shortcuts app, plus, Add Action, "Get Contents of URL".
2. URL: `https://YOUR-FAMILY-ADDRESS/api/v1/mcp`. Method: POST.
3. Headers: `Authorization` = `Bearer lcos_...` (your key); `Content-Type` = `application/json`;
   `Accept` = `application/json, text/event-stream`.
4. Request Body: Text (or File), and paste ONE line from this table:

| Button | Body |
|---|---|
| Wet | `{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"log_diaper","arguments":{"diaper":"wet"}}}` |
| Dirty | same, with `"diaper":"dirty"` |
| Wet + dirty | same, with `"diaper":"both"` |
| Fed left | same, with `"name":"log_feed","arguments":{"side":"L"}` |
| Fed right | same, with `"name":"log_feed","arguments":{"side":"R"}` |
| Bottle 4 oz | same, with `"name":"log_feed","arguments":{"side":"bottle","oz":4}` |
| Sleep / Wake | same, with `"name":"stop_baby_sleep","arguments":{}` (ends the open sleep; starts one if none is open) |

5. Add "Show Notification" after it saying "Logged", so you see it ran (an error shows as an error text in the result).
6. Name the Shortcut (for example "Baby wet"). "Hey Siri, Baby wet" now logs it. Long-press the Shortcut
   and choose Add to Home Screen, or put it on the Lock Screen or Action Button for one-hand use at night.

## Good to know
- The entry is logged under your name at the time of the tap and shows on the Baby card within a minute.
- It needs a connection: Shortcuts has no offline queue. On bad Wi-Fi, use the Baby card (it queues and re-sends).
- A mistaken log: hide it in the card's Recent entries (the cross, with Undo).
- Limit: 60 calls a minute per key. Test by tapping the Shortcut once and checking Recent entries.
- An earlier time: add `"at":"3:10 AM"` inside `arguments`.
- Not tested on a real phone yet (written from the app's own tool list); first run: do Wet and check the card.
