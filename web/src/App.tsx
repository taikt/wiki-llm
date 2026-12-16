import { useEffect, useCallback, useState, useRef } from 'react'
import { getHealth, api } from './api/client'
import { useWikiStore } from './store/useWikiStore'
import Sidebar from './components/Sidebar'
import FileExplorer from './components/FileExplorer'
import VaultManager from './components/VaultManager'
import CommandPalette from './components/CommandPalette'
import ChatPage from './pages/ChatPage'
import SearchPage from './pages/SearchPage'
import PagesPage from './pages/PagesPage'
import GraphPage from './pages/GraphPage'
import IngestPage from './pages/IngestPage'
import ReviewPage from './pages/ReviewPage'
import SettingsPage from './pages/SettingsPage'
import { PanelLeftOpen, PanelRightOpen } from 'lucide-react'

export default function App() {
  const { activeTab, setActiveTab, setServerOnline, theme, showVaultManager, setShowVaultManager,
    setLlmProvider, setLlmConfig, setTemperature, setMaxTokens,
    setSearchProvider, setSearchApiKey,
    setConverterEnabled, setConverterTool, setConverterFormats,
    chatPanelOpen, toggleChatPanel,
    fileExplorerOpen, toggleFileExplorer,
    activeProject, setIngestStatus,
    ingestToast, setIngestToast,
  } = useWikiStore()

  const [explorerWidth, setExplorerWidth] = useState(240)
  const [chatWidth, setChatWidth] = useState(320)
  const [cmdPaletteOpen, setCmdPaletteOpen] = useState(false)

  // ── Draggable ingest toast ─────────────────────────────────────────────
  const toastRef = useRef<HTMLDivElement>(null)
  const isDraggingRef = useRef(false)
  const dragStartRef = useRef({ mouseX: 0, mouseY: 0, elemLeft: 0, elemTop: 0 })
  const [toastPos, setToastPos] = useState<{ left: number; top: number } | null>(null)
  // Reset position when a new toast appears
  const prevToastTextRef = useRef<string | null>(null)
  if (ingestToast && ingestToast.text !== prevToastTextRef.current) {
    prevToastTextRef.current = ingestToast.text
    if (toastPos !== null) setToastPos(null)
  }
  if (!ingestToast && prevToastTextRef.current !== null) {
    prevToastTextRef.current = null
  }

  const onToastMouseDown = useCallback((e: React.MouseEvent) => {
    if (!toastRef.current) return
    const rect = toastRef.current.getBoundingClientRect()
    isDraggingRef.current = true
    dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, elemLeft: rect.left, elemTop: rect.top }
    e.preventDefault()
  }, [])

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!isDraggingRef.current || !toastRef.current) return
      const dx = e.clientX - dragStartRef.current.mouseX
      const dy = e.clientY - dragStartRef.current.mouseY
      const newLeft = dragStartRef.current.elemLeft + dx
      const newTop = dragStartRef.current.elemTop + dy
      // Direct DOM update during drag for smooth performance
      toastRef.current.style.left = `${newLeft}px`
      toastRef.current.style.top = `${newTop}px`
      toastRef.current.style.bottom = 'auto'
      toastRef.current.style.right = 'auto'
    }
    const onUp = (e: MouseEvent) => {
      if (!isDraggingRef.current || !toastRef.current) return
      isDraggingRef.current = false
      const rect = toastRef.current.getBoundingClientRect()
      setToastPos({ left: rect.left, top: rect.top })
    }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp) }
  }, [])

  // ⌘K or Ctrl+K to open the command palette
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        setCmdPaletteOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  /** Start a drag-resize using pointer capture — works on web & Electron desktop.
   *  direction='right' means dragging right grows the panel.
   *  onSnapClose: called when panel is dragged below snapThreshold — auto-collapses it (Obsidian style). */
  const startResize = (
    e: React.PointerEvent,
    currentWidth: number,
    setWidth: (w: number) => void,
    direction: 'right' | 'left',
    min: number,
    max: number,
    onSnapClose?: () => void,
    snapThreshold: number = min,
  ) => {
    e.preventDefault()
    const target = e.currentTarget as HTMLElement
    // Pointer capture: keeps receiving events even when cursor leaves the window (critical for Electron)
    target.setPointerCapture(e.pointerId)
    const startX = e.clientX
    let snapped = false
    const cleanup = () => {
      target.removeEventListener('pointermove', onMove)
      target.removeEventListener('pointerup', onUp)
    }
    const onMove = (ev: PointerEvent) => {
      if (snapped) return
      const dx = ev.clientX - startX
      const delta = direction === 'right' ? dx : -dx
      const newWidth = currentWidth + delta
      if (onSnapClose && newWidth < snapThreshold) {
        snapped = true
        onSnapClose()
        cleanup()
      } else {
        setWidth(Math.max(min, Math.min(max, newWidth)))
      }
    }
    const onUp = cleanup
    target.addEventListener('pointermove', onMove)
    target.addEventListener('pointerup', onUp)
  }

  // Apply saved theme on mount
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  // Expose global so Electron can navigate to settings tab
  useEffect(() => {
    ;(window as any).__wikiNavigateSettings = () => {
      setActiveTab('settings')
    }
    return () => {
      delete (window as any).__wikiNavigateSettings
    }
  }, [setActiveTab])

  // Load settings from Electron IPC (wiki-desktop only) on mount
  useEffect(() => {
    const d = (window as any).wikiDesktop
    if (!d?.loadSettings) return
    d.loadSettings().then((cfg: any) => {
      const { llm, search_api, converter } = cfg ?? {}
      if (!llm) return
      setLlmProvider(llm.provider ?? 'copilot')
      // Map provider-specific fields
      const patch: Record<string, string> = {}
      const p = llm.provider ?? ''
      if (p === 'copilot')    { patch.copilotToken = llm.api_key ?? ''; patch.copilotAccount = llm.account ?? ''; patch.copilotModel = llm.model ?? '' }
      if (p === 'openai')     { patch.openaiKey = llm.api_key ?? ''; patch.openaiBaseUrl = llm.base_url ?? ''; patch.openaiModel = llm.model ?? '' }
      if (p === 'anthropic')  { patch.anthropicKey = llm.api_key ?? ''; patch.anthropicModel = llm.model ?? '' }
      if (p === 'ollama')     { patch.ollamaBaseUrl = llm.base_url ?? ''; patch.ollamaModel = llm.model ?? '' }
      if (p === 'custom')     { patch.customBaseUrl = llm.base_url ?? ''; patch.customKey = llm.api_key ?? ''; patch.customModel = llm.model ?? '' }
      setLlmConfig(patch as any)
      setTemperature(llm.temperature ?? 0)
      setMaxTokens(llm.max_tokens ?? 8192)
      if (search_api) {
        setSearchProvider(search_api.provider ?? 'none')
        setSearchApiKey(search_api.api_key ?? '')
      }
      if (converter) {
        setConverterEnabled(converter.enabled ?? false)
        setConverterTool(converter.tool ?? 'docling')
        setConverterFormats(Array.isArray(converter.formats) ? converter.formats.join(',') : '')
      }
    }).catch(console.error)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const ping = useCallback(async () => {
    try {
      await getHealth()
      setServerOnline(true)
    } catch {
      setServerOnline(false)
    }
  }, [setServerOnline])

  useEffect(() => {
    ping()
    const id = setInterval(ping, 15_000)
    return () => clearInterval(id)
  }, [ping])

  // Global ingest polling — runs independently of navigation
  useEffect(() => {
    if (!activeProject) return
    let cancelled = false
    const poll = async () => {
      if (cancelled) return
      try {
        const s = await api.ingest.status(activeProject.id)
        if (!cancelled) setIngestStatus(s)
      } catch { /* ignore network errors */ }
    }
    poll()
    const id = setInterval(poll, 2000)
    return () => { cancelled = true; clearInterval(id) }
  }, [activeProject?.id, setIngestStatus])

  const renderPage = () => {
    switch (activeTab) {
      case 'search':   return <SearchPage />
      case 'pages':    return <PagesPage />
      case 'graph':    return <GraphPage />
      case 'ingest':   return <IngestPage />
      case 'settings': return <SettingsPage />
      default:         return <PagesPage />
    }
  }

  return (
    <div
      className="flex h-screen w-screen overflow-hidden"
      style={{ background: 'var(--bg-base)', color: 'var(--fg)' }}
    >
      <Sidebar />

      {/* File tree: visible when fileExplorerOpen and not on settings */}
      {activeTab !== 'settings' && fileExplorerOpen && (
        <>
          <FileExplorer width={explorerWidth} />
          {/* Drag handle: right edge of file explorer */}
          <div
            className="flex-shrink-0 hover:bg-[var(--accent)] transition-colors"
            style={{ width: 4, cursor: 'col-resize', background: 'var(--border)', touchAction: 'none' }}
            onPointerDown={(e) => startResize(e, explorerWidth, setExplorerWidth, 'right', 160, 520, toggleFileExplorer, 80)}
          />
        </>
      )}

      {/* Obsidian-style expand strip — shown when file explorer is collapsed */}
      {activeTab !== 'settings' && !fileExplorerOpen && (
        <div
          className="flex-shrink-0 flex items-start border-r"
          style={{ background: 'var(--bg-sidebar)', borderColor: 'var(--border)' }}
        >
          <button
            onClick={toggleFileExplorer}
            title="Open file panel"
            className="p-1.5 mt-1.5 mx-0.5 rounded hover:bg-[var(--bg-hover)] transition-colors"
            style={{ color: 'var(--fg-subtle)' }}
          >
            <PanelLeftOpen size={15} />
          </button>
        </div>
      )}

      <main className="flex-1 min-w-0 overflow-hidden">
        {renderPage()}
      </main>

      {/* Obsidian-style expand strip — shown when chat panel is collapsed */}
      {!chatPanelOpen && (
        <div
          className="flex-shrink-0 flex items-start border-l"
          style={{ background: 'var(--bg-sidebar)', borderColor: 'var(--border)' }}
        >
          <button
            onClick={toggleChatPanel}
            title="Open chat panel"
            className="p-1.5 mt-1.5 mx-0.5 rounded hover:bg-[var(--bg-hover)] transition-colors"
            style={{ color: 'var(--fg-subtle)' }}
          >
            <PanelRightOpen size={15} />
          </button>
        </div>
      )}

      {/* Chat panel — right side */}
      {chatPanelOpen && (
        <>
          {/* Drag handle: left edge of chat panel */}
          <div
            className="flex-shrink-0 hover:bg-[var(--accent)] transition-colors"
            style={{ width: 4, cursor: 'col-resize', background: 'var(--border)', touchAction: 'none' }}
            onPointerDown={(e) => startResize(e, chatWidth, setChatWidth, 'left', 240, 640, toggleChatPanel, 100)}
          />
          <div
            className="flex-shrink-0 flex flex-col overflow-hidden"
            style={{ width: chatWidth, background: 'var(--bg-base)' }}
          >
            <ChatPage />
          </div>
        </>
      )}

      {/* Vault Manager overlay */}
      {showVaultManager && (
        <VaultManager onClose={() => setShowVaultManager(false)} />
      )}

      {/* Command Palette ⌘K */}
      {cmdPaletteOpen && (
        <CommandPalette onClose={() => setCmdPaletteOpen(false)} />
      )}

      {/* ── Global ingest toast ─────────────────────────────────────────── */}
      {ingestToast && (
        <div
          ref={toastRef}
          onMouseDown={onToastMouseDown}
          className="fixed z-50 flex items-center gap-2.5 px-3 py-2 rounded-lg select-none"
          style={{
            ...(toastPos
              ? { left: toastPos.left, top: toastPos.top }
              : { bottom: 20, left: 16 }),
            background: 'rgba(18,18,20,0.92)',
            border: '1px solid rgba(255,255,255,0.08)',
            backdropFilter: 'blur(12px)',
            boxShadow: '0 4px 16px rgba(0,0,0,0.4)',
            maxWidth: 360,
            cursor: isDraggingRef.current ? 'grabbing' : 'grab',
          }}
        >
          {/* Status dot */}
          <span
            className="w-1.5 h-1.5 rounded-full flex-shrink-0"
            style={{
              background:
                ingestToast.status === 'progress' ? '#60a5fa' :
                ingestToast.status === 'done'     ? '#34d399' :
                ingestToast.status === 'warning'  ? '#fbbf24' : '#f87171',
              boxShadow:
                ingestToast.status === 'progress'
                  ? '0 0 6px #60a5fa'
                  : undefined,
              animation: ingestToast.status === 'progress' ? 'pulse 1.5s infinite' : undefined,
            }}
          />
          <span
            className="text-[11px] font-normal leading-snug"
            style={{ color: 'rgba(255,255,255,0.55)', letterSpacing: '0.01em' }}
          >
            {ingestToast.text}
          </span>
          {ingestToast.canForce && (
            <button
              onClick={() => {
                setIngestToast(null)
                window.dispatchEvent(new CustomEvent('wiki:force-reingest'))
              }}
              className="ml-0.5 px-2 py-0.5 rounded text-[10px] flex-shrink-0 transition-colors hover:bg-white/10"
              style={{ color: 'rgba(255,255,255,0.4)', border: '1px solid rgba(255,255,255,0.12)', cursor: 'pointer' }}
            >
              Force
            </button>
          )}
          <button
            onClick={() => setIngestToast(null)}
            className="ml-0.5 p-0.5 rounded transition-colors hover:bg-white/10 flex-shrink-0"
            style={{ color: 'rgba(255,255,255,0.25)', cursor: 'pointer' }}
          >
            ×
          </button>
        </div>
      )}
    </div>
  )
}
