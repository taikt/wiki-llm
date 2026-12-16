// ── Domain types ───────────────────────────────────────────────────────────────

export interface WikiProject {
  id: string
  name: string
  path: string
  description: string
}

export interface WikiPage {
  path: string
  title: string
  content: string
}

export interface SearchResult {
  path: string
  title: string
  snippet: string
  score: number
  title_match: boolean
}

export interface GraphNode {
  id: string
  label: string
  type: string
  path: string
  link_count: number
  community: number
}

export interface GraphEdge {
  source: string
  target: string
  weight: number
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface ReviewItem {
  id: string
  project_id: string
  type: string
  title: string
  description: string
  affected_pages: string[]
  resolved: boolean
  created_at: number
}

export interface LintResult {
  type: string
  severity: string
  page: string
  detail: string
}

export interface QueueTask {
  id: string
  status: string
  source_path: string
  error?: string
}

export interface QueueStatus {
  project_id: string
  pending: number
  processing: boolean
  done: number
  failed: number
  completed?: number
  tasks?: QueueTask[]
}

// ── Chat / SSE types ──────────────────────────────────────────────────────────

export type ChatRole = 'user' | 'assistant' | 'system'

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string
  timestamp: string
  streaming?: boolean
}

export type ChatSSEEvent =
  | { type: 'text';  delta: string }
  | { type: 'usage'; usage: Record<string, number> }
  | { type: 'stop';  reason: string }
  | { type: 'error'; message: string }

// ── Chat sessions ───────────────────────────────────────────────────────────────

export interface ChatSessionMeta {
  id: string
  title: string
  created_at: number   // Unix timestamp (float)
  updated_at: number
  message_count: number
}

export interface ChatSessionFull extends ChatSessionMeta {
  messages: ChatMessage[]
}

// ── App navigation ─────────────────────────────────────────────────────────────

export type NavTab = 'chat' | 'search' | 'pages' | 'graph' | 'ingest' | 'review' | 'settings'
