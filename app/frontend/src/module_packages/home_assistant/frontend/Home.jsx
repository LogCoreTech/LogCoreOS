import { useState, useEffect, useCallback, useRef } from 'react'
import HelpButton from '../../../components/HelpButton'
import ConfirmDialog from '../../../components/ConfirmDialog'
import { home as homeApi } from './api'
import { Play, Star } from 'lucide-react'

const DOMAIN_TABS = [
  { id: 'all',       label: 'All' },
  { id: 'light',     label: 'Lights' },
  { id: 'climate',   label: 'Climate' },
  { id: 'switch',    label: 'Switches' },
  { id: 'sensor',    label: 'Sensors' },
  { id: 'cover',     label: 'Covers' },
  { id: 'lock',      label: 'Locks' },
]

function entityDomain(entity_id) {
  return (entity_id || '').split('.')[0]
}

function friendlyName(entity) {
  return entity?.attributes?.friendly_name || entity?.entity_id || ''
}

function stateColor(state) {
  if (state === 'on') return 'text-orange-500 dark:text-orange-400'
  if (state === 'off') return 'text-charcoal-500 dark:text-charcoal-400'
  return 'text-charcoal-500 dark:text-charcoal-400'
}

// ── Entity tile ───────────────────────────────────────────────────────────────

function EntityTile({ entity, isFav, onToggleFav, onCall }) {
  const [busy, setBusy] = useState(false)
  const [localState, setLocalState] = useState(entity.state)
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const domain = entityDomain(entity.entity_id)
  const attrs = entity.attributes || {}

  useEffect(() => { setLocalState(entity.state) }, [entity.state])

  async function toggle() {
    if (busy) return
    setBusy(true)
    const next = localState === 'on' ? 'off' : 'on'
    setLocalState(next)
    try {
      await onCall(entity.entity_id, `turn_${next}`, {})
    } catch {
      setLocalState(localState)
    } finally {
      setBusy(false)
    }
  }

  async function setBrightness(pct) {
    setBusy(true)
    try { await onCall(entity.entity_id, 'turn_on', { brightness_pct: pct }) }
    finally { setBusy(false) }
  }

  function lockToggle() {
    if (busy) return
    setConfirmState({
      title: 'Confirm action',
      message: `${localState === 'locked' ? 'Unlock' : 'Lock'} ${friendlyName(entity)}?`,
      confirmLabel: localState === 'locked' ? 'Unlock' : 'Lock',
      danger: false,
      onConfirm: async () => {
        setConfirmState(null)
        setBusy(true)
        const svc = localState === 'locked' ? 'unlock' : 'lock'
        setLocalState(svc === 'lock' ? 'locked' : 'unlocked')
        try { await onCall(entity.entity_id, svc, {}) }
        catch { setLocalState(entity.state) }
        finally { setBusy(false) }
      },
    })
  }

  async function coverAction(svc) {
    setBusy(true)
    try { await onCall(entity.entity_id, svc, {}) }
    finally { setBusy(false) }
  }

  const isOn = localState === 'on'

  return (
    <>
    <div className={`card p-3 flex flex-col gap-2 relative ${busy ? 'opacity-70' : ''}`}>
      {/* Favourite star */}
      <button
        onClick={() => onToggleFav(entity.entity_id)}
        className={`btn-icon w-8 h-8 absolute top-1 right-1 ${isFav ? '!text-orange-500' : ''}`}
        title={isFav ? 'Remove from favourites' : 'Add to favourites'}
        aria-label={isFav ? 'Remove from favourites' : 'Add to favourites'}
      >
        <Star className="w-4 h-4" strokeWidth={1.75} fill={isFav ? 'currentColor' : 'none'} />
      </button>

      <p className="section-label pr-7 truncate">{domain}</p>
      <p className="font-medium text-sm text-fg leading-tight pr-7 break-words">{friendlyName(entity)}</p>

      {/* Light */}
      {domain === 'light' && (
        <>
          <button onClick={toggle} className={`text-left text-sm font-semibold ${stateColor(localState)}`}>
            {localState}
          </button>
          {isOn && attrs.brightness != null && (
            <input
              type="range" min={1} max={100}
              defaultValue={Math.round((attrs.brightness / 255) * 100)}
              onMouseUp={e => setBrightness(Number(e.target.value))}
              onTouchEnd={e => setBrightness(Number(e.target.value))}
              className="w-full accent-orange-500"
            />
          )}
        </>
      )}

      {/* Switch / binary_sensor */}
      {(domain === 'switch' || domain === 'input_boolean') && (
        <button onClick={toggle} className={`text-left text-sm font-semibold ${stateColor(localState)}`}>
          {localState}
        </button>
      )}

      {/* Binary sensor — read only */}
      {domain === 'binary_sensor' && (
        <p className={`text-sm font-semibold ${localState === 'on' ? 'text-green-600 dark:text-green-500' : 'text-charcoal-500 dark:text-charcoal-400'}`}>
          {attrs.device_class ? (localState === 'on' ? 'detected' : 'clear') : localState}
        </p>
      )}

      {/* Sensor — read only */}
      {domain === 'sensor' && (
        <p className="text-sm font-semibold">
          {localState}
          {attrs.unit_of_measurement ? ` ${attrs.unit_of_measurement}` : ''}
        </p>
      )}

      {/* Climate */}
      {domain === 'climate' && (
        <div className="text-sm space-y-1">
          <p className="font-semibold">{localState}</p>
          {attrs.current_temperature != null && (
            <p className="text-charcoal-500 dark:text-charcoal-400">
              Current: {attrs.current_temperature}{attrs.temperature_unit || '°'}
            </p>
          )}
          {attrs.temperature != null && (
            <p>Target: {attrs.temperature}{attrs.temperature_unit || '°'}</p>
          )}
        </div>
      )}

      {/* Cover */}
      {domain === 'cover' && (
        <div className="flex gap-1">
          <button onClick={() => coverAction('open_cover')}  className="btn-secondary text-xs flex-1 min-w-0 px-1 py-1.5">Open</button>
          <button onClick={() => coverAction('stop_cover')}  className="btn-secondary text-xs flex-1 min-w-0 px-1 py-1.5">Stop</button>
          <button onClick={() => coverAction('close_cover')} className="btn-secondary text-xs flex-1 min-w-0 px-1 py-1.5">Close</button>
        </div>
      )}

      {/* Lock */}
      {domain === 'lock' && (
        <button onClick={lockToggle} className={`text-left text-sm font-semibold ${localState === 'locked' ? 'text-green-600 dark:text-green-500' : 'text-red-500'}`}>
          {localState}
        </button>
      )}

      {/* Generic fallback */}
      {!['light','switch','input_boolean','binary_sensor','sensor','climate','cover','lock'].includes(domain) && (
        <p className={`text-sm font-semibold ${stateColor(localState)}`}>{localState}</p>
      )}
    </div>
    {confirmState && (
      <ConfirmDialog
        title={confirmState.title}
        message={confirmState.message}
        danger={confirmState.danger}
        confirmLabel={confirmState.confirmLabel}
        onConfirm={confirmState.onConfirm}
        onCancel={() => setConfirmState(null)}
      />
    )}
    </>
  )
}

// ── Scenes panel ──────────────────────────────────────────────────────────────

function ScenesPanel({ scenes, onActivate }) {
  if (!scenes.length) return null
  return (
    <div>
      <h3 className="section-label mb-2">Scenes</h3>
      <div className="flex flex-wrap gap-2">
        {scenes.map(s => (
          <button
            key={s.entity_id}
            onClick={() => onActivate(s.entity_id)}
            className="pill"
          >
            {friendlyName(s)}
          </button>
        ))}
      </div>
    </div>
  )
}

// ── HA Automations panel ──────────────────────────────────────────────────────

function AutomationsPanel({ automations, onTrigger }) {
  if (!automations.length) return null
  return (
    <div>
      <h3 className="section-label mb-2">Automations</h3>
      <div className="card overflow-hidden">
        {automations.map(a => (
          <div key={a.entity_id} className="row justify-between">
            <span className="text-sm min-w-0 break-words">{friendlyName(a)}</span>
            <button onClick={() => onTrigger(a.entity_id)} className="pill shrink-0">
              <Play className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden />
              Run
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function Home() {
  const [entities, setEntities]     = useState([])
  const [scenes, setScenes]         = useState([])
  const [haAutomations, setHaAutomations] = useState([])
  const [favourites, setFavourites] = useState([])
  const [tab, setTab]               = useState('all')
  const [loading, setLoading]       = useState(true)
  const [error, setError]           = useState(null)
  const [toast, setToast]           = useState(null)
  const pollRef = useRef(null)

  function showToast(msg, ok = true) {
    setToast({ msg, ok })
    setTimeout(() => setToast(null), 3000)
  }

  const loadAll = useCallback(async () => {
    try {
      const [ents, sc, autos, favs] = await Promise.all([
        homeApi.entities(),
        homeApi.scenes(),
        homeApi.automations(),
        homeApi.getFavourites(),
      ])
      setEntities(ents || [])
      setScenes(sc || [])
      setHaAutomations(autos || [])
      setFavourites(favs || [])
      setError(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
    pollRef.current = setInterval(loadAll, 30000)
    return () => clearInterval(pollRef.current)
  }, [loadAll])

  async function handleCall(entity_id, service, data) {
    await homeApi.callService(entity_id, { service, data })
    setTimeout(loadAll, 800)
  }

  async function handleActivateScene(entity_id) {
    try {
      await homeApi.activateScene(entity_id)
      showToast('Scene activated')
    } catch (e) {
      showToast(e.message, false)
    }
  }

  async function handleTriggerAutomation(entity_id) {
    try {
      await homeApi.triggerAutomation(entity_id)
      showToast('Automation triggered')
    } catch (e) {
      showToast(e.message, false)
    }
  }

  async function toggleFav(entity_id) {
    const next = favourites.includes(entity_id)
      ? favourites.filter(id => id !== entity_id)
      : [...favourites, entity_id]
    setFavourites(next)
    try { await homeApi.saveFavourites(next) }
    catch (e) { showToast(e.message, false) }
  }

  const filtered = tab === 'all'
    ? entities.filter(e => !['scene','automation'].includes(entityDomain(e.entity_id)))
    : entities.filter(e => entityDomain(e.entity_id) === tab)

  if (loading) {
    return (
      <div className="max-w-2xl mx-auto p-4">
        <p className="text-charcoal-500 dark:text-charcoal-400">Loading devices…</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-2xl mx-auto p-4 space-y-3">
        <h1 className="page-title">Home Assistant</h1>
        <div className="card p-4">
          <p className="text-red-500 text-sm">{error}</p>
          <p className="text-charcoal-500 dark:text-charcoal-400 text-sm mt-2">
            Configure your Home Assistant URL and token in <strong>Admin → Hosting</strong>.
          </p>
        </div>
      </div>
    )
  }

  if (!entities.length) {
    return (
      <div className="max-w-2xl mx-auto p-4 space-y-3">
        <h1 className="page-title">Home Assistant</h1>
        <div className="card p-4 text-center text-charcoal-500 dark:text-charcoal-400">
          <p className="text-3xl mb-2">💡</p>
          <p>No devices found. Connect Home Assistant in <strong>Admin → Hosting</strong>.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="max-w-2xl mx-auto p-4 space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <span className="flex items-center gap-2 min-w-0"><h1 className="page-title">Home Assistant</h1><HelpButton section="home-assistant" /></span>
      </div>

      {/* Toast */}
      {toast && (
        <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-sm text-white shadow-lg
          ${toast.ok ? 'bg-green-600' : 'bg-red-600'}`}>
          {toast.msg}
        </div>
      )}

      {/* Domain tabs */}
      <div className="tabs" role="tablist">
        {DOMAIN_TABS.map(t => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`tab${tab === t.id ? ' tab-on' : ''}`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Entity grid */}
      {filtered.length > 0 ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {filtered.map(e => (
            <EntityTile
              key={e.entity_id}
              entity={e}
              isFav={favourites.includes(e.entity_id)}
              onToggleFav={toggleFav}
              onCall={handleCall}
            />
          ))}
        </div>
      ) : (
        <p className="text-charcoal-500 dark:text-charcoal-400 text-sm">No devices in this category.</p>
      )}

      {/* Scenes */}
      <ScenesPanel scenes={scenes} onActivate={handleActivateScene} />

      {/* HA Automations */}
      <AutomationsPanel automations={haAutomations} onTrigger={handleTriggerAutomation} />

    </div>
  )
}
