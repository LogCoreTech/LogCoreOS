import { useEffect, useState, useCallback, useRef, useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Archive, ArchiveRestore, CheckSquare, ChevronLeft, FolderInput, FolderPlus, House, Lock,
  MoreHorizontal, Pencil, SquarePen, Trash2,
} from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import SimpleFormModal from '../../../components/SimpleFormModal'
import Sheet, { SheetRow } from '../../../components/frame/Sheet'
import { notes as notesApi } from './api'
import { tags as tagsApi } from '../../../lib/api'
import TagInput from '../../../components/TagInput'
import ConfirmDialog from '../../../components/ConfirmDialog'
import SelectCheckbox from '../../../components/SelectCheckbox'
import BulkActionBar from '../../../components/BulkActionBar'
import useBulkSelect from '../../../lib/useBulkSelect'
import { useToast } from '../../../lib/toast'
import useEscapeToClose from '../../../lib/useEscapeToClose'
import useFocusTrap from '../../../lib/useFocusTrap'
import useScrollLock from '../../../lib/useScrollLock'

// Notes, redesigned 2026-11-30 to read like Apple Notes (mockup
// ALTAIR/projects/logcoreos/ui-redesign/mockups/notes.html): one list of
// notes, newest first, grouped "This week" / "Earlier", each row its title,
// when it changed in words and its first line (`preview`, from the list API);
// folders are a row of pills; 🏠 marks a family note; one "New note" button;
// Select / Show archived / New folder / Trash live in the ⋯ menu. A note's
// own actions (rename, move, archive, Mine/Family, delete) are in its ⋯, on
// the open note and on the row (computers). Phones show the list or the
// open note; from 768 px they sit side by side.

function parentOf(path) {
  const slash = path.lastIndexOf('/')
  return slash === -1 ? '' : path.slice(0, slash)
}

// A note or folder is yours to manage when it's yours, or a family one a
// Parent may change (_access 'edit'); everyone else only reads it.
function canManageNode(node) {
  return !node._owner || node._access === 'edit'
}

function itemKey(item) {
  return `${item._owner || ''}:${item.path}`
}

function startOfDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate())
}

// Whole days between a note's change time and today (0 = today).
function daysAgo(iso, now) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return Infinity
  return Math.round((startOfDay(now) - startOfDay(d)) / 86400000)
}

// "Today", "Yesterday", "Thu" (this week), "Nov 18", "Nov 18, 2024".
function changedWords(iso, now) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const n = daysAgo(iso, now)
  if (n <= 0) return 'Today'
  if (n === 1) return 'Yesterday'
  if (n < 7) return d.toLocaleDateString(undefined, { weekday: 'short' })
  return d.getFullYear() === now.getFullYear()
    ? d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

// The list's first line for a note just saved here, so the row updates
// without a reload. A light copy of notes_service.preview_of (the server's
// version is what the list shows after the next load).
function previewOf(text, name) {
  let body = text || ''
  const front = /^---\s*\n[\s\S]*?\n---\s*(?:\n|$)/.exec(body)
  if (front) body = body.slice(front[0].length)
  for (const raw of body.split('\n')) {
    let line = raw.trim()
    if (!line || line.startsWith('```') || /^[-*_=]+$/.test(line)) continue
    line = line.replace(/^(#{1,6}\s+|[-*+]\s+(\[[ xX]\]\s+)?|\d+[.)]\s+|>\s*)/, '')
      .replaceAll('**', '').replaceAll('__', '').replaceAll('`', '').trim()
    if (!line || (name && line.toLowerCase() === name.trim().toLowerCase())) continue
    return line.length > 140 ? `${line.slice(0, 139).trimEnd()}…` : line
  }
  return ''
}

// A 44 px tap area on phones around a smaller-looking control.
const HIT44 = "relative before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-[''] md:before:hidden"

function FamilyMark({ node }) {
  if (node.scope !== 'family') return null
  const from = node._owner && node._owner !== 'household' ? `Family note from ${node._owner}` : 'Family: everyone sees this'
  return <span className="shrink-0 text-sm leading-none" title={from} aria-label={from}>🏠</span>
}

// ── A note's (or folder's) own actions ───────────────────────────────────────

function ItemMenu({ node, onClose, onRename, onMove, onDelete, onScope, onArchive }) {
  const own = !node._owner
  const canManage = canManageNode(node)
  const isFamily = node.scope === 'family'
  const folder = node.type === 'folder'
  const what = folder ? 'folder' : 'note'
  const run = fn => () => { onClose(); fn(node) }
  return (
    <Sheet open onClose={onClose} title={`${node.name} options`} anchor="right">
      <div className="px-4 pt-3 pb-2">
        <p className="text-sm font-semibold truncate">{node.name}</p>
        {!canManage && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-0.5">
            {node._owner && node._owner !== 'household' ? `${node._owner}'s family ${what}. ` : ''}You can read it, not change it.
          </p>
        )}
      </div>
      {canManage && (
        <div className="px-2 pb-2">
          <SheetRow icon={<Pencil className="w-5 h-5" strokeWidth={1.75} />} label={`Rename ${what}`} onClick={run(onRename)} />
          {!folder && <SheetRow icon={<FolderInput className="w-5 h-5" strokeWidth={1.75} />} label="Move to folder" onClick={run(onMove)} />}
          <SheetRow
            icon={node.archived ? <ArchiveRestore className="w-5 h-5" strokeWidth={1.75} /> : <Archive className="w-5 h-5" strokeWidth={1.75} />}
            label={node.archived ? `Unarchive ${what}` : `Archive ${what}`}
            onClick={run(onArchive)}
          />
          {own && (
            <SheetRow
              icon={isFamily ? <Lock className="w-5 h-5" strokeWidth={1.75} /> : <House className="w-5 h-5" strokeWidth={1.75} />}
              label={isFamily ? 'Make it mine only' : 'Share with family'}
              onClick={() => { onClose(); onScope(node, isFamily ? 'private' : 'family') }}
            />
          )}
          <SheetRow danger icon={<Trash2 className="w-5 h-5" strokeWidth={1.75} />} label={`Delete ${what}…`} onClick={run(onDelete)} />
        </div>
      )}
    </Sheet>
  )
}

// ── One note row ──────────────────────────────────────────────────────────────

function NoteRow({ node, now, isOpen, selectMode, selected, onOpen, onToggleSelect, onMenu, onPointerDown, dragActive }) {
  const manageable = canManageNode(node)
  const when = changedWords(node.modified_at, now)
  function activate() {
    if (selectMode) { if (manageable) onToggleSelect(node) } else onOpen(node)
  }
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={activate}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); activate() } }}
      onPointerDown={e => { if (!selectMode && manageable) onPointerDown(e, node) }}
      style={dragActive ? { touchAction: 'none' } : undefined}
      aria-current={isOpen ? 'true' : undefined}
      className={`group flex items-center gap-2 pl-4 pr-2 py-3 min-h-[3.5rem] border-t border-charcoal-200 dark:border-charcoal-800 first:border-t-0 cursor-pointer transition-colors focus-visible:outline-none focus-visible:bg-charcoal-100 dark:focus-visible:bg-charcoal-800 ${
        isOpen ? 'bg-orange-500/10' : 'hover:bg-charcoal-50 dark:hover:bg-charcoal-900/40'
      }`}
    >
      {selectMode && manageable && (
        <SelectCheckbox checked={selected} onChange={() => onToggleSelect(node)} label={`Select ${node.name}`} className="inline-flex -ml-3" />
      )}
      <div className="flex-1 min-w-0">
        <p className={`text-[15px] font-semibold truncate ${node.archived ? 'text-charcoal-500 dark:text-charcoal-400' : 'text-fg'}`}>{node.name.replace(/\.md$/i, '')}</p>
        <p className="text-sm truncate mt-0.5 text-charcoal-500 dark:text-charcoal-400">
          <span className="font-medium text-charcoal-700 dark:text-charcoal-200">{when}</span>
          {node.archived && <span> · Archived</span>}
          {node.preview && <span>&ensp;{node.preview}</span>}
        </p>
      </div>
      <FamilyMark node={node} />
      {!selectMode && (
        <button
          type="button"
          onClick={e => { e.stopPropagation(); onMenu(node) }}
          onPointerDown={e => e.stopPropagation()}
          className="btn-icon-sm shrink-0 hidden md:inline-flex md:opacity-0 md:group-hover:opacity-100 focus-visible:opacity-100"
          title="Note options"
          aria-label={`Options for ${node.name}`}
        >
          <MoreHorizontal className="w-4 h-4" strokeWidth={1.75} />
        </button>
      )}
    </div>
  )
}

export default function Notes() {
  const toast = useToast()
  const navigate = useNavigate()
  const bulkSelect = useBulkSelect(item => item.path)
  const [bulkDeleting, setBulkDeleting] = useState(false)
  const [items, setItems]           = useState([])
  const [loading, setLoading]       = useState(true)
  const [folder, setFolder]         = useState('')      // the folder pill picked ('' = All)
  const [selectedPath, setSelectedPath] = useState(null) // the open note
  const [note, setNote]             = useState(null)    // {path, name, content, modified_at, tags, scope, owner}
  const [editContent, setEditContent] = useState('')
  const [saving, setSaving]         = useState(false)
  const [saved, setSaved]           = useState(false)
  const [error, setError]           = useState('')
  const [itemMenu, setItemMenu]     = useState(null)    // a node whose ⋯ is open
  const [pageMenu, setPageMenu]     = useState(false)
  const [modal, setModal]           = useState(null)    // {type, item?}
  const [modalInput, setModalInput] = useState('')
  const [modalTarget, setModalTarget] = useState('')
  const [modalBusy, setModalBusy]   = useState(false)
  const [showList, setShowList]     = useState(true)    // phones: list or note
  const [showArchived, setShowArchived] = useState(false)
  const [tagSuggestions, setTagSuggestions] = useState([])
  const [dragActive, setDragActive] = useState(false)
  const [overFolder, setOverFolder] = useState(null)    // folder path ('' = All/top level) under the pointer
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const [searchParams, setSearchParams] = useSearchParams()
  const modalCardRef = useRef(null)
  useEscapeToClose(() => setModal(null))
  // `modal` drives which of the mutually-exclusive form blocks below is
  // mounted; passing it as `active` re-runs the trap for each fresh card.
  useFocusTrap(modalCardRef, !!modal)
  useScrollLock(!!modal)

  const loadGeneration = useRef(0)
  const autoSaveTimer = useRef(null)
  const textareaRef = useRef(null)
  const dragRef = useRef(null)
  const overFolderRef = useRef(null)
  // What is on the server for the open note, so opening a note (or an
  // unchanged one) never writes it again and moves it to the top as "Today".
  const lastSavedRef = useRef({ path: null, content: '' })
  const liveRef = useRef({ note: null, content: '' })
  liveRef.current = { note, content: editContent }

  const now = useMemo(() => new Date(), [items]) // eslint-disable-line react-hooks/exhaustive-deps

  // Deep link (?path=<note path>) — dashboard nav-button clicks land here.
  useEffect(() => {
    const target = searchParams.get('path')
    if (!target || loading) return
    openNote(target)
    searchParams.delete('path')
    setSearchParams(searchParams, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, searchParams])

  // The + New menu's "create" link.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    openModal('newNote')
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])

  const load = useCallback(async () => {
    // Only the most recently STARTED load may apply: an older, slower
    // response must never overwrite a newer list (a deleted note once
    // reappeared that way).
    const myGeneration = ++loadGeneration.current
    setLoading(true)
    try {
      const data = await notesApi.list(showArchived)
      if (loadGeneration.current !== myGeneration) return
      setItems(data)
    } catch {
      if (loadGeneration.current === myGeneration) setError('Could not load notes.')
    } finally {
      if (loadGeneration.current === myGeneration) setLoading(false)
    }
  }, [showArchived])

  useEffect(() => { load() }, [load])

  // ── Saving ──────────────────────────────────────────────────────────────────

  const selectedItem = items.find(i => i.path === selectedPath && i.type === 'note')
  const readOnly = selectedItem?._access === 'read'

  async function saveContent(path, content) {
    if (!path || readOnly) return
    if (lastSavedRef.current.path === path && lastSavedRef.current.content === content) return
    setSaving(true)
    setError('')
    try {
      const result = await notesApi.update(path, content)
      lastSavedRef.current = { path, content }
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
      // The server's own time, in the same form as the rest of the list.
      const stamp = result?.modified_at || new Date().toISOString()
      setItems(prev => prev.map(i => (i.type === 'note' && i.path === path && !i._owner === !liveRef.current.note?._foreign)
        ? { ...i, modified_at: stamp, preview: previewOf(content, i.name) }
        : i))
    } catch (e) {
      setError(e.message || 'Save failed.')
    } finally {
      setSaving(false)
    }
  }

  // Save what's typed before leaving the open note (another note, Back, a
  // move or rename), instead of losing the last second and a half of typing.
  function flushSave() {
    clearTimeout(autoSaveTimer.current)
    const { note: open, content } = liveRef.current
    if (open) return saveContent(open.path, content)
    return Promise.resolve()
  }

  // Auto-save 1.5 s after the user stops typing
  useEffect(() => {
    if (!note) return
    clearTimeout(autoSaveTimer.current)
    autoSaveTimer.current = setTimeout(() => { saveContent(note.path, editContent) }, 1500)
    return () => clearTimeout(autoSaveTimer.current)
  }, [editContent]) // eslint-disable-line react-hooks/exhaustive-deps

  async function openNote(path) {
    setError('')
    await flushSave()
    try {
      const data = await notesApi.get(path)
      const listed = items.find(i => i.path === path && i.type === 'note')
      lastSavedRef.current = { path, content: data.content }
      setNote({ ...data, _foreign: !!listed?._owner })
      setEditContent(data.content)
      setSelectedPath(path)
      setShowList(false)
    } catch {
      setError('Could not load note.')
    }
  }

  async function closeNote() {
    await flushSave()
    setShowList(true)
    if (window.innerWidth < 768) { setNote(null); setSelectedPath(null) }
  }

  useEffect(() => {
    if (!note) return
    tagsApi.list(false).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [note?.path]) // eslint-disable-line react-hooks/exhaustive-deps

  // The textarea grows with its content; the editor's scroll area (not the
  // textarea) scrolls, so the title and tags scroll away with the note.
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [editContent, note?.path])

  async function saveTags(newTags) {
    if (!note || readOnly) return
    setNote(prev => ({ ...prev, tags: newTags }))
    try {
      await notesApi.setTags(note.path, newTags)
    } catch {
      setError('Could not save tags.')
    }
  }

  // ── Archive, Mine/Family ────────────────────────────────────────────────────

  async function handleArchiveToggle(node) {
    try {
      await notesApi.setArchived(node.path, !node.archived)
      if (node.type === 'folder' && !node.archived && !showArchived && folder === node.path) setFolder('')
      await load()
    } catch (e) {
      setError(e.message || 'Could not update archive state.')
    }
  }

  function handleScope(node, scope) {
    const what = node.type === 'folder' ? `every note in "${node.name}"` : `"${node.name}"`
    setConfirmState(scope === 'family'
      ? {
          title: 'Share with family',
          message: `Everyone in the family will see ${what}. Parents can also edit it. You can make it yours only again any time.`,
          confirmLabel: 'Share',
          onConfirm: async () => {
            setConfirmState(null)
            try {
              await notesApi.setScope(node.path, 'family')
              if (note?.path === node.path) setNote(prev => ({ ...prev, scope: 'family' }))
              load()
            } catch (e) { setError(e.message || 'Could not share.') }
          },
        }
      : {
          title: 'Make it mine only',
          message: `Only you will see ${what} again.`,
          confirmLabel: 'Make private',
          onConfirm: async () => {
            setConfirmState(null)
            try {
              await notesApi.setScope(node.path, 'private')
              if (note?.path === node.path) setNote(prev => ({ ...prev, scope: 'private' }))
              load()
            } catch (e) { setError(e.message || 'Could not change it.') }
          },
        })
  }

  // ── Drag a note onto a folder pill (mouse drag, touch long-press) ───────────

  async function moveNoteTo(node, targetFolder) {
    if (!node || node.type !== 'note') return
    if (parentOf(node.path) === targetFolder) return  // already there
    const toPath = targetFolder ? `${targetFolder}/${node.name}` : node.name
    try {
      if (note?.path === node.path) await flushSave()
      await notesApi.move(node.path, toPath, 'note')
      if (note?.path === node.path) {
        lastSavedRef.current = { ...lastSavedRef.current, path: toPath }
        setNote(prev => ({ ...prev, path: toPath }))
        setSelectedPath(toPath)
      }
      await load()
    } catch (e) {
      setError(e.message || 'Could not move note.')
    }
  }

  function startNoteDrag(e, node) {
    if (e.pointerType === 'mouse' && e.button !== 0) return
    dragRef.current = { node, startX: e.clientX, startY: e.clientY, active: false }
    let longPress = null

    const begin = () => {
      if (!dragRef.current) return
      dragRef.current.active = true
      setDragActive(true)
      document.body.style.userSelect = 'none'
    }
    if (e.pointerType === 'touch') longPress = setTimeout(begin, 350)

    const onMove = ev => {
      const d = dragRef.current
      if (!d) return
      const dist = Math.hypot(ev.clientX - d.startX, ev.clientY - d.startY)
      if (!d.active) {
        if (e.pointerType === 'touch') {
          if (dist > 10) cleanup()   // moved before long-press → treat as scroll, abort
          return
        }
        if (dist < 8) return          // mouse: small movement, not a drag yet
        begin()
      }
      ev.preventDefault()
      const el = document.elementFromPoint(ev.clientX, ev.clientY)
      const holder = el && el.closest('[data-folder-path]')
      const path = holder ? holder.getAttribute('data-folder-path') : null
      overFolderRef.current = path
      setOverFolder(path)
    }
    const onUp = () => {
      const d = dragRef.current
      const wasDrag = d && d.active
      if (wasDrag && overFolderRef.current !== null) moveNoteTo(d.node, overFolderRef.current)
      cleanup()
      // A finished drag must not also open the note it started on.
      if (wasDrag) {
        window.addEventListener('click', swallowClick, { capture: true, once: true })
        setTimeout(() => window.removeEventListener('click', swallowClick, { capture: true }), 0)
      }
    }
    function swallowClick(ev) { ev.stopPropagation(); ev.preventDefault() }
    function cleanup() {
      clearTimeout(longPress)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', onUp)
      dragRef.current = null
      overFolderRef.current = null
      setDragActive(false)
      setOverFolder(null)
      document.body.style.userSelect = ''
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
    window.addEventListener('pointercancel', onUp)
  }

  // ── New note / folder ───────────────────────────────────────────────────────

  async function handleCreateNote() {
    const name = modalInput.trim()
    if (!name) return
    const path = folder ? `${folder}/${name}` : name
    setModalBusy(true)
    setError('')
    try {
      await notesApi.create(path, '')
      await load()
      setModal(null)
      openNote(path)
    } catch (e) {
      setError(e.message || 'Could not create note.')
      setModalBusy(false)
    }
  }

  async function handleCreateFolder() {
    const name = modalInput.trim()
    if (!name) return
    const path = folder ? `${folder}/${name}` : name
    setModalBusy(true)
    setError('')
    try {
      await notesApi.createFolder(path)
      await load()
      setModal(null)
      setFolder(path)
    } catch (e) {
      setError(e.message || 'Could not create folder.')
      setModalBusy(false)
    }
  }

  // ── Rename / move / delete ──────────────────────────────────────────────────

  function followMove(fromPath, toPath, type) {
    // Keep the open note and the picked folder pointing at the moved item.
    if (note && (note.path === fromPath || (type === 'folder' && note.path.startsWith(`${fromPath}/`)))) {
      const nextPath = toPath + note.path.slice(fromPath.length)
      lastSavedRef.current = { ...lastSavedRef.current, path: nextPath }
      setNote(prev => ({ ...prev, path: nextPath, name: nextPath.split('/').pop() }))
      setSelectedPath(nextPath)
    }
    if (type === 'folder' && (folder === fromPath || folder.startsWith(`${fromPath}/`))) {
      setFolder(toPath + folder.slice(fromPath.length))
    }
  }

  async function handleRename() {
    const newName = modalInput.trim()
    if (!newName || !modal?.item) return
    const item = modal.item
    const parent = parentOf(item.path)
    const toPath = parent ? `${parent}/${newName}` : newName
    setModalBusy(true)
    setError('')
    try {
      if (note?.path === item.path) await flushSave()
      await notesApi.move(item.path, toPath, item.type)
      followMove(item.path, toPath, item.type)
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not rename.')
      setModalBusy(false)
    }
  }

  async function handleMove() {
    if (!modal?.item) return
    const item = modal.item
    const toPath = modalTarget ? `${modalTarget}/${item.name}` : item.name
    setModalBusy(true)
    setError('')
    try {
      if (note?.path === item.path) await flushSave()
      await notesApi.move(item.path, toPath, 'note')
      followMove(item.path, toPath, 'note')
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not move note.')
      setModalBusy(false)
    }
  }

  async function handleDelete() {
    if (!modal?.item) return
    const item = modal.item
    setModalBusy(true)
    setError('')
    try {
      if (item.type === 'note') {
        await notesApi.remove(item.path)
        if (note?.path === item.path) { clearTimeout(autoSaveTimer.current); setNote(null); setSelectedPath(null); setShowList(true) }
      } else {
        await notesApi.removeFolder(item.path)
        if (note?.path.startsWith(item.path + '/') || note?.path === item.path) {
          clearTimeout(autoSaveTimer.current); setNote(null); setSelectedPath(null); setShowList(true)
        }
        if (folder === item.path || folder.startsWith(`${item.path}/`)) setFolder('')
      }
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not delete.')
      setModalBusy(false)
    }
  }

  async function handleBulkDelete() {
    setConfirmState(null)
    setBulkDeleting(true)
    try {
      const selectedItems = items.filter(i => bulkSelect.selected.has(i.path))
      const folderPaths = selectedItems.filter(i => i.type === 'folder').map(i => i.path)
      const survivors = selectedItems.filter(
        i => !folderPaths.some(fp => i.path !== fp && i.path.startsWith(`${fp}/`))
      )
      const result = await notesApi.bulkDelete(survivors.map(i => ({ path: i.path, type: i.type })))
      const deletedSet = new Set(result.deleted)
      const deletedFolders = survivors
        .filter(i => i.type === 'folder' && deletedSet.has(i.path))
        .map(i => i.path)
      if (note && (deletedSet.has(note.path) || deletedFolders.some(fp => note.path.startsWith(`${fp}/`)))) {
        clearTimeout(autoSaveTimer.current)
        setNote(null)
        setSelectedPath(null)
        setShowList(true)
      }
      if (result.failed?.length) {
        toast.error(`${result.deleted.length} deleted, ${result.failed.length} couldn't be deleted.`)
      } else {
        toast.success(`${result.deleted.length} item${result.deleted.length === 1 ? '' : 's'} deleted`)
      }
      bulkSelect.stop()
      load()
    } catch (err) {
      toast.error(err.message || 'Bulk delete failed.')
    } finally {
      setBulkDeleting(false)
    }
  }

  function confirmBulkDelete() {
    setConfirmState({
      title: 'Delete selected notes?',
      message: `${bulkSelect.count} item${bulkSelect.count === 1 ? '' : 's'} will be moved to Trash.`,
      danger: true,
      confirmLabel: 'Delete',
      onConfirm: handleBulkDelete,
    })
  }

  function openModal(type, item = null) {
    setModalInput(type === 'rename' ? item?.name || '' : '')
    setModalTarget('')
    setModalBusy(false)
    setModal({ type, item })
  }

  // The ✕ keeps an in-progress error on screen; Cancel clears it.
  function closeModal() { setModal(null) }
  function cancelModal() { setModal(null); setError('') }

  // ── What the list shows ─────────────────────────────────────────────────────

  // Folder pills: one per path (your own copy first when a family member has
  // a folder of the same name), so picking it shows every note under it.
  const folderPills = useMemo(() => {
    const byPath = new Map()
    for (const f of items) {
      if (f.type !== 'folder') continue
      const have = byPath.get(f.path)
      if (!have || (have._owner && !f._owner)) byPath.set(f.path, f)
    }
    return [...byPath.values()].sort((a, b) => a.path.localeCompare(b.path, undefined, { sensitivity: 'base' }))
  }, [items])
  const folderPaths = folderPills.map(f => f.path)

  useEffect(() => {
    // The picked folder went away (deleted elsewhere, archived and hidden).
    if (folder && !loading && !folderPaths.includes(folder)) setFolder('')
  }, [loading, folderPaths.join('|')]) // eslint-disable-line react-hooks/exhaustive-deps

  const visibleNotes = useMemo(() => items
    .filter(i => i.type === 'note')
    .filter(i => !folder || i.path.startsWith(`${folder}/`))
    .sort((a, b) => (Date.parse(b.modified_at) || 0) - (Date.parse(a.modified_at) || 0)),
  [items, folder])
  const thisWeek = visibleNotes.filter(n => daysAgo(n.modified_at, now) < 7)
  const earlier = visibleNotes.filter(n => daysAgo(n.modified_at, now) >= 7)

  function folderLabel(path) {
    return path.split('/').join(' › ')
  }

  // ── The list pane ───────────────────────────────────────────────────────────

  const rowProps = {
    now,
    selectMode: bulkSelect.active,
    onOpen: n => openNote(n.path),
    onToggleSelect: bulkSelect.toggle,
    onMenu: n => setItemMenu(n),
    onPointerDown: startNoteDrag,
    dragActive,
  }

  function group(label, list) {
    if (list.length === 0) return null
    return (
      <section className="mb-6">
        <h2 className="section-label px-1 mb-2">{label}</h2>
        <div className="card overflow-hidden">
          {list.map(n => (
            <NoteRow
              key={itemKey(n)}
              node={n}
              isOpen={note?.path === n.path && !!note?._foreign === !!n._owner}
              selected={bulkSelect.isSelected(n)}
              {...rowProps}
            />
          ))}
        </div>
      </section>
    )
  }

  const pillClass = (on, path) => `pill ${HIT44} ${on ? 'pill-on' : ''} ${
    dragActive && overFolder === path ? 'ring-2 ring-orange-500 ring-offset-1 ring-offset-page' : ''
  }`

  const listPane = (
    <div className="flex flex-col h-full min-h-0">
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 pt-4 pb-6">
        {/* Header: title + help, ⋯ and the one filled button */}
        <div className="flex items-center gap-1 flex-wrap mb-3">
          <span className="flex items-center gap-1 min-w-0 flex-1">
            <h1 className="page-title text-[28px]">Notes</h1>
            <HelpButton section="notes" />
          </span>
          <button type="button" onClick={() => setPageMenu(true)} className="btn-icon w-11 h-11" title="More" aria-label="More notes actions">
            <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
          </button>
          <button type="button" onClick={() => openModal('newNote')} className="btn-primary">
            <SquarePen className="w-4 h-4" strokeWidth={1.75} /> New note
          </button>
        </div>

        {/* Folders as pills; each is also a drop target for a dragged note */}
        {folderPills.length > 0 && (
          <div className="flex flex-wrap items-center gap-x-2 gap-y-3 mb-5" role="group" aria-label="Folders">
            <button type="button" data-folder-path="" onClick={() => setFolder('')} className={pillClass(folder === '', '')} aria-pressed={folder === ''}>
              All
            </button>
            {folderPills.map(f => (
              <span key={itemKey(f)} className="inline-flex items-center gap-0.5">
                <button
                  type="button"
                  data-folder-path={f.path}
                  onClick={() => setFolder(prev => (prev === f.path ? '' : f.path))}
                  className={`${pillClass(folder === f.path, f.path)} max-w-[14rem]`}
                  aria-pressed={folder === f.path}
                  title={f.path}
                >
                  <span className={`truncate min-w-0 ${f.archived ? 'line-through opacity-70' : ''}`}>{folderLabel(f.path)}</span>
                  {f.scope === 'family' && <span className="text-xs leading-none" aria-label="Family folder">🏠</span>}
                </button>
                {folder === f.path && (
                  <button
                    type="button"
                    onClick={() => setItemMenu(f)}
                    className="btn-icon w-11 h-11 md:w-8 md:h-8 -my-1.5"
                    title="Folder options"
                    aria-label={`Options for the ${f.name} folder`}
                  >
                    <MoreHorizontal className="w-4 h-4" strokeWidth={1.75} />
                  </button>
                )}
              </span>
            ))}
          </div>
        )}

        {bulkSelect.active && (
          <div className="flex items-center justify-between gap-2 mb-3 text-sm text-charcoal-500 dark:text-charcoal-400">
            <span>Tap notes to select them.</span>
            <button type="button" onClick={bulkSelect.stop} className="btn-ghost min-h-11 md:min-h-0">Done</button>
          </div>
        )}
        <BulkActionBar
          count={bulkSelect.count}
          onCancel={bulkSelect.stop}
          actions={[
            { label: 'Delete', variant: 'danger', busy: bulkDeleting, onClick: confirmBulkDelete },
          ]}
        />
        {showArchived && (
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-3">
            Showing archived notes too.{' '}
            <button type="button" onClick={() => setShowArchived(false)} className="font-medium text-orange-600 dark:text-orange-400 hover:underline">Hide them</button>
          </p>
        )}
        {error && !modal && <p className="text-red-500 text-sm mb-3">{error}</p>}

        {loading && items.length === 0 ? (
          <div className="card overflow-hidden">
            {[1, 2, 3].map(i => (
              <div key={i} className="px-4 py-3 border-t first:border-t-0 border-charcoal-200 dark:border-charcoal-800">
                <div className="h-4 w-1/2 rounded bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />
                <div className="h-3 w-3/4 mt-2 rounded bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />
              </div>
            ))}
          </div>
        ) : visibleNotes.length === 0 ? (
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 px-1 py-6">
            {folder ? `Nothing in ${folderLabel(folder)} yet.` : 'No notes yet.'}{' '}
            <button type="button" onClick={() => openModal('newNote')} className="font-medium text-orange-600 dark:text-orange-400 hover:underline">
              Write one
            </button>
          </p>
        ) : (
          <>
            {group('This week', thisWeek)}
            {group('Earlier', earlier)}
          </>
        )}
      </div>
    </div>
  )

  // ── The open note ───────────────────────────────────────────────────────────

  const openNode = note ? (selectedItem || { ...note, type: 'note', _owner: note._foreign ? note.owner || 'household' : undefined }) : null
  const statusWord = readOnly ? 'Read only' : saving ? 'Saving…' : saved ? 'Saved' : ''

  const editor = note ? (
    <div className="flex flex-col h-full min-w-0 min-h-0">
      <div className="flex items-center gap-1 px-2 md:px-4 py-1.5 border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
        <button type="button" onClick={closeNote} className="btn-ghost px-2 min-h-11 md:hidden shrink-0">
          <ChevronLeft className="w-4 h-4" strokeWidth={1.75} /> Notes
        </button>
        <p className="flex-1 min-w-0 truncate text-xs text-charcoal-500 dark:text-charcoal-400 px-1">
          {parentOf(note.path) ? folderLabel(parentOf(note.path)) : ''}
        </p>
        <span className="text-xs text-charcoal-500 dark:text-charcoal-400 shrink-0 px-1" aria-live="polite">{statusWord}</span>
        <button type="button" onClick={() => setItemMenu(openNode)} className="btn-icon w-11 h-11 shrink-0" title="Note options" aria-label="Note options">
          <MoreHorizontal className="w-5 h-5" strokeWidth={1.75} />
        </button>
      </div>

      {error && <p className="text-red-500 text-sm px-4 py-2 shrink-0">{error}</p>}

      {/* This div (not the textarea) is the scroll boundary; the textarea
          grows to its content, so title, tags and text scroll as one. */}
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain">
        <div className="max-w-3xl mx-auto w-full">
          <div className="px-4 pt-5 pb-2">
            <h2 className="font-display text-2xl font-semibold text-fg break-words">{note.name}</h2>
            <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mt-1 flex items-center gap-1.5 flex-wrap">
              {note.modified_at && <span>Changed {changedWords(selectedItem?.modified_at || note.modified_at, new Date()).toLowerCase()}</span>}
              {(selectedItem?.scope || note.scope) === 'family' && (
                <span>· 🏠 Family{note._foreign && note.owner ? `, from ${note.owner}` : ''}</span>
              )}
            </p>
          </div>
          {!readOnly && (
            <div className="px-4 py-2">
              <TagInput value={note.tags || []} onChange={saveTags} suggestions={tagSuggestions} placeholder="Add a tag…" />
            </div>
          )}
          {readOnly && (note.tags || []).length > 0 && (
            <div className="flex flex-wrap gap-1.5 px-4 py-2">
              {note.tags.map(tag => <span key={tag} className="chip">{tag}</span>)}
            </div>
          )}
          <textarea
            ref={textareaRef}
            value={editContent}
            onChange={e => setEditContent(e.target.value)}
            spellCheck={false}
            readOnly={readOnly}
            placeholder="Start writing…"
            aria-label={`${note.name} text`}
            // 16 px so iOS Safari never zooms into it.
            className="w-full text-base px-4 pt-2 pb-10 bg-transparent text-fg resize-none focus:outline-none leading-relaxed overflow-x-hidden overflow-y-hidden block"
          />
        </div>
      </div>
    </div>
  ) : (
    <div className="flex-1 flex items-center justify-center p-6 text-center text-charcoal-500 dark:text-charcoal-400">
      <div>
        <p className="font-display text-xl text-fg">Pick a note</p>
        <p className="text-sm mt-1">It opens here, ready to write in.</p>
      </div>
    </div>
  )

  return (
    // Fills what the frame leaves under the Notes | Journal tabs (flex-1 in
    // <main>'s column, like Chat), bleeding to the side edges only.
    <div className="flex-1 min-h-[24rem] flex overflow-hidden -mx-4 min-[900px]:-mx-8 border-t border-charcoal-200 dark:border-charcoal-800">
      <div className={`${showList ? 'flex' : 'hidden'} md:flex flex-col w-full md:w-80 lg:w-96 shrink-0 min-w-0 md:border-r border-charcoal-200 dark:border-charcoal-800 bg-page`}>
        {listPane}
      </div>

      <div className={`${showList ? 'hidden' : 'flex'} md:flex flex-col flex-1 min-w-0 bg-white dark:bg-charcoal-900`}>
        {editor}
      </div>

      {/* The page's ⋯: the rarely used things */}
      <Sheet open={pageMenu} onClose={() => setPageMenu(false)} title="Notes menu" anchor="right">
        <div className="px-2 py-2">
          <SheetRow
            icon={<FolderPlus className="w-5 h-5" strokeWidth={1.75} />}
            label="New folder"
            hint={folder ? `Inside ${folderLabel(folder)}` : undefined}
            onClick={() => { setPageMenu(false); openModal('newFolder') }}
          />
          <SheetRow
            icon={<CheckSquare className="w-5 h-5" strokeWidth={1.75} />}
            label={bulkSelect.active ? 'Stop selecting' : 'Select'}
            onClick={() => { setPageMenu(false); bulkSelect.active ? bulkSelect.stop() : bulkSelect.setActive(true) }}
          />
          <SheetRow
            icon={<Archive className="w-5 h-5" strokeWidth={1.75} />}
            label={showArchived ? 'Hide archived' : 'Show archived'}
            onClick={() => { setPageMenu(false); setShowArchived(s => !s) }}
          />
          <SheetRow
            icon={<Trash2 className="w-5 h-5" strokeWidth={1.75} />}
            label="Trash"
            hint="Deleted notes, to bring back"
            onClick={() => { setPageMenu(false); navigate('/trash?module=notes') }}
          />
        </div>
      </Sheet>

      {itemMenu && (
        <ItemMenu
          node={itemMenu}
          onClose={() => setItemMenu(null)}
          onRename={node => openModal('rename', node)}
          onMove={node => openModal('move', node)}
          onDelete={node => openModal(node.type === 'folder' ? 'deleteFolder' : 'deleteNote', node)}
          onScope={handleScope}
          onArchive={handleArchiveToggle}
        />
      )}

      {modal?.type === 'newNote' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="New note"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleCreateNote}
          submitLabel="Create"
          submitBusyLabel="Creating…"
          busy={modalBusy}
          submitDisabled={modalBusy || !modalInput.trim()}
          error={error}
        >
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-2">
            {folder ? `In ${folderLabel(folder)}.` : 'At the top level (pick a folder first to put it there).'}
          </p>
          <input
            autoFocus
            className="input w-full mb-3"
            placeholder="Note name"
            value={modalInput}
            onChange={e => setModalInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleCreateNote()}
          />
        </SimpleFormModal>
      )}

      {modal?.type === 'newFolder' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="New folder"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleCreateFolder}
          submitLabel="Create"
          submitBusyLabel="Creating…"
          busy={modalBusy}
          submitDisabled={modalBusy || !modalInput.trim()}
          error={error}
        >
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400 mb-2">
            {folder ? `Inside ${folderLabel(folder)}.` : 'At the top level.'}
          </p>
          <input
            autoFocus
            className="input w-full mb-3"
            placeholder="Folder name"
            value={modalInput}
            onChange={e => setModalInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleCreateFolder()}
          />
        </SimpleFormModal>
      )}

      {modal?.type === 'rename' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title={`Rename ${modal.item?.type === 'folder' ? 'folder' : 'note'}`}
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleRename}
          submitLabel="Rename"
          submitBusyLabel="Renaming…"
          busy={modalBusy}
          submitDisabled={modalBusy || !modalInput.trim()}
          error={error}
        >
          <input
            autoFocus
            className="input w-full mb-3"
            value={modalInput}
            onChange={e => setModalInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleRename()}
          />
        </SimpleFormModal>
      )}

      {modal?.type === 'move' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Move note"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleMove}
          submitLabel="Move"
          submitBusyLabel="Moving…"
          busy={modalBusy}
          submitDisabled={modalBusy}
          error={error}
        >
          <p className="text-sm text-charcoal-600 dark:text-charcoal-300 mb-2">
            Move <strong>{modal.item?.name}</strong> to:
          </p>
          <select
            className="input w-full mb-3"
            value={modalTarget}
            onChange={e => setModalTarget(e.target.value)}
          >
            <option value="">Top level (no folder)</option>
            {folderPaths
              .filter(f => f !== parentOf(modal.item?.path || ''))
              .map(f => <option key={f} value={f}>{folderLabel(f)}</option>)
            }
          </select>
        </SimpleFormModal>
      )}

      {modal?.type === 'deleteNote' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Delete note?"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleDelete}
          submitLabel="Delete"
          submitBusyLabel="Deleting…"
          busy={modalBusy}
          submitDisabled={modalBusy}
          danger
          error={error}
        >
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mb-4">
            <strong>{modal.item?.path}</strong> goes to Trash.
          </p>
        </SimpleFormModal>
      )}

      {modal?.type === 'deleteFolder' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Delete folder?"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleDelete}
          submitLabel="Delete folder"
          submitBusyLabel="Deleting…"
          busy={modalBusy}
          submitDisabled={modalBusy}
          danger
          error={error}
        >
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mb-4">
            <strong>{modal.item?.path}</strong> and everything in it go to Trash.
          </p>
        </SimpleFormModal>
      )}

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
    </div>
  )
}
