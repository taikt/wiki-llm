"""
API: Research — trigger the multi-round research pipeline (3 rounds).
"""
from __future__ import annotations

import logging
import traceback

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..domain.models import ResearchTask
from ..infra.project_store import ProjectStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/research", tags=["research"])


class ResearchRequest(BaseModel):
    project_id: str
    topic: str
    max_results: int = 5
    provider: str = "openai"
    model: str = "gpt-4o-mini"


@router.post("")
async def run_research(req: ResearchRequest):
    """
    Run the research pipeline:
      1. Web search qua SerpAPI / Tavily
      2. LLM synthesize → Markdown wiki page
      3. Auto-ingest into the project
    """
    try:
        return await _run_research_impl(req)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Unhandled research pipeline error:\n%s", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Internal error: {exc}") from exc


async def _run_research_impl(req: ResearchRequest):
    from pathlib import Path

    from ..domain.config import AppSettings
    from ..llm.registry import create_provider
    from ..services.ingest.queue import get_global_queue
    from ..services.research.pipeline import execute_research

    project = await ProjectStore.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    settings = AppSettings()

    # Priority: project config (UI) → Electron env vars → .env vars
    proj_cfg = await ProjectStore.load_project_config(Path(project.path))
    sa = proj_cfg.search_api

    if sa.provider != "none" and sa.api_key:
        search_api_key = sa.api_key
        search_provider = sa.provider
    elif settings.wiki_search_api_key:
        # Electron passes WIKI_SEARCH_API_KEY + WIKI_SEARCH_PROVIDER
        search_api_key = settings.wiki_search_api_key
        search_provider = settings.wiki_search_provider or "serpapi"
    elif settings.serpapi_key:
        search_api_key = settings.serpapi_key
        search_provider = "serpapi"
    elif settings.tavily_api_key:
        search_api_key = settings.tavily_api_key
        search_provider = "tavily"
    else:
        search_api_key = ""
        search_provider = "serpapi"

    if not search_api_key:
        raise HTTPException(
            status_code=400,
            detail="Web search API key not configured. Add it in Settings → Search API or set SERPAPI_KEY in .env.",
        )

    try:
        if req.provider == "copilot":
            provider = create_provider("copilot", account="taikt")
        else:
            provider = create_provider(req.provider)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create LLM provider: {e}")

    task = ResearchTask(
        topic=req.topic,
    )

    # Wrap provider cho pipeline
    class _LlmAdapter:
        def __init__(self, p):
            self._p = p

        async def chat(self, messages):
            async for event in self._p.chat(messages=messages):
                yield event

        async def chat_complete(self, messages, temperature=0.3) -> str:
            from ..llm.types import Message
            msgs = []
            for m in messages:
                if m["role"] == "system":
                    msgs.append(Message.system(m["content"]))
                else:
                    msgs.append(Message.user(m["content"]))
            full = ""
            async for event in self._p.chat(messages=msgs):
                if hasattr(event, "delta"):
                    full += event.delta
            return full

    ingest_queue = get_global_queue()
    result = await execute_research(
        task, _LlmAdapter(provider),
        project_id=req.project_id,
        ingest_queue=ingest_queue,
        search_api_key=search_api_key,
        search_provider=search_provider,
    )

    # Update wiki/log.md after research completes
    from ..services.wiki.log_manager import append_log_entry, update_index
    await append_log_entry(
        project_path=Path(project.path),
        operation="research",
        title=req.topic,
        created_pages=[result["page_path"]],
        key_insight=f"3-round research — {result['sources']} sources",
    )
    await update_index(
        project_path=Path(project.path),
        new_pages=[result["page_path"]],
    )

    return result


class OptimizeTopicRequest(BaseModel):
    project_id: str
    gap_title: str
    gap_description: str
    gap_type: str = "isolated-node"
    overview: str = ""
    purpose: str = ""
    provider: str = "openai"
    model: str = "gpt-4o-mini"


@router.post("/optimize")
async def optimize_topic(req: OptimizeTopicRequest):
    """
    Use the LLM to generate a research topic and search queries from a knowledge gap.

    Combine with GET /api/graph/{project_id}/insights to get gaps,
    then call this endpoint to generate an optimized topic before calling POST /api/research.
    """
    from ..llm.registry import create_provider
    from ..services.research.optimize_topic import optimize_research_topic

    project = await ProjectStore.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    try:
        if req.provider == "copilot":
            provider = create_provider("copilot", account="taikt")
        else:
            provider = create_provider(req.provider)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create LLM provider: {e}")

    class _LlmAdapter:
        def __init__(self, p):
            self._p = p

        async def chat(self, messages) -> str:
            from ..llm.types import Message
            msgs = []
            for m in messages:
                if m["role"] == "system":
                    msgs.append(Message.system(m["content"]))
                else:
                    msgs.append(Message.user(m["content"]))
            full = ""
            async for event in self._p.chat(messages=msgs):
                if hasattr(event, "delta"):
                    full += event.delta
            return full

    result = await optimize_research_topic(
        llm_client=_LlmAdapter(provider),
        gap_title=req.gap_title,
        gap_description=req.gap_description,
        gap_type=req.gap_type,
        overview=req.overview,
        purpose=req.purpose,
    )
    return result
