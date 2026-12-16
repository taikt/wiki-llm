"""
Ingest: Cache — skip ingest if the file is unchanged.

Persist hash cache at: {project_path}/.llm-wiki/ingest-cache.json

Format:
    {
      "absolute/path/to/file.md": "sha256_hex",
      ...
    }

Ported from TypeScript llm_wiki src/services/ingest/ingest-cache.ts.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import aiofiles
import aiofiles.os

logger = logging.getLogger(__name__)

_CACHE_FILENAME = "ingest-cache.json"


class IngestCache:
    """
    Content-hash cache cho ingest pipeline.

    Each project has its own IngestCache at {project_path}/.llm-wiki/ingest-cache.json.
    """

    def __init__(self, project_path: Path) -> None:
        self._cache_path = project_path / ".llm-wiki" / _CACHE_FILENAME
        self._data: dict[str, str] = {}
        self._dirty = False

    async def load(self) -> None:
        """Load cache from disk. Create a new one if it doesn't exist."""
        try:
            async with aiofiles.open(self._cache_path, "r", encoding="utf-8") as f:
                self._data = json.loads(await f.read())
            logger.debug("IngestCache loaded: %d entries", len(self._data))
        except FileNotFoundError:
            self._data = {}
        except json.JSONDecodeError as e:
            logger.warning("IngestCache corrupt, resetting: %s", e)
            self._data = {}

    async def save(self) -> None:
        """Flush cache to disk if there are changes."""
        if not self._dirty:
            return
        await aiofiles.os.makedirs(self._cache_path.parent, exist_ok=True)
        async with aiofiles.open(self._cache_path, "w", encoding="utf-8") as f:
            await f.write(json.dumps(self._data, indent=2, ensure_ascii=False))
        self._dirty = False
        logger.debug("IngestCache saved: %d entries", len(self._data))

    def is_unchanged(self, file_path: str, content: str) -> bool:
        """
        Check whether the file has changed.

        Returns True if the hash matches the cache (file unchanged → skip).
        """
        new_hash = _hash_content(content)
        return self._data.get(file_path) == new_hash

    def mark(self, file_path: str, content: str) -> None:
        """Update the hash for a file after a successful ingest."""
        new_hash = _hash_content(content)
        if self._data.get(file_path) != new_hash:
            self._data[file_path] = new_hash
            self._dirty = True

    def invalidate(self, file_path: str) -> None:
        """Force re-ingest for a file (remove from cache)."""
        if file_path in self._data:
            del self._data[file_path]
            self._dirty = True


def _hash_content(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8", errors="replace")).hexdigest()
