// Client for /api/v1/daily (the Today screen). Mirrors the AI/MCP tools.
import { get, post, put, patch, del } from '../../../lib/api'

export const daily = {
  today:      ()                => get('/daily'),
  check:      (item, date)      => post('/daily/chain/check', { item, date }),
  uncheck:    (item, date)      => post('/daily/chain/uncheck', { item, date }),
  setFocus:   (title, note)     => put('/daily/focus', { title, note }),
  doneFocus:  ()                => post('/daily/focus/complete', {}),
  touch:      (area, note)      => post('/daily/areas/touch', { area, note }),
  addQuick:   (text)            => post('/daily/two-minute', { text }),
  removeQuick:(id)              => del(`/daily/two-minute/${encodeURIComponent(id)}`),
  settings:   ()                => get('/daily/settings'),
  saveSettings: (body)          => put('/daily/settings', body),
  baby:       ()                => get('/daily/baby'),
  babyAdd:    (body)            => post('/daily/baby/entries', body),
  babySleep:  ()                => post('/daily/baby/sleep', {}),
  babyEntries:(limit = 8)       => get(`/daily/baby/entries?limit=${limit}`),
  babyEdit:   (id, body)        => patch(`/daily/baby/entries/${encodeURIComponent(id)}`, body),
  babyProfile:()                => get('/daily/baby/profile'),
  babySaveProfile:(body)        => put('/daily/baby/profile', body),
  babyHide:   (id)              => post(`/daily/baby/entries/${encodeURIComponent(id)}/hide`, {}),
}
