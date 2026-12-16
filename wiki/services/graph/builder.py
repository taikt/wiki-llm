"""
Graph: Builder — builds a directed graph from wikilinks in all wiki pages.

Ported from TypeScript llm_wiki src/services/graph/graph-builder.ts.

Uses networkx instead of JS graphology.
"""
from __future__ import annotations

import re
from pathlib import Path

from ...domain.models import GraphData, GraphEdge, GraphNode

_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")


def build_graph(pages: list[dict]) -> GraphData:
    """
    Build the directed wiki-link graph.

    Args:
        pages: List of {"path": str, "title": str, "content": str}

    Returns:
        GraphData with nodes + edges.
    """
    try:
        import networkx as nx
    except ImportError:
        raise RuntimeError("networkx is not installed. Run: pip install networkx")

    # Index pages by stem to resolve wikilinks
    path_by_stem: dict[str, str] = {}
    title_by_path: dict[str, str] = {}
    for page in pages:
        path = page["path"]
        stem = Path(path).stem.lower().replace("_", "-")
        path_by_stem[stem] = path
        title_by_path[path] = page.get("title", Path(path).stem)

    G = nx.DiGraph()
    for page in pages:
        G.add_node(page["path"])

    # Parse wikilinks → edges
    for page in pages:
        src = page["path"]
        for m in _WIKILINK_RE.finditer(page["content"]):
            target_name = m.group(1).strip()
            target_slug = target_name.lower().replace(" ", "-").replace("_", "-")
            # Find the target
            resolved = _resolve_path(target_slug, set(G.nodes), path_by_stem)
            if resolved and resolved != src:
                if G.has_edge(src, resolved):
                    G[src][resolved]["weight"] += 1.0
                else:
                    G.add_edge(src, resolved, weight=1.0)

    # Compute in-degree for link_count
    in_degrees = dict(G.in_degree())

    nodes: list[GraphNode] = []
    for path in G.nodes:
        nodes.append(
            GraphNode(
                id=path,
                label=title_by_path.get(path, Path(path).stem),
                type="page",
                path=path,
                link_count=in_degrees.get(path, 0),
            )
        )

    edges: list[GraphEdge] = []
    for src, dst, data in G.edges(data=True):
        edges.append(GraphEdge(source=src, target=dst, weight=data.get("weight", 1.0)))

    return GraphData(nodes=nodes, edges=edges)


def _resolve_path(slug: str, all_paths: set, path_by_stem: dict[str, str]) -> str | None:
    if slug in path_by_stem:
        return path_by_stem[slug]
    # Try with wiki/ prefix
    wiki_candidate = f"wiki/{slug}.md"
    if wiki_candidate in all_paths:
        return wiki_candidate
    return None
