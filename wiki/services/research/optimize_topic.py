"""
Research: Optimize Topic — use the LLM to generate a research topic and search queries
from a knowledge gap and wiki context.

Ported from TypeScript llm_wiki src/lib/optimize-research-topic.ts.

Input:  gap (title, description, type) + wiki overview/purpose
Output: {"topic": str, "search_queries": list[str]}
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)


async def optimize_research_topic(
    llm_client,
    gap_title: str,
    gap_description: str,
    gap_type: str,
    *,
    overview: str = "",
    purpose: str = "",
) -> dict:
    """
    Use the LLM to generate a research topic and search queries from a knowledge gap.

    Args:
        llm_client:      LLM client (has a .chat(messages) method → str or async iterable)
        gap_title:       Knowledge gap title (e.g. "3 isolated pages")
        gap_description: Detailed description of the gap
        gap_type:        Gap type: "isolated-node" | "sparse-community" | "bridge-node"
        overview:        Current wiki overview content (optional)
        purpose:         Purpose of the wiki (optional)

    Returns:
        dict with:
            "topic"          — 1 sentence describing the topic to research
            "search_queries" — 3 search queries optimized for web search engines
    """
    sections = [
        "You are a research assistant. Given a knowledge gap in a personal wiki, "
        "generate a precise research topic and 3 web search queries.",
        "",
    ]

    if purpose:
        sections += [f"## Wiki Purpose\n{purpose}", ""]
    if overview:
        sections += [f"## Current Wiki Overview\n{overview[:1500]}", ""]

    sections += [
        "## Knowledge Gap",
        f"Type: {gap_type}",
        f"Title: {gap_title}",
        f"Description: {gap_description}",
        "",
        "## Task",
        "Generate a topic and search queries specific to this wiki's domain and purpose.",
        "Topic: one precise sentence describing what information fills this gap.",
        "Queries: keyword-rich, specific, optimized for web search engines.",
        "",
        "## Output Format (STRICT — EXACTLY 4 lines, no other text)",
        "TOPIC: <one sentence>",
        "QUERY: <query 1>",
        "QUERY: <query 2>",
        "QUERY: <query 3>",
    ]

    prompt = "\n".join(sections)
    messages = [{"role": "user", "content": prompt}]

    try:
        result = await _call_llm(llm_client, messages)
    except Exception as e:
        logger.warning("optimize_research_topic LLM call failed: %s — falling back", e)
        return {"topic": gap_title, "search_queries": [gap_title]}

    # Parse response
    topic_match = re.search(r"^TOPIC:\s*(.+)$", result, re.MULTILINE)
    query_matches = re.findall(r"^QUERY:\s*(.+)$", result, re.MULTILINE)

    topic = topic_match.group(1).strip() if topic_match else gap_title
    search_queries = [q.strip() for q in query_matches[:3] if q.strip()]

    if not search_queries:
        search_queries = [topic]

    return {"topic": topic, "search_queries": search_queries}


async def _call_llm(llm_client, messages: list[dict]) -> str:
    """
    Call the LLM and return the full response string.
    Supports both sync return and async streaming.
    """
    import inspect

    result = llm_client.chat(messages)

    # If coroutine — await
    if inspect.isawaitable(result):
        return await result

    # If async generator — collect tokens
    if hasattr(result, "__aiter__"):
        text = ""
        async for chunk in result:
            text += chunk if isinstance(chunk, str) else getattr(chunk, "content", "")
        return text

    # Sync return
    return str(result)
