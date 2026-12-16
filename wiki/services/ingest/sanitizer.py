"""
Ingest: Content sanitizer — sanitize content before sending to the LLM and before saving to a file.

Ported from TypeScript llm_wiki src/services/ingest/ingest-sanitizer.ts.
"""
from __future__ import annotations

import re

# Control chars except tab (0x09), LF (0x0a), CR (0x0d)
_BINARY_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Null bytes
_NULL_RE = re.compile(r"\x00")

# FILE block marker lines that the LLM sometimes echoes into content (with or without a trailing ---)
# e.g. "---FILE: wiki/foo.md---" or "---FILE: wiki/foo.md" or "---END FILE---"
_FILE_MARKER_LINE_RE = re.compile(r"^-{3,}\s*(?:FILE:|END\s+FILE).*$", re.IGNORECASE)

# Max size sent to the LLM (chars): ~64K is safe for most context windows
MAX_INGEST_CHARS = 64_000

# Max file size in bytes to read (10MB)
MAX_FILE_BYTES = 10 * 1024 * 1024


def looks_like_binary(content: bytes) -> bool:
    """Heuristic: the file is binary if null bytes make up > 1% of the first 8KB."""
    sample = content[:8192]
    null_count = sample.count(b"\x00")
    return null_count > len(sample) * 0.01


def sanitize_ingest_content(content: str) -> str:
    """
    Sanitize raw text content before feeding it into the ingest pipeline.

    1. Strip binary control chars (keep tab/LF/CR)
    2. Strip null bytes
    3. Truncate if too long

    Does not change the meaning of the Markdown content.
    """
    # Strip binary control chars
    content = _NULL_RE.sub("", content)
    content = _BINARY_CONTROL_RE.sub("", content)

    # Truncate
    if len(content) > MAX_INGEST_CHARS:
        content = content[:MAX_INGEST_CHARS]
        # Cut at a complete line
        last_newline = content.rfind("\n")
        if last_newline > 0:
            content = content[:last_newline]
        content += "\n\n[...content truncated because it is too long...]"

    return content


def sanitize_wiki_page_content(content: str) -> str:
    """
    Sanitize wiki page content before saving to disk.

    Lighter than sanitize_ingest_content: only strips null bytes and
    genuinely dangerous control chars. Preserves the Markdown structure.
    Also filters FILE block marker lines mistakenly echoed into content by the LLM.
    """
    content = _NULL_RE.sub("", content)
    content = _BINARY_CONTROL_RE.sub("", content)
    # Filter lines that are FILE block markers (artifacts from the LLM repeating opener/closer in content)
    lines = [ln for ln in content.split("\n") if not _FILE_MARKER_LINE_RE.match(ln)]
    return "\n".join(lines)
