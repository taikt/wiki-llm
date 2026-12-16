"""
API: Log Fold — roll up log entries into fold meta-pages.

Theo claude-obsidian wiki-fold skill:
  POST /api/log/fold/{project_id}  → run fold with k (batch exponent)
  GET  /api/log/folds/{project_id} → list existing folds
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..infra.project_store import ProjectStore
from ..services.wiki.log_fold import run_fold

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/log", tags=["log"])


class FoldRequest(BaseModel):
    k: int = Field(default=4, ge=1, le=6, description="Batch exponent: fold 2^k entries")
    force: bool = Field(default=False, description="Overwrite if the fold already exists")
    provider: str = ""
    model: str = ""


class FoldResponse(BaseModel):
    fold_id: str | None
    fold_path: str | None = None
    entries_folded: int = 0
    already_existed: bool = False
    message: str = ""
    error: str = ""


class FoldItem(BaseModel):
    fold_id: str
    fold_path: str


async def _get_project(project_id: str):
    p = await ProjectStore.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return p


@router.post("/fold/{project_id}", response_model=FoldResponse)
async def fold_log(project_id: str, req: FoldRequest):
    """
    Roll up the 2^k most recent log entries into a fold meta-page.

    - k=3 → fold 8 entries
    - k=4 → fold 16 entries (default)
    - k=5 → fold 32 entries
    """
    project = await _get_project(project_id)
    project_path = Path(project.path)

    # Build an LLM client if a provider is available
    llm_client = None
    if req.provider:
        try:
            from ..llm.registry import create_provider
            from ..infra.project_store import ProjectStore as PS

            project_cfg = await PS.load_project_config(project_path)
            llm_cfg = project_cfg.llm
            provider_name = req.provider or llm_cfg.provider
            model_name = req.model or llm_cfg.model

            if provider_name == "copilot":
                raw_provider = create_provider("copilot", account=llm_cfg.account or "taikt")
            else:
                raw_provider = create_provider(provider_name)

            from ..llm.types import LLMConfig, Message

            class _LlmAdapter:
                def __init__(self, p, model):
                    self._p = p
                    self._model = model

                async def chat_complete(self, messages, temperature=0.2) -> str:
                    msgs = [
                        Message.system(m["content"]) if m["role"] == "system"
                        else Message.user(m["content"])
                        for m in messages
                    ]
                    full = ""
                    config = LLMConfig(model=self._model, temperature=temperature)
                    async for event in self._p.chat(messages=msgs, config=config):
                        if hasattr(event, "delta"):
                            full += event.delta
                    return full

            llm_client = _LlmAdapter(raw_provider, model_name)
        except Exception as e:
            logger.warning("Failed to initialize LLM for fold: %s — using extractive mode", e)

    result = await run_fold(
        project_path=project_path,
        k=req.k,
        force=req.force,
        llm_client=llm_client,
    )

    if "error" in result and result["error"]:
        raise HTTPException(status_code=400, detail=result["error"])

    # Append a log entry after a successful fold (API layer, not service)
    if not result.get("already_existed"):
        from ..services.wiki.log_manager import append_log_entry
        await append_log_entry(
            project_path=project_path,
            operation="fold",
            title=result["fold_id"],
            created_pages=[result["fold_path"]],
            key_insight=f"Folded {result['entries_folded']} entries (k={req.k})",
        )

    return FoldResponse(
        fold_id=result.get("fold_id"),
        fold_path=result.get("fold_path"),
        entries_folded=result.get("entries_folded", 0),
        already_existed=result.get("already_existed", False),
        message=result.get("message", ""),
    )


@router.get("/folds/{project_id}", response_model=list[FoldItem])
async def list_folds(project_id: str):
    """List all existing fold pages in wiki/folds/."""
    project = await _get_project(project_id)
    folds_dir = Path(project.path) / "wiki" / "folds"

    if not folds_dir.exists():
        return []

    items: list[FoldItem] = []
    for md_file in sorted(folds_dir.glob("*.md")):
        items.append(
            FoldItem(
                fold_id=md_file.stem,
                fold_path=md_file.relative_to(project.path).as_posix(),
            )
        )
    return items
