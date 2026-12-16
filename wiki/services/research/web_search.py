"""
Research: Web Search — web search using Tavily or SerpAPI.

Ported from TypeScript llm_wiki src/services/research/web-search.ts.
Supported providers: "tavily" | "serpapi"
"""
from __future__ import annotations

import logging
from urllib.parse import quote_plus

import httpx

from ...domain.models import WebSearchResult

logger = logging.getLogger(__name__)

_TAVILY_URL = "https://api.tavily.com/search"
_SERPAPI_URL = "https://serpapi.com/search"


async def tavily_search(
    query: str,
    api_key: str,
    max_results: int = 5,
    search_depth: str = "basic",
) -> list[WebSearchResult]:
    """
    Search the web via the Tavily API.

    Args:
        query:        Search query
        api_key:      Tavily API key
        max_results:  Max number of results
        search_depth: "basic" or "advanced"

    Returns:
        List WebSearchResult
    """
    if not api_key:
        raise ValueError("TAVILY_API_KEY is not configured.")

    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": False,
        "include_raw_content": False,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.post(_TAVILY_URL, json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as e:
            logger.error("Tavily API HTTP error %s: %s", e.response.status_code, e.response.text)
            raise
        except httpx.RequestError as e:
            logger.error("Tavily API request error: %s", e)
            raise

    results: list[WebSearchResult] = []
    for item in data.get("results", []):
        results.append(
            WebSearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
                source=item.get("url", ""),
            )
        )

    return results


async def serpapi_search(
    query: str,
    api_key: str,
    max_results: int = 5,
) -> list[WebSearchResult]:
    """
    Search the web via SerpAPI (Google Search).

    Args:
        query:       Search query
        api_key:     SerpAPI key
        max_results: Max number of results (max 10)

    Returns:
        List WebSearchResult
    """
    if not api_key:
        raise ValueError("SERPAPI_KEY is not configured.")

    params = {
        "q": query,
        "api_key": api_key,
        "num": min(max_results, 10),
        "engine": "google",
        "safe": "active",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(_SERPAPI_URL, params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as e:
            logger.error("SerpAPI HTTP error %s: %s", e.response.status_code, e.response.text)
            raise
        except httpx.RequestError as e:
            logger.error("SerpAPI request error: %s", e)
            raise

    results: list[WebSearchResult] = []
    for item in data.get("organic_results", []):
        results.append(
            WebSearchResult(
                title=item.get("title", ""),
                url=item.get("link", ""),
                snippet=item.get("snippet", ""),
                source=item.get("link", ""),
            )
        )

    return results


async def search_web(
    query: str,
    api_key: str,
    provider: str = "serpapi",
    max_results: int = 5,
) -> list[WebSearchResult]:
    """
    Unified web search — auto-select the provider.

    Args:
        query:       Query
        api_key:     API key corresponding to the provider
        provider:    "serpapi" | "tavily"
        max_results: Number of results

    Returns:
        List WebSearchResult
    """
    if provider == "tavily":
        return await tavily_search(query, api_key, max_results=max_results)
    elif provider == "serpapi":
        return await serpapi_search(query, api_key, max_results=max_results)
    else:
        raise ValueError(f"Unsupported web search provider: '{provider}'. Use 'serpapi' or 'tavily'.")


def deduplicate_results(results: list[WebSearchResult]) -> list[WebSearchResult]:
    """Dedup theo URL."""
    seen: set[str] = set()
    out: list[WebSearchResult] = []
    for r in results:
        if r.url not in seen:
            seen.add(r.url)
            out.append(r)
    return out
