"""
Search: Hybrid search — fuse BM25 + Vector results via Reciprocal Rank Fusion (RRF).

RRF score = sum over lists of: 1 / (k + rank)
k = 60 (standard default from Cormack et al. 2009)

Ported from TypeScript llm_wiki src/services/search/hybrid-search.ts.
"""
from __future__ import annotations

import logging
from pathlib import Path

from ...domain.models import SearchResult
from .bm25 import BM25Index
from .vector import VectorSearch

logger = logging.getLogger(__name__)

RRF_K = 60
TOP_K = 20


def rrf_fuse(
    results_lists: list[list[SearchResult]],
    k: int = RRF_K,
    top_k: int = TOP_K,
) -> list[SearchResult]:
    """
    Reciprocal Rank Fusion.

    Args:
        results_lists: List of ranked lists (each already sorted by descending score).
        k:             RRF constant.
        top_k:         Number of results to return.

    Returns:
        Fused list, sorted theo RRF score.
    """
    rrf_scores: dict[str, float] = {}
    result_map: dict[str, SearchResult] = {}

    for results in results_lists:
        for rank, result in enumerate(results, start=1):
            rrf_scores[result.path] = rrf_scores.get(result.path, 0.0) + 1.0 / (k + rank)
            # Prefer keeping the result with a title_match or higher score
            if result.path not in result_map or result.title_match:
                result_map[result.path] = result

    fused: list[SearchResult] = []
    for path, rrf_score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
        base = result_map[path]
        fused.append(
            SearchResult(
                path=base.path,
                title=base.title,
                snippet=base.snippet,
                title_match=base.title_match,
                score=rrf_score,
                images=base.images,
            )
        )

    return fused[:top_k]


class HybridSearch:
    """
    Hybrid search = BM25 + Vector + RRF fusion.

    Args:
        bm25_index:   A built BM25Index.
        vector_search: VectorSearch with ChromaDB.
        embed_fn:      Async function taking query str → embedding list[float].
    """

    def __init__(
        self,
        bm25_index: BM25Index,
        vector_search: VectorSearch,
        embed_fn,
    ) -> None:
        self._bm25 = bm25_index
        self._vector = vector_search
        self._embed = embed_fn

    async def search(self, query: str, top_k: int = TOP_K) -> list[SearchResult]:
        """
        Perform hybrid search.

        1. BM25 search (synchronous, nhanh)
        2. Embed query → vector search (async)
        3. RRF fusion
        """
        bm25_results = self._bm25.search(query, top_k=top_k * 2)

        try:
            query_embedding = await self._embed(query)
            vector_results = await self._vector.search(query_embedding, top_k=top_k * 2)
        except Exception as e:
            logger.warning("Vector search failed, using BM25 only: %s", e)
            return bm25_results[:top_k]

        return rrf_fuse([bm25_results, vector_results], k=RRF_K, top_k=top_k)
