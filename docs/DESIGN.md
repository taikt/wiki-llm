# LLM Wiki — Python Port: Design Overview

> Analysis from the original `llm_wiki` source (TypeScript/Tauri/React)  
> Goal: port to pure Python, improve architectural weaknesses, keep the core logic intact.

---

## 1. Analysis of the Original Architecture (TypeScript/Tauri)

### 1.1 Current Structure

```
llm_wiki/src/
├── types/          → Domain types (WikiProject, WikiPage, FileNode)
├── stores/         → Global state (Zustand): wiki, chat, review, research, activity
├── lib/            → Core logic:
│   ├── llm-client.ts          → Multi-provider LLM streaming
│   ├── ingest.ts              → Doc → Wiki page pipeline
│   ├── ingest-queue.ts        → Background task queue
│   ├── ingest-parse.ts        → Parse LLM FILE blocks
│   ├── ingest-sanitize.ts     → Input sanitization
│   ├── ingest-cache.ts        → Skip unchanged files
│   ├── search.ts              → Hybrid BM25 + vector + RRF
│   ├── embedding.ts           → Chunk → embed → vector store
│   ├── text-chunker.ts        → Markdown-aware recursive chunker
│   ├── wiki-graph.ts          → Knowledge graph + Louvain community detection
│   ├── enrich-wikilinks.ts    → LLM-based auto [[wikilink]] insertion
│   ├── lint.ts                → Orphan, broken-link, no-outlinks checks
│   ├── sweep-reviews.ts       → Auto-resolve review items
│   ├── deep-research.ts       → Web search + LLM research pipeline
│   ├── frontmatter.ts         → YAML frontmatter parse/write
│   ├── clip-watcher.ts        → Clipboard trigger for ingest
│   └── auto-save.ts           → Periodic persistence
├── commands/       → Tauri FS bridge (readFile, writeFile, listDirectory)
└── components/     → React UI: chat, editor, graph, search, settings, sources
```

### 1.2 Strengths of the Original Design

| Strength | Description |
|---|---|
| Multi-provider LLM | OpenAI, Anthropic, Google, Ollama, custom endpoint, Claude Code CLI |
| Hybrid search | BM25 + vector embedding + Reciprocal Rank Fusion (RRF) — very good |
| Security-conscious | Strict path sanitization against LLM prompt injection (`isSafeIngestPath`) |
| Markdown-aware chunker | Does not split inside code fences/tables, keeps heading breadcrumbs |
| Knowledge graph | Louvain community detection to find topic clusters |
| Wikilink enrichment | LLM only returns JSON substitutions, does not rewrite the whole page → safe |
| Context budget | Auto-truncates the prompt when exceeding maxContextSize |

### 1.3 Weaknesses / Areas to Improve

| Issue | Why | Solution in the Python port |
|---|---|---|
| **Tauri-coupled** | FS ops go through the Tauri bridge → cannot run server-side | Use Python `pathlib` + `aiofiles` directly |
| **Global state (Zustand)** | Stores import each other → hard to test, hard to scale | Dependency Injection + clear Service layer |
| **Vector DB via Tauri invoke** | `vector_upsert_chunks` / `vector_search_chunks` are Tauri commands → black box | Use **ChromaDB** (local, no server) or **FAISS** |
| **No async queue primitives** | Uses a module-level `let queue: IngestTask[]` → not thread-safe | `asyncio.Queue` + background worker |
| **LLM client uses browser fetch** | CORS workaround via a Tauri plugin | Pure `httpx.AsyncClient`, no workaround needed |
| **Import side-effects** | Many files import directly into the global store | All services receive config via constructor |
| **Clipboard watcher** | Uses a Tauri plugin → OS-specific | `pyperclip` + asyncio polling (optional feature) |
| **Simple tokenizer** | Custom tokenizer for CJK, but not proper NLP | Keep the logic + improve CJK bigram |
| **No streaming API** | UI uses a React callback stream → not exposed externally | FastAPI StreamingResponse + SSE |
| **No project isolation** | Queue and state mix across projects | Each project has an independent context |

---

## 2. Python Port — Architecture

### 2.1 Overview

```
wiki-py/
├── pyproject.toml
├── README.md
├── wiki/                    ← root package
│   ├── __init__.py
│   ├── main.py              ← FastAPI app entry
│   │
│   ├── domain/              ← Domain models (Pydantic)
│   │   ├── models.py        → WikiProject, WikiPage, FileNode, IngestTask, SearchResult, ...
│   │   └── config.py        → LlmConfig, EmbeddingConfig, SearchApiConfig, ProjectConfig
│   │
│   ├── infra/               ← Infrastructure layer
│   │   ├── fs.py            → FileRepository (async file ops, path sanitization)
│   │   ├── vector_db.py     → VectorRepository (ChromaDB)
│   │   └── project_store.py → ProjectConfigRepository (JSON persistence)
│   │
│   ├── llm/                 ← LLM client layer
│   │   ├── client.py        → streamChat, multi-provider streaming via httpx
│   │   ├── providers.py     → Provider configs (OpenAI, Anthropic, Ollama, ...)
│   │   └── context_budget.py → Prompt truncation logic
│   │
│   ├── services/            ← Core business logic
│   │   ├── ingest/
│   │   │   ├── pipeline.py  → Source doc → wiki pages
│   │   │   ├── parser.py    → Parse FILE blocks from LLM output
│   │   │   ├── sanitizer.py → Input/path sanitization
│   │   │   ├── cache.py     → Skip-unchanged cache
│   │   │   └── queue.py     → asyncio.Queue background worker
│   │   │
│   │   ├── search/
│   │   │   ├── bm25.py      → BM25 keyword search + tokenizer
│   │   │   ├── vector.py    → Vector similarity search
│   │   │   └── hybrid.py    → RRF fusion (BM25 + vector)
│   │   │
│   │   ├── embedding/
│   │   │   ├── chunker.py   → Markdown-aware recursive chunker
│   │   │   └── pipeline.py  → Chunk → embed → upsert
│   │   │
│   │   ├── graph/
│   │   │   ├── builder.py   → Build knowledge graph from wikilinks
│   │   │   ├── community.py → Louvain community detection (networkx)
│   │   │   └── relevance.py → Edge weight / relevance scoring
│   │   │
│   │   ├── wiki/
│   │   │   ├── frontmatter.py  → YAML frontmatter parse/write
│   │   │   ├── wikilinks.py    → [[wikilink]] transform + enrichment
│   │   │   ├── lint.py         → Orphan, broken-link, quality checks
│   │   │   └── cleanup.py      → Dead page cleanup
│   │   │
│   │   ├── review/
│   │   │   ├── store.py     → ReviewItem persistence
│   │   │   └── sweep.py     → Auto-resolve review items
│   │   │
│   │   └── research/
│   │       ├── web_search.py → Tavily / SerpAPI
│   │       └── pipeline.py  → Deep research: search → LLM → ingest
│   │
│   ├── api/                 ← FastAPI routers
│   │   ├── projects.py      → CRUD projects
│   │   ├── ingest.py        → POST /ingest, GET /ingest/queue
│   │   ├── search.py        → GET /search
│   │   ├── wiki.py          → GET/POST/DELETE wiki pages
│   │   ├── graph.py         → GET /graph
│   │   ├── chat.py          → POST /chat (SSE streaming)
│   │   ├── review.py        → GET/POST /review
│   │   ├── lint.py          → GET /lint
│   │   └── research.py      → POST /research
│   │
│   └── utils/
│       ├── path_utils.py    → normalize_path, is_safe_ingest_path, ...
│       ├── detect_language.py → Detect output language
│       └── output_language.py → Build language directive for prompts
│
└── tests/
    ├── unit/
    └── integration/
```

### 2.2 Main Data Flow

```
[Source File] 
    → IngestQueue.add_task()
    → IngestWorker (asyncio background)
    → IngestPipeline.run()
        → FileRepo.read()
        → sanitize_content()
        → check_cache() [skip if unchanged]
        → LLMClient.stream() → [LLM analysis + generation]
        → parse_file_blocks() [extract FILE: blocks]
        → validate_paths() [security: is_safe_ingest_path]
        → FileRepo.write_wiki_pages()
        → EmbeddingPipeline.run() [chunk → embed → upsert ChromaDB]
        → enrich_wikilinks() [LLM JSON substitutions]
        → ReviewStore.save_items()
    → sweep_reviews() [auto-resolve when queue drains]

[Search Query]
    → HybridSearch.search()
        → BM25Search.search() → ranked list 1
        → VectorSearch.search() → ranked list 2
        → rrf_fuse([list1, list2]) → final results
```

### 2.3 LLM Client Design

Improvement over the original: use `httpx.AsyncClient` with timeout, retry, and streaming.

```python
# Supported providers:
# openai, anthropic, google, ollama, custom (openai-compat), claude-code (subprocess)
async def stream_chat(
    config: LlmConfig,
    messages: list[ChatMessage],
    on_token: Callable[[str], Awaitable[None]],
    signal: asyncio.Event | None = None,
    overrides: RequestOverrides | None = None,
) -> None: ...
```

### 2.4 Main Improvements over the Original

#### A. Dependency Injection instead of Global State
```python
# ❌ Original: import the store directly
from stores.wiki_store import useWikiStore
config = useWikiStore.getState().llmConfig

# ✅ Python port: inject qua constructor
class IngestPipeline:
    def __init__(self, llm_client: LLMClient, file_repo: FileRepository, ...):
        ...
```

#### B. Project Context Isolation
```python
# Each request is bound to a specific project_id
# Queue worker check stale context (project changed mid-ingest → abort)
class ProjectContext:
    project_id: str
    project_path: Path
    llm_config: LlmConfig
    embedding_config: EmbeddingConfig
```

#### C. Vector DB: ChromaDB instead of Tauri invoke
```python
# ChromaDB local, persistent, no separate server needed
import chromadb
client = chromadb.PersistentClient(path=str(project_path / ".llm-wiki" / "chroma"))
collection = client.get_or_create_collection("wiki_chunks")
```

#### D. SSE Streaming API
```python
# FastAPI StreamingResponse → client can stream chat like the original
@router.post("/chat")
async def chat_stream(req: ChatRequest):
    async def generate():
        async for token in llm_client.stream(req.messages):
            yield f"data: {json.dumps({'token': token})}\n\n"
    return StreamingResponse(generate(), media_type="text/event-stream")
```

#### E. asyncio.Queue cho Ingest
```python
# Thread-safe, proper async, no module-level mutable state
class IngestQueue:
    def __init__(self):
        self._queue: asyncio.Queue[IngestTask] = asyncio.Queue()
        self._worker_task: asyncio.Task | None = None
```

---

## 3. Tech Stack

| Component | Library | Reason |
|---|---|---|
| Web framework | **FastAPI** | Async-native, SSE support, auto-generates OpenAPI |
| HTTP client | **httpx** | Async, streaming, explicit timeouts |
| Vector DB | **ChromaDB** | Local persistent, no infra needed |
| Graph | **networkx** + **python-louvain** | Louvain community detection |
| YAML | **PyYAML** | Frontmatter parsing |
| Markdown | **mistune** or **markdown-it-py** | Parse headings for the chunker |
| Web search | **httpx** → Tavily API | Keep the original logic |
| Config | **Pydantic v2** | Validation + serialization |
| Persistence | **aiofiles** + **json** | Async file I/O |
| Testing | **pytest + pytest-asyncio** | Async test support |
| Linting | **ruff** | Fast linter |

---

## 4. Implementation Phases

| Phase | Content | Priority |
|---|---|---|
| **Phase 1** | Domain models, FileRepo, LLM Client (streaming) | Must |
| **Phase 2** | Ingest pipeline: parse, sanitize, cache, queue | Must |
| **Phase 3** | Hybrid search: BM25 + vector + RRF | Must |
| **Phase 4** | Embedding pipeline: chunker + ChromaDB | Must |
| **Phase 5** | Wiki services: frontmatter, wikilinks, lint | Should |
| **Phase 6** | Knowledge graph + community detection | Should |
| **Phase 7** | Review sweep + deep research | Nice-to-have |
| **Phase 8** | FastAPI REST/SSE API layer | Must (if a server is needed) |
| **Phase 9** | CLI interface (typer) | Nice-to-have |

---

## 5. Key Design Decisions

### Q1: Server hay CLI?
- **Recommendation**: **FastAPI server** — easy to integrate with a web frontend later, supports SSE streaming, can expose the API to multiple clients.

### Q2: Which Vector DB?
- **Recommendation**: **ChromaDB** (local persistent) — zero config, no server, Pinecone-like API, easy to migrate later.

### Q3: Use LangChain/LiteLLM?
- **Recommendation**: **No** for the core LLM client — the original code implements it directly to control streaming; the port should keep it that way with `httpx`. `litellm` can be used as an optional wrapper.

### Q4: Port the UI?
- **Current scope**: only port the **backend logic** into a Python library/server. The frontend can be reused or recreated later.

---

## 6. Comparison Summary

| | TypeScript/Tauri (original) | Python port |
|---|---|---|
| Runtime | Desktop app (Tauri) | Server / CLI / Library |
| State management | Zustand global stores | DI + service objects |
| LLM streaming | Browser fetch + Tauri plugin | httpx AsyncClient |
| Vector DB | Tauri invoke (black box) | ChromaDB (transparent) |
| Ingest queue | Module-level array + bool | asyncio.Queue |
| File I/O | Tauri FS commands | pathlib + aiofiles |
| Graph | graphology + graphology-communities-louvain (JS) | networkx + python-louvain |
| API | N/A (in-process) | FastAPI REST + SSE |
| Testability | Hard to mock Zustand | Easy with pytest + mock injection |

