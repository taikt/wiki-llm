"""
Graph: Insights — analyze the graph to find surprising connections and knowledge gaps.

Ported from TypeScript llm_wiki src/lib/graph-insights.ts.

Two main functions:
  find_surprising_connections() — edges connecting nodes across communities/types/degree
  detect_knowledge_gaps()       — isolated nodes, sparse communities, bridge nodes
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from ...domain.models import GraphEdge, GraphNode


# ── Types ─────────────────────────────────────────────────────────────────────

@dataclass
class SurprisingConnection:
    source: GraphNode
    target: GraphNode
    score: float
    reasons: list[str]
    key: str   # stable ID cho dismiss tracking: "source-id:::target-id" (sorted)


@dataclass
class KnowledgeGap:
    type: Literal["isolated-node", "sparse-community", "bridge-node"]
    title: str
    description: str
    node_ids: list[str]
    suggestion: str


# ── Structural page IDs to exclude from analysis ────────────────────────────

_STRUCTURAL_IDS = {"index", "log", "overview"}

# Type pairs that are semantically "far apart" → higher score
_DISTANT_TYPE_PAIRS: set[str] = {
    "source-concept", "concept-source",
    "source-synthesis", "synthesis-source",
    "query-entity", "entity-query",
}


# ── Surprising Connections ────────────────────────────────────────────────────

def find_surprising_connections(
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    communities: list[dict],
    limit: int = 5,
) -> list[SurprisingConnection]:
    """
    Find "surprising" edges — connecting nodes across communities, types, or
    connecting a peripheral node to a hub.

    Scoring signals:
      +3: cross-community edge
      +2: distant type pair (source-concept, etc.)
      +1: different types (not distant pair)
      +2: peripheral node (degree ≤ 2) → hub (degree ≥ 50% max)
      +1: weak edge (weight < 2)

    Args:
        nodes:       List of GraphNode
        edges:       List of GraphEdge
        communities: List of community info dicts (with id, nodeCount, cohesion, topNodes)
        limit:       Max number of results

    Returns:
        List of SurprisingConnection, sorted by score descending.
    """
    node_map = {n.id: n for n in nodes}
    max_degree = max((n.link_count for n in nodes), default=1)

    scored: list[SurprisingConnection] = []

    for edge in edges:
        source = node_map.get(edge.source)
        target = node_map.get(edge.target)
        if not source or not target:
            continue
        # Skip structural pages
        if (
            _path_to_id(source.path) in _STRUCTURAL_IDS
            or _path_to_id(target.path) in _STRUCTURAL_IDS
        ):
            continue

        score = 0.0
        reasons: list[str] = []

        # Signal 1: Cross-community
        if source.community != target.community:
            score += 3
            reasons.append("crosses community boundary")

        # Signal 2: Cross-type
        if source.type != target.type:
            pair = f"{source.type}-{target.type}"
            if pair in _DISTANT_TYPE_PAIRS:
                score += 2
                reasons.append(f"connects {source.type} to {target.type}")
            else:
                score += 1
                reasons.append("different types")

        # Signal 3: Peripheral → hub
        min_deg = min(source.link_count, target.link_count)
        max_deg = max(source.link_count, target.link_count)
        if min_deg <= 2 and max_deg >= max_degree * 0.5:
            score += 2
            reasons.append("peripheral node links to hub")

        # Signal 4: Weak edge
        if 0 < edge.weight < 2:
            score += 1
            reasons.append("weak but present connection")

        if score >= 3 and reasons:
            key = ":::".join(sorted([source.id, target.id]))
            scored.append(SurprisingConnection(
                source=source,
                target=target,
                score=score,
                reasons=reasons,
                key=key,
            ))

    scored.sort(key=lambda c: c.score, reverse=True)
    return scored[:limit]


# ── Knowledge Gaps ─────────────────────────────────────────────────────────────

def detect_knowledge_gaps(
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    communities: list[dict],
    limit: int = 8,
) -> list[KnowledgeGap]:
    """
    Detect knowledge gaps from the graph structure:
      1. Isolated nodes  — degree ≤ 1
      2. Sparse communities — cohesion < 0.15 with ≥ 3 nodes
      3. Bridge nodes    — connect ≥ 3 different communities

    Args:
        nodes:       List of GraphNode
        edges:       List of GraphEdge
        communities: List of dicts with keys: id, nodeCount, cohesion, topNodes
        limit:       Max number of gaps to return

    Returns:
        List of KnowledgeGap
    """
    gaps: list[KnowledgeGap] = []
    node_map = {n.id: n for n in nodes}

    # 1. Isolated nodes (degree ≤ 1, not structural)
    isolated = [
        n for n in nodes
        if n.link_count <= 1
        and _path_to_id(n.path) not in _STRUCTURAL_IDS
        and n.type != "overview"
    ]
    if isolated:
        top5 = isolated[:5]
        count = len(isolated)
        suffix = f" and {count - 5} more pages" if count > 5 else ""
        gaps.append(KnowledgeGap(
            type="isolated-node",
            title=f"{count} isolated pages",
            description=", ".join(n.label for n in top5) + suffix,
            node_ids=[n.id for n in isolated],
            suggestion=(
                "These pages have few or no links. "
                "Consider adding [[wikilinks]] to related pages, or research to expand the content."
            ),
        ))

    # 2. Sparse communities (low cohesion)
    for comm in communities:
        cohesion = comm.get("cohesion", 1.0)
        node_count = comm.get("nodeCount", 0)
        if cohesion < 0.15 and node_count >= 3:
            comm_id = comm.get("id", 0)
            top_nodes = comm.get("topNodes", [])
            label = top_nodes[0] if top_nodes else f"Cluster {comm_id}"
            comm_node_ids = [n.id for n in nodes if n.community == comm_id]
            gaps.append(KnowledgeGap(
                type="sparse-community",
                title=f"Sparse cluster: {label}",
                description=(
                    f"{node_count} pages with cohesion {cohesion:.2f} — "
                    "internal links are very weak."
                ),
                node_ids=comm_node_ids,
                suggestion=(
                    "This knowledge area lacks internal cross-references. "
                    "Add links between these pages or research to fill in information."
                ),
            ))

    # 3. Bridge nodes (connect ≥ 3 different communities)
    # Compute the set of communities each node connects
    community_neighbors: dict[str, set[int]] = {n.id: set() for n in nodes}
    for edge in edges:
        src = node_map.get(edge.source)
        dst = node_map.get(edge.target)
        if src and dst:
            community_neighbors[edge.source].add(dst.community)
            community_neighbors[edge.target].add(src.community)

    bridge_nodes = sorted(
        [
            n for n in nodes
            if _path_to_id(n.path) not in _STRUCTURAL_IDS
            and len(community_neighbors.get(n.id, set())) >= 3
        ],
        key=lambda n: len(community_neighbors.get(n.id, set())),
        reverse=True,
    )[:3]

    for bridge in bridge_nodes:
        comm_count = len(community_neighbors.get(bridge.id, set()))
        gaps.append(KnowledgeGap(
            type="bridge-node",
            title=f"Important bridge: {bridge.label}",
            description=(
                f"Connects {comm_count} different knowledge clusters. "
                "This is an important intersection point in the wiki."
            ),
            node_ids=[bridge.id],
            suggestion=(
                "This page connects multiple knowledge areas. "
                "Make sure it is well maintained — if thin, expanding it strengthens the whole wiki."
            ),
        ))

    return gaps[:limit]


def _path_to_id(path: str) -> str:
    """Convert a wiki path to a short ID: 'wiki/index.md' → 'index'."""
    from pathlib import Path
    return Path(path).stem.lower()
