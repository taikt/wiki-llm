"""
Wiki: Linter — structural + semantic lint cho wiki pages.

Structural lint (rule-based, no LLM needed):
  - orphan: page is not linked from any page
  - broken-link: wikilink points to a nonexistent page
  - no-outlinks: page has no outbound wikilinks
  - frontmatter-gap: missing required fields in frontmatter (type, status, tags)
  - empty-section: heading has empty content beneath it
  - missing-crossref: an entity/concept name is mentioned but has no wikilink
  - stale-index: wiki/index.md contains an entry pointing to a nonexistent page

Semantic lint (LLM-based):
  - Content too short / insufficient
  - Title and content do not match
  - Poor structure

Ported from TypeScript llm_wiki src/services/wiki/lint.ts.
Adds 4 new check types per the claude-obsidian wiki-lint skill.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from ...domain.models import LintResult

logger = logging.getLogger(__name__)

_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")

# Required frontmatter fields per the claude-obsidian spec
_REQUIRED_FM_FIELDS = {"type", "status", "tags"}

# Common entity names used to detect missing crossref (word boundary, 3+ chars)
_CAPITALIZED_TERM_RE = re.compile(r"\b([A-Z][a-zA-Z0-9]{2,}(?:\s[A-Z][a-zA-Z0-9]{2,})*)\b")

# Heading regex
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

_SEMANTIC_SYSTEM = """\
You are a wiki quality reviewer. Check the given wiki page for quality issues.

Return a JSON array of issues, each with:
  {"type": "semantic", "severity": "warning"|"info", "detail": "description"}

Check for:
- Content too short or lacking substance
- Title doesn't match content
- Missing key sections (for technical docs: overview, usage, examples)
- Redundant or inconsistent information

Return [] if no issues. Return ONLY valid JSON, no explanation."""


def _check_frontmatter_gaps(
    pages: list[dict],
) -> list[LintResult]:
    """
    Check for missing required frontmatter fields.
    Each page dict must have a "frontmatter" (dict) key in addition to "path" and "content".
    """
    results: list[LintResult] = []
    for page in pages:
        fm = page.get("frontmatter", {})
        if not isinstance(fm, dict):
            fm = {}
        missing = _REQUIRED_FM_FIELDS - fm.keys()
        if missing:
            results.append(
                LintResult(
                    type="frontmatter-gap",
                    severity="warning",
                    page=page["path"],
                    detail=(
                        f"Missing frontmatter fields: {', '.join(sorted(missing))}. "
                        "Add type, status, tags to the YAML frontmatter."
                    ),
                )
            )
    return results


def _check_empty_sections(pages: list[dict]) -> list[LintResult]:
    """
    Check for headings with empty content or only sub-headings beneath them.
    """
    results: list[LintResult] = []
    for page in pages:
        content = page.get("content", "")
        lines = content.splitlines()
        for i, line in enumerate(lines):
            m = _HEADING_RE.match(line)
            if not m:
                continue
            level = len(m.group(1))
            # Get content from this heading to the next same-or-higher-level heading
            body_lines = []
            for j in range(i + 1, len(lines)):
                nxt = _HEADING_RE.match(lines[j])
                if nxt and len(nxt.group(1)) <= level:
                    break
                body_lines.append(lines[j])
            body = "\n".join(body_lines).strip()
            # Count as empty only if there is no real text (skip sub-headings)
            body_no_headings = re.sub(r"^#{1,6}\s+.+$", "", body, flags=re.MULTILINE).strip()
            if not body_no_headings:
                results.append(
                    LintResult(
                        type="empty-section",
                        severity="info",
                        page=page["path"],
                        detail=f"Section '{m.group(2).strip()}' has no content.",
                    )
                )
    return results


def _check_missing_crossrefs(pages: list[dict]) -> list[LintResult]:
    """
    Check capitalized names (terms, proper nouns) that are mentioned but have no wikilink.
    Only warn when a term is mentioned ≥2 times in the same page and a matching page exists in the project.
    """
    # Build the set of names from all pages (using stem)
    page_stems: set[str] = set()
    for page in pages:
        stem = Path(page["path"]).stem.lower().replace("-", " ").replace("_", " ")
        page_stems.add(stem)

    results: list[LintResult] = []
    for page in pages:
        content = page.get("content", "")
        # Set of existing wikilinks
        existing_links = {m.group(1).lower() for m in _WIKILINK_RE.finditer(content)}
        # Count capitalized terms
        term_counts: dict[str, int] = {}
        for m in _CAPITALIZED_TERM_RE.finditer(content):
            term = m.group(1)
            # Skip common (short) single words and section headings
            if len(term.split()) == 1 and len(term) < 6:
                continue
            term_counts[term] = term_counts.get(term, 0) + 1

        for term, count in term_counts.items():
            if count < 2:
                continue
            term_lower = term.lower()
            # Already has a wikilink → OK
            if any(term_lower in lk or lk in term_lower for lk in existing_links):
                continue
            # Matching page exists → suggest crossref
            term_slug = term_lower.replace(" ", "-")
            if term_lower in page_stems or term_slug in page_stems:
                results.append(
                    LintResult(
                        type="missing-crossref",
                        severity="info",
                        page=page["path"],
                        detail=(
                            f"'{term}' is mentioned {count} times but has no [[wikilink]]. "
                            "Consider adding [[{term}]] to create a cross-reference."
                        ),
                    )
                )
    return results


def _check_stale_index(pages: list[dict]) -> list[LintResult]:
    """
    Check that wiki/index.md has no wikilinks pointing to nonexistent pages.
    """
    index_page = next(
        (p for p in pages if p["path"] in {"wiki/index.md", "index.md"}), None
    )
    if not index_page:
        return []

    all_paths = {p["path"] for p in pages}
    results: list[LintResult] = []
    content = index_page.get("content", "")
    for m in _WIKILINK_RE.finditer(content):
        target = m.group(1).strip()
        if not _find_matching_path(target, all_paths):
            results.append(
                LintResult(
                    type="stale-index",
                    severity="warning",
                    page=index_page["path"],
                    detail=(
                        f"wiki/index.md references [[{target}]] but the page does not exist. "
                        "Update or remove this entry."
                    ),
                )
            )
    return results


def run_structural_lint(
    pages: list[dict],
) -> list[LintResult]:
    """
    Structural lint for all pages in the project.

    Args:
        pages: List of {"path": str, "content": str, "frontmatter": dict (optional)}

    Returns:
        List LintResult
    """
    all_paths = {p["path"] for p in pages}
    # Set of linked paths
    linked_to: dict[str, set[str]] = {p["path"]: set() for p in pages}
    outlinks: dict[str, set[str]] = {}

    # Parse wikilinks from all pages
    for page in pages:
        path = page["path"]
        content = page["content"]
        links: set[str] = set()
        for m in _WIKILINK_RE.finditer(content):
            target = m.group(1).strip()
            links.add(target)

        outlinks[path] = links
        for target in links:
            # Resolve target → find a matching path
            matched = _find_matching_path(target, all_paths)
            if matched:
                linked_to.setdefault(matched, set()).add(path)

    results: list[LintResult] = []

    # Root-level checks (per-page)
    for page in pages:
        path = page["path"]

        # Orphan (not linked from anywhere)
        incomers = linked_to.get(path, set())
        if not incomers and path not in {"wiki/index.md", "wiki/README.md"}:
            results.append(
                LintResult(
                    type="orphan",
                    severity="warning",
                    page=path,
                    detail=f"Page '{path}' is not linked from any page.",
                )
            )

        # Broken links (outlinks to nonexistent pages)
        for target in outlinks.get(path, set()):
            if not _find_matching_path(target, all_paths):
                results.append(
                    LintResult(
                        type="broken-link",
                        severity="warning",
                        page=path,
                        detail=f"Broken wikilink: [[{target}]] not found in project.",
                    )
                )

        # No outlinks
        if not outlinks.get(path):
            results.append(
                LintResult(
                    type="no-outlinks",
                    severity="info",
                    page=path,
                    detail=f"Page '{path}' has no outbound wikilinks.",
                )
            )

    # Extended checks (claude-obsidian style)
    results.extend(_check_frontmatter_gaps(pages))
    results.extend(_check_empty_sections(pages))
    results.extend(_check_missing_crossrefs(pages))
    results.extend(_check_stale_index(pages))

    return results


def _find_matching_path(target: str, all_paths: set[str]) -> str | None:
    """
    Find a path matching a wikilink target (fuzzy: slug, stem, case-insensitive).
    """
    # Exact match
    if target in all_paths:
        return target

    # Try wiki/target.md
    candidates = [
        f"wiki/{target}.md",
        f"wiki/{target.lower()}.md",
        f"wiki/{target.lower().replace(' ', '-')}.md",
    ]
    for c in candidates:
        if c in all_paths:
            return c

    # Stem match
    target_stem = Path(target).stem.lower().replace(" ", "-").replace("_", "-")
    for p in all_paths:
        if Path(p).stem.lower().replace("_", "-") == target_stem:
            return p

    return None


async def run_semantic_lint(
    page: dict,
    llm_client,
) -> list[LintResult]:
    """
    Semantic lint for a single page — calls the LLM.

    Args:
        page:       {"path": str, "content": str}
        llm_client: LLM client with chat_complete()

    Returns:
        List LintResult (type="semantic")
    """
    import json

    path = page["path"]
    content = page["content"][:3000]   # Truncate cho LLM

    try:
        response = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": _SEMANTIC_SYSTEM},
                {"role": "user", "content": f"Page: {path}\n\n{content}"},
            ],
            temperature=0.1,
        )
        issues_raw = json.loads(response) if response.strip().startswith("[") else []
        results: list[LintResult] = []
        for issue in issues_raw:
            if isinstance(issue, dict):
                results.append(
                    LintResult(
                        type=issue.get("type", "semantic"),
                        severity=issue.get("severity", "info"),
                        page=path,
                        detail=issue.get("detail", ""),
                    )
                )
        return results
    except Exception as e:
        logger.warning("Semantic lint failed cho %s: %s", path, e)
        return []
