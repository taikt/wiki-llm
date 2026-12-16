"""
API: Review items — manage review items.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..domain.models import ReviewItem
from ..infra.project_store import ProjectStore
from ..services.review import store as review_store

router = APIRouter(prefix="/api/review", tags=["review"])


async def _get_project(project_id: str):
    p = await ProjectStore.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return p


@router.get("/{project_id}", response_model=list[ReviewItem])
async def get_review_items(project_id: str, unresolved_only: bool = False):
    """Get all review items of the project."""
    project = await _get_project(project_id)
    if unresolved_only:
        return review_store.get_unresolved(project.path)
    return review_store.load_items(project.path)


@router.patch("/{project_id}/{item_id}/resolve", status_code=200)
async def resolve_item(project_id: str, item_id: str):
    """Mark a review item as resolved."""
    project = await _get_project(project_id)
    found = review_store.resolve_item(project.path, item_id)
    if not found:
        raise HTTPException(status_code=404, detail="Review item does not exist.")
    return {"resolved": True, "item_id": item_id}


@router.delete("/{project_id}", status_code=204)
async def clear_review_items(project_id: str):
    """Delete all review items of the project."""
    project = await _get_project(project_id)
    review_store.clear_all(project.path)
