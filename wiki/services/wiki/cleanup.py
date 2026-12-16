"""
Wiki: Cleanup — clean up wikilinks and the index when a source/page is deleted.

Ported from TypeScript llm_wiki src/lib/wiki-cleanup.ts.

Fixes 2 bugs in the old inline delete logic:
  Bug A (false NEGATIVE): Stale refs were left behind because case-insensitive slug matching
        did not match title-form wikilinks. E.g. deleting 'kv-cache.md' while [[KV Cache]] remained.
  Bug B (false POSITIVE): Substring matching mistakenly deleted other wikilinks.
        E.g. deleting 'ai.md' also deleted [[OpenAI]], [[Constitutional AI]], [[AI Safety]].

Fix: structural wikilink parsing + normalized-string comparison,
     with BOTH slug AND title for each deleted page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


# ── Types ─────────────────────────────────────────────────────────────────────

@dataclass
class DeletedPageInfo:
    """Info about a deleted page (not only source-pruned)."""
    slug: str    # path slug, e.g. "kv-cache" from "wiki/concepts/kv-cache.md"
    title: str   # frontmatter title, e.g. "KV Cache". Empty if unknown.


# ── Normalize ─────────────────────────────────────────────────────────────────

def normalize_key(s: str) -> str:
    """
    Normalize a label to a case-insensitive, space/hyphen/underscore-insensitive form.

    VD: "KV Cache" → "kvcache", "kv-cache" → "kvcache", "kv_cache" → "kvcache"
    Does not strip punctuation — [[Hello, World]] and [[Hello World]] remain different.
    """
    return re.sub(r"[\s\-_]+", "", s).lower()


# ── Build deleted keys ────────────────────────────────────────────────────────

def build_deleted_keys(infos: list[DeletedPageInfo]) -> set[str]:
    """
    Build a lookup set of normalized keys for a batch of deletions.
    The set contains BOTH slug-form AND title-form to match wikilinks however they are written.
    """
    keys: set[str] = set()
    for info in infos:
        if info.slug:
            keys.add(normalize_key(info.slug))
        if info.title:
            keys.add(normalize_key(info.title))
    return keys


# ── Extract frontmatter title ─────────────────────────────────────────────────

def extract_frontmatter_title(content: str) -> str:
    """
    Extract the `title:` value from YAML frontmatter.
    Returns an empty string if not found.

    Supports: title: KV Cache / title: "KV Cache" / title: 'KV Cache'
    """
    m = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", content, re.MULTILINE)
    return m.group(1).strip() if m else ""


# ── Clean index listing ───────────────────────────────────────────────────────

# List items starting with a wikilink: "- [[Target]] description" / "* [[T|D]]"
_INDEX_ENTRY_RE = re.compile(r"^\s*[-*]\s*\[\[([^\]|]+?)(?:\|[^\]]+)?\]\]")


def clean_index_listing(text: str, deleted_keys: set[str]) -> str:
    """
    Remove list-item lines from the index file when the primary wikilink points to a deleted page.
    All other lines (headers, prose, frontmatter, blank lines, list items whose primary
    is not deleted) are kept as-is.

    No fuzzy substring matching → [[OpenAI]] is safe when deleting "ai".
    """
    if not deleted_keys:
        return text
    lines = text.split("\n")
    result = []
    for line in lines:
        m = _INDEX_ENTRY_RE.match(line)
        if m and normalize_key(m.group(1).strip()) in deleted_keys:
            continue   # Drop this line
        result.append(line)
    return "\n".join(result)


# ── Strip deleted wikilinks ───────────────────────────────────────────────────

_WIKILINK_RE = re.compile(r"\[\[([^\]|]+?)(?:\|([^\]]+))?\]\]")


def strip_deleted_wikilinks(text: str, deleted_keys: set[str]) -> str:
    """
    Replace wikilinks pointing to deleted pages with plain text, keeping surviving links.

      [[deleted]]         → deleted
      [[deleted|display]] → display
      [[kept]]            → [[kept]] (unchanged)
    """
    if not deleted_keys:
        return text

    def _replace(match: re.Match) -> str:
        target = match.group(1)
        display = match.group(2)
        if normalize_key(target.strip()) in deleted_keys:
            return display if display else target
        return match.group(0)

    return _WIKILINK_RE.sub(_replace, text)


# ── High-level cleanup helper ─────────────────────────────────────────────────

async def cleanup_wiki_after_delete(
    deleted_infos: list[DeletedPageInfo],
    project_path,
) -> dict:
    """
    After deleting pages, clean up the remaining wiki files:
      1. wiki/index.md — remove stale list entries
      2. wiki/overview.md — strip wikilinks to plain text
      3. wiki/log.md — do not modify (history)

    Args:
        deleted_infos: List of deleted pages
        project_path:  pathlib.Path to the project root

    Returns:
        dict with "cleaned_files" (list) and "errors" (list)
    """
    from pathlib import Path
    import asyncio

    project_path = Path(project_path)
    wiki_dir = project_path / "wiki"
    deleted_keys = build_deleted_keys(deleted_infos)

    if not deleted_keys:
        return {"cleaned_files": [], "errors": []}

    cleaned: list[str] = []
    errors: list[str] = []

    # 1. wiki/index.md
    index_path = wiki_dir / "index.md"
    if index_path.exists():
        try:
            content = index_path.read_text(encoding="utf-8")
            cleaned_content = clean_index_listing(content, deleted_keys)
            if cleaned_content != content:
                index_path.write_text(cleaned_content, encoding="utf-8")
                cleaned.append("wiki/index.md")
        except Exception as e:
            errors.append(f"wiki/index.md: {e}")

    # 2. wiki/overview.md
    overview_path = wiki_dir / "overview.md"
    if overview_path.exists():
        try:
            content = overview_path.read_text(encoding="utf-8")
            cleaned_content = strip_deleted_wikilinks(content, deleted_keys)
            if cleaned_content != content:
                overview_path.write_text(cleaned_content, encoding="utf-8")
                cleaned.append("wiki/overview.md")
        except Exception as e:
            errors.append(f"wiki/overview.md: {e}")

    return {"cleaned_files": cleaned, "errors": errors}
