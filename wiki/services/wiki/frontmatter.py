"""
Wiki: Frontmatter parser — ported from TypeScript llm_wiki src/services/wiki/frontmatter.ts.

Two-pass parsing:
  Pass 1: Strict regex — FM block only at the start of the file
  Pass 2: Relaxed regex — FM block may appear after MAX_PREFIX_LINES non-content lines

Fix YAML wikilink-lists before parsing (remove invalid [[ ]]).
"""
from __future__ import annotations

import re
from typing import Any

try:
    import yaml  # PyYAML
except ImportError:
    yaml = None  # type: ignore[assignment]

MAX_PREFIX_LINES = 6

# Strict: YAML frontmatter at the start of the file
_FM_STRICT_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# Relaxed: FM may appear after a few blank lines
_FM_ANYWHERE_RE = re.compile(
    r"(?:^|\n{1,6})---\s*\n(.*?)\n---\s*\n",
    re.DOTALL,
)

# Repair wikilink list items trong YAML: "  - [[Foo]]" → "  - Foo"
_WIKILINK_IN_YAML_RE = re.compile(r"\[\[([^\]]+)\]\]")


def _repair_wikilinks_in_yaml(raw_yaml: str) -> str:
    """Strip [[ ]] syntax in YAML values (PyYAML does not understand wikilinks)."""
    return _WIKILINK_IN_YAML_RE.sub(r"\1", raw_yaml)


def _parse_yaml_safe(raw: str) -> dict[str, Any]:
    if yaml is None:
        return {}
    try:
        repaired = _repair_wikilinks_in_yaml(raw)
        result = yaml.safe_load(repaired)
        return result if isinstance(result, dict) else {}
    except yaml.YAMLError:
        return {}


class FrontmatterResult:
    __slots__ = ("frontmatter", "body", "raw_block")

    def __init__(
        self,
        frontmatter: dict[str, Any],
        body: str,
        raw_block: str,
    ) -> None:
        self.frontmatter = frontmatter
        self.body = body
        self.raw_block = raw_block


def parse_frontmatter(content: str) -> FrontmatterResult:
    """
    Parse YAML frontmatter from markdown content.

    Returns FrontmatterResult with:
      .frontmatter — parsed dict (empty if absent)
      .body        — content after removing the FM block
      .raw_block   — raw YAML string (empty if absent)
    """
    # Pass 1: Strict
    m = _FM_STRICT_RE.match(content)
    if m:
        raw_yaml = m.group(1)
        fm = _parse_yaml_safe(raw_yaml)
        body = content[m.end():]
        return FrontmatterResult(frontmatter=fm, body=body, raw_block=raw_yaml)

    # Pass 2: Relaxed (FM after a few blank lines)
    m2 = _FM_ANYWHERE_RE.search(content)
    if m2:
        # Check whether FM appears within MAX_PREFIX_LINES
        prefix = content[: m2.start()]
        prefix_lines = [ln for ln in prefix.split("\n") if ln.strip()]
        if len(prefix_lines) <= MAX_PREFIX_LINES:
            raw_yaml = m2.group(1)
            fm = _parse_yaml_safe(raw_yaml)
            body = content[: m2.start()] + content[m2.end():]
            return FrontmatterResult(frontmatter=fm, body=body, raw_block=raw_yaml)

    return FrontmatterResult(frontmatter={}, body=content, raw_block="")


def extract_title(content: str) -> str:
    """
    Extract the title from frontmatter.title or the first H1 heading.
    """
    result = parse_frontmatter(content)
    if result.frontmatter.get("title"):
        return str(result.frontmatter["title"])

    # Find the first H1 heading in the body
    for line in result.body.splitlines():
        m = re.match(r"^#\s+(.+)$", line.strip())
        if m:
            return m.group(1).strip()

    return ""
