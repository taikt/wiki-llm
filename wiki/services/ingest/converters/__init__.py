"""
Ingest: External Converters subpackage.

Each converter is a separate module implementing ConverterProtocol.
Registry `get_converter()` returns a converter by tool name from config.

To add a new converter:
  1. Create a new file, e.g.: converters/mytool.py
  2. Implement ConverterProtocol (extract function + CAPABLE_EXTS)
  3. Register it in REGISTRY below
"""
from .base import ConverterProtocol, REGISTRY, get_converter

__all__ = ["ConverterProtocol", "REGISTRY", "get_converter"]
