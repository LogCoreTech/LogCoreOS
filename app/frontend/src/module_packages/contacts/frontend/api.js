// Contacts' API client — built on the shared request/get/post/put/patch/del
// helpers (and BASE, for the hand-rolled multipart upload and photo blob
// fetches that core lib/api.js doesn't export) from the core lib/api.js, not a
// reimplementation of fetch/credentials/header logic per module.
import { BASE, get, post, put, patch, del } from '../../../lib/api'

function headers(extra = {}) {
  return { 'Content-Type': 'application/json', ...extra }
}

async function uploadFile(path, file) {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    credentials: 'include',
    body: fd,
  })
  if (res.status === 401) {
    localStorage.removeItem('lc_user')
    if (!window.location.pathname.startsWith('/login')) window.location.href = '/login'
    throw new Error('Session expired. Please sign in again.')
  }
  if (res.status === 204) return null
  const data = await res.json()
  if (!res.ok) throw new Error(data.detail || 'Request failed')
  return data
}

// Fetch a protected binary (contact photo) as a blob — <img src> can't send
// session headers, so images render via URL.createObjectURL of this blob.
async function fetchBlob(path) {
  const res = await fetch(`${BASE}${path}`, { credentials: 'include', headers: headers() })
  if (!res.ok) throw new Error('File fetch failed')
  return res.blob()
}

export const contacts = {
  list:         (includeArchived = false) => get(`/contacts${includeArchived ? '?include_archived=true' : ''}`),
  availableForLinking: ()            => get('/contacts/available-for-linking'),
  me:           ()                  => get('/contacts/me'),
  updateMe:     (data)               => patch('/contacts/me', data),
  linkAffiliation:   (id, otherId)  => post(`/contacts/${id}/affiliations/${otherId}`, {}),
  unlinkAffiliation: (id, otherId)  => del(`/contacts/${id}/affiliations/${otherId}`),
  uploadPhoto:  (id, file)          => uploadFile(`/contacts/${id}/photo`, file),
  photoBlob:    (id)                => fetchBlob(`/contacts/${id}/photo`),
  removePhoto:  (id)                => del(`/contacts/${id}/photo`),
  get:          (id)                => get(`/contacts/${id}`),
  create:       (data)              => post('/contacts', data),
  update:       (id, data)          => patch(`/contacts/${id}`, data),
  remove:       (id)                => del(`/contacts/${id}`),
  bulkDelete:   (ids)               => post('/contacts/bulk-delete', { ids }),
  archive:      (id)                => post(`/contacts/${id}/archive`, {}),
  unarchive:    (id)                => post(`/contacts/${id}/unarchive`, {}),
  // Share a personal contact (or several) with the family.
  convert:      (id)                => post(`/contacts/${id}/convert`, {}),
  convertBulk:  (contactIds = null) => post('/contacts/convert-bulk', { contact_ids: contactIds }),
  finance:      (id)                => get(`/contacts/${id}/finance`),
  // The person's profile page (markdown): {contact_id, name, content, can_edit}.
  // 404 when this viewer may not read it.
  profile:        (id)               => get(`/contacts/${id}/profile`),
  saveProfile:    (id, content)      => put(`/contacts/${id}/profile`, { content }),
  addProfileNote: (id, text, date)   => post(`/contacts/${id}/profile/notes`, date ? { text, date } : { text }),
}
