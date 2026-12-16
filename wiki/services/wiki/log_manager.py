"""
Wiki: Log Manager — automatically update wiki/log.md and wiki/index.md after each operation.

Theo claude-obsidian WIKI.md spec:
- wiki/log.md: append-only, new entries at the TOP of the file
- wiki/index.md: master catalog, update the Sources and Pages sections when new pages appear
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

_LOG_PATH = "wiki/log.md"
_INDEX_PATH = "wiki/index.md"

_LOG_HEADER = """\
---
type: meta
title: "Wiki Log"
---

# Wiki Log

"""


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ── Log.md ─────────────────────────────────────────────────────────────────────

def _build_log_entry(
    operation: str,
    title: str,
    source_path: str | None,
    created_pages: list[str],
    updated_pages: list[str],
    key_insight: str = "",
) -> str:
    """Create a log entry in the claude-obsidian format."""
    date = _today()
    lines = [f"## [{date}] {operation} | {title}"]
    if source_path:
        lines.append(f"- Source: `{source_path}`")
    if created_pages:
        wikilinks = ", ".join(f"[[{Path(p).stem}]]" for p in created_pages)
        lines.append(f"- Pages created: {wikilinks}")
    if updated_pages:
        wikilinks = ", ".join(f"[[{Path(p).stem}]]" for p in updated_pages)
        lines.append(f"- Pages updated: {wikilinks}")
    if key_insight:
        lines.append(f"- Key insight: {key_insight}")
    lines.append("")
    return "\n".join(lines)


async def append_log_entry(
    project_path: Path,
    operation: str,
    title: str,
    source_path: str | None = None,
    created_pages: list[str] | None = None,
    updated_pages: list[str] | None = None,
    key_insight: str = "",
) -> None:
    """
    Add a new entry to the TOP of wiki/log.md (append-only, newest first).

    Args:
        project_path:  Absolute path to the project root
        operation:     "ingest" | "research" | "save" | "fold"
        title:         Short name of the operation
        source_path:   Path to the source file (if any)
        created_pages: List of newly created wiki page paths
        updated_pages: List of just-updated wiki page paths
        key_insight:   One sentence summarizing the main insight
    """
    log_file = project_path / _LOG_PATH
    log_file.parent.mkdir(parents=True, exist_ok=True)

    new_entry = _build_log_entry(
        operation=operation,
        title=title,
        source_path=source_path,
        created_pages=created_pages or [],
        updated_pages=updated_pages or [],
        key_insight=key_insight,
    )

    try:
        if log_file.exists():
            existing = log_file.read_text(encoding="utf-8")
            # Find the position after the header section (after the "# Wiki Log" line)
            header_match = re.search(r"(^#\s+Wiki Log\s*\n)", existing, re.MULTILINE)
            if header_match:
                insert_pos = header_match.end()
                new_content = (
                    existing[:insert_pos]
                    + "\n"
                    + new_entry
                    + existing[insert_pos:]
                )
            else:
                # No header — add to the top of the file
                new_content = new_entry + "\n" + existing
        else:
            new_content = _LOG_HEADER + "\n" + new_entry

        log_file.write_text(new_content, encoding="utf-8")
        logger.info("Log updated: %s | %s", operation, title)
    except Exception as e:
        logger.warning("Could not update log.md: %s", e)


# ── Index.md ───────────────────────────────────────────────────────────────────

_INDEX_HEADER = """\
---
type: meta
title: "Wiki Index"
updated: {date}
---

# Wiki Index

## Sources

## Pages

"""

_PAGES_SECTION_RE = re.compile(r"(^## Pages\s*\n)", re.MULTILINE)
_SOURCES_SECTION_RE = re.compile(r"(^## Sources\s*\n)", re.MULTILINE)


async def update_index(
    project_path: Path,
    new_pages: list[str],
    source_path: str | None = None,
) -> None:
    """
    Update wiki/index.md:
    - Add the source to the ## Sources section (if any)
    - Add new pages to the ## Pages section

    Args:
        project_path: Absolute path to the project root
        new_pages:    List of paths of newly created wiki pages (relative to project)
        source_path:  Path to the just-ingested source file (if any)
    """
    index_file = project_path / _INDEX_PATH
    index_file.parent.mkdir(parents=True, exist_ok=True)

    try:
        if index_file.exists():
            content = index_file.read_text(encoding="utf-8")
        else:
            content = _INDEX_HEADER.format(date=_today())

        # Update ## Sources
        if source_path:
            source_stem = Path(source_path).stem
            source_entry = f"- [[{source_stem}]] — ingested {_today()}\n"
            m = _SOURCES_SECTION_RE.search(content)
            if m:
                content = content[: m.end()] + source_entry + content[m.end() :]

        # Update ## Pages
        if new_pages:
            pages_entries = ""
            for p in new_pages:
                # Save the full relative path (not just the stem) for easy navigation
                # Example: wiki/rag/naive-rag.md → [[rag/naive-rag|naive-rag]]
                rel = Path(p)
                # Strip the "wiki/" prefix to make the path shorter in the wiki-link
                try:
                    link_path = rel.relative_to("wiki").with_suffix("").as_posix()
                except ValueError:
                    link_path = rel.with_suffix("").as_posix()
                stem = rel.stem
                # Format: [[rag/naive-rag|naive-rag]] — clickable, shows the short name
                pages_entries += f"- [[{link_path}|{stem}]]\n"
            m = _PAGES_SECTION_RE.search(content)
            if m:
                content = content[: m.end()] + pages_entries + content[m.end() :]

        # Update the updated date in frontmatter
        content = re.sub(
            r"(^updated:\s*).*$",
            rf"\g<1>{_today()}",
            content,
            count=1,
            flags=re.MULTILINE,
        )

        index_file.write_text(content, encoding="utf-8")
        logger.info("Index updated: +%d pages", len(new_pages))
    except Exception as e:
        logger.warning("Could not update index.md: %s", e)
