"""
API: Graph — returns wiki graph data for a project.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..domain.models import GraphData
from ..infra.project_store import ProjectStore
from ..services.graph.builder import build_graph
from ..services.graph.community import detect_communities
from ..services.wiki.frontmatter import extract_title, parse_frontmatter

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("/{project_id}", response_model=GraphData)
async def get_graph(project_id: str, communities: bool = True):
    """
    Build and return the wiki-link graph for a project.

    Query params:
        communities: Whether to run Louvain community detection (default: true)
    """
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    from pathlib import Path
    wiki_dir = Path(project.path) / "wiki"
    pages = []
    if wiki_dir.exists():
        for md_file in wiki_dir.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8")
                result = parse_frontmatter(content)
                title = (result.frontmatter.get("title")
                         or extract_title(content)) or md_file.stem
                pages.append({
                    "path": md_file.relative_to(project.path).as_posix(),
                    "title": title,
                    "content": result.body,
                })
            except Exception:
                pass

    graph_data = build_graph(pages)

    if communities and graph_data.nodes:
        graph_data = detect_communities(graph_data)

    return graph_data


class InsightsResponse(BaseModel):
    surprising_connections: list[dict]
    knowledge_gaps: list[dict]


@router.get("/{project_id}/insights", response_model=InsightsResponse)
async def get_graph_insights(project_id: str, conn_limit: int = 5, gap_limit: int = 8):
    """
    Analyze the graph to find surprising connections and knowledge gaps.

    Query params:
        conn_limit: Max number of surprising connections (default: 5)
        gap_limit:  Max number of knowledge gaps (default: 8)
    """
    from ..services.graph.insights import find_surprising_connections, detect_knowledge_gaps
    from dataclasses import asdict

    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    from pathlib import Path
    wiki_dir = Path(project.path) / "wiki"
    pages = []
    if wiki_dir.exists():
        for md_file in wiki_dir.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8")
                result = parse_frontmatter(content)
                title = (result.frontmatter.get("title")
                         or extract_title(content)) or md_file.stem
                pages.append({
                    "path": md_file.relative_to(project.path).as_posix(),
                    "title": title,
                    "content": result.body,
                })
            except Exception:
                pass

    graph_data = build_graph(pages)
    if graph_data.nodes:
        graph_data = detect_communities(graph_data)

    connections = find_surprising_connections(
        graph_data.nodes, graph_data.edges, graph_data.communities, limit=conn_limit
    )
    gaps = detect_knowledge_gaps(
        graph_data.nodes, graph_data.edges, graph_data.communities, limit=gap_limit
    )

    # Serialize: GraphNode is not json-serializable natively via asdict
    def _conn_to_dict(c) -> dict:
        return {
            "source": {"id": c.source.id, "label": c.source.label, "type": c.source.type},
            "target": {"id": c.target.id, "label": c.target.label, "type": c.target.type},
            "score": c.score,
            "reasons": c.reasons,
            "key": c.key,
        }

    def _gap_to_dict(g) -> dict:
        return {
            "type": g.type,
            "title": g.title,
            "description": g.description,
            "node_ids": g.node_ids,
            "suggestion": g.suggestion,
        }

    return InsightsResponse(
        surprising_connections=[_conn_to_dict(c) for c in connections],
        knowledge_gaps=[_gap_to_dict(g) for g in gaps],
    )

