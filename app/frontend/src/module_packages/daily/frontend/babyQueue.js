import { daily } from './api'
import { isRefusal, isRetryable, newEntryId } from './babyUtil'

// Entries that could not reach the box (bad Wi-Fi) wait here, on this phone,
// and are sent again. Each carries its own id so a retry can never log twice.
const KEY = 'baby-pending-v1'

export function pendingEntries() {
  try { return JSON.parse(localStorage.getItem(KEY) || '[]') } catch { return [] }
}
const save = list => { try { localStorage.setItem(KEY, JSON.stringify(list)) } catch { /* storage full: nothing to do */ } }

// Try to save now; on a network/server failure keep it and say so.
// Returns 'saved' | 'queued'. Real refusals (the server said no) throw.
export async function saveEntry(body) {
  const item = { ...body, entry_id: body.entry_id || newEntryId() }
  if (!item.at) item.at = new Date().toISOString() // the time of the tap, not of the retry
  try {
    const r = await daily.babyAdd(item)
    // the other parent logged the same thing a moment ago: kept, but the card offers Undo
    dup = r && r.possible_duplicate ? { ...r.possible_duplicate, mine: r.id } : null
    return 'saved'
  } catch (e) {
    if (!isRetryable(e)) throw e
    save([...pendingEntries(), item])
    return 'queued'
  }
}

let dup = null
// The likely-duplicate note from the last save, handed over once.
export function takeDuplicate() { const d = dup; dup = null; return d }

// The Sleep / Wake button, saved the same way: the tap time and an id travel
// with it, so sending it later (or twice) still gives one correct toggle.
export async function saveSleepToggle() {
  const item = { op: 'sleep', entry_id: newEntryId(), at: new Date().toISOString() }
  try {
    await daily.babySleep({ at: item.at, entry_id: item.entry_id })
    return 'saved'
  } catch (e) {
    if (!isRetryable(e)) throw e
    save([...pendingEntries(), item])
    return 'queued'
  }
}

const send = item => (item.op === 'sleep' ? daily.babySleep({ at: item.at, entry_id: item.entry_id }) : daily.babyAdd(item))

// Send what is waiting, oldest first; stop at the first network failure.
export async function flushQueue() {
  let sent = 0
  for (const item of pendingEntries()) {
    try { await send(item) } catch (e) {
      if (isRetryable(e) || !isRefusal(e)) break // keep it; only a 400/422 refusal is dropped
      // the server refused this one for good: drop it so it can't block the rest
    }
    save(pendingEntries().filter(x => x.entry_id !== item.entry_id))
    sent += 1
  }
  return sent
}
