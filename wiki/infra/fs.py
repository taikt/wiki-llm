"""
Infra: File System repository — async file I/O via aiofiles + pathlib.

Replaces the entire Tauri FS bridge (invoke("read_file"), invoke("write_file"), etc.)
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import aiofiles
import aiofiles.os

logger = logging.getLogger(__name__)

DEFAULT_ENCODING = "utf-8"


class FileRepository:
    """Async file I/O wrapper. All paths are resolved from base_path."""

    def __init__(self, base_path: Path | str) -> None:
        self._base = Path(base_path).resolve()

    def resolve(self, relative: str | Path) -> Path:
        """Resolve relative path, check that it does not escape the base."""
        target = (self._base / relative).resolve()
        if not str(target).startswith(str(self._base)):
            raise ValueError(f"Path escape: {relative} → {target} is not inside {self._base}")
        return target

    async def read_text(self, relative: str | Path, encoding: str = DEFAULT_ENCODING) -> str:
        path = self.resolve(relative)
        async with aiofiles.open(path, "r", encoding=encoding) as f:
            return await f.read()

    async def write_text(
        self,
        relative: str | Path,
        content: str,
        encoding: str = DEFAULT_ENCODING,
    ) -> None:
        path = self.resolve(relative)
        await aiofiles.os.makedirs(path.parent, exist_ok=True)
        async with aiofiles.open(path, "w", encoding=encoding) as f:
            await f.write(content)
        logger.debug("Wrote %s (%d chars)", path, len(content))

    async def read_bytes(self, relative: str | Path) -> bytes:
        path = self.resolve(relative)
        async with aiofiles.open(path, "rb") as f:
            return await f.read()

    async def write_bytes(self, relative: str | Path, data: bytes) -> None:
        path = self.resolve(relative)
        await aiofiles.os.makedirs(path.parent, exist_ok=True)
        async with aiofiles.open(path, "wb") as f:
            await f.write(data)

    async def exists(self, relative: str | Path) -> bool:
        path = self.resolve(relative)
        try:
            await aiofiles.os.stat(path)
            return True
        except (FileNotFoundError, PermissionError):
            return False

    async def delete(self, relative: str | Path) -> None:
        path = self.resolve(relative)
        if path.is_file():
            await aiofiles.os.remove(path)
            logger.debug("Deleted %s", path)

    async def list_dir(self, relative: str | Path = ".") -> list[str]:
        """Return a list of file/folder names in a directory (non-recursive)."""
        path = self.resolve(relative)
        try:
            return await aiofiles.os.listdir(path)
        except (FileNotFoundError, NotADirectoryError):
            return []

    async def walk_markdown(self, relative: str | Path = ".") -> list[Path]:
        """Find all .md files recursively in a directory."""
        root = self.resolve(relative)
        results: list[Path] = []
        for dirpath, _, filenames in os.walk(root):
            for name in filenames:
                if name.endswith(".md"):
                    results.append(Path(dirpath) / name)
        return results

    # Hidden and unnecessary files/folders are excluded
    _SKIP_NAMES = frozenset({".git", ".gitkeep", ".DS_Store", "__pycache__", "node_modules"})
    _SKIP_PREFIXES = (".", "__")

    async def walk_all_files(self, relative: str | Path = ".") -> list[Path]:
        """Find all files (all types) recursively, skipping hidden files/folders."""
        root = self.resolve(relative)
        results: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(root):
            # Exclude hidden folders so os.walk does not descend into them
            dirnames[:] = [
                d for d in dirnames
                if d not in self._SKIP_NAMES and not d.startswith(".")
            ]
            for name in filenames:
                if name in self._SKIP_NAMES:
                    continue
                if name.startswith("."):
                    continue
                results.append(Path(dirpath) / name)
        return results


# ── Standalone helpers (no FileRepository needed) ─────────────────────────────

async def read_text_file(path: Path, encoding: str = DEFAULT_ENCODING) -> str:
    async with aiofiles.open(path, "r", encoding=encoding) as f:
        return await f.read()


async def write_text_file(
    path: Path, content: str, encoding: str = DEFAULT_ENCODING
) -> None:
    await aiofiles.os.makedirs(path.parent, exist_ok=True)
    async with aiofiles.open(path, "w", encoding=encoding) as f:
        await f.write(content)
