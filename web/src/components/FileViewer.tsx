import { useEffect, useState } from 'react'
import { FileCode, FileImage, FileSpreadsheet, File, Loader2, AlertCircle, ExternalLink, Download } from 'lucide-react'
import { api } from '../api/client'
import type { WikiPage } from '../types'

interface Props {
  page: WikiPage
  projectId: string
}

const TEXT_EXTS = new Set([
  'txt', 'log', 'csv', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'env',
  'py', 'js', 'ts', 'tsx', 'jsx', 'go', 'rs', 'cpp', 'c', 'h', 'hpp',
  'java', 'kt', 'swift', 'sh', 'bash', 'zsh',
  'xml', 'html', 'htm', 'css', 'scss', 'sass', 'sql',
  'rst', 'tex', 'r', 'lua', 'rb', 'php', 'pl', 'vim',
])
const IMAGE_EXTS = new Set(['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico', 'bmp'])
const PDF_EXT = 'pdf'

function getExt(path: string) {
  return path.split('.').pop()?.toLowerCase() ?? ''
}

export default function FileViewer({ page, projectId }: Props) {
  const ext = getExt(page.path)
  const rawUrl = `/api/wiki/${projectId}/files/${encodeURIComponent(page.path).replace(/%2F/g, '/')}`
  const filename = page.path.split('/').pop() ?? page.path

  const isText = TEXT_EXTS.has(ext)
  const isImage = IMAGE_EXTS.has(ext)
  const isPdf = ext === PDF_EXT

  const [textContent, setTextContent] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!isText) return
    setLoading(true)
    setError(null)
    setTextContent(null)
    api.wiki.getPage(projectId, page.path)
      .then(p => setTextContent(p.content))
      .catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }, [page.path, projectId])

  // ── Text viewer ─────────────────────────────────────────────────────────────
  if (isText) {
    if (loading) {
      return (
        <div className="flex items-center justify-center h-full gap-2" style={{ color: 'var(--fg-subtle)' }}>
          <Loader2 size={18} className="animate-spin" />
          <span className="text-sm">Loading…</span>
        </div>
      )
    }
    if (error) {
      return (
        <div className="flex items-center justify-center h-full gap-2" style={{ color: '#ef4444' }}>
          <AlertCircle size={18} />
          <span className="text-sm">{error}</span>
        </div>
      )
    }
    return (
      <div className="flex flex-col h-full overflow-hidden">
        <div
          className="flex items-center gap-2 px-4 py-2 border-b flex-shrink-0"
          style={{ borderColor: 'var(--border)', background: 'var(--bg-panel)' }}
        >
          <FileCode size={13} style={{ color: 'var(--fg-subtle)' }} />
          <span className="text-xs truncate flex-1" style={{ color: 'var(--fg-subtle)' }}>{page.path}</span>
          <span
            className="text-[10px] px-1.5 py-0.5 rounded font-mono"
            style={{ background: 'var(--bg-hover)', color: 'var(--fg-muted)' }}
          >.{ext}</span>
          <a href={rawUrl} download={filename} className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors" style={{ color: 'var(--fg-subtle)' }} title="Download">
            <Download size={12} />
          </a>
        </div>
        <pre
          className="flex-1 overflow-auto p-6 text-sm font-mono"
          style={{
            background: 'var(--bg-base)',
            color: 'var(--fg)',
            lineHeight: 1.65,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            margin: 0,
          }}
        >{textContent ?? ''}</pre>
      </div>
    )
  }

  // ── Image viewer ─────────────────────────────────────────────────────────────
  if (isImage) {
    return (
      <div className="flex flex-col h-full overflow-hidden">
        <div
          className="flex items-center gap-2 px-4 py-2 border-b flex-shrink-0"
          style={{ borderColor: 'var(--border)', background: 'var(--bg-panel)' }}
        >
          <FileImage size={13} style={{ color: 'var(--fg-subtle)' }} />
          <span className="text-xs truncate flex-1" style={{ color: 'var(--fg-subtle)' }}>{page.path}</span>
          <a href={rawUrl} target="_blank" rel="noopener noreferrer" className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors" style={{ color: 'var(--fg-subtle)' }} title="Open in new tab">
            <ExternalLink size={12} />
          </a>
          <a href={rawUrl} download={filename} className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors" style={{ color: 'var(--fg-subtle)' }} title="Download">
            <Download size={12} />
          </a>
        </div>
        <div
          className="flex-1 overflow-auto flex items-center justify-center p-8"
          style={{ background: 'var(--bg-base)' }}
        >
          <img
            src={rawUrl}
            alt={filename}
            style={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain', borderRadius: 6 }}
          />
        </div>
      </div>
    )
  }

  // ── PDF viewer ───────────────────────────────────────────────────────────────
  if (isPdf) {
    return (
      <div className="flex flex-col h-full overflow-hidden">
        <div
          className="flex items-center gap-2 px-4 py-2 border-b flex-shrink-0"
          style={{ borderColor: 'var(--border)', background: 'var(--bg-panel)' }}
        >
          <FileSpreadsheet size={13} style={{ color: 'var(--fg-subtle)' }} />
          <span className="text-xs truncate flex-1" style={{ color: 'var(--fg-subtle)' }}>{page.path}</span>
          <a href={rawUrl} target="_blank" rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded hover:bg-[var(--bg-hover)] transition-colors"
            style={{ color: 'var(--accent)' }}
          >
            <ExternalLink size={11} /> Open in new tab
          </a>
          <a href={rawUrl} download={filename} className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors" style={{ color: 'var(--fg-subtle)' }} title="Download">
            <Download size={12} />
          </a>
        </div>
        <embed
          src={rawUrl}
          type="application/pdf"
          className="flex-1 w-full"
          style={{ border: 'none' }}
        />
      </div>
    )
  }

  // ── Fallback ─────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col items-center justify-center h-full gap-4" style={{ color: 'var(--fg-subtle)' }}>
      <File size={52} strokeWidth={1} style={{ opacity: 0.25 }} />
      <div className="text-center gap-1 flex flex-col">
        <p className="text-sm font-medium" style={{ color: 'var(--fg)' }}>{filename}</p>
        <p className="text-xs">Preview not supported for <code>.{ext}</code> files</p>
      </div>
      <a
        href={rawUrl}
        download={filename}
        className="flex items-center gap-1.5 px-4 py-2 rounded text-xs font-medium transition-opacity hover:opacity-80"
        style={{ background: 'var(--accent)', color: '#fff' }}
      >
        <Download size={13} /> Download
      </a>
    </div>
  )
}
