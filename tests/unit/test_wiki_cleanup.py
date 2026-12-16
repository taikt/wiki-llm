"""
Tests: wiki_cleanup — clean up wikilinks and the index when a page is deleted.
"""
import pytest

from wiki.services.wiki.cleanup import (
    DeletedPageInfo,
    normalize_key,
    build_deleted_keys,
    extract_frontmatter_title,
    clean_index_listing,
    strip_deleted_wikilinks,
)


# ── normalize_key ─────────────────────────────────────────────────────────────

def test_normalize_key_case():
    assert normalize_key("KV Cache") == "kvcache"


def test_normalize_key_hyphen():
    assert normalize_key("kv-cache") == "kvcache"


def test_normalize_key_underscore():
    assert normalize_key("kv_cache") == "kvcache"


def test_normalize_key_mixed():
    assert normalize_key("KV Cache") == normalize_key("kv-cache") == normalize_key("kv_cache")


# ── build_deleted_keys ────────────────────────────────────────────────────────

def test_build_deleted_keys_both_forms():
    keys = build_deleted_keys([DeletedPageInfo(slug="kv-cache", title="KV Cache")])
    assert "kvcache" in keys


def test_build_deleted_keys_empty_title():
    keys = build_deleted_keys([DeletedPageInfo(slug="ai-safety", title="")])
    assert "aisafety" in keys


def test_build_deleted_keys_multiple():
    keys = build_deleted_keys([
        DeletedPageInfo(slug="a-b", title="A B"),
        DeletedPageInfo(slug="c-d", title="C D"),
    ])
    assert len(keys) == 2  # 2 unique keys (ab == AB, cd == CD)


# ── extract_frontmatter_title ──────────────────────────────────────────────────

def test_extract_title_plain():
    assert extract_frontmatter_title("title: KV Cache\n") == "KV Cache"


def test_extract_title_quoted():
    assert extract_frontmatter_title('title: "KV Cache"\n') == "KV Cache"


def test_extract_title_missing():
    assert extract_frontmatter_title("no title here") == ""


# ── clean_index_listing ───────────────────────────────────────────────────────

def test_clean_index_removes_deleted():
    keys = build_deleted_keys([DeletedPageInfo(slug="kv-cache", title="KV Cache")])
    text = "## Pages\n- [[KV Cache]] description\n- [[CUDA]] other\n"
    result = clean_index_listing(text, keys)
    assert "[[KV Cache]]" not in result
    assert "[[CUDA]]" in result


def test_clean_index_title_form():
    """Title-form wikilink is deleted when the slug matches."""
    keys = build_deleted_keys([DeletedPageInfo(slug="kv-cache", title="KV Cache")])
    text = "- [[KV Cache]] some page\n- [[Other]] other"
    result = clean_index_listing(text, keys)
    assert "[[KV Cache]]" not in result


def test_clean_index_no_false_positive():
    """Bug B fix: [[OpenAI]] is not deleted when deleting 'ai'."""
    keys = build_deleted_keys([DeletedPageInfo(slug="ai", title="AI")])
    text = "- [[OpenAI]] big company\n- [[Constitutional AI]] concept\n"
    result = clean_index_listing(text, keys)
    assert "[[OpenAI]]" in result
    assert "[[Constitutional AI]]" in result


def test_clean_index_empty_keys():
    text = "- [[Any Page]] whatever\n"
    assert clean_index_listing(text, set()) == text


def test_clean_index_preserves_headers():
    keys = build_deleted_keys([DeletedPageInfo(slug="gone", title="Gone")])
    text = "## Pages\n- [[Gone]] page\n## Sources\n- [[Source]] file"
    result = clean_index_listing(text, keys)
    assert "## Pages" in result
    assert "## Sources" in result


# ── strip_deleted_wikilinks ───────────────────────────────────────────────────

def test_strip_plain_wikilink():
    keys = build_deleted_keys([DeletedPageInfo(slug="deleted", title="Deleted")])
    result = strip_deleted_wikilinks("See [[deleted]] here.", keys)
    assert "[[deleted]]" not in result
    assert "deleted" in result   # plain text remains


def test_strip_display_wikilink():
    keys = build_deleted_keys([DeletedPageInfo(slug="deleted", title="")])
    result = strip_deleted_wikilinks("See [[deleted|Gone Page]] here.", keys)
    assert "[[deleted|Gone Page]]" not in result
    assert "Gone Page" in result  # display text preserved


def test_strip_preserves_surviving():
    keys = build_deleted_keys([DeletedPageInfo(slug="deleted", title="")])
    result = strip_deleted_wikilinks("[[deleted]] and [[kept]]", keys)
    assert "[[deleted]]" not in result
    assert "[[kept]]" in result


def test_strip_no_false_positive_openai():
    """Bug B: [[OpenAI]] is not deleted when deleting 'ai'."""
    keys = build_deleted_keys([DeletedPageInfo(slug="ai", title="AI")])
    result = strip_deleted_wikilinks("See [[OpenAI]] for details.", keys)
    assert "[[OpenAI]]" in result


def test_strip_empty_keys():
    text = "[[Any Link]] here"
    assert strip_deleted_wikilinks(text, set()) == text
