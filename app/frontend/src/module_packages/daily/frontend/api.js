// Client for /api/v1/daily (the Today screen). Mirrors the AI/MCP tools.
import { get, post, put, patch, del, BASE } from '../../../lib/api'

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
  babySleep:  (body = {})       => post('/daily/baby/sleep', body),
  babyReport: (days = 7)        => get(`/daily/baby/report?days=${days}`),
  babyEntries:(limit = 8) => get(`/daily/baby/entries?limit=${limit}`),
  timerGet:   ()                => get('/daily/baby/feed-timer'),
  pushSetting:()                => get('/daily/baby/push-setting'),
  savePushSetting:(mode)        => put('/daily/baby/push-setting', { mode }),
  timerStart: (body)            => post('/daily/baby/feed-timer/start', body),
  timerSwitch:(body)            => post('/daily/baby/feed-timer/switch', body),
  timerStop:  (body)            => post('/daily/baby/feed-timer/stop', body),
  timerCancel:(body = {})       => post('/daily/baby/feed-timer/cancel', body),
  babyEdit:   (id, body)        => patch(`/daily/baby/entries/${encodeURIComponent(id)}`, body),
  babyRestore:(id)              => post(`/daily/baby/entries/${encodeURIComponent(id)}/restore`, {}),
  babyProfile:()                => get('/daily/baby/profile'),
  babySaveProfile:(body)        => put('/daily/baby/profile', body),
  babyHide:   (id)              => post(`/daily/baby/entries/${encodeURIComponent(id)}/hide`, {}),
  health:     ()                => get('/daily/baby/health'),
  healthAdd:  (kind, body)      => post(`/daily/baby/health/${kind}`, body),
  healthEdit: (id, body)        => patch(`/daily/baby/health/records/${encodeURIComponent(id)}`, body),
  healthHide: (id)              => post(`/daily/baby/health/records/${encodeURIComponent(id)}/hide`, {}),
  healthRestore: id             => post(`/daily/baby/health/records/${encodeURIComponent(id)}/restore`, {}),
  timeline:   (q = '')          => get(`/daily/baby/timeline${q ? '?' + q : ''}`),
  exportData: ()                => get('/daily/baby/export'),
  birth:      ()                => get('/daily/baby/birth'),
  saveBirth:  (body)            => put('/daily/baby/birth', body),
  docUrl:     id                => `${BASE}/daily/baby/documents/${encodeURIComponent(id)}`,
  addDoc: async (file, fields) => {
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(fields).forEach(([k, v]) => { if (v) fd.append(k, v) })
    const res = await fetch(`${BASE}/daily/baby/documents`, { method: 'POST', credentials: 'include', body: fd })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || 'Could not add the paper')
    return data
  },
  sleepView:  (m, days = 14)    => get(`/daily/sleep/${encodeURIComponent(m)}?days=${days}`),
  sleepToggle:(m, body = {})    => post(`/daily/sleep/${encodeURIComponent(m)}/toggle`, body),
  sleepAdd:   (m, body)         => post(`/daily/sleep/${encodeURIComponent(m)}/add`, body),
  sleepEdit:  (m, id, body)     => patch(`/daily/sleep/${encodeURIComponent(m)}/rows/${encodeURIComponent(id)}`, body),
  sleepHide:  (m, id)           => post(`/daily/sleep/${encodeURIComponent(m)}/rows/${encodeURIComponent(id)}/hide`, {}),
  sleepRestore:(m, id)          => post(`/daily/sleep/${encodeURIComponent(m)}/rows/${encodeURIComponent(id)}/restore`, {}),
  sleepDevices:(m)              => get(`/daily/sleep/${encodeURIComponent(m)}/devices`),
  sleepDeviceNew:(m, body)      => post(`/daily/sleep/${encodeURIComponent(m)}/devices`, body),
  sleepDeviceRevoke:(m, id)     => del(`/daily/sleep/${encodeURIComponent(m)}/devices/${encodeURIComponent(id)}`),
  memberList: ()                => get('/daily/member'),
  memberTimeline: (m, q = '')   => get(`/daily/member/${encodeURIComponent(m)}/timeline${q ? '?' + q : ''}`),
  memberExport: m               => get(`/daily/member/${encodeURIComponent(m)}/export`),
  memberAdd:  (m, kind, body)   => post(`/daily/member/${encodeURIComponent(m)}/health/${kind}`, body),
  memberEdit: (m, id, body)     => patch(`/daily/member/${encodeURIComponent(m)}/records/${encodeURIComponent(id)}`, body),
  memberHide: (m, id)           => post(`/daily/member/${encodeURIComponent(m)}/records/${encodeURIComponent(id)}/hide`, {}),
  memberRestore: (m, id)        => post(`/daily/member/${encodeURIComponent(m)}/records/${encodeURIComponent(id)}/restore`, {}),
  bodyMetrics: (m, full)        => get(`/daily/member/${encodeURIComponent(m)}/body${full ? '?full=true' : ''}`),
  bodyCatalog: m                => get(`/daily/member/${encodeURIComponent(m)}/body/catalog`),
  bodyLogMetric: (m, body)      => post(`/daily/member/${encodeURIComponent(m)}/body/metric`, body),
  bodyProgram: m                => get(`/daily/member/${encodeURIComponent(m)}/body/program`),
  bodyWorkouts: m               => get(`/daily/member/${encodeURIComponent(m)}/body/workouts?limit=200`),
  bodyLogWorkout: (m, body)     => post(`/daily/member/${encodeURIComponent(m)}/body/workouts`, body),
  memberMeds: m                 => get(`/daily/member/${encodeURIComponent(m)}/medicines`),
  memberPlanAdd: (m, body)      => post(`/daily/member/${encodeURIComponent(m)}/medicines/plans`, body),
  memberPlanHide: (m, id)       => post(`/daily/member/${encodeURIComponent(m)}/medicines/plans/${encodeURIComponent(id)}/hide`, {}),
  memberPlanRestore: (m, id)    => post(`/daily/member/${encodeURIComponent(m)}/medicines/plans/${encodeURIComponent(id)}/restore`, {}),
  memberBlood: m                => get(`/daily/member/${encodeURIComponent(m)}/blood-type`),
  memberSetBlood: (m, blood_type) => put(`/daily/member/${encodeURIComponent(m)}/blood-type`, { blood_type }),
  memberDocUrl: (m, id)         => `${BASE}/daily/member/${encodeURIComponent(m)}/documents/${encodeURIComponent(id)}`,
  memberAddDoc: async (m, file, fields) => {
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(fields).forEach(([k, v]) => { if (v) fd.append(k, v) })
    const res = await fetch(`${BASE}/daily/member/${encodeURIComponent(m)}/documents`, { method: 'POST', credentials: 'include', body: fd })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || 'Could not add the paper')
    return data
  },
  growth:     ()                => get('/daily/baby/growth'),
  vaccines:   ()                => get('/daily/baby/vaccines'),
  vaccineDone:(code, body)      => post(`/daily/baby/vaccines/${encodeURIComponent(code)}/done`, body),
  photoUrl:   (id, i)           => `${BASE}/daily/baby/milestones/${encodeURIComponent(id)}/photo/${i}`,
  addPhoto: async (id, file, on) => {
    const fd = new FormData()
    fd.append('file', file)
    if (on) fd.append('on', on)
    const res = await fetch(`${BASE}/daily/baby/milestones/${encodeURIComponent(id)}/photo`, { method: 'POST', credentials: 'include', body: fd })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || 'Could not add the photo')
    return data
  },
}
