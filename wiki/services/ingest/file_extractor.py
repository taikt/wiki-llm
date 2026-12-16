"""
Ingest: File Extractor — extract text from many file formats.

Ported from llm_wiki src-tauri/src/commands/fs.rs (extract_office_text,
extract_pdf_text, etc.) sang Python.

Supported (default):
  - .pdf       — pypdf (text layer), fallback message if scan-only
  - .docx      — python-docx (paragraphs + tables)
  - .pptx      — python-pptx (slides text + notes)
  - .xlsx/.xls — openpyxl (sheets → markdown table)
  - .txt/.log/.rst/.html/.md  — read directly as UTF-8
  - .py/.cpp/.java/.js/.ts/.go/.rs/.c/.h ... — read directly + label language
  - Unsupported formats → return a descriptive message

Supported (when converter.enabled=True in config):
  - Use an external tool (docling / markitdown / ...) instead of the default extractor.
  - Tool is chosen via converter.tool, formats via converter.formats.
  - If the tool fails → automatically fall back to the default extractor + log a warning.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...domain.config import ExternalConverterConfig
    from .converters.base import ConverterNotInstalledError

logger = logging.getLogger(__name__)

# ── Extension groups ──────────────────────────────────────────────────────────

_TEXT_EXTS = {
    ".txt", ".log", ".rst", ".md", ".mdx", ".html", ".htm",
    ".xml", ".svg", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".conf", ".csv", ".tsv", ".json", ".jsonl",
}

_CODE_LANG_MAP: dict[str, str] = {
    ".py": "python", ".pyw": "python",
    ".cpp": "cpp", ".cxx": "cpp", ".cc": "cpp",
    ".c": "c",
    ".h": "c", ".hpp": "cpp",
    ".java": "java",
    ".js": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".sh": "bash", ".bash": "bash", ".zsh": "zsh",
    ".sql": "sql",
    ".r": "r",
    ".lua": "lua",
    ".css": "css", ".scss": "scss", ".less": "less",
    ".vue": "vue",
    ".svelte": "svelte",
}

_SPREADSHEET_EXTS = {".xlsx", ".xls", ".ods"}
_MAX_ROWS_PER_SHEET = 200   # limit to avoid an overly large LLM context
_MAX_COLS = 20


def extract_text(path: Path, converter_cfg: "ExternalConverterConfig | None" = None) -> str:
    """
    Entry point: take any path, return plain text to ingest into the LLM.

    If converter_cfg.enabled=True and the file's extension is in converter_cfg.formats,
    it will use the external tool (docling / markitdown / ...) instead of the default extractor.
    If the tool fails (not a RuntimeError for missing install), it automatically falls back to
    the default extractor and logs a warning.

    Does not raise (except FileNotFoundError) — parse errors return a descriptive message.
    """
    # ── External converter path ───────────────────────────────────────────────
    if converter_cfg is not None and converter_cfg.enabled:
        ext = path.suffix.lower().lstrip(".")
        if ext in {f.lower().lstrip(".") for f in converter_cfg.formats}:
            try:
                from .converters import get_converter
                from .converters.base import ConverterNotInstalledError
                conv = get_converter(converter_cfg.tool)
                if path.suffix.lower() in conv.capable_exts:
                    result = conv.extract(path)
                    logger.info(
                        "[converter:%s] %s → %d chars",
                        converter_cfg.tool, path.name, len(result),
                    )
                    return result
                # Tool does not support this extension → fall through
                logger.debug(
                    "Converter '%s' does not support %s, falling back to default.",
                    converter_cfg.tool, path.suffix,
                )
            except ConverterNotInstalledError:
                # Dependency not installed → propagate clearly so the user knows
                raise
            except Exception as e:
                logger.warning(
                    "Converter '%s' failed for %s (%s), falling back to default extractor.",
                    converter_cfg.tool, path.name, e,
                )
                # Fall through to default extraction below

    # ── Default path ──────────────────────────────────────────────────────────
    ext = path.suffix.lower()

    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext in (".doc",):
        return f"[Document: {path.name} — the .doc (legacy binary) format is not supported for text extraction. Please convert to .docx.]"
    if ext == ".pptx":
        return _extract_pptx(path)
    if ext in (".ppt",):
        return f"[Document: {path.name} — the .ppt (legacy binary) format is not supported for text extraction. Please convert to .pptx.]"
    if ext in _SPREADSHEET_EXTS:
        return _extract_spreadsheet(path)
    if ext in _TEXT_EXTS:
        return _read_utf8(path)
    if ext in _CODE_LANG_MAP:
        return _extract_code(path, _CODE_LANG_MAP[ext])

    # Fallback: try reading as UTF-8; if that fails, report unsupported
    try:
        return _read_utf8(path)
    except Exception:
        return f"[Document: {path.name} — the {ext} format is not supported for automatic text extraction.]"


# ── PDF ───────────────────────────────────────────────────────────────────────

_MIN_CHARS_PER_PAGE = 10


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("pypdf is not installed. Run: pip install pypdf")

    reader = PdfReader(str(path))
    total = len(reader.pages)
    if total == 0:
        return f"[PDF: {path.name} — empty file, no pages]"

    page_texts: list[str] = []
    scanned = 0
    for i, page in enumerate(reader.pages):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as e:
            logger.warning("PDF page %d extract failed (%s): %s", i + 1, path.name, e)
            text = ""
        if len(text) < _MIN_CHARS_PER_PAGE:
            scanned += 1
        else:
            page_texts.append(f"[Page {i + 1}]\n{text}")

    if not page_texts:
        return (
            f"[PDF: {path.name} — {total} pages are all scanned images "
            f"(no text layer). OCR is needed to extract content.]"
        )

    result = "\n\n".join(page_texts)
    if scanned:
        result += f"\n\n[Note: {scanned}/{total} pages are scanned images; content may be incomplete.]"
    logger.info("PDF: %s — %d/%d pages have text (%d chars)", path.name, total - scanned, total, len(result))
    return result


# ── DOCX ──────────────────────────────────────────────────────────────────────

def _extract_docx(path: Path) -> str:
    """Port of extract_docx_with_library in fs.rs."""
    try:
        import docx as _docx
    except ImportError:
        raise RuntimeError("python-docx is not installed. Run: pip install python-docx")

    doc = _docx.Document(str(path))
    parts: list[str] = []

    for block in doc.element.body:
        tag = block.tag.split("}")[-1] if "}" in block.tag else block.tag

        if tag == "p":
            # Paragraph — map heading styles to markdown
            para = _docx.text.paragraph.Paragraph(block, doc)
            text = para.text.strip()
            if not text:
                continue
            style = para.style.name if para.style else ""
            if "Heading 1" in style:
                parts.append(f"# {text}")
            elif "Heading 2" in style:
                parts.append(f"## {text}")
            elif "Heading 3" in style:
                parts.append(f"### {text}")
            else:
                parts.append(text)

        elif tag == "tbl":
            # Table — render as markdown
            from docx.table import Table as DocxTable
            tbl = DocxTable(block, doc)
            rows = tbl.rows
            if not rows:
                continue
            header = [cell.text.strip() for cell in rows[0].cells]
            parts.append("| " + " | ".join(header) + " |")
            parts.append("| " + " | ".join(["---"] * len(header)) + " |")
            for row in rows[1:]:
                parts.append("| " + " | ".join(c.text.strip() for c in row.cells) + " |")

    result = "\n\n".join(parts)
    logger.info("DOCX: %s — %d chars", path.name, len(result))
    return result or f"[DOCX: {path.name} — no text content]"


# ── PPTX ──────────────────────────────────────────────────────────────────────

def _extract_pptx(path: Path) -> str:
    """Port of extract_pptx_markdown in fs.rs."""
    try:
        from pptx import Presentation
        from pptx.util import Pt
    except ImportError:
        raise RuntimeError("python-pptx is not installed. Run: pip install python-pptx")

    prs = Presentation(str(path))
    slides_text: list[str] = []

    for i, slide in enumerate(prs.slides, 1):
        parts: list[str] = [f"## Slide {i}"]

        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                text = "".join(run.text for run in para.runs).strip()
                if text:
                    # Title placeholder → heading
                    if shape.shape_type == 13 or (hasattr(shape, "placeholder_format")
                            and shape.placeholder_format is not None
                            and shape.placeholder_format.idx == 0):
                        parts.append(f"### {text}")
                    else:
                        parts.append(f"- {text}")

        # Notes
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"\n**Notes:** {notes}")

        if len(parts) > 1:  # content beyond the header
            slides_text.append("\n".join(parts))

    result = "\n\n".join(slides_text)
    logger.info("PPTX: %s — %d slides, %d chars", path.name, len(prs.slides), len(result))
    return result or f"[PPTX: {path.name} — no text content]"


# ── Spreadsheet (xlsx/xls/ods) ────────────────────────────────────────────────

def _extract_spreadsheet(path: Path) -> str:
    """Port of extract_spreadsheet_markdown in fs.rs (uses calamine)."""
    ext = path.suffix.lower()
    try:
        import openpyxl
    except ImportError:
        raise RuntimeError("openpyxl is not installed. Run: pip install openpyxl")

    try:
        if ext == ".xlsx":
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        elif ext == ".xls":
            # openpyxl does not read .xls; try xlrd
            try:
                import xlrd
                return _extract_xls_xlrd(path)
            except ImportError:
                return f"[Spreadsheet: {path.name} — the .xls format needs xlrd. Run: pip install xlrd]"
        elif ext == ".ods":
            try:
                from odf.opendocument import load as ods_load
                return _extract_ods(path)
            except ImportError:
                return f"[Spreadsheet: {path.name} — the .ods format needs odfpy. Run: pip install odfpy]"
        else:
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as e:
        return f"[Spreadsheet: {path.name} — file read error: {e}]"

    sheets_text: list[str] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows_data: list[list[str]] = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= _MAX_ROWS_PER_SHEET:
                rows_data.append([f"... ({ws.max_row - i} more rows, truncated)"])
                break
            cells = [str(c) if c is not None else "" for c in row[:_MAX_COLS]]
            # Skip completely empty rows
            if any(c.strip() for c in cells):
                rows_data.append(cells)

        if not rows_data:
            continue

        header = rows_data[0]
        table_lines = ["| " + " | ".join(header) + " |",
                       "| " + " | ".join(["---"] * len(header)) + " |"]
        for row in rows_data[1:]:
            # Pad if the row is shorter than the header
            padded = row + [""] * max(0, len(header) - len(row))
            table_lines.append("| " + " | ".join(padded[:len(header)]) + " |")

        sheets_text.append(f"## Sheet: {sheet_name}\n\n" + "\n".join(table_lines))

    wb.close()
    result = "\n\n".join(sheets_text)
    logger.info("Spreadsheet: %s — %d sheets, %d chars", path.name, len(wb.sheetnames), len(result))
    return result or f"[Spreadsheet: {path.name} — no content]"


def _extract_xls_xlrd(path: Path) -> str:
    import xlrd
    wb = xlrd.open_workbook(str(path))
    sheets_text: list[str] = []
    for name in wb.sheet_names():
        ws = wb.sheet_by_name(name)
        rows_data: list[list[str]] = []
        for i in range(min(ws.nrows, _MAX_ROWS_PER_SHEET)):
            cells = [str(ws.cell_value(i, j)) for j in range(min(ws.ncols, _MAX_COLS))]
            if any(c.strip() for c in cells):
                rows_data.append(cells)
        if not rows_data:
            continue
        header = rows_data[0]
        lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
        for row in rows_data[1:]:
            padded = row + [""] * max(0, len(header) - len(row))
            lines.append("| " + " | ".join(padded[:len(header)]) + " |")
        sheets_text.append(f"## Sheet: {name}\n\n" + "\n".join(lines))
    return "\n\n".join(sheets_text)


def _extract_ods(path: Path) -> str:
    from odf.opendocument import load as ods_load
    from odf.table import Table, TableRow, TableCell
    from odf.text import P
    doc = ods_load(str(path))
    sheets_text: list[str] = []
    for sheet in doc.spreadsheet.getElementsByType(Table):
        name = sheet.getAttribute("name") or "Sheet"
        rows_data: list[list[str]] = []
        for i, row in enumerate(sheet.getElementsByType(TableRow)):
            if i >= _MAX_ROWS_PER_SHEET:
                break
            cells = []
            for cell in row.getElementsByType(TableCell):
                ps = cell.getElementsByType(P)
                text = "".join(str(p) for p in ps).strip()
                cells.append(text)
            cells = cells[:_MAX_COLS]
            if any(c.strip() for c in cells):
                rows_data.append(cells)
        if not rows_data:
            continue
        header = rows_data[0]
        lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
        for row in rows_data[1:]:
            padded = row + [""] * max(0, len(header) - len(row))
            lines.append("| " + " | ".join(padded[:len(header)]) + " |")
        sheets_text.append(f"## Sheet: {name}\n\n" + "\n".join(lines))
    return "\n\n".join(sheets_text)


# ── Plain text ────────────────────────────────────────────────────────────────

def _read_utf8(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# ── Code files ────────────────────────────────────────────────────────────────

def _extract_code(path: Path, lang: str) -> str:
    """Read a code file and wrap it in a fenced code block with a language label."""
    content = _read_utf8(path)
    return f"```{lang}\n{content}\n```"
