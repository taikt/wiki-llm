"""
API: Hot Cache — read and refresh wiki/hot.md (recent context summary).

Similar to the claude-obsidian hot cache mechanism:
  GET  /api/hotcache/{project_id}           → read the current hot.md
  POST /api/hotcache/{project_id}/refresh   → LLM-generate a new hot.md from log + recent pages
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..infra.fs import FileRepository
from ..infra.project_store import ProjectStore
from ..services.wiki.frontmatter import parse_frontmatter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hotcache", tags=["hotcache"])

_HOT_PATH = "wiki/hot.md"
_LOG_PATH = "wiki/log.md"

_REFRESH_SYSTEM = """\
You are a wiki assistant maintaining a hot cache summary for a knowledge base.
Given recent log entries and a sample of recently updated wiki pages, write a concise hot cache (under 500 words).

Format (YAML frontmatter + markdown body):
---
type: meta
title: "Hot Cache"
updated: {iso_datetime}
---

# Recent Context

## Last Updated
{date} — <one-line summary of most recent activity>

## Key Recent Facts
- <most important recent takeaway>
- <second most important>
- <third>

## Recent Changes
- Created: [[Page1]], [[Page2]]
- Updated: [[ExistingPage]] (brief note)
- Flagged: <contradiction or gap if any>

## Active Threads
- <current research topic or open question if any>

Keep it under 500 words. Be factual and extractive from the provided content."""


class HotCacheResponse(BaseModel):
    content: str
    updated: str | None = None
    exists: bool


class RefreshRequest(BaseModel):
    provider: str = ""
    model: str = ""
    recent_pages: int = 10   # number of most recent pages to include in context


async def _get_project(project_id: str):
    p = await ProjectStore.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return p


@router.get("/{project_id}", response_model=HotCacheResponse)
async def get_hot_cache(project_id: str):
    """Read the project's current hot.md."""
    project = await _get_project(project_id)
    repo = FileRepository(Path(project.path))

    if not await repo.exists(_HOT_PATH):
        return HotCacheResponse(content="", exists=False)

    content = await repo.read_text(_HOT_PATH)
    result = parse_frontmatter(content)
    updated = result.frontmatter.get("updated")
    return HotCacheResponse(
        content=content,
        updated=str(updated) if updated else None,
        exists=True,
    )


@router.post("/{project_id}/refresh", response_model=HotCacheResponse)
async def refresh_hot_cache(project_id: str, req: RefreshRequest):
    """
    Use the LLM to summarize log + recent pages → rewrite wiki/hot.md.

    Returns 400 if LLM is not configured.
    """
    from ..llm.registry import create_provider
    from ..llm.types import Message

    project = await _get_project(project_id)
    repo = FileRepository(Path(project.path))
    project_cfg = await ProjectStore.load_project_config(Path(project.path))
    llm_cfg = project_cfg.llm

    provider_name = req.provider or llm_cfg.provider
    model_name = req.model or llm_cfg.model

    try:
        if provider_name == "copilot":
            provider = create_provider("copilot", account=llm_cfg.account or "taikt")
        else:
            provider = create_provider(provider_name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create LLM provider: {e}")

    # Read the most recent log entries
    log_excerpt = ""
    if await repo.exists(_LOG_PATH):
        log_content = await repo.read_text(_LOG_PATH)
        lines = log_content.splitlines()
        log_excerpt = "\n".join(lines[-60:])  # last 60 lines

    # Read the n most recent pages (by mtime)
    wiki_dir = Path(project.path) / "wiki"
    recent_snippets: list[str] = []
    if wiki_dir.exists():
        md_files = sorted(
            [f for f in wiki_dir.rglob("*.md") if f.name != "hot.md"],
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        for f in md_files[: req.recent_pages]:
            try:
                c = f.read_text(encoding="utf-8")
                rel = f.relative_to(project.path).as_posix()
                snippet = c[:600]
                recent_snippets.append(f"### {rel}\n{snippet}")
            except Exception:
                pass

    now = datetime.now(timezone.utc)
    iso_now = now.strftime("%Y-%m-%dT%H:%M:%S")
    date_str = now.strftime("%Y-%m-%d")

    system_prompt = _REFRESH_SYSTEM.format(iso_datetime=iso_now, date=date_str)

    user_content = (
        "## Recent Log (last 60 lines)\n\n"
        + (log_excerpt or "(no log yet)")
        + "\n\n---\n\n## Recent Wiki Pages\n\n"
        + ("\n\n".join(recent_snippets) or "(no pages yet)")
    )

    messages = [
        Message.system(system_prompt),
        Message.user(user_content),
    ]

    from ..llm.types import LLMConfig

    chat_cfg = LLMConfig(model=model_name, temperature=0.2, max_tokens=1024)
    new_content = ""
    try:
        async for event in provider.chat(messages=messages, config=chat_cfg):
            if hasattr(event, "delta"):
                new_content += event.delta
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM refresh failed: {e}")

    if not new_content.strip():
        raise HTTPException(status_code=500, detail="LLM returned empty content.")

    await repo.write_text(_HOT_PATH, new_content)
    logger.info("Hot cache refreshed cho project %s", project_id)

    result = parse_frontmatter(new_content)
    updated = result.frontmatter.get("updated")
    return HotCacheResponse(
        content=new_content,
        updated=str(updated) if updated else iso_now,
        exists=True,
    )
