"""
Tests: graph_insights — surprising connections and knowledge gaps.
"""
import pytest

from wiki.domain.models import GraphNode, GraphEdge
from wiki.services.graph.insights import (
    find_surprising_connections,
    detect_knowledge_gaps,
    _path_to_id,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _node(id_: str, type_: str = "concept", community: int = 0, link_count: int = 2, path: str = "") -> GraphNode:
    return GraphNode(
        id=id_,
        label=id_.replace("-", " ").title(),
        type=type_,
        path=path or f"wiki/{id_}.md",
        link_count=link_count,
        community=community,
    )


def _edge(src: str, dst: str, weight: float = 1.0) -> GraphEdge:
    return GraphEdge(source=src, target=dst, weight=weight)


def _community(id_: int, node_count: int = 5, cohesion: float = 0.5, top_nodes: list[str] | None = None) -> dict:
    return {"id": id_, "nodeCount": node_count, "cohesion": cohesion, "topNodes": top_nodes or []}


# ── find_surprising_connections ────────────────────────────────────────────────

def test_cross_community_scored():
    nodes = [
        _node("concept-a", community=0),
        _node("source-b", type_="source", community=1),
    ]
    edges = [_edge("concept-a", "source-b")]
    communities = [_community(0), _community(1)]

    conns = find_surprising_connections(nodes, edges, communities)
    assert len(conns) >= 1
    # Cross-community + cross-type → score ≥ 4
    assert conns[0].score >= 4


def test_same_community_low_score():
    """Same community, same type, no peripheral→hub signal → score < 3."""
    nodes = [
        _node("a", community=0, link_count=5),
        _node("b", community=0, link_count=5),
    ]
    edges = [_edge("a", "b", weight=3.0)]  # weight > 1 → no +1 weak signal
    communities = [_community(0)]
    conns = find_surprising_connections(nodes, edges, communities)
    # Score = 0 (same community, same type, no peripheral→hub, no weak edge)
    assert len(conns) == 0


def test_structural_pages_excluded():
    nodes = [
        _node("index", path="wiki/index.md", community=0),
        _node("log", path="wiki/log.md", community=1),
    ]
    edges = [_edge("index", "log")]
    conns = find_surprising_connections(nodes, edges, [])
    assert len(conns) == 0


def test_limit_respected():
    nodes = [_node(f"n{i}", community=i % 2, type_=("source" if i % 2 else "concept")) for i in range(20)]
    edges = [_edge(f"n{i}", f"n{(i+1)%20}") for i in range(20)]
    communities = [_community(0), _community(1)]
    conns = find_surprising_connections(nodes, edges, communities, limit=3)
    assert len(conns) <= 3


def test_key_is_stable():
    nodes = [_node("a", community=0), _node("b", community=1)]
    edges = [_edge("a", "b")]
    conns = find_surprising_connections(nodes, edges, [_community(0), _community(1)])
    if conns:
        assert ":::" in conns[0].key
        parts = conns[0].key.split(":::")
        assert sorted(parts) == parts  # keys are sorted


# ── detect_knowledge_gaps ──────────────────────────────────────────────────────

def test_isolated_nodes_detected():
    nodes = [
        _node("orphan", link_count=0),
        _node("hub", link_count=10),
    ]
    gaps = detect_knowledge_gaps(nodes, [], [])
    types = [g.type for g in gaps]
    assert "isolated-node" in types


def test_sparse_community_detected():
    nodes = [_node(f"n{i}", community=0) for i in range(4)]
    communities = [_community(0, node_count=4, cohesion=0.05)]
    gaps = detect_knowledge_gaps(nodes, [], communities)
    types = [g.type for g in gaps]
    assert "sparse-community" in types


def test_dense_community_not_gap():
    nodes = [_node(f"n{i}", community=0) for i in range(4)]
    communities = [_community(0, node_count=4, cohesion=0.8)]
    gaps = detect_knowledge_gaps(nodes, [], communities)
    types = [g.type for g in gaps]
    assert "sparse-community" not in types


def test_bridge_node_detected():
    # Node "bridge" connects communities 0,1,2,3
    nodes = [
        _node("bridge", community=0),
        _node("a", community=1),
        _node("b", community=2),
        _node("c", community=3),
    ]
    edges = [
        _edge("bridge", "a"),
        _edge("bridge", "b"),
        _edge("bridge", "c"),
    ]
    communities = [_community(i) for i in range(4)]
    gaps = detect_knowledge_gaps(nodes, edges, communities)
    types = [g.type for g in gaps]
    assert "bridge-node" in types


def test_structural_pages_not_isolated():
    """index, log, overview are not counted as isolated nodes."""
    nodes = [
        _node("index", path="wiki/index.md", link_count=0),
        _node("log", path="wiki/log.md", link_count=0),
    ]
    gaps = detect_knowledge_gaps(nodes, [], [])
    for g in gaps:
        if g.type == "isolated-node":
            assert "index" not in g.node_ids
            assert "log" not in g.node_ids


def test_limit_respected_gaps():
    nodes = [_node(f"orphan{i}", link_count=0) for i in range(20)]
    gaps = detect_knowledge_gaps(nodes, [], [], limit=3)
    assert len(gaps) <= 3


# ── _path_to_id ───────────────────────────────────────────────────────────────

def test_path_to_id():
    assert _path_to_id("wiki/index.md") == "index"
    assert _path_to_id("wiki/concepts/kv-cache.md") == "kv-cache"
