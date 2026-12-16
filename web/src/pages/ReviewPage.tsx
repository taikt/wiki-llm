import { useEffect, useState } from 'react'
import { CheckCircle2, RefreshCw, AlertTriangle } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import type { ReviewItem } from '../types'

const TYPE_COLORS: Record<string, string> = {
  broken_link: 'text-red-400',
  missing_section: 'text-yellow-400',
  outdated_content: 'text-orange-400',
  general: 'text-gray-400',
}

export default function ReviewPage() {
  const { activeProject } = useWikiStore()
  const [items, setItems] = useState<ReviewItem[]>([])
  const [loading, setLoading] = useState(false)
  const [resolving, setResolving] = useState<string | null>(null)
  const [showResolved, setShowResolved] = useState(false)

  const load = async () => {
    if (!activeProject) return
    setLoading(true)
    try {
      const data = await api.review.list(activeProject.id)
      setItems(data)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  useEffect(() => { load() }, [activeProject?.id])

  const resolve = async (id: string) => {
    if (!activeProject) return
    setResolving(id)
    try {
      await api.review.resolve(activeProject.id, id)
      setItems((prev) => prev.map((i) => i.id === id ? { ...i, resolved: true } : i))
    } catch {} finally { setResolving(null) }
  }

  const filtered = showResolved ? items : items.filter((i) => !i.resolved)
  const unresolvedCount = items.filter((i) => !i.resolved).length

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-[var(--border)] bg-[var(--bg-panel)]">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-[var(--fg-muted)]">Review Items</h2>
          {unresolvedCount > 0 && (
            <span className="text-xs px-1.5 py-0.5 rounded-full" style={{ background: 'rgba(239,68,68,0.15)', color: '#ef4444' }}>
              {unresolvedCount}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-[var(--fg-subtle)] cursor-pointer">
            <input
              type="checkbox"
              checked={showResolved}
              onChange={(e) => setShowResolved(e.target.checked)}
              className="accent-blue-500"
            />
            Show resolved
          </label>
          <button onClick={load} disabled={loading} className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1">
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-3">
        {!activeProject && <p className="text-sm text-[var(--fg-subtle)]">Select a project.</p>}

        {!loading && filtered.length === 0 && activeProject && (
          <div className="flex flex-col items-center justify-center h-40 text-[var(--fg-subtle)] gap-2">
            <CheckCircle2 size={28} className="text-green-500" />
            <p className="text-sm">
              {showResolved ? 'No review items.' : 'Nothing to review.'}
            </p>
          </div>
        )}

        <div className="space-y-2">
          {filtered.map((item) => (
            <div
              key={item.id}
              className={`bg-[var(--bg-item)] border border-[var(--border)] rounded-lg p-3 ${
                item.resolved ? 'opacity-50' : ''
              }`}
            >
              <div className="flex items-start gap-2">
                <AlertTriangle
                  size={14}
                  className={`mt-0.5 flex-shrink-0 ${TYPE_COLORS[item.type] ?? 'text-[var(--fg-subtle)]'}`}
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-[var(--fg)]">{item.title}</span>
                    <span className={`text-xs px-1.5 py-0.5 rounded bg-[var(--bg-hover)] ${TYPE_COLORS[item.type] ?? 'text-[var(--fg-subtle)]'}`}>
                      {item.type}
                    </span>
                    {item.resolved && (
                      <span className="text-xs text-green-500 flex items-center gap-0.5">
                        <CheckCircle2 size={11} /> resolved
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[var(--fg-subtle)] mt-1">{item.description}</p>
                  {item.affected_pages && item.affected_pages.length > 0 && (
                    <p className="text-xs text-[var(--fg-subtle)] mt-1">
                      Pages: {item.affected_pages.slice(0, 3).join(', ')}
                      {item.affected_pages.length > 3 && ` +${item.affected_pages.length - 3} more`}
                    </p>
                  )}
                </div>
                {!item.resolved && (
                  <button
                    onClick={() => resolve(item.id)}
                    disabled={resolving === item.id}
                    className="flex-shrink-0 flex items-center gap-1 text-xs px-2 py-1 bg-green-800/50 hover:bg-green-700/60 text-green-400 rounded transition-colors disabled:opacity-50"
                  >
                    <CheckCircle2 size={12} />
                    {resolving === item.id ? '…' : 'Resolve'}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
