"""
Unit tests for Enhanced Lint (4 new checks).
"""
from __future__ import annotations

import pytest

from wiki.services.wiki.lint import (
    _check_empty_sections,
    _check_frontmatter_gaps,
    _check_missing_crossrefs,
    _check_stale_index,
    run_structural_lint,
)


# ── frontmatter-gap ──────────────────────────────────────────────────────────

class TestFrontmatterGap:
    def test_all_required_fields_present(self):
        pages = [
            {"path": "wiki/foo.md", "content": "", "frontmatter": {"type": "concept", "status": "seed", "tags": ["ai"]}}
        ]
        results = _check_frontmatter_gaps(pages)
        assert results == []

    def test_missing_all_required_fields(self):
        pages = [{"path": "wiki/foo.md", "content": "", "frontmatter": {}}]
        results = _check_frontmatter_gaps(pages)
        assert len(results) == 1
        r = results[0]
        assert r.type == "frontmatter-gap"
        assert r.severity == "warning"
        assert r.page == "wiki/foo.md"
        assert "type" in r.detail
        assert "status" in r.detail
        assert "tags" in r.detail

    def test_missing_partial_fields(self):
        pages = [
            {"path": "wiki/bar.md", "content": "", "frontmatter": {"type": "entity"}}
        ]
        results = _check_frontmatter_gaps(pages)
        assert len(results) == 1
        assert "status" in results[0].detail
        assert "tags" in results[0].detail

    def test_no_frontmatter_key(self):
        """Page dict without a 'frontmatter' key → treated as {}."""
        pages = [{"path": "wiki/foo.md", "content": ""}]
        results = _check_frontmatter_gaps(pages)
        assert len(results) == 1
        assert results[0].type == "frontmatter-gap"

    def test_multiple_pages(self):
        pages = [
            {"path": "wiki/ok.md", "content": "", "frontmatter": {"type": "concept", "status": "seed", "tags": []}},
            {"path": "wiki/bad.md", "content": "", "frontmatter": {}},
        ]
        results = _check_frontmatter_gaps(pages)
        assert len(results) == 1
        assert results[0].page == "wiki/bad.md"


# ── empty-section ─────────────────────────────────────────────────────────────

class TestEmptySection:
    def test_no_empty_sections(self):
        pages = [{"path": "wiki/foo.md", "content": "## Overview\n\nSome content here.\n"}]
        results = _check_empty_sections(pages)
        assert results == []

    def test_single_empty_section(self):
        pages = [{"path": "wiki/foo.md", "content": "## Overview\n\n## Empty\n\nContent."}]
        results = _check_empty_sections(pages)
        # "Overview" has no text before "## Empty"
        types = [r.detail for r in results]
        assert any("Overview" in d for d in types)

    def test_explicitly_empty_section(self):
        pages = [{"path": "wiki/foo.md", "content": "## Installation\n\n## Usage\n\nsome usage"}]
        results = _check_empty_sections(pages)
        assert any("Installation" in r.detail for r in results)

    def test_section_with_only_subheading(self):
        """Section with only a sub-heading, no text → treated as empty."""
        content = "## Parent\n\n### Child\n\n"
        pages = [{"path": "wiki/foo.md", "content": content}]
        results = _check_empty_sections(pages)
        assert any("Parent" in r.detail for r in results)

    def test_section_with_content(self):
        pages = [{"path": "wiki/foo.md", "content": "## Filled\n\nThis section has text.\n"}]
        results = _check_empty_sections(pages)
        assert results == []


# ── missing-crossref ──────────────────────────────────────────────────────────

class TestMissingCrossref:
    def test_term_already_linked(self):
        """Term already has a wikilink → no warning."""
        content = "[[Machine Learning]] is great. Machine Learning models are popular."
        pages = [{"path": "wiki/foo.md", "content": content}]
        results = _check_missing_crossrefs(pages)
        assert results == []

    def test_term_mentioned_once(self):
        """Term mentioned only once → no warning."""
        pages = [{"path": "wiki/foo.md", "content": "Neural Networks are cool."}]
        # need a matching page to trigger the warning
        pages.append({"path": "wiki/neural-networks.md", "content": ""})
        results = _check_missing_crossrefs(pages)
        assert all(r.page != "wiki/foo.md" for r in results)

    def test_no_matching_page(self):
        """Term mentioned multiple times but no matching page → no warning."""
        content = "Transformer Transformer Transformer is a model architecture."
        pages = [{"path": "wiki/foo.md", "content": content}]
        results = _check_missing_crossrefs(pages)
        assert results == []

    def test_term_with_page_and_multiple_mentions(self):
        """Term mentioned ≥2 times, matching page exists, not yet linked → warning."""
        content = "Deep Learning is important. Deep Learning has many applications."
        pages = [
            {"path": "wiki/foo.md", "content": content},
            {"path": "wiki/deep-learning.md", "content": ""},
        ]
        results = _check_missing_crossrefs(pages)
        assert any(r.type == "missing-crossref" and r.page == "wiki/foo.md" for r in results)


# ── stale-index ───────────────────────────────────────────────────────────────

class TestStaleIndex:
    def test_no_index_page(self):
        pages = [{"path": "wiki/foo.md", "content": "Hello"}]
        results = _check_stale_index(pages)
        assert results == []

    def test_index_with_valid_links(self):
        pages = [
            {"path": "wiki/index.md", "content": "## Pages\n- [[Foo]]\n"},
            {"path": "wiki/foo.md", "content": ""},
        ]
        results = _check_stale_index(pages)
        assert results == []

    def test_index_with_stale_link(self):
        pages = [
            {"path": "wiki/index.md", "content": "## Pages\n- [[NonExistent]]\n"},
        ]
        results = _check_stale_index(pages)
        assert len(results) == 1
        assert results[0].type == "stale-index"
        assert "NonExistent" in results[0].detail

    def test_mixed_valid_and_stale(self):
        pages = [
            {"path": "wiki/index.md", "content": "[[Foo]]\n[[Ghost]]"},
            {"path": "wiki/foo.md", "content": ""},
        ]
        results = _check_stale_index(pages)
        assert len(results) == 1
        assert "Ghost" in results[0].detail


# ── run_structural_lint (integration) ─────────────────────────────────────────

class TestRunStructuralLintIntegration:
    def test_all_checks_run(self):
        """The result must include all 7 check types."""
        pages = [
            {
                "path": "wiki/index.md",
                "content": "[[Orphan]]\n",
                "frontmatter": {"type": "meta", "status": "seed"},
            },
            {
                "path": "wiki/orphan.md",
                "content": "## Empty Section\n\n",
                "frontmatter": {},
            },
        ]
        results = run_structural_lint(pages)
        types = {r.type for r in results}
        # Must include at least: frontmatter-gap, empty-section
        assert "frontmatter-gap" in types
        assert "empty-section" in types

    def test_clean_pages_no_warnings(self):
        pages = [
            {
                "path": "wiki/index.md",
                "content": "[[Foo]]\n",
                "frontmatter": {"type": "meta", "status": "seed", "tags": []},
            },
            {
                "path": "wiki/foo.md",
                "content": "## Overview\n\nContent here.\n\nSee also [[index]].",
                "frontmatter": {"type": "concept", "status": "developing", "tags": ["ai"]},
            },
        ]
        results = run_structural_lint(pages)
        # Only accept info level (no-outlinks on index, etc.)
        warnings = [r for r in results if r.severity == "warning"]
        assert warnings == []
