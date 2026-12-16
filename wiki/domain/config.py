"""
Configuration models cho LLM Wiki.

Similar to wiki-store.ts but uses Pydantic v2 + env var support.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# ── LLM Provider Config ───────────────────────────────────────────────────────

ProviderName = Literal["openai", "anthropic", "google", "ollama", "custom", "copilot"]


class LlmConfig(BaseModel):
    """Config for an LLM provider."""
    provider: ProviderName = "openai"
    api_key: str = ""
    model: str = "gpt-4o"
    base_url: str = ""           # cho custom / ollama
    max_context_size: int = 128_000   # chars
    temperature: float = 0.0
    max_tokens: int = 8192
    top_p: float = 1.0
    # Copilot specific
    account: str | None = None   # Copilot account name


class EmbeddingConfig(BaseModel):
    """Config cho embedding pipeline.

    provider='http'  → call an OpenAI-compatible HTTP endpoint (LM Studio, Ollama, OpenAI API...)
    provider='local' → use sentence-transformers in-process (no external server needed,
                       model auto-downloads from HuggingFace on first use and caches at ~/.cache/huggingface/)
    """
    enabled: bool = False
    provider: Literal["http", "local"] = "http"
    # HTTP provider
    endpoint: str = "http://127.0.0.1:1234/v1/embeddings"
    api_key: str = ""
    model: str = "text-embedding-3-small"
    # Local (sentence-transformers) provider
    local_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Optional: absolute path to an already-downloaded model (used when a corporate network blocks HuggingFace).
    # If empty → auto-download from HuggingFace (requires internet).
    local_model_path: str = ""
    # Chunking
    max_chunk_chars: int = 1000
    overlap_chunk_chars: int = 200


class SearchApiConfig(BaseModel):
    """Config for web search (Tavily or SerpAPI)."""
    provider: Literal["tavily", "serpapi", "none"] = "none"
    api_key: str = ""


class MultimodalConfig(BaseModel):
    """Config cho image captioning pipeline."""
    enabled: bool = False
    use_main_llm: bool = True
    provider: ProviderName = "openai"
    api_key: str = ""
    model: str = "gpt-4o"
    base_url: str = ""


class ExternalConverterConfig(BaseModel):
    """Config cho external document converter (PDF/DOCX/PPTX → Markdown).

    When enabled=True, formats in `formats` will use the external tool instead of the default extractor.

    Currently supported tools:
      - "docling"    : ML-based, high quality, supports OCR for scanned PDFs (pip install docling)
      - "markitdown" : Microsoft's lightweight option, no ML needed (pip install 'markitdown[all]')

    To add a new tool: implement ConverterProtocol in services/ingest/converters/ and register
    it in REGISTRY in converters/base.py.
    """
    enabled: bool = False
    tool: str = Field(
        default="docling",
        description="Tool name: 'docling' | 'markitdown' | a registered custom tool name.",
    )
    formats: list[str] = Field(
        default_factory=lambda: [
            "pdf", "docx", "pptx", "xlsx", "xls", "html", "htm",
            "png", "jpg", "jpeg", "tiff", "tif", "bmp", "webp",
        ],
        description="List of extensions (without dots) that use the external tool when enabled=True.",
    )


class ProjectConfig(BaseModel):
    """Full config of a project — stored at .llm-wiki/config.json."""
    llm: LlmConfig = Field(default_factory=LlmConfig)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    search_api: SearchApiConfig = Field(default_factory=SearchApiConfig)
    multimodal: MultimodalConfig = Field(default_factory=MultimodalConfig)
    converter: ExternalConverterConfig = Field(default_factory=ExternalConverterConfig)
    output_language: str = ""   # "" = auto-detect


# ── App-level Settings (from .env) ─────────────────────────────────────────────

class AppSettings(BaseSettings):
    """Settings loaded from environment / .env file."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    host: str = "127.0.0.1"
    port: int = 8765

    # Default provider keys (can be overridden per-project)
    openai_api_key: str = ""

    # Copilot
    copilot_github_token: str = ""
    copilot_github_token_taikt: str = ""

    # Tavily
    tavily_api_key: str = ""

    # SerpAPI (from .env or Electron configToEnv)
    serpapi_key: str = ""
    wiki_search_api_key: str = ""   # WIKI_SEARCH_API_KEY from Electron
    wiki_search_provider: str = ""  # WIKI_SEARCH_PROVIDER from Electron

    # Projects data dir
    data_dir: str = "~/.llm-wiki"


_settings: AppSettings | None = None


def get_settings() -> AppSettings:
    global _settings
    if _settings is None:
        _settings = AppSettings()
    return _settings
