"""
Embedding: Pipeline — chunk → embed → upsert into ChromaDB.

Ported from TypeScript llm_wiki src/services/embedding/embedding-pipeline.ts.

Auto-halve retry: if a chunk is too large → halve it and retry.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

from ...infra.vector_db import VectorRepository
from .chunker import Chunk, chunk_markdown

logger = logging.getLogger(__name__)

_MAX_RETRY_HALVE = 3   # halve a chunk up to 3 times before skipping


class EmbedFn(Protocol):
    async def __call__(self, texts: list[str]) -> list[list[float]]: ...


class EmbeddingPipeline:
    """
    Embedding pipeline: markdown → chunks → embeddings → ChromaDB upsert.

    Args:
        vector_repo:  VectorRepository to upsert into.
        embed_fn:     Async function taking list[str] → list[list[float]].
    """

    def __init__(
        self,
        vector_repo: VectorRepository,
        embed_fn: EmbedFn,
    ) -> None:
        self._repo = vector_repo
        self._embed = embed_fn

    async def run(
        self,
        page_id: str,
        content: str,
        project_path: Path,
        metadata_extra: dict | None = None,
    ) -> None:
        """
        Chunk content → embed → upsert.

        Args:
            page_id:        Unique ID for the page (stable, used as ChromaDB prefix).
            content:        Markdown content.
            project_path:   Project root (to resolve relative paths if needed).
            metadata_extra: Extra metadata to upsert into ChromaDB.
        """
        chunks = chunk_markdown(content)
        if not chunks:
            logger.debug("EmbeddingPipeline: no chunks for page_id=%s", page_id)
            return

        texts = [c.text for c in chunks]
        embeddings = await self._embed_with_retry(texts)
        if not embeddings:
            return

        meta = metadata_extra or {}

        await self._repo.upsert_chunks(
            page_id=page_id,
            chunks=texts,
            embeddings=embeddings,
            metadata_extra=meta,
        )
        logger.debug(
            "EmbeddingPipeline: upserted %d chunks for page_id=%s", len(chunks), page_id
        )

    async def _embed_with_retry(self, texts: list[str]) -> list[list[float]]:
        """Embed with auto-halve retry if the input is too large."""
        if not texts:
            return []
        try:
            return await self._embed(texts)
        except Exception as e:
            err_str = str(e).lower()
            if "too large" in err_str or "max_tokens" in err_str or "context" in err_str:
                logger.warning(
                    "EmbeddingPipeline: input too large (%d texts), halving...", len(texts)
                )
                return await self._halve_embed(texts, retries=0)
            logger.error("EmbeddingPipeline: embed failed: %s", e)
            return []

    async def _halve_embed(self, texts: list[str], retries: int) -> list[list[float]]:
        if retries >= _MAX_RETRY_HALVE or len(texts) == 0:
            logger.warning("EmbeddingPipeline: giving up after %d halves", retries)
            return []

        mid = max(1, len(texts) // 2)
        left_texts = texts[:mid]
        right_texts = texts[mid:]

        left_embs: list[list[float]] = []
        right_embs: list[list[float]] = []

        try:
            left_embs = await self._embed(left_texts)
        except Exception:
            left_embs = await self._halve_embed(left_texts, retries + 1)

        try:
            right_embs = await self._embed(right_texts)
        except Exception:
            right_embs = await self._halve_embed(right_texts, retries + 1)

        return left_embs + right_embs
