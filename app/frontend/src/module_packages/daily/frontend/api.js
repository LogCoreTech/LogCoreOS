// Client for /api/v1/daily (the Today screen). Mirrors the AI/MCP tools.
import { get, post, put, del } from '../../../lib/api'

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
}
