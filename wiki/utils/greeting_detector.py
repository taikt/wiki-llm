"""
Utils: Greeting Detector — detect messages that are just greetings.

Ported from TypeScript llm_wiki src/lib/greeting-detector.ts.

The chat endpoint uses this module to skip the wiki retrieval pipeline
for short greetings like "hi", "你好", "안녕" — no information need.

Rules:
  - Whole-string match (sau trim + strip trailing punct)
  - Max 20 chars (avoid false positives with "hi, how do I train a transformer?")
  - Supports: EN / ZH / JA / KO / European
  - Deterministic, no LLM call needed
"""
from __future__ import annotations

import re

_MAX_GREETING_LEN = 20

# Trailing punctuation / emoji-ish tails users often append to greetings
_TRAILING_PUNCT = re.compile(
    r"[\s!！。.?？~,，、;；:：\u3002\uFF01\uFF1F]+$",
    re.UNICODE,
)

_GREETING_PATTERNS: list[re.Pattern] = [
    # ── English ───────────────────────────────────────────────────
    re.compile(r"^(hi|hello|hey|yo|sup|howdy|hiya|heya|hullo)( there| y'all| you| folks| everyone)?$"),
    re.compile(r"^good (morning|afternoon|evening|day|night)$"),
    re.compile(r"^(what'?s up|wassup|whaddup)$"),
    re.compile(r"^greetings$"),

    # ── Chinese (简体 + 繁體) ──────────────────────────────────────
    re.compile(r"^(你好|您好|大家好|嗨|哈喽|哈啰|哈囉|哈罗|喂)[啊呀吖呢么呗哦哈]?$"),
    re.compile(r"^(早|早啊|早安|早上好|中午好|下午好|晚上好|晚安)[啊呀吖呢么呗哦哈]?$"),
    re.compile(r"^(在吗|在嗎|在不在|有人吗|有人嗎|有人在吗|有人在嗎)$"),

    # ── Japanese ─────────────────────────────────────────────────
    re.compile(r"^(こんにちは|こんばんは|おはよう|おはようございます|やあ|どうも|はじめまして)$"),

    # ── Korean ───────────────────────────────────────────────────
    re.compile(r"^(안녕|안녕하세요|안녕하십니까)$"),

    # ── Vietnamese ───────────────────────────────────────────────
    re.compile(r"^(xin chào|chào|chào bạn|chào anh|chào chị|chào em|alo|alô)$", re.IGNORECASE),

    # ── European casual openers ───────────────────────────────────
    re.compile(
        r"^(hola|bonjour|salut|coucou|hallo|servus|hej|hejsan|ciao|saluton|ola|olá|privet|привет)$"
    ),
]


def is_greeting(text: str) -> bool:
    """
    Check whether the text is only a greeting.

    Args:
        text: Message from the user

    Returns:
        True if the text is only a greeting (no information need).
        False for any real question.

    Examples:
        >>> is_greeting("hi")         → True
        >>> is_greeting("你好")       → True
        >>> is_greeting("hello!")     → True  (trailing punct stripped)
        >>> is_greeting("hi, how do I train a transformer?")  → False (> 20 chars + question)
    """
    if not text:
        return False

    # Strip outer whitespace + trailing punct, lowercase cho ASCII
    # CJK chars are unaffected by lower()
    normalized = _TRAILING_PUNCT.sub("", text.strip()).strip().lower()

    if not normalized:
        return False
    if len(normalized) > _MAX_GREETING_LEN:
        return False

    return any(pattern.match(normalized) for pattern in _GREETING_PATTERNS)
