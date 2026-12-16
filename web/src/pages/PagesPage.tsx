import { useEffect, useState, useRef, useCallback, useMemo } from 'react'
import type React from 'react'
import { FileText, Check, Loader2, X, Pin, ChevronLeft, ChevronRight, List } from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import TabContextMenu from '../components/TabContextMenu'
import FileViewer from '../components/FileViewer'
import MarkdownRenderer, { slugHeading, resolveWikiPage } from '../components/MarkdownRenderer'
import MarkdownEditor, { type MarkdownEditorHandle } from '../components/MarkdownEditor'
import { fileIcon } from '../utils/fileIcon'

// ─── Outline helpers ────────────────────────────────────────────────────────

interface Heading { level: 1 | 2 | 3; text: string; id: string }

function stripFrontmatterBody(content: string): string {
  if (!content.startsWith('---')) return content
  const end = content.indexOf('\n---', 3)
  return end === -1 ? content : content.slice(end + 4).replace(/^\n/, '')
}

function extractHeadings(content: string): Heading[] {
  const body = stripFrontmatterBody(content)
  return body.split('\n')
    .map(line => {
      const m = line.match(/^(#{1,3})\s+(.+)$/)
      if (!m) return null
      const level = m[1].length as 1 | 2 | 3
      const text = m[2].trim().replace(/\*+/g, '')
      return { level, text, id: slugHeading(text) }
    })
    .filter(Boolean) as Heading[]
}

function OutlinePanel({ headings, onHeadingClick, onClose }: { headings: Heading[]; onHeadingClick?: (h: Heading) => void; onClose?: () => void }) {
  const [active, setActive] = useState('')
  const handleClick = (h: Heading) => {
    setActive(h.id)
    if (onHeadingClick) {
      onHeadingClick(h)
    } else {
      document.getElementById(h.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }
  return (
    <div
      className="flex-shrink-0 w-52 overflow-y-auto border-l flex flex-col"
      style={{ background: 'var(--bg-panel)', borderColor: 'var(--border)' }}
    >
      <div
        className="sticky top-0 px-3 py-2 text-[10px] font-semibold uppercase tracking-widest border-b flex-shrink-0 flex items-center justify-between"
        style={{ background: 'var(--bg-panel)', borderColor: 'var(--border)', color: 'var(--fg-subtle)' }}
      >
        <span>Outline</span>
        {onClose && (
          <button
            onClick={onClose}
            className="p-0.5 rounded hover:bg-[var(--bg-hover)] transition-colors"
            style={{ color: 'var(--fg-subtle)' }}
            title="Hide outline"
          >
            <X size={12} />
          </button>
        )}
      </div>
      <div className="py-1">
        {headings.map((h, i) => (
          <button
            key={`${h.id}-${i}`}
            onClick={() => handleClick(h)}
            className="w-full text-left py-1 hover:bg-[var(--bg-hover)] transition-colors truncate text-[12px]"
            style={{
              paddingLeft: h.level === 1 ? 12 : h.level === 2 ? 20 : 28,
              color: active === h.id ? 'var(--accent)' : 'var(--fg-muted)',
              fontWeight: h.level === 1 ? 600 : 400,
            }}
            title={h.text}
          >
            {h.text}
          </button>
        ))}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────

function extractTitle(content: string): string {
  const m = content.match(/^#\s+(.+)/m)
  return m ? m[1].trim() : ''
}

export default function PagesPage() {
  const {
    activeProject,
    openedPage, updateTab, closePageTab, activeTabPath, setActiveTabPath, openTabs,
    pinnedTabs, pinTab, unpinTab, closeOtherTabs, closeAllTabs, closeTabsToRight, closeTabsToLeft, renameTab,
    tabNavHistories, tabNavIndices, navigateWithinTab, navigateBack, navigateForward,
    pages,
  } = useWikiStore()

  // Derived: can we go back/forward in the current tab's history?
  const canGoBack = activeTabPath
    ? (tabNavIndices[activeTabPath] ?? 0) > 0
    : false
  const canGoForward = activeTabPath
    ? (tabNavIndices[activeTabPath] ?? 0) < ((tabNavHistories[activeTabPath]?.length ?? 1) - 1)
    : false

  const [editContent, setEditContent] = useState('')
  const [autoSaveStatus, setAutoSaveStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [viewMode, setViewMode] = useState<'edit' | 'preview'>('edit')
  const [outlineOpen, setOutlineOpen] = useState(true)
  const autoSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const editorRef = useRef<MarkdownEditorHandle | null>(null)
  const editorContainerRef = useRef<HTMLDivElement>(null)

  // Outline headings derived from current content
  const headings = useMemo(
    () => (openedPage?.path.endsWith('.md') ? extractHeadings(editContent) : []),
    [editContent, openedPage?.path]
  )

  // Navigate to a wikilink target from the CodeMirror editor
  const handleEditorWikiClick = useCallback(async (target: string) => {
    if (!activeProject || !activeTabPath) return
    const localPage = resolveWikiPage(target, pages)
    const base = (localPage?.path ?? target.replace(/^\//, '')).replace(/\.md$/, '')
    for (const candidate of ([localPage?.path, `${base}.md`, base].filter(Boolean) as string[])) {
      try {
        const page = await api.wiki.getPage(activeProject.id, candidate)
        navigateWithinTab(activeTabPath, page)
        return
      } catch { /* try next */ }
    }
    if (localPage) navigateWithinTab(activeTabPath, localPage)
  }, [activeProject, activeTabPath, pages, navigateWithinTab])
  // Track in-flight edits via refs so we can flush on tab switch
  const editContentRef = useRef('')
  const prevPathRef = useRef<string | null>(null)

  // Context menu state
  const [ctxMenu, setCtxMenu] = useState<{ path: string; x: number; y: number } | null>(null)

  const openCtxMenu = (e: React.MouseEvent, path: string) => {
    e.preventDefault()
    e.stopPropagation()
    setCtxMenu({ path, x: e.clientX, y: e.clientY })
  }

  const handleRename = async (path: string) => {
    if (!activeProject) return
    const fileName = path.split('/').pop() ?? ''
    const stem = fileName.replace(/\.md$/, '')
    const newStem = window.prompt('New file name (without .md):', stem)
    if (!newStem || newStem.trim() === stem) return
    const dir = path.includes('/') ? path.substring(0, path.lastIndexOf('/') + 1) : ''
    const newPath = `${dir}${newStem.trim()}.md`
    try {
      const updated = await api.wiki.renamePage(activeProject.id, path, newPath)
      renameTab(path, updated.path, updated.title)
    } catch (e) { console.error('Rename failed', e) }
  }

  const handleDeleteFromTab = async (path: string) => {
    if (!activeProject) return
    if (!window.confirm(`Delete "${path.split('/').pop()}"? This cannot be undone.`)) return
    try {
      await api.wiki.deletePage(activeProject.id, path)
      closePageTab(path)
    } catch (e) { console.error('Delete failed', e) }
  }

  // When switching to a new tab → focus the editor (live preview doesn't need mode reset)
  const prevActiveTabRef = useRef<string | null>(null)
  useEffect(() => {
    if (activeTabPath !== prevActiveTabRef.current) {
      prevActiveTabRef.current = activeTabPath ?? null
      // Stay in edit mode (live preview) when switching tabs
      if (viewMode === 'edit') {
        setTimeout(() => editorRef.current?.focus(), 50)
      }
    }
  }, [activeTabPath])

  // Sync textarea when the active tab OR the navigate-within page changes
  const prevDisplayPathRef = useRef<string | null>(null)

  useEffect(() => {
    const prevPath = prevPathRef.current
    const prevDisplayPath = prevDisplayPathRef.current
    const pendingContent = editContentRef.current
    const currentDisplayPath = openedPage?.path ?? null

    // Flush unsaved edits when leaving a page (whether tab switch or back/forward)
    if (prevDisplayPath && prevDisplayPath !== currentDisplayPath && activeProject) {
      if (autoSaveTimer.current) { clearTimeout(autoSaveTimer.current); autoSaveTimer.current = null }
      // Find the origin tab of the page just left (to get projectId)
      if (pendingContent !== '') {
        const rootTabPath = prevPath ?? prevDisplayPath
        const prevTab = openTabs.find(t => t.path === rootTabPath)
        // Only save if that page is still open (avoid saving a closed page)
        if (prevTab || openTabs.some(t => t.path === prevDisplayPath)) {
          api.wiki.updatePage(activeProject.id, prevDisplayPath, pendingContent)
            .then(updated => updateTab(updated))
            .catch(console.error)
        }
      }
    }

    prevPathRef.current = activeTabPath ?? null
    prevDisplayPathRef.current = currentDisplayPath
    setAutoSaveStatus('idle')
    if (autoSaveTimer.current) clearTimeout(autoSaveTimer.current)
    if (openedPage) {
      setEditContent(openedPage.content)
      editContentRef.current = openedPage.content
    }
  }, [activeTabPath, openedPage?.path])

  // When switching tabs → focus the editor if in edit mode
  useEffect(() => {
    if (viewMode === 'edit' && openedPage) {
      setTimeout(() => editorRef.current?.focus(), 50)
    }
  }, [activeTabPath])

  // ⌘E = toggle Reading ↔ Editing
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (!openedPage?.path.endsWith('.md')) return
      if ((e.ctrlKey || e.metaKey) && e.key === 'e') {
        e.preventDefault()
        setViewMode(m => m === 'preview' ? 'edit' : 'preview')
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [openedPage])

  // Focus + select title when new file is created (signal from FileExplorer)
  useEffect(() => {
    const handler = (e: Event) => {
      const { titleLen } = (e as CustomEvent).detail ?? {}
      setViewMode('edit')
      setTimeout(() => {
        editorRef.current?.setSelection(2, titleLen ?? 2)
      }, 80)
    }
    window.addEventListener('wiki:focus-editor', handler)
    return () => window.removeEventListener('wiki:focus-editor', handler)
  }, [])

  // ── Auto-save: debounce 1.5s ───────────────────────────────────────────────
  const doSave = useCallback(async (content: string) => {
    if (!activeProject || !openedPage) return
    setAutoSaveStatus('saving')
    try {
      const updated = await api.wiki.updatePage(activeProject.id, openedPage.path, content)
      updateTab(updated)

      // Auto-rename: if the file is named "Untitled X" and the H1 title changed → rename the file too
      const stem = openedPage.path.split('/').pop()!.replace(/\.md$/i, '')
      if (/^Untitled(\s\d+)?$/i.test(stem)) {
        const h1Title = extractTitle(content).trim()
        if (h1Title && h1Title !== stem) {
          const safeName = h1Title.replace(/[/\\:*?"<>|]/g, '').trim()
          if (safeName) {
            const dir = openedPage.path.includes('/')
              ? openedPage.path.slice(0, openedPage.path.lastIndexOf('/') + 1)
              : ''
            const newPath = `${dir}${safeName}.md`
            try {
              const renamed = await api.wiki.renamePage(activeProject.id, openedPage.path, newPath)
              renameTab(openedPage.path, renamed.path, renamed.title)
            } catch (e) { console.error('Auto-rename failed', e) }
          }
        }
      }

      setAutoSaveStatus('saved')
      setTimeout(() => setAutoSaveStatus('idle'), 2000)
    } catch (e) {
      console.error('Auto-save failed', e)
      setAutoSaveStatus('idle')
    }
  }, [activeProject, openedPage])

  useEffect(() => {
    if (!openedPage) return
    if (autoSaveTimer.current) clearTimeout(autoSaveTimer.current)
    autoSaveTimer.current = setTimeout(() => doSave(editContent), 1500)
    return () => { if (autoSaveTimer.current) clearTimeout(autoSaveTimer.current) }
  }, [editContent])

  if (openTabs.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3" style={{ color: 'var(--fg-subtle)' }}>
        <FileText size={40} strokeWidth={1} style={{ opacity: 0.3 }} />
        <span className="text-sm">Select a page to view its content</span>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full">
      {/* ── Tab bar ── */}
      <div
        className="flex items-end overflow-x-auto border-b flex-shrink-0"
        style={{ background: 'var(--bg-panel)', borderColor: 'var(--border)' }}
      >
        {openTabs.map((tab) => {
          const isActive = activeTabPath === tab.path
          const isPinned = pinnedTabs.includes(tab.path)
          return (
            <div
              key={tab.path}
              className="flex items-center gap-1.5 px-3 py-2 cursor-pointer border-r flex-shrink-0 group transition-colors"
              style={{
                background: isActive ? 'var(--bg-base)' : 'transparent',
                borderRightColor: 'var(--border)',
                borderBottom: isActive ? '2px solid var(--accent)' : '2px solid transparent',
                color: isActive ? 'var(--fg)' : 'var(--fg-subtle)',
                maxWidth: 200,
              }}
              onClick={() => setActiveTabPath(tab.path)}
              onContextMenu={(e) => openCtxMenu(e, tab.path)}
            >
              {isPinned
                ? <Pin size={11} style={{ flexShrink: 0, color: 'var(--accent)' }} />
                : (() => { const Icon = fileIcon(tab.path); return <Icon size={12} style={{ flexShrink: 0, color: isActive ? 'var(--accent)' : 'var(--fg-subtle)' }} /> })()
              }
              <span className="text-xs font-medium truncate" style={{ maxWidth: 140 }}>
        {tab.path.split('/').pop()?.replace(/\.md$/i, '') || tab.title || 'Untitled'}
              </span>
              <button
                onClick={(e) => { e.stopPropagation(); closePageTab(tab.path) }}
                className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[var(--bg-hover)] flex-shrink-0 transition-opacity ml-0.5"
                style={{ color: 'var(--fg-subtle)' }}
              >
                <X size={10} />
              </button>
            </div>
          )
        })}

        <div className="flex-1" />

        {openedPage && autoSaveStatus !== 'idle' && (
          <div className="flex items-center gap-1 px-3 py-1.5 flex-shrink-0">
            <span className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--fg-subtle)' }}>
              {autoSaveStatus === 'saving'
                ? <><Loader2 size={11} className="animate-spin" />Saving…</>
                : <><Check size={11} style={{ color: '#4caf50' }} />Saved</>}
            </span>
          </div>
        )}

      </div>

      {/* ── Tab context menu ── */}
      {ctxMenu && (
        <TabContextMenu
          path={ctxMenu.path}
          x={ctxMenu.x}
          y={ctxMenu.y}
          isPinned={pinnedTabs.includes(ctxMenu.path)}
          onClose={() => setCtxMenu(null)}
          onCloseTab={() => closePageTab(ctxMenu.path)}
          onCloseOthers={() => closeOtherTabs(ctxMenu.path)}
          onCloseToRight={() => closeTabsToRight(ctxMenu.path)}
          onCloseToLeft={() => closeTabsToLeft(ctxMenu.path)}
          onCloseAll={() => closeAllTabs()}
          onPin={() =>
            pinnedTabs.includes(ctxMenu.path) ? unpinTab(ctxMenu.path) : pinTab(ctxMenu.path)
          }
          onRename={() => handleRename(ctxMenu.path)}
          onCopyPath={() => navigator.clipboard.writeText(ctxMenu.path)}
          onRevealInFinder={() => {
            if (activeProject) api.wiki.revealInFinder(activeProject.id, ctxMenu.path).catch(console.error)
          }}
          onDeleteFile={() => handleDeleteFromTab(ctxMenu.path)}
        />
      )}

      {/* ── Navigation bar (back / forward / breadcrumb) ── */}
      {openedPage && (
        <div
          className="flex items-center gap-1 px-2 py-1 border-b flex-shrink-0"
          style={{ background: 'var(--bg-panel)', borderColor: 'var(--border)' }}
        >
          <button
            onClick={() => activeTabPath && navigateBack(activeTabPath)}
            disabled={!canGoBack}
            className="p-1 rounded transition-colors disabled:opacity-25"
            style={{ color: 'var(--fg-muted)' }}
            onMouseEnter={(e) => { if (canGoBack) (e.currentTarget as HTMLButtonElement).style.background = 'var(--bg-hover)' }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLButtonElement).style.background = 'transparent' }}
            title="Go back"
          >
            <ChevronLeft size={15} />
          </button>
          <button
            onClick={() => activeTabPath && navigateForward(activeTabPath)}
            disabled={!canGoForward}
            className="p-1 rounded transition-colors disabled:opacity-25"
            style={{ color: 'var(--fg-muted)' }}
            onMouseEnter={(e) => { if (canGoForward) (e.currentTarget as HTMLButtonElement).style.background = 'var(--bg-hover)' }}
            onMouseLeave={(e) => { (e.currentTarget as HTMLButtonElement).style.background = 'transparent' }}
            title="Go forward"
          >
            <ChevronRight size={15} />
          </button>
          {/* Breadcrumb: folder / filename */}
          <div className="flex items-center gap-1 text-[11px] ml-1 truncate" style={{ color: 'var(--fg-subtle)' }}>
            {openedPage.path.includes('/') && (
              <>
                <span>{openedPage.path.split('/').slice(0, -1).join('/')}</span>
                <span>/</span>
              </>
            )}
            <span style={{ color: 'var(--fg-muted)' }}>
              {openedPage.path.split('/').pop()?.replace(/\.md$/i, '')}
            </span>
          </div>

          <div className="flex-1" />

          {/* Outline toggle — only for .md files */}
          {openedPage.path.endsWith('.md') && (
            <button
              onClick={() => setOutlineOpen((v) => !v)}
              title={outlineOpen ? 'Hide outline' : 'Show outline'}
              className="mr-2 p-1 rounded transition-colors"
              style={{
                color: outlineOpen ? 'var(--accent)' : 'var(--fg-subtle)',
                background: outlineOpen ? 'color-mix(in srgb, var(--accent) 15%, transparent)' : 'transparent',
              }}
            >
              <List size={14} />
            </button>
          )}
        </div>
      )}

      {/* ── Editor / Viewer ── */}
      {openedPage ? (
        openedPage.path.endsWith('.md') ? (
          viewMode === 'preview' ? (
            /* ── Preview (reading) mode ── */
            <div className="flex flex-1 overflow-hidden" style={{ background: 'var(--bg-base)' }}>
              <div
                className="flex-1 overflow-y-auto cursor-text"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest('a')) return
                  const sel = window.getSelection()
                  if (sel && sel.toString().length > 0) return
                  setViewMode('edit')
                  setTimeout(() => editorRef.current?.focus(), 50)
                }}
                title="Click to edit"
              >
                <div className="max-w-3xl mx-auto px-8 py-8">
                  <MarkdownRenderer
                    content={editContent}
                    onNavigate={(page) => {
                      if (!activeTabPath) return
                      navigateWithinTab(activeTabPath, page)
                    }}
                  />
                </div>
              </div>
              {outlineOpen && headings.length >= 2 && <OutlinePanel headings={headings} onClose={() => setOutlineOpen(false)} />}
            </div>
          ) : (
            /* ── Edit mode (live preview via CodeMirror 6) ── */
            <div className="flex flex-1 overflow-hidden" style={{ background: 'var(--bg-base)' }}>
              <div ref={editorContainerRef} className="flex-1 overflow-y-auto">
                <MarkdownEditor
                  ref={editorRef}
                  value={editContent}
                  onChange={(v) => { setEditContent(v); editContentRef.current = v }}
                  onEscape={() => setViewMode('preview')}
                  onWikiLinkClick={handleEditorWikiClick}
                />
              </div>
              {outlineOpen && headings.length >= 2 && (
                <OutlinePanel
                  headings={headings}
                  onHeadingClick={(h) => editorRef.current?.scrollToHeading(h.text)}
                  onClose={() => setOutlineOpen(false)}
                />
              )}
            </div>
          )
        ) : (
          <div className="flex-1 overflow-hidden">
            <FileViewer page={openedPage} projectId={activeProject!.id} />
          </div>
        )
      ) : (
        <div className="flex flex-col items-center justify-center flex-1 gap-2" style={{ color: 'var(--fg-subtle)' }}>
          <FileText size={32} strokeWidth={1} style={{ opacity: 0.3 }} />
          <span className="text-sm">Select a tab to view content</span>
        </div>
      )}
    </div>
  )
}
