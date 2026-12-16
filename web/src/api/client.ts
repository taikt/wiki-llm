/**
 * Wiki API client — proxied to http://localhost:8765 via Vite dev server.
 */
import type {
  WikiProject, WikiPage, SearchResult,
  GraphData, ReviewItem, LintResult, QueueStatus,
  ChatMessage, ChatSessionMeta, ChatSessionFull,
} from '../types'

const BASE = '/api'

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`)
  return res.json()
}

async function post<T>(path: string, body: object): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`)
  return res.json()
}

async function put<T>(path: string, body: object): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`)
  return res.json()
}

async function del(path: string): Promise<void> {
  const res = await fetch(`${BASE}${path}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
}

// ── Health ────────────────────────────────────────────────────────────────────

export async function getHealth(): Promise<{ status: string }> {
  const res = await fetch('/health')
  if (!res.ok) throw new Error('Server offline')
  return res.json()
}

// ── Projects ──────────────────────────────────────────────────────────────────

export const api = {
  projects: {
    list: () => get<WikiProject[]>('/projects'),
    create: (name: string, path: string, description = '', create_if_missing = false) =>
      post<WikiProject>('/projects', { name, path, description, create_if_missing }),
    get: (id: string) => get<WikiProject>(`/projects/${id}`),
    delete: (id: string, deleteMetadata = false) =>
      del(`/projects/${id}${deleteMetadata ? '?delete_metadata=true' : ''}`),
    getConfig: (id: string) => get<any>(`/projects/${id}/config`),
    saveConfig: (id: string, cfg: { llm?: object; search_api?: object; converter?: object; embedding?: object }) =>
      put<{ ok: boolean }>(`/projects/${id}/config`, cfg),
  },

  // ── Search ────────────────────────────────────────────────────────────────

  search: {
    query: (projectId: string, q: string, topK = 10) =>
      get<SearchResult[]>(`/search/${projectId}?q=${encodeURIComponent(q)}&top_k=${topK}`),
  },

  // ── Wiki pages ────────────────────────────────────────────────────────────

  wiki: {
    listPages: (projectId: string) =>
      get<WikiPage[]>(`/wiki/${projectId}/pages`),
    getPage: (projectId: string, pagePath: string) =>
      get<WikiPage>(`/wiki/${projectId}/pages/${pagePath}`),
    createPage: (projectId: string, pagePath: string, content = '') =>
      put<WikiPage>(`/wiki/${projectId}/pages/${pagePath}`, { content }),
    updatePage: (projectId: string, pagePath: string, content: string) =>
      put<WikiPage>(`/wiki/${projectId}/pages/${pagePath}`, { content }),
    deletePage: (projectId: string, pagePath: string) =>
      del(`/wiki/${projectId}/pages/${pagePath}`),
    renamePage: (projectId: string, oldPath: string, newPath: string) =>
      post<WikiPage>(`/wiki/${projectId}/pages/${oldPath}/rename`, { new_path: newPath }),
    revealInFinder: (projectId: string, pagePath: string) =>
      post<void>(`/wiki/${projectId}/pages/${pagePath}/reveal`, {}),
    createFolder: (projectId: string, folderPath: string) =>
      post<{ created: boolean; folder_path: string }>(`/wiki/${projectId}/folders`, { folder_path: folderPath }),
    deleteFolder: (projectId: string, folderPath: string) =>
      del(`/wiki/${projectId}/folders/${folderPath}`),
  },

  // ── Graph ─────────────────────────────────────────────────────────────────

  graph: {
    get: (projectId: string) => get<GraphData>(`/graph/${projectId}`),
  },

  // ── Ingest ────────────────────────────────────────────────────────────────

  ingest: {
    enqueue: (projectId: string, opts: { source_path: string; folder_context?: string; force?: boolean }) =>
      post<{ queued: boolean; task_id: string }>('/ingest', {
        project_id: projectId,
        source_path: opts.source_path,
        folder_context: opts.folder_context ?? '',
        force: opts.force ?? false,
      }),
    status: (projectId: string) =>
      get<QueueStatus>(`/ingest/status/${projectId}`),
    taskStatus: (taskId: string) =>
      get<{ task_id: string; status: 'pending' | 'processing' | 'done' | 'skipped' | 'failed'; source_path: string; error: string | null }>(`/ingest/task/${taskId}`),
    browse: (type: 'file' | 'folder') =>
      get<{ path: string | null; cancelled: boolean }>(`/ingest/browse?type=${type}`),
  },

  // ── Review ────────────────────────────────────────────────────────────────

  review: {
    list: (projectId: string, unresolvedOnly = false) =>
      get<ReviewItem[]>(`/review/${projectId}?unresolved_only=${unresolvedOnly}`),
    resolve: (projectId: string, itemId: string) =>
      fetch(`${BASE}/review/${projectId}/${itemId}/resolve`, { method: 'PATCH' }).then(r => r.json()),
  },

  // ── Lint ──────────────────────────────────────────────────────────────────

  lint: {
    structural: (projectId: string) =>
      get<LintResult[]>(`/lint/${projectId}/structural`),
  },

  // ── System ────────────────────────────────────────────────────────────────

  system: {
    /**
     * Detect Copilot GitHub OAuth token from the server machine's filesystem.
     * Returns the token string or throws if not found.
     */
    detectCopilotToken: () => get<{ token: string }>('/system/copilot/detect'),

    /**
     * Start GitHub Device Code OAuth flow.
     * Returns user_code + verification_uri to show to the user.
     */
    startCopilotDeviceCode: () =>
      post<{ device_code: string; user_code: string; verification_uri: string; expires_in: number; interval: number }>(
        '/system/copilot/device-code/start', {}
      ),

    /**
     * Poll GitHub ONCE for the access token after user authorizes.
     * Returns {token} when authorized, {pending: true} while waiting.
     */
    pollCopilotDeviceCode: (deviceCode: string) =>
      post<{ token?: string; pending?: boolean; slow_down?: boolean }>(
        '/system/copilot/device-code/poll', { device_code: deviceCode }
      ),

    /**
     * Long-poll: server loops internally until GitHub returns the token.
     * Mirrors desktop behavior. Frontend just awaits this one call (~up to 15 min).
     */
    awaitCopilotDeviceCode: (deviceCode: string) =>
      post<{ token: string }>(
        '/system/copilot/device-code/await', { device_code: deviceCode }
      ),

    /**
     * Stream pip install output for an allowed converter package.
     * Calls onLine for each output line, calls onDone(exitCode) when finished.
     * Returns an abort function.
     */
    installConverter(tool: string, onLine: (line: string) => void, onDone: (ok: boolean) => void): () => void {
      const abort = new AbortController()
      ;(async () => {
        try {
          const res = await fetch(`/api/system/install?tool=${encodeURIComponent(tool)}`, {
            signal: abort.signal,
          })
          if (!res.ok) {
            onLine(`Error: ${res.status} ${await res.text()}`)
            onDone(false)
            return
          }
          const reader = res.body!.getReader()
          const decoder = new TextDecoder()
          let buf = ''
          while (true) {
            const { done, value } = await reader.read()
            if (done) break
            buf += decoder.decode(value, { stream: true })
            const parts = buf.split('\n\n')
            buf = parts.pop() ?? ''
            for (const part of parts) {
              const line = part.startsWith('data: ') ? part.slice(6) : part
              if (line.startsWith('[exit:')) {
                const code = parseInt(line.match(/\d+/)?.[0] ?? '1', 10)
                onDone(code === 0)
                return
              }
              if (line) onLine(line)
            }
          }
          onDone(true)
        } catch (e: any) {
          if (e?.name !== 'AbortError') { onLine(`Error: ${e.message}`); onDone(false) }
        }
      })()
      return () => abort.abort()
    },
  },

  // ── Sessions ──────────────────────────────────────────────────────────────

  sessions: {
    list: (projectId: string) =>
      get<ChatSessionMeta[]>(`/sessions/${projectId}`),
    create: (projectId: string) =>
      post<ChatSessionMeta>(`/sessions/${projectId}`, {}),
    get: (projectId: string, sessionId: string) =>
      get<ChatSessionFull>(`/sessions/${projectId}/${sessionId}`),
    save: (projectId: string, sessionId: string, messages: ChatMessage[], title?: string) =>
      put<ChatSessionMeta>(`/sessions/${projectId}/${sessionId}`, { messages, ...(title ? { title } : {}) }),
    delete: (projectId: string, sessionId: string) =>
      del(`/sessions/${projectId}/${sessionId}`),
  },
}

// ── SSE chat stream ───────────────────────────────────────────────────────────

export interface StreamChatOptions {
  projectId: string
  messages: Array<{ role: string; content: string }>
  provider?: string
  model?: string
  contextPages?: string[]
  onDelta: (delta: string) => void
  onDone: () => void
  onError: (msg: string) => void
}

export function streamChat(opts: StreamChatOptions): () => void {
  const {
    projectId, messages, provider = '', model = '',
    contextPages = [], onDelta, onDone, onError,
  } = opts

  let aborted = false
  const abort = new AbortController()

  fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: projectId,
      messages,
      provider,
      model,
      context_page_paths: contextPages,
    }),
    signal: abort.signal,
  })
    .then(async (res) => {
      if (!res.ok) {
        onError(`HTTP ${res.status}: ${await res.text()}`)
        return
      }
      const reader = res.body!.getReader()
      const decoder = new TextDecoder()
      let buf = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done || aborted) break
        buf += decoder.decode(value, { stream: true })
        const lines = buf.split('\n')
        buf = lines.pop() ?? ''

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const raw = line.slice(6).trim()
          if (raw === '[DONE]') { onDone(); return }
          try {
            const evt = JSON.parse(raw)
            if (evt.type === 'text') onDelta(evt.delta ?? '')
            else if (evt.type === 'stop') { onDone(); return }
            else if (evt.type === 'error') onError(evt.message ?? 'Unknown error')
            // Server returns {"error": "..."} (no type field)
            else if (evt.error) onError(evt.error)
          } catch { /* skip malformed */ }
        }
      }
    })
    .catch((err) => {
      if (!aborted) onError(String(err))
    })

  return () => {
    aborted = true
    abort.abort()
  }
}
