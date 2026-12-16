"""
Review: Store — persist/load ReviewItems to disk.

Ported from TypeScript llm_wiki src/services/review/review-store.ts.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from ...domain.models import ReviewItem

logger = logging.getLogger(__name__)


def _review_path(project_path: str) -> Path:
    return Path(project_path) / ".llm-wiki" / "review-items.json"


def load_items(project_path: str) -> list[ReviewItem]:
    """Load all ReviewItems of the project."""
    p = _review_path(project_path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return [ReviewItem(**item) for item in data]
    except Exception as e:
        logger.warning("Load review items error: %s", e)
        return []


def save_items(project_path: str, items: list[ReviewItem]) -> None:
    """Write ReviewItems to disk."""
    p = _review_path(project_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps([item.model_dump() for item in items], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add_items(project_path: str, new_items: list[ReviewItem]) -> list[ReviewItem]:
    """Append new ReviewItems (deduplicate by id)."""
    existing = load_items(project_path)
    existing_ids = {item.id for item in existing}
    for item in new_items:
        if item.id not in existing_ids:
            existing.append(item)
            existing_ids.add(item.id)
    save_items(project_path, existing)
    return existing


def resolve_item(project_path: str, item_id: str) -> bool:
    """
    Mark a ReviewItem as resolved.

    Returns:
        True if found and resolved, False if not found.
    """
    items = load_items(project_path)
    found = False
    for item in items:
        if item.id == item_id:
            item.resolved = True
            found = True
            break
    if found:
        save_items(project_path, items)
    return found


def get_unresolved(project_path: str) -> list[ReviewItem]:
    """Get the list of unresolved ReviewItems."""
    return [item for item in load_items(project_path) if not item.resolved]


def clear_all(project_path: str) -> None:
    """Delete all review items."""
    p = _review_path(project_path)
    if p.exists():
        p.unlink()
