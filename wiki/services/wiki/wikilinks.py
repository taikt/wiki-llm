"""
Wiki: Wikilinks — transform [[WikiLink]] → Markdown links, enrich via LLM.

Ported from TypeScript llm_wiki src/services/wiki/wikilinks.ts.

Design:
- transform_wikilinks(): local regex transform (no LLM call)
- enrich_with_wikilinks(): call the LLM to add inline wikilinks to prose text
  (LLM returns JSON {term: target}, does NOT rewrite the whole page)
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

# Match [[target]] or [[target|display]]
_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
# Code fence detector
_CODE_FENCE_RE = re.compile(r"^```")

_ENRICH_SYSTEM = """\
You are a wiki editor. Given a markdown page, identify key terms/concepts that should be linked to other wiki pages.

Return ONLY a JSON object mapping display terms to target page names (snake-case or kebab-case):
{"term in text": "target-page-name", ...}

Rules:
- Only suggest terms that actually appear verbatim in the text
- Target MUST be an existing wiki page listed in the Wiki Index below (prefer exact matches)
- Target format: kebab-case page slug without .md extension
- Limit to 5-10 most important terms
- Skip terms already wrapped in [[...]]
- Return {} if no good candidates

Return ONLY valid JSON, no explanation."""


def transform_wikilinks(body: str, base_path: str = "") -> str:
    """
    Transform [[target]] → [display](#target) Markdown links.

    Skip lines inside code fences.

    Args:
        body:       Markdown body text.
        base_path:  If provided, links will be relative paths instead of anchors.

    Returns:
        Transformed markdown string.
    """
    lines = body.split("\n")
    result: list[str] = []
    in_code_fence = False

    for line in lines:
        if _CODE_FENCE_RE.match(line):
            in_code_fence = not in_code_fence
            result.append(line)
            continue

        if in_code_fence:
            result.append(line)
            continue

        transformed = _WIKILINK_RE.sub(lambda m: _link_sub(m, base_path), line)
        result.append(transformed)

    return "\n".join(result)


def _link_sub(m: re.Match, base_path: str) -> str:
    target = m.group(1).strip()
    display = (m.group(2) or target).strip()
    slug = _to_slug(target)
    if base_path:
        href = f"{base_path}/{slug}"
    else:
        href = f"#{slug}"
    return f"[{display}]({href})"


def _to_slug(name: str) -> str:
    """Convert 'Page Name' → 'page-name'."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    return slug


async def enrich_with_wikilinks(
    page_path: str,
    content: str,
    llm_client,
    *,
    project_path: str | None = None,
) -> str:
    """
    Use the LLM to add [[wikilinks]] to prose text.

    The LLM does NOT rewrite the whole page — it only returns JSON {term → target}.
    Then we substitute within the content.

    Improvement over the old version: pass wiki/index.md into the system prompt so the LLM
    only links to pages that actually exist in the wiki.

    Args:
        page_path:    Relative path of the page (used as context for the LLM).
        content:      Raw markdown content.
        llm_client:   LLM client with chat_complete().
        project_path: Optional. Absolute path to the project root.
                      If provided, read wiki/index.md to add to the prompt.

    Returns:
        Content with wikilinks added.
    """
    # Read wiki/index.md if project_path is provided
    index_section = ""
    if project_path:
        index_path = Path(project_path) / "wiki" / "index.md"
        try:
            if index_path.exists():
                index_content = index_path.read_text(encoding="utf-8")
                index_section = f"\n\n## Wiki Index\n{index_content[:3000]}"
        except Exception as e:
            logger.debug("Could not read wiki/index.md: %s", e)

    system_prompt = _ENRICH_SYSTEM + index_section

    try:
        response = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Page: {page_path}\n\n{content[:4000]}"},
            ],
            temperature=0.1,
        )
        substitutions = _parse_substitutions(response)
        return _apply_substitutions(content, substitutions)
    except Exception as e:
        logger.warning("enrich_with_wikilinks failed cho %s: %s", page_path, e)
        return content


def _parse_substitutions(response: str) -> dict[str, str]:
    """Parse JSON {term → target} from the LLM response."""
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", response, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except Exception:
                pass
    return {}


def _apply_substitutions(content: str, subs: dict[str, str]) -> str:
    """
    Apply substitutions: replace the first occurrence of a term outside code fences.

    Only substitute the first occurrence (avoid spamming links).
    Skip inside [[...]], [...](...)
    """
    if not subs:
        return content

    # Sort by length descending to avoid partial matches
    sorted_subs = sorted(subs.items(), key=lambda x: len(x[0]), reverse=True)

    lines = content.split("\n")
    in_code_fence = False
    result: list[str] = []
    applied: set[str] = set()

    for line in lines:
        if _CODE_FENCE_RE.match(line):
            in_code_fence = not in_code_fence
            result.append(line)
            continue

        if in_code_fence:
            result.append(line)
            continue

        for term, target in sorted_subs:
            if term in applied:
                continue
            if term not in line:
                continue
            # Do not substitute if the term is already inside [...] or [[...]]
            # Simple check: find the term in the line outside brackets
            escaped = re.escape(term)
            pattern = rf"(?<!\[)(?<!\[\[){escaped}(?!\]\])(?!\])"
            if re.search(pattern, line):
                replacement = f"[[{target}|{term}]]"
                line = re.sub(pattern, replacement, line, count=1)
                applied.add(term)

        result.append(line)

    return "\n".join(result)
