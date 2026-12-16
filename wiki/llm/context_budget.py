"""
Context budget — truncate messages to fit within the LLM context window.

Ported from llm_wiki/src/lib/context-budget.ts.
Uses char-based estimation (1 token ≈ 4 chars) instead of tiktoken to avoid a dependency.
"""
from __future__ import annotations

from .types import Message

# Rough approximation: 1 token ≈ 4 chars (conservative)
CHARS_PER_TOKEN = 4
# Reserve cho response output
RESPONSE_RESERVE_TOKENS = 2048


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def truncate_messages_to_budget(
    messages: list[Message],
    max_context_chars: int,
    response_reserve_chars: int = RESPONSE_RESERVE_TOKENS * CHARS_PER_TOKEN,
) -> list[Message]:
    """
    Truncate messages so total chars <= max_context_chars - response_reserve_chars.

    Strategy:
    1. Always keep the first system message
    2. Always keep the last user message
    3. Drop messages from the middle if over budget
    """
    budget = max_context_chars - response_reserve_chars
    if budget <= 0:
        return messages[-1:]

    def msg_chars(m: Message) -> int:
        if isinstance(m.content, str):
            return len(m.content)
        if isinstance(m.content, list):
            return sum(len(b.text) if hasattr(b, "text") else 0 for b in m.content)
        return 0

    # Fast path
    total = sum(msg_chars(m) for m in messages)
    if total <= budget:
        return messages

    # Split into system + tail + middle
    result: list[Message] = []
    system_msgs = [m for m in messages if m.role.value == "system"]
    non_system = [m for m in messages if m.role.value != "system"]

    used = sum(msg_chars(m) for m in system_msgs)
    result = list(system_msgs)

    # Add from the end backwards until the budget is full
    kept_tail: list[Message] = []
    for m in reversed(non_system):
        c = msg_chars(m)
        if used + c <= budget:
            kept_tail.insert(0, m)
            used += c
        else:
            break

    result.extend(kept_tail)
    return result
