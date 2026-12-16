"""
Utils: Path helpers — normalize, validate, resolve.

Ported from TypeScript llm_wiki src/utils/path-utils.ts, with security improvements.
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_SEGMENTS = frozenset({".", ".."})


def normalize_path(path: str) -> str:
    """
    Normalize a path: forward slashes, strip trailing slash, strip leading slash.

    >>> normalize_path("/wiki/foo/bar/")
    'wiki/foo/bar'
    """
    p = path.strip().replace("\\", "/")
    p = re.sub(r"/+", "/", p)
    p = p.strip("/")
    return p


def is_safe_ingest_path(path: str, project_root: Path | None = None) -> bool:
    """
    Check whether a path is safe to ingest.

    Rules (ported from TypeScript isSafeIngestPath):
    1. No control characters
    2. No '..', '.', or absolute paths
    3. No query strings or fragments
    4. Accept only .md / .txt / .mdx files
    5. If project_root is provided: the target must be under the wiki/ subdirectory

    Returns True if the path is safe.
    """
    if not path or not path.strip():
        return False

    normalized = normalize_path(path)

    # Control characters
    if _CONTROL_CHARS_RE.search(normalized):
        return False

    # Absolute path
    if normalized.startswith("/"):
        return False

    # URL-like
    if "?" in normalized or "#" in normalized:
        return False

    # Null bytes
    if "\x00" in normalized:
        return False

    # Path traversal: any segment is '..' or '.'
    parts = PurePosixPath(normalized).parts
    for segment in parts:
        if segment in _UNSAFE_SEGMENTS:
            return False

    # Extension whitelist
    ext = Path(normalized).suffix.lower()
    if ext not in {".md", ".mdx", ".txt"}:
        return False

    # Must reside within wiki/ subdirectory if project_root given
    if project_root is not None:
        target = (project_root / "wiki" / normalized).resolve()
        wiki_dir = (project_root / "wiki").resolve()
        if not str(target).startswith(str(wiki_dir)):
            return False

    return True


def get_file_stem(path: str) -> str:
    """Return the filename without extension.

    >>> get_file_stem("wiki/foo/bar.md")
    'bar'
    """
    return Path(path).stem


def get_relative_path(absolute: Path, base: Path) -> str:
    """Return the relative path from an absolute path against base.

    Raises ValueError if the absolute path is not inside base.
    """
    return absolute.resolve().relative_to(base.resolve()).as_posix()


def page_id_from_path(path: str, project_path: Path) -> str:
    """
    Create a stable page_id from a relative path in the project.

    Usually used as the ChromaDB document ID and cache key.
    """
    normalized = normalize_path(path)
    return f"{project_path.name}::{normalized}"
