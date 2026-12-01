import { useEffect, useState, useCallback, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronDown, ChevronLeft, ChevronRight, FolderPlus, MoreHorizontal, Plus } from 'lucide-react'
import HelpButton from '../../../components/HelpButton'
import TrashLink from '../../../components/TrashLink'
import SimpleFormModal from '../../../components/SimpleFormModal'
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

// ── Tree builder ─────────────────────────────────────────────────────────────

function buildTree(items) {
  const byPath = {}
  items.forEach(item => { byPath[item.path] = { ...item, children: [] } })
  const root = []
  items.forEach(item => {
    const slash = item.path.lastIndexOf('/')
    if (slash === -1) {
      root.push(byPath[item.path])
    } else {
      const parentPath = item.path.slice(0, slash)
      byPath[parentPath]?.children.push(byPath[item.path])
    }
  })
  return root
}

function parentOf(path) {
  const slash = path.lastIndexOf('/')
  return slash === -1 ? '' : path.slice(0, slash)
}

function allFolderPaths(items) {
  return items.filter(i => i.type === 'folder').map(i => i.path)
}

// Mirrors ContextMenu's own inline canManage derivation exactly — a note or
// folder is bulk-selectable only where the single-item "···" menu would
// have offered Delete in the first place.
function canManageNode(node) {
  return !node._owner || node._access === 'edit'
}

// ── Sub-components ────────────────────────────────────────────────────────────

function TreeNode({ node, depth, selectedPath, openFolders, onSelectNote, onToggleFolder, onAction, onNotePointerDown, dragActive, overFolder, canManage, selectActive, isNodeSelected, onToggleSelect }) {
  const isOpen = openFolders.has(node.path)
  const isSelected = selectedPath === node.path
  const indent = depth * 16
  const isDropTarget = dragActive && overFolder === node.path
  const selectable = canManage(node)

  if (node.type === 'folder') {
    return (
      <div>
        <div
          data-folder-path={node.path}
          className={`flex items-center gap-1.5 px-2 py-1.5 rounded-lg cursor-pointer group transition-colors ${
            isDropTarget
              ? 'ring-2 ring-orange-500 bg-orange-500/15'
              : isSelected
              ? 'bg-orange-500/10 text-orange-600 dark:text-orange-400'
              : 'hover:bg-charcoal-100 dark:hover:bg-charcoal-800'
          }`}
          style={{ paddingLeft: `${8 + indent}px` }}
          onClick={() => onToggleFolder(node.path)}
        >
          {selectable && (
            <SelectCheckbox
              checked={isNodeSelected(node)}
              onChange={() => onToggleSelect(node)}
              label={`Select ${node.name}`}
              className={selectActive ? 'inline-flex' : 'hidden md:inline-flex'}
            />
          )}
          <span className="text-charcoal-400 dark:text-charcoal-500 w-3.5 shrink-0" aria-hidden="true">
            {isOpen ? <ChevronDown className="w-3.5 h-3.5" strokeWidth={2} /> : <ChevronRight className="w-3.5 h-3.5" strokeWidth={2} />}
          </span>
          <span className="text-base leading-none shrink-0">{isOpen ? '📂' : '📁'}</span>
          <span className={`flex-1 text-sm font-medium truncate ${node.archived ? 'line-through text-charcoal-400' : ''}`}>{node.name}</span>
          {node.archived && <span className="text-[10px] text-charcoal-400 shrink-0">archived</span>}
          {node.scope === 'family' && <span className="text-[10px] shrink-0 text-blue-500" title={node._owner && node._owner !== 'household' ? `Family note from ${node._owner}` : 'Family: everyone sees this'}>🏠</span>}
          <button
            onClick={e => { e.stopPropagation(); onAction('folderMenu', node) }}
            className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100 text-charcoal-400 hover:text-fg rounded p-0.5 hover:bg-charcoal-200 dark:hover:bg-charcoal-700 shrink-0 transition-opacity"
            title="Folder options"
            aria-label={`Folder options for ${node.name}`}
          >
            <MoreHorizontal className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>
        {isOpen && node.children?.map(child => (
          <TreeNode
            key={child.path}
            node={child}
            depth={depth + 1}
            selectedPath={selectedPath}
            openFolders={openFolders}
            onSelectNote={onSelectNote}
            onToggleFolder={onToggleFolder}
            onAction={onAction}
            onNotePointerDown={onNotePointerDown}
            dragActive={dragActive}
            overFolder={overFolder}
            canManage={canManage}
            selectActive={selectActive}
            isNodeSelected={isNodeSelected}
            onToggleSelect={onToggleSelect}
          />
        ))}
      </div>
    )
  }

  return (
    <div
      onPointerDown={e => onNotePointerDown(e, node)}
      style={{ paddingLeft: `${8 + indent}px`, touchAction: dragActive ? 'none' : undefined }}
      className={`flex items-center gap-1.5 px-2 py-1.5 rounded-lg cursor-pointer group transition-colors ${
        isSelected
          ? 'bg-orange-500/10 text-orange-600 dark:text-orange-400 font-medium'
          : 'hover:bg-charcoal-100 dark:hover:bg-charcoal-800'
      }`}
      onClick={() => onSelectNote(node.path)}
    >
      {selectable && (
        <SelectCheckbox
          checked={isNodeSelected(node)}
          onChange={() => onToggleSelect(node)}
          label={`Select ${node.name}`}
          className={selectActive ? 'inline-flex' : 'hidden md:inline-flex'}
        />
      )}
      <span className="text-base leading-none shrink-0">📝</span>
      <span className={`flex-1 text-sm truncate ${node.archived ? 'line-through text-charcoal-400' : ''}`}>{node.name}</span>
      {node.archived && <span className="text-[10px] text-charcoal-400 shrink-0">archived</span>}
      {node.scope === 'family' && <span className="text-[10px] shrink-0 text-blue-500" title={node._owner && node._owner !== 'household' ? `Family note from ${node._owner}` : 'Family: everyone sees this'}>🏠</span>}
      <button
        onClick={e => { e.stopPropagation(); onAction('noteMenu', node) }}
        className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100 text-charcoal-400 hover:text-fg rounded p-0.5 hover:bg-charcoal-200 dark:hover:bg-charcoal-700 shrink-0 transition-opacity"
        title="Note options"
        aria-label={`Note options for ${node.name}`}
      >
        <MoreHorizontal className="w-4 h-4" strokeWidth={1.75} />
      </button>
    </div>
  )
}

// ── Context menu ──────────────────────────────────────────────────────────────

function ContextMenu({ node, onClose, onRename, onMove, onDelete, onScope, onArchive }) {
  const cardRef = useRef(null)
  useEscapeToClose(onClose)
  useFocusTrap(cardRef)
  useScrollLock()
  // Your own notes are always yours to manage. A family note someone else
  // wrote: a Parent may change it (_access 'edit'), everyone else reads it.
  // Only the writer decides who sees a note (Mine or Family).
  const own = !node._owner
  const canManage = own || node._access === 'edit'
  const isFamily = node.scope === 'family'
  const btn = 'w-full text-left px-3 py-2.5 md:py-2 text-sm text-fg rounded-lg hover:bg-charcoal-100 dark:hover:bg-charcoal-800 transition-colors'
  const danger = 'w-full text-left px-3 py-2.5 md:py-2 text-sm rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-red-600 dark:text-red-400 transition-colors'
  const scopeButton = own && (
    <button onClick={() => { onClose(); onScope(node, isFamily ? 'private' : 'family') }} className={btn}>
      {isFamily ? '🔒 Make it mine only' : '🏠 Share with family'}
    </button>
  )
  const items = node.type === 'folder'
    ? (
      <>
        {canManage && <button onClick={() => { onClose(); onRename(node) }} className={btn}>Rename folder</button>}
        {canManage && <button onClick={() => { onClose(); onArchive(node) }} className={btn}>{node.archived ? 'Unarchive folder' : 'Archive folder'}</button>}
        {scopeButton}
        {canManage && <button onClick={() => { onClose(); onDelete(node) }} className={danger}>Delete folder…</button>}
      </>
    )
    : (
      <>
        {canManage && <button onClick={() => { onClose(); onRename(node) }} className={btn}>Rename note</button>}
        {canManage && <button onClick={() => { onClose(); onMove(node) }} className={btn}>Move to folder</button>}
        {canManage && <button onClick={() => { onClose(); onArchive(node) }} className={btn}>{node.archived ? 'Unarchive note' : 'Archive note'}</button>}
        {scopeButton}
        {canManage && <button onClick={() => { onClose(); onDelete(node) }} className={danger}>Delete note…</button>}
      </>
    )
  // Unlike the app's form dialogs (which require an explicit Cancel/✕ so a
  // half-filled form is never lost by an accidental tap), this is a plain
  // action list with no state to lose — closing on backdrop click matches
  // how a menu/dropdown is expected to behave everywhere else.
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div ref={cardRef} className="modal-card p-2 md:max-w-[14rem]" onClick={e => e.stopPropagation()}>{items}</div>
    </div>
  )
}

export default function Notes() {
  const toast = useToast()
  const bulkSelect = useBulkSelect(item => item.path)
  const [bulkDeleting, setBulkDeleting] = useState(false)
  const [items, setItems]           = useState([])
  const [tree, setTree]             = useState([])
  const [loading, setLoading]       = useState(true)
  const [openFolders, setOpenFolders] = useState(new Set())
  const [selectedPath, setSelectedPath] = useState(null)
  const [note, setNote]             = useState(null)   // {path, name, content, modified_at}
  const [editContent, setEditContent] = useState('')
  const [saving, setSaving]         = useState(false)
  const [saved, setSaved]           = useState(false)
  const [error, setError]           = useState('')
  const [contextMenu, setContextMenu] = useState(null)  // {node}
  const [modal, setModal]           = useState(null)    // {type, item?}
  const [modalInput, setModalInput] = useState('')
  const [modalTarget, setModalTarget] = useState('')
  const [modalBusy, setModalBusy]   = useState(false)
  const [showSidebar, setShowSidebar] = useState(true)
  const [showArchived, setShowArchived] = useState(false)
  const [tagSuggestions, setTagSuggestions] = useState([])
  const [dragActive, setDragActive] = useState(false)
  const [confirmState, setConfirmState] = useState(null) // { title, message, danger, confirmLabel, onConfirm }
  const [searchParams, setSearchParams] = useSearchParams()
  const modalCardRef = useRef(null)
  useEscapeToClose(() => setModal(null))
  // `modal` drives which of the six mutually-exclusive form blocks below is
  // mounted at any moment inside this one persistent component — passing it
  // as `active` (rather than the hook's default) forces useFocusTrap's effect
  // to re-run each time a different block mounts, so the trap picks up that
  // block's own fresh modalCardRef.current instead of staying attached to
  // whichever block was open before.
  useFocusTrap(modalCardRef, !!modal)
  useScrollLock(!!modal)

  // Deep link (?path=<note path>) — dashboard nav-button clicks land here.
  useEffect(() => {
    const target = searchParams.get('path')
    if (!target || loading) return
    openNote(target)
    searchParams.delete('path')
    setSearchParams(searchParams, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, searchParams])

  // Item #3, 2026-09-04 UX Polish Batch — command palette "create" mode.
  useEffect(() => {
    if (searchParams.get('create') !== '1') return
    setModalInput('')
    openModal('newNote')
    searchParams.delete('create')
    setSearchParams(searchParams, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])
  const [overFolder, setOverFolder] = useState(null)   // folder path ('' = root) under the pointer
  const loadGeneration = useRef(0)
  const autoSaveTimer = useRef(null)
  const textareaRef = useRef(null)
  const dragRef = useRef(null)
  const overFolderRef = useRef(null)

  const load = useCallback(async () => {
    // `load()` is called from a lot of independent places (mount, every
    // delete/save/move/archive handler, bulk-delete) with no relationship to
    // each other — two overlapping calls can have their responses arrive out
    // of order over the network. Without this guard, an older call's slower
    // response can land AFTER a newer call's faster one and silently
    // overwrite the correct up-to-date tree with stale data (a real report:
    // a deleted note reappeared because an older, still-in-flight `load()`
    // resolved later and won the last `setState`). `loadGeneration` makes
    // only the most-recently-STARTED call's response ever actually apply.
    const myGeneration = ++loadGeneration.current
    setLoading(true)
    try {
      const data = await notesApi.list(showArchived)
      if (loadGeneration.current !== myGeneration) return
      setItems(data)
      setTree(buildTree(data))
    } catch {
      if (loadGeneration.current === myGeneration) setError('Could not load notes.')
    } finally {
      if (loadGeneration.current === myGeneration) setLoading(false)
    }
  }, [showArchived])

  useEffect(() => { load() }, [load])

  async function handleArchiveToggle(node) {
    try {
      await notesApi.setArchived(node.path, !node.archived)
      await load()
    } catch (e) {
      setError(e.message || 'Could not update archive state.')
    }
  }

  // ── Drag a note into a folder (desktop pointer + touch long-press) ────────────
  async function moveNoteTo(node, targetFolder) {
    if (!node || node.type !== 'note') return
    if (parentOf(node.path) === targetFolder) return  // already there
    const toPath = targetFolder ? `${targetFolder}/${node.name}` : node.name
    try {
      await notesApi.move(node.path, toPath, 'note')
      if (note?.path === node.path) {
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
      if (d && d.active && overFolderRef.current !== null) moveNoteTo(d.node, overFolderRef.current)
      cleanup()
    }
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

  // Auto-save 1.5 s after the user stops typing
  useEffect(() => {
    if (!note) return
    clearTimeout(autoSaveTimer.current)
    autoSaveTimer.current = setTimeout(() => { save() }, 1500)
    return () => clearTimeout(autoSaveTimer.current)
  }, [editContent]) // eslint-disable-line react-hooks/exhaustive-deps

  async function openNote(path) {
    setError('')
    try {
      const data = await notesApi.get(path)
      setNote(data)
      setEditContent(data.content)
      setSelectedPath(path)
      setShowSidebar(false)
    } catch {
      setError('Could not load note.')
    }
  }

  const selectedItem = items.find(i => i.path === selectedPath)
  const readOnly = selectedItem?._access === 'read'

  useEffect(() => {
    if (!note) return
    tagsApi.list(!!note._owner).then(r => setTagSuggestions(r.tags || [])).catch(() => setTagSuggestions([]))
  }, [note?.path]) // eslint-disable-line react-hooks/exhaustive-deps

  // Grow the textarea to fit its own content instead of scrolling
  // internally, so the tag row above it scrolls away with the note as part
  // of one shared scroll area (owner ask, 2026-08-30: tags were "fixed on
  // that spot of the screen" instead of scrolling with the note) — the
  // OUTER wrapper below is the actual scroll boundary now, not the
  // textarea itself. Still a plain, properly min-h-0-bounded container
  // doing the scrolling (see MEMORY.md's Journal fixed-layout gotcha) —
  // the textarea is no longer the flex-1 scrolling item, just a normal
  // auto-height block inside one, so that fix's own reasoning still holds.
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

  async function save() {
    if (!note || readOnly) return
    setSaving(true)
    setError('')
    try {
      await notesApi.update(note.path, editContent)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch (e) {
      setError(e.message || 'Save failed.')
    } finally {
      setSaving(false)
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
            try { await notesApi.setScope(node.path, 'family'); load() }
            catch (e) { setError(e.message || 'Could not share.') }
          },
        }
      : {
          title: 'Make it mine only',
          message: `Only you will see ${what} again.`,
          confirmLabel: 'Make private',
          onConfirm: async () => {
            setConfirmState(null)
            try { await notesApi.setScope(node.path, 'private'); load() }
            catch (e) { setError(e.message || 'Could not change it.') }
          },
        })
  }

  function toggleFolder(path) {
    setOpenFolders(prev => {
      const next = new Set(prev)
      next.has(path) ? next.delete(path) : next.add(path)
      return next
    })
    setSelectedPath(prev => prev === path ? null : path)
  }

  // ── New note ────────────────────────────────────────────────────────────────

  async function handleCreateNote() {
    const name = modalInput.trim()
    if (!name) return
    const parent = selectedPath && items.find(i => i.path === selectedPath && i.type === 'folder')
      ? selectedPath
      : (selectedPath ? parentOf(selectedPath) : '')
    const path = parent ? `${parent}/${name}` : name
    setModalBusy(true)
    setError('')
    try {
      await notesApi.create(path, '')
      await load()
      setModal(null)
      if (parent) {
        setOpenFolders(prev => new Set([...prev, parent]))
      }
      openNote(path)
    } catch (e) {
      setError(e.message || 'Could not create note.')
      setModalBusy(false)
    }
  }

  // ── New folder ──────────────────────────────────────────────────────────────

  async function handleCreateFolder() {
    const name = modalInput.trim()
    if (!name) return
    const parent = selectedPath && items.find(i => i.path === selectedPath && i.type === 'folder')
      ? selectedPath
      : (selectedPath ? parentOf(selectedPath) : '')
    const path = parent ? `${parent}/${name}` : name
    setModalBusy(true)
    setError('')
    try {
      await notesApi.createFolder(path)
      await load()
      setModal(null)
      setOpenFolders(prev => new Set([...prev, path]))
      if (parent) setOpenFolders(prev => new Set([...prev, parent]))
    } catch (e) {
      setError(e.message || 'Could not create folder.')
      setModalBusy(false)
    }
  }

  // ── Rename ──────────────────────────────────────────────────────────────────

  async function handleRename() {
    const newName = modalInput.trim()
    if (!newName || !modal?.item) return
    const item = modal.item
    const parent = parentOf(item.path)
    const toPath = parent ? `${parent}/${newName}` : newName
    setModalBusy(true)
    setError('')
    try {
      await notesApi.move(item.path, toPath, item.type)
      if (note?.path === item.path) {
        setNote(prev => ({ ...prev, path: toPath, name: newName }))
        setSelectedPath(toPath)
      }
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not rename.')
      setModalBusy(false)
    }
  }

  // ── Move note ───────────────────────────────────────────────────────────────

  async function handleMove() {
    if (!modal?.item) return
    const item = modal.item
    const targetFolder = modalTarget
    const toPath = targetFolder ? `${targetFolder}/${item.name}` : item.name
    setModalBusy(true)
    setError('')
    try {
      await notesApi.move(item.path, toPath, 'note')
      if (note?.path === item.path) {
        setNote(prev => ({ ...prev, path: toPath }))
        setSelectedPath(toPath)
      }
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not move note.')
      setModalBusy(false)
    }
  }

  // ── Delete ──────────────────────────────────────────────────────────────────

  async function handleDelete() {
    if (!modal?.item) return
    const item = modal.item
    setModalBusy(true)
    setError('')
    try {
      if (item.type === 'note') {
        await notesApi.remove(item.path)
        if (note?.path === item.path) { setNote(null); setSelectedPath(null) }
      } else {
        await notesApi.removeFolder(item.path)
        if (note?.path.startsWith(item.path + '/') || note?.path === item.path) {
          setNote(null); setSelectedPath(null)
        }
      }
      await load()
      setModal(null)
    } catch (e) {
      setError(e.message || 'Could not delete.')
      setModalBusy(false)
    }
  }

  // Selecting a folder does not implicitly select its own descendants (no
  // tri-state tree UI) — but if both are selected anyway, drop the nested
  // one client-side before sending, same defense-in-depth dedup the backend
  // repeats server-side (delete_folder() already cascades on its own).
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
        setNote(null)
        setSelectedPath(null)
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
      title: 'Delete selected items?',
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

  // Shared by all six SimpleFormModal instances below: the ✕ button never
  // clears the in-progress error (matches every modal's prior inline
  // `onClick={() => setModal(null)}`), while Cancel does (matches every
  // modal's prior inline `onClick={() => { setModal(null); setError('') }}`).
  function closeModal() { setModal(null) }
  function cancelModal() { setModal(null); setError('') }

  const folders = allFolderPaths(items)

  // ── Sidebar ──────────────────────────────────────────────────────────────────

  const sidebar = (
    <div className="flex flex-col h-full">
      {/* Sidebar header */}
      <div className="flex items-center gap-1.5 px-3 py-2.5 border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
        <span className="font-display font-semibold text-base text-fg flex-1 min-w-0 flex items-center gap-1">Notes<HelpButton section="notes" /><TrashLink module="notes" /></span>
        <button
          onClick={() => (bulkSelect.active ? bulkSelect.stop() : bulkSelect.setActive(true))}
          className="btn-ghost text-xs px-2 py-1 md:hidden"
        >
          {bulkSelect.active ? 'Cancel' : 'Select'}
        </button>
        <button
          onClick={() => { setModalInput(''); openModal('newNote') }}
          className="btn-primary text-xs px-2.5 py-1 gap-1"
          title="New note"
        >
          <Plus className="w-3.5 h-3.5" strokeWidth={2} /> Note
        </button>
        <button
          onClick={() => { setModalInput(''); openModal('newFolder') }}
          className="btn-secondary text-xs px-2.5 py-1 gap-1"
          title="New folder"
        >
          <FolderPlus className="w-3.5 h-3.5" strokeWidth={1.75} /> Folder
        </button>
      </div>

      <div className="px-3 pt-2">
        <button
          onClick={() => setShowArchived(s => !s)}
          className={`pill h-7 text-xs ${showArchived ? 'pill-on' : ''}`}
        >
          {showArchived ? 'Archived shown' : 'Show archived'}
        </button>
      </div>

      <BulkActionBar
        count={bulkSelect.count}
        onCancel={bulkSelect.stop}
        actions={[
          { label: 'Delete', variant: 'danger', busy: bulkDeleting, onClick: confirmBulkDelete },
        ]}
      />

      {/* Tree — the container is the root ("no folder") drop target */}
      <div
        data-folder-path=""
        style={{ touchAction: dragActive ? 'none' : undefined }}
        className={`flex-1 overflow-y-auto px-1 py-2 ${
          dragActive && overFolder === '' ? 'ring-2 ring-inset ring-orange-500/60 rounded-lg' : ''
        }`}
      >
        {loading && tree.length === 0 ? (
          <div className="space-y-1 px-2">
            {[1,2,3].map(i => <div key={i} className="h-8 rounded-lg bg-charcoal-100 dark:bg-charcoal-800 animate-pulse" />)}
          </div>
        ) : tree.length === 0 ? (
          <div className="px-3 py-6 text-center text-sm text-charcoal-400 dark:text-charcoal-500">
            <p className="text-2xl mb-2">📝</p>
            <p>No notes yet.</p>
            <button
              type="button"
              onClick={() => { setModalInput(''); openModal('newNote') }}
              className="btn-ghost mt-3 text-xs font-medium !text-orange-500 hover:!text-orange-600"
            >
              + New Note
            </button>
          </div>
        ) : (
          tree.map(node => (
            <TreeNode
              key={node.path}
              node={node}
              depth={0}
              selectedPath={selectedPath}
              openFolders={openFolders}
              onSelectNote={path => { openNote(path); setShowSidebar(false) }}
              onToggleFolder={toggleFolder}
              onAction={(type, n) => {
                setContextMenu({ node: n })
              }}
              onNotePointerDown={startNoteDrag}
              dragActive={dragActive}
              overFolder={overFolder}
              canManage={canManageNode}
              selectActive={bulkSelect.active}
              isNodeSelected={bulkSelect.isSelected}
              onToggleSelect={bulkSelect.toggle}
            />
          ))
        )}
      </div>

    </div>
  )

  // ── Editor ────────────────────────────────────────────────────────────────

  const editor = note ? (
    <div className="flex flex-col h-full min-w-0">
      {/* Editor toolbar */}
      <div className="flex items-center gap-2 px-4 py-2.5 border-b border-charcoal-200 dark:border-charcoal-800 shrink-0">
        <button
          onClick={() => { setShowSidebar(true); if (window.innerWidth < 768) setNote(null) }}
          className="btn-ghost -ml-2 px-2 py-1 gap-1 shrink-0 md:hidden"
        >
          <ChevronLeft className="w-4 h-4" strokeWidth={1.75} /> Back
        </button>
        <p className="flex-1 text-xs text-charcoal-400 dark:text-charcoal-500 truncate font-mono min-w-0">
          {note.path}
        </p>
        <span className="text-xs text-charcoal-400 dark:text-charcoal-500 shrink-0">
          {readOnly ? 'Read-only' : saving ? 'Saving…' : saved ? 'Saved ✓' : ''}
        </span>
      </div>

      {error && <p className="text-red-500 text-sm px-4 py-2 shrink-0">{error}</p>}

      {/* This div (not the textarea) is the scroll boundary — a plain,
          min-h-0-bounded flex-1 container, same safe shape MEMORY.md's
          Journal fixed-layout gotcha already established. The tag row and
          the textarea are both normal-flow children inside it, so they
          scroll together as one unit instead of the tag row staying
          pinned above a separately-scrolling textarea. The textarea
          itself auto-grows to its own content height (see the resize
          effect above) rather than scrolling internally — it's no longer
          the flex-1 item that gotcha warns about, just an ordinary
          auto-height block. */}
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain">
        {!readOnly && (
          <div className="px-4 py-2 border-b border-charcoal-200 dark:border-charcoal-800">
            <TagInput value={note.tags || []} onChange={saveTags} suggestions={tagSuggestions} placeholder="Add a tag…" />
          </div>
        )}
        {readOnly && (note.tags || []).length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-4 py-2 border-b border-charcoal-200 dark:border-charcoal-800">
            {note.tags.map(tag => (
              <span key={tag} className="text-xs px-2 py-0.5 rounded-full bg-orange-500/10 text-orange-600 dark:text-orange-400">
                {tag}
              </span>
            ))}
          </div>
        )}
        <textarea
          ref={textareaRef}
          value={editContent}
          onChange={e => setEditContent(e.target.value)}
          spellCheck={false}
          readOnly={readOnly}
          placeholder="Start writing…"
          // text-base (16px), not text-sm (14px): iOS Safari auto-zooms the
          // whole page on focus for any text input rendered under 16px, then
          // never zooms back out on its own — reported 2026-08-15 as "hides
          // the edges and looks bad, have to manually zoom back out." 16px
          // is the standard threshold that avoids it; not a visual choice.
          className="w-full font-mono text-base p-4 bg-white dark:bg-charcoal-900 resize-none focus:outline-none leading-relaxed overflow-x-hidden overflow-y-hidden block"
        />
      </div>
    </div>
  ) : (
    <div className="flex-1 flex items-center justify-center text-charcoal-400 dark:text-charcoal-500">
      <div className="text-center">
        <p className="text-4xl mb-3">📝</p>
        <p className="font-medium text-fg">Select a note to edit</p>
        <p className="text-sm mt-1">or create a new one in the sidebar.</p>
      </div>
    </div>
  )

  return (
    // Fills what the frame leaves under the Notes | Journal tabs (flex-1 in
    // <main>'s column, like Chat), bleeding to the side edges only.
    <div className="flex-1 min-h-[24rem] flex overflow-hidden -mx-4 min-[900px]:-mx-8 border-t border-charcoal-200 dark:border-charcoal-800">
      {/* Sidebar */}
      <div className={`
        ${showSidebar ? 'flex' : 'hidden'} md:flex
        flex-col w-full md:w-64 lg:w-72 shrink-0
        border-r border-charcoal-200 dark:border-charcoal-800
        bg-charcoal-50 dark:bg-charcoal-950
      `}>
        {sidebar}
      </div>

      {/* Editor panel */}
      <div className={`
        ${showSidebar ? 'hidden' : 'flex'} md:flex
        flex-col flex-1 min-w-0
        bg-white dark:bg-charcoal-900
      `}>
        {editor}
      </div>

      {/* Modals */}
      {contextMenu && (
        <ContextMenu
          node={contextMenu.node}
          onClose={() => setContextMenu(null)}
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
          title="New Note"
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
            {selectedPath && items.find(i => i.path === selectedPath && i.type === 'folder')
              ? `Will be created inside: ${selectedPath}`
              : 'Will be created at the top level.'}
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
          title="New Folder"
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
            {selectedPath && items.find(i => i.path === selectedPath && i.type === 'folder')
              ? `Will be created inside: ${selectedPath}`
              : 'Will be created at the top level.'}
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
          title={`Rename ${modal.item?.type === 'folder' ? 'Folder' : 'Note'}`}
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
          title="Move Note"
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
            <option value="">(Root — no folder)</option>
            {folders
              .filter(f => f !== parentOf(modal.item?.path || ''))
              .map(f => <option key={f} value={f}>{f}</option>)
            }
          </select>
        </SimpleFormModal>
      )}

      {modal?.type === 'deleteNote' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Delete Note?"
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
            <strong>{modal.item?.path}</strong> will be permanently deleted.
          </p>
        </SimpleFormModal>
      )}

      {modal?.type === 'deleteFolder' && (
        <SimpleFormModal
          cardRef={modalCardRef}
          title="Delete Folder?"
          onClose={closeModal}
          onCancel={cancelModal}
          onSubmit={handleDelete}
          submitLabel="Delete Folder"
          submitBusyLabel="Deleting…"
          busy={modalBusy}
          submitDisabled={modalBusy}
          danger
          error={error}
        >
          <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mb-4">
            <strong>{modal.item?.path}</strong> and all its contents will be permanently deleted.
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
