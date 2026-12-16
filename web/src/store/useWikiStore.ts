import { create } from 'zustand'
import type { WikiProject, WikiPage, SearchResult, ChatMessage, NavTab, QueueStatus, ChatSessionMeta } from '../types'

export interface LLMConfig {
  copilotToken: string
  copilotAccount: string
  copilotModel: string
  openaiKey: string
  openaiBaseUrl: string
  openaiModel: string
  anthropicKey: string
  anthropicModel: string
  ollamaBaseUrl: string
  ollamaModel: string
  customBaseUrl: string
  customKey: string
  customModel: string
}

const DEFAULT_LLM_CONFIG: LLMConfig = {
  copilotToken: '', copilotAccount: '', copilotModel: 'gpt-4.1',
  openaiKey: '', openaiBaseUrl: '', openaiModel: 'gpt-4o',
  anthropicKey: '', anthropicModel: 'claude-sonnet-4-5',
  ollamaBaseUrl: 'http://localhost:11434/v1', ollamaModel: 'llama3.2',
  customBaseUrl: '', customKey: '', customModel: '',
}

function loadLLMConfig(): LLMConfig {
  try {
    const raw = localStorage.getItem('wiki-llm-config')
    if (raw) return { ...DEFAULT_LLM_CONFIG, ...JSON.parse(raw) }
  } catch { /* ignore */ }
  return { ...DEFAULT_LLM_CONFIG }
}

function nanoid() {
  return Math.random().toString(36).slice(2, 10)
}

interface WikiStore {
  // ── Server ────────────────────────────────────────────────────────────────
  serverOnline: boolean
  setServerOnline: (v: boolean) => void

  // ── Theme ─────────────────────────────────────────────────────────────────
  theme: 'dark' | 'light'
  toggleTheme: () => void

  // ── Navigation ────────────────────────────────────────────────────────────
  activeTab: NavTab
  setActiveTab: (tab: NavTab) => void

  // ── Vault Manager ─────────────────────────────────────────────────────────
  showVaultManager: boolean
  setShowVaultManager: (v: boolean) => void

  // ── Project ───────────────────────────────────────────────────────────────
  projects: WikiProject[]
  setProjects: (p: WikiProject[]) => void
  activeProject: WikiProject | null
  setActiveProject: (p: WikiProject | null) => void

  // ── Search ────────────────────────────────────────────────────────────────
  searchResults: SearchResult[]
  setSearchResults: (r: SearchResult[]) => void

  // ── Pages ─────────────────────────────────────────────────────────────────
  pages: WikiPage[]
  setPages: (p: WikiPage[]) => void
  openedPage: WikiPage | null
  setOpenedPage: (p: WikiPage | null) => void

  // ── Open tabs (multi-tab) ─────────────────────────────────────────────────
  openTabs: WikiPage[]
  activeTabPath: string | null
  pinnedTabs: string[]
  openPageTab: (page: WikiPage) => void
  updateTab: (page: WikiPage) => void
  closePageTab: (path: string) => void
  closeOtherTabs: (path: string) => void
  closeAllTabs: () => void
  closeTabsToRight: (path: string) => void
  closeTabsToLeft: (path: string) => void
  pinTab: (path: string) => void
  unpinTab: (path: string) => void
  renameTab: (oldPath: string, newPath: string, newTitle: string) => void
  setActiveTabPath: (path: string | null) => void

  // ── Per-tab navigation history (Obsidian-style back/forward) ───────────────
  tabNavHistories: Record<string, WikiPage[]>  // rootTabPath → visited pages
  tabNavIndices: Record<string, number>         // rootTabPath → current index
  navigateWithinTab: (rootTabPath: string, page: WikiPage) => void
  navigateBack: (rootTabPath: string) => void
  navigateForward: (rootTabPath: string) => void

  // ── Settings ──────────────────────────────────────────────────────────────
  llmProvider: string
  setLlmProvider: (v: string) => void
  llmModel: string          // kept for backward compat with ChatPage
  setLlmModel: (v: string) => void
  llmConfig: LLMConfig
  setLlmConfig: (patch: Partial<LLMConfig>) => void

  // ── Converter ─────────────────────────────────────────────────────────────
  converterEnabled: boolean
  converterTool: 'docling' | 'markitdown'
  converterFormats: string
  setConverterEnabled: (v: boolean) => void
  setConverterTool: (v: 'docling' | 'markitdown') => void
  setConverterFormats: (v: string) => void

  // ── Search API ────────────────────────────────────────────────────────────
  searchProvider: 'none' | 'tavily' | 'serpapi'
  searchApiKey: string
  setSearchProvider: (v: 'none' | 'tavily' | 'serpapi') => void
  setSearchApiKey: (v: string) => void

  // ── Embedding (vector RAG) ────────────────────────────────────────────────
  embeddingEnabled: boolean
  embeddingProvider: 'http' | 'local'
  embeddingEndpoint: string
  embeddingApiKey: string
  embeddingModel: string
  embeddingLocalModel: string
  embeddingLocalModelPath: string
  setEmbeddingEnabled: (v: boolean) => void
  setEmbeddingProvider: (v: 'http' | 'local') => void
  setEmbeddingEndpoint: (v: string) => void
  setEmbeddingApiKey: (v: string) => void
  setEmbeddingModel: (v: string) => void
  setEmbeddingLocalModel: (v: string) => void
  setEmbeddingLocalModelPath: (v: string) => void

  // ── LLM Advanced ──────────────────────────────────────────────────────────
  temperature: number
  maxTokens: number
  setTemperature: (v: number) => void
  setMaxTokens: (v: number) => void

  // ── Ingest status (global, persists across navigation) ─────────────────────
  ingestStatus: QueueStatus | null
  setIngestStatus: (s: QueueStatus | null) => void

  // ── Ingest toast (survives tab navigation) ────────────────────────────────
  ingestToast: { text: string; status: 'progress' | 'done' | 'warning' | 'error'; canForce?: boolean } | null
  setIngestToast: (msg: { text: string; status: 'progress' | 'done' | 'warning' | 'error'; canForce?: boolean } | null) => void

  // ── Chat panel ────────────────────────────────────────────────────────────
  chatPanelOpen: boolean
  toggleChatPanel: () => void

  // ── File explorer panel ───────────────────────────────────────────────────
  fileExplorerOpen: boolean
  toggleFileExplorer: () => void

  // ── Chat ──────────────────────────────────────────────────────────────────
  chatMessages: ChatMessage[]
  chatStreaming: boolean
  addUserMessage: (content: string) => string
  addAssistantMessage: () => string
  appendDelta: (id: string, delta: string) => void
  finalizeMessage: (id: string) => void
  setChatStreaming: (v: boolean) => void
  setChatMessages: (messages: ChatMessage[]) => void
  clearChat: () => void

  // ── Chat sessions ─────────────────────────────────────────────────────────
  chatSessions: ChatSessionMeta[]
  activeChatSessionId: string | null
  setChatSessions: (sessions: ChatSessionMeta[]) => void
  setActiveChatSessionId: (id: string | null) => void
}

export const useWikiStore = create<WikiStore>((set, get) => ({
  serverOnline: false,
  setServerOnline: (v) => set({ serverOnline: v }),

  theme: (localStorage.getItem('wiki-theme') as 'dark' | 'light') ?? 'dark',
  toggleTheme: () => set((s) => {
    const next = s.theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('wiki-theme', next)
    document.documentElement.setAttribute('data-theme', next)
    return { theme: next }
  }),

  activeTab: 'chat',
  setActiveTab: (tab) => set({ activeTab: tab }),

  showVaultManager: false,
  setShowVaultManager: (v) => set({ showVaultManager: v }),

  projects: [],
  setProjects: (projects) => set({ projects }),
  activeProject: null,
  setActiveProject: (p) => set({ activeProject: p }),

  searchResults: [],
  setSearchResults: (r) => set({ searchResults: r }),

  pages: [],
  setPages: (p) => set({ pages: p }),
  openedPage: null,
  setOpenedPage: (p) => set({ openedPage: p }),

  openTabs: [],
  activeTabPath: null,
  pinnedTabs: [],
  openPageTab: (page) => set((s) => {
    const exists = s.openTabs.find(t => t.path === page.path)
    if (exists) {
      // Re-activating existing tab — restore last viewed page in its nav history
      const stack = s.tabNavHistories[page.path]
      const idx = s.tabNavIndices[page.path] ?? 0
      const currentPage = stack ? stack[idx] : exists
      return { activeTabPath: page.path, openedPage: currentPage }
    }
    // New tab — init nav history with the opening page
    const newHistories = { ...s.tabNavHistories, [page.path]: [page] }
    const newIndices = { ...s.tabNavIndices, [page.path]: 0 }
    const updated = [...s.openTabs, page]
    return {
      openTabs: updated,
      activeTabPath: page.path,
      openedPage: page,
      tabNavHistories: newHistories,
      tabNavIndices: newIndices,
    }
  }),
  updateTab: (page) => set((s) => {
    const idx = s.openTabs.findIndex(t => t.path === page.path)
    if (idx === -1) return {}
    const updatedTabs = [...s.openTabs]
    updatedTabs[idx] = page
    // Only update openedPage if the saved page IS the one currently displayed
    // (not just the root tab). Prevents resetting in-tab navigation on auto-save flush.
    const isDisplayed = s.activeTabPath === page.path && s.openedPage?.path === page.path
    // Also sync pages list so FileExplorer shows updated title immediately
    const pageIdx = s.pages.findIndex(p => p.path === page.path)
    const updatedPages = pageIdx !== -1
      ? [...s.pages.slice(0, pageIdx), page, ...s.pages.slice(pageIdx + 1)]
      : s.pages
    return { openTabs: updatedTabs, pages: updatedPages, ...(isDisplayed ? { openedPage: page } : {}) }
  }),
  closePageTab: (path) => set((s) => {
    const idx = s.openTabs.findIndex(t => t.path === path)
    if (idx === -1) return {}
    const updated = s.openTabs.filter(t => t.path !== path)
    let newActive = s.activeTabPath
    if (s.activeTabPath === path) {
      const next = updated[Math.max(0, idx - 1)]
      newActive = next?.path ?? null
    }
    const newPage = updated.find(t => t.path === newActive) ?? null
    // Clean up nav history for closed tab
    const { [path]: _h, ...restHistories } = s.tabNavHistories
    const { [path]: _i, ...restIndices } = s.tabNavIndices
    // Restore correct page for newly-active tab
    const restoredPage = newActive
      ? (restHistories[newActive]?.[restIndices[newActive] ?? 0] ?? newPage)
      : null
    return {
      openTabs: updated,
      activeTabPath: newActive,
      openedPage: restoredPage,
      tabNavHistories: restHistories,
      tabNavIndices: restIndices,
    }
  }),
  closeOtherTabs: (path) => set((s) => {
    const kept = s.openTabs.filter(t => t.path === path || s.pinnedTabs.includes(t.path))
    const newActive = kept.find(t => t.path === path)?.path ?? kept[0]?.path ?? null
    return { openTabs: kept, activeTabPath: newActive, openedPage: kept.find(t => t.path === newActive) ?? null }
  }),
  closeAllTabs: () => set({ openTabs: [], activeTabPath: null, openedPage: null }),
  closeTabsToRight: (path) => set((s) => {
    const idx = s.openTabs.findIndex(t => t.path === path)
    const kept = s.openTabs.filter((t, i) => i <= idx || s.pinnedTabs.includes(t.path))
    const newActive = s.activeTabPath && kept.find(t => t.path === s.activeTabPath) ? s.activeTabPath : path
    return { openTabs: kept, activeTabPath: newActive, openedPage: kept.find(t => t.path === newActive) ?? null }
  }),
  closeTabsToLeft: (path) => set((s) => {
    const idx = s.openTabs.findIndex(t => t.path === path)
    const kept = s.openTabs.filter((t, i) => i >= idx || s.pinnedTabs.includes(t.path))
    const newActive = s.activeTabPath && kept.find(t => t.path === s.activeTabPath) ? s.activeTabPath : path
    return { openTabs: kept, activeTabPath: newActive, openedPage: kept.find(t => t.path === newActive) ?? null }
  }),
  pinTab: (path) => set((s) => ({ pinnedTabs: s.pinnedTabs.includes(path) ? s.pinnedTabs : [...s.pinnedTabs, path] })),
  unpinTab: (path) => set((s) => ({ pinnedTabs: s.pinnedTabs.filter(p => p !== path) })),
  renameTab: (oldPath, newPath, newTitle) => set((s) => {
    const openTabs = s.openTabs.map(t => t.path === oldPath ? { ...t, path: newPath, title: newTitle } : t)
    const pages = s.pages.map(p => p.path === oldPath ? { ...p, path: newPath, title: newTitle } : p)
    const activeTabPath = s.activeTabPath === oldPath ? newPath : s.activeTabPath
    const openedPage = s.openedPage?.path === oldPath ? { ...s.openedPage, path: newPath, title: newTitle } : s.openedPage
    const pinnedTabs = s.pinnedTabs.map(p => p === oldPath ? newPath : p)
    return { openTabs, pages, activeTabPath, openedPage, pinnedTabs }
  }),
  setActiveTabPath: (path) => set((s) => {
    if (!path) return { activeTabPath: null, openedPage: null }
    // Restore the page at current nav position for this tab
    const stack = s.tabNavHistories[path]
    const idx = s.tabNavIndices[path] ?? 0
    const page = stack ? stack[idx] : (s.openTabs.find(t => t.path === path) ?? null)
    return { activeTabPath: path, openedPage: page }
  }),

  // ── Per-tab navigation history ─────────────────────────────────────────
  tabNavHistories: {},
  tabNavIndices: {},

  navigateWithinTab: (rootTabPath, page) => set((s) => {
    const stack = s.tabNavHistories[rootTabPath] ?? []
    const idx = s.tabNavIndices[rootTabPath] ?? 0
    // Truncate any forward history, then push new page
    const newStack = [...stack.slice(0, idx + 1), page]
    return {
      tabNavHistories: { ...s.tabNavHistories, [rootTabPath]: newStack },
      tabNavIndices: { ...s.tabNavIndices, [rootTabPath]: newStack.length - 1 },
      openedPage: page,
    }
  }),

  navigateBack: (rootTabPath) => set((s) => {
    const stack = s.tabNavHistories[rootTabPath]
    const idx = s.tabNavIndices[rootTabPath] ?? 0
    if (!stack || idx <= 0) return {}
    const newIdx = idx - 1
    return {
      tabNavIndices: { ...s.tabNavIndices, [rootTabPath]: newIdx },
      openedPage: stack[newIdx],
    }
  }),

  navigateForward: (rootTabPath) => set((s) => {
    const stack = s.tabNavHistories[rootTabPath]
    const idx = s.tabNavIndices[rootTabPath] ?? 0
    if (!stack || idx >= stack.length - 1) return {}
    const newIdx = idx + 1
    return {
      tabNavIndices: { ...s.tabNavIndices, [rootTabPath]: newIdx },
      openedPage: stack[newIdx],
    }
  }),

  llmProvider: localStorage.getItem('wiki-llm-provider') ?? 'copilot',
  setLlmProvider: (v) => { localStorage.setItem('wiki-llm-provider', v); set({ llmProvider: v }) },
  llmModel: localStorage.getItem('wiki-llm-model') ?? '',
  setLlmModel: (v) => { localStorage.setItem('wiki-llm-model', v); set({ llmModel: v }) },
  llmConfig: loadLLMConfig(),
  setLlmConfig: (patch) => set((s) => {
    const next = { ...s.llmConfig, ...patch }
    localStorage.setItem('wiki-llm-config', JSON.stringify(next))
    return { llmConfig: next }
  }),

  converterEnabled: localStorage.getItem('wiki-conv-enabled') === 'true',
  converterTool: (localStorage.getItem('wiki-conv-tool') as 'docling' | 'markitdown') ?? 'docling',
  converterFormats: localStorage.getItem('wiki-conv-formats') ?? 'pdf,docx,pptx,xlsx,xls,html,htm,png,jpg,jpeg,tiff,bmp,webp',
  setConverterEnabled: (v) => { localStorage.setItem('wiki-conv-enabled', String(v)); set({ converterEnabled: v }) },
  setConverterTool: (v) => { localStorage.setItem('wiki-conv-tool', v); set({ converterTool: v }) },
  setConverterFormats: (v) => { localStorage.setItem('wiki-conv-formats', v); set({ converterFormats: v }) },

  searchProvider: (localStorage.getItem('wiki-search-provider') as 'none' | 'tavily' | 'serpapi') ?? 'none',
  searchApiKey: localStorage.getItem('wiki-search-api-key') ?? '',
  setSearchProvider: (v) => { localStorage.setItem('wiki-search-provider', v); set({ searchProvider: v }) },
  setSearchApiKey: (v) => { localStorage.setItem('wiki-search-api-key', v); set({ searchApiKey: v }) },

  embeddingEnabled: localStorage.getItem('wiki-emb-enabled') === 'true',
  embeddingProvider: (localStorage.getItem('wiki-emb-provider') as 'http' | 'local') ?? 'http',
  embeddingEndpoint: localStorage.getItem('wiki-emb-endpoint') ?? 'http://127.0.0.1:1234/v1/embeddings',
  embeddingApiKey: localStorage.getItem('wiki-emb-api-key') ?? '',
  embeddingModel: localStorage.getItem('wiki-emb-model') ?? 'text-embedding-3-small',
  embeddingLocalModel: localStorage.getItem('wiki-emb-local-model') ?? 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
  embeddingLocalModelPath: localStorage.getItem('wiki-emb-local-model-path') ?? '',
  setEmbeddingEnabled: (v) => { localStorage.setItem('wiki-emb-enabled', String(v)); set({ embeddingEnabled: v }) },
  setEmbeddingProvider: (v) => { localStorage.setItem('wiki-emb-provider', v); set({ embeddingProvider: v }) },
  setEmbeddingEndpoint: (v) => { localStorage.setItem('wiki-emb-endpoint', v); set({ embeddingEndpoint: v }) },
  setEmbeddingApiKey: (v) => { localStorage.setItem('wiki-emb-api-key', v); set({ embeddingApiKey: v }) },
  setEmbeddingModel: (v) => { localStorage.setItem('wiki-emb-model', v); set({ embeddingModel: v }) },
  setEmbeddingLocalModel: (v) => { localStorage.setItem('wiki-emb-local-model', v); set({ embeddingLocalModel: v }) },
  setEmbeddingLocalModelPath: (v) => { localStorage.setItem('wiki-emb-local-model-path', v); set({ embeddingLocalModelPath: v }) },

  temperature: parseFloat(localStorage.getItem('wiki-temperature') ?? '0'),
  maxTokens: parseInt(localStorage.getItem('wiki-max-tokens') ?? '8192', 10),
  setTemperature: (v) => { localStorage.setItem('wiki-temperature', String(v)); set({ temperature: v }) },
  setMaxTokens: (v) => { localStorage.setItem('wiki-max-tokens', String(v)); set({ maxTokens: v }) },

  chatMessages: [],
  chatStreaming: false,

  addUserMessage: (content) => {
    const id = nanoid()
    set((s) => ({
      chatMessages: [
        ...s.chatMessages,
        { id, role: 'user', content, timestamp: new Date().toISOString() },
      ],
    }))
    return id
  },

  addAssistantMessage: () => {
    const id = nanoid()
    set((s) => ({
      chatMessages: [
        ...s.chatMessages,
        { id, role: 'assistant', content: '', timestamp: new Date().toISOString(), streaming: true },
      ],
    }))
    return id
  },

  appendDelta: (id, delta) => {
    set((s) => ({
      chatMessages: s.chatMessages.map((m) =>
        m.id === id ? { ...m, content: m.content + delta } : m,
      ),
    }))
  },

  finalizeMessage: (id) => {
    set((s) => ({
      chatMessages: s.chatMessages.map((m) =>
        m.id === id ? { ...m, streaming: false } : m,
      ),
    }))
  },

  setChatStreaming: (v) => set({ chatStreaming: v }),

  setChatMessages: (messages) => set({ chatMessages: messages }),

  clearChat: () => set({ chatMessages: [], chatStreaming: false }),

  chatSessions: [],
  activeChatSessionId: null,
  setChatSessions: (sessions) => set({ chatSessions: sessions }),
  setActiveChatSessionId: (id) => set({ activeChatSessionId: id }),

  ingestStatus: null,
  setIngestStatus: (s) => set({ ingestStatus: s }),

  ingestToast: null,
  setIngestToast: (msg) => set({ ingestToast: msg }),

  chatPanelOpen: false,
  toggleChatPanel: () => set((s) => ({ chatPanelOpen: !s.chatPanelOpen })),

  fileExplorerOpen: true,
  toggleFileExplorer: () => set((s) => ({ fileExplorerOpen: !s.fileExplorerOpen })),

}))
