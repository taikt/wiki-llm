import { useRef, useEffect, useState, useCallback } from 'react'
import { Send, Square, Trash2, Bot, User, Settings, MessageSquare, FileText, X, History, Plus, Clock, PanelRightClose } from 'lucide-react'
import { useWikiStore } from '../store/useWikiStore'
import { streamChat, api } from '../api/client'
import MarkdownRenderer from '../components/MarkdownRenderer'
import { cn, formatTime } from '../lib/utils'
import type { ChatSessionMeta } from '../types'

// Keywords that indicate a missing API key / token error
const TOKEN_ERROR_KEYWORDS = [
  'github token', 'api key', 'not found', 'copilot_github_token',
  'settings', 'configure', 'unauthorized', '401',
]

function isTokenError(msg: string): boolean {
  const lower = msg.toLowerCase()
  return TOKEN_ERROR_KEYWORDS.some((k) => lower.includes(k))
}

declare global {
  interface Window {
    wikiDesktop?: { openSettings?: () => void; [key: string]: unknown }
  }
}

export default function ChatPage() {
  const {
    chatMessages, chatStreaming, setChatStreaming,
    addUserMessage, addAssistantMessage, appendDelta, finalizeMessage,
    clearChat, setChatMessages, activeProject, pages, setPages, openedPage,
    chatSessions, activeChatSessionId,
    setChatSessions, setActiveChatSessionId,
    toggleChatPanel,
  } = useWikiStore()

  const [input, setInput] = useState('')
  const [tokenError, setTokenError] = useState(false)
  const [usePageContext, setUsePageContext] = useState(true)
  const [showSessions, setShowSessions] = useState(false)
  const [sessionsLoading, setSessionsLoading] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const abortRef = useRef<(() => void) | null>(null)
  // Track active session id without triggering re-renders in callbacks
  const activeSessionIdRef = useRef<string | null>(activeChatSessionId)
  useEffect(() => { activeSessionIdRef.current = activeChatSessionId }, [activeChatSessionId])

  // Re-enable context whenever user switches to a different .md file
  const prevOpenedPathRef = useRef<string | null | undefined>(undefined)
  useEffect(() => {
    const newPath = openedPage?.path ?? null
    if (prevOpenedPathRef.current !== undefined && newPath !== prevOpenedPathRef.current) {
      setUsePageContext(true)
    }
    prevOpenedPathRef.current = newPath
  }, [openedPage?.path])

  // Active context page
  const contextPage = usePageContext && openedPage?.path.endsWith('.md') ? openedPage : null

  // ── Session helpers ────────────────────────────────────────────────────────

  const refreshSessions = useCallback(async () => {
    if (!activeProject) return
    try {
      const list = await api.sessions.list(activeProject.id)
      setChatSessions(list)
    } catch { /* ignore */ }
  }, [activeProject?.id])

  // Load sessions list when project changes
  useEffect(() => {
    if (!activeProject) return
    refreshSessions()
  }, [activeProject?.id])

  // Auto-save after streaming finishes
  const prevStreamingRef = useRef(false)
  useEffect(() => {
    const wasStreaming = prevStreamingRef.current
    prevStreamingRef.current = chatStreaming
    if (wasStreaming && !chatStreaming && chatMessages.length > 0 && activeProject) {
      ;(async () => {
        try {
          let sid = activeSessionIdRef.current
          if (!sid) {
            const meta = await api.sessions.create(activeProject.id)
            sid = meta.id
            activeSessionIdRef.current = sid
            setActiveChatSessionId(sid)
          }
          await api.sessions.save(activeProject.id, sid, chatMessages)
          refreshSessions()
        } catch (e) {
          console.error('Failed to auto-save session:', e)
        }
      })()
    }
  }, [chatStreaming])

  const loadSession = useCallback(async (session: ChatSessionMeta) => {
    if (!activeProject) return
    try {
      const full = await api.sessions.get(activeProject.id, session.id)
      setChatMessages(full.messages)
      activeSessionIdRef.current = session.id
      setActiveChatSessionId(session.id)
      setShowSessions(false)
    } catch (e) {
      console.error('Failed to load session:', e)
    }
  }, [activeProject?.id])

  const deleteSession = useCallback(async (e: React.MouseEvent, sessionId: string) => {
    e.stopPropagation()
    if (!activeProject) return
    try {
      await api.sessions.delete(activeProject.id, sessionId)
      if (activeSessionIdRef.current === sessionId) {
        activeSessionIdRef.current = null
        setActiveChatSessionId(null)
        clearChat()
      }
      refreshSessions()
    } catch { /* ignore */ }
  }, [activeProject?.id])

  const startNewChat = useCallback(() => {
    clearChat()
    activeSessionIdRef.current = null
    setActiveChatSessionId(null)
    setShowSessions(false)
  }, [])

  const openSessions = async () => {
    setSessionsLoading(true)
    await refreshSessions()
    setSessionsLoading(false)
    setShowSessions(true)
  }

  // ── Pages + scroll ────────────────────────────────────────────────────────
  useEffect(() => {
    if (!activeProject || pages.length > 0) return
    api.wiki.listPages(activeProject.id).then(setPages).catch(() => {})
  }, [activeProject?.id])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatMessages])

  const send = useCallback(() => {
    const text = input.trim()
    if (!text || chatStreaming || !activeProject) return
    setInput('')

    addUserMessage(text)
    const assistantId = addAssistantMessage()
    setChatStreaming(true)

    const history = chatMessages.map((m) => ({ role: m.role, content: m.content }))

    abortRef.current = streamChat({
      projectId: activeProject.id,
      messages: [...history, { role: 'user', content: text }],
      contextPages: contextPage ? [contextPage.path] : [],
      onDelta: (delta) => appendDelta(assistantId, delta),
      onDone: () => { finalizeMessage(assistantId); setChatStreaming(false) },
      onError: (err) => {
        appendDelta(assistantId, `\n\n**Error:** ${err}`)
        finalizeMessage(assistantId)
        setChatStreaming(false)
        if (isTokenError(err)) setTokenError(true)
      },
    })
  }, [input, chatStreaming, activeProject, chatMessages])

  const abort = () => {
    abortRef.current?.()
    setChatStreaming(false)
  }

  const handleClearChat = () => {
    clearChat()
    activeSessionIdRef.current = null
    setActiveChatSessionId(null)
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  const isEmpty = chatMessages.length === 0

  return (
    <div className="flex flex-col h-full relative">
      {/* ── Session history overlay ─────────────────────────────────────── */}
      {showSessions && (
        <div className="absolute inset-0 z-20 flex flex-col" style={{ background: 'var(--bg-base)' }}>
          {/* Session panel header */}
          <div className="flex items-center justify-between px-4 py-2.5 border-b border-[var(--border)] flex-shrink-0" style={{ background: 'var(--bg-panel)' }}>
            <div className="flex items-center gap-2">
              <Clock size={15} style={{ color: 'var(--accent)' }} />
              <span className="text-sm font-semibold" style={{ color: 'var(--fg)' }}>Chat History</span>
            </div>
            <div className="flex items-center gap-1">
              <button
                onClick={startNewChat}
                title="New chat"
                className="flex items-center gap-1 px-2 py-1 text-xs rounded-md transition-colors"
                style={{ background: 'var(--accent)', color: '#fff' }}
              >
                <Plus size={12} /> New Chat
              </button>
              <button
                onClick={() => setShowSessions(false)}
                className="p-1.5 rounded hover:bg-[var(--bg-hover)] ml-1"
                style={{ color: 'var(--fg-subtle)' }}
              >
                <X size={16} />
              </button>
            </div>
          </div>
          {/* Session list */}
          <div className="flex-1 overflow-y-auto py-1">
            {sessionsLoading && (
              <p className="text-center text-xs py-6" style={{ color: 'var(--fg-subtle)' }}>Loading…</p>
            )}
            {!sessionsLoading && chatSessions.length === 0 && (
              <div className="flex flex-col items-center justify-center h-32 gap-2 text-center">
                <MessageSquare size={24} style={{ color: 'var(--fg-subtle)', opacity: 0.4 }} />
                <p className="text-xs" style={{ color: 'var(--fg-subtle)' }}>No chat history yet</p>
              </div>
            )}
            {chatSessions.map((s) => (
              <div
                key={s.id}
                onClick={() => loadSession(s)}
                className="group flex items-start gap-2 px-4 py-2.5 cursor-pointer transition-colors hover:bg-[var(--bg-hover)]"
                style={activeChatSessionId === s.id ? { background: 'color-mix(in srgb, var(--accent) 10%, transparent)' } : {}}
              >
                <Bot size={14} className="flex-shrink-0 mt-0.5" style={{ color: 'var(--fg-subtle)' }} />
                <div className="flex-1 min-w-0">
                  <p className="text-xs font-medium truncate" style={{ color: 'var(--fg)' }}>{s.title}</p>
                  <p className="text-[10px] mt-0.5" style={{ color: 'var(--fg-subtle)' }}>
                    {new Date(s.updated_at * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                    {' · '}{s.message_count} msg{s.message_count !== 1 ? 's' : ''}
                  </p>
                </div>
                <button
                  onClick={(e) => deleteSession(e, s.id)}
                  title="Delete session"
                  className="opacity-0 group-hover:opacity-100 p-1 rounded transition-opacity hover:text-red-500"
                  style={{ color: 'var(--fg-subtle)' }}
                >
                  <X size={12} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-[var(--border)] bg-[var(--bg-panel)]">
        {/* Context badge */}
        <div className="flex-1 min-w-0">
          {contextPage ? (
            <button
              onClick={() => setUsePageContext(false)}
              className="flex items-center gap-1.5 max-w-full rounded-full px-2.5 py-1 text-[11px] transition-colors hover:opacity-80"
              style={{ background: 'color-mix(in srgb, var(--accent) 15%, transparent)', color: 'var(--accent)', border: '1px solid color-mix(in srgb, var(--accent) 30%, transparent)' }}
              title="Click to disable context injection"
            >
              <FileText size={11} style={{ flexShrink: 0 }} />
              <span className="truncate font-medium">
                {contextPage.path.split('/').pop()?.replace(/\.md$/i, '') ?? contextPage.path}
              </span>
              <X size={10} style={{ flexShrink: 0, opacity: 0.7 }} />
            </button>
          ) : openedPage?.path.endsWith('.md') ? (
            <button
              onClick={() => setUsePageContext(true)}
              className="flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] transition-colors"
              style={{ background: 'var(--bg-hover)', color: 'var(--fg-subtle)' }}
              title="Click to enable context injection for the current page"
            >
              <FileText size={11} />
              <span>Add page context</span>
            </button>
          ) : null}
        </div>
        <div className="flex items-center gap-1 flex-shrink-0">
          <button
            onClick={toggleChatPanel}
            title="Collapse chat panel"
            className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1.5 rounded hover:bg-[var(--bg-hover)]"
          >
            <PanelRightClose size={16} />
          </button>
          {window.wikiDesktop?.openSettings && (
            <button
              onClick={() => window.wikiDesktop!.openSettings!()}
              title="Settings"
              className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1.5 rounded hover:bg-[var(--bg-hover)]"
            >
              <Settings size={16} />
            </button>
          )}
          <button
            onClick={openSessions}
            title="Chat history"
            className="relative text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1.5 rounded hover:bg-[var(--bg-hover)]"
          >
            <History size={16} />
            {chatSessions.length > 0 && (
              <span className="absolute top-0.5 right-0.5 w-1.5 h-1.5 rounded-full bg-blue-500" />
            )}
          </button>
          <button
            onClick={handleClearChat}
            title="Clear chat"
            className="text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] p-1.5 rounded hover:bg-[var(--bg-hover)]"
          >
            <Trash2 size={16} />
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {isEmpty && (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-center select-none">
            <div className="w-12 h-12 rounded-full bg-blue-600/10 border border-blue-500/20 flex items-center justify-center">
              <MessageSquare size={22} className="text-blue-500" />
            </div>
            <div>
              <p className="text-base font-semibold" style={{ color: 'var(--fg)' }}>Wiki Chat</p>
              <p className="text-sm mt-1" style={{ color: 'var(--fg-subtle)' }}>
                {activeProject
                  ? `Project: ${activeProject.name}`
                  : 'Select a project to get started'}
              </p>
            </div>
          </div>
        )}

        {chatMessages.map((msg) => (
          <div key={msg.id} className={cn('flex gap-3', msg.role === 'user' ? 'justify-end' : 'justify-start')}>
            {msg.role === 'assistant' && (
              <div className="w-7 h-7 rounded-full bg-blue-600 flex items-center justify-center flex-shrink-0 mt-0.5 text-white">
                <Bot size={14} />
              </div>
            )}
            <div
              className={cn('max-w-[80%] rounded-2xl px-4 py-2.5 text-sm', msg.role === 'user' ? 'bg-blue-600 text-white' : '')}
              style={msg.role === 'assistant' ? { background: 'var(--bg-item)', color: 'var(--fg)', border: '1px solid var(--border)' } : {}}
            >
              {msg.role === 'assistant'
                ? <MarkdownRenderer content={msg.content} convertCitations chipLinks />
                : <p className="whitespace-pre-wrap">{msg.content}</p>
              }
              {msg.streaming && (
                <span className="inline-block w-1.5 h-3.5 bg-blue-400 animate-pulse ml-0.5 align-middle" />
              )}
              <p className="text-xs mt-1 text-right" style={{ color: msg.role === 'user' ? 'rgba(255,255,255,0.6)' : 'var(--fg-subtle)' }}>{formatTime(msg.timestamp)}</p>
            </div>
            {msg.role === 'user' && (
              <div className="w-7 h-7 rounded-full bg-blue-600 flex items-center justify-center flex-shrink-0 mt-0.5 text-white">
                <User size={14} />
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input area - DeepSeek style */}
      <div className="px-4 py-3 border-t border-[var(--border)]" style={{ background: 'var(--bg-base)' }}>
        {tokenError && window.wikiDesktop?.openSettings && (
          <div className="flex items-center gap-2 mb-2 px-3 py-2 rounded-lg text-xs" style={{ background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)', color: '#ef4444' }}>
            <span className="flex-1">⚠ LLM token or API key not configured.</span>
            <button
              onClick={() => { window.wikiDesktop!.openSettings!(); setTokenError(false) }}
              className="flex items-center gap-1 px-2 py-1 bg-red-600 hover:bg-red-500 text-white rounded transition-colors"
            >
              <Settings size={12} /> Open Settings
            </button>
          </div>
        )}
        {!activeProject && (
          <p className="text-xs mb-2" style={{ color: '#f59e0b' }}>⚠ Please select a project before chatting.</p>
        )}
        {/* DeepSeek-style rounded input box */}
        <div className="relative rounded-2xl transition-colors" style={{ background: 'var(--bg-input)', border: '1px solid var(--border)' }}>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ask about your wiki…"
            rows={1}
            className="w-full px-4 py-3 pr-14 text-sm resize-none focus:outline-none bg-transparent"
            style={{ maxHeight: 160, overflowY: 'auto', color: 'var(--fg)', caretColor: 'var(--accent)' }}
            disabled={!activeProject}
          />
          <div className="absolute right-3 bottom-2.5 flex items-center gap-1">
            {chatStreaming ? (
              <button
                onClick={abort}
                className="w-8 h-8 bg-red-600 hover:bg-red-700 rounded-lg flex items-center justify-center transition-colors text-white"
              >
                <Square size={14} />
              </button>
            ) : (
              <button
                onClick={send}
                disabled={!input.trim() || !activeProject}
                className="w-8 h-8 bg-blue-600 hover:bg-blue-500 disabled:opacity-30 rounded-lg flex items-center justify-center transition-colors text-white"
              >
                <Send size={14} />
              </button>
            )}
          </div>
        </div>
        <p className="text-center text-[10px] mt-1.5" style={{ color: 'var(--fg-subtle)' }}>Enter to send · Shift+Enter for new line</p>
      </div>
    </div>
  )
}
