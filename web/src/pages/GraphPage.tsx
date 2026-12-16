import { useCallback, useEffect, useRef, useState } from 'react'
import * as d3 from 'd3'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import type { GraphData, GraphNode } from '../types'
import { RefreshCw } from 'lucide-react'

const COLORS = [
  '#705dcf', '#34d399', '#a78bfa', '#60a5fa',
  '#f472b6', '#fb923c', '#4ade80', '#38bdf8',
]

export default function GraphPage() {
  const { activeProject, theme, setActiveTab, openPageTab } = useWikiStore()
  const svgRef = useRef<SVGSVGElement>(null)
  const navigateRef = useRef<(node: GraphNode) => void>(() => {})
  const [data, setData] = useState<GraphData | null>(null)
  const [loading, setLoading] = useState(false)
  const [hovered, setHovered] = useState<GraphNode | null>(null)

  const load = async () => {
    if (!activeProject) return
    setLoading(true)
    try {
      const g = await api.graph.get(activeProject.id)
      setData(g)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  const navigateToPage = async (node: GraphNode) => {
    if (!activeProject || !node.path) return
    try {
      const page = await api.wiki.getPage(activeProject.id, encodeURIComponent(node.path))
      openPageTab(page)
      setActiveTab('pages')
    } catch (e) { console.error('Navigate to page failed:', e) }
  }

  // Keep navigateRef in sync so d3 event handlers always call latest version
  useEffect(() => { navigateRef.current = navigateToPage })

  useEffect(() => { load() }, [activeProject?.id])

  useEffect(() => {
    if (!data || !svgRef.current) return
    const el = svgRef.current
    const rect = el.getBoundingClientRect()
    const W = rect.width || 600
    const H = rect.height || 500

    d3.select(el).selectAll('*').remove()

    const svg = d3.select(el)
      .attr('width', W).attr('height', H)
    
    const g = svg.append('g')

    svg.call(
      d3.zoom<SVGSVGElement, unknown>()
        .scaleExtent([0.1, 4])
        .on('zoom', (ev) => g.attr('transform', ev.transform)) as any,
    )

    const nodes = data.nodes.map((n) => ({ ...n })) as any[]
    const edges = data.edges.map((e) => ({ ...e })) as any[]

    const sim = d3.forceSimulation(nodes)
      .force('link', d3.forceLink(edges).id((d: any) => d.id).distance(80))
      .force('charge', d3.forceManyBody().strength(-120))
      .force('center', d3.forceCenter(W / 2, H / 2))
      .force('collision', d3.forceCollide(20))

    const strokeColor = getComputedStyle(document.documentElement).getPropertyValue('--graph-line').trim() || '#444466'

    const link = g.append('g')
      .selectAll('line')
      .data(edges)
      .join('line')
      .attr('stroke', strokeColor)
      .attr('stroke-width', 1)
      .attr('stroke-opacity', 0.7)

    const node = g.append('g')
      .selectAll('circle')
      .data(nodes)
      .join('circle')
      .attr('r', (d: any) => Math.max(5, Math.min(13, 5 + d.link_count * 1.5)))
      .attr('fill', (d: any) => COLORS[d.community % COLORS.length])
      .attr('stroke', 'transparent')
      .attr('stroke-width', 3)
      .attr('cursor', 'pointer')
      .on('mouseenter', (_: any, d: any) => {
        setHovered(d)
        d3.select(_.currentTarget)
          .attr('stroke', COLORS[d.community % COLORS.length])
          .attr('stroke-opacity', 0.5)
          .attr('r', Math.max(7, Math.min(15, 7 + d.link_count * 1.5)))
      })
      .on('mouseleave', (_: any, d: any) => {
        setHovered(null)
        d3.select(_.currentTarget)
          .attr('stroke', 'transparent')
          .attr('r', Math.max(5, Math.min(13, 5 + d.link_count * 1.5)))
      })
      .on('click', (_: any, d: any) => navigateRef.current(d))
      .call(
        d3.drag<SVGCircleElement, any>()
          .on('start', (ev, d) => { if (!ev.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y })
          .on('drag', (ev, d) => { d.fx = ev.x; d.fy = ev.y })
          .on('end', (ev, d) => { if (!ev.active) sim.alphaTarget(0); d.fx = null; d.fy = null }) as any,
      )

    const label = g.append('g')
      .selectAll('text')
      .data(nodes)
      .join('text')
      .text((d: any) => d.label.slice(0, 16))
      .attr('font-size', 10)
      .attr('fill', getComputedStyle(document.documentElement).getPropertyValue('--fg-subtle').trim() || '#9ca3af')
      .attr('text-anchor', 'middle')
      .attr('dy', -12)
      .attr('pointer-events', 'none')

    sim.on('tick', () => {
      link
        .attr('x1', (d: any) => d.source.x).attr('y1', (d: any) => d.source.y)
        .attr('x2', (d: any) => d.target.x).attr('y2', (d: any) => d.target.y)
      node.attr('cx', (d: any) => d.x).attr('cy', (d: any) => d.y)
      label.attr('x', (d: any) => d.x).attr('y', (d: any) => d.y)
    })

    return () => { sim.stop() }
  }, [data, theme])

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-[var(--border)] bg-[var(--bg-panel)]">
        <h2 className="text-sm font-semibold text-[var(--fg-muted)]">Wiki Graph</h2>
        <button
          onClick={load}
          disabled={loading || !activeProject}
          className="flex items-center gap-1.5 text-xs px-2.5 py-1 bg-[var(--bg-item)] hover:bg-[var(--bg-hover)] border border-[var(--border)] disabled:opacity-40 rounded transition-colors text-[var(--fg-muted)]"
        >
          <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      <div className="flex-1 relative" style={{ background: 'var(--bg-base)' }}>
        {!activeProject && (
          <div className="absolute inset-0 flex items-center justify-center text-[var(--fg-subtle)] text-sm">
            Select a project to view the graph.
          </div>
        )}
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center text-[var(--fg-subtle)] text-sm">
            Loading graph…
          </div>
        )}
        {data && data.nodes.length === 0 && !loading && (
          <div className="absolute inset-0 flex items-center justify-center text-[var(--fg-subtle)] text-sm">
            No graph data yet. Ingest some pages first.
          </div>
        )}
        <svg ref={svgRef} className="w-full h-full" />

        {/* Hover tooltip */}
        {hovered && (
          <div className="absolute bottom-4 left-4 rounded-lg px-3 py-2 text-xs shadow-xl pointer-events-none" style={{ background: 'var(--bg-panel)', border: '1px solid var(--border)', color: 'var(--fg)' }}>
            <p className="font-semibold mb-0.5" style={{ color: 'var(--fg)' }}>{hovered.label}</p>
            <p style={{ color: 'var(--fg-muted)' }}>{hovered.path}</p>
            <p style={{ color: 'var(--fg-subtle)' }}>Links: {hovered.link_count} · Community: {hovered.community}</p>
          </div>
        )}

        {/* Legend */}
        {data && data.nodes.length > 0 && (
          <div className="absolute top-3 right-3 rounded px-2 py-1.5" style={{ background: 'var(--bg-panel)', border: '1px solid var(--border)' }}>
            <p className="text-xs mb-1" style={{ color: 'var(--fg-muted)' }}>{data.nodes.length} nodes · {data.edges.length} edges</p>
            <p className="text-xs" style={{ color: 'var(--fg-subtle)' }}>Scroll to zoom · Drag to pan/move</p>
          </div>
        )}
      </div>
    </div>
  )
}
