"""
LLM Wiki — FastAPI main application.

Startup (production — do not use --reload because watchfiles will restart when vault files change):
    ./start.sh
    # or:
    uvicorn wiki.main:app --host 0.0.0.0 --port 8765 --no-access-log

Only use --reload when developing Python code (not when vault files are in the same directory):
    uvicorn wiki.main:app --host 0.0.0.0 --port 8765 --reload --reload-include '*.py'
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Load .env as early as possible so every os.environ.get() works correctly
load_dotenv(Path(__file__).parent.parent / ".env", override=False)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import chat, graph, ingest, lint, log_fold, projects, research, review, search, sessions, system, wiki
from .domain.config import AppSettings
from .domain.models import IngestTask
from .infra.project_store import set_global_config_path
from .services.ingest.queue import init_global_queue

# Global config path = config.json next to main.py (wiki server directory)
_SERVER_DIR = Path(__file__).parent.parent
_GLOBAL_CONFIG = _SERVER_DIR / "config.json"

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)

# Attach a dedicated handler to the "wiki" logger so wiki.* logs always show
# in the terminal, regardless of whether uvicorn overrides the root logger after startup.
_wiki_handler = logging.StreamHandler()
_wiki_handler.setFormatter(
    logging.Formatter("%(asctime)s %(levelname)s %(name)s — %(message)s")
)
_wiki_logger = logging.getLogger("wiki")
_wiki_logger.setLevel(logging.DEBUG)
if not _wiki_logger.handlers:
    _wiki_logger.addHandler(_wiki_handler)
_wiki_logger.propagate = True   # still propagate so logs aren't lost when basicConfig works

# Suppress noisy third-party loggers.
# Only need to set the "pdfminer" parent — all child loggers (psparser, cmapdb, ...)
# will automatically inherit the WARNING level per the Python logging hierarchy.
# ── Local embedding singleton (sentence-transformers) ────────────────────────
import threading as _threading
_local_embedders: dict = {}
_local_embedder_lock = _threading.Lock()


def _get_local_embedder_sync(model_name: str, model_path: str = ""):
    """Lazy-load SentenceTransformer singleton per model_name (thread-safe).

    model_path: if set, load from a local path instead of downloading from HuggingFace.
                Useful when a corporate network blocks HuggingFace.
    """
    cache_key = model_path if model_path else model_name
    if cache_key not in _local_embedders:
        with _local_embedder_lock:
            if cache_key not in _local_embedders:
                try:
                    from sentence_transformers import SentenceTransformer  # type: ignore
                    source = model_path if model_path else model_name
                    logger.info("Loading local embedding model: %s", source)
                    _local_embedders[cache_key] = SentenceTransformer(source)
                    logger.info("Local embedding model loaded: %s", source)
                except ImportError as e:
                    raise ImportError(
                        "sentence-transformers is not installed. Go to Settings → Embedding → Install."
                    ) from e
    return _local_embedders[cache_key]


_SILENT_LOGGERS = (
    "pdfminer",   # covers pdfminer.psparser, pdfminer.cmapdb, pdfminer.pdfinterp, ...
    "markitdown",
    "docling",
    "PIL",
    "httpx",
    "httpcore",
    "urllib3",
    "asyncio",
)
for _name in _SILENT_LOGGERS:
    logging.getLogger(_name).setLevel(logging.WARNING)


async def _ingest_handler(task: IngestTask) -> None:
    """Handler cho IngestQueue — wire IngestPipeline per-project."""
    from pathlib import Path
    from .infra.project_store import ProjectStore
    from .llm.registry import create_provider
    from .llm.types import LLMConfig, Message
    from .services.ingest.cache import IngestCache
    from .services.ingest.pipeline import IngestPipeline
    from .services.review import store as review_store

    project = await ProjectStore.get_project(task.project_id)
    if not project:
        raise ValueError(f"Project {task.project_id} does not exist.")

    project_path = Path(project.path)
    project_cfg = await ProjectStore.load_project_config(project_path)
    llm_cfg = project_cfg.llm

    # Priority: env var from Electron > project config (same as chat.py)
    env_provider = os.environ.get("WIKI_LLM_PROVIDER", "").strip()
    provider_name = env_provider or llm_cfg.provider
    env_model = os.environ.get("WIKI_LLM_MODEL", "").strip()
    model_name = env_model or llm_cfg.model

    logger.info(
        "Ingest: task %s — project=%s source=%s provider=%s model=%s",
        task.id, task.project_id, task.source_path,
        provider_name, model_name,
    )

    # Build LLM provider
    if provider_name == "copilot":
        account = llm_cfg.account or os.environ.get("WIKI_LLM_ACCOUNT", "").strip() or "taikt"
        provider = create_provider("copilot", account=account)
    else:
        provider = create_provider(provider_name)

    lm_config = LLMConfig(
        model=model_name,
        temperature=llm_cfg.temperature,
        max_tokens=llm_cfg.max_tokens,
    )

    # Adapter: IngestPipeline.LLMClientProtocol → LLMProvider
    class _LLMAdapter:
        async def chat_complete(self, messages: list[dict], **kwargs) -> str:
            msgs = [Message(role=m["role"], content=m["content"]) for m in messages]
            # max_tokens kwarg overrides config (Stage 2 needs larger output than default)
            cfg = LLMConfig(
                model=lm_config.model,
                temperature=kwargs.get("temperature", lm_config.temperature),
                max_tokens=kwargs.get("max_tokens", lm_config.max_tokens),
            )
            chunks: list[str] = []
            async for event in provider.chat(msgs, config=cfg):
                if hasattr(event, "delta"):
                    chunks.append(event.delta)
            return "".join(chunks)

    # No-op embedding if embedding is disabled
    class _NoopEmbedding:
        async def run(self, page_id: str, content: str, project_path: Path) -> None:
            pass

    cache = IngestCache(project_path)

    # Env vars from Electron override project config for embedding
    env_embedding_enabled = os.environ.get("WIKI_EMBEDDING_ENABLED", "").strip().lower()
    env_embedding_provider = os.environ.get("WIKI_EMBEDDING_PROVIDER", "").strip()
    env_embedding_endpoint = os.environ.get("WIKI_EMBEDDING_ENDPOINT", "").strip()
    env_embedding_api_key = os.environ.get("WIKI_EMBEDDING_API_KEY", "").strip()
    env_embedding_model = os.environ.get("WIKI_EMBEDDING_MODEL", "").strip()
    env_embedding_local_model = os.environ.get("WIKI_EMBEDDING_LOCAL_MODEL", "").strip()
    env_embedding_local_model_path = os.environ.get("WIKI_EMBEDDING_LOCAL_MODEL_PATH", "").strip()

    emb_cfg = project_cfg.embedding
    if env_embedding_enabled in ("1", "true"):
        from .domain.config import EmbeddingConfig
        emb_cfg = EmbeddingConfig(
            enabled=True,
            provider=env_embedding_provider or emb_cfg.provider,  # type: ignore[arg-type]
            endpoint=env_embedding_endpoint or emb_cfg.endpoint,
            api_key=env_embedding_api_key or emb_cfg.api_key,
            model=env_embedding_model or emb_cfg.model,
            local_model=env_embedding_local_model or emb_cfg.local_model,
            local_model_path=env_embedding_local_model_path or emb_cfg.local_model_path,
            max_chunk_chars=emb_cfg.max_chunk_chars,
            overlap_chunk_chars=emb_cfg.overlap_chunk_chars,
        )
    elif env_embedding_enabled in ("0", "false"):
        from .domain.config import EmbeddingConfig
        emb_cfg = EmbeddingConfig(enabled=False)

    if emb_cfg.enabled:
        from .infra.vector_db import VectorRepository
        from .services.embedding.pipeline import EmbeddingPipeline

        chroma_dir = project_path / ".llm-wiki" / "chroma"
        vector_repo = VectorRepository(chroma_dir)

        if emb_cfg.provider == "local":
            import asyncio

            async def _local_embed(texts: list[str]) -> list[list[float]]:
                """sentence-transformers in-process (no external server)."""
                loop = asyncio.get_event_loop()
                embedder = _get_local_embedder_sync(emb_cfg.local_model, emb_cfg.local_model_path)
                result = await loop.run_in_executor(
                    None,
                    lambda: embedder.encode(texts, normalize_embeddings=True).tolist(),
                )
                return result

            embed_fn = _local_embed
            source = emb_cfg.local_model_path or emb_cfg.local_model
            logger.info("Embedding enabled (local): source=%s", source)
        else:
            async def _http_embed(texts: list[str]) -> list[list[float]]:
                """Call the OpenAI-compatible embeddings endpoint per project config."""
                import aiohttp
                headers = {"Content-Type": "application/json"}
                if emb_cfg.api_key:
                    headers["Authorization"] = f"Bearer {emb_cfg.api_key}"
                payload = {"model": emb_cfg.model, "input": texts}
                async with aiohttp.ClientSession() as session:
                    async with session.post(emb_cfg.endpoint, json=payload, headers=headers) as resp:
                        resp.raise_for_status()
                        data = await resp.json()
                        return [item["embedding"] for item in data["data"]]

            embed_fn = _http_embed
            logger.info("Embedding enabled (http): endpoint=%s model=%s", emb_cfg.endpoint, emb_cfg.model)

        embedding: object = EmbeddingPipeline(vector_repo=vector_repo, embed_fn=embed_fn)  # type: ignore
    else:
        embedding = _NoopEmbedding()

    # Build ExternalConverterConfig — env vars from Electron override project config
    from .domain.config import ExternalConverterConfig
    env_converter_enabled = os.environ.get("WIKI_CONVERTER_ENABLED", "").strip().lower()
    env_converter_tool = os.environ.get("WIKI_CONVERTER_TOOL", "").strip()
    env_converter_formats = os.environ.get("WIKI_CONVERTER_FORMATS", "").strip()

    converter_cfg = project_cfg.converter
    if env_converter_enabled in ("1", "true"):
        converter_cfg = ExternalConverterConfig(
            enabled=True,
            tool=env_converter_tool or converter_cfg.tool,
            formats=env_converter_formats.split(",") if env_converter_formats else converter_cfg.formats,
        )
    elif env_converter_enabled in ("0", "false"):
        converter_cfg = ExternalConverterConfig(enabled=False)

    logger.info(
        "Ingest converter: enabled=%s tool=%s formats=%s",
        converter_cfg.enabled, converter_cfg.tool, converter_cfg.formats,
    )

    pipeline = IngestPipeline(
        project_path=project_path,
        llm_client=_LLMAdapter(),
        embedding=embedding,  # type: ignore
        cache=cache,
        converter_cfg=converter_cfg if converter_cfg.enabled else None,
    )

    review_items = []
    async for review_item in await pipeline.run(task):
        review_items.append(review_item)
    if review_items:
        existing = review_store.load_items(str(project_path))
        review_store.save_items(str(project_path), existing + review_items)
        logger.info("Ingest: saved %d review items", len(review_items))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifespan events."""
    # Set global config fallback
    if _GLOBAL_CONFIG.exists():
        set_global_config_path(_GLOBAL_CONFIG)
    else:
        logger.warning("Global config not found: %s", _GLOBAL_CONFIG)

    queue = init_global_queue(_ingest_handler)
    await queue.start()
    logger.info("LLM Wiki server started.")

    yield

    # Shutdown
    await queue.stop()
    logger.info("LLM Wiki server stopped.")


def create_app() -> FastAPI:
    settings = AppSettings()

    app = FastAPI(
        title="LLM Wiki API",
        description="Python port of LLM Wiki — AI-powered wiki with Copilot support.",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,   # cannot combine credentials=True with wildcard origin
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(projects.router)
    app.include_router(ingest.router)
    app.include_router(search.router)
    app.include_router(wiki.router)
    app.include_router(graph.router)
    app.include_router(chat.router)
    app.include_router(review.router)
    app.include_router(lint.router)
    app.include_router(research.router)
    app.include_router(log_fold.router)
    app.include_router(sessions.router)
    app.include_router(system.router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "llm-wiki"}

    # Mount React build (production)
    _static_dir = os.path.join(os.path.dirname(__file__), "static")
    if os.path.isdir(_static_dir):
        app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")

    return app


app = create_app()
