"""
Tests: sources_merge — merge sources frontmatter on re-ingest.
"""
import pytest
from wiki.services.wiki.sources_merge import (
    parse_sources,
    write_sources,
    merge_sources_lists,
    merge_sources_into_content,
)


# ── parse_sources ─────────────────────────────────────────────────────────────

def test_parse_inline():
    content = '---\ntitle: A\nsources: ["a.md", "b.md"]\n---\nBody'
    assert parse_sources(content) == ["a.md", "b.md"]


def test_parse_multiline():
    content = '---\ntitle: A\nsources:\n  - a.md\n  - "b.md"\n---\nBody'
    sources = parse_sources(content)
    assert sources == ["a.md", "b.md"]


def test_parse_empty():
    content = '---\ntitle: A\n---\nBody'
    assert parse_sources(content) == []


def test_parse_empty_inline():
    content = '---\nsources: []\n---\nBody'
    assert parse_sources(content) == []


# ── write_sources ─────────────────────────────────────────────────────────────

def test_write_replaces_inline():
    content = '---\nsources: ["old.md"]\n---\nBody'
    result = write_sources(content, ["new.md", "extra.md"])
    assert 'sources: ["new.md", "extra.md"]' in result
    assert "old.md" not in result


def test_write_replaces_multiline():
    content = '---\nsources:\n  - old.md\n---\nBody'
    result = write_sources(content, ["new.md"])
    assert 'sources: ["new.md"]' in result
    assert "old.md" not in result


def test_write_appends_when_missing():
    content = '---\ntitle: A\n---\nBody'
    result = write_sources(content, ["new.md"])
    assert 'sources: ["new.md"]' in result


def test_write_preserves_rest():
    content = '---\ntitle: A\nsources: ["x.md"]\n---\nBody text here'
    result = write_sources(content, ["y.md"])
    assert "Body text here" in result
    assert "title: A" in result


# ── merge_sources_lists ───────────────────────────────────────────────────────

def test_merge_no_dup():
    result = merge_sources_lists(["a.md", "b.md"], ["b.md", "c.md"])
    assert result == ["a.md", "b.md", "c.md"]


def test_merge_case_insensitive():
    result = merge_sources_lists(["A.md"], ["a.md"])
    assert len(result) == 1


def test_merge_preserves_order():
    result = merge_sources_lists(["old.md"], ["new.md"])
    assert result[0] == "old.md"
    assert result[1] == "new.md"


def test_merge_empty_existing():
    result = merge_sources_lists([], ["new.md"])
    assert result == ["new.md"]


# ── merge_sources_into_content ────────────────────────────────────────────────

def test_merge_into_content_adds_existing_sources():
    existing = '---\ntitle: A\nsources: ["old.md"]\n---\nBody'
    new_content = '---\ntitle: A\nsources: ["new.md"]\n---\nBody'
    result = merge_sources_into_content(new_content, existing)
    sources = parse_sources(result)
    assert "old.md" in sources
    assert "new.md" in sources


def test_merge_into_content_no_change_when_superset():
    existing = '---\nsources: ["a.md", "b.md"]\n---\nBody'
    new_content = '---\nsources: ["a.md", "b.md"]\n---\nBody'
    result = merge_sources_into_content(new_content, existing)
    assert result == new_content


def test_merge_into_content_no_existing_sources():
    existing = '---\ntitle: A\n---\nBody'
    new_content = '---\nsources: ["new.md"]\n---\nBody'
    # Existing has no sources → new_content is unchanged
    result = merge_sources_into_content(new_content, existing)
    assert parse_sources(result) == ["new.md"]
