"""
Research: Pipeline — orchestrate multi-round web search → LLM synthesize → auto ingest.

Ported from TypeScript llm_wiki src/services/research/research-pipeline.ts.
Enhanced per the claude-obsidian autoresearch skill: 3 rounds instead of 1.

Round 1 — Broad: Decompose topic → 3-5 search angles → search each → extract entities/concepts/gaps
Round 2 — Gap fill: Identify what's missing → targeted searches → fill gaps
Round 3 — Verify: Cross-check conflicting claims → final synthesis → file pages
"""
from __future__ import annotations

import json
import logging
from typing import AsyncIterator

from ...domain.models import IngestTask, ResearchTask, WebSearchResult
from . import web_search as ws

logger = logging.getLogger(__name__)

_DECOMPOSE_SYSTEM = """\
You are a research strategist. Given a topic, decompose it into 3-5 distinct search angles.

Return a JSON object:
{
  "angles": ["angle1", "angle2", "angle3"],
  "queries_per_angle": [["query1a", "query1b"], ["query2a", "query2b"], ...]
}

Each angle should approach the topic from a different perspective (technical, historical, comparison, use-cases, etc.).
Return ONLY valid JSON, no explanation."""

_GAP_ANALYSIS_SYSTEM = """\
You are a research analyst. Given a topic and Round 1 findings, identify what's still missing or unclear.

Return a JSON object:
{
  "gaps": ["specific gap 1", "specific gap 2", ...],
  "gap_queries": ["targeted search query for gap 1", ...]
}

Focus on: contradictions, missing details, unexplored aspects.
Return ONLY valid JSON, no explanation."""

_VERIFY_SYSTEM = """\
You are a fact-checker. Given multiple search results, identify any conflicting claims about the topic.

Return a JSON object:
{
  "conflicts": [
    {"claim_a": "...", "source_a": "url", "claim_b": "...", "source_b": "url", "verdict": "..."}
  ],
  "verified_facts": ["fact 1", "fact 2", ...]
}

Return ONLY valid JSON, no explanation."""

_SYNTHESIZE_SYSTEM = """\
You are a technical wiki writer. Given a research topic and multi-round web search results, write a comprehensive wiki page in Markdown.

Requirements:
- Start with a level-1 heading: # {topic}
- Include sections: Overview, Key Concepts, Details, Contradictions (if any), References
- Use [[WikiLink]] syntax to reference related topics (double brackets)
- Cite sources with footnotes or inline links
- Be factual, concise, and well-structured
- Flag any unresolved contradictions with > [!contradiction] callouts
- Output ONLY the Markdown content, no extra commentary"""


async def execute_research(
    task: ResearchTask,
    llm_client,
    tavily_api_key: str = "",
    project_id: str = "",
    ingest_queue=None,
    search_api_key: str = "",
    search_provider: str = "serpapi",
) -> dict:
    """
    Execute the 3-round research pipeline:
      Round 1: Broad search — decompose → search multiple angles
      Round 2: Gap fill — find what is still missing
      Round 3: Verify — cross-check conflicts → synthesize → file

    Args:
        task:            ResearchTask
        llm_client:      LLM client with streaming chat
        tavily_api_key:  Tavily API key (deprecated, use search_api_key instead)
        ingest_queue:    IngestQueue (optional) to auto-ingest results
        search_api_key:  API key cho web search provider
        search_provider: "serpapi" (default) or "tavily"

    Returns:
        {"topic": str, "page_path": str, "sources": int, "ingested": bool, "rounds": int}
    """
    # Backwards compatibility: if using the old tavily_api_key
    if tavily_api_key and not search_api_key:
        search_api_key = tavily_api_key
        search_provider = "tavily"
    topic = task.topic
    logger.info("Starting multi-round research: %s", topic)

    all_results: list[WebSearchResult] = []

    # ── Round 1: Broad search ──────────────────────────────────────────────────
    logger.info("Round 1: Broad search cho '%s'", topic)
    round1_results = await _round1_broad(topic, search_api_key, llm_client, search_provider)
    all_results.extend(round1_results)
    logger.info("Round 1 done: %d results", len(round1_results))

    # ── Round 2: Gap fill ────────────────────────────────────────────────
    logger.info("Round 2: Gap fill cho '%s'", topic)
    round2_results = await _round2_gap_fill(topic, round1_results, search_api_key, llm_client, search_provider)
    all_results.extend(round2_results)
    logger.info("Round 2 done: +%d results", len(round2_results))

    # ── Round 3: Verify & Synthesize ──────────────────────────────────────────
    logger.info("Round 3: Verify & Synthesize cho '%s'", topic)
    all_results = ws.deduplicate_results(all_results)
    conflict_notes = await _round3_verify(topic, all_results, llm_client)

    # Final synthesis
    context = _build_context(topic, all_results, conflict_notes)
    wiki_content = await _synthesize(topic, context, llm_client)

    # ── File pages ─────────────────────────────────────────────────────────────
    slug = topic.lower().replace(" ", "-").replace("/", "-")[:60]
    page_path = f"wiki/{slug}.md"
    ingested = False

    if ingest_queue is not None and project_id:
        try:
            ingest_task = IngestTask(
                project_id=project_id,
                source_path=page_path,
                folder_context="research",
            )
            ingest_queue.enqueue(ingest_task)
            ingested = True
            logger.info("Enqueued ingest for research topic: %s", topic)
        except Exception as e:
            logger.warning("Auto-ingest error: %s", e)

    return {
        "topic": topic,
        "page_path": page_path,
        "content": wiki_content,
        "sources": len(all_results),
        "ingested": ingested,
        "rounds": 3,
    }


# ── Round implementations ──────────────────────────────────────────────────────

async def _round1_broad(
    topic: str,
    search_api_key: str,
    llm_client,
    search_provider: str = "serpapi",
) -> list[WebSearchResult]:
    """Round 1: Decompose the topic into 3-5 angles, search each angle."""
    # Decompose
    decompose_prompt = f"Topic: {topic}"
    try:
        raw = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": _DECOMPOSE_SYSTEM},
                {"role": "user", "content": decompose_prompt},
            ],
            temperature=0.3,
        )
        data = _parse_json(raw)
        angles_queries: list[list[str]] = data.get("queries_per_angle", [])
    except Exception as e:
        logger.warning("Decompose failed: %s — using fallback queries", e)
        angles_queries = [[topic, f"{topic} overview"], [f"{topic} examples"]]

    # Flatten queries, limit the total
    queries: list[str] = []
    for aq in angles_queries[:5]:
        queries.extend(aq[:2])   # max 2 queries/angle

    all_results: list[WebSearchResult] = []
    for q in queries[:8]:   # hard cap 8 queries
        try:
            r = await ws.search_web(q, search_api_key, provider=search_provider, max_results=3)
            all_results.extend(r)
        except Exception as e:
            logger.warning("Search failed for '%s': %s", q, e)

    return ws.deduplicate_results(all_results)


async def _round2_gap_fill(
    topic: str,
    round1_results: list[WebSearchResult],
    search_api_key: str,
    llm_client,
    search_provider: str = "serpapi",
) -> list[WebSearchResult]:
    """Round 2: Analyze gaps from Round 1, search additionally."""
    context_summary = _build_context(topic, round1_results[:10])
    gap_prompt = f"Topic: {topic}\n\nRound 1 findings summary:\n{context_summary[:2000]}"

    try:
        raw = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": _GAP_ANALYSIS_SYSTEM},
                {"role": "user", "content": gap_prompt},
            ],
            temperature=0.3,
        )
        data = _parse_json(raw)
        gap_queries: list[str] = data.get("gap_queries", [])
    except Exception as e:
        logger.warning("Gap analysis failed: %s", e)
        return []

    all_results: list[WebSearchResult] = []
    for q in gap_queries[:5]:   # max 5 gap queries
        try:
            r = await ws.search_web(q, search_api_key, provider=search_provider, max_results=3)
            all_results.extend(r)
        except Exception as e:
            logger.warning("Gap search failed for '%s': %s", q, e)

    return ws.deduplicate_results(all_results)


async def _round3_verify(
    topic: str,
    all_results: list[WebSearchResult],
    llm_client,
) -> str:
    """Round 3: Cross-check conflicting claims. Returns the conflict notes string."""
    context_summary = _build_context(topic, all_results[:15])
    verify_prompt = f"Topic: {topic}\n\nAll findings:\n{context_summary[:3000]}"

    try:
        raw = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": _VERIFY_SYSTEM},
                {"role": "user", "content": verify_prompt},
            ],
            temperature=0.1,
        )
        data = _parse_json(raw)
        conflicts = data.get("conflicts", [])
        if not conflicts:
            return ""
        lines = ["## Conflicting Claims Found\n"]
        for c in conflicts:
            lines.append(
                f"> [!contradiction]\n"
                f"> **Claim A** ({c.get('source_a', '')}): {c.get('claim_a', '')}\n"
                f"> **Claim B** ({c.get('source_b', '')}): {c.get('claim_b', '')}\n"
                f"> **Verdict**: {c.get('verdict', 'Unresolved')}\n"
            )
        return "\n".join(lines)
    except Exception as e:
        logger.warning("Verify pass failed: %s", e)
        return ""


# ── Helpers ────────────────────────────────────────────────────────────────────

def _parse_json(raw: str) -> dict:
    """Parse JSON from the LLM response (best-effort)."""
    raw = raw.strip()
    if raw.startswith("{"):
        try:
            return json.loads(raw)
        except Exception:
            pass
    # Find the JSON block in a markdown code fence
    import re
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    # Last resort: find any { ... }
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except Exception:
            pass
    return {}


def _build_context(
    topic: str,
    results: list[WebSearchResult],
    extra_notes: str = "",
) -> str:
    if not results:
        base = f"No search results found for: {topic}"
        return base + ("\n\n" + extra_notes if extra_notes else "")

    parts = [f"## Web Search Results for: {topic}\n"]
    for i, r in enumerate(results, 1):
        parts.append(f"### [{i}] {r.title}")
        parts.append(f"URL: {r.url}")
        parts.append(r.snippet[:800])
        parts.append("")

    if extra_notes:
        parts.append(extra_notes)

    return "\n".join(parts)


async def _synthesize(topic: str, context: str, llm_client) -> str:
    """Use the LLM to synthesize a Markdown wiki page from research context."""
    system = _SYNTHESIZE_SYSTEM.format(topic=topic)
    full_content = ""

    try:
        # Use streaming if llm_client supports it
        if hasattr(llm_client, "chat"):
            from ...llm.types import Message

            async for event in llm_client.chat(
                messages=[
                    Message.system(system),
                    Message.user(f"Research topic: {topic}\n\n{context}"),
                ],
            ):
                if hasattr(event, "delta"):
                    full_content += event.delta
        elif hasattr(llm_client, "chat_complete"):
            full_content = await llm_client.chat_complete(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"Research topic: {topic}\n\n{context}"},
                ],
                temperature=0.3,
            )
    except Exception as e:
        logger.error("LLM synthesize error: %s", e)
        full_content = f"# {topic}\n\n*Auto-generated from web research.*\n\n{context}"

    return full_content or f"# {topic}\n\n*Research found no results.*"

