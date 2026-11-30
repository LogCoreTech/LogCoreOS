import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { contacts as contactsApi } from './api'
import ContactAvatar from './ContactAvatar'
import ProfilePageSection from './ProfilePageSection'
import { formatPhone } from './phone'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

const money = cents => `$${((cents || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

function formatHeight(cm, unit) {
  if (!cm) return ''
  if (unit === 'cm') return `${Math.round(cm)} cm`
  const totalIn = Math.round(cm / 2.54)
  return `${Math.floor(totalIn / 12)}'${totalIn % 12}"`
}

function formatWeight(kg, unit) {
  if (!kg) return ''
  if (unit === 'kg') return `${kg.toFixed(1)} kg`
  return `${(kg * 2.20462).toFixed(1)} lbs`
}

// A labeled group of profile fields — only ever renders when at least one of
// its fields is actually populated (decision: show everything populated,
// let empty fields/sections vanish entirely rather than showing placeholders).
// A list value (e.g. core_values, pill-based as of 2026-08-18) renders as
// pills instead of flat text.
function ProfileSection({ title, items, hiddenBadge }) {
  const populated = (items || []).filter(([, v]) => (Array.isArray(v) ? v.length > 0 : v))
  if (populated.length === 0) return null
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-charcoal-400 mb-1 flex items-center gap-1.5">
        {title}{hiddenBadge}
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
        {populated.map(([label, v]) => (
          <div key={label} className="min-w-0">
            <dt className="text-[11px] text-charcoal-400">{label}</dt>
            <dd className="text-sm break-words">
              {Array.isArray(v) ? (
                <span className="flex flex-wrap gap-1 mt-0.5">
                  {v.map(tag => (
                    <span key={tag} className="badge bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300">{tag}</span>
                  ))}
                </span>
              ) : v}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

// Small, non-interactive "hidden from others" marker next to a section
// heading — owner-view-only (toggling itself only happens in edit mode via
// ContactModal/SectionHeader), so there's a way to notice a section is
// hidden without opening edit mode.
function HiddenBadge() {
  return (
    <span className="badge bg-charcoal-100 dark:bg-charcoal-700 text-charcoal-500 dark:text-charcoal-400 text-[10px] normal-case">
      hidden from others
    </span>
  )
}

// Read-first view of a single contact — everything laid out to read at a
// glance. ContactModal (the edit form) is a separate component; the ✎ Edit
// button flips the caller's mode, mirroring the AssetView/AssetModal split.
export default function ContactDetail({ contact, user, onClose, onEdit, fullPage = false }) {
  const navigate = useNavigate()
  const canEdit = contact._access === 'edit'
  const isMe = contact.self_of && contact.self_of === user?.name
  // Stored as a list; contacts saved before the Business workspace was removed
  // hold {personal, business}, of which only the personal list is shown.
  const priorities = (Array.isArray(contact.priority_order) ? contact.priority_order : contact.priority_order?.personal) || []
  const [fin, setFin] = useState(null)
  const [allContacts, setAllContacts] = useState([])      // for resolving family-link names
  const cardRef = useRef(null)

  // fullPage means this isn't rendered as a .modal-overlay at all (see
  // cardShell below) — it's a normal page (Profile.jsx), so Escape has
  // nothing to dismiss and shouldn't trigger onClose's page navigation.
  useEscapeToClose(() => { if (!fullPage) onClose() })
  // Same fullPage guard as Escape above — a fullPage render is normal page
  // content, not a modal, so Tab should never be trapped there.
  useFocusTrap(cardRef, !fullPage)
  useScrollLock(!fullPage)

  useEffect(() => {
    contactsApi.finance(contact.id).then(setFin).catch(() => {})
  }, [contact.id])

  useEffect(() => {
    if (!(contact.affiliated_contact_ids || []).length) return
    contactsApi.list().then(r => setAllContacts(Array.isArray(r) ? r : [])).catch(() => {})
  }, [contact.affiliated_contact_ids])

  const affiliated = (contact.affiliated_contact_ids || [])
    .map(id => allContacts.find(c => c.id === id))
    .filter(Boolean)
  // Owner-only "hidden from others" markers (2026-08-18) — a non-owner
  // viewer never needs this: a hidden section's fields are already stripped
  // server-side, so it just reads as empty/absent to them, same as any
  // other unfilled section.
  const hiddenSections = contact.hidden_sections || []
  const isHidden = key => isMe && hiddenSections.includes(key)

  const cardShell = fullPage ? 'w-full max-w-2xl mx-auto p-4 md:p-0' : 'modal-card max-w-2xl w-full p-5 max-h-[90dvh] overflow-y-auto'

  return (
    <div className={fullPage ? '' : 'modal-overlay'}>
      <div ref={cardRef} className={cardShell}>
        {fullPage && (
          <button onClick={onClose} className="text-sm text-charcoal-500 hover:text-orange-500 transition-colors mb-2">← Back</button>
        )}
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-3 min-w-0">
            <ContactAvatar contact={contact} size="w-12 h-12" textSize="text-2xl" />
            <div className="min-w-0">
              <h3 className="font-semibold text-lg truncate">{contact.name}</h3>
              <div className="flex gap-1 flex-wrap mt-1">
                {isMe && <span className="badge bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 font-semibold">ME</span>}
                {contact.status && <span className="badge bg-charcoal-100 dark:bg-charcoal-700">{contact.status}</span>}
                {(contact.tags || []).map(t => <span key={t} className="badge bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300">{t}</span>)}
                {contact._owner && <span className="badge bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300">{contact._owner === 'household' ? '🏠 Family' : contact._owner}</span>}
              </div>
            </div>
          </div>
          <div className="flex gap-2 shrink-0">
            {canEdit && <button onClick={onEdit} className="btn-ghost text-sm">✎ Edit</button>}
            {!fullPage && <button onClick={onClose} aria-label="Close" className="btn-ghost text-sm">✕</button>}
          </div>
        </div>

        <div className="space-y-4">
          {/* Basic contact info */}
          <div className="text-sm space-y-1">
            {(contact.emails || []).map(e => <p key={e}>✉️ <a href={`mailto:${e}`} className="text-orange-600">{e}</a></p>)}
            {(contact.phones || []).map((p, i) => <p key={i}>📞 {formatPhone(p)}</p>)}
            {contact.address && <p className="flex items-center gap-1.5">📍 {contact.address} {isHidden('address') && <HiddenBadge />}</p>}
            {contact.relationship && <p className="capitalize">👪 {contact.relationship}</p>}
            {contact.birthday && <p>🎂 {contact.birthday}</p>}
            {contact.anniversary && <p>💍 {contact.anniversary}</p>}
            {(contact.city || contact.state || contact.country) && (
              <p>🌎 {[contact.city, contact.state, contact.country].filter(Boolean).join(', ')}</p>
            )}
            {contact.pronouns && <p className="text-charcoal-500">{contact.pronouns}</p>}
          </div>

          {(contact.marital_status || contact.pets || affiliated.length > 0) && (
            <div>
              <div className="text-[11px] uppercase tracking-wide text-charcoal-400 mb-1 flex items-center gap-1.5">
                Family{isHidden('family') && <HiddenBadge />}
              </div>
              <div className="text-sm space-y-1">
                {contact.marital_status && <p>{contact.marital_status}</p>}
                {contact.pets && <p>🐾 {contact.pets}</p>}
              </div>
              {affiliated.length > 0 && (
                <div className="flex gap-1 flex-wrap mt-1">
                  {affiliated.map(a => (
                    <button key={a.id} onClick={() => navigate(`/contacts?contact=${a.id}`)}
                      className="badge bg-charcoal-100 dark:bg-charcoal-700 hover:underline">
                      🧑 {a.name}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          <ProfileSection title="Values & Principles" hiddenBadge={isHidden('values_principles') && <HiddenBadge />} items={[
            ['Life mission', contact.life_mission], ['Core values', contact.core_values],
            ['Key constraints', contact.key_constraints],
          ]} />

          {priorities.length > 0 && (
            <div>
              <div className="text-[11px] uppercase tracking-wide text-charcoal-400 mb-1 flex items-center gap-1.5">
                Life Priorities{isHidden('priorities') && <HiddenBadge />}
              </div>
              <ol className="text-sm list-decimal list-inside space-y-0.5">
                {priorities.map(cat => <li key={cat}>{cat}</li>)}
              </ol>
            </div>
          )}

          <ProfileSection title="Daily Routine" items={[
            ['Wake (weekdays)', contact.wake_weekday], ['Wake (weekends)', contact.wake_weekend],
            ['Bedtime', contact.bedtime],
            ['Work hours', contact.work_start || contact.work_end ? `${contact.work_start || '?'}–${contact.work_end || '?'}` : ''],
          ]} />

          <ProfileSection title="Health" items={[
            ['Height', formatHeight(contact.height_cm, contact.height_unit)],
            ['Weight', formatWeight(contact.weight_kg, contact.weight_unit)],
            ['Blood type', contact.blood_type],
            ['Conditions', contact.conditions], ['Medications', contact.medications],
            ['Dietary restrictions', contact.diet], ['Exercise', contact.exercise],
          ]} />

          <ProfileSection title="Finances" items={[
            ['Income range', contact.income_range], ['Budget style', contact.budget_style],
          ]} />

          <ProfileSection title="AI Preferences" items={[
            ['Communication style', contact.communication_style], ['Tone', contact.tone],
            ['Response language', contact.response_language],
            ['Emphasize', contact.topics_to_emphasize], ['Avoid', contact.topics_to_avoid],
          ]} />

          {contact.notes && (
            <div>
              <div className="text-[11px] uppercase tracking-wide text-charcoal-400 mb-1">Notes</div>
              <p className="text-sm whitespace-pre-wrap break-words text-charcoal-600 dark:text-charcoal-300">{contact.notes}</p>
            </div>
          )}

          {/* References — money linked to this contact */}
          {fin?.available && fin.tx_count > 0 && (
            <div className="card p-3 text-sm space-y-2">
              {fin?.available && (fin.tx_count > 0 || fin.spent_cents > 0 || fin.received_cents > 0) && (
                <div className="flex gap-4 flex-wrap">
                  <span>💸 Spent: <b>{money(fin.spent_cents)}</b></span>
                  <span>💰 Received: <b>{money(fin.received_cents)}</b></span>
                  <span className="text-charcoal-500">{fin.tx_count} transactions</span>
                </div>
              )}
            </div>
          )}

          <ProfilePageSection key={contact.id} contactId={contact.id} name={contact.name} isMe={!!isMe} />

          {/* fullPage renders as normal page content inside <main>, which the
              fixed mobile footer nav floats over — without this the last
              section sits behind the footer until you force-scroll past it. */}
          {fullPage && <div className="h-20 md:hidden" aria-hidden="true" />}
        </div>
      </div>
    </div>
  )
}
