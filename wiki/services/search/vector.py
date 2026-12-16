"""
Search: Vector search — query embedding → ChromaDB → group by page.

Ported from TypeScript llm_wiki src/services/search/vector-search.ts.
"""
from __future__ import annotations

import logging
from pathlib import Path

from ...domain.models import SearchResult
from ...infra.vector_db import VectorRepository

logger = logging.getLogger(__name__)


class VectorSearch:
    """
    Vector similarity search using ChromaDB.

    Group multiple chunks of the same page → max-pool the score.
    """

    def __init__(self, vector_repo: VectorRepository) -> None:
        self._repo = vector_repo

    async def search(
        self,
        query_embedding: list[float],
        top_k: int = 20,
        page_snippets: dict[str, str] | None = None,
    ) -> list[SearchResult]:
        """
        Search vectors.

        Args:
            query_embedding:  Query embedding vector.
            top_k:            Max number of results.
            page_snippets:    Dict {page_id → snippet text} to fill SearchResult.snippet.

        Returns:
            List of SearchResult, grouped by page and sorted by descending score.
        """
        raw = await self._repo.search(query_embedding, top_k=top_k * 3)

        # Group by page_id, max-pool similarity score
        best: dict[str, float] = {}
        best_chunk: dict[str, dict] = {}
        for hit in raw:
            pid = hit["page_id"]
            score = hit["score"]
            if score > best.get(pid, -1):
                best[pid] = score
                best_chunk[pid] = hit

        results: list[SearchResult] = []
        for pid, score in best.items():
            chunk = best_chunk[pid]
            snippet = (page_snippets or {}).get(pid, chunk.get("document", "")[:200])
            page_path = chunk.get("metadata", {}).get("page_path", pid.split("::")[-1] if "::" in pid else pid)
            title = chunk.get("metadata", {}).get("title", Path(page_path).stem)
            results.append(
                SearchResult(
                    path=page_path,
                    title=title,
                    snippet=snippet,
                    score=score,
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]
