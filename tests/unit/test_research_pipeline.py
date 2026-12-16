"""
Unit tests cho Multi-round Research Pipeline.
"""
from __future__ import annotations

import pytest

from wiki.domain.models import ResearchTask, WebSearchResult
from wiki.services.research.pipeline import (
    _build_context,
    _parse_json,
    _round1_broad,
    _round2_gap_fill,
    _round3_verify,
    execute_research,
)
from wiki.services.research import web_search as ws


# ── Mocks ─────────────────────────────────────────────────────────────────────

class MockLlmClient:
    """Fake LLM client returns properly structured JSON."""

    def __init__(self, responses: dict[str, str] | None = None):
        self._responses = responses or {}
        self.calls: list[dict] = []

    async def chat_complete(self, messages: list[dict], temperature=0.3) -> str:
        self.calls.append({"messages": messages, "temperature": temperature})
        last_msg = messages[-1]["content"]
        # Return the response corresponding to the system prompt
        system = messages[0]["content"] if messages else ""
        if "decompose" in system.lower() or "angles" in system.lower():
            return '{"angles": ["technical", "history"], "queries_per_angle": [["query1a", "query1b"], ["query2a"]]}'
        if "gap" in system.lower():
            return '{"gaps": ["missing detail"], "gap_queries": ["fill gap query"]}'
        if "verify" in system.lower() or "fact-checker" in system.lower():
            return '{"conflicts": [], "verified_facts": ["fact1"]}'
        return "# Result\n\nSynthesized content."


class MockLlmClientWithConflicts(MockLlmClient):
    async def chat_complete(self, messages, temperature=0.3) -> str:
        self.calls.append({"messages": messages})
        system = messages[0]["content"] if messages else ""
        if "fact-checker" in system.lower():
            return '{"conflicts": [{"claim_a": "A says X", "source_a": "http://a.com", "claim_b": "B says Y", "source_b": "http://b.com", "verdict": "Unresolved"}], "verified_facts": []}'
        return '{"angles": [], "queries_per_angle": []}'


async def _mock_tavily_search(query, api_key, max_results=5, search_depth="basic"):
    return [
        WebSearchResult(title=f"Result for {query}", url=f"http://example.com/{query}", snippet="snippet", source="")
    ]


# ── _parse_json ────────────────────────────────────────────────────────────────

class TestParseJson:
    def test_plain_json(self):
        assert _parse_json('{"key": "val"}') == {"key": "val"}

    def test_json_in_code_fence(self):
        raw = '```json\n{"key": "val"}\n```'
        assert _parse_json(raw) == {"key": "val"}

    def test_json_embedded_in_text(self):
        raw = 'Here is the result: {"key": "val"} done.'
        assert _parse_json(raw) == {"key": "val"}

    def test_invalid_json_returns_empty(self):
        assert _parse_json("not json at all") == {}

    def test_empty_string(self):
        assert _parse_json("") == {}


# ── _build_context ─────────────────────────────────────────────────────────────

class TestBuildContext:
    def test_empty_results(self):
        result = _build_context("AI", [])
        assert "No search results" in result
        assert "AI" in result

    def test_with_results(self):
        results = [
            WebSearchResult(title="Article", url="http://x.com", snippet="snippet text", source="")
        ]
        context = _build_context("AI", results)
        assert "Article" in context
        assert "http://x.com" in context
        assert "snippet text" in context

    def test_extra_notes_appended(self):
        context = _build_context("AI", [], extra_notes="## Conflicts\n- none")
        assert "Conflicts" in context

    def test_snippet_truncated_at_800_chars(self):
        long_snippet = "x" * 2000
        results = [WebSearchResult(title="T", url="u", snippet=long_snippet, source="")]
        context = _build_context("AI", results)
        # snippet is truncated after 800 chars
        assert "x" * 801 not in context


# ── _round3_verify ─────────────────────────────────────────────────────────────

class TestRound3Verify:
    async def test_no_conflicts_returns_empty(self):
        results = [WebSearchResult(title="T", url="u", snippet="s", source="")]
        notes = await _round3_verify("AI", results, MockLlmClient())
        assert notes == ""

    async def test_conflicts_produce_callouts(self):
        results = [WebSearchResult(title="T", url="u", snippet="s", source="")]
        notes = await _round3_verify("AI", results, MockLlmClientWithConflicts())
        assert "[!contradiction]" in notes
        assert "Claim A" in notes
        assert "Claim B" in notes

    async def test_llm_failure_returns_empty(self):
        class FailLlm:
            async def chat_complete(self, messages, temperature=0.1):
                raise RuntimeError("timeout")

        notes = await _round3_verify("AI", [], FailLlm())
        assert notes == ""


# ── execute_research (integration with mocked search) ──────────────────────────

class TestExecuteResearch:
    async def test_returns_required_fields(self, monkeypatch):
        monkeypatch.setattr("wiki.services.research.pipeline.ws.tavily_search", _mock_tavily_search)
        monkeypatch.setattr("wiki.services.research.pipeline.ws.deduplicate_results", lambda x: x)

        task = ResearchTask(topic="Machine Learning")
        result = await execute_research(task, MockLlmClient(), "fake-key")

        assert result["topic"] == "Machine Learning"
        assert "page_path" in result
        assert "content" in result
        assert result["sources"] >= 0
        assert result["rounds"] == 3

    async def test_page_path_is_slugified(self, monkeypatch):
        monkeypatch.setattr("wiki.services.research.pipeline.ws.tavily_search", _mock_tavily_search)
        monkeypatch.setattr("wiki.services.research.pipeline.ws.deduplicate_results", lambda x: x)

        task = ResearchTask(topic="Deep Learning Models")
        result = await execute_research(task, MockLlmClient(), "fake-key")
        assert result["page_path"] == "wiki/deep-learning-models.md"

    async def test_fallback_on_search_failure(self, monkeypatch):
        async def failing_search(*args, **kwargs):
            raise RuntimeError("network error")

        monkeypatch.setattr("wiki.services.research.pipeline.ws.tavily_search", failing_search)
        monkeypatch.setattr("wiki.services.research.pipeline.ws.deduplicate_results", lambda x: x)

        task = ResearchTask(topic="Anything")
        result = await execute_research(task, MockLlmClient(), "fake-key")
        # Still returns results (graceful fallback)
        assert "content" in result
        assert result["sources"] == 0
