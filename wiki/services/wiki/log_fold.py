"""
Wiki: Log Fold — roll up log entries into fold meta-pages.

Theo claude-obsidian wiki-fold skill:
- Read the 2^k most recent log entries from wiki/log.md
- Extractive summarization (no fabrication)
- Write the fold page to wiki/folds/{fold-id}.md
- Fold ID deterministic: fold-k{K}-from-{EARLIEST}-to-{LATEST}-n{COUNT}
- Idempotent: report an error if the fold already exists (no overwrite)
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

_LOG_ENTRY_RE = re.compile(
    r"^## \[(\d{4}-\d{2}-\d{2})\]\s+(\w+)\s*\|\s*(.+)$",
    re.MULTILINE,
)

_FOLD_SUMMARIZE_SYSTEM = """\
You are a wiki archivist. Given a set of wiki log entries, write a concise extractive summary fold page.

Rules:
- ONLY include facts that appear in the provided log entries (no invention)
- Summarize operations, pages created/updated, and key insights
- Format as Markdown with YAML frontmatter
- Keep it under 600 words

Output format:
---
type: meta
title: "Log Fold: {fold_id}"
batch_exponent: {k}
date_range: "{earliest} to {latest}"
entry_count: {count}
created: {today}
tags: [meta, fold]
status: mature
---

# Log Fold: {fold_id}

## Operations Summary
<list operations from the log>

## Pages Created
<wikilinks to pages created in this batch>

## Pages Updated
<wikilinks to pages updated in this batch>

## Key Insights
<extractive bullet points from log entries>

## Log Entry References
<list each entry as: - [{date}] {operation} | {title}>"""


def _parse_log_entries(log_content: str) -> list[dict]:
    """Parse log entries from wiki/log.md."""
    entries: list[dict] = []
    matches = list(_LOG_ENTRY_RE.finditer(log_content))

    for i, m in enumerate(matches):
        date = m.group(1)
        operation = m.group(2)
        title = m.group(3).strip()

        # Get the entry body (from after the heading to the next heading)
        body_start = m.end()
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(log_content)
        body = log_content[body_start:body_end].strip()

        entries.append({
            "date": date,
            "operation": operation,
            "title": title,
            "body": body,
            "raw": m.group(0) + "\n" + body,
        })

    return entries


def _build_fold_id(k: int, entries: list[dict]) -> str:
    """Create a deterministic fold ID."""
    if not entries:
        return f"fold-k{k}-empty"
    dates = sorted(e["date"] for e in entries)
    earliest = dates[0]
    latest = dates[-1]
    count = len(entries)
    return f"fold-k{k}-from-{earliest}-to-{latest}-n{count}"


async def run_fold(
    project_path: Path,
    k: int = 4,
    force: bool = False,
    llm_client=None,
) -> dict:
    """
    Roll up the 2^k most recent log entries into a fold page.

    Args:
        project_path: Absolute path to the project root
        k:            Batch exponent (2^k entries). Default=4 (16 entries)
        force:        Overwrite if the fold already exists
        llm_client:   LLM client (optional) to summarize. If None, use the extractive summary.

    Returns:
        {"fold_id": str, "fold_path": str, "entries_folded": int, "already_existed": bool}
    """
    batch_size = 2 ** k
    log_file = project_path / "wiki" / "log.md"

    if not log_file.exists():
        return {"error": "wiki/log.md does not exist.", "fold_id": None}

    log_content = log_file.read_text(encoding="utf-8")
    all_entries = _parse_log_entries(log_content)

    if len(all_entries) < batch_size:
        return {
            "error": (
                f"Need at least {batch_size} log entries (2^{k}) to fold, "
                f"currently there are only {len(all_entries)}."
            ),
            "fold_id": None,
        }

    # Take the first batch_size entries (newest because the log is newest-first)
    entries_batch = all_entries[:batch_size]
    fold_id = _build_fold_id(k, entries_batch)

    fold_dir = project_path / "wiki" / "folds"
    fold_dir.mkdir(parents=True, exist_ok=True)
    fold_path = fold_dir / f"{fold_id}.md"

    # Idempotency check
    if fold_path.exists() and not force:
        return {
            "fold_id": fold_id,
            "fold_path": str(fold_path.relative_to(project_path)),
            "entries_folded": batch_size,
            "already_existed": True,
            "message": f"Fold already exists at wiki/folds/{fold_id}.md. Use force=true to overwrite.",
        }

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    dates = sorted(e["date"] for e in entries_batch)

    # Build fold content
    if llm_client is not None:
        fold_content = await _llm_summarize(
            fold_id=fold_id,
            k=k,
            entries=entries_batch,
            earliest=dates[0],
            latest=dates[-1],
            today=today,
            llm_client=llm_client,
        )
    else:
        fold_content = _extractive_summarize(
            fold_id=fold_id,
            k=k,
            entries=entries_batch,
            earliest=dates[0],
            latest=dates[-1],
            today=today,
        )

    fold_path.write_text(fold_content, encoding="utf-8")
    logger.info("Log fold written: %s", fold_path)

    return {
        "fold_id": fold_id,
        "fold_path": str(fold_path.relative_to(project_path)),
        "entries_folded": batch_size,
        "already_existed": False,
    }


def _extractive_summarize(
    fold_id: str,
    k: int,
    entries: list[dict],
    earliest: str,
    latest: str,
    today: str,
) -> str:
    """Create a purely extractive fold page (no LLM)."""
    # Collect all created/updated pages
    created: list[str] = []
    updated: list[str] = []
    wikilink_re = re.compile(r"\[\[([^\]]+)\]\]")

    for e in entries:
        body = e["body"]
        # Pages created
        m = re.search(r"Pages created:\s*(.+)", body)
        if m:
            for wl in wikilink_re.findall(m.group(1)):
                created.append(f"[[{wl}]]")
        # Pages updated
        m = re.search(r"Pages updated:\s*(.+)", body)
        if m:
            for wl in wikilink_re.findall(m.group(1)):
                updated.append(f"[[{wl}]]")

    # Key insights from log entries
    insights: list[str] = []
    for e in entries:
        m = re.search(r"Key insight:\s*(.+)", e["body"])
        if m:
            insights.append(f"- [{e['date']}] {m.group(1).strip()}")

    lines = [
        "---",
        f'type: meta',
        f'title: "Log Fold: {fold_id}"',
        f"batch_exponent: {k}",
        f'date_range: "{earliest} to {latest}"',
        f"entry_count: {len(entries)}",
        f"created: {today}",
        "tags: [meta, fold]",
        "status: mature",
        "---",
        "",
        f"# Log Fold: {fold_id}",
        "",
        "## Operations Summary",
    ]

    op_counts: dict[str, int] = {}
    for e in entries:
        op_counts[e["operation"]] = op_counts.get(e["operation"], 0) + 1
    for op, cnt in sorted(op_counts.items()):
        lines.append(f"- **{op}**: {cnt} operations")

    lines += ["", "## Pages Created"]
    if created:
        for p in dict.fromkeys(created):   # dedup preserving order
            lines.append(f"- {p}")
    else:
        lines.append("- *(none)*")

    lines += ["", "## Pages Updated"]
    if updated:
        for p in dict.fromkeys(updated):
            lines.append(f"- {p}")
    else:
        lines.append("- *(none)*")

    lines += ["", "## Key Insights"]
    if insights:
        lines.extend(insights)
    else:
        lines.append("- *(no key insights recorded)*")

    lines += ["", "## Log Entry References"]
    for e in entries:
        lines.append(f"- [{e['date']}] {e['operation']} | {e['title']}")

    lines.append("")
    return "\n".join(lines)


async def _llm_summarize(
    fold_id: str,
    k: int,
    entries: list[dict],
    earliest: str,
    latest: str,
    today: str,
    llm_client,
) -> str:
    """LLM-assisted fold summarization."""
    entries_text = "\n\n".join(
        f"### Entry {i+1} [{e['date']}] {e['operation']} | {e['title']}\n{e['body']}"
        for i, e in enumerate(entries)
    )
    system = _FOLD_SUMMARIZE_SYSTEM.format(
        fold_id=fold_id,
        k=k,
        earliest=earliest,
        latest=latest,
        count=len(entries),
        today=today,
    )

    try:
        result = await llm_client.chat_complete(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Log entries to fold:\n\n{entries_text[:6000]}"},
            ],
            temperature=0.2,
        )
        return result or _extractive_summarize(fold_id, k, entries, earliest, latest, today)
    except Exception as e:
        logger.warning("LLM fold summarize failed: %s — using extractive fallback", e)
        return _extractive_summarize(fold_id, k, entries, earliest, latest, today)
