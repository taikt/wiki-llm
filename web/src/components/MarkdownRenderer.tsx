import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useWikiStore } from '../store/useWikiStore'
import { api } from '../api/client'
import type { WikiPage } from '../types'

interface Props {
  content: string
  /** If provided, clicking a link calls this callback instead of opening a new page tab */
  onNavigate?: (page: WikiPage) => void
  /** If true, convert [PageName] single-bracket citations into [[PageName]] links */
  convertCitations?: boolean
  /** If true, render internal wiki links as small chips (used in chat bubbles) */
  chipLinks?: boolean
}

// ─── Frontmatter ─────────────────────────────────────────────────────────────

interface FrontmatterMeta {
  title?: string
  tags?: string[]
  created?: string
  [key: string]: string | string[] | undefined
}

function parseFrontmatter(content: string): { meta: FrontmatterMeta; body: string } {
  if (!content.startsWith('---')) return { meta: {}, body: content }
  const end = content.indexOf('\n---', 3)
  if (end === -1) return { meta: {}, body: content }
  const yaml = content.slice(3, end).trim()
  const body = content.slice(end + 4).replace(/^\n/, '')
  const meta: FrontmatterMeta = {}
  for (const line of yaml.split('\n')) {
    const colonIdx = line.indexOf(':')
    if (colonIdx === -1) continue
    const key = line.slice(0, colonIdx).trim()
    const raw = line.slice(colonIdx + 1).trim()
    if (!key) continue
    if (raw.startsWith('[') && raw.endsWith(']')) {
      meta[key] = raw.slice(1, -1).split(',').map(s => s.trim().replace(/^['"]|['"]$/g, '')).filter(Boolean)
    } else {
      meta[key] = raw.replace(/^['"]|['"]$/g, '')
    }
  }
  return { meta, body }
}

// ─── Heading ID slug ─────────────────────────────────────────────────────────

export function slugHeading(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\w\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}

function childrenToText(children: React.ReactNode): string {
  if (typeof children === 'string') return children
  if (Array.isArray(children)) return (children as React.ReactNode[]).map(childrenToText).join('')
  if (children !== null && typeof children === 'object' && 'props' in (children as object)) {
    return childrenToText((children as { props: { children: React.ReactNode } }).props.children)
  }
  return String(children ?? '')
}

// ─── Metadata bar component ───────────────────────────────────────────────────

function MetadataBar({ meta }: { meta: FrontmatterMeta }) {
  const tags = Array.isArray(meta.tags) ? meta.tags : meta.tags ? [meta.tags as string] : []
  if (tags.length === 0 && !meta.created) return null
  return (
    <div
      className="flex flex-wrap items-center gap-2 mb-5 pb-4 text-[12px]"
      style={{ borderBottom: '1px solid var(--border)', color: 'var(--fg-subtle)' }}
    >
      {tags.map(tag => (
        <span
          key={tag}
          className="px-2 py-0.5 rounded-full font-medium"
          style={{ background: 'color-mix(in srgb, var(--accent) 12%, transparent)', color: 'var(--accent)' }}
        >
          #{tag}
        </span>
      ))}
      {meta.created && (
        <span className="ml-auto opacity-70">Created: {String(meta.created)}</span>
      )}
    </div>
  )
}

/**
 * Convert Obsidian-style wikilinks to standard Markdown links before rendering.
 *   [[PageName]]              →  [PageName](PageName)
 *   [[PageName|Display Text]] →  [Display Text](PageName)
 *
 * Also strips leading whitespace from lines that consist entirely of wikilinks
 * so Markdown does not treat them as indented code blocks.
 */
function preprocessWikiLinks(raw: string): string {
  const wikiLinkRe = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g
  const lineOnlyWikiLinks = /^\s+(\[\[[^\]]+\]\]\s*)+$/

  return raw
    .split('\n')
    .map((line) => {
      // Strip leading whitespace for lines that only contain wikilinks
      // (otherwise 4-space indent = Markdown code block)
      const processedLine = lineOnlyWikiLinks.test(line) ? line.trimStart() : line
      return processedLine.replace(wikiLinkRe, (_match, target, display) => {
        const href = target.trim()
        const label = (display?.trim() || href).replace(/[[\]]/g, '')
        // Add a leading space so adjacent chips don't fuse: )( → ) (
        return ` [${label}](${href})`
      })
    })
    .join('\n')
}

/**
 * Resolve a wikilink target (e.g. "Machine Learning") to a WikiPage.
 * Priority: exact title match → slug match → path stem match → API fallback.
 */
export function resolveWikiPage(target: string, pages: WikiPage[]): WikiPage | undefined {
  const normalised = target.trim().toLowerCase()
  const slug = normalised.replace(/\s+/g, '-')

  return (
    pages.find((p) => p.title.toLowerCase() === normalised) ??
    pages.find((p) => {
      const stem = p.path.split('/').pop()?.replace(/\.md$/, '').toLowerCase() ?? ''
      return stem === slug || stem === normalised
    }) ??
    pages.find((p) => p.path.toLowerCase().includes(slug))
  )
}

export default function MarkdownRenderer({ content, onNavigate, convertCitations, chipLinks }: Props) {
  const { activeProject, pages, openPageTab, setActiveTab, setIngestToast } = useWikiStore()
  const { meta, body } = parseFrontmatter(content)

  // Convert standalone [PageName] citations (not part of [[...]] / links / images) → [[PageName]]
  // Lookahead only excludes `(` (already a markdown link [text](url)), does NOT exclude `[`
  // so adjacent citations [A][B][C] are all converted
  const processedBody = convertCitations
    ? body.replace(/(?<![\[!])\[([^\]\[]+)\](?!\()/g, (_m, name) => `[[${name}]]`)
    : body

  const handleLinkClick = async (href: string | undefined, e: React.MouseEvent) => {
    if (!href) return

    // External URLs: open in browser (Electron or new tab)
    if (href.startsWith('http://') || href.startsWith('https://')) {
      e.preventDefault()
      if (typeof window !== 'undefined' && (window as any).wikiDesktop?.openExternal) {
        (window as any).wikiDesktop.openExternal(href)
      } else {
        window.open(href, '_blank', 'noopener,noreferrer')
      }
      return
    }

    // Internal wiki link
    if (!activeProject) return
    e.preventDefault()
    try {
      // 1. Resolve from loaded pages (for path/name matching)
      const localPage = resolveWikiPage(href, pages)

      // 2. Always fetch full content from API (pages list may not include content)
      //    Use localPage.path for a precise match, otherwise derive from href.
      // Build candidate list including slug-normalised forms (for [[Display Name]] style links)
      const base = (localPage?.path ?? href.replace(/^\//, '')).replace(/\.md$/, '')
      const slug = href.trim().toLowerCase().replace(/\s+/g, '-')
      const candidateSet = [
        localPage?.path,
        `${base}.md`,
        base,
        `${slug}.md`,
        slug,
      ].filter((c, i, arr): c is string => !!c && arr.indexOf(c) === i)

      for (const candidate of candidateSet) {
        try {
          const page = await api.wiki.getPage(activeProject.id, candidate)
          if (onNavigate) { onNavigate(page); return }
          openPageTab(page); setActiveTab('pages'); return
        } catch { /* try next */ }
      }
      // Last-resort: use stale local page (no API round-trip)
      if (localPage) {
        if (onNavigate) { onNavigate(localPage); return }
        openPageTab(localPage); setActiveTab('pages'); return
      }
      console.warn(`Wiki page not found for link: ${href}`)
      setIngestToast({ text: `Page not found — ${href}`, status: 'warning' })
      setTimeout(() => setIngestToast(null), 3000)
    } catch (err) {
      console.error('Failed to navigate to wiki page:', href, err)
    }
  }

  return (
    <div className="prose max-w-none text-sm" style={{ color: 'var(--fg)' }}>
      <MetadataBar meta={meta} />
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children, ...props }) => {
            const isInternal = !!href && !href.startsWith('http://') && !href.startsWith('https://')
            if (chipLinks && isInternal) {
              return (
                <span
                  onClick={(e) => handleLinkClick(href, e as unknown as React.MouseEvent)}
                  className="inline-flex items-center px-1.5 py-0.5 rounded text-[12px] font-normal mx-0.5 cursor-pointer select-none"
                  style={{
                    background: 'rgba(99,102,241,0.12)',
                    color: 'var(--accent)',
                    border: '1px solid rgba(99,102,241,0.2)',
                    lineHeight: '1.5',
                  }}
                >
                  {children}
                </span>
              )
            }
            return (
              <a
                {...props}
                href={href}
                onClick={(e) => handleLinkClick(href, e)}
                style={{ cursor: 'pointer' }}
              >
                {children}
              </a>
            )
          },
          h1: ({ children, ...props }) => {
            const id = slugHeading(childrenToText(children))
            return <h1 id={id} className="scroll-mt-4" {...props}>{children}</h1>
          },
          h2: ({ children, ...props }) => {
            const id = slugHeading(childrenToText(children))
            return <h2 id={id} className="scroll-mt-4" {...props}>{children}</h2>
          },
          h3: ({ children, ...props }) => {
            const id = slugHeading(childrenToText(children))
            return <h3 id={id} className="scroll-mt-4" {...props}>{children}</h3>
          },
        }}
      >
        {preprocessWikiLinks(processedBody)}
      </ReactMarkdown>
    </div>
  )
}
