"""
API: Chat Sessions — persistent chat history per project.
Sessions are stored as JSON files at {project_path}/.llm-wiki/sessions/
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from pathlib import Path

import aiofiles
import aiofiles.os
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..infra.project_store import ProjectStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sessions", tags=["sessions"])

_SESSIONS_SUBDIR = Path(".llm-wiki") / "sessions"


# ── Pydantic models ─────────────────────────────────────────────────────────

class SessionMeta(BaseModel):
    id: str
    title: str
    created_at: float   # Unix timestamp
    updated_at: float
    message_count: int


class SessionFull(SessionMeta):
    messages: list[dict]


class SaveSessionRequest(BaseModel):
    messages: list[dict]
    title: str | None = None


# ── Helpers ─────────────────────────────────────────────────────────────────

def _sessions_dir(project_path: Path) -> Path:
    return project_path / _SESSIONS_SUBDIR


def _session_file(project_path: Path, session_id: str) -> Path:
    return _sessions_dir(project_path) / f"{session_id}.json"


async def _resolve_project_path(project_id: str) -> Path:
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return Path(project.path)


def _auto_title(messages: list[dict]) -> str:
    """Generate a title from the first user message (max 60 chars)."""
    for m in messages:
        if m.get("role") == "user":
            content = str(m.get("content", "")).strip()
            return content[:60] or "New Chat"
    return "New Chat"


def _strip_streaming(messages: list[dict]) -> list[dict]:
    """Remove the `streaming` field from messages before saving."""
    return [{k: v for k, v in m.items() if k != "streaming"} for m in messages]


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/{project_id}", response_model=list[SessionMeta])
async def list_sessions(project_id: str):
    """List of project sessions, sorted by updated_at desc (meta only)."""
    project_path = await _resolve_project_path(project_id)
    sdir = _sessions_dir(project_path)

    if not sdir.exists():
        return []

    metas: list[SessionMeta] = []
    for f in sdir.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            metas.append(SessionMeta(
                id=data["id"],
                title=data.get("title", "Chat"),
                created_at=data.get("created_at", 0.0),
                updated_at=data.get("updated_at", 0.0),
                message_count=len(data.get("messages", [])),
            ))
        except Exception:
            logger.warning("Cannot parse session file: %s", f)

    metas.sort(key=lambda s: s.updated_at, reverse=True)
    return metas[:100]


@router.post("/{project_id}", response_model=SessionMeta, status_code=201)
async def create_session(project_id: str):
    """Create a new (empty) session, return its meta."""
    project_path = await _resolve_project_path(project_id)
    sdir = _sessions_dir(project_path)
    await aiofiles.os.makedirs(sdir, exist_ok=True)

    now = time.time()
    session_id = uuid.uuid4().hex[:12]
    data: dict = {
        "id": session_id,
        "title": "New Chat",
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }

    async with aiofiles.open(_session_file(project_path, session_id), "w", encoding="utf-8") as fh:
        await fh.write(json.dumps(data, ensure_ascii=False))

    logger.debug("Created session %s for project %s", session_id, project_id)
    return SessionMeta(id=session_id, title="New Chat", created_at=now, updated_at=now, message_count=0)


@router.get("/{project_id}/{session_id}", response_model=SessionFull)
async def get_session(project_id: str, session_id: str):
    """Load the full session including messages."""
    project_path = await _resolve_project_path(project_id)
    sf = _session_file(project_path, session_id)

    if not sf.exists():
        raise HTTPException(status_code=404, detail="Session not found.")

    try:
        data = json.loads(sf.read_text(encoding="utf-8"))
        messages = data.get("messages", [])
        return SessionFull(
            id=data["id"],
            title=data.get("title", "Chat"),
            created_at=data.get("created_at", 0.0),
            updated_at=data.get("updated_at", 0.0),
            message_count=len(messages),
            messages=messages,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load session: {e}") from e


@router.put("/{project_id}/{session_id}", response_model=SessionMeta)
async def save_session(project_id: str, session_id: str, req: SaveSessionRequest):
    """Save / update a session's messages. Auto-generate title from the first user message."""
    project_path = await _resolve_project_path(project_id)
    sdir = _sessions_dir(project_path)
    await aiofiles.os.makedirs(sdir, exist_ok=True)

    sf = _session_file(project_path, session_id)

    # Keep created_at from the old file if it exists
    created_at = time.time()
    if sf.exists():
        try:
            existing = json.loads(sf.read_text(encoding="utf-8"))
            created_at = existing.get("created_at", created_at)
        except Exception:
            pass

    now = time.time()
    messages_clean = _strip_streaming(req.messages)
    title = req.title or _auto_title(messages_clean)

    data = {
        "id": session_id,
        "title": title,
        "created_at": created_at,
        "updated_at": now,
        "messages": messages_clean,
    }

    async with aiofiles.open(sf, "w", encoding="utf-8") as fh:
        await fh.write(json.dumps(data, ensure_ascii=False, indent=2))

    return SessionMeta(
        id=session_id,
        title=title,
        created_at=created_at,
        updated_at=now,
        message_count=len(messages_clean),
    )


@router.delete("/{project_id}/{session_id}", status_code=204)
async def delete_session(project_id: str, session_id: str):
    """Delete a session."""
    project_path = await _resolve_project_path(project_id)
    sf = _session_file(project_path, session_id)

    if not sf.exists():
        raise HTTPException(status_code=404, detail="Session not found.")

    sf.unlink()
    logger.debug("Deleted session %s for project %s", session_id, project_id)
