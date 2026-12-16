"""
Ingest: FILE block parser — parse LLM stage2 output into (path, content) pairs.

The LLM is asked to emit wiki pages in the format:

    ---FILE: wiki/foo/bar.md---
    # Bar
    content...
    ---END FILE---

Ported from TypeScript llm_wiki src/services/ingest/ingest-parser.ts.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ...utils.path_utils import is_safe_ingest_path, normalize_path

logger = logging.getLogger(__name__)

# Match ---FILE: path--- (case-insensitive, optional spaces)
_OPENER_RE = re.compile(r"^---\s*FILE:\s*(.+?)\s*---\s*$", re.IGNORECASE)
_CLOSER_RE = re.compile(r"^---\s*END\s+FILE\s*---\s*$", re.IGNORECASE)


@dataclass
class ParsedFile:
    path: str       # normalized relative path
    content: str    # raw markdown content


def parse_file_blocks(text: str, project_root=None) -> list[ParsedFile]:
    """
    Parse FILE blocks from LLM output.

    Args:
        text:         Full LLM output text containing FILE blocks.
        project_root: If provided, validate that the path is under the wiki/ subdirectory.

    Returns:
        List of ParsedFile, skipping blocks with invalid paths.
    """
    results: list[ParsedFile] = []
    current_path: str | None = None
    current_lines: list[str] = []

    for line in text.splitlines():
        opener_match = _OPENER_RE.match(line)
        closer_match = _CLOSER_RE.match(line)

        if opener_match:
            # If already inside another block → drop that block (malformed)
            current_path = opener_match.group(1).strip()
            current_lines = []

        elif closer_match:
            if current_path is not None:
                normalized = normalize_path(current_path)
                content = "\n".join(current_lines).rstrip()
                if is_safe_ingest_path(normalized, project_root):
                    results.append(ParsedFile(path=normalized, content=content))
                current_path = None
                current_lines = []

        elif current_path is not None:
            current_lines.append(line)

    # Unclosed final block → LLM output was truncated; still keep the content we have
    # instead of dropping it entirely (incomplete content is still better than empty).
    if current_path is not None and current_lines:
        normalized = normalize_path(current_path)
        content = "\n".join(current_lines).rstrip()
        if is_safe_ingest_path(normalized, project_root) and content:
            results.append(ParsedFile(path=normalized, content=content))
            logger.warning(
                "parse_file_blocks: block '%s' has no ---END FILE--- (LLM output truncated). "
                "Saved %d chars of existing content.",
                normalized, len(content),
            )

    return results


def has_file_blocks(text: str) -> bool:
    """Quick check whether the text contains FILE blocks."""
    return bool(_OPENER_RE.search(text, re.MULTILINE))  # type: ignore[call-overload]
