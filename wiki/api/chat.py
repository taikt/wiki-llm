"""
API: Chat — SSE streaming chat with wiki page context.
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..infra.project_store import ProjectStore
from ..llm.registry import create_provider
from ..llm.types import LLMConfig, Message

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])

# Pages are always loaded as baseline context (in priority order)
_BASELINE_PAGES = [
    "wiki/hot.md",
    "wiki/index.md",
    "wiki/overview.md",
]
_MAX_BASELINE_CHARS = 3000   # per baseline page
_MAX_SEARCH_PAGES = 5        # number of extra pages via BM25
_MAX_SEARCH_CHARS = 3000     # per search result page
_BM25_MIN_SCORE = 5.0        # skip pages with low score (false positives)

# Detect ingest command trong user message
_INGEST_RE = re.compile(r"\bingest\b", re.IGNORECASE)
_FILE_EXT_RE = re.compile(
    r"([a-zA-Z0-9_\-\.]+\.(?:pdf|txt|md|csv|json|yaml|yml|xlsx|docx|jpg|jpeg|png|gif|mp4|mp3|py|js|ts|go|rs|java|cpp|c|h))\b",
    re.IGNORECASE,
)
_FOLDER_HINT_RE = re.compile(r"\b(?:trong|in|inside|from)\s+([^\s,]+)", re.IGNORECASE)

# Detect web search requests from user (must be explicit, not a normal question)
_WEB_SEARCH_RE = re.compile(
    r"\b("
    r"search\s+web|search\s+internet|search\s+online|search\s+google"
    r"|tìm\s+(?:trên\s+)?internet|tìm\s+(?:trên\s+)?web|tìm\s+(?:trên\s+)?mạng"
    r"|search\s+ngoài|tra\s+(?:trên\s+)?internet|tra\s+(?:trên\s+)?web"
    r"|tìm\s+kiếm\s+(?:trên\s+)?internet|tìm\s+kiếm\s+(?:trên\s+)?web"
    r")\b",
    re.IGNORECASE | re.UNICODE,
)

_MAX_WEB_RESULTS = 5          # max web search results
_MAX_WEB_SNIPPET_CHARS = 500  # chars per snippet


_SKIP_WORDS = {"file", "tệp", "the", "a", "an", "this", "that"}


def _detect_ingest_command(msg: str) -> tuple[str, str] | None:
    """If message is an ingest command, return (filename, folder_hint); otherwise None."""
    if not _INGEST_RE.search(msg):
        return None
    # Try matching a filename with extension first
    m = _FILE_EXT_RE.search(msg)
    if m:
        filename = m.group(1).strip()
    else:
        # Fallback: take the first token after the word "ingest" (skip common words)
        parts = _INGEST_RE.split(msg, maxsplit=1)
        after = parts[1].strip() if len(parts) > 1 else ""
        if not after:
            return None
        filename = ""
        for word in after.split():
            clean = re.sub(r'[,;:!?]$', '', word)
            if clean.lower() not in _SKIP_WORDS and clean:
                filename = clean
                break
        if not filename:
            return None
    folder_m = _FOLDER_HINT_RE.search(msg)
    folder_hint = folder_m.group(1).strip() if folder_m else ""
    return (filename, folder_hint)


def _find_file_in_project(project_path: str, filename: str, folder_hint: str) -> str | None:
    """Find a file in the project, return relative path or None."""
    root = Path(project_path)
    has_ext = "." in filename

    def _name_match(f: Path) -> bool:
        if has_ext:
            return f.name.lower() == filename.lower()
        return f.stem.lower() == filename.lower()

    # Try the folder hint first
    if folder_hint:
        folder = root / folder_hint
        if folder.exists():
            for f in folder.iterdir():
                if f.is_file() and _name_match(f):
                    return f.relative_to(root).as_posix()
    # Search the whole project
    for f in root.rglob("*"):
        if f.is_file() and _name_match(f):
            return f.relative_to(root).as_posix()
    return None


class ChatRequest(BaseModel):
    project_id: str
    messages: list[dict]        # [{"role": "user"|"assistant"|"system", "content": "..."}]
    provider: str = ""          # if empty, use project config
    model: str = ""             # if empty, use project config
    context_page_paths: list[str] = []   # Explicit pages (optional — auto-detect if empty)


async def _get_project(project_id: str):
    p = await ProjectStore.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    return p


def _read_page(project_path: str, rel_path: str, max_chars: int) -> str | None:
    """Read a wiki file, return None if it does not exist."""
    full = Path(project_path) / rel_path
    if not full.exists():
        return None
    try:
        return full.read_text(encoding="utf-8")[:max_chars]
    except Exception:
        return None


def _baseline_context(project_path: str) -> list[tuple[str, str]]:
    """Load baseline pages (hot, index, overview) — always injected regardless of query."""
    parts: list[tuple[str, str]] = []
    for bp in _BASELINE_PAGES:
        content = _read_page(project_path, bp, _MAX_BASELINE_CHARS)
        if content:
            parts.append((bp, content))
    return parts


_CATALOG_TITLE_BYTES = 512   # only read the start of the file to get the title — avoid reading full content of 1000 files


def _quick_title(md_file: Path) -> str:
    """Read up to _CATALOG_TITLE_BYTES bytes to extract the title — faster than reading the full file."""
    import re as _re
    try:
        with md_file.open("rb") as f:
            raw = f.read(_CATALOG_TITLE_BYTES)
        text = raw.decode("utf-8", errors="replace")
        # Frontmatter title: "title: ..." or 'title: "..."'
        m = _re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', text, _re.MULTILINE)
        if m:
            return m.group(1).strip()
        # H1 heading
        m = _re.search(r'^#\s+(.+)$', text, _re.MULTILINE)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return md_file.stem


def _build_page_catalog(project_path: str) -> str:
    """
    Scan the filesystem to build a list of ALL pages in the wiki.
    - Does not depend on whether index.md is complete
    - Only reads the first _CATALOG_TITLE_BYTES bytes of each file → fast even with 1000+ files
    Returns lines of "path | title", up to 6000 characters.
    """
    wiki_dir = Path(project_path) / "wiki"
    if not wiki_dir.exists():
        return ""

    lines: list[str] = []
    # Only skip baseline files at the ROOT of the wiki dir — do not skip nested overview.md
    skip_root = {"index.md", "log.md", "hot.md", "overview.md"}
    for md_file in sorted(wiki_dir.rglob("*.md")):
        rel_to_wiki = md_file.relative_to(wiki_dir).as_posix()
        if rel_to_wiki in skip_root:
            continue
        rel = md_file.relative_to(project_path).as_posix()
        title = _quick_title(md_file)
        lines.append(f"{rel} | {title}")

    catalog = "\n".join(lines)
    # Limit to stay within the step 1 token budget
    return catalog[:6000]


async def _llm_select_pages(
    project_path: str,
    query: str,
    provider,
    model: str,
    max_pages: int = _MAX_SEARCH_PAGES,
) -> list[str]:
    """
    Step 1 (LLM-based): Scan all wiki pages, use the LLM to pick the most relevant pages.

    Uses the filesystem catalog instead of only reading index.md:
    - Catches pages NOT yet in index.md
    - Supports cross-language: Vietnamese query → English page
    - No false positives from random token collisions

    Returns list[rel_path] — may be empty if no page is relevant.
    """
    catalog = _build_page_catalog(project_path)
    if not catalog:
        return []

    prompt = (
        f"You are a wiki search assistant. Given the list of wiki pages (path | title) below "
        f"and a user question, identify up to {max_pages} most relevant page paths.\n"
        f"Return ONLY a JSON array of relative paths exactly as shown, "
        f"e.g. [\"wiki/rag/naive-rag.md\", \"wiki/sub/page.md\"].\n"
        f"Return [] if no pages are relevant. No explanation.\n\n"
        f"Wiki pages:\n{catalog}\n\n"
        f"User question: {query}"
    )

    result = ""
    try:
        from ..llm.types import LLMConfig, Message as LLMMessage
        cfg = LLMConfig(model=model, temperature=0.0, max_tokens=300)
        async for event in provider.chat(
            messages=[LLMMessage.user(prompt)], config=cfg
        ):
            if type(event).__name__ == "TextDeltaEvent":
                result += event.delta

        import re as _re
        m = _re.search(r"\[.*?\]", result, _re.DOTALL)
        if m:
            paths = json.loads(m.group())
            valid = [p for p in paths if isinstance(p, str) and p.endswith(".md")]
            logger.info("[LLMSelect] query=%r → selected=%s", query[:80], valid)
            if valid:
                return valid[:max_pages]
            # LLM returned [] — fall through to BM25 as safety net
            logger.info("[LLMSelect] LLM returned [] — trying BM25 fallback")
    except Exception as e:
        logger.warning("[LLMSelect] failed: %s — falling back to BM25", e)

    # Fallback: BM25 if LLM selection fails or returns empty
    return _bm25_select_pages(project_path, query, max_pages)


def _bm25_select_pages(project_path: str, query: str, max_pages: int = _MAX_SEARCH_PAGES) -> list[str]:
    """BM25 fallback when LLM selection fails."""
    from ..services.search.bm25 import BM25Index
    from ..services.wiki.frontmatter import extract_title, parse_frontmatter

    wiki_dir = Path(project_path) / "wiki"
    if not wiki_dir.exists():
        return []

    raw_pages: list[dict] = []
    for md_file in wiki_dir.rglob("*.md"):
        rel = md_file.relative_to(project_path).as_posix()
        try:
            text = md_file.read_text(encoding="utf-8")
            result = parse_frontmatter(text)
            title = extract_title(text) or md_file.stem
            raw_pages.append({"path": rel, "title": title, "content": result.body})
        except Exception:
            pass

    if not raw_pages:
        return []

    try:
        idx = BM25Index()
        idx.build(raw_pages)
        hits = idx.search(query, top_k=max_pages)
        return [h.path for h in hits if h.path and h.score >= _BM25_MIN_SCORE]
    except Exception as e:
        logger.debug("BM25 fallback error: %s", e)
        return []


def _detect_web_search_request(msg: str) -> bool:
    """
    Return True if the user explicitly requests an internet search.
    Only match when there is a clear keyword — never guess.
    """
    return bool(_WEB_SEARCH_RE.search(msg))


async def _build_web_search_context(query: str, search_cfg) -> list[str]:
    """
    Call web search and return a list of snippets to inject into context.

    Args:
        query:      The query (after removing the trigger words)
        search_cfg: SearchApiConfig from project config

    Returns:
        List of strings, each element is a formatted search result.
        Returns [] if search_api is not configured or an error occurs.
    """
    from ..services.research.web_search import search_web

    provider = search_cfg.provider
    api_key = search_cfg.api_key.strip()

    if provider == "none" or not api_key:
        logger.warning(
            "[WebSearch] Search API is not configured (provider=%s, api_key=%s). "
            "Please enable Search API in Settings.",
            provider,
            "***" if api_key else "(empty)",
        )
        return []

    logger.info("[WebSearch] Starting web search — provider=%s query=%r", provider, query)
    try:
        results = await search_web(query=query, api_key=api_key, provider=provider, max_results=_MAX_WEB_RESULTS)
        if not results:
            logger.info("[WebSearch] No results for query=%r", query)
            return []

        snippets: list[str] = []
        for i, r in enumerate(results, 1):
            snippet = r.snippet[:_MAX_WEB_SNIPPET_CHARS] if r.snippet else ""
            snippets.append(f"[Web {i}] {r.title}\nURL: {r.url}\n{snippet}")

        logger.info(
            "[WebSearch] Completed — provider=%s query=%r results=%d",
            provider, query, len(results),
        )
        return snippets
    except Exception as exc:
        logger.error("[WebSearch] Error during web search — provider=%s query=%r error=%s", provider, query, exc)
        return []


async def _stream_generator(req: ChatRequest, project_path: str):
    """Generator cho SSE stream."""
    from ..utils.greeting_detector import is_greeting

    # Load project config to get provider/model/account
    project_cfg = await ProjectStore.load_project_config(Path(project_path))
    llm_cfg = project_cfg.llm

    # Priority: explicit request > env var from Electron > project config
    # Env vars are injected directly into the process by Electron when starting the server.
    env_provider = os.environ.get("WIKI_LLM_PROVIDER", "").strip()
    provider_name = req.provider or env_provider or llm_cfg.provider
    model_name = req.model or os.environ.get("WIKI_LLM_MODEL", "").strip() or llm_cfg.model

    try:
        if provider_name == "copilot":
            # account: project config → env var → fallback "taikt"
            account = llm_cfg.account or os.environ.get("WIKI_LLM_ACCOUNT", "").strip() or "taikt"
            # api_key stores the GitHub OAuth token (set via Settings auto-detect / device code)
            github_token = llm_cfg.api_key.strip() or None
            provider = create_provider("copilot", account=account, github_token=github_token)
        else:
            provider = create_provider(provider_name)
    except Exception as e:
        yield f"data: {json.dumps({'error': str(e)})}\n\n"
        return

    chat_config = LLMConfig(
        model=model_name,
        temperature=llm_cfg.temperature,
        max_tokens=llm_cfg.max_tokens,
    )

    # Build messages
    messages: list[Message] = []

    # Take the user's last question
    last_user_msg = next(
        (m.get("content", "") for m in reversed(req.messages) if m.get("role") == "user"),
        "",
    )

    # --- Ingest command: handled directly, no LLM needed ---
    ingest_cmd = _detect_ingest_command(last_user_msg)
    if ingest_cmd:
        filename, folder_hint = ingest_cmd
        rel_path = _find_file_in_project(project_path, filename, folder_hint)
        if not rel_path:
            yield f"data: {json.dumps({'type': 'text', 'delta': f'❌ File `{filename}` not found in project.'})}\n\n"
        else:
            from ..services.ingest.queue import get_global_queue
            from ..domain.models import IngestTask
            import asyncio
            queue = get_global_queue()
            if not queue:
                yield f"data: {json.dumps({'type': 'text', 'delta': '❌ Ingest queue is not ready. Please restart the server.'})}\n\n"
            else:
                task = IngestTask(
                    project_id=req.project_id,
                    source_path=rel_path,
                    folder_context="",
                )
                await queue.enqueue(task)
                _d = json.dumps({'type': 'text', 'delta': f'\u23f3 \u0110ang ingest `{rel_path}`...'})
                yield f"data: {_d}\n\n"

                # Poll task.status — same object ref, worker mutates in place
                _MAX_WAIT = 300  # 5 minutes
                for _ in range(_MAX_WAIT):
                    await asyncio.sleep(1)
                    if task.status == "done":
                        _d = json.dumps({'type': 'text', 'delta': '\n\n\u2705 Ingest ho\u00e0n th\u00e0nh!'})
                        yield f"data: {_d}\n\n"
                        break
                    elif task.status == "failed":
                        err = task.error or "unknown error"
                        _d = json.dumps({'type': 'text', 'delta': f'\n\n\u274c Ingest th\u1ea5t b\u1ea1i: {err}'})
                        yield f"data: {_d}\n\n"
                        break
                else:
                    _d = json.dumps({'type': 'text', 'delta': '\n\n\u23f1\ufe0f Timeout \u2014 task v\u1eabn \u0111ang trong queue.'})
                    yield f"data: {_d}\n\n"

        yield f"data: {json.dumps({'type': 'stop', 'reason': 'stop'})}\n\n"
        yield "data: [DONE]\n\n"
        return

    # Check for greeting — skip wiki retrieval if it is only a greeting
    skip_wiki_context = is_greeting(last_user_msg)

    # Check whether the user requested an internet search
    wants_web_search = _detect_web_search_request(last_user_msg)
    if wants_web_search:
        logger.info(
            "[WebSearch] Trigger detected — project=%s msg=%r",
            req.project_id,
            last_user_msg[:120],
        )

    # Base system message — always send a system message so multi-turn conversations
    # stay consistent (some providers require the system message at the start)
    _BASE_SYSTEM = "You are a helpful wiki assistant."

    if not skip_wiki_context:
        context_parts: list[str] = []
        seen: set[str] = set()

        # Explicit pages (currently open / attached) — load first, high priority
        if req.context_page_paths:
            for page_path in req.context_page_paths[:5]:
                content = _read_page(project_path, page_path, _MAX_BASELINE_CHARS)
                if content:
                    context_parts.append(f"--- {page_path} ---\n{content}")
                    seen.add(page_path)

        # Baseline pages (hot, index, overview) — always inject
        for rel_path, content in _baseline_context(project_path):
            if rel_path not in seen:
                context_parts.append(f"--- {rel_path} ---\n{content}")
                seen.add(rel_path)

        # Step 1 — LLM selects relevant pages (semantic, cross-language)
        # Fallback to BM25 if LLM selection fails
        if last_user_msg.strip():
            selected_paths = await _llm_select_pages(
                project_path, last_user_msg, provider, model_name
            )
            for page_path in selected_paths:
                if page_path not in seen:
                    content = _read_page(project_path, page_path, _MAX_SEARCH_CHARS)
                    if content:
                        context_parts.append(f"--- {page_path} ---\n{content}")
                        seen.add(page_path)

        # --- Web search: only when the user explicitly asks AND search_api is configured ---
        if wants_web_search:
            search_cfg = project_cfg.search_api
            if search_cfg.provider == "none" or not search_cfg.api_key.strip():
                logger.warning(
                    "[WebSearch] User requested web search but Search API is not enabled in Settings."
                )
            else:
                web_snippets = await _build_web_search_context(last_user_msg, search_cfg)
                if web_snippets:
                    context_parts.append(
                        "--- web-search-results ---\n"
                        + "\n\n".join(web_snippets)
                    )

        if context_parts:
            context_text = "\n\n".join(context_parts)
            messages.append(Message.system(
                _BASE_SYSTEM + "\n"
                "Answer using information found in the wiki pages provided below. "
                "Prefer direct quotes and references from the wiki content. "
                "If a concept is described indirectly or partially (e.g. an acronym is used "
                "but not explicitly defined, yet the context makes the meaning clear), "
                "you may infer and summarize from the available content. "
                "Only say 'Thông tin này chưa có trong wiki.' if the topic is completely "
                "absent from all provided pages — not if it's partially covered. "
                "Do NOT fabricate facts not supported by the wiki pages. "
                "When citing a source page, use the wiki-link format [[PageName]] "
                "(double square brackets) so citations become clickable links.\n\n"
                + context_text
            ))
        else:
            messages.append(Message.system(_BASE_SYSTEM))
    else:
        # Greeting: no wiki context needed, but a system message must still be sent
        # so that later turns (turn 2+) can add context consistently
        messages.append(Message.system(_BASE_SYSTEM))

    # Convert user messages from history (skip any system message in history
    # since the system message was already built above)
    for msg in req.messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            pass  # skip — system was already built above
        elif role == "assistant":
            messages.append(Message.assistant(content))
        else:
            messages.append(Message.user(content))

    try:
        async for event in provider.chat(messages=messages, config=chat_config):
            event_type = type(event).__name__
            if event_type == "TextDeltaEvent":
                yield f"data: {json.dumps({'type': 'text', 'delta': event.delta})}\n\n"
            elif event_type == "ToolCallEvent":
                yield f"data: {json.dumps({'type': 'tool_call', 'tool_call': event.tool_call.model_dump()})}\n\n"
            elif event_type == "UsageEvent":
                yield f"data: {json.dumps({'type': 'usage', 'usage': event.usage.model_dump()})}\n\n"
            elif event_type == "StopEvent":
                yield f"data: {json.dumps({'type': 'stop', 'reason': event.reason})}\n\n"
            elif event_type == "ErrorEvent":
                yield f"data: {json.dumps({'type': 'error', 'message': event.message})}\n\n"
    except Exception as e:
        logger.error("Chat streaming error: %s", e)
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    yield "data: [DONE]\n\n"


@router.post("")
async def chat(req: ChatRequest):
    """
    Stream chat response qua Server-Sent Events.

    Response format: `data: {json}\n\n` per event.
    """
    project = await _get_project(req.project_id)

    return StreamingResponse(
        _stream_generator(req, project.path),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
