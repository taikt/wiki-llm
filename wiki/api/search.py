"""
API: Search — hybrid search trong wiki pages.
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from ..domain.models import SearchResult
from ..infra.project_store import ProjectStore
from ..infra.vector_db import VectorRepository
from ..services.search.bm25 import BM25Index
from ..services.search.hybrid import HybridSearch
from ..services.search.vector import VectorSearch
from ..services.wiki.frontmatter import extract_title, parse_frontmatter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/search", tags=["search"])


def _load_pages(project_path: Path) -> list[dict]:
    """Load all .md pages in the project."""
    wiki_dir = project_path / "wiki"
    pages = []
    if wiki_dir.exists():
        for md_file in wiki_dir.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8")
                result = parse_frontmatter(content)
                title = (result.frontmatter.get("title")
                         or extract_title(content)) or md_file.stem
                pages.append({
                    "path": md_file.relative_to(project_path).as_posix(),
                    "title": title,
                    "content": result.body,
                })
            except Exception:
                pass
    return pages


async def _noop_embed(text: str) -> list[float]:
    """No-op embed — causes vector search to fail → graceful BM25 fallback."""
    raise NotImplementedError("Embedding not configured for search")


async def _build_embed_fn(project_path: Path):
    """
    Create an embed function from the project config.
    If embedding.enabled=False or an error occurs → return _noop_embed (BM25 fallback).

    provider='local'  → sentence-transformers in-process (no external server needed)
    provider='http'   → OpenAI-compatible HTTP endpoint (LM Studio, Ollama, OpenAI...)
    """
    try:
        project_cfg = await ProjectStore.load_project_config(project_path)
        emb_cfg = project_cfg.embedding
        if not emb_cfg.enabled:
            return _noop_embed

        if emb_cfg.provider == "local":
            import asyncio
            from ..main import _get_local_embedder_sync

            async def _local_search_embed(text: str) -> list[float]:
                loop = asyncio.get_event_loop()
                embedder = _get_local_embedder_sync(emb_cfg.local_model, emb_cfg.local_model_path)
                results = await loop.run_in_executor(
                    None,
                    lambda: embedder.encode([text], normalize_embeddings=True).tolist(),
                )
                return results[0]

            return _local_search_embed

        import aiohttp

        async def _http_embed(text: str) -> list[float]:
            headers = {"Content-Type": "application/json"}
            if emb_cfg.api_key:
                headers["Authorization"] = f"Bearer {emb_cfg.api_key}"
            payload = {"model": emb_cfg.model, "input": [text]}
            async with aiohttp.ClientSession() as session:
                async with session.post(emb_cfg.endpoint, json=payload, headers=headers) as resp:
                    resp.raise_for_status()
                    data = await resp.json()
                    return data["data"][0]["embedding"]

        return _http_embed
    except Exception:
        return _noop_embed


@router.get("/{project_id}", response_model=list[SearchResult])
async def search_wiki(
    project_id: str,
    q: str = Query(..., min_length=1, description="Search query"),
    top_k: int = Query(default=10, ge=1, le=50),
):
    """Hybrid search (BM25 + vector + RRF) trong wiki project."""
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    project_path = Path(project.path)
    pages = _load_pages(project_path)
    if not pages:
        return []

    # BM25 index (always available)
    bm25 = BM25Index()
    bm25.build(pages)

    # Vector search (optional — falls back to BM25 if embed fails)
    chroma_dir = project_path / ".llm-wiki" / "chroma"
    vector_repo = VectorRepository(chroma_dir)
    vector_search = VectorSearch(vector_repo)

    embed_fn = await _build_embed_fn(project_path)
    searcher = HybridSearch(bm25, vector_search, embed_fn)
    results = await searcher.search(q, top_k=top_k)
    return results
