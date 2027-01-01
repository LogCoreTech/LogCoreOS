// Calendar's API client — built on the shared request/get/post/patch/del
// helpers exported from the core lib/api.js, not a reimplementation of
// fetch/credentials/header logic per module.
import { get, post, patch, put, del } from '../../../lib/api'

export const calendar = {
  // scope: 'mine' (default) | 'family' | 'all'. Every record carries `scope` and `owner`.
  tasks:       (scope = 'mine') => get(`/calendar/tasks?scope=${scope}`),
  events:      (scope = 'mine') => get(`/calendar/events?scope=${scope}`),
  addEvent:    (body)       => post('/calendar/events', body),
  getEvent:    (id)         => get(`/calendar/events/${id}`),
  updateEvent: (id, body)   => patch(`/calendar/events/${id}`, body),
  removeEvent: (id)         => del(`/calendar/events/${id}`),
  // Time blocks: repeating weekly stretches of a person's time (2026-12-12).
  blocks:      (scope = 'mine') => get(`/calendar/blocks?scope=${scope}`),
  addBlock:    (body)       => post('/calendar/blocks', body),
  updateBlock: (id, body)   => patch(`/calendar/blocks/${id}`, body),
  removeBlock: (id)         => del(`/calendar/blocks/${id}`),
  // One day's change on a block: { date, windows: [[from, to]] } ([] = off that day).
  setBlockException:    (id, body) => put(`/calendar/blocks/${id}/exceptions`, body),
  removeBlockException: (id, date) => del(`/calendar/blocks/${id}/exceptions/${date}`),
  // Other grown-ups' filled private time (start and end only), and my own choice to share mine.
  busy:           (from, to) => get(`/calendar/busy?start_date=${from}&end_date=${to}`),
  busySharing:    ()         => get('/calendar/busy/sharing'),
  setBusySharing: (on)       => put('/calendar/busy/sharing', { on }),
}
