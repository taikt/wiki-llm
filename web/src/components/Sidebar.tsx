import { useState, useEffect, useRef } from 'react'
import {
  MessageSquare, Search, FileText, GitFork,
  Upload, Wifi, WifiOff, Sun, Moon, Settings,
  ChevronUp, Check,
} from 'lucide-react'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import { cn } from '../lib/utils'
import type { NavTab } from '../types'

const TABS: { id: NavTab; icon: React.ReactNode; label: string }[] = [
  { id: 'pages',  icon: <FileText size={18} />,      label: 'Files' },
  { id: 'search', icon: <Search size={18} />,        label: 'Search' },
  { id: 'graph',  icon: <GitFork size={18} />,       label: 'Graph' },
  { id: 'ingest', icon: <Upload size={18} />,        label: 'Ingest' },
]

export default function Sidebar() {
  const {
    activeTab, setActiveTab,
    serverOnline, theme, toggleTheme,
    activeProject, setActiveProject,
    projects, setProjects,
    setShowVaultManager,
    chatPanelOpen, toggleChatPanel,
    fileExplorerOpen, toggleFileExplorer,
  } = useWikiStore()

  const [vaultOpen, setVaultOpen] = useState(false)
  const vaultRef = useRef<HTMLDivElement>(null)

  // Load projects on mount (initial bootstrap)
  useEffect(() => {
    api.projects.list().then((ps) => {
      setProjects(ps)
      if (!activeProject && ps.length > 0) setActiveProject(ps[0])
    }).catch(console.error)
  }, [])

  // Close dropdown on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (vaultRef.current && !vaultRef.current.contains(e.target as Node)) {
        setVaultOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  return (
    <aside
      className="flex flex-col w-14 items-center py-2 gap-0.5"
      style={{
        background: 'var(--bg-sidebar)',
        borderRight: '1px solid var(--border)',
        boxShadow: '1px 0 0 var(--border)',
      }}
    >
      {/* Ribbon divider */}
      <div className="w-8 border-t" style={{ borderColor: 'var(--border)' }} />
      <div className="h-1" />

      {/* Nav tabs */}
      {TABS.map((tab) => {
        const isActive = activeTab === tab.id
        return (
          <button
            key={tab.id}
            title={tab.label}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              'w-10 h-10 flex items-center justify-center rounded-lg transition-all duration-150',
              isActive
                ? 'text-[var(--accent)]'
                : 'text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] hover:bg-[var(--bg-hover)]',
            )}
            style={
              isActive
                ? {
                    background: 'color-mix(in srgb, var(--accent) 15%, transparent)',
                    boxShadow: 'inset 2px 0 0 var(--accent)',
                  }
                : {}
            }
          >
            {tab.icon}
          </button>
        )
      })}

      <div className="flex-1" />

      {/* Settings */}
      <button
        onClick={() => setActiveTab('settings')}
        title="Settings"
        className={cn(
          'w-10 h-10 flex items-center justify-center rounded-lg transition-all duration-150',
          activeTab === 'settings'
            ? 'text-[var(--accent)]'
            : 'text-[var(--fg-subtle)] hover:text-[var(--fg-muted)] hover:bg-[var(--bg-hover)]',
        )}
        style={
          activeTab === 'settings'
            ? {
                background: 'color-mix(in srgb, var(--accent) 15%, transparent)',
                boxShadow: 'inset 2px 0 0 var(--accent)',
              }
            : {}
        }
      >
        <Settings size={16} />
      </button>

      {/* Theme toggle */}
      <button
        onClick={toggleTheme}
        title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
        className="w-10 h-10 flex items-center justify-center rounded-lg transition-colors text-[var(--fg-subtle)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg-muted)]"
      >
        {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
      </button>

      {/* Server status dot */}
      <div
        title={serverOnline ? 'Server online' : 'Server offline'}
        className="mb-1 flex items-center justify-center w-10 h-8"
      >
        <div
          className="w-2 h-2 rounded-full"
          style={{ background: serverOnline ? '#4ade80' : '#f87171' }}
        />
        {serverOnline
          ? <Wifi size={13} className="ml-1" style={{ color: '#4ade80' }} />
          : <WifiOff size={13} className="ml-1 text-red-400" />}
      </div>

      {/* ── Obsidian-style vault switcher ── */}
      <div ref={vaultRef} className="relative w-full flex flex-col items-center pb-1">
        <button
          onClick={() => setVaultOpen((v) => !v)}
          title={activeProject?.name ?? 'Select vault'}
          className="w-full flex flex-col items-center gap-0.5 py-1 transition-colors hover:bg-[var(--bg-hover)] rounded"
        >
          <span
            className="text-[10px] truncate leading-tight"
            style={{ color: 'var(--fg-subtle)', maxWidth: 44 }}
          >
            {activeProject?.name ?? '—'}
          </span>
          <ChevronUp size={8} style={{ color: 'var(--fg-subtle)', opacity: 0.5 }} />
        </button>

        {/* Dropdown popup */}
        {vaultOpen && (
          <div
            className="absolute bottom-full mb-1 left-0 z-50 rounded-md border shadow-2xl overflow-hidden"
            style={{
              background: 'var(--bg-panel)',
              borderColor: 'var(--border)',
              minWidth: 180,
            }}
          >
            {projects.map((p) => (
              <button
                key={p.id}
                onClick={() => { setActiveProject(p); setVaultOpen(false) }}
                className="w-full text-left px-3 py-2 text-sm flex items-center justify-between transition-colors hover:bg-[var(--bg-hover)]"
                style={{ color: 'var(--fg)' }}
              >
                <span className="truncate">{p.name}</span>
                {activeProject?.id === p.id && (
                  <Check size={12} style={{ color: 'var(--accent)', flexShrink: 0, marginLeft: 6 }} />
                )}
              </button>
            ))}

            <div className="border-t" style={{ borderColor: 'var(--border)' }} />

            <button
              onClick={() => { setVaultOpen(false); setShowVaultManager(true) }}
              className="w-full text-left px-3 py-2 text-sm transition-colors hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--fg-subtle)' }}
            >
              Manage vaults…
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}
