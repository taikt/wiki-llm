"""
Ingest: PDF Extractor — extract text from PDF files to feed the ingest pipeline.

Ported from llm_wiki src-tauri/src/commands/fs.rs (extract_pdf_text via pdfium).
Uses pypdf (pure Python) instead of the pdfium Rust binding.

Supported:
  - PDF text layer (selectable text)
  - Fallback message if the PDF is scan-only (no text layer)
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Minimum characters per page to count as having a text layer
_MIN_CHARS_PER_PAGE = 10


def extract_pdf_text(path: Path) -> str:
    """
    Extract all text from a PDF file.

    Returns:
        Text joined from all pages.
        If the PDF is scan-only (no text layer), return a descriptive message.
        If there is a file read error, raise an exception.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError(
            "pypdf is not installed. Run: pip install pypdf"
        )

    reader = PdfReader(str(path))
    total_pages = len(reader.pages)

    if total_pages == 0:
        return f"[PDF: {path.name} — empty file, no pages]"

    page_texts: list[str] = []
    scanned_pages = 0

    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
            text = text.strip()
        except Exception as e:
            logger.warning("PDF extract text failed on page %d of %s: %s", i + 1, path.name, e)
            text = ""

        if len(text) < _MIN_CHARS_PER_PAGE:
            scanned_pages += 1
        else:
            page_texts.append(f"[Page {i + 1}]\n{text}")

    if not page_texts:
        # The whole PDF is scanned images, no text layer
        return (
            f"[PDF: {path.name} — {total_pages} pages, "
            f"all are scanned images (no text layer). "
            f"OCR is needed to extract content.]"
        )

    result = "\n\n".join(page_texts)

    if scanned_pages > 0:
        result += (
            f"\n\n[Note: {scanned_pages}/{total_pages} pages are scanned images, "
            f"no text layer — content may be incomplete.]"
        )

    logger.info(
        "PDF extract: %s — %d/%d pages have text (%d chars total)",
        path.name, total_pages - scanned_pages, total_pages, len(result),
    )
    return result
