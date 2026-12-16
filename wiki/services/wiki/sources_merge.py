"""
Wiki: Sources Merge — merge `sources:` frontmatter when re-ingesting an existing page.

Ported from TypeScript llm_wiki src/lib/sources-merge.ts.

Problem:
  The Stage-2 prompt asks the LLM to emit `sources: ["current-source.md"]` — only 1 source.
  Naively writing this overwrites the sources array down to 1 element on each re-ingest,
  losing the history of previous sources. Source-delete logic then misinterprets it and
  deletes the page even though the content is still needed.

Solution:
  Before writing, read the old file (if any), parse sources, union old+new, rewrite frontmatter.
"""
from __future__ import annotations

import re


# ── Parse ───────────────────────────────────────────────────────────────────

def parse_sources(content: str) -> list[str]:
    """
    Extract `sources: [...]` from YAML frontmatter.
    Supports both forms: inline `sources: ["a", "b"]` and a multi-line list.

    Returns:
        List of sources, empty if not found.
    """
    fm_match = re.match(r"^---\n([\s\S]*?)\n---", content)
    fm = fm_match.group(1) if fm_match else content

    # Multi-line YAML list: sources:\n  - "a.md"\n  - b.md
    multi = re.search(r"^sources:\s*\n((?:[ \t]+-\s+.+\n?)+)", fm, re.MULTILINE)
    if multi:
        out: list[str] = []
        for line in multi.group(1).split("\n"):
            m = re.match(r"""^\s+-\s+["']?(.+?)["']?\s*$""", line)
            if m and m.group(1):
                out.append(m.group(1).strip())
        return out

    # Inline: sources: ["a.md", "b.md"] or sources: [a.md]
    inline = re.search(r"^sources:\s*\[([^\]]*)\]", fm, re.MULTILINE)
    if not inline:
        return []
    body = inline.group(1).strip()
    if not body:
        return []
    return [
        s.strip().strip("\"'")
        for s in body.split(",")
        if s.strip().strip("\"'")
    ]


# ── Write ────────────────────────────────────────────────────────────────────

def write_sources(content: str, sources: list[str]) -> str:
    """
    Rewrite the `sources:` field in frontmatter to the inline form.
    If there is no frontmatter → return the content untouched.
    If there is no `sources:` field → append it to the end of the frontmatter.
    """
    fm_match = re.match(r"^(---\n)([\s\S]*?)(\n---)", content)
    if not fm_match:
        return content

    open_delim = fm_match.group(1)
    fm_body = fm_match.group(2)
    close_delim = fm_match.group(3)
    rest = content[fm_match.end():]

    serialized = ", ".join(f'"{s}"' for s in sources)
    new_line = f"sources: [{serialized}]"

    # Replace inline form in-place
    if re.search(r"^sources:\s*\[[^\]]*\]", fm_body, re.MULTILINE):
        rewritten = re.sub(r"^sources:\s*\[[^\]]*\]", new_line, fm_body, flags=re.MULTILINE)
        return f"{open_delim}{rewritten}{close_delim}{rest}"

    # Replace multi-line form
    if re.search(r"^sources:\s*\n(?:[ \t]+-\s+.+\n?)+", fm_body, re.MULTILINE):
        rewritten = re.sub(
            r"^sources:\s*\n(?:[ \t]+-\s+.+\n?)+",
            new_line + "\n",
            fm_body,
            flags=re.MULTILINE,
        )
        return f"{open_delim}{rewritten}{close_delim}{rest}"

    # No sources field → append at end of frontmatter
    rewritten = f"{fm_body}\n{new_line}"
    return f"{open_delim}{rewritten}{close_delim}{rest}"


# ── Merge ────────────────────────────────────────────────────────────────────

def merge_sources_lists(existing: list[str], incoming: list[str]) -> list[str]:
    """
    Union the two sources lists, case-insensitive dedup.
    Keep order: existing first, new incoming appended after.
    """
    seen: set[str] = set()
    out: list[str] = []
    for s in [*existing, *incoming]:
        key = s.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def merge_sources_into_content(new_content: str, existing_content: str) -> str:
    """
    Main entry point: merge sources from existing_content into new_content.

    Args:
        new_content:      Content the LLM just emitted (has a sources array containing the current source)
        existing_content: Content of the existing file on disk (may have multiple sources)

    Returns:
        new_content with the merged sources array.
    """
    new_sources = parse_sources(new_content)
    existing_sources = parse_sources(existing_content)
    merged = merge_sources_lists(existing_sources, new_sources)

    if merged == new_sources:
        return new_content   # unchanged

    return write_sources(new_content, merged)
