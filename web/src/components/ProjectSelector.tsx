import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Plus, X } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'

export default function ProjectSelector() {
  const { projects, setProjects, activeProject, setActiveProject } = useWikiStore()
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', path: '', description: '' })
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const dropdownRef = useRef<HTMLDivElement>(null)

  const loadProjects = () => {
    setLoading(true)
    api.projects.list()
      .then((ps) => {
        setProjects(ps)
        if (!activeProject && ps.length > 0) setActiveProject(ps[0])
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadProjects()
  }, [])

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.name.trim() || !form.path.trim()) {
      setError('Name and path are required')
      return
    }
    setCreating(true)
    setError('')
    try {
      const newProject = await api.projects.create(form.name.trim(), form.path.trim(), form.description.trim())
      setProjects([...projects, newProject])
      setActiveProject(newProject)
      setShowCreate(false)
      setForm({ name: '', path: '', description: '' })
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to create project')
    } finally {
      setCreating(false)
    }
  }

  if (loading) return <div className="text-xs text-[var(--fg-subtle)] px-2">Loading projects…</div>

  return (
    <>
      <div className="relative flex items-center gap-1" ref={dropdownRef}>
        <button
          onClick={() => setOpen(!open)}
          className="flex items-center gap-1.5 text-sm text-[var(--fg)] bg-[var(--bg-input)] border border-[var(--border)] rounded px-2.5 py-1.5 hover:bg-[var(--bg-hover)] transition-colors"
        >
          <span className="max-w-[160px] truncate">
            {activeProject?.name ?? 'Select project…'}
          </span>
          <ChevronDown size={14} className="text-[var(--fg-subtle)]" />
        </button>

        <button
          onClick={() => { setOpen(false); setShowCreate(true) }}
          title="New project"
          className="flex items-center justify-center w-7 h-7 rounded bg-[var(--bg-input)] border border-[var(--border)] text-[var(--fg-subtle)] hover:text-[var(--fg)] hover:bg-[var(--bg-hover)] transition-colors"
        >
          <Plus size={14} />
        </button>

        {open && (
          <div className="absolute top-full mt-1 left-0 z-50 bg-[var(--bg-panel)] border border-[var(--border)] rounded shadow-xl min-w-[200px]">
            {projects.length === 0 && (
              <div className="px-3 py-2 text-xs text-[var(--fg-subtle)]">No projects yet</div>
            )}
            {projects.map((p) => (
              <button
                key={p.id}
                onClick={() => { setActiveProject(p); setOpen(false) }}
                className="w-full text-left px-3 py-2 text-sm hover:bg-[var(--bg-hover)] text-[var(--fg)] truncate"
              >
                {p.name}
                <span className="block text-xs text-[var(--fg-subtle)] truncate">{p.path}</span>
              </button>
            ))}
            <div className="border-t border-[var(--border)]">
              <button
                onClick={() => { setOpen(false); setShowCreate(true) }}
                className="w-full text-left px-3 py-2 text-sm text-blue-400 hover:bg-[var(--bg-hover)] flex items-center gap-2"
              >
                <Plus size={13} /> New project…
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Create project modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
          <div className="bg-[var(--bg-panel)] border border-[var(--border)] rounded-lg shadow-2xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-[var(--fg)]">New Project</h2>
              <button
                onClick={() => { setShowCreate(false); setError('') }}
                className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)]"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs text-[var(--fg-subtle)] mb-1">Project name <span className="text-red-400">*</span></label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="My Wiki Project"
                  className="w-full bg-[var(--bg-input)] border border-[var(--border)] rounded px-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
                  autoFocus
                />
              </div>

              <div>
                <label className="block text-xs text-[var(--fg-subtle)] mb-1">Folder path <span className="text-red-400">*</span></label>
                <input
                  type="text"
                  value={form.path}
                  onChange={(e) => setForm({ ...form, path: e.target.value })}
                  placeholder="/absolute/path/to/project"
                  className="w-full bg-[var(--bg-input)] border border-[var(--border)] rounded px-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
                />
                <p className="text-xs text-[var(--fg-subtle)] mt-1">The folder must contain a <code className="text-[var(--fg-muted)]">wiki/</code> subdirectory.</p>
              </div>

              <div>
                <label className="block text-xs text-[var(--fg-subtle)] mb-1">Description <span className="text-[var(--fg-subtle)]">(optional)</span></label>
                <input
                  type="text"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Short description"
                  className="w-full bg-[var(--bg-input)] border border-[var(--border)] rounded px-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
                />
              </div>

              {error && <p className="text-xs text-red-400">{error}</p>}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => { setShowCreate(false); setError('') }}
                  className="px-4 py-2 text-sm text-[var(--fg-subtle)] hover:text-[var(--fg)] transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded transition-colors"
                >
                  {creating ? 'Creating…' : 'Create'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  )
}
