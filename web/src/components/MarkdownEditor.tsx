/**
 * MarkdownEditor — CodeMirror 6 live-preview editor.
 * Hide markdown syntax (##, **, *, `) when the cursor is not on that element,
 * show raw text again when the cursor enters — like Obsidian "Live Preview".
 */
import {
  forwardRef,
  useImperativeHandle,
  useMemo,
  useRef,
} from 'react'
import CodeMirror from '@uiw/react-codemirror'
import { markdown, markdownLanguage } from '@codemirror/lang-markdown'
import {
  EditorView,
  Decoration,
  DecorationSet,
  ViewPlugin,
  ViewUpdate,
  MatchDecorator,
} from '@codemirror/view'
import { RangeSetBuilder } from '@codemirror/state'
import { syntaxTree } from '@codemirror/language'

// ─── Helpers ──────────────────────────────────────────────────────────────────

function cursorOnLine(view: EditorView, lineFrom: number, lineTo: number): boolean {
  return view.state.selection.ranges.some(s => s.from <= lineTo && s.to >= lineFrom)
}

function cursorInRange(view: EditorView, from: number, to: number): boolean {
  return view.state.selection.ranges.some(s => s.from <= to && s.to >= from)
}

// ─── Live Preview Extension ───────────────────────────────────────────────────

function buildDecorations(view: EditorView): DecorationSet {
  // Two buckets so we can merge in sorted order without overlaps
  const lineD: Array<[number, Decoration]> = []   // [pos, deco] — zero-width line marks
  const spanD: Array<[number, number, Decoration]> = []  // [from, to, deco]

  for (const { from: vFrom, to: vTo } of view.visibleRanges) {
    syntaxTree(view.state).iterate({
      from: vFrom,
      to: vTo,
      enter(node) {
        // ── Headings ─────────────────────────────────────────────────────────
        if (/^ATXHeading[1-6]$/.test(node.name)) {
          const lvl = Math.min(+node.name.slice(-1), 4)
          const line = view.state.doc.lineAt(node.from)
          lineD.push([line.from, Decoration.line({ class: `cm-lp-h${lvl}` })])
        }
        // Hide "## " when cursor not on line
        if (node.name === 'HeaderMark') {
          const line = view.state.doc.lineAt(node.from)
          if (!cursorOnLine(view, line.from, line.to)) {
            let end = node.to
            // also hide the space that follows the mark
            if (view.state.doc.sliceString(end, end + 1) === ' ') end++
            spanD.push([node.from, end, Decoration.replace({})])
          }
        }

        // ── Bold: mark inner content, hide ** when cursor away ───────────────
        if (node.name === 'StrongEmphasis' && node.to - node.from > 4) {
          // Inner content (between the ** markers) gets a bold class
          spanD.push([node.from + 2, node.to - 2, Decoration.mark({ class: 'cm-lp-strong' })])
        }

        // ── Italic: mark inner content ────────────────────────────────────────
        if (node.name === 'Emphasis' && node.to - node.from > 2) {
          // Don't double-process if this Emphasis is nested inside StrongEmphasis
          const parent = node.node.parent
          if (parent?.name !== 'StrongEmphasis') {
            spanD.push([node.from + 1, node.to - 1, Decoration.mark({ class: 'cm-lp-em' })])
          }
        }

        // ── Hide EmphasisMark (*/**, _/__) when cursor not in parent ──────────
        if (node.name === 'EmphasisMark') {
          const p = node.node.parent
          if (p && !cursorInRange(view, p.from, p.to)) {
            spanD.push([node.from, node.to, Decoration.replace({})])
          }
        }

        // ── Inline code: mark inner content, hide ` when cursor away ─────────
        if (node.name === 'InlineCode' && node.to - node.from > 2) {
          // Mark inner content only (not the backticks)
          spanD.push([node.from + 1, node.to - 1, Decoration.mark({ class: 'cm-lp-code' })])
        }
        if (node.name === 'CodeMark') {
          const p = node.node.parent
          if (p && !cursorInRange(view, p.from, p.to)) {
            spanD.push([node.from, node.to, Decoration.replace({})])
          }
        }

        // ── Strikethrough ─────────────────────────────────────────────────────
        if (node.name === 'Strikethrough' && node.to - node.from > 4) {
          spanD.push([node.from + 2, node.to - 2, Decoration.mark({ class: 'cm-lp-strike' })])
        }
        if (node.name === 'StrikethroughMark') {
          const p = node.node.parent
          if (p && !cursorInRange(view, p.from, p.to)) {
            spanD.push([node.from, node.to, Decoration.replace({})])
          }
        }
      },
    })
  }

  // Sort span decos by from (ensures non-overlapping, non-decreasing order)
  spanD.sort(([a], [b]) => a - b)
  lineD.sort(([a], [b]) => a - b)

  const builder = new RangeSetBuilder<Decoration>()
  let li = 0
  let si = 0

  while (li < lineD.length || si < spanD.length) {
    const [lpos, ldeco] = lineD[li] ?? [Infinity, null]
    const [sfrom, sto, sdeco] = spanD[si] ?? [Infinity, Infinity, null]

    // Line decos come first when tied on position (they're zero-width)
    if (lpos <= sfrom && ldeco) {
      try { builder.add(lpos, lpos, ldeco) } catch { /* skip overlapping */ }
      li++
    } else if (sdeco) {
      try { builder.add(sfrom, sto, sdeco) } catch { /* skip overlapping */ }
      si++
    } else {
      break
    }
  }

  return builder.finish()
}

const livePreviewPlugin = ViewPlugin.fromClass(
  class {
    decorations: DecorationSet
    constructor(view: EditorView) { this.decorations = buildDecorations(view) }
    update(update: ViewUpdate) {
      if (update.docChanged || update.selectionSet || update.viewportChanged) {
        this.decorations = buildDecorations(update.view)
      }
    }
  },
  { decorations: v => v.decorations },
)

// ─── WikiLink highlight ───────────────────────────────────────────────────────

const wikilinkMark = Decoration.mark({ class: 'cm-lp-wikilink' })
const wikilinkDecorator = new MatchDecorator({
  regexp: /\[\[([^\]|]+?)(?:\|[^\]]+)?\]\]/g,
  decoration: () => wikilinkMark,
})
const wikilinkPlugin = ViewPlugin.fromClass(
  class {
    decorations: DecorationSet
    constructor(view: EditorView) { this.decorations = wikilinkDecorator.createDeco(view) }
    update(update: ViewUpdate) { this.decorations = wikilinkDecorator.updateDeco(update, this.decorations) }
  },
  { decorations: v => v.decorations },
)

// ─── Editor theme ─────────────────────────────────────────────────────────────

const editorTheme = EditorView.theme({
  '&': { background: 'var(--bg-base)', fontSize: '14px' },
  '&.cm-editor': { background: 'var(--bg-base)' },
  '.cm-scroller': { background: 'var(--bg-base)', overflow: 'auto', fontFamily: 'inherit' },
  '.cm-content': {
    caretColor: 'var(--accent)',
    padding: '32px 40px 120px',
    maxWidth: '740px',
    margin: '0 auto',
    fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  },
  '.cm-line': { lineHeight: '1.75', padding: '0', color: 'var(--fg)' },
  '.cm-cursor': { borderLeftColor: 'var(--accent)', borderLeftWidth: '2px' },
  '.cm-selectionBackground': { background: 'color-mix(in srgb, var(--accent) 22%, transparent) !important' },
  '&.cm-focused .cm-selectionBackground': { background: 'color-mix(in srgb, var(--accent) 28%, transparent) !important' },
  '&.cm-focused': { outline: 'none' },
  '.cm-activeLine': { background: 'color-mix(in srgb, var(--fg) 3%, transparent)' },
  '.cm-gutters': { display: 'none' },

  // ── Heading sizes (applied as line classes via livePreviewPlugin) ─────────
  '.cm-lp-h1': { fontSize: '1.85em', fontWeight: '700', lineHeight: '1.3 !important', marginTop: '0.3em', marginBottom: '0.1em' },
  '.cm-lp-h2': { fontSize: '1.5em', fontWeight: '600', lineHeight: '1.35 !important' },
  '.cm-lp-h3': { fontSize: '1.25em', fontWeight: '600', lineHeight: '1.4 !important' },
  '.cm-lp-h4': { fontSize: '1.1em', fontWeight: '600' },

  // ── Inline styles ─────────────────────────────────────────────────────────
  '.cm-lp-strong': { fontWeight: '700' },
  '.cm-lp-em': { fontStyle: 'italic' },
  '.cm-lp-strike': { textDecoration: 'line-through', opacity: '0.7' },
  '.cm-lp-code': {
    fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace",
    fontSize: '0.875em',
    background: 'color-mix(in srgb, var(--accent) 10%, var(--bg-hover))',
    borderRadius: '4px',
    padding: '1px 5px',
    color: 'var(--accent)',
  },
  '.cm-lp-wikilink': {
    color: 'var(--accent)',
    borderBottom: '1px solid color-mix(in srgb, var(--accent) 50%, transparent)',
    cursor: 'pointer',
    textDecoration: 'none',
  },

  // ── Syntax tokens (subtle coloring for visible markdown) ─────────────────
  '.cm-comment': { color: 'var(--fg-subtle)', fontStyle: 'italic' },
  '.tok-url, .tok-link': { color: 'var(--accent)', textDecoration: 'underline' },
  '.tok-monospace': { fontFamily: 'monospace' },
}, { dark: true })

// ─── Component ────────────────────────────────────────────────────────────────

export interface MarkdownEditorHandle {
  focus: () => void
  setSelection: (anchor: number, head: number) => void
  scrollToHeading: (text: string) => void
}

interface Props {
  value: string
  onChange: (val: string) => void
  onEscape?: () => void
  onWikiLinkClick?: (target: string) => void
  className?: string
}

const MarkdownEditor = forwardRef<MarkdownEditorHandle, Props>(
  ({ value, onChange, onEscape, onWikiLinkClick, className }, ref) => {
    const viewRef = useRef<EditorView | null>(null)

    useImperativeHandle(ref, () => ({
      focus: () => viewRef.current?.focus(),
      setSelection(anchor, head) {
        const view = viewRef.current
        if (!view) return
        view.dispatch({ selection: { anchor, head } })
        view.focus()
      },
      scrollToHeading(text: string) {
        const view = viewRef.current
        if (!view) return
        const doc = view.state.doc
        for (let i = 1; i <= doc.lines; i++) {
          const line = doc.line(i)
          const lineText = line.text.replace(/^#{1,6}\s+/, '').replace(/\*+/g, '').trim()
          if (lineText === text) {
            view.dispatch({ effects: EditorView.scrollIntoView(line.from, { y: 'start', yMargin: 20 }) })
            break
          }
        }
      },
    }))

    const extensions = useMemo(() => {
      const escKey = EditorView.domEventHandlers({
        keydown(e) {
          if (e.key === 'Escape') { onEscape?.(); return true }
          return false
        },
      })
      const wikilinkClick = EditorView.domEventHandlers({
        click(e) {
          const el = (e.target as HTMLElement).closest?.('.cm-lp-wikilink')
          if (!el || !onWikiLinkClick) return false
          const text = el.textContent ?? ''
          const m = text.match(/^\[\[([^\]|]+)(?:\|[^\]]+)?\]\]$/)
          if (m) {
            e.preventDefault()
            onWikiLinkClick(m[1].trim())
            return true
          }
          return false
        },
      })
      return [
        markdown({ base: markdownLanguage }),
        livePreviewPlugin,
        wikilinkPlugin,
        editorTheme,
        EditorView.lineWrapping,
        escKey,
        wikilinkClick,
      ]
    }, [onEscape, onWikiLinkClick])

    return (
      <CodeMirror
        value={value}
        onChange={onChange}
        onCreateEditor={(view) => { viewRef.current = view }}
        extensions={extensions}
        theme="none"
        basicSetup={{
          lineNumbers: false,
          foldGutter: false,
          dropCursor: false,
          allowMultipleSelections: false,
          indentOnInput: false,
          syntaxHighlighting: false, // handled by our own decorations
          bracketMatching: false,
          closeBrackets: false,
          autocompletion: false,
          searchKeymap: false,
          historyKeymap: true,
          defaultKeymap: true,
          tabSize: 2,
        }}
        className={className}
        style={{ height: '100%' }}
      />
    )
  },
)

MarkdownEditor.displayName = 'MarkdownEditor'
export default MarkdownEditor
