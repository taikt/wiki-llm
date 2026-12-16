"""
Graph: Community detection — uses the Louvain algorithm to detect communities in the wiki graph.

Ported from TypeScript llm_wiki src/services/graph/community.ts.
Uses python-louvain (community package).
"""
from __future__ import annotations

import logging

from ...domain.models import GraphData

logger = logging.getLogger(__name__)


def detect_communities(graph_data: GraphData) -> GraphData:
    """
    Detect communities in the graph using the Louvain algorithm.
    Updates the `community` field of each GraphNode.

    Args:
        graph_data: GraphData from builder.build_graph()

    Returns:
        GraphData with community IDs assigned.
    """
    try:
        import community as community_louvain
        import networkx as nx
    except ImportError:
        logger.warning(
            "python-louvain or networkx is not installed. "
            "Community detection skipped. "
            "Run: pip install python-louvain networkx"
        )
        return graph_data

    # Build undirected graph cho Louvain
    G_undirected = nx.Graph()
    for node in graph_data.nodes:
        G_undirected.add_node(node.id)
    for edge in graph_data.edges:
        if G_undirected.has_edge(edge.source, edge.target):
            G_undirected[edge.source][edge.target]["weight"] += edge.weight
        else:
            G_undirected.add_edge(edge.source, edge.target, weight=edge.weight)

    if G_undirected.number_of_nodes() == 0:
        return graph_data

    try:
        partition: dict[str, int] = community_louvain.best_partition(
            G_undirected,
            weight="weight",
            random_state=42,
        )
    except Exception as e:
        logger.warning("Louvain community detection error: %s", e)
        return graph_data

    # Assign community IDs
    for node in graph_data.nodes:
        node.community = partition.get(node.id, 0)

    n_communities = len(set(partition.values()))
    logger.info("Detected %d communities across %d nodes.", n_communities, len(graph_data.nodes))

    return graph_data
