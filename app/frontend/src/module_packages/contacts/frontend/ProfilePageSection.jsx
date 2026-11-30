import { useEffect, useState } from 'react'
import { contacts as contactsApi } from './api'

// A person's profile page: free markdown the family (and the AI, through its
// person_note_add tool) writes about them. The server decides who may read
// and edit it: a failed load (404 = this viewer may not read it) hides the
// whole section, and can_edit false makes it read-only. Shown as plain
// pre-wrapped text; there is no shared markdown renderer to reuse (Chat's
// is local to Chat.jsx). The caller keys this by contact id, so a different
// person always starts from a fresh load.
// Just enough markdown for a profile page: "#" headings, "- " bullets (dated
// notes), blank lines as gaps, everything else as plain lines. No HTML is ever
// built from the text, so nothing in a page can run as code.
function PageText({ content }) {
  const lines = content.replace(/\n+$/, '').split('\n')
  return (
    <div className="text-sm break-words text-charcoal-600 dark:text-charcoal-300 space-y-0.5">
      {lines.map((line, i) => {
        const heading = line.match(/^#{1,6}\s+(.*)$/)
        if (heading) {
          return <p key={i} className="font-semibold text-charcoal-800 dark:text-gray-100 pt-1">{heading[1]}</p>
        }
        const bullet = line.match(/^\s*[-*]\s+(.*)$/)
        if (bullet) {
          const dated = bullet[1].match(/^(\d{4}-\d{2}-\d{2}):\s*(.*)$/)
          return (
            <p key={i} className="pl-3 relative before:content-['•'] before:absolute before:left-0 before:text-charcoal-400">
              {dated ? <><span className="text-charcoal-400 text-xs mr-1">{dated[1]}</span>{dated[2]}</> : bullet[1]}
            </p>
          )
        }
        if (!line.trim()) return <div key={i} className="h-1.5" />
        return <p key={i}>{line}</p>
      })}
    </div>
  )
}

export default function ProfilePageSection({ contactId, name, isMe = false }) {
  const [page, setPage] = useState(null)     // {contact_id, name, content, can_edit}
  const [hidden, setHidden] = useState(false)
  const [note, setNote] = useState('')
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    contactsApi.profile(contactId)
      .then(p => { if (!cancelled) setPage(p) })
      .catch(() => { if (!cancelled) setHidden(true) })
    return () => { cancelled = true }
  }, [contactId])

  if (hidden || !page) return null

  const content = page.content || ''
  const who = isMe ? 'you' : (page.name || name)

  function startEdit() {
    setDraft(content)
    setError('')
    setEditing(true)
  }

  async function save() {
    setBusy(true); setError('')
    try {
      setPage(await contactsApi.saveProfile(contactId, draft))
      setEditing(false)
    } catch (err) { setError(err.message || 'Save failed') } finally { setBusy(false) }
  }

  async function addNote(e) {
    e.preventDefault()
    const text = note.trim()
    if (!text) return
    setBusy(true); setError('')
    try {
      setPage(await contactsApi.addProfileNote(contactId, text))
      setNote('')
    } catch (err) { setError(err.message || 'Could not add the note') } finally { setBusy(false) }
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2 mb-1">
        <div className="text-[11px] uppercase tracking-wide text-charcoal-400">Profile page</div>
        {page.can_edit && !editing && (
          <button type="button" onClick={startEdit} className="text-xs text-orange-500 hover:text-orange-600 font-medium">
            Edit page
          </button>
        )}
      </div>

      {editing ? (
        <div className="space-y-2">
          <textarea className="input font-mono text-sm" rows={12} value={draft}
            onChange={e => setDraft(e.target.value)} aria-label="Profile page" />
          <div className="flex gap-2">
            <button type="button" onClick={save} disabled={busy} className="btn-primary text-xs">{busy ? 'Saving…' : 'Save'}</button>
            <button type="button" onClick={() => setEditing(false)} disabled={busy} className="btn-ghost text-xs">Cancel</button>
          </div>
        </div>
      ) : content.trim() ? (
        <PageText content={content} />
      ) : (
        <p className="text-xs text-charcoal-400">Nothing written about {who} yet.</p>
      )}

      {page.can_edit && !editing && (
        <form onSubmit={addNote} className="flex gap-2 mt-2">
          <input className="input flex-1 min-w-0" placeholder="Add a note…" value={note}
            onChange={e => setNote(e.target.value)} maxLength={1000} />
          <button type="submit" disabled={busy || !note.trim()} className="btn-primary text-xs shrink-0">Add</button>
        </form>
      )}
      {error && <p className="text-xs text-red-500 mt-1">{error}</p>}
    </div>
  )
}
