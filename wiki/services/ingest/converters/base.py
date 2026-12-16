"""
Ingest Converters: Base protocol + registry.

Every external converter must implement ConverterProtocol.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


class ConverterNotInstalledError(RuntimeError):
    """Raised when a converter's dependency is not installed (pip install ...)."""
    pass


@runtime_checkable
class ConverterProtocol(Protocol):
    """
    Protocol cho external document converter.

    Each converter module must export:
      - CAPABLE_EXTS: frozenset[str]  — set of extensions (with dot, lowercase) this tool supports
      - extract(path: Path) -> str    — convert file → Markdown text

    Singleton / lazy-init is the responsibility of each converter module.
    """

    def extract(self, path: Path) -> str: ...
    @property
    def capable_exts(self) -> frozenset[str]: ...


# ── Registry ──────────────────────────────────────────────────────────────────
# Mapping tool_name → lazy factory (import only when requested).
# Add a new tool: add an entry to this dict.
_FACTORIES: dict[str, str] = {
    "docling":    "wiki.services.ingest.converters.docling:DoclingConverter",
    "markitdown": "wiki.services.ingest.converters.markitdown:MarkitdownConverter",
}

# Cache of initialized instances
_instances: dict[str, object] = {}


def get_converter(tool: str) -> object:
    """
    Return the converter instance by tool name.

    Lazy-import and lazy-init: only load and initialize the module on first call.

    Args:
        tool: Tool name, e.g. "docling" or "markitdown".

    Returns:
        Converter instance (with an .extract(path) method and a .capable_exts property).

    Raises:
        ValueError: If the tool is not in the registry.
        RuntimeError: If the tool's dependency is not installed.
    """
    tool = tool.lower().strip()
    if tool in _instances:
        return _instances[tool]

    if tool not in _FACTORIES:
        available = ", ".join(sorted(_FACTORIES))
        raise ValueError(
            f"External converter '{tool}' is not in the registry. "
            f"Available tools: {available}"
        )

    # Lazy import
    module_path, cls_name = _FACTORIES[tool].rsplit(":", 1)
    import importlib
    module = importlib.import_module(module_path)
    cls = getattr(module, cls_name)
    instance = cls()
    _instances[tool] = instance
    logger.info("ExternalConverter: '%s' initialized", tool)
    return instance


# Expose registry keys cho informational purposes
REGISTRY: list[str] = list(_FACTORIES.keys())
