import { useState, useEffect } from 'react'
import { X, BookMarked, Plus, FolderOpen } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import type { WikiProject } from '../types'

interface Props {
  onClose: () => void
}

type Mode = 'home' | 'create' | 'open'

interface ConfirmDelete {
  id: string
  name: string
  deleteMetadata: boolean
}

export default function VaultManager({ onClose }: Props) {
  const { projects, setProjects, activeProject, setActiveProject } = useWikiStore()
  const [mode, setMode] = useState<Mode>('home')
  const [name, setName] = useState('')
  const [path, setPath] = useState('')
  const [desc, setDesc] = useState('')
  const [createDir, setCreateDir] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [confirmDelete, setConfirmDelete] = useState<ConfirmDelete | null>(null)

  useEffect(() => {
    api.projects.list().then(setProjects).catch(() => {})
  }, [setProjects])

  const switchVault = (p: WikiProject) => {
    setActiveProject(p)
    onClose()
  }

  const askRemoveVault = (e: React.MouseEvent, p: WikiProject) => {
    e.stopPropagation()
    setConfirmDelete({ id: p.id, name: p.name, deleteMetadata: false })
  }

  const confirmRemoveVault = async () => {
    if (!confirmDelete) return
    try {
      await api.projects.delete(confirmDelete.id, confirmDelete.deleteMetadata)
      const updated = projects.filter(p => p.id !== confirmDelete.id)
      setProjects(updated)
      if (activeProject?.id === confirmDelete.id) setActiveProject(updated[0] ?? null)
    } catch (err) {
      console.error('Failed to remove vault', err)
    } finally {
      setConfirmDelete(null)
    }
  }

  const resetForm = () => {
    setName('')
    setPath('')
    setDesc('')
    setError('')
    setCreateDir(false)
  }

  const goBack = () => {
    setMode('home')
    resetForm()
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim() || !path.trim()) {
      setError('Name and path cannot be empty')
      return
    }
    setLoading(true)
    setError('')
    try {
      const proj = await api.projects.create(name.trim(), path.trim(), desc.trim(), createDir)
      setProjects([...projects, proj])
      setActiveProject(proj)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create vault. Check the path.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
    {/* ── Confirm delete dialog ── */}
    {confirmDelete && (
      <div
        className="fixed inset-0 z-[60] flex items-center justify-center"
        style={{ background: 'rgba(0,0,0,0.6)' }}
      >
        <div
          className="rounded-xl shadow-2xl p-6 w-[380px]"
          style={{ background: 'var(--bg-panel)', border: '1px solid var(--border)' }}
        >
          <h3 className="font-semibold text-sm mb-1" style={{ color: 'var(--fg)' }}>
            Remove vault?
          </h3>
          <p className="text-xs mb-4" style={{ color: 'var(--fg-subtle)' }}>
            <span className="font-medium" style={{ color: 'var(--fg)' }}>{confirmDelete.name}</span>
            {' '}will be removed from the vault list.
          </p>
          <label className="flex items-start gap-2.5 mb-5 cursor-pointer select-none">
            <input
              type="checkbox"
              className="mt-0.5 accent-red-500 cursor-pointer"
              checked={confirmDelete.deleteMetadata}
              onChange={(e) =>
                setConfirmDelete({ ...confirmDelete, deleteMetadata: e.target.checked })
              }
            />
            <span className="text-xs leading-relaxed" style={{ color: 'var(--fg-subtle)' }}>
              Also delete <code className="px-1 py-0.5 rounded text-[11px]" style={{ background: 'var(--bg-hover)' }}>.llm-wiki/</code> metadata folder
              <span className="block mt-0.5 text-red-400/80">
                (embeddings, config — cannot be undone)
              </span>
            </span>
          </label>
          <div className="flex gap-2 justify-end">
            <button
              onClick={() => setConfirmDelete(null)}
              className="px-3 py-1.5 rounded text-xs border transition-colors"
              style={{ borderColor: 'var(--border)', color: 'var(--fg-subtle)' }}
            >
              Cancel
            </button>
            <button
              onClick={confirmRemoveVault}
              className="px-3 py-1.5 rounded text-xs font-medium transition-colors"
              style={{ background: confirmDelete.deleteMetadata ? '#ef4444' : 'var(--accent)', color: '#fff' }}
            >
              {confirmDelete.deleteMetadata ? 'Remove & Delete Metadata' : 'Remove Vault'}
            </button>
          </div>
        </div>
      </div>
    )}
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ background: 'rgba(0,0,0,0.72)' }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div
        className="flex rounded-xl overflow-hidden shadow-2xl"
        style={{
          width: 720,
          height: 460,
          background: 'var(--bg-panel)',
          border: '1px solid var(--border)',
        }}
      >
        {/* ── Left: vault list ── */}
        <div
          className="w-64 flex flex-col flex-shrink-0 border-r"
          style={{ borderColor: 'var(--border)', background: 'var(--bg-sidebar)' }}
        >
          {/* header */}
          <div
            className="flex items-center gap-2.5 px-4 py-3 border-b"
            style={{ borderColor: 'var(--border)' }}
          >
            <div
              className="flex items-center justify-center w-7 h-7 rounded"
              style={{ background: 'var(--accent)' }}
            >
              <BookMarked size={14} color="#fff" />
            </div>
            <span className="font-semibold text-sm" style={{ color: 'var(--fg)' }}>Vaults</span>
            <span
              className="ml-auto text-xs px-1.5 py-0.5 rounded"
              style={{ background: 'var(--bg-hover)', color: 'var(--fg-subtle)' }}
            >
              {projects.length}
            </span>
          </div>

          {/* vault list */}
          <div className="flex-1 overflow-y-auto py-1">
            {projects.length === 0 && (
              <p className="text-xs px-4 py-4 text-center" style={{ color: 'var(--fg-subtle)' }}>
                No vaults yet.
              </p>
            )}
            {projects.map((p) => (
              <div
                key={p.id}
                onClick={() => switchVault(p)}
                className="group relative flex items-center px-3 py-2.5 cursor-pointer transition-all"
                style={{
                  background:
                    activeProject?.id === p.id
                      ? 'color-mix(in srgb, var(--accent) 12%, transparent)'
                      : 'transparent',
                  borderLeft:
                    activeProject?.id === p.id
                      ? '2px solid var(--accent)'
                      : '2px solid transparent',
                }}
                onMouseEnter={(e) => {
                  if (activeProject?.id !== p.id)
                    (e.currentTarget as HTMLElement).style.background = 'var(--bg-hover)'
                }}
                onMouseLeave={(e) => {
                  if (activeProject?.id !== p.id)
                    (e.currentTarget as HTMLElement).style.background = 'transparent'
                }}
              >
                {/* vault icon */}
                <div
                  className="flex-shrink-0 w-8 h-8 flex items-center justify-center rounded mr-2.5"
                  style={{ background: 'var(--bg-hover)' }}
                >
                  <BookMarked size={13} style={{ color: 'var(--accent)' }} />
                </div>
                <div className="flex-1 min-w-0 pr-2">
                  <div className="text-sm font-medium truncate" style={{ color: 'var(--fg)' }}>
                    {p.name}
                  </div>
                  <div className="text-xs mt-0.5 truncate font-mono" style={{ color: 'var(--fg-subtle)' }}>
                    {p.path}
                  </div>
                </div>
                <button
                  onClick={(e) => askRemoveVault(e, p)}
                  className="opacity-0 group-hover:opacity-100 p-1 rounded flex-shrink-0 transition-opacity hover:bg-red-500/20"
                  style={{ color: 'var(--fg-subtle)' }}
                  title="Remove vault"
                >
                  <X size={12} />
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* ── Right: actions ── */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* header */}
          <div
            className="flex items-center gap-3 px-6 py-3 border-b"
            style={{ borderColor: 'var(--border)' }}
          >
            <span style={{ color: 'var(--accent)', fontSize: 20, lineHeight: 1, fontWeight: 700 }}>◆</span>
            <div className="flex-1">
              <div className="font-bold text-sm" style={{ color: 'var(--fg)' }}>Wiki</div>
              <div className="text-xs" style={{ color: 'var(--fg-subtle)' }}>Vault Manager</div>
            </div>
            {activeProject && (
              <button
                onClick={onClose}
                className="px-3 py-1 rounded text-xs border transition-colors"
                style={{ borderColor: 'var(--border)', color: 'var(--fg-subtle)' }}
              >
                Cancel
              </button>
            )}
            <button
              onClick={onClose}
              className="p-1.5 rounded hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--fg-subtle)' }}
            >
              <X size={15} />
            </button>
          </div>

          {/* home mode */}
          {mode === 'home' && (
            <div className="flex-1 flex flex-col justify-center gap-4 px-6 py-6">
              <p className="text-xs mb-1" style={{ color: 'var(--fg-subtle)' }}>
                Select a vault from the list on the left or add a new one.
              </p>
              <OptionCard
                icon={<Plus size={18} style={{ color: 'var(--accent)' }} />}
                title="Create new vault"
                desc="Initialize a new Wiki vault in the specified folder."
                action="Create"
                onAction={() => {
                  setMode('create')
                  setCreateDir(true)
                }}
              />
              <OptionCard
                icon={<FolderOpen size={18} style={{ color: 'var(--accent)' }} />}
                title="Open folder as vault"
                desc="Add an existing Markdown folder to the vault list."
                action="Open"
                onAction={() => {
                  setMode('open')
                  setCreateDir(false)
                }}
              />
            </div>
          )}

          {/* create / open form */}
          {(mode === 'create' || mode === 'open') && (
            <form onSubmit={submit} className="flex-1 flex flex-col px-6 py-5 gap-3">
              <h3 className="font-semibold text-sm mb-1" style={{ color: 'var(--fg)' }}>
                {mode === 'create' ? '◇ Create new vault' : '◇ Open folder as vault'}
              </h3>

              <label className="flex flex-col gap-1">
                <span className="text-xs" style={{ color: 'var(--fg-subtle)' }}>Vault name</span>
                <input
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="My Knowledge Base"
                  className="w-full px-3 py-1.5 rounded text-sm outline-none"
                  style={{
                    background: 'var(--bg-input)',
                    border: '1px solid var(--border)',
                    color: 'var(--fg)',
                  }}
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-xs" style={{ color: 'var(--fg-subtle)' }}>Folder path</span>
                <input
                  value={path}
                  onChange={(e) => setPath(e.target.value)}
                  placeholder="/Users/you/notes"
                  className="w-full px-3 py-1.5 rounded text-sm outline-none font-mono"
                  style={{
                    background: 'var(--bg-input)',
                    border: '1px solid var(--border)',
                    color: 'var(--fg)',
                  }}
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-xs" style={{ color: 'var(--fg-subtle)' }}>Description (optional)</span>
                <input
                  value={desc}
                  onChange={(e) => setDesc(e.target.value)}
                  placeholder="Personal notes..."
                  className="w-full px-3 py-1.5 rounded text-sm outline-none"
                  style={{
                    background: 'var(--bg-input)',
                    border: '1px solid var(--border)',
                    color: 'var(--fg)',
                  }}
                />
              </label>

              {mode === 'create' && (
                <label className="flex items-center gap-2 cursor-pointer text-xs" style={{ color: 'var(--fg-muted)' }}>
                  <input
                    type="checkbox"
                    checked={createDir}
                    onChange={(e) => setCreateDir(e.target.checked)}
                    className="rounded"
                  />
                  Auto-create folder if it does not exist
                </label>
              )}

              {error && (
                <p className="text-xs px-3 py-2 rounded" style={{ color: '#f87171', background: 'rgba(239,68,68,0.1)' }}>
                  {error}
                </p>
              )}

              <div className="flex gap-2 mt-auto pt-2">
                <button
                  type="button"
                  onClick={goBack}
                  className="px-4 py-1.5 rounded text-sm border transition-colors hover:bg-[var(--bg-hover)]"
                  style={{ borderColor: 'var(--border)', color: 'var(--fg)', background: 'transparent' }}
                >
                  Back
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 px-4 py-1.5 rounded text-sm text-white font-medium disabled:opacity-60 transition-opacity"
                  style={{ background: 'var(--accent)' }}
                >
                  {loading ? 'Processing...' : mode === 'create' ? 'Create Vault' : 'Open Vault'}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
    </>
  )
}

// ── Option card ───────────────────────────────────────────────────────────────

function OptionCard({
  icon,
  title,
  desc,
  action,
  onAction,
}: {
  icon: React.ReactNode
  title: string
  desc: string
  action: string
  onAction: () => void
}) {
  return (
    <div
      className="flex items-center gap-4 px-5 py-4 rounded-lg border cursor-pointer transition-all hover:border-[var(--accent)]"
      style={{ borderColor: 'var(--border)', background: 'var(--bg-item)' }}
      onClick={onAction}
    >
      <div className="flex-shrink-0">{icon}</div>
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-sm" style={{ color: 'var(--fg)' }}>{title}</div>
        <div className="text-xs mt-0.5" style={{ color: 'var(--fg-subtle)' }}>{desc}</div>
      </div>
      <button
        onClick={(e) => { e.stopPropagation(); onAction() }}
        className="px-4 py-1.5 rounded text-sm font-medium text-white flex-shrink-0"
        style={{ background: 'var(--accent)' }}
      >
        {action}
      </button>
    </div>
  )
}
