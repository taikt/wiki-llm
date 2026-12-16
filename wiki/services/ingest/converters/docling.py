"""
Ingest Converter: Docling — use the Docling Python API to convert documents → Markdown.

Docling (https://github.com/docling-project/docling):
  - ML-based layout analysis, table structure, OCR cho scan PDF
  - Supports: PDF, DOCX, PPTX, XLSX, HTML, images (PNG/JPEG/TIFF/...), LaTeX, ...
  - Better quality than pypdf/python-docx, especially for complex PDFs

Install: pip install docling
"""
from __future__ import annotations

import logging
from pathlib import Path

from .base import ConverterNotInstalledError

logger = logging.getLogger(__name__)

CAPABLE_EXTS = frozenset({
    ".pdf", ".docx", ".pptx", ".xlsx",  # .xls (Excel 97) not supported by docling → fallback to default extractor
    ".html", ".htm",
    ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp",
})


class DoclingConverter:
    """
    Wrapper cho Docling DocumentConverter.

    Singleton: DocumentConverter loads ML models on init, so create only once.
    """

    def __init__(self) -> None:
        self._converter: object | None = None

    @property
    def capable_exts(self) -> frozenset[str]:
        return CAPABLE_EXTS

    def _get_converter(self) -> object:
        if self._converter is None:
            try:
                from docling.document_converter import DocumentConverter  # type: ignore[import]
                self._converter = DocumentConverter()
                logger.info("Docling: DocumentConverter initialized")
            except ImportError as exc:
                raise ConverterNotInstalledError(
                    "Docling is not installed.\n"
                    "Run: pip install docling\n"
                    "Or change converter.tool to 'markitdown' or disable converter.enabled."
                ) from exc
        return self._converter

    def extract(self, path: Path) -> str:
        """Convert file → Markdown using Docling."""
        converter = self._get_converter()
        logger.info("Docling: converting %s ...", path.name)
        result = converter.convert(str(path))  # type: ignore[attr-defined]
        markdown = result.document.export_to_markdown()
        logger.info("Docling: %s → %d chars", path.name, len(markdown))
        return markdown or f"[Docling: {path.name} — no content after conversion]"
