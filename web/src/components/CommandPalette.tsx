import { useEffect, useRef, useMemo, useState } from 'react'
import { Search, FileText, Hash, Folder } from 'lucide-react'
import { useWikiStore } from '../store/useWikiStore'
import { fileIcon } from '../utils/fileIcon'

interface Props {
  onClose: () => void
}

export default function CommandPalette({ onClose }: Props) {
  const { pages, openPageTab, setActiveTab, activeProject } = useWikiStore()
  const [query, setQuery] = useState('')
  const [selectedIdx, setSelectedIdx] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setTimeout(() => inputRef.current?.focus(), 30)
  }, [])

  // Fuzzy filter — rank exact prefix matches higher
  const items = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) {
      // Show recently accessed: just return all pages limited
      return pages.slice(0, 20)
    }
    return pages
      .map((p) => {
        const name = p.path.split('/').pop()?.replace(/\.md$/i, '') ?? ''
        const nameLower = name.toLowerCase()
        const pathLower = p.path.toLowerCase()
        const nameMatch = nameLower.includes(q)
        const pathMatch = pathLower.includes(q)
        if (!nameMatch && !pathMatch) return null
        // Score: prefix match > contains
        const score = nameLower.startsWith(q) ? 2 : nameMatch ? 1 : 0
        return { page: p, score }
      })
      .filter(Boolean)
      .sort((a, b) => b!.score - a!.score)
      .slice(0, 20)
      .map((x) => x!.page)
  }, [pages, query])

  // Reset selection when query changes
  useEffect(() => { setSelectedIdx(0) }, [query])

  // Scroll selected item into view
  useEffect(() => {
    const el = listRef.current?.children[selectedIdx] as HTMLElement | undefined
    el?.scrollIntoView({ block: 'nearest' })
  }, [selectedIdx])

  const openItem = (idx: number) => {
    const page = items[idx]
    if (!page) return
    openPageTab(page)
    setActiveTab('pages')
    onClose()
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault()
        setSelectedIdx((i) => Math.min(i + 1, items.length - 1))
        break
      case 'ArrowUp':
        e.preventDefault()
        setSelectedIdx((i) => Math.max(i - 1, 0))
        break
      case 'Enter':
        e.preventDefault()
        openItem(selectedIdx)
        break
      case 'Escape':
        onClose()
        break
    }
  }

  return (
    <div
      className="fixed inset-0 z-[200] flex items-start justify-center"
      style={{ background: 'rgba(0,0,0,0.55)', backdropFilter: 'blur(3px)', paddingTop: '12vh' }}
      onMouseDown={onClose}
    >
      <div
        className="w-full rounded-xl overflow-hidden flex flex-col"
        style={{
          maxWidth: 560,
          margin: '0 16px',
          maxHeight: '70vh',
          background: 'var(--bg-panel)',
          border: '1px solid color-mix(in srgb, var(--border) 80%, transparent)',
          boxShadow: '0 32px 80px rgba(0,0,0,0.7), 0 4px 16px rgba(0,0,0,0.4)',
        }}
        onMouseDown={(e) => e.stopPropagation()}
      >
        {/* ── Input ── */}
        <div
          className="flex items-center gap-3 px-4 border-b flex-shrink-0"
          style={{ borderColor: 'var(--border)' }}
        >
          <Search size={16} style={{ color: 'var(--fg-subtle)', flexShrink: 0 }} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search pages…"
            className="flex-1 py-4 text-sm bg-transparent outline-none"
            style={{ color: 'var(--fg)', caretColor: 'var(--accent)' }}
            spellCheck={false}
          />
          {query && (
            <button
              onClick={() => setQuery('')}
              className="text-[11px] px-2 py-0.5 rounded"
              style={{ color: 'var(--fg-subtle)', background: 'var(--bg-hover)' }}
            >
              clear
            </button>
          )}
          <kbd
            className="text-[10px] px-1.5 py-0.5 rounded border flex-shrink-0"
            style={{ borderColor: 'var(--border)', color: 'var(--fg-subtle)', background: 'var(--bg-hover)' }}
          >
            ESC
          </kbd>
        </div>

        {/* ── Section header ── */}
        {items.length > 0 && (
          <div
            className="px-4 py-1.5 text-[10px] font-semibold uppercase tracking-widest flex-shrink-0"
            style={{ color: 'var(--fg-subtle)', background: 'color-mix(in srgb, var(--bg-panel) 90%, var(--bg-hover))' }}
          >
            {query ? `${items.length} results` : 'Pages'}
          </div>
        )}

        {/* ── Results list ── */}
        <div ref={listRef} className="overflow-y-auto flex-1">
          {items.length === 0 && (
            <div className="py-10 text-center text-sm" style={{ color: 'var(--fg-subtle)' }}>
              No pages found
            </div>
          )}
          {items.map((page, i) => {
            const Icon = fileIcon(page.path)
            const name = page.path.split('/').pop()?.replace(/\.md$/i, '') ?? page.path
            const folder = page.path.includes('/')
              ? page.path.split('/').slice(0, -1).join('/')
              : ''
            const isSelected = i === selectedIdx
            return (
              <button
                key={page.path}
                onClick={() => openItem(i)}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-left transition-colors"
                style={{
                  background: isSelected ? 'color-mix(in srgb, var(--accent) 12%, var(--bg-base))' : 'transparent',
                  borderLeft: isSelected ? '2px solid var(--accent)' : '2px solid transparent',
                }}
                onMouseMove={() => setSelectedIdx(i)}
              >
                <Icon
                  size={14}
                  style={{ flexShrink: 0, color: isSelected ? 'var(--accent)' : 'var(--fg-subtle)' }}
                />
                <span
                  className="flex-1 text-sm truncate"
                  style={{ color: isSelected ? 'var(--fg)' : 'var(--fg-muted)' }}
                >
                  {name}
                </span>
                {folder && (
                  <span
                    className="text-[11px] flex items-center gap-1 flex-shrink-0"
                    style={{ color: 'var(--fg-subtle)', maxWidth: 140 }}
                  >
                    <Folder size={10} />
                    <span className="truncate">{folder}</span>
                  </span>
                )}
              </button>
            )
          })}
        </div>

        {/* ── Footer ── */}
        <div
          className="flex items-center gap-4 px-4 py-2 border-t flex-shrink-0 text-[11px]"
          style={{ borderColor: 'var(--border)', color: 'var(--fg-subtle)' }}
        >
          <span>↑↓ navigate</span>
          <span>↵ open</span>
          <span>esc close</span>
          {activeProject && (
            <span
              className="ml-auto flex items-center gap-1 truncate"
              style={{ maxWidth: 160, color: 'var(--fg-subtle)' }}
            >
              <Hash size={10} />
              {activeProject.name}
            </span>
          )}
        </div>
      </div>
    </div>
  )
}
