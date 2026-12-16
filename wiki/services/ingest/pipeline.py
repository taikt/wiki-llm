"""
Ingest: Pipeline — core logic that processes an IngestTask end-to-end.

Flow:
  1. Read the source file
  2. Sanitize content
  3. Check ingest cache (skip if unchanged)
  4. LLM Stage 1: Analyze source → summary, entities, topics
  5. LLM Stage 2: Generate wiki pages (FILE blocks)
  6. Parse FILE blocks
  7. Validate paths (is_safe_ingest_path)
  8. Write wiki pages
  9. Embed pages (EmbeddingPipeline)
  10. Enrich wikilinks
  11. Yield ReviewItems
  12. Update cache

Ported from TypeScript llm_wiki src/services/ingest/ingest-pipeline.ts.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ...domain.config import ExternalConverterConfig

from ...domain.models import IngestTask, ReviewItem
from ...infra.fs import FileRepository
from ...utils.output_language import build_language_directive
from ...utils.path_utils import normalize_path
from .cache import IngestCache
from .parser import ParsedFile
from .sanitizer import sanitize_ingest_content, sanitize_wiki_page_content

logger = logging.getLogger(__name__)

# Max content sent to the LLM for Stage 2b per-page generation
_STAGE2B_CONTENT_MAX_CHARS = 32_000
_STAGE2_MAX_TOKENS = 8_192


def _chunk_content(content: str, max_chars: int) -> list[str]:
    """Split content into chunks ≤ max_chars, cutting at line boundaries."""
    if len(content) <= max_chars:
        return [content]
    chunks: list[str] = []
    start = 0
    while start < len(content):
        end = start + max_chars
        if end >= len(content):
            chunks.append(content[start:])
            break
        cut = content.rfind("\n", start, end)
        if cut <= start:
            cut = end
        chunks.append(content[start:cut])
        start = cut + 1
    return chunks

# ── System prompts ─────────────────────────────────────────────────────────────

_STAGE1_SYSTEM = """\
You are a technical knowledge extractor. Analyze the given source content and return a JSON object with:
- summary: (string) concise 2-3 sentence summary
- entities: (array of strings) key entities, concepts, people, systems mentioned
- topics: (array of strings) main topics this content belongs to
- language: (string) detected language of the content ("en", "zh", "vi", etc.)

Return ONLY valid JSON, no explanation."""

_STAGE2A_SYSTEM = """\
You are a wiki architect. Given a document analysis, decide what wiki pages to create.

Return a JSON array (3-8 items) where each item has:
- "path": page path like "wiki/topic-name.md" (kebab-case, must start with "wiki/")
- "title": human-readable page title
- "focus": 1-2 sentence description of exactly what content this page covers

Rules:
- Create COMPREHENSIVE topic pages only (3-8 total for the whole document)
- Group related content into topic pages; do NOT create one page per requirement
- Cover all major topics from the analysis

Return ONLY a valid JSON array, no explanation."""

_STAGE2B_SYSTEM = """\
You are a technical wiki writer. Write a single comprehensive wiki page.

Page to write:
- Title: {title}
- Focus: {focus}

Instructions:
1. Output ONLY the markdown content — NO ---FILE: wrappers
2. Start with YAML frontmatter: title, tags (array), created
3. Write thorough content using headings, lists, tables, code blocks as appropriate
4. Use [[WikiLink]] syntax to cross-reference related pages
5. Extract all relevant information from the SOURCE CONTENT below

{language_directive}"""


class EmbeddingProtocol(Protocol):
    """Protocol cho EmbeddingPipeline (avoid circular import)."""
    async def run(self, page_id: str, content: str, project_path: Path) -> None: ...


class LLMClientProtocol(Protocol):
    """Minimal LLM client interface the pipeline needs."""
    async def chat_complete(self, messages: list[dict], **kwargs) -> str: ...


class IngestPipeline:
    """
    Core ingest pipeline for a project.

    Args:
        project_path:   Absolute path to the project root.
        llm_client:     LLM client for stage1/stage2 completions.
        embedding:      EmbeddingPipeline to embed results.
        cache:          IngestCache for this project.
        converter_cfg:  ExternalConverterConfig — if enabled, use an external tool to convert documents.
    """

    def __init__(
        self,
        project_path: Path,
        llm_client: LLMClientProtocol,
        embedding: EmbeddingProtocol,
        cache: IngestCache,
        converter_cfg: "ExternalConverterConfig | None" = None,
    ) -> None:
        self._project_path = project_path
        self._llm = llm_client
        self._embedding = embedding
        self._cache = cache
        self._converter_cfg = converter_cfg
        self._fs = FileRepository(project_path)

    async def run(self, task: IngestTask) -> AsyncIterator[ReviewItem]:
        """
        Process one IngestTask, yielding ReviewItems along the way.

        Does not raise — all errors are logged and propagated via task.status.
        """
        return self._execute(task)

    async def _execute(self, task: IngestTask) -> AsyncIterator[ReviewItem]:  # type: ignore
        source_path = task.source_path
        logger.info("IngestPipeline: starting task %s → %s", task.id, source_path)

        # Resolve absolute path (source_path may be absolute or relative to the project)
        abs_path = Path(source_path)
        if not abs_path.is_absolute():
            abs_path = self._project_path / source_path

        # If it's a directory → fan out and process each file
        if abs_path.is_dir():
            logger.info("IngestPipeline: %s is a directory, enumerating files...", abs_path)
            from .file_extractor import _TEXT_EXTS, _CODE_LANG_MAP, _SPREADSHEET_EXTS
            supported_exts = (
                _TEXT_EXTS | set(_CODE_LANG_MAP.keys()) | _SPREADSHEET_EXTS
                | {".pdf", ".docx", ".pptx"}
            )
            files = sorted(
                p for p in abs_path.rglob("*")
                if p.is_file() and p.suffix.lower() in supported_exts
            )
            if not files:
                logger.warning("IngestPipeline: no files in %s", abs_path)
                return
            logger.info("IngestPipeline: found %d files in %s", len(files), abs_path)
            for file_path in files:
                sub_task = task.model_copy(update={
                    "id": f"{task.id}-{file_path.name}",
                    "source_path": str(file_path),
                    "folder_context": task.folder_context or str(abs_path.name),
                })
                async for item in self._execute(sub_task):
                    yield item
            return

        # ── Phase 1: Convert → staged .md ────────────────────────────────────
        # Priority order:
        # 1. task.staged_md_path already set (passed by the re-ingest endpoint) → use it, skip extraction
        # 2. staged cache on disk exists and task.force=False → read cache
        # 3. Extract from the source file → save staged cache
        staged_path = self._staged_md_path(source_path)
        raw_content: str | None = None

        # Case 1: re-ingest endpoint passed staged_md_path
        if task.staged_md_path and Path(task.staged_md_path).exists():
            try:
                raw_content = Path(task.staged_md_path).read_text(encoding="utf-8")
                staged_path = Path(task.staged_md_path)
                logger.info(
                    "Phase 1 (pre-staged): using staged .md from task %s (%d chars)",
                    staged_path.name, len(raw_content),
                )
            except Exception as e:
                logger.warning("Reading pre-staged failed (%s), continuing to extract...", e)
                raw_content = None

        # Case 2: staged cache on disk
        if raw_content is None and not task.force and staged_path.exists():
            try:
                raw_content = staged_path.read_text(encoding="utf-8")
                task.staged_md_path = str(staged_path)
                logger.info(
                    "Phase 1 (cached): using staged .md %s (%d chars)",
                    staged_path.name, len(raw_content),
                )
            except Exception as e:
                logger.warning("Reading staged cache failed (%s), re-extracting...", e)
                raw_content = None

        # Case 3: extract from the source file
        if raw_content is None:
            try:
                from .file_extractor import extract_text
                import asyncio
                import functools
                raw_content = await asyncio.get_event_loop().run_in_executor(
                    None, functools.partial(extract_text, abs_path, self._converter_cfg)
                )
                logger.info(
                    "Phase 1 (extracted): %s → %d chars", abs_path.name, len(raw_content)
                )
            except Exception as e:
                logger.error("Phase 1 failed — could not read %s: %s", source_path, e)
                task.status = "failed"
                task.error = f"Phase 1 convert error: {e}"
                return

            # Save staged .md for debugging & cache
            try:
                staged_path.parent.mkdir(parents=True, exist_ok=True)
                staged_path.write_text(raw_content, encoding="utf-8")
                from datetime import datetime as _dt
                task.staged_md_path = str(staged_path)
                task.staged_at = _dt.now().timestamp()
                logger.info("Phase 1: staged .md → %s", staged_path)
            except Exception as e:
                logger.warning("Could not save staged .md (%s), continuing ingest...", e)

        # ── Phase 2: LLM ingest from staged .md ────────────────────────────────

        # 2. Sanitize
        sanitized = sanitize_ingest_content(raw_content)

        # 3. Cache check — skip if task.force=True
        cache_key = normalize_path(source_path)
        if not task.force and self._cache.is_unchanged(cache_key, sanitized):
            logger.info("IngestCache: %s unchanged, skipping.", source_path)
            task.status = "skipped"
            return

        # 4. Stage 1: Analyze
        logger.debug("Stage 1: Analyzing %s...", source_path)
        folder_ctx = task.folder_context or ""
        stage1_user = (
            f"Folder context: {folder_ctx}\n\n"
            f"---SOURCE CONTENT---\n{sanitized}\n---END---"
        )
        try:
            stage1_result = await self._llm.chat_complete(
                messages=[
                    {"role": "system", "content": _STAGE1_SYSTEM},
                    {"role": "user", "content": stage1_user},
                ],
                temperature=0.2,
            )
        except Exception as e:
            logger.error("Stage 1 LLM failed cho %s: %s", source_path, e)
            task.status = "failed"
            task.error = f"Stage 1 LLM error: {e}"
            return

        # Parse JSON from stage1 (best-effort)
        import json
        import re as _re
        analysis: dict = {}
        try:
            analysis = json.loads(stage1_result)
        except json.JSONDecodeError:
            # Find the JSON block in the response
            m = _re.search(r"\{.*\}", stage1_result, _re.DOTALL)
            if m:
                try:
                    analysis = json.loads(m.group())
                except Exception:
                    pass
        detected_lang = analysis.get("language", "en") or "en"
        lang_directive = build_language_directive("", lang_override=detected_lang)

        # ── Two-pass wiki generation ──────────────────────────────────────────
        # Pass A: LLM plans the list of pages (3-8 pages, small JSON output)
        # Pass B: For each page → a dedicated LLM call generates deliberate content
        # → No more stub pages, no dedup issues, stable output.

        # 5a. Stage 2a: Plan wiki pages
        other_pages_list: list[dict] = []
        stage2a_user = (
            f"Document analysis:\n{json.dumps(analysis, ensure_ascii=False)}\n\n"
            "Based on this analysis, decide what 3-8 wiki pages should be created."
        )
        logger.info("Stage 2a: planning wiki pages from analysis...")
        try:
            stage2a_result = await self._llm.chat_complete(
                messages=[
                    {"role": "system", "content": _STAGE2A_SYSTEM},
                    {"role": "user", "content": stage2a_user},
                ],
                temperature=0.2,
                max_tokens=2048,
            )
        except Exception as e:
            logger.error("Stage 2a LLM failed cho %s: %s", source_path, e)
            task.status = "failed"
            task.error = f"Stage 2a (planning) LLM error: {e}"
            return

        planned_pages: list[dict] = []
        try:
            planned_pages = json.loads(stage2a_result)
            if not isinstance(planned_pages, list):
                raise ValueError("expected list")
        except Exception:
            m = _re.search(r"\[.*\]", stage2a_result, _re.DOTALL)
            if m:
                try:
                    planned_pages = json.loads(m.group())
                except Exception:
                    pass
        logger.info("Stage 2a: planned %d pages: %s", len(planned_pages),
                    [p.get("path", "?") for p in planned_pages])

        if not planned_pages:
            logger.warning("Stage 2a: failed to create page plan, task failed.")
            task.status = "failed"
            task.error = "Stage 2a: LLM did not return a valid page list."
            return

        # 5b. Stage 2b: Generate content for each page
        # Send up to the first 32K chars of content (the overview is usually enough context for every page)
        # For overly long documents, split into chunks and send the most relevant one.
        content_chunks = _chunk_content(sanitized, _STAGE2B_CONTENT_MAX_CHARS)
        other_titles = ", ".join(
            p.get("title", "") for p in planned_pages if p.get("title")
        )

        parsed_files: list[ParsedFile] = []
        for page_idx, page_plan in enumerate(planned_pages):
            path = (page_plan.get("path") or "").strip()
            title = (page_plan.get("title") or "").strip()
            focus = (page_plan.get("focus") or "").strip()

            if not path or not title:
                logger.warning("Stage 2b: skip page plan missing path/title: %s", page_plan)
                continue

            from ...utils.path_utils import is_safe_ingest_path
            normalized = normalize_path(path)
            if not is_safe_ingest_path(normalized, self._project_path):
                logger.warning("Stage 2b: skip unsafe path: %s", path)
                continue

            # Pick the most relevant chunk: find the chunk with keywords from the focus
            focus_keywords = set(_re.findall(r"\b\w{4,}\b", focus.lower()))
            best_chunk = content_chunks[0]
            best_score = 0
            for chunk in content_chunks:
                chunk_lower = chunk.lower()
                score = sum(1 for kw in focus_keywords if kw in chunk_lower)
                if score > best_score:
                    best_score = score
                    best_chunk = chunk

            stage2b_user = (
                f"Other wiki pages in this set (for [[WikiLink]] references): {other_titles}\n\n"
                f"---SOURCE CONTENT---\n{best_chunk}\n---END---\n\n"
                f"Write the wiki page now:"
            )
            logger.info(
                "Stage 2b [%d/%d]: generating '%s' (focus: %s, chunk_score=%d)",
                page_idx + 1, len(planned_pages), normalized, focus[:60], best_score,
            )
            try:
                page_content = await self._llm.chat_complete(
                    messages=[
                        {"role": "system", "content": _STAGE2B_SYSTEM.format(
                            title=title, focus=focus, language_directive=lang_directive,
                        )},
                        {"role": "user", "content": stage2b_user},
                    ],
                    temperature=0.4,
                    max_tokens=_STAGE2_MAX_TOKENS,
                )
            except Exception as e:
                logger.error("Stage 2b failed cho page %s: %s", normalized, e)
                continue

            if not page_content.strip():
                logger.warning("Stage 2b: empty content for %s, skipping.", normalized)
                continue

            parsed_files.append(ParsedFile(path=normalized, content=page_content))
            logger.info("Stage 2b: ✓ %s (%d chars)", normalized, len(page_content))

        logger.info("Stage 2: complete — %d pages created", len(parsed_files))

        # 6. Write pages (no dedup needed since each path is generated once)
        for pf in parsed_files:
            await self._write_page(pf)

        # 7. Embed pages
        for pf in parsed_files:
            try:
                from ...utils.path_utils import page_id_from_path
                pid = page_id_from_path(pf.path, self._project_path)
                await self._embedding.run(pid, pf.content, self._project_path)
            except Exception as e:
                logger.warning("Embedding failed cho %s: %s", pf.path, e)

        # 8. Review items from analysis
        async for item in self._build_review_items(task, analysis, parsed_files):
            yield item

        # 9. Update cache
        self._cache.mark(cache_key, sanitized)
        await self._cache.save()

        # 10. Update wiki/log.md and wiki/index.md
        await self._update_wiki_meta(task, analysis, parsed_files)

        logger.info("IngestPipeline: completed task %s → %d pages", task.id, len(parsed_files))

    async def _write_page(self, pf: ParsedFile) -> None:
        from ...services.wiki.sources_merge import merge_sources_into_content
        clean_content = sanitize_wiki_page_content(pf.content)
        try:
            # Merge sources if the file already exists (avoid overwriting sources history)
            if await self._fs.exists(pf.path):
                try:
                    existing = await self._fs.read_text(pf.path)
                    clean_content = merge_sources_into_content(clean_content, existing)
                except Exception as e:
                    logger.warning("sources-merge failed for %s: %s — writing as-is", pf.path, e)
            await self._fs.write_text(pf.path, clean_content)
            logger.debug("Wrote wiki page: %s", pf.path)
        except Exception as e:
            logger.error("Could not write %s: %s", pf.path, e)

    async def _update_wiki_meta(
        self,
        task: IngestTask,
        analysis: dict,
        parsed_files: list[ParsedFile],
    ) -> None:
        """Update wiki/log.md and wiki/index.md after ingest finishes."""
        from ...services.wiki.log_manager import append_log_entry, update_index

        created_paths = [pf.path for pf in parsed_files]
        source_name = Path(task.source_path).name
        summary = analysis.get("summary", "")
        key_insight = summary[:120] if summary else ""

        await append_log_entry(
            project_path=self._project_path,
            operation="ingest",
            title=source_name,
            source_path=task.source_path,
            created_pages=created_paths,
            updated_pages=[],
            key_insight=key_insight,
        )
        await update_index(
            project_path=self._project_path,
            new_pages=created_paths,
            source_path=task.source_path,
        )

    def _staged_md_path(self, source_path: str) -> Path:
        """Return the staged .md path in .llm-wiki/convert_cache/, preserving the directory structure.

        Example:
          source_path = "docs/manual.pdf"
          → {project_path}/.llm-wiki/convert_cache/docs/manual.pdf.md
        """
        rel = Path(source_path)
        if rel.is_absolute():
            try:
                rel = rel.relative_to(self._project_path)
            except ValueError:
                rel = Path(rel.name)
        cache_dir = self._project_path / ".llm-wiki" / "convert_cache"
        # Append .md to the filename (keep the original extension for easy recognition)
        return cache_dir / rel.parent / (rel.name + ".md")

    async def _build_review_items(
        self,
        task: IngestTask,
        analysis: dict,
        parsed_files: list[ParsedFile],
    ) -> AsyncIterator[ReviewItem]:
        """Create ReviewItems from the stage 1 analysis result."""
        import uuid

        summary = analysis.get("summary", "")
        if summary:
            yield ReviewItem(
                project_id=task.project_id,
                type="confirm",
                title=f"Ingest summary: {Path(task.source_path).name}",
                description=summary,
                affected_pages=[pf.path for pf in parsed_files],
                source_path=task.source_path,
            )

        # Entities without a page → missing-page suggestion
        entities = analysis.get("entities", [])
        existing_titles = {
            Path(pf.path).stem.lower().replace("-", " ") for pf in parsed_files
        }
        for entity in entities:
            if isinstance(entity, str) and entity.lower() not in existing_titles:
                yield ReviewItem(
                    project_id=task.project_id,
                    type="missing-page",
                    title=f"No page yet for: {entity}",
                    description=f"Entity '{entity}' is mentioned but has no dedicated wiki page yet.",
                    affected_pages=[pf.path for pf in parsed_files],
                    source_path=task.source_path,
                )
