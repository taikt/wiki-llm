"""
Unit tests cho Log Fold service.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from wiki.services.wiki.log_fold import _build_fold_id, _extractive_summarize, _parse_log_entries, run_fold


def _make_log_content(n: int) -> str:
    """Create a fake log.md with n entries (newest first)."""
    entries = []
    for i in range(n):
        day = (i % 28) + 1
        month = (i // 28) + 1
        entries.append(
            f"## [2026-{month:02d}-{day:02d}] ingest | Source {i}\n"
            f"- Source: `raw/source-{i}.md`\n"
            f"- Pages created: [[Page{i}A]], [[Page{i}B]]\n"
            f"- Key insight: Insight for source {i}\n"
        )
    body = "\n".join(entries)
    return f"---\ntype: meta\ntitle: \"Wiki Log\"\n---\n\n# Wiki Log\n\n{body}"


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    (tmp_path / "wiki").mkdir()
    return tmp_path


# ── _parse_log_entries ────────────────────────────────────────────────────────

class TestParseLogEntries:
    def test_parse_basic_entries(self):
        content = _make_log_content(5)
        entries = _parse_log_entries(content)
        assert len(entries) == 5

    def test_entry_fields(self):
        content = _make_log_content(2)
        entries = _parse_log_entries(content)
        e = entries[0]
        assert "date" in e
        assert "operation" in e
        assert "title" in e
        assert "body" in e
        assert e["operation"] == "ingest"

    def test_empty_log(self):
        entries = _parse_log_entries("# Wiki Log\n\nNo entries yet.")
        assert entries == []


# ── _build_fold_id ────────────────────────────────────────────────────────────

class TestBuildFoldId:
    def test_deterministic(self):
        entries = [
            {"date": "2026-04-01"},
            {"date": "2026-04-10"},
            {"date": "2026-04-05"},
        ]
        id1 = _build_fold_id(4, entries)
        id2 = _build_fold_id(4, entries)
        assert id1 == id2

    def test_format(self):
        entries = [{"date": "2026-04-01"}, {"date": "2026-04-16"}]
        fold_id = _build_fold_id(4, entries)
        assert fold_id.startswith("fold-k4-")
        assert "2026-04-01" in fold_id
        assert "2026-04-16" in fold_id
        assert f"-n{len(entries)}" in fold_id

    def test_k_in_id(self):
        entries = [{"date": "2026-04-01"}]
        assert "fold-k3-" in _build_fold_id(3, entries)
        assert "fold-k5-" in _build_fold_id(5, entries)


# ── _extractive_summarize ─────────────────────────────────────────────────────

class TestExtractiveSummarize:
    def test_output_has_frontmatter(self):
        entries = _parse_log_entries(_make_log_content(4))
        result = _extractive_summarize("fold-k2-test", 2, entries, "2026-04-01", "2026-04-04", "2026-04-30")
        assert result.startswith("---")
        assert "type: meta" in result
        assert "batch_exponent: 2" in result

    def test_pages_listed(self):
        content = _make_log_content(4)
        entries = _parse_log_entries(content)
        result = _extractive_summarize("fold-k2-test", 2, entries, "2026-04-01", "2026-04-04", "2026-04-30")
        # Pages from entries must appear
        assert "[[Page0A]]" in result or "[[Page0B]]" in result

    def test_entry_references(self):
        entries = _parse_log_entries(_make_log_content(3))
        result = _extractive_summarize("fold-k2-test", 2, entries, "2026-04-01", "2026-04-03", "2026-04-30")
        assert "## Log Entry References" in result

    def test_key_insights_extracted(self):
        entries = _parse_log_entries(_make_log_content(2))
        result = _extractive_summarize("fold-k1-test", 1, entries, "2026-04-01", "2026-04-02", "2026-04-30")
        assert "Insight for source" in result


# ── run_fold ──────────────────────────────────────────────────────────────────

class TestRunFold:
    async def test_insufficient_entries(self, tmp_project: Path):
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(5))
        result = await run_fold(tmp_project, k=4)   # needs 16, only 5 available
        assert "error" in result
        assert result["fold_id"] is None

    async def test_creates_fold_file(self, tmp_project: Path):
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(16))
        result = await run_fold(tmp_project, k=4)
        assert result.get("entries_folded") == 16
        fold_path = tmp_project / result["fold_path"]
        assert fold_path.exists()

    async def test_idempotency_no_force(self, tmp_project: Path):
        # Create 32 entries so that after fold adds 1 log entry, 16 original entries still remain
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(32))
        r1 = await run_fold(tmp_project, k=4)  # fold entries 0..15
        # Re-read fold_id from the file to verify idempotency
        fold_path = tmp_project / r1["fold_path"]
        assert fold_path.exists()
        r2 = await run_fold(tmp_project, k=4)  # same first 16 entries
        assert r2["already_existed"] is True

    async def test_force_overwrites(self, tmp_project: Path):
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(32))
        r1 = await run_fold(tmp_project, k=4)
        # After fold 1 adds a log entry, fold 2 with force has the same entries because
        # entries[0] (the fold entry) pushes entry[15] out of the batch. Verify the fold file is overwritten.
        fold_path = tmp_project / r1["fold_path"]
        original_content = fold_path.read_text()
        r2 = await run_fold(tmp_project, k=4, force=True)
        # Even if fold_id may differ (log entry added), the file must be rewritten
        assert r2["already_existed"] is False

    async def test_fold_content_is_valid_markdown(self, tmp_project: Path):
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(8))
        result = await run_fold(tmp_project, k=3)
        fold_path = tmp_project / result["fold_path"]
        content = fold_path.read_text()
        assert "# Log Fold:" in content
        assert "## Operations Summary" in content
        assert "## Log Entry References" in content

    async def test_missing_log_file(self, tmp_project: Path):
        result = await run_fold(tmp_project, k=4)
        assert "error" in result

    async def test_fold_logged_in_log_md(self, tmp_project: Path):
        """The fold service does not append the log itself (that's the API layer's job)."""
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(16))
        original_log = (tmp_project / "wiki" / "log.md").read_text()
        await run_fold(tmp_project, k=4)
        # The log does NOT change — append_log_entry only happens in the API layer
        assert (tmp_project / "wiki" / "log.md").read_text() == original_log

    async def test_k3_folds_8_entries(self, tmp_project: Path):
        (tmp_project / "wiki" / "log.md").write_text(_make_log_content(10))
        result = await run_fold(tmp_project, k=3)
        assert result.get("entries_folded") == 8
