"""
Search: BM25 full-text search — ported from TypeScript llm_wiki src/services/search/bm25-search.ts.

Features:
- Tokenize English: lowercase + split words
- Tokenize Vietnamese/accented Latin: strip diacritics → lowercase ASCII
- Tokenize Chinese/CJK: bigram
- FILENAME_EXACT_BONUS: boost when the query matches a filename exactly
- PHRASE_IN_TITLE / PHRASE_IN_CONTENT: boost when the query phrase appears
- TITLE_TOKEN_WEIGHT: tokens in the title are weighted more than content
"""
from __future__ import annotations

import math
import re
import unicodedata
from pathlib import Path

from ...domain.models import SearchResult

# ── Constants (same as the TypeScript original) ──────────────────────────────
BM25_K1 = 1.5
BM25_B = 0.75

FILENAME_EXACT_BONUS = 200.0
PHRASE_IN_TITLE = 50.0
PHRASE_IN_CONTENT = 20.0
PHRASE_IN_CONTENT_CAP = 10   # max occurrences counted toward score

TITLE_TOKEN_WEIGHT = 5
CONTENT_TOKEN_WEIGHT = 1

# ── Stop words ─────────────────────────────────────────────────────────────────
_STOP_EN = frozenset(
    "a an the is are was were be been being have has had do does did will would shall "
    "should may might must can could of to in for on with at by from as it its this "
    "that these those i we you he she they my our your his her their what which who "
    "how when where why not no nor so yet both either neither and or but if then else "
    "than though although because since while after before".split()
)

_STOP_ZH = frozenset(
    "的 了 在 是 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好 自己 这".split()
)

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
_WORD_RE = re.compile(r"[a-zA-Z0-9_\-]+")
# Match consecutive Unicode letter sequences (including Vietnamese, accented Latin)
_UNICODE_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def _strip_diacritics(text: str) -> str:
    """Strip diacritics/accents: 'Hàng' → 'Hang', 'sức' → 'suc'."""
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def tokenize(text: str) -> list[str]:
    """Tokenize text: Unicode words (incl. Vietnamese) + CJK bigram."""
    tokens: list[str] = []
    # Unicode word tokens — including Vietnamese and accented Latin
    for m in _UNICODE_WORD_RE.finditer(text):
        word = m.group()
        # Strip diacritics + lowercase → ASCII-friendly tokens
        normalized = _strip_diacritics(word).lower()
        # Split again with ASCII regex (in case of joins)
        for t in _WORD_RE.findall(normalized):
            if t not in _STOP_EN and len(t) > 1:
                tokens.append(t)
    # CJK bigrams
    cjk_chars = [c for c in text if _CJK_RE.match(c)]
    for i in range(len(cjk_chars) - 1):
        bigram = cjk_chars[i] + cjk_chars[i + 1]
        if bigram not in _STOP_ZH:
            tokens.append(bigram)
    return tokens


# ── BM25 index ─────────────────────────────────────────────────────────────────

class _Doc:
    __slots__ = ("path", "title", "title_tokens", "content_tokens", "raw_title", "raw_content")

    def __init__(
        self,
        path: str,
        title: str,
        content: str,
    ) -> None:
        self.path = path
        self.raw_title = title
        self.raw_content = content
        self.title_tokens = tokenize(title)
        self.content_tokens = tokenize(content)


class BM25Index:
    """
    In-memory BM25 index for a project's wiki pages.

    Needs rebuilding whenever pages change (call rebuild()).
    """

    def __init__(self) -> None:
        self._docs: list[_Doc] = []
        self._tf_title: list[dict[str, int]] = []
        self._tf_content: list[dict[str, int]] = []
        self._df: dict[str, int] = {}
        self._avg_len_title: float = 1.0
        self._avg_len_content: float = 1.0

    def build(self, pages: list[dict]) -> None:
        """
        Build the index from a list of {path, title, content}.

        Args:
            pages: [{"path": str, "title": str, "content": str}]
        """
        self._docs = []
        self._tf_title = []
        self._tf_content = []
        self._df = {}

        for p in pages:
            doc = _Doc(
                path=p.get("path", ""),
                title=p.get("title", ""),
                content=p.get("content", ""),
            )
            self._docs.append(doc)

            tf_title: dict[str, int] = {}
            for t in doc.title_tokens:
                tf_title[t] = tf_title.get(t, 0) + 1
            self._tf_title.append(tf_title)

            tf_content: dict[str, int] = {}
            for t in doc.content_tokens:
                tf_content[t] = tf_content.get(t, 0) + 1
            self._tf_content.append(tf_content)

        # Document frequency
        for tf_t, tf_c in zip(self._tf_title, self._tf_content):
            combined = set(tf_t) | set(tf_c)
            for term in combined:
                self._df[term] = self._df.get(term, 0) + 1

        # Avg lengths
        if self._docs:
            self._avg_len_title = sum(
                len(d.title_tokens) * TITLE_TOKEN_WEIGHT for d in self._docs
            ) / len(self._docs)
            self._avg_len_content = sum(
                len(d.content_tokens) * CONTENT_TOKEN_WEIGHT for d in self._docs
            ) / len(self._docs)
        else:
            self._avg_len_title = 1.0
            self._avg_len_content = 1.0

    def search(self, query: str, top_k: int = 20) -> list[SearchResult]:
        """BM25 search + bonuses → top_k results."""
        if not self._docs:
            return []

        query_tokens = tokenize(query)
        query_lower = query.lower().strip()
        # Diacritic-free version for more flexible matching (e.g., "suc chua" matches "sức chứa")
        query_norm = _strip_diacritics(query_lower).strip()
        N = len(self._docs)
        scores: list[float] = [0.0] * N

        for token in query_tokens:
            df_t = self._df.get(token, 0)
            if df_t == 0:
                continue
            idf = math.log((N - df_t + 0.5) / (df_t + 0.5) + 1.0)

            for i, doc in enumerate(self._docs):
                # Title BM25
                tf_t = self._tf_title[i].get(token, 0) * TITLE_TOKEN_WEIGHT
                len_t = len(doc.title_tokens) * TITLE_TOKEN_WEIGHT
                denom_t = tf_t + BM25_K1 * (1 - BM25_B + BM25_B * len_t / max(self._avg_len_title, 1))
                bm25_t = idf * (tf_t * (BM25_K1 + 1)) / max(denom_t, 1e-9)

                # Content BM25
                tf_c = self._tf_content[i].get(token, 0) * CONTENT_TOKEN_WEIGHT
                len_c = len(doc.content_tokens) * CONTENT_TOKEN_WEIGHT
                denom_c = tf_c + BM25_K1 * (1 - BM25_B + BM25_B * len_c / max(self._avg_len_content, 1))
                bm25_c = idf * (tf_c * (BM25_K1 + 1)) / max(denom_c, 1e-9)

                scores[i] += bm25_t + bm25_c

        results: list[SearchResult] = []
        for i, doc in enumerate(self._docs):
            score = scores[i]

            # Filename exact match bonus (normalize diacritics to match file names)
            stem = _strip_diacritics(Path(doc.path).stem).lower()
            if query_norm == stem or query_norm == stem.replace("-", " "):
                score += FILENAME_EXACT_BONUS
            elif query_lower == Path(doc.path).stem.lower() or query_lower == Path(doc.path).stem.lower().replace("-", " "):
                score += FILENAME_EXACT_BONUS

            # Phrase in title — match both the original and diacritic-free forms
            title_lower = doc.raw_title.lower()
            title_norm = _strip_diacritics(title_lower)
            if query_lower in title_lower or (query_norm and query_norm in title_norm):
                score += PHRASE_IN_TITLE

            # Phrase in content — match both the original and diacritic-free forms
            content_lower = doc.raw_content.lower()
            content_norm = _strip_diacritics(content_lower)
            # Prefer matches with diacritics
            occ = content_lower.count(query_lower)
            if occ == 0 and query_norm:
                occ = content_norm.count(query_norm)
            occurrences = min(occ, PHRASE_IN_CONTENT_CAP)
            score += occurrences * PHRASE_IN_CONTENT

            if score > 0:
                # Snippet: try the diacritic position first, fall back to diacritic-free
                snippet_query = query_lower if query_lower in content_lower else query_norm
                snippet = _make_snippet(doc.raw_content, snippet_query)
                results.append(
                    SearchResult(
                        path=doc.path,
                        title=doc.raw_title or Path(doc.path).stem,
                        snippet=snippet,
                        title_match=query_lower in title_lower or (bool(query_norm) and query_norm in title_norm),
                        score=score,
                    )
                )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]


def _make_snippet(content: str, query: str, context_chars: int = 150) -> str:
    """Extract a snippet around the first occurrence of the query."""
    pos = content.lower().find(query)
    if pos < 0:
        return content[:context_chars].replace("\n", " ")
    start = max(0, pos - context_chars // 2)
    end = min(len(content), pos + len(query) + context_chars // 2)
    snippet = content[start:end].replace("\n", " ")
    if start > 0:
        snippet = "..." + snippet
    if end < len(content):
        snippet += "..."
    return snippet
