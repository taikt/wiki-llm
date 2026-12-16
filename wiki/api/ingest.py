"""
API: Ingest — manages the ingest queue.
"""
from __future__ import annotations

import subprocess
import sys
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..domain.models import IngestTask
from ..infra.project_store import ProjectStore
from ..services.ingest.queue import get_global_queue

router = APIRouter(prefix="/api/ingest", tags=["ingest"])


# ── Native file/folder picker ─────────────────────────────────────────────────

def _open_native_picker(pick_type: str) -> str | None:
    """Open a native file/folder dialog.
    macOS: uses osascript (no tkinter needed).
    Linux/Windows: fallback to tkinter if available."""
    if sys.platform == "darwin":
        return _open_macos_picker(pick_type)
    return _open_tkinter_picker(pick_type)


def _open_macos_picker(pick_type: str) -> str | None:
    """Use AppleScript to open a native dialog on macOS."""
    if pick_type == "folder":
        script = 'POSIX path of (choose folder with prompt "Choose folder")'
    else:
        # Allow all common file types
        script = (
            'POSIX path of (choose file with prompt "Choose a file to ingest"'
            ' of type {"public.plain-text", "net.daringfireball.markdown",'
            ' "com.microsoft.word.doc", "org.openxmlformats.wordprocessingml.document",'
            ' "com.microsoft.excel.xls", "org.openxmlformats.spreadsheetml.sheet",'
            ' "com.adobe.pdf",'
            ' "com.microsoft.powerpoint.ppt", "org.openxmlformats.presentationml.presentation",'
            ' "public.data"})'
        )
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=120,
        )
        path = result.stdout.strip()
        return path if result.returncode == 0 and path else None
    except Exception:
        return None


def _open_tkinter_picker(pick_type: str) -> str | None:
    """Fallback: use tkinter (Linux/Windows)."""
    import threading
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None

    result: list[str | None] = [None]

    def _run():
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        if pick_type == "folder":
            path = filedialog.askdirectory(title="Choose folder", parent=root)
        else:
            path = filedialog.askopenfilename(
                title="Choose file",
                filetypes=[("Markdown & Text", "*.md *.txt *.rst"), ("All files", "*.*")],
                parent=root,
            )
        root.destroy()
        result[0] = path or None

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=120)
    return result[0]


@router.get("/browse")
async def browse_path(type: Literal["file", "folder"] = Query("file", description="file or folder")):
    """Open a native OS file/folder picker and return the selected path."""
    import asyncio

    loop = asyncio.get_event_loop()
    path = await loop.run_in_executor(None, _open_native_picker, type)
    if path is None:
        return {"path": None, "cancelled": True}
    return {"path": path, "cancelled": False}


class IngestRequest(BaseModel):
    project_id: str
    source_path: str       # relative path trong project
    folder_context: str = ""
    force: bool = False    # True → bypass cache, always re-ingest


class BatchIngestRequest(BaseModel):
    project_id: str
    source_paths: list[str] = Field(..., min_length=1, description="List of file paths to ingest")
    folder_context: str = ""


async def _get_project_path(project_id: str) -> str:
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return project.path


@router.post("", status_code=202)
async def enqueue_ingest(req: IngestRequest):
    """Add an ingest task to the queue."""
    await _get_project_path(req.project_id)   # validate project
    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")
    task = IngestTask(
        project_id=req.project_id,
        source_path=req.source_path,
        folder_context=req.folder_context,
        force=req.force,
    )
    queued_task = await queue.enqueue(task)
    deduplicated = queued_task.id != task.id
    return {"queued": not deduplicated, "task_id": queued_task.id, "deduplicated": deduplicated}


@router.post("/batch", status_code=202)
async def enqueue_batch_ingest(req: BatchIngestRequest):
    """
    Add multiple ingest tasks to the queue at once (batch mode).

    Theo claude-obsidian batch ingest pattern:
    - Enqueue all source_paths
    - After each source is processed, the pipeline auto cross-references
    - Return the list of task_ids for tracking

    Args:
        req.source_paths: List of relative paths to ingest
        req.folder_context: Shared context for the whole batch

    Returns:
        {"queued": N, "task_ids": [...], "batch_id": str}
    """
    import uuid
    await _get_project_path(req.project_id)
    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")

    if len(req.source_paths) > 50:
        raise HTTPException(
            status_code=400,
            detail="Maximum 50 files per batch. Split into multiple requests.",
        )

    batch_id = f"batch-{uuid.uuid4().hex[:10]}"
    task_ids: list[str] = []

    for source_path in req.source_paths:
        task = IngestTask(
            project_id=req.project_id,
            source_path=source_path,
            folder_context=req.folder_context or "batch",
        )
        await queue.enqueue(task)
        task_ids.append(task.id)

    return {
        "queued": len(task_ids),
        "task_ids": task_ids,
        "batch_id": batch_id,
        "message": (
            f"Added {len(task_ids)} tasks to the queue. "
            "Each task will be processed in order and auto cross-referenced."
        ),
    }


@router.get("/status/{project_id}")
async def get_queue_status(project_id: str):
    """Get the project's queue status."""
    await _get_project_path(project_id)
    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")
    status = queue.get_status()
    return status


@router.get("/task/{task_id}")
async def get_task_status(task_id: str):
    """Get the status of a single ingest task by task_id."""
    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")
    task = queue.find_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist.")
    return {
        "task_id": task.id,
        "status": task.status,
        "source_path": task.source_path,
        "error": task.error,
        "staged_md_path": task.staged_md_path,
        "staged_at": task.staged_at,
    }


@router.get("/staged/{task_id}")
async def get_staged_content(task_id: str):
    """
    Get the .md content converted in Phase 1 of the task — for debugging.

    Returns the raw markdown content extracted from the source file (before LLM processing).
    Useful to check why a wiki page is empty: if the staged content is empty
    then the failure is in Phase 1 (extraction/conversion), not the LLM.
    """
    from pathlib import Path as _Path

    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")
    task = queue.find_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist.")
    if not task.staged_md_path:
        raise HTTPException(
            status_code=404,
            detail="Task has no staged content yet. The task may not have run or is still pending.",
        )
    staged = _Path(task.staged_md_path)
    if not staged.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Staged file no longer exists: {task.staged_md_path}",
        )
    content = staged.read_text(encoding="utf-8")
    return {
        "task_id": task_id,
        "status": task.status,
        "source_path": task.source_path,
        "staged_md_path": task.staged_md_path,
        "staged_at": task.staged_at,
        "content_length": len(content),
        "content": content,
    }


@router.post("/reingest/{task_id}", status_code=202)
async def reingest_from_staged(task_id: str):
    """
    Re-run Phase 2 (LLM) from the existing staged .md — skip Phase 1 (extraction).

    Use when:
    - The previous ingest failed at LLM but extraction was OK (staged file exists)
    - Want to retry the LLM without re-converting the source file (saves time)

    A new task is created with the same project/source_path and force=True.
    """
    queue = get_global_queue()
    if not queue:
        raise HTTPException(status_code=503, detail="Ingest queue is not initialized.")
    original = queue.find_task(task_id)
    if not original:
        raise HTTPException(status_code=404, detail="Original task does not exist.")
    if not original.staged_md_path:
        raise HTTPException(
            status_code=400,
            detail="Original task has no staged content — cannot re-ingest from staged.",
        )
    from pathlib import Path as _Path
    if not _Path(original.staged_md_path).exists():
        raise HTTPException(
            status_code=400,
            detail="Staged file no longer exists. Please ingest again from scratch.",
        )

    new_task = IngestTask(
        project_id=original.project_id,
        source_path=original.source_path,
        folder_context=original.folder_context,
        force=True,
        # Pass staged_md_path so the pipeline reuses it and skips extraction
        staged_md_path=original.staged_md_path,
        staged_at=original.staged_at,
    )
    queued = await queue.enqueue(new_task)
    return {
        "queued": True,
        "task_id": queued.id,
        "original_task_id": task_id,
        "staged_md_path": original.staged_md_path,
        "message": "Re-ingest from staged .md has been enqueued. Phase 1 will be skipped.",
    }


@router.delete("/{project_id}", status_code=204)
async def remove_from_queue(project_id: str):
    """Remove a project from the ingest queue."""
    queue = get_global_queue()
    if queue:
        queue.remove_project(project_id)   # sync method, no await

