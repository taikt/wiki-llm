"""
LLM provider registry — adapted from cortex/llm/registry.py.

Supports Copilot, OpenAI and other providers; easy to extend.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Type

if TYPE_CHECKING:
    from .base import LLMProvider

_REGISTRY: dict[str, Type["LLMProvider"]] = {}


def register_provider(name: str, cls: Type["LLMProvider"]) -> None:
    _REGISTRY[name] = cls


def get_provider_class(name: str) -> Type["LLMProvider"]:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY.keys())) or "(none)"
        raise KeyError(
            f"Unknown LLM provider '{name}'. Available: {available}"
        )
    return _REGISTRY[name]


def create_provider(name: str, **kwargs: object) -> "LLMProvider":
    """
    Initialize a provider by name.

    Examples:
        provider = create_provider("copilot", account="taikt")
        provider = create_provider("openai", api_key="sk-...")
    """
    cls = get_provider_class(name)
    return cls(**kwargs)  # type: ignore[call-arg]


def list_providers() -> list[str]:
    return sorted(_REGISTRY.keys())


def _auto_register() -> None:
    """Auto-register all built-in providers. Skip any whose dependency is missing."""
    try:
        from .providers.openai_provider import OpenAIProvider
        register_provider("openai", OpenAIProvider)
    except ImportError:
        pass

    try:
        from .providers.copilot_provider import CopilotProvider
        register_provider("copilot", CopilotProvider)
    except ImportError:
        pass


_auto_register()
