import { useCallback, useEffect, useState } from 'react'
import { useSearchParams, useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, Check, ChevronDown, ChevronRight, FileText, Folder } from 'lucide-react'
import { brain as brainApi } from '../lib/api'
import PullToRefreshIndicator from '../components/PullToRefreshIndicator'
import SettingsPageHeader from '../components/settings/SettingsPageHeader'
import usePullToRefresh from '../lib/usePullToRefresh'

export default function Brain() {
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)   // { path, content }
  const [editContent, setEditContent] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [openFolders, setOpenFolders] = useState(new Set())
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()

  const loadFiles = useCallback(() => {
    setLoading(true)
    return brainApi.list()
      .then(setFiles)
      .catch(() => setError('Could not load files.'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { loadFiles() }, [loadFiles])

  useEffect(() => {
    const file = searchParams.get('file')
    if (file) openFile(file)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function openFile(path) {
    setError('')
    try {
      const data = await brainApi.getFile(path)
      setSelected(data)
      setEditContent(data.content)
    } catch {
      setError('Could not load file.')
    }
  }

  async function save() {
    setSaving(true)
    setError('')
    try {
      await brainApi.saveFile(selected.path, editContent)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch (e) {
      setError(e.message || 'Save failed.')
    } finally {
      setSaving(false)
    }
  }

  function toggleFolder(name) {
    setOpenFolders(prev => {
      const next = new Set(prev)
      next.has(name) ? next.delete(name) : next.add(name)
      return next
    })
  }

  // Hooks must run unconditionally — called here, before the early return
  // below, but only rendered into the file-list view further down (and
  // disabled while an individual file's editor is open, a different scroll
  // area entirely).
  const pull = usePullToRefresh(loadFiles, { enabled: !selected })

  // ── Editor view ──
  if (selected) {
    const fromChat = location.state?.from === '/chat'
    return (
      <div className="max-w-2xl mx-auto flex flex-col h-[calc(100dvh-6rem)]">
        <div className="flex items-center gap-2 mb-3 min-w-0">
          <button
            onClick={() => fromChat ? navigate('/chat') : (setSelected(null), setError(''))}
            className="btn-ghost -ml-3 shrink-0"
          >
            <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
            {fromChat ? 'Chat' : 'Files'}
          </button>
          <span className="text-sm font-medium text-fg truncate flex-1 min-w-0">
            {selected.path.split('/').pop().replace('.md', '')}
          </span>
          <button
            onClick={save}
            disabled={saving}
            className={`btn-primary shrink-0 ${saved ? 'bg-green-600 hover:bg-green-600 text-white' : ''}`}
          >
            {saving ? '…' : saved ? <>Saved <Check className="w-4 h-4" strokeWidth={2} /></> : 'Save'}
          </button>
        </div>
        {error && <p className="text-red-500 text-sm mb-2">{error}</p>}
        {/* A textarea set directly as the flex-1 item doesn't reliably honor
            min-height: 0 (form controls get special-cased in the flex sizing
            algorithm), which can force this whole panel taller than its
            h-[calc] budget — wrap it in a plain div instead (see MEMORY.md's
            Journal fixed-layout gotcha for the full history of this class of bug). */}
        <div className="flex-1 min-h-0 overflow-hidden">
          <textarea
            value={editContent}
            onChange={e => setEditContent(e.target.value)}
            spellCheck={false}
            className="input h-full font-mono text-sm p-4 resize-none leading-relaxed overscroll-contain"
          />
        </div>
      </div>
    )
  }

  // Build grouped structure
  const rootFiles = files.filter(f => !f.path.includes('/'))
  const folderMap = {}
  files.filter(f => f.path.includes('/')).forEach(f => {
    const folder = f.path.split('/')[0]
    if (!folderMap[folder]) folderMap[folder] = []
    folderMap[folder].push(f)
  })

  // ── File list view ──
  return (
    <div className="max-w-2xl mx-auto space-y-4">
      <PullToRefreshIndicator {...pull} />
      <div>
        <SettingsPageHeader title="Brain" backTo="/settings" backLabel="Settings" />
        <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mt-1">
          Your personal AI context files. Changes here are read by the AI.
        </p>
      </div>

      {error && <p className="text-red-500 text-sm">{error}</p>}

      {loading && files.length === 0 ? (
        <div className="space-y-2">
          {[1, 2, 3].map(i => <div key={i} className="h-14 card animate-pulse" />)}
        </div>
      ) : files.length === 0 ? (
        <div className="card p-8 text-center text-charcoal-500 dark:text-charcoal-400">
          <p className="text-3xl mb-2" aria-hidden>🧠</p>
          <p>No brain files found. Complete the setup wizard first.</p>
        </div>
      ) : (
        <div className="card overflow-hidden divide-y divide-charcoal-200 dark:divide-charcoal-800">
          {rootFiles.map(f => (
            <FileRow key={f.path} f={f} onOpen={openFile} />
          ))}

          {Object.entries(folderMap).map(([folder, items]) => (
            <div key={folder}>
              <button
                onClick={() => toggleFolder(folder)}
                aria-expanded={openFolders.has(folder)}
                className="w-full min-h-[44px] flex items-center gap-3 px-4 py-2.5 text-left text-sm font-medium text-charcoal-600 dark:text-charcoal-300 hover:bg-charcoal-50 dark:hover:bg-charcoal-800/60 transition-colors"
              >
                {openFolders.has(folder)
                  ? <ChevronDown className="w-4 h-4 shrink-0 text-charcoal-400" strokeWidth={1.75} aria-hidden="true" />
                  : <ChevronRight className="w-4 h-4 shrink-0 text-charcoal-400" strokeWidth={1.75} aria-hidden="true" />}
                <Folder className="w-5 h-5 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} aria-hidden="true" />
                <span className="flex-1 min-w-0 truncate">{folder}</span>
                <span className="text-xs text-charcoal-400">{items.length}</span>
              </button>
              {openFolders.has(folder) && (
                <div className="border-t border-charcoal-200 dark:border-charcoal-800 divide-y divide-charcoal-200 dark:divide-charcoal-800">
                  {items.map(f => (
                    <FileRow key={f.path} f={f} onOpen={openFile} sub />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

    </div>
  )
}

function FileRow({ f, onOpen, sub }) {
  const label = f.name.replace('.md', '')
  const subpath = sub ? f.path.split('/').slice(1).join('/').replace(/\.md$/, '') : null
  return (
    <button
      onClick={() => onOpen(f.path)}
      className={`w-full min-h-[44px] text-left flex items-center gap-3 pr-4 py-2.5 hover:bg-charcoal-50 dark:hover:bg-charcoal-800/60 transition-colors ${sub ? 'pl-11' : 'pl-4'}`}
    >
      <FileText className="w-5 h-5 shrink-0 text-charcoal-500 dark:text-charcoal-400" strokeWidth={1.75} aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <p className="font-medium text-sm truncate">{label}</p>
        {subpath && subpath !== label && (
          <p className="text-xs text-charcoal-400 dark:text-charcoal-500 truncate">{subpath}</p>
        )}
      </div>
      <ChevronRight className="w-4 h-4 shrink-0 text-charcoal-400 dark:text-charcoal-500" strokeWidth={1.75} aria-hidden="true" />
    </button>
  )
}
