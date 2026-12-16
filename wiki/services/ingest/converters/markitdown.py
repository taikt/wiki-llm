"""
Ingest Converter: MarkItDown — use the Microsoft MarkItDown Python API → Markdown.

MarkItDown (https://github.com/microsoft/markitdown):
  - Lightweight, no ML models needed, easy to install
  - Supports: PDF, DOCX, PPTX, XLSX, HTML, CSV, JSON, XML, images (EXIF+OCR), audio, ...
  - Token-efficient output, optimized for LLMs

Install: pip install 'markitdown[all]'
  Or only the needed formats: pip install 'markitdown[pdf,docx,pptx]'
"""
from __future__ import annotations

import logging
from pathlib import Path

from .base import ConverterNotInstalledError

logger = logging.getLogger(__name__)

CAPABLE_EXTS = frozenset({
    ".pdf", ".docx", ".doc", ".pptx", ".ppt",
    ".xlsx", ".xls",
    ".html", ".htm",
    ".csv", ".json", ".xml",
    ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp",
    ".wav", ".mp3",
    ".epub", ".zip",
})


class MarkitdownConverter:
    """
    Wrapper cho Microsoft MarkItDown.

    Use convert_local() instead of convert() to restrict I/O to local files
    (avoid accessing external URLs — security best practice per docs).
    """

    def __init__(self) -> None:
        self._md: object | None = None

    @property
    def capable_exts(self) -> frozenset[str]:
        return CAPABLE_EXTS

    def _get_client(self) -> object:
        if self._md is None:
            try:
                from markitdown import MarkItDown  # type: ignore[import]
                # enable_plugins=False by default to avoid side effects
                self._md = MarkItDown(enable_plugins=False)
                logger.info("MarkItDown: client initialized")
            except ImportError as exc:
                raise ConverterNotInstalledError(
                    "MarkItDown is not installed.\n"
                    "Run: pip install 'markitdown[all]'\n"
                    "Or change converter.tool to 'docling' or disable converter.enabled."
                ) from exc
        return self._md

    def extract(self, path: Path) -> str:
        """Convert file → Markdown using MarkItDown."""
        md = self._get_client()
        logger.info("MarkItDown: converting %s ...", path.name)
        # Use convert_local to only process local files (do not fetch URLs)
        result = md.convert_local(str(path))  # type: ignore[attr-defined]
        text = result.text_content or ""
        logger.info("MarkItDown: %s → %d chars", path.name, len(text))
        return text or f"[MarkItDown: {path.name} — no content after conversion]"
