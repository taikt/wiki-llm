import { useState } from 'react'
import { Search, FileText } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import type { SearchResult } from '../types'

export default function SearchPage() {
  const { activeProject, setActiveTab, setOpenedPage } = useWikiStore()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [loading, setLoading] = useState(false)
  const [searched, setSearched] = useState(false)

  const doSearch = async () => {
    if (!activeProject || !query.trim()) return
    setLoading(true)
    setSearched(true)
    try {
      const r = await api.search.query(activeProject.id, query)
      setResults(r)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const openPage = async (path: string) => {
    if (!activeProject) return
    try {
      const page = await api.wiki.getPage(activeProject.id, path)
      setOpenedPage(page)
      setActiveTab('pages')
    } catch {}
  }

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-panel)]">
        <h2 className="text-sm font-semibold text-[var(--fg-muted)] mb-2">Search Wiki</h2>
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--fg-subtle)]" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && doSearch()}
              placeholder="Search wiki…"
              className="w-full bg-[var(--bg-input)] border border-[var(--border)] rounded-lg pl-9 pr-3 py-2 text-sm text-[var(--fg)] placeholder-[var(--fg-placeholder)] focus:outline-none focus:border-blue-500"
            />
          </div>
          <button
            onClick={doSearch}
            disabled={!activeProject || loading}
            className="px-3 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 rounded-lg text-sm text-white transition-colors"
          >
            {loading ? '…' : 'Search'}
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-3">
        {!activeProject && (
          <p className="text-sm text-[var(--fg-subtle)]">Select a project to search.</p>
        )}

        {searched && !loading && results.length === 0 && (
          <p className="text-sm text-[var(--fg-subtle)]">No results found for "{query}".</p>
        )}

        <div className="space-y-2">
          {results.map((r) => (
            <button
              key={r.path}
              onClick={() => openPage(r.path)}
              className="w-full text-left bg-[var(--bg-item)] hover:bg-[var(--bg-hover)] border border-[var(--border)] rounded-lg p-3 transition-colors group"
            >
              <div className="flex items-center gap-2 mb-1">
                <FileText size={14} className="text-blue-400 flex-shrink-0" />
                <span className="text-sm font-medium text-[var(--fg-muted)] group-hover:text-blue-400 truncate">
                  {r.title}
                </span>
                {r.title_match && (
                  <span className="text-xs px-1.5 py-0.5 rounded flex-shrink-0" style={{ background: 'rgba(59,130,246,0.15)', color: '#3b82f6' }}>
                    title
                  </span>
                )}
                <span className="ml-auto text-xs text-[var(--fg-subtle)] flex-shrink-0">
                  {(r.score * 100).toFixed(0)}%
                </span>
              </div>
              <p className="text-xs text-[var(--fg-subtle)] truncate">{r.path}</p>
              {r.snippet && (
                <p className="text-xs text-[var(--fg-subtle)] mt-1 line-clamp-2">{r.snippet}</p>
              )}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
