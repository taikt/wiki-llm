"""
Utils: Output language directive — create a system prompt directive for the LLM.

Based on content/config → instruct the LLM to answer in the appropriate language.
"""
from __future__ import annotations

from .detect_language import detect_language

_DIRECTIVES: dict[str, str] = {
    "en": "Always respond in English.",
    "zh": "请始终用中文回答。",
    "vi": "Hãy luôn trả lời bằng tiếng Việt.",
    "ja": "常に日本語で回答してください。",
    "ko": "항상 한국어로 답변해 주세요.",
}

_DEFAULT_DIRECTIVE = _DIRECTIVES["en"]


def get_language_directive(lang: str) -> str:
    """Return a directive string for the LLM system prompt per language code."""
    return _DIRECTIVES.get(lang, _DEFAULT_DIRECTIVE)


def build_language_directive(
    content: str,
    lang_override: str | None = None,
) -> str:
    """
    Create a language directive for the LLM based on content.

    Args:
        content:        Text to detect the language from.
        lang_override:  Force a specific language code (skip detection).

    Returns:
        Directive string to add to the system prompt.
        Example: "Always respond in English."
    """
    lang = lang_override or detect_language(content)
    return get_language_directive(lang)
