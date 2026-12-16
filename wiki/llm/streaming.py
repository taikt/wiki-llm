"""
Unified streaming event types — adapted from cortex/llm/streaming.py.
"""
from __future__ import annotations

from typing import Literal, Union

from pydantic import BaseModel

from .types import ToolCall, Usage


class TextDeltaEvent(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    delta: str


class ToolCallEvent(BaseModel):
    """Assembled tool call after receiving all chunks."""
    type: Literal["tool_call"] = "tool_call"
    tool_call: ToolCall


class UsageEvent(BaseModel):
    type: Literal["usage"] = "usage"
    usage: Usage


class StopEvent(BaseModel):
    """
    Final event — the stream has ended.
    reason: stop | tool_calls | length | content_filter
    """
    type: Literal["stop"] = "stop"
    reason: Literal["stop", "tool_calls", "length", "content_filter"] = "stop"
    full_content: str | None = None


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message: str
    retryable: bool = False


StreamEvent = Union[
    TextDeltaEvent,
    ToolCallEvent,
    UsageEvent,
    StopEvent,
    ErrorEvent,
]
