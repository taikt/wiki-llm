"""
Unit tests for Log Manager (wiki/log.md and wiki/index.md auto-update).
"""
from __future__ import annotations

import asyncio
import re
import tempfile
from pathlib import Path

import pytest

from wiki.services.wiki.log_manager import append_log_entry, update_index


# ── append_log_entry ──────────────────────────────────────────────────────────

class TestAppendLogEntry:
    @pytest.fixture
    def tmp_project(self, tmp_path: Path) -> Path:
        (tmp_path / "wiki").mkdir()
        return tmp_path

    async def test_creates_log_file_if_missing(self, tmp_project: Path):
        await append_log_entry(tmp_project, "ingest", "Source A", "raw/a.md", ["wiki/a.md"])
        log_file = tmp_project / "wiki" / "log.md"
        assert log_file.exists()

    async def test_entry_contains_required_fields(self, tmp_project: Path):
        await append_log_entry(
            tmp_project,
            operation="ingest",
            title="My Source",
            source_path="raw/my-source.md",
            created_pages=["wiki/concept-x.md"],
            updated_pages=["wiki/index.md"],
            key_insight="X is important",
        )
        content = (tmp_project / "wiki" / "log.md").read_text()
        assert "ingest" in content
        assert "My Source" in content
        assert "raw/my-source.md" in content
        assert "[[concept-x]]" in content
        assert "[[index]]" in content
        assert "X is important" in content

    async def test_newest_entry_is_at_top(self, tmp_project: Path):
        await append_log_entry(tmp_project, "ingest", "First")
        await append_log_entry(tmp_project, "ingest", "Second")
        content = (tmp_project / "wiki" / "log.md").read_text()
        assert content.index("Second") < content.index("First")

    async def test_multiple_entries_accumulated(self, tmp_project: Path):
        for i in range(5):
            await append_log_entry(tmp_project, "ingest", f"Source {i}")
        content = (tmp_project / "wiki" / "log.md").read_text()
        for i in range(5):
            assert f"Source {i}" in content

    async def test_append_to_existing_log(self, tmp_project: Path):
        log_file = tmp_project / "wiki" / "log.md"
        log_file.write_text("---\ntype: meta\ntitle: \"Wiki Log\"\n---\n\n# Wiki Log\n\n## [2026-01-01] ingest | Old Entry\n- Source: `raw/old.md`\n")
        await append_log_entry(tmp_project, "ingest", "New Entry")
        content = log_file.read_text()
        assert "Old Entry" in content
        assert "New Entry" in content
        # New entry must be above Old Entry
        assert content.index("New Entry") < content.index("Old Entry")

    async def test_no_pages_no_error(self, tmp_project: Path):
        # No created/updated pages
        await append_log_entry(tmp_project, "research", "Topic X")
        content = (tmp_project / "wiki" / "log.md").read_text()
        assert "research" in content
        assert "Topic X" in content


# ── update_index ──────────────────────────────────────────────────────────────

class TestUpdateIndex:
    @pytest.fixture
    def tmp_project(self, tmp_path: Path) -> Path:
        (tmp_path / "wiki").mkdir()
        return tmp_path

    async def test_creates_index_if_missing(self, tmp_project: Path):
        await update_index(tmp_project, ["wiki/foo.md"])
        assert (tmp_project / "wiki" / "index.md").exists()

    async def test_new_pages_added_to_pages_section(self, tmp_project: Path):
        await update_index(tmp_project, ["wiki/foo.md", "wiki/bar.md"])
        content = (tmp_project / "wiki" / "index.md").read_text()
        assert "[[foo|foo]]" in content
        assert "[[bar|bar]]" in content

    async def test_source_added_to_sources_section(self, tmp_project: Path):
        await update_index(tmp_project, ["wiki/result.md"], source_path="raw/article.md")
        content = (tmp_project / "wiki" / "index.md").read_text()
        assert "[[article]]" in content

    async def test_updated_date_in_frontmatter(self, tmp_project: Path):
        await update_index(tmp_project, ["wiki/foo.md"])
        content = (tmp_project / "wiki" / "index.md").read_text()
        assert re.search(r"updated:\s*\d{4}-\d{2}-\d{2}", content)

    async def test_update_existing_index(self, tmp_project: Path):
        index_file = tmp_project / "wiki" / "index.md"
        index_file.write_text(
            "---\ntype: meta\ntitle: \"Wiki Index\"\nupdated: 2026-01-01\n---\n\n# Wiki Index\n\n## Sources\n\n## Pages\n"
        )
        await update_index(tmp_project, ["wiki/new-page.md"])
        content = index_file.read_text()
        assert "[[new-page|new-page]]" in content

    async def test_no_source_path(self, tmp_project: Path):
        """No source_path → only add pages, not sources."""
        await update_index(tmp_project, ["wiki/foo.md"], source_path=None)
        content = (tmp_project / "wiki" / "index.md").read_text()
        assert "[[foo|foo]]" in content
