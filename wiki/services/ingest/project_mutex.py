"""
Ingest: Project Mutex — per-project async lock to prevent race conditions.

Ported from TypeScript llm_wiki src/lib/project-mutex.ts.

Problem:
  If 2 ingest tasks run in parallel for the same project:
    - Task A reads wiki/index.md → LLM emits → writes
    - Task B reads wiki/index.md at the same time → LLM emits → writes (overwriting Task A's result)
  This race condition leads to data loss.

Solution:
  Promise-chain lock (FIFO queue) per projectPath.
  Mechanism: each call awaits the lock before running fn, releases it when fn finishes.
  No timeout — fn must complete (or raise an exception).

Usage:
    async with ProjectMutex.lock("my-project"):
        # only 1 coroutine enters here at a time for project "my-project"
        await read_and_write_wiki_page()

    # Or use the helper:
    result = await with_project_lock("my-project", my_async_fn, arg1, arg2)
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from contextlib import asynccontextmanager
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Module-level registry: projectPath → asyncio.Lock
_project_locks: dict[str, asyncio.Lock] = {}


def _get_lock(project_path: str) -> asyncio.Lock:
    """Get or create a Lock for project_path."""
    if project_path not in _project_locks:
        _project_locks[project_path] = asyncio.Lock()
    return _project_locks[project_path]


@asynccontextmanager
async def project_lock(project_path: str):
    """
    Async context manager: acquire per-project lock.

    Example:
        async with project_lock("/path/to/project"):
            await do_ingest()
    """
    lock = _get_lock(project_path)
    async with lock:
        logger.debug("ProjectMutex: acquired lock for %s", project_path)
        try:
            yield
        finally:
            logger.debug("ProjectMutex: released lock for %s", project_path)


async def with_project_lock(
    project_path: str,
    fn: Callable[..., Coroutine[Any, Any, T]],
    *args: Any,
    **kwargs: Any,
) -> T:
    """
    Run async fn() under the per-project lock.

    Args:
        project_path: Absolute path to the project root (used as the lock key)
        fn:           Async function to serialize
        *args:        Positional args cho fn
        **kwargs:     Keyword args cho fn

    Returns:
        Result of fn()

    Example:
        result = await with_project_lock(project.path, ingest_pipeline.run, task)
    """
    async with project_lock(project_path):
        return await fn(*args, **kwargs)


def reset_project_locks() -> None:
    """Clear all locks. Used for testing."""
    _project_locks.clear()
