"""
Review: Sweep — scan unresolved ReviewItems and auto-resolve or escalate.

Ported from TypeScript llm_wiki src/services/review/review-sweep.ts.

Rule-based: match by filename/title/affectedPages.
LLM-based: semantic judgment for more complex items.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from ...domain.models import ReviewItem
from . import store

logger = logging.getLogger(__name__)

_SEMANTIC_SYSTEM = """\
You are reviewing a wiki update item. Decide if the item should be auto-resolved or needs manual review.

Return JSON:
  {"decision": "auto-resolve"|"needs-review", "reason": "short explanation"}

Auto-resolve if: the change is minor formatting/typo fix, clearly unambiguous, no structural impact.
Needs-review if: content changes, page deletions, link changes, ambiguous scope.

Return ONLY valid JSON."""


def sweep_items(
    project_path: str,
    pages: list[dict],
) -> dict:
    """
    Rule-based sweep: try to auto-resolve simple items.

    Args:
        project_path: Project path
        pages:        All current pages {"path": str, "title": str}

    Returns:
        {"auto_resolved": int, "remaining": int}
    """
    items = store.get_unresolved(project_path)
    if not items:
        return {"auto_resolved": 0, "remaining": 0}

    page_paths = {p["path"] for p in pages}
    page_titles = {p.get("title", "").lower() for p in pages}

    auto_resolved = 0
    for item in items:
        if _rule_based_resolve(item, page_paths, page_titles):
            store.resolve_item(project_path, item.id)
            auto_resolved += 1

    remaining = len(store.get_unresolved(project_path))
    return {"auto_resolved": auto_resolved, "remaining": remaining}


def _rule_based_resolve(
    item: ReviewItem,
    page_paths: set[str],
    page_titles: set[str],
) -> bool:
    """
    Auto-resolve if:
    - All affectedPages exist (no broken references)
    - Item title matches an existing page
    - Item type is "created" or "updated" (not "deleted")
    """
    # Do not auto-resolve deleted items
    if item.type == "deleted":
        return False

    # Check affectedPages
    if item.affected_pages:
        for ap in item.affected_pages:
            if ap not in page_paths:
                # Check fuzzy title match
                stem = Path(ap).stem.lower().replace("_", "-").replace(" ", "-")
                if not any(stem in title for title in page_titles):
                    return False

    # Item title match with an existing page title
    if item.title:
        item_title_lower = item.title.lower()
        if any(item_title_lower in t for t in page_titles):
            return True

    # Simple heuristic: short descriptions without structural concerns
    if item.description and len(item.description) < 60:
        desc_lower = item.description.lower()
        simple_keywords = ["typo", "formatting", "whitespace", "grammar", "spelling"]
        if any(kw in desc_lower for kw in simple_keywords):
            return True

    return False


async def sweep_items_semantic(
    project_path: str,
    pages: list[dict],
    llm_client,
    max_items: int = 10,
) -> dict:
    """
    Semantic sweep: use the LLM to handle more complex items.

    Args:
        project_path: Project path
        pages:        Current pages list
        llm_client:   LLM client
        max_items:    Limit the number of items that call the LLM

    Returns:
        {"auto_resolved": int, "needs_review": int, "remaining": int}
    """
    import json

    # Rule-based first
    sweep_items(project_path, pages)

    items = store.get_unresolved(project_path)[:max_items]
    auto_resolved = 0
    needs_review = 0

    for item in items:
        try:
            prompt = (
                f"Review item:\n"
                f"Type: {item.type}\n"
                f"Title: {item.title}\n"
                f"Description: {item.description}\n"
                f"Affected pages: {', '.join(item.affected_pages or [])}"
            )
            response = await llm_client.chat_complete(
                messages=[
                    {"role": "system", "content": _SEMANTIC_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
            )
            result = json.loads(response)
            if result.get("decision") == "auto-resolve":
                store.resolve_item(project_path, item.id)
                auto_resolved += 1
            else:
                needs_review += 1
        except Exception as e:
            logger.warning("Semantic sweep error for item %s: %s", item.id, e)
            needs_review += 1

    remaining = len(store.get_unresolved(project_path))
    return {"auto_resolved": auto_resolved, "needs_review": needs_review, "remaining": remaining}
