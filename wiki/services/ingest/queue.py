"""
Ingest: Queue — async queue with a background worker.

Replaces the module-level mutable array in the TypeScript original (not thread-safe).

Design:
- asyncio.Queue[IngestTask] — unbounded, task-safe
- Single background worker coroutine per project
- Project stale context guard: the worker skips tasks of a removed project
- Queue state observable qua get_status()
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from ...domain.models import IngestTask

logger = logging.getLogger(__name__)


@dataclass
class QueueStatus:
    pending: int = 0
    processing: int = 0
    current_task: str | None = None   # task ID currently being processed
    failed_ids: list[str] = field(default_factory=list)
    # Frontend-compatible fields
    failed: int = 0
    done: int = 0
    tasks: list = field(default_factory=list)


TaskHandler = Callable[[IngestTask], Coroutine[Any, Any, None]]


class IngestQueue:
    """
    Async ingest queue with a background worker.

    Usage:
        queue = IngestQueue(handler=my_handler)
        await queue.start()
        await queue.enqueue(task)
        ...
        await queue.stop()
    """

    def __init__(self, handler: TaskHandler) -> None:
        self._handler = handler
        self._queue: asyncio.Queue[IngestTask | None] = asyncio.Queue()
        self._worker_task: asyncio.Task | None = None
        self._current: IngestTask | None = None
        self._failed: list[str] = []
        self._active_projects: set[str] = set()
        self._tasks: list[IngestTask] = []  # track all tasks for status reporting

    async def start(self) -> None:
        """Start the background worker."""
        if self._worker_task is not None and not self._worker_task.done():
            return
        self._worker_task = asyncio.create_task(self._worker(), name="ingest-worker")
        logger.info("IngestQueue: worker started")

    async def stop(self) -> None:
        """Stop the worker gracefully (drain the queue)."""
        await self._queue.put(None)  # Sentinel
        if self._worker_task:
            await self._worker_task
        logger.info("IngestQueue: worker stopped")

    async def enqueue(self, task: IngestTask) -> IngestTask:
        """Add a task to the queue. Non-blocking.

        Dedup: if a pending/processing task already exists for the same source_path,
        return that task instead of enqueueing a duplicate.
        """
        # Dedup check — avoid ingesting the same file twice
        active_task = self._find_active(task.source_path)
        if active_task is not None:
            logger.debug(
                "IngestQueue: dedup — task for %s is already %s, skipping.",
                task.source_path, active_task.status,
            )
            return active_task

        self._active_projects.add(task.project_id)
        task.status = "pending"
        self._tasks.append(task)
        await self._queue.put(task)
        logger.debug("IngestQueue: enqueued task %s (project=%s)", task.id, task.project_id)
        return task

    def _find_active(self, source_path: str) -> "IngestTask | None":
        """Find a pending or processing task for the same source_path."""
        for t in reversed(self._tasks):
            if t.source_path == source_path and t.status in ("pending", "processing"):
                return t
        return None

    def remove_project(self, project_id: str) -> None:
        """
        Mark a project as stale — the worker will skip this project's pending tasks.

        Running (processing) tasks cannot be cancelled.
        """
        self._active_projects.discard(project_id)
        logger.info("IngestQueue: project %s marked stale", project_id)

    def find_task(self, task_id: str) -> "IngestTask | None":
        """Find a task by ID (live object ref — status is mutated in place by the worker)."""
        for t in self._tasks:
            if t.id == task_id:
                return t
        return None

    def get_status(self) -> QueueStatus:
        recent_tasks = self._tasks[-100:]  # keep last 100
        task_dicts = [
            {
                "id": t.id,
                "status": t.status,
                "source_path": t.source_path,
                "error": t.error,
            }
            for t in recent_tasks
        ]
        return QueueStatus(
            pending=self._queue.qsize(),
            processing=1 if self._current else 0,
            current_task=self._current.id if self._current else None,
            failed_ids=list(self._failed),
            failed=sum(1 for t in recent_tasks if t.status == "failed"),
            done=sum(1 for t in recent_tasks if t.status == "done"),
            tasks=task_dicts,
        )

    async def _worker(self) -> None:
        while True:
            task = await self._queue.get()
            if task is None:
                # Sentinel → shutdown
                self._queue.task_done()
                break

            # Stale project guard
            if task.project_id not in self._active_projects:
                logger.debug(
                    "IngestQueue: skip stale task %s (project=%s removed)",
                    task.id,
                    task.project_id,
                )
                self._queue.task_done()
                continue

            self._current = task
            task.status = "processing"
            logger.info("IngestQueue: processing task %s", task.id)

            try:
                from .project_mutex import with_project_lock
                await with_project_lock(task.project_id, self._handler, task)
                # Do not override if the pipeline set the status itself (e.g. "skipped")
                if task.status not in ("skipped", "failed"):
                    task.status = "done"
            except Exception as e:
                task.status = "failed"
                task.error = str(e)
                self._failed.append(task.id)
                logger.error("IngestQueue: task %s failed: %s", task.id, e)
            finally:
                self._current = None
                self._queue.task_done()


# ── Global singleton per-app (injected into the FastAPI lifespan) ─────────────

_global_queue: IngestQueue | None = None


def get_global_queue() -> IngestQueue:
    if _global_queue is None:
        raise RuntimeError("IngestQueue is not initialized. Call init_global_queue() first.")
    return _global_queue


def init_global_queue(handler: TaskHandler) -> IngestQueue:
    global _global_queue
    _global_queue = IngestQueue(handler=handler)
    return _global_queue
