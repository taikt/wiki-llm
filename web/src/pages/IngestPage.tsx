import { useRef, useState } from 'react'
import { Upload, RefreshCw, CheckCircle2, XCircle, Circle, FolderOpen, FileText } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'

export default function IngestPage() {
  const { activeProject, ingestStatus: queueStatus, setIngestStatus } = useWikiStore()
  const [sourcePath, setSourcePath] = useState('')
  const [folderContext, setFolderContext] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const submittingRef = useRef(false)  // guard against double-click (closure trap)
  const [browsing, setBrowsing] = useState<'file' | 'folder' | null>(null)
  const [loadingStatus, setLoadingStatus] = useState(false)

  const loadStatus = async () => {
    if (!activeProject) return
    setLoadingStatus(true)
    try {
      const s = await api.ingest.status(activeProject.id)
      setIngestStatus(s)
    } catch {} finally { setLoadingStatus(false) }
  }

  const browse = async (type: 'file' | 'folder') => {
    setBrowsing(type)
    try {
      // Electron desktop: use native OS dialog via preload bridge
      const desktop = (window as Window & { wikiDesktop?: { browsePath?: (t: string) => Promise<{ path: string | null; cancelled: boolean }> } }).wikiDesktop
      const res = desktop?.browsePath
        ? await desktop.browsePath(type)
        : await api.ingest.browse(type)
      if (!res.cancelled && res.path) setSourcePath(res.path)
    } catch (e) {
      alert(`Failed to open file picker: ${e}`)
    } finally { setBrowsing(null) }
  }

  const submit = async () => {
    if (!activeProject || !sourcePath.trim()) return
    // Prevent double-click: use ref instead of relying only on state (React closure trap)
    if (submittingRef.current) return
    submittingRef.current = true
    setSubmitting(true)
    // Safety timeout: always clear after 15s even if fetch hangs
    const safetyTimer = setTimeout(() => {
      submittingRef.current = false
      setSubmitting(false)
    }, 15_000)
    try {
      await api.ingest.enqueue(activeProject.id, {
        source_path: sourcePath.trim(),
        folder_context: folderContext.trim() || undefined,
      })
      setSourcePath('')
      setFolderContext('')
      setTimeout(loadStatus, 500)
    } catch (e) {
      alert(`Error: ${e}`)
    } finally {
      clearTimeout(safetyTimer)
      submittingRef.current = false
      setSubmitting(false)
    }
  }

  const StatusIcon = ({ s }: { s: string }) => {
    if (s === 'done' || s === 'completed') return <CheckCircle2 size={14} className="text-green-400" />
    if (s === 'failed') return <XCircle size={14} className="text-red-400" />
    if (s === 'processing') return <RefreshCw size={14} className="text-blue-400 animate-spin" />
    if (s === 'skipped') return <CheckCircle2 size={14} className="text-[var(--fg-subtle)]" />
    return <Circle size={14} className="text-[var(--fg-subtle)]" />
  }

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-panel)]">
        <h2 className="text-sm font-semibold text-[var(--fg-muted)] mb-3">Ingest Content</h2>

        <div className="space-y-2">
          {/* Source path input + browse buttons */}
          <div className="flex gap-1">
            <input
              value={sourcePath}
              onChange={(e) => setSourcePath(e.target.value)}
              placeholder="/path/to/file.md or /path/to/folder"
              className="flex-1 bg-[var(--bg-input)] border border-[var(--border)] rounded-lg px-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
            />
            <button
              onClick={() => browse('file')}
              disabled={!!browsing}
              title="Browse file"
              className="flex items-center justify-center w-8 h-8 mt-0.5 rounded-lg bg-[var(--bg-input)] border border-[var(--border)] text-[var(--fg-muted)] hover:text-[var(--fg)] hover:border-blue-500 disabled:opacity-40 transition-colors"
            >
              {browsing === 'file' ? <RefreshCw size={13} className="animate-spin" /> : <FileText size={13} />}
            </button>
            <button
              onClick={() => browse('folder')}
              disabled={!!browsing}
              title="Browse folder"
              className="flex items-center justify-center w-8 h-8 mt-0.5 rounded-lg bg-[var(--bg-input)] border border-[var(--border)] text-[var(--fg-muted)] hover:text-[var(--fg)] hover:border-blue-500 disabled:opacity-40 transition-colors"
            >
              {browsing === 'folder' ? <RefreshCw size={13} className="animate-spin" /> : <FolderOpen size={13} />}
            </button>
          </div>
          <input
            value={folderContext}
            onChange={(e) => setFolderContext(e.target.value)}
            placeholder="Folder context (optional)"
            className="w-full bg-[var(--bg-input)] border border-[var(--border)] rounded-lg px-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
          />
          <button
            onClick={submit}
            disabled={!activeProject || !sourcePath.trim() || submitting}
            className="w-full flex items-center justify-center gap-2 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 rounded-lg text-sm text-white transition-colors"
          >
            <Upload size={14} />
            {submitting ? 'Submitting…' : 'Enqueue'}
          </button>
        </div>
      </div>

      {/* Queue status */}
      <div className="flex-1 overflow-y-auto px-4 py-3">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-xs font-semibold text-[var(--fg-subtle)] uppercase tracking-wide">Queue Status</h3>
          <button onClick={loadStatus} disabled={loadingStatus} className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1">
            <RefreshCw size={13} className={loadingStatus ? 'animate-spin' : ''} />
          </button>
        </div>

        {!activeProject && <p className="text-sm text-[var(--fg-subtle)]">Select a project first.</p>}

        {queueStatus && (
          <div className="space-y-1.5">
            <div className="flex gap-4 text-xs text-[var(--fg-muted)] mb-3">
              <span>Pending: <b className="text-yellow-400">{queueStatus.pending}</b></span>
              <span>Processing: <b className="text-blue-400">{String(queueStatus.processing)}</b></span>
              <span>Failed: <b className="text-red-400">{queueStatus.failed}</b></span>
              <span>Done: <b className="text-green-400">{queueStatus.completed ?? queueStatus.done}</b></span>
            </div>

            {queueStatus.tasks?.map((t) => (
              <div key={t.id} className="flex items-start gap-2.5 bg-[var(--bg-item)] rounded-lg px-3 py-2 text-xs">
                <StatusIcon s={t.status} />
                <div className="flex-1 min-w-0">
                  <p className="text-[var(--fg-muted)] truncate font-medium">{t.source_path}</p>
                  <p className="text-[var(--fg-subtle)] mt-0.5">{t.status}
                    {t.error && <span className="text-red-400 ml-2">{t.error}</span>}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
