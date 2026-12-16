"""
GitHub Copilot LLM provider — adapted from cortex/llm/providers/copilot_provider.py.

Authentication flow:
  1. GitHub OAuth token (Device Code flow or env vars)
  2. Exchange for a short-lived Copilot API token (30 min)
  3. Call the OpenAI-compatible endpoint: https://api.individual.githubcopilot.com

Env vars:
  COPILOT_GITHUB_TOKEN          — GitHub OAuth token (any account)
  COPILOT_GITHUB_TOKEN_<NAME>   — token for account <NAME> (e.g. taikt)

Config trong project config:
    {
      "llm": {
        "provider": "copilot",
        "model": "gpt-4.1",
        "account": "taikt"
      }
    }
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
from openai import AsyncOpenAI, APIConnectionError, APIStatusError, RateLimitError

from ..base import LLMProvider
from ..streaming import ErrorEvent, StreamEvent
from ..types import LLMConfig, Message, ToolDefinition
from .openai_provider import OpenAIProvider

logger = logging.getLogger(__name__)

# ── Copilot OAuth app ─────────────────────────────────────────────────────────
_COPILOT_CLIENT_ID = "Iv1.b507a08c87ecfe98"
_COPILOT_SCOPE = "read:user"

_DEVICE_CODE_URL = "https://github.com/login/device/code"
_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
_COPILOT_TOKEN_URL = "https://api.github.com/copilot_internal/v2/token"

_DEFAULT_BASE_URL = "https://api.individual.githubcopilot.com"
# For business accounts, the token's proxy-ep field contains proxy.business.githubcopilot.com
# which must be converted to api.business.githubcopilot.com (the actual API endpoint).
# copilot-proxy.githubusercontent.com does NOT serve /chat/completions — returns 404.
_EDITOR_VERSION = "vscode/1.96.2"
_USER_AGENT = "GitHubCopilotChat/0.26.7"
_GITHUB_API_VERSION = "2025-04-01"

_CACHE_DIR = Path.home() / ".config" / "llm-wiki" / "copilot"


def _get_system_proxy() -> str | None:
    """
    Detect system HTTPS proxy.
    Priority: env vars (HTTPS_PROXY / HTTP_PROXY) → Windows Registry IE settings.
    httpx reads env vars automatically, but NOT Windows Registry — this fills the gap.
    """
    # 1. Env vars (httpx already handles these, but check for logging)
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        val = os.environ.get(key, "").strip()
        if val:
            logger.debug("_get_system_proxy: found env var %s=%s", key, val)
            return val

    # 2. Windows Registry (Internet Explorer / WinInet proxy settings)
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            ) as key:
                proxy_enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
                if proxy_enable:
                    proxy_server, _ = winreg.QueryValueEx(key, "ProxyServer")
                    if proxy_server:
                        # ProxyServer may be "host:port" or "https=host:port;http=host:port"
                        # Normalize to http://host:port
                        server = str(proxy_server).strip()
                        # Extract https-specific if present
                        for part in server.split(";"):
                            if part.startswith("https="):
                                server = part[6:]
                                break
                            if part.startswith("http="):
                                server = part[5:]
                        if not server.startswith(("http://", "https://")):
                            server = f"http://{server}"
                        logger.info("_get_system_proxy: detected Windows Registry proxy: %s", server)
                        return server
        except Exception as e:
            logger.debug("_get_system_proxy: registry read failed: %s", e)

    # 3. urllib fallback (reads env vars + some platform-specific sources)
    try:
        import urllib.request
        proxies = urllib.request.getproxies()
        for key in ("https", "http"):
            if proxies.get(key):
                logger.debug("_get_system_proxy: found via urllib: %s", proxies[key])
                return proxies[key]
    except Exception:
        pass

    return None


def _make_permissive_ssl_context():
    """
    Build a maximally permissive SSL context for corporate environments:
      - No certificate verification
      - Loads Windows system CA store (trusts corporate SSL inspection CA)
      - Allows TLS 1.0+ and all cipher suites
      - Disables hostname checking
    """
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    # Try to allow TLS 1.0+ (some corporate proxies use older TLS)
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1
    except (AttributeError, ssl.SSLError):
        pass

    # Load Windows system CA store — trusts corporate SSL inspection CA
    # (without this, even verify=False may not handle all cases)
    if sys.platform == "win32":
        for store_name in ("ROOT", "CA"):
            try:
                for cert_der, _encoding, _trust in ssl.enum_certificates(store_name):
                    try:
                        ctx.load_verify_locations(cadata=cert_der)
                    except Exception:
                        pass
            except Exception:
                pass

    # Permit weak ciphers that corporate proxies sometimes use
    for cipher_str in ("ALL:@SECLEVEL=0", "DEFAULT@SECLEVEL=0", "DEFAULT"):
        try:
            ctx.set_ciphers(cipher_str)
            break
        except ssl.SSLError:
            continue

    return ctx


def _make_httpx_client(**extra) -> httpx.AsyncClient:
    """
    Create an httpx.AsyncClient with:
      - http2=False (Copilot returns 421 on HTTP/2)
      - Permissive SSL context (corporate SSL inspection friendly)
      - Proxy auto-detected from Windows Registry / env vars
    """
    proxy = _get_system_proxy()
    if proxy:
        logger.info("_make_httpx_client: using proxy=%s", proxy)
    ssl_context = _make_permissive_ssl_context()
    return httpx.AsyncClient(
        http2=False,
        verify=ssl_context,
        proxy=proxy,
        limits=httpx.Limits(
            max_keepalive_connections=10,
            max_connections=20,
            keepalive_expiry=60,
        ),
        **extra,
    )

def _token_cache_path(account: str) -> Path:
    return _CACHE_DIR / f"token_{account}.json"


def save_github_token_and_invalidate_cache(
    token: str,
    account: str | None = None,
) -> None:
    """
    Called when the user saves a new GitHub OAuth token via UI (Settings or Device Code).

    1. Write to github_oauth_token.json (fallback for all processes)
    2. Delete all token_*.json (Copilot API short-lived cache) → forces a re-exchange
    3. Update the env var in the current process → takes effect immediately, no restart needed
    """
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Save the GitHub OAuth token to disk cache
    oauth_cache = _CACHE_DIR / "github_oauth_token.json"
    oauth_cache.write_text(json.dumps({"token": token}), encoding="utf-8")
    logger.info("save_github_token: saved OAuth token to %s", oauth_cache)

    # 2. Delete all Copilot API short-lived token caches → force re-exchange
    cleared = []
    for p in _CACHE_DIR.glob("token_*.json"):
        try:
            p.unlink()
            cleared.append(p.name)
        except Exception as e:
            logger.warning("save_github_token: cannot clear cache %s: %s", p, e)
    if cleared:
        logger.info("save_github_token: cleared Copilot API caches: %s", cleared)

    # 3. Update the env var in the current process (no server restart needed)
    if account:
        env_key = f"COPILOT_GITHUB_TOKEN_{account.upper()}"
        os.environ[env_key] = token
        logger.info("save_github_token: updated env var %s", env_key)
    # Always update the generic env var so _resolve_github_token finds it immediately
    os.environ["COPILOT_GITHUB_TOKEN"] = token
    logger.info("save_github_token: updated env var COPILOT_GITHUB_TOKEN")


def _load_cached_token(account: str) -> dict | None:
    path = _token_cache_path(account)
    try:
        data = json.loads(path.read_text())
        if isinstance(data, dict) and "token" in data and "expires_at" in data:
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return None


def _save_cached_token(account: str, token: str, expires_at_ms: int) -> None:
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _token_cache_path(account).write_text(
        json.dumps({"token": token, "expires_at": expires_at_ms})
    )


def _is_token_valid(cached: dict) -> bool:
    return cached["expires_at"] - time.time() * 1000 > 5 * 60 * 1000


def _parse_base_url_from_token(token: str) -> str:
    """
    Parse proxy-ep= field from token string, convert proxy.* → api.* host.
    Returns default base URL if not found (same logic as cortex).
    """
    m = re.search(r"(?:^|;)\s*proxy-ep=([^;\s]+)", token, re.IGNORECASE)
    if not m:
        return _DEFAULT_BASE_URL
    ep = m.group(1).strip()
    if not ep.startswith(("http://", "https://")):
        ep = f"https://{ep}"
    try:
        from urllib.parse import urlparse
        host = urlparse(ep).hostname or ""
        # Convert proxy.* → api.* (e.g. proxy.business.githubcopilot.com → api.business.githubcopilot.com)
        # copilot-proxy.githubusercontent.com does NOT serve /chat/completions (returns 404).
        host = re.sub(r"^proxy\.", "api.", host, flags=re.IGNORECASE)
        logger.debug("_parse_base_url_from_token: resolved base_url=https://%s", host)
        return f"https://{host}"
    except Exception:
        return _DEFAULT_BASE_URL


def _resolve_github_token(account: str | None) -> str:
    generic = os.environ.get("COPILOT_GITHUB_TOKEN", "").strip()
    if generic:
        return generic

    if account:
        key = f"COPILOT_GITHUB_TOKEN_{account.upper()}"
        specific = os.environ.get(key, "").strip()
        if specific:
            return specific

    # Fallback: wiki disk cache (saved after Device Code login or auto-detect)
    _WIKI_OAUTH_CACHE = Path.home() / ".config" / "llm-wiki" / "copilot" / "github_oauth_token.json"
    try:
        if _WIKI_OAUTH_CACHE.exists():
            import json as _json
            data = _json.loads(_WIKI_OAUTH_CACHE.read_text(encoding="utf-8"))
            cached_tok = str(data.get("token", "")).strip()
            if cached_tok:
                logger.debug("_resolve_github_token: found token in wiki disk cache")
                return cached_tok
    except Exception:
        pass

    # Fallback: gh CLI
    try:
        import subprocess
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=5
        )
        token = result.stdout.strip()
        if token:
            return token
    except Exception:
        pass

    raise RuntimeError(
        "GitHub token for Copilot not found.\n"
        "Run: python -m wiki.llm.providers.copilot_login\n"
        "Or set COPILOT_GITHUB_TOKEN in your .env file, or go to Settings to configure your LLM provider."
    )


async def _fetch_copilot_token(github_token: str) -> tuple[str, int, str]:
    """Exchange GitHub OAuth token → Copilot short-lived token."""
    async with _make_httpx_client(timeout=15) as client:
        resp = await client.get(
            _COPILOT_TOKEN_URL,
            headers={
                "Authorization": f"Bearer {github_token}",
                "Editor-Version": _EDITOR_VERSION,
                "User-Agent": _USER_AGENT,
                "X-Github-Api-Version": _GITHUB_API_VERSION,
                "Accept": "application/json",
            },
        )
        if not resp.is_success:
            raise RuntimeError(
                f"Copilot token exchange failed: HTTP {resp.status_code} - {resp.text[:200]}"
            )
        data = resp.json()

    token = data.get("token", "")
    expires_raw = data.get("expires_at")
    if not token:
        raise RuntimeError(f"Copilot token response missing 'token': {data}")

    if isinstance(expires_raw, (int, float)) and expires_raw > 0:
        expires_at_ms = int(expires_raw * 1000) if expires_raw < 1e11 else int(expires_raw)
    else:
        expires_at_ms = int((time.time() + 1800) * 1000)

    base_url = _parse_base_url_from_token(token)
    return token, expires_at_ms, base_url


class CopilotProvider(OpenAIProvider):
    """
    GitHub Copilot LLM provider.

    Subclasses OpenAIProvider — inherits all streaming, tool-call, and vision logic.
    Adds automatic Copilot token refresh (exchange GitHub OAuth → short-lived token every ~30 min).

    Args:
        account: Copilot account name (e.g. "taikt") | None (uses the COPILOT_GITHUB_TOKEN env var)
        github_token: Explicit GitHub OAuth token override.
    """

    def __init__(
        self,
        account: str | None = None,
        github_token: str | None = None,
    ) -> None:
        self._account = account or "default"
        self._github_token_override = github_token
        self._lock = asyncio.Lock()
        self._token_expires_at_ms: int = 0

        # Warm up from disk cache if available
        base_url = _DEFAULT_BASE_URL
        initial_token = "placeholder"
        cached = _load_cached_token(self._account)
        if cached and _is_token_valid(cached):
            initial_token = cached["token"]
            base_url = _parse_base_url_from_token(initial_token)
            self._token_expires_at_ms = cached["expires_at"]
            logger.debug("CopilotProvider: pre-warmed from disk cache (account=%s)", self._account)

        # HTTP/2 disabled: Copilot API returns 421 Misdirected Request on HTTP/2
        # verify=False + proxy: allows going through an internal proxy with SSL inspection.
        # Proxy is auto-detected from env vars / Windows Registry.
        _httpx_client = _make_httpx_client()
        self._client = AsyncOpenAI(
            api_key=initial_token,
            base_url=base_url,
            http_client=_httpx_client,
            max_retries=0,
            default_headers={
                "Editor-Version": _EDITOR_VERSION,
                "User-Agent": _USER_AGENT,
                "Openai-Intent": "conversation-edits",
            },
        )

    @property
    def name(self) -> str:
        return "copilot"

    async def _ensure_fresh_token(self) -> None:
        """Refresh the Copilot token if expired. Thread-safe via asyncio.Lock."""
        now_ms = time.time() * 1000
        if self._token_expires_at_ms - now_ms > 5 * 60 * 1000:
            return  # Fast path: token still valid

        async with self._lock:
            # Double-check after acquiring the lock
            now_ms = time.time() * 1000
            if self._token_expires_at_ms - now_ms > 5 * 60 * 1000:
                return

            logger.debug("CopilotProvider: refreshing token (account=%s)", self._account)

            # Get the GitHub token
            if self._github_token_override:
                github_token = self._github_token_override
            else:
                github_token = _resolve_github_token(
                    None if self._account == "default" else self._account
                )

            token, expires_at_ms, base_url = await _fetch_copilot_token(github_token)
            _save_cached_token(self._account, token, expires_at_ms)
            self._token_expires_at_ms = expires_at_ms

            # Update api_key in-place — keep the connection pool
            self._client.api_key = token
            self._client.base_url = base_url  # type: ignore[assignment]
            logger.info("CopilotProvider: token refreshed, base_url=%s expires_at=%d", base_url, expires_at_ms)

    def _do_chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None,
        config: LLMConfig,
    ) -> AsyncIterator[StreamEvent]:
        return self._stream_with_refresh(messages, tools, config)

    async def _stream_with_refresh(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None,
        config: LLMConfig,
    ) -> AsyncIterator[StreamEvent]:  # type: ignore[override]
        await self._ensure_fresh_token()
        async for event in self._stream(messages, tools, config):
            yield event
