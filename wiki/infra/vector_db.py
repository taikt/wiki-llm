"""
Infra: Vector DB repository via ChromaDB.

Replaces the Tauri black-box vector commands (invoke("vectorSearch"), invoke("addToVectorDB")).
ChromaDB local persistent at: {project_path}/.llm-wiki/chroma/
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_COLLECTION_NAME = "wiki_chunks"
_DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


class VectorRepository:
    """
    ChromaDB local vector store.

    Lazy-init: the ChromaDB client is only created on first access.
    Reason: importing chromadb is slow (~1s); we don't want to delay startup.
    """

    def __init__(self, chroma_dir: Path) -> None:
        self._chroma_dir = chroma_dir
        self._client: object | None = None
        self._collection: object | None = None

    def _ensure_init(self) -> None:
        if self._client is not None:
            return
        try:
            import chromadb

            self._chroma_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self._chroma_dir))
            self._collection = self._client.get_or_create_collection(  # type: ignore[union-attr]
                name=_COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info("ChromaDB initialized at %s", self._chroma_dir)
        except ImportError as e:
            raise RuntimeError(
                "chromadb is not installed. Run: pip install chromadb"
            ) from e

    async def upsert_chunks(
        self,
        page_id: str,
        chunks: list[str],
        embeddings: list[list[float]],
        metadata_extra: dict | None = None,
    ) -> None:
        """
        Upsert embedding chunks into ChromaDB.

        Args:
            page_id: Unique ID of the wiki page (usually the relative path).
            chunks: List of text chunks.
            embeddings: Corresponding embedding vectors.
            metadata_extra: Extra metadata (title, tags, etc.)
        """
        self._ensure_init()
        if not chunks or not embeddings:
            return
        assert len(chunks) == len(embeddings), "chunks and embeddings must have the same length"

        ids = [f"{page_id}::chunk_{i}" for i in range(len(chunks))]
        base_meta: dict = {"page_id": page_id}
        if metadata_extra:
            base_meta.update(metadata_extra)

        metas = [base_meta.copy() for _ in chunks]

        self._collection.upsert(  # type: ignore[union-attr]
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metas,
        )
        logger.debug("Upserted %d chunks for page_id=%s", len(chunks), page_id)

    async def search(
        self,
        query_embedding: list[float],
        top_k: int = 10,
        where: dict | None = None,
    ) -> list[dict]:
        """
        Search for similar vectors.

        Returns:
            List of dicts: {page_id, document, score, chunk_index}
        """
        self._ensure_init()
        kwargs: dict = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        result = self._collection.query(**kwargs)  # type: ignore[union-attr]

        out: list[dict] = []
        for i, doc_id in enumerate(result["ids"][0]):
            meta = result["metadatas"][0][i]
            distance = result["distances"][0][i]
            # Cosine distance → similarity: 1 - distance
            similarity = 1.0 - float(distance)
            out.append(
                {
                    "id": doc_id,
                    "page_id": meta.get("page_id", ""),
                    "document": result["documents"][0][i],
                    "score": similarity,
                    "chunk_index": int(doc_id.split("::chunk_")[-1]) if "::chunk_" in doc_id else 0,
                    "metadata": meta,
                }
            )
        return out

    async def delete_page(self, page_id: str) -> None:
        """Delete all chunks of a page."""
        self._ensure_init()
        existing = self._collection.get(  # type: ignore[union-attr]
            where={"page_id": page_id},
            include=[],
        )
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])  # type: ignore[union-attr]
            logger.debug("Deleted %d chunks for page_id=%s", len(existing["ids"]), page_id)

    async def count(self) -> int:
        """Return the total number of stored chunks."""
        self._ensure_init()
        return self._collection.count()  # type: ignore[union-attr, return-value]
