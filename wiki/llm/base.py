"""
Abstract LLMProvider interface — adapted from cortex/llm/base.py.

All providers MUST subclass LLMProvider and implement:
  - name         (property)
  - _do_chat(...)  → AsyncIterator[StreamEvent]
  - count_tokens(...) → int
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from .streaming import StreamEvent
from .types import LLMConfig, Message, ToolDefinition


class LLMProvider(ABC):
    """
    Abstract base for all LLM provider adapters.

    Providers translate between the wiki's canonical message format and the provider-specific API.
    Must NOT leak provider-specific types outside this interface.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier, e.g. 'copilot', 'openai', 'anthropic'."""
        ...

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        config: LLMConfig | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """
        Sync method returns an async iterator of stream events.

        Usage:
            async for event in provider.chat(messages, tools, config):
                match event:
                    case TextDeltaEvent(): print(event.delta, end="")
                    case StopEvent(): break
        """
        return self._do_chat(
            messages,
            tools,
            config or LLMConfig(model=""),
        )

    @abstractmethod
    def _do_chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None,
        config: LLMConfig,
    ) -> AsyncIterator[StreamEvent]:
        """
        MUST be implemented as an async generator:

            async def _do_chat(self, messages, tools, config):
                yield TextDeltaEvent(delta="hello")
                yield StopEvent(reason="stop")

        Yield order:
          1. Zero or more TextDeltaEvent
          2. Zero or more ToolCallEvent
          3. Exactly one UsageEvent
          4. Exactly one StopEvent
        """
        ...

    @abstractmethod
    def count_tokens(self, messages: list[Message]) -> int:
        """Estimate token count. Uses a local tokenizer if available."""
        ...

    # ── Capability flags ──────────────────────────────────────────────────────

    def supports_tool_calls(self) -> bool:
        return True

    def supports_vision(self) -> bool:
        return False

    def supports_parallel_tool_calls(self) -> bool:
        return True

    def max_context_tokens(self) -> int:
        return 128_000
