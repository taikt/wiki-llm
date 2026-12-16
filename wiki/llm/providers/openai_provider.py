"""
OpenAI provider — and any OpenAI-compatible API endpoint.

Adapted from cortex/llm/providers/openai_provider.py.
Used for: OpenAI, Azure, Together, Fireworks, LiteLLM proxy, etc.
"""
from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator

from openai import AsyncOpenAI, APIConnectionError, APIStatusError, RateLimitError

from ..base import LLMProvider
from ..streaming import (
    ErrorEvent,
    StopEvent,
    StreamEvent,
    TextDeltaEvent,
    ToolCallEvent,
    UsageEvent,
)
from ..types import LLMConfig, Message, ToolCall, ToolCallFunction, ToolDefinition, Usage

logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    """
    OpenAI provider (and any OpenAI-compatible API).

    Args:
        api_key:   API key. Fallback: OPENAI_API_KEY env var.
        base_url:  Custom endpoint. Fallback: OPENAI_BASE_URL env var.
        organization: Org ID. Fallback: OPENAI_ORG_ID env var.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        organization: str | None = None,
    ) -> None:
        self._client = AsyncOpenAI(
            api_key=api_key or os.environ.get("OPENAI_API_KEY"),
            base_url=base_url or os.environ.get("OPENAI_BASE_URL"),
            organization=organization or os.environ.get("OPENAI_ORG_ID"),
        )

    @property
    def name(self) -> str:
        return "openai"

    def supports_vision(self) -> bool:
        return True

    def count_tokens(self, messages: list[Message]) -> int:
        # Char-based estimate: 4 chars ≈ 1 token
        total = sum(
            len(m.content) if isinstance(m.content, str) else 0
            for m in messages
        )
        return total // 4

    def _do_chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None,
        config: LLMConfig,
    ) -> AsyncIterator[StreamEvent]:
        return self._stream(messages, tools, config)

    async def _stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None,
        config: LLMConfig,
    ) -> AsyncIterator[StreamEvent]:  # type: ignore[override]
        oai_messages = [m.to_dict() for m in messages]

        kwargs: dict = {
            "model": config.model,
            "messages": oai_messages,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "top_p": config.top_p,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if config.stop:
            kwargs["stop"] = config.stop
        if tools:
            kwargs["tools"] = [t.model_dump() for t in tools]
            kwargs["tool_choice"] = config.tool_choice
            if not config.parallel_tool_calls:
                kwargs["parallel_tool_calls"] = False

        # Accumulate tool call chunks: index → {id, name, arguments}
        tc_accum: dict[int, dict[str, str]] = {}
        full_text = ""
        stop_reason = "stop"

        try:
            stream = await self._client.chat.completions.create(**kwargs)  # type: ignore[call-overload]
            try:
                async for chunk in stream:
                    for choice in chunk.choices:
                        delta = choice.delta

                        # Text delta
                        if delta.content:
                            full_text += delta.content
                            yield TextDeltaEvent(delta=delta.content)

                        # Tool call chunks
                        if delta.tool_calls:
                            for tc_chunk in delta.tool_calls:
                                idx = tc_chunk.index
                                if idx not in tc_accum:
                                    tc_accum[idx] = {
                                        "id": tc_chunk.id or "",
                                        "name": "",
                                        "arguments": "",
                                    }
                                if tc_chunk.id:
                                    tc_accum[idx]["id"] = tc_chunk.id
                                if tc_chunk.function:
                                    if tc_chunk.function.name:
                                        tc_accum[idx]["name"] += tc_chunk.function.name
                                    if tc_chunk.function.arguments:
                                        tc_accum[idx]["arguments"] += tc_chunk.function.arguments

                        if choice.finish_reason:
                            stop_reason = choice.finish_reason

                    # Usage from stream_options
                    if hasattr(chunk, "usage") and chunk.usage:
                        yield UsageEvent(
                            usage=Usage(
                                prompt_tokens=chunk.usage.prompt_tokens or 0,
                                completion_tokens=chunk.usage.completion_tokens or 0,
                                total_tokens=chunk.usage.total_tokens or 0,
                            )
                        )
            finally:
                await stream.close()

        except RateLimitError as e:
            yield ErrorEvent(message=f"Rate limit: {e}", retryable=True)
            yield StopEvent(reason="stop")
            return
        except APIConnectionError as e:
            yield ErrorEvent(message=f"Connection error: {e}", retryable=True)
            yield StopEvent(reason="stop")
            return
        except APIStatusError as e:
            yield ErrorEvent(message=f"API error {e.status_code}: {e.message}", retryable=False)
            yield StopEvent(reason="stop")
            return

        # Emit assembled tool calls
        for acc in tc_accum.values():
            yield ToolCallEvent(
                tool_call=ToolCall(
                    id=acc["id"] or f"call_{hash(acc['name'])}",
                    function=ToolCallFunction(name=acc["name"], arguments=acc["arguments"]),
                )
            )

        mapped_reason: str
        if stop_reason == "tool_calls":
            mapped_reason = "tool_calls"
        elif stop_reason == "length":
            mapped_reason = "length"
        elif stop_reason == "content_filter":
            mapped_reason = "content_filter"
        else:
            mapped_reason = "stop"

        yield StopEvent(reason=mapped_reason, full_content=full_text)  # type: ignore[arg-type]
