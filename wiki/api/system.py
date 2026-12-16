"""
API: System utilities — install packages, health, Copilot token detection, etc.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

router = APIRouter(prefix="/api/system", tags=["system"])
logger = __import__('logging').getLogger(__name__)

# ── In-memory token cache (survives for the lifetime of the server process) ──
_in_memory_token: str = ""

# Allowlist: only known converter packages can be installed via this endpoint
# markitdown needs [all] to include PDF (pdfminer.six), DOCX, XLSX, PPTX extras.
_ALLOWED_PACKAGES = {"docling", "markitdown", "sentence-transformers"}
_INSTALL_MAP: dict[str, str] = {
    "markitdown": "markitdown[all]",
    "sentence-transformers": "sentence-transformers>=3.0",
}


@router.get("/install")
async def install_package(tool: str = Query(..., description="Package to install")):
    """Stream pip install output for an allowed converter package."""
    if tool not in _ALLOWED_PACKAGES:
        raise HTTPException(status_code=400, detail=f"Package '{tool}' is not allowed. Allowed: {sorted(_ALLOWED_PACKAGES)}")

    package = _INSTALL_MAP.get(tool, tool)

    async def stream():
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue()

        def run_pip() -> None:
            """Run pip install in a thread — works on Windows SelectorEventLoop."""
            proc = subprocess.Popen(
                [sys.executable, "-m", "pip", "install", package],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            assert proc.stdout is not None
            for raw in proc.stdout:
                line = raw.decode(errors="replace").rstrip()
                loop.call_soon_threadsafe(queue.put_nowait, line)
            proc.wait()
            loop.call_soon_threadsafe(queue.put_nowait, f"[exit:{proc.returncode}]")

        loop.run_in_executor(None, run_pip)

        while True:
            line = await queue.get()
            yield f"data: {line}\n\n"
            if line.startswith("[exit:"):
                return

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Copilot token detection ───────────────────────────────────────────────────

# llm-wiki's own OAuth token cache (written after Device Code login)
_WIKI_TOKEN_CACHE = Path.home() / ".config" / "llm-wiki" / "copilot" / "github_oauth_token.json"


def _save_wiki_token(token: str) -> None:
    """Persist the GitHub OAuth token for future auto-detect."""
    global _in_memory_token
    _in_memory_token = token  # always save to memory first
    try:
        from ..llm.providers.copilot_provider import save_github_token_and_invalidate_cache
        save_github_token_and_invalidate_cache(token)
    except Exception as e:
        # Fallback: direct file write if import fails
        logger.warning("_save_wiki_token: copilot_provider import failed (%s), direct write", e)
        try:
            _WIKI_TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)
            _WIKI_TOKEN_CACHE.write_text(json.dumps({"token": token}), encoding="utf-8")
            logger.info("Copilot token saved to %s", _WIKI_TOKEN_CACHE)
        except Exception as e2:
            logger.error("Failed to save Copilot token to disk: %s", e2)


def _load_wiki_token() -> str:
    """Load previously saved GitHub OAuth token from llm-wiki cache."""
    try:
        if _WIKI_TOKEN_CACHE.exists():
            data = json.loads(_WIKI_TOKEN_CACHE.read_text(encoding="utf-8"))
            return str(data.get("token", ""))
    except Exception:
        pass
    return ""


def _detect_copilot_token_from_fs() -> str:
    """Try to find a GitHub OAuth token from known local file paths."""
    # 1. In-memory cache (set by Device Code login in current session)
    if _in_memory_token:
        return _in_memory_token

    # 2. Check llm-wiki's own disk cache (written after Device Code login)
    cached = _load_wiki_token()
    if cached:
        return cached

    home = Path.home()
    app_data = os.environ.get("APPDATA", "")
    local_app_data = os.environ.get("LOCALAPPDATA", "")

    candidates: list[Path] = [
        # macOS — GitHub Copilot CLI
        home / "Library" / "Application Support" / "github-copilot" / "hosts.json",
        # macOS/Linux — GitHub Copilot CLI alt path
        home / ".config" / "github-copilot" / "hosts.json",
        # Windows — GitHub Copilot CLI
        Path(app_data) / "GitHub Copilot" / "hosts.json",
        Path(app_data) / "github-copilot" / "hosts.json",
        Path(local_app_data) / "GitHub Copilot" / "hosts.json",
    ]

    # Windows: VSCode Copilot extension globalStorage
    if sys.platform == "win32":
        for vscode_dir in ("Code", "Code - Insiders"):
            base = Path(app_data) / vscode_dir / "User" / "globalStorage"
            for ext_dir in ("github.copilot", "github.copilot-nightly"):
                ext_path = base / ext_dir
                if not ext_path.exists():
                    continue
                for fname in ("session.json", "token.json", "hosts.json"):
                    fpath = ext_path / fname
                    if not fpath.exists():
                        continue
                    try:
                        data = json.loads(fpath.read_text(encoding="utf-8"))
                        token = (
                            (data.get("github.com") or {}).get("oauth_token")
                            or data.get("oauth_token")
                            or data.get("token")
                            or data.get("accessToken")
                        )
                        if token and str(token).startswith("gh"):
                            return str(token)
                    except Exception:
                        pass

    for p in candidates:
        try:
            if not p.exists():
                continue
            data = json.loads(p.read_text(encoding="utf-8"))
            entry = data.get("github.com") or (data[next(iter(data))] if data else {})
            token = entry.get("oauth_token") if isinstance(entry, dict) else None
            if token:
                return str(token)
        except Exception:
            pass

    # Fallback: gh CLI
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=5
        )
        token = result.stdout.strip()
        if token and token.startswith("gh"):
            return token
    except Exception:
        pass

    return ""


@router.get("/copilot/detect")
async def detect_copilot_token() -> dict:
    """Detect GitHub OAuth token from local filesystem / GitHub CLI."""
    logger.info("detect_copilot_token: cache_path=%s exists=%s", _WIKI_TOKEN_CACHE, _WIKI_TOKEN_CACHE.exists())
    token = _detect_copilot_token_from_fs()
    if token:
        logger.info("detect_copilot_token: found token (len=%d)", len(token))
        return {"token": token}
    logger.warning("detect_copilot_token: no token found")
    raise HTTPException(status_code=404, detail="No Copilot token found on this machine.")


# ── Copilot Device Code login flow ────────────────────────────────────────────

_COPILOT_CLIENT_ID = "Iv1.b507a08c87ecfe98"
_DEVICE_CODE_URL = "https://github.com/login/device/code"
_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"


class DeviceCodeStartResponse(BaseModel):
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


class DeviceCodePollRequest(BaseModel):
    device_code: str


# ── Device-code session cancellation ─────────────────────────────────────────
# Each call to await_device_code gets a unique session_id.
# When a new session starts, it bumps _active_session_id, causing all older
# sessions to abort their loop on the next iteration.
_active_session_id: int = 0


@router.post("/copilot/device-code/start", response_model=DeviceCodeStartResponse)
async def start_device_code_flow() -> DeviceCodeStartResponse:
    """Start GitHub Device Code OAuth flow. Returns user_code + verification_uri for the UI."""
    global _active_session_id
    # Cancel any previous await_device_code loops
    _active_session_id += 1
    logger.info("start_device_code_flow: new session_id=%d (cancelling previous)", _active_session_id)

    async with httpx.AsyncClient(timeout=15, verify=False) as client:
        resp = await client.post(
            _DEVICE_CODE_URL,
            headers={"Accept": "application/json"},
            data={"client_id": _COPILOT_CLIENT_ID, "scope": "read:user"},
        )
        if not resp.is_success:
            raise HTTPException(status_code=502, detail=f"GitHub returned {resp.status_code}")
        data = resp.json()
        return DeviceCodeStartResponse(
            device_code=data["device_code"],
            user_code=data["user_code"],
            verification_uri=data.get("verification_uri", "https://github.com/login/device"),
            expires_in=data.get("expires_in", 900),
            interval=data.get("interval", 5),
        )


@router.post("/copilot/device-code/poll")
async def poll_device_code(req: DeviceCodePollRequest) -> dict:
    """Poll GitHub ONCE for the access token. Returns {token} when authorized, or {pending: true}."""
    async with httpx.AsyncClient(timeout=15, verify=False) as client:
        resp = await client.post(
            _ACCESS_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": _COPILOT_CLIENT_ID,
                "device_code": req.device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
        if not resp.is_success:
            raise HTTPException(status_code=502, detail=f"GitHub returned {resp.status_code}")
        data = resp.json()
        if data.get("access_token"):
            token = data["access_token"]
            logger.info("Device Code poll: got access_token, saving...")
            _save_wiki_token(token)
            return {"token": token}
        error = data.get("error", "")
        if error in ("authorization_pending", "slow_down"):
            return {"pending": True, "slow_down": error == "slow_down"}
        raise HTTPException(status_code=400, detail=data.get("error_description", error))


@router.post("/copilot/device-code/await")
async def await_device_code(req: DeviceCodePollRequest) -> dict:
    """Long-poll: internally loops until GitHub returns the token (mirrors desktop behavior).
    Returns {token} on success. Raises 408 on timeout, 400 if denied, 409 if superseded."""
    global _active_session_id
    my_session_id = _active_session_id  # snapshot at entry

    expires_at = asyncio.get_event_loop().time() + 900  # max 15 min
    interval = 5.0

    async with httpx.AsyncClient(timeout=15, verify=False) as client:
        while asyncio.get_event_loop().time() < expires_at:
            # Abort if a newer session has started
            if _active_session_id != my_session_id:
                logger.info("await_device_code: session %d superseded by %d — aborting", my_session_id, _active_session_id)
                raise HTTPException(status_code=409, detail="Superseded by a newer login session")

            await asyncio.sleep(interval)

            # Re-check after sleep (another session may have started while sleeping)
            if _active_session_id != my_session_id:
                logger.info("await_device_code: session %d superseded after sleep — aborting", my_session_id)
                raise HTTPException(status_code=409, detail="Superseded by a newer login session")

            try:
                resp = await client.post(
                    _ACCESS_TOKEN_URL,
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": _COPILOT_CLIENT_ID,
                        "device_code": req.device_code,
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    },
                )
                if not resp.is_success:
                    logger.warning("await_device_code: GitHub %s — retrying", resp.status_code)
                    continue
                data = resp.json()
                logger.debug("await_device_code: GitHub response keys=%s", list(data.keys()))
                if data.get("access_token"):
                    token = data["access_token"]
                    logger.info("await_device_code: token acquired, saving")
                    _save_wiki_token(token)
                    return {"token": token}
                error = data.get("error", "")
                if error == "slow_down":
                    interval = min(interval + 5, 30)
                elif error == "access_denied":
                    raise HTTPException(status_code=400, detail="Login cancelled by user")
                elif error not in ("authorization_pending", ""):
                    raise HTTPException(status_code=400, detail=data.get("error_description", error))
            except HTTPException:
                raise
            except asyncio.CancelledError:
                logger.info("await_device_code: request cancelled (client disconnected) — session %d", my_session_id)
                raise
            except Exception as e:
                logger.warning("await_device_code: request error %s — retrying", e)

    raise HTTPException(status_code=408, detail="Device code expired")
