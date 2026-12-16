"""
Embedding: Markdown-aware chunker — ported from TypeScript llm_wiki src/services/embedding/chunker.ts.

Features:
- Never splits inside a code fence (```) or table
- Carry heading_path breadcrumb (H1 > H2 > H3)
- Strip YAML frontmatter before chunking
- Overlap between chunks to avoid losing context at boundaries
- Merge tiny chunks (< min_chars)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_FRONTMATTER_RE = re.compile(r"^---\s*\n.*?\n---\s*\n", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_CODE_FENCE_RE = re.compile(r"^```")
_TABLE_BORDER_RE = re.compile(r"^\|")

DEFAULT_CHUNK_CHARS = 1200
DEFAULT_OVERLAP_CHARS = 200
DEFAULT_MIN_CHARS = 100


@dataclass
class Chunk:
    text: str
    heading_path: str = ""    # e.g. "Installation > Requirements"
    chunk_index: int = 0


def _strip_frontmatter(content: str) -> str:
    return _FRONTMATTER_RE.sub("", content, count=1).lstrip()


def chunk_markdown(
    content: str,
    chunk_chars: int = DEFAULT_CHUNK_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
    min_chars: int = DEFAULT_MIN_CHARS,
) -> list[Chunk]:
    """
    Split markdown content into pieces suitable for embedding.

    Args:
        content:      Raw markdown (may contain frontmatter).
        chunk_chars:  Target chars per chunk.
        overlap_chars: Overlap chars between chunks.
        min_chars:    Min chars for a chunk to stand alone. Smaller → merge with the previous one.

    Returns:
        List of Chunk with text and heading_path.
    """
    text = _strip_frontmatter(content)
    lines = text.split("\n")

    # State machine
    heading_stack: list[str] = []   # [h1, h2, h3...]
    in_code_fence = False
    in_table = False

    # Accumulate "sections" - each section = consecutive lines under a heading
    sections: list[tuple[str, list[str]]] = []  # (heading_path, lines)
    current_heading_path = ""
    current_lines: list[str] = []

    def flush_section() -> None:
        if current_lines:
            sections.append((current_heading_path, list(current_lines)))

    for line in lines:
        # Track code fence
        if _CODE_FENCE_RE.match(line):
            in_code_fence = not in_code_fence

        if not in_code_fence:
            # Track table
            if _TABLE_BORDER_RE.match(line.strip()):
                in_table = True
            elif in_table and not line.strip().startswith("|"):
                in_table = False

            # Detect headings (only outside code fence/table)
            if not in_table:
                hm = _HEADING_RE.match(line)
                if hm:
                    level = len(hm.group(1))
                    title = hm.group(2).strip()
                    flush_section()
                    current_lines = [line]
                    heading_stack = heading_stack[: level - 1] + [title]
                    current_heading_path = " > ".join(heading_stack)
                    continue

        current_lines.append(line)

    flush_section()

    # Convert sections → chunks (split large sections, merge small ones)
    raw_chunks: list[Chunk] = []
    chunk_idx = 0

    for heading_path, sect_lines in sections:
        sect_text = "\n".join(sect_lines).strip()
        if not sect_text:
            continue

        if len(sect_text) <= chunk_chars:
            raw_chunks.append(Chunk(text=sect_text, heading_path=heading_path, chunk_index=chunk_idx))
            chunk_idx += 1
        else:
            # Split large section at paragraph boundaries
            paragraphs = re.split(r"\n\n+", sect_text)
            current_buf: list[str] = []
            current_len = 0

            for para in paragraphs:
                if current_len + len(para) > chunk_chars and current_buf:
                    # Emit current buffer
                    chunk_text = "\n\n".join(current_buf)
                    raw_chunks.append(Chunk(text=chunk_text, heading_path=heading_path, chunk_index=chunk_idx))
                    chunk_idx += 1
                    # Overlap: keep last paragraph
                    if overlap_chars > 0 and current_buf:
                        last = current_buf[-1]
                        current_buf = [last[-overlap_chars:]] if len(last) > overlap_chars else [last]
                        current_len = len(current_buf[0])
                    else:
                        current_buf = []
                        current_len = 0
                current_buf.append(para)
                current_len += len(para)

            if current_buf:
                raw_chunks.append(
                    Chunk(text="\n\n".join(current_buf), heading_path=heading_path, chunk_index=chunk_idx)
                )
                chunk_idx += 1

    # Merge tiny chunks
    merged: list[Chunk] = []
    for chunk in raw_chunks:
        if merged and len(chunk.text) < min_chars:
            # Append to previous
            prev = merged[-1]
            merged[-1] = Chunk(
                text=prev.text + "\n\n" + chunk.text,
                heading_path=prev.heading_path,
                chunk_index=prev.chunk_index,
            )
        else:
            merged.append(chunk)

    # Re-index
    for i, c in enumerate(merged):
        merged[i] = Chunk(text=c.text, heading_path=c.heading_path, chunk_index=i)

    return merged
