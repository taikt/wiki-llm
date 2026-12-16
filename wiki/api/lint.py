"""
API: Lint — structural and semantic lint for wiki pages.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..domain.models import LintResult
from ..infra.project_store import ProjectStore
from ..services.wiki.frontmatter import extract_title, parse_frontmatter
from ..services.wiki.lint import run_semantic_lint, run_structural_lint

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/lint", tags=["lint"])


async def _get_project(project_id: str):
    p = await ProjectStore.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return p


def _load_pages(project_path: str) -> list[dict]:
    from pathlib import Path
    wiki_dir = Path(project_path) / "wiki"
    pages = []
    if wiki_dir.exists():
        for md_file in wiki_dir.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8")
                result = parse_frontmatter(content)
                title = (result.frontmatter.get("title")
                         or extract_title(content)) or md_file.stem
                pages.append({
                    "path": md_file.relative_to(project_path).as_posix(),
                    "title": title,
                    "content": result.body,
                    "frontmatter": result.frontmatter,
                })
            except Exception:
                pass
    return pages


@router.get("/{project_id}/structural", response_model=list[LintResult])
async def structural_lint(project_id: str):
    """Run structural lint (orphan, broken-link, no-outlinks) for the whole project."""
    project = await _get_project(project_id)
    pages = _load_pages(project.path)
    if not pages:
        return []
    return run_structural_lint(pages)


class SemanticLintRequest(BaseModel):
    page_path: str
    provider: str = "openai"
    model: str = "gpt-4o-mini"


@router.post("/{project_id}/semantic", response_model=list[LintResult])
async def semantic_lint(project_id: str, req: SemanticLintRequest):
    """Run semantic lint (LLM-based) for a single wiki page."""
    from ..llm.registry import create_provider

    project = await _get_project(project_id)

    from pathlib import Path
    page_file = Path(project.path) / req.page_path
    if not page_file.exists():
        raise HTTPException(status_code=404, detail=f"Page does not exist: {req.page_path}")

    content = page_file.read_text(encoding="utf-8")
    result_fm = parse_frontmatter(content)
    title = extract_title(result_fm) or req.page_path.split("/")[-1]

    page = {"path": req.page_path, "title": title, "content": result_fm.body}

    try:
        if req.provider == "copilot":
            provider = create_provider("copilot", account="taikt")
        else:
            provider = create_provider(req.provider)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create LLM provider: {e}")

    # Wrap provider so semantic_lint can use chat_complete
    class _LlmAdapter:
        def __init__(self, p):
            self._p = p

        async def chat_complete(self, messages, temperature=0.1) -> str:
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

    results = await run_semantic_lint(page, _LlmAdapter(provider))
    return results
