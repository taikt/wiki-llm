"""
Utils: Language detection — heuristic based on Unicode ranges.

Simple approach: if there are enough CJK characters → Chinese/Japanese/Korean.
No external library to keep dependencies small.
"""
from __future__ import annotations

import re

# CJK Unified Ideographs and common CJK blocks
_CJK_RE = re.compile(
    r"[\u4e00-\u9fff"       # CJK Unified Ideographs
    r"\u3400-\u4dbf"        # CJK Extension A
    r"\uf900-\ufaff"        # CJK Compatibility Ideographs
    r"\u3000-\u303f"        # CJK Symbols and Punctuation
    r"\u3040-\u309f"        # Hiragana
    r"\u30a0-\u30ff]"       # Katakana
)

# Threshold: if > X% chars are CJK → detect as zh
_CJK_THRESHOLD = 0.1


def detect_language(text: str) -> str:
    """
    Detect the language of text.

    Returns:
        "zh" if there are many CJK characters (including Japanese).
        "en" for all other cases.
    """
    if not text:
        return "en"

    stripped = text.strip()
    if not stripped:
        return "en"

    cjk_count = len(_CJK_RE.findall(stripped))
    total = len(stripped)
    ratio = cjk_count / total if total > 0 else 0

    return "zh" if ratio >= _CJK_THRESHOLD else "en"
