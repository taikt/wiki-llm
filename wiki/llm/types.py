"""
Canonical internal type definitions — adapted from cortex/llm/types.py.

OpenAI-compatible message format used for all providers.
"""
from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, Literal, Union

from pydantic import BaseModel, Field


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class TextContent(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ImageURL(BaseModel):
    url: str
    detail: Literal["low", "high", "auto"] = "auto"


class ImageContent(BaseModel):
    type: Literal["image_url"] = "image_url"
    image_url: ImageURL


ContentBlock = Union[TextContent, ImageContent]


class ToolCallFunction(BaseModel):
    name: str
    arguments: str  # JSON-encoded string


class ToolCall(BaseModel):
    id: str = Field(default_factory=lambda: f"call_{uuid.uuid4().hex[:24]}")
    type: Literal["function"] = "function"
    function: ToolCallFunction


class Message(BaseModel):
    """OpenAI-compatible chat message."""
    role: Role
    content: str | list[ContentBlock] | None = None
    name: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role.value}
        if self.content is not None:
            if isinstance(self.content, str):
                d["content"] = self.content
            else:
                d["content"] = [b.model_dump() for b in self.content]
        if self.name is not None:
            d["name"] = self.name
        if self.tool_calls:
            d["tool_calls"] = [tc.model_dump() for tc in self.tool_calls]
        if self.tool_call_id is not None:
            d["tool_call_id"] = self.tool_call_id
        return d

    @classmethod
    def system(cls, text: str) -> "Message":
        return cls(role=Role.SYSTEM, content=text)

    @classmethod
    def user(cls, text: str) -> "Message":
        return cls(role=Role.USER, content=text)

    @classmethod
    def assistant(cls, text: str) -> "Message":
        return cls(role=Role.ASSISTANT, content=text)

    @classmethod
    def tool_result(cls, tool_call_id: str, content: str) -> "Message":
        return cls(role=Role.TOOL, content=content, tool_call_id=tool_call_id)


class ToolFunctionDef(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
    strict: bool = False


class ToolDefinition(BaseModel):
    type: Literal["function"] = "function"
    function: ToolFunctionDef


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMConfig(BaseModel):
    """Request-level config for an LLM call."""
    model: str
    temperature: float = 0.0
    max_tokens: int | None = 8192
    top_p: float = 1.0
    stop: list[str] | None = None
    tool_choice: str = "auto"
    parallel_tool_calls: bool = True
