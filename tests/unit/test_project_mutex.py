"""
Tests: project_mutex — per-project async lock.
"""
import asyncio
import pytest

from wiki.services.ingest.project_mutex import (
    project_lock,
    with_project_lock,
    reset_project_locks,
)


@pytest.fixture(autouse=True)
def clean_locks():
    """Reset locks after each test."""
    reset_project_locks()
    yield
    reset_project_locks()


@pytest.mark.asyncio
async def test_lock_basic():
    """Acquire and release the lock successfully."""
    async with project_lock("/tmp/proj-a"):
        pass  # does not raise


@pytest.mark.asyncio
async def test_lock_serialize():
    """Two coroutines run sequentially when using the same project_lock."""
    results: list[str] = []

    async def task(name: str, delay: float):
        async with project_lock("/tmp/proj"):
            results.append(f"start-{name}")
            await asyncio.sleep(delay)
            results.append(f"end-{name}")

    await asyncio.gather(task("a", 0.05), task("b", 0.01))
    # Even though b's delay is shorter, it must still wait for a to finish due to the shared lock
    assert results.index("end-a") < results.index("start-b") or results.index("end-b") < results.index("start-a")
    # Actually just ensure there is no overlap: end-X must be right before start-Y
    # Pattern: [start-x, end-x, start-y, end-y] HOẶC [start-y, end-y, start-x, end-x]
    pairs = list(zip(results[::2], results[1::2]))
    for start, end in pairs:
        assert start.startswith("start-") and end.startswith("end-")


@pytest.mark.asyncio
async def test_different_projects_parallel():
    """Locks of 2 different projects do not block each other."""
    order: list[str] = []

    async def task(proj: str):
        async with project_lock(proj):
            order.append(f"start-{proj}")
            await asyncio.sleep(0.05)
            order.append(f"end-{proj}")

    # Both run in parallel
    await asyncio.gather(task("/tmp/proj-a"), task("/tmp/proj-b"))
    # Both must start before either ends
    assert order[0].startswith("start-") and order[1].startswith("start-")


@pytest.mark.asyncio
async def test_with_project_lock_returns_result():
    """with_project_lock returns the correct result from fn."""
    async def _fn(x: int) -> int:
        return x * 2

    result = await with_project_lock("/tmp/proj", _fn, 21)
    assert result == 42


@pytest.mark.asyncio
async def test_lock_releases_on_exception():
    """The lock is released even when fn raises an exception."""
    with pytest.raises(ValueError):
        async with project_lock("/tmp/proj-x"):
            raise ValueError("oops")

    # Can acquire again
    async with project_lock("/tmp/proj-x"):
        pass  # no deadlock
