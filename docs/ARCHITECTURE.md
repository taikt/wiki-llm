# LLM Wiki — Architecture Overview

## 1. System Overview

LLM Wiki is an **AI-powered personal knowledge base** — it takes raw documents (PDF, Markdown, text) and uses an LLM to automatically analyze them and generate structured wiki pages linked together via `[[wikilinks]]`.

```
                     ┌─────────────────────────────┐
                     │         Client Layer          │
                     │  React Web UI  │  VS Code Ext │
                     └──────────────────────────────┘
                                    │ HTTP / SSE
                     ┌──────────────▼──────────────┐
                     │       FastAPI Server          │
                     │         port 8765             │
                     └──────────────┬───────────────┘
              ┌──────────┬──────────┼──────────┬──────────┐
              ▼          ▼          ▼          ▼          ▼
           Projects   Ingest     Search      Chat     Wiki/Graph
            CRUD       Queue    Hybrid+RRF   SSE      CRUD/Lint
              │          │          │          │
              └──────────┴──────────┴──────────┘
                                    │
                     ┌──────────────▼──────────────┐
                     │         Service Layer         │
                     │  IngestPipeline │ HybridSearch│
                     │  EmbeddingPipeline │ GraphBuilder│
                     └──────────────┬───────────────┘
              ┌────────────────┬────┴───────────────┐
              ▼                ▼                     ▼
       LLM Providers      ChromaDB              FileSystem
   (Copilot / OpenAI)    (Vector DB)         (Project Dirs)
```

---

## 2. Directory Structure

```
wiki/
├── main.py                  ← FastAPI app entry point
│
├── domain/                  ← Domain models (Pydantic)
│   ├── models.py            → WikiProject, IngestTask, SearchResult, GraphData, ...
│   └── config.py            → LlmConfig, ProjectConfig, AppSettings
│
├── infra/                   ← Infrastructure adapters
│   ├── fs.py                → FileRepository: async file I/O + path sanitization
│   ├── project_store.py     → Load/save project registry + per-project config
│   └── vector_db.py         → VectorRepository (ChromaDB wrapper)
│
├── llm/                     ← LLM client layer
│   ├── base.py              → Abstract LLMProvider interface
│   ├── types.py             → Message, LLMConfig, ToolCall, Usage
│   ├── streaming.py         → StreamEvent types (TextDelta, Stop, Error, ...)
│   ├── registry.py          → Provider registry + factory
│   ├── context_budget.py    → Prompt truncation
│   └── providers/
│       ├── copilot_provider.py  → GitHub Copilot (OAuth → API token)
│       └── openai_provider.py   → OpenAI / custom endpoint
│
├── services/                ← Core business logic
│   ├── ingest/
│   │   ├── pipeline.py      → 12-step ingest pipeline
│   │   ├── queue.py         → asyncio.Queue background worker
│   │   ├── parser.py        → Parse ---FILE: blocks from LLM output
│   │   ├── sanitizer.py     → Input sanitization (control chars, length)
│   │   └── cache.py         → Content-hash cache (skip unchanged files)
│   ├── search/
│   │   ├── bm25.py          → BM25 keyword index
│   │   ├── vector.py        → Vector similarity (ChromaDB)
│   │   └── hybrid.py        → RRF fusion (BM25 + vector)
│   ├── embedding/
│   │   ├── chunker.py       → Markdown-aware chunker (does not split code fences/tables)
│   │   └── pipeline.py      → Chunk → embed → upsert ChromaDB
│   ├── graph/
│   │   ├── builder.py       → Build graph from [[wikilinks]]
│   │   └── community.py     → Louvain community detection (networkx)
│   ├── wiki/
│   │   ├── frontmatter.py   → Parse/write YAML frontmatter
│   │   ├── wikilinks.py     → [[wikilink]] transform + LLM enrichment
│   │   └── lint.py          → Structural + semantic lint
│   ├── review/
│   │   ├── store.py         → ReviewItem persistence (JSON)
│   │   └── sweep.py         → Auto-resolve review items
│   └── research/
│       ├── web_search.py    → Tavily web search
│       └── pipeline.py      → Research: search → LLM synthesize → ingest
│
├── api/                     ← FastAPI routers (9 routers)
│   ├── projects.py          → GET/POST/DELETE /api/projects
│   ├── ingest.py            → POST /api/ingest, GET /api/ingest/status
│   ├── search.py            → GET /api/search/{project_id}
│   ├── wiki.py              → GET/PUT/DELETE /api/wiki/{project_id}/pages
│   ├── graph.py             → GET /api/graph/{project_id}
│   ├── chat.py              → POST /api/chat  [SSE]
│   ├── review.py            → GET/PATCH/DELETE /api/review
│   ├── lint.py              → GET /api/lint/structural, POST /api/lint/semantic
│   └── research.py          → POST /api/research
│
└── utils/
    ├── path_utils.py        → normalize_path, is_safe_ingest_path
    ├── detect_language.py   → Detect the output language
    └── output_language.py   → Build language directive cho prompts
```

---

## 3. Data Flow

### 3.1 Ingest Pipeline (12 steps)

```
[Source File: raw/docs/spec.pdf]
          │
          ▼
  1. FileRepository.read_text()
          │
          ▼
  2. sanitize_ingest_content()         ← strip control chars, truncate
          │
          ▼
  3. IngestCache.is_unchanged()  ──YES──▶ SKIP
          │ NO
          ▼
  4. LLM Stage 1: Analyze
     • summary, entities, topics, language
     • Temperature: 0.2
          │
          ▼
  5. LLM Stage 2: Generate wiki pages
     • Output: ---FILE: wiki/path.md--- blocks
     • Temperature: 0.4
          │
          ▼
  6. parse_file_blocks()               ← extract FILE blocks
          │
          ▼
  7. is_safe_ingest_path()             ← security: block path traversal
          │
          ▼
  8. FileRepository.write()            ← save wiki pages
          │
          ▼
  9. EmbeddingPipeline.run()           ← chunk → embed → ChromaDB
          │
          ▼
 10. enrich_wikilinks()                ← LLM adds [[links]] to pages
          │
          ▼
 11. ReviewStore.save_items()          ← save review suggestions
          │
          ▼
 12. IngestCache.update()              ← update content hash
```

### 3.2 Hybrid Search

```
Query: "kubernetes deployment"
          │
          ├──────────────────┐
          ▼                  ▼
   BM25Search           VectorSearch
   (keyword score)    (semantic similarity)
          │                  │
          └──────────┬───────┘
                     ▼
           RRF Fusion (k=60)
           score = Σ 1/(k+rank)
                     │
                     ▼
            Top-K results (deduplicated,
            title_match boosted)
```

### 3.3 Chat with Context

```
POST /api/chat
  {project_id, messages, context_page_paths}
          │
          ▼
  Load project config (.llm-wiki/config.json)
  → select provider/model/account
          │
          ▼
  Inject wiki pages into the system prompt
  (up to 5 pages × 2000 chars)
          │
          ▼
  LLMProvider.chat(messages, config)
  → async SSE stream
          │
          ▼
  data: {"type":"text","delta":"..."}
  data: {"type":"stop","reason":"stop"}
  data: [DONE]
```

---

## 4. LLM Provider Architecture

### Standard Interface

```python
class LLMProvider(ABC):
    def chat(messages, tools=None, config=None) -> AsyncIterator[StreamEvent]
    def count_tokens(messages) -> int
```

### StreamEvent types

| Event | When |
|-------|---------|
| `TextDeltaEvent(delta)` | Each text chunk streamed back |
| `ToolCallEvent(tool_call)` | LLM calls a function/tool |
| `UsageEvent(usage)` | Token usage (input/output) |
| `StopEvent(reason)` | Stream ends (`stop`, `length`, `tool_calls`) |
| `ErrorEvent(message, retryable)` | Connection error / rate limit |

### Provider details

**CopilotProvider**
- Auth: GitHub OAuth token → exchange for a Copilot API token (30 min, cached)
- Token cache: `~/.config/llm-wiki/copilot/token_{account}.json`
- API: `https://api.individual.githubcopilot.com`
- Env var: `COPILOT_GITHUB_TOKEN_{ACCOUNT_UPPER}`
- Models: `gpt-4.1`, `gpt-4o`, `claude-sonnet-4-5`, ...

**OpenAIProvider**
- Standard OpenAI API or any OpenAI-compatible endpoint
- Supports vision, tool calls, stream_options

---

## 5. Config System

### AppSettings (server-level, from `.env`)

```
HOST, PORT
OPENAI_API_KEY
COPILOT_GITHUB_TOKEN
COPILOT_GITHUB_TOKEN_TAIKT
TAVILY_API_KEY
```

### ProjectConfig (per-project, at `{project}/.llm-wiki/config.json`)

```json
{
  "llm": {
    "provider": "copilot",
    "model": "gpt-4.1",
    "account": "taikt",
    "temperature": 0.0,
    "max_tokens": 8192,
    "max_context_size": 128000
  },
  "embedding": {
    "enabled": false,
    "endpoint": "http://127.0.0.1:1234/v1/embeddings",
    "model": "text-embedding-3-small",
    "max_chunk_chars": 1000,
    "overlap_chunk_chars": 200
  },
  "search_api": {
    "provider": "none",
    "api_key": ""
  },
  "output_language": ""
}
```

**Config priority**: Request body → ProjectConfig → AppSettings defaults

---

## 6. Project Data Layout

```
{project_root}/
├── .llm-wiki/
│   ├── config.json          ← LLM provider config
│   ├── chroma/              ← ChromaDB vector store
│   ├── ingest_cache.json    ← Content-hash cache
│   └── reviews.json         ← Review items
├── wiki/                    ← Generated wiki pages (Markdown)
│   ├── entities/
│   ├── concepts/
│   └── ...
└── raw/                     ← Source documents (input)
    └── docs/

~/.llm-wiki/
└── projects.json            ← Global project registry
```

---

## 7. API Reference nhanh

| Method | Endpoint | Description |
|--------|----------|-------|
| GET | `/api/projects` | List projects |
| POST | `/api/projects` | Create a new project |
| DELETE | `/api/projects/{id}` | Remove project from registry |
| POST | `/api/ingest` | Enqueue ingest task |
| GET | `/api/ingest/status/{id}` | Queue status |
| GET | `/api/search/{id}?q=&top_k=` | Hybrid search |
| GET | `/api/wiki/{id}/pages` | List wiki pages |
| PUT | `/api/wiki/{id}/pages/{path}` | Create/update a page |
| GET | `/api/graph/{id}` | Knowledge graph |
| POST | `/api/chat` | SSE streaming chat |
| GET | `/api/review/{id}` | Review items |
| PATCH | `/api/review/{id}/{item}/resolve` | Resolve review item |
| GET | `/api/lint/{id}/structural` | Structural lint |
| POST | `/api/lint/{id}/semantic` | Semantic lint (LLM) |
| POST | `/api/research` | Trigger research pipeline |
| GET | `/health` | Health check |

---

## 8. Security

### Path Traversal Protection
Every path generated by the LLM must pass through `is_safe_ingest_path()`:
- Must not contain `..`
- Must start with `wiki/`
- No OS special characters
- Only allows `[a-zA-Z0-9/_\-.]`

### Input Sanitization
- `sanitize_ingest_content()`: strip null bytes, control chars, truncate at 200K chars
- `sanitize_wiki_page_content()`: strip embedded `---FILE:` markers (LLM injection prevention)

### LLM Prompt Injection
Wikilink enrichment only accepts a JSON substitution list from the LLM and does not let the LLM rewrite the whole page — limiting the attack surface.

### CORS
`allow_origins=["*"]` combined with `allow_credentials=False` — safe for localhost dev. Production should pin specific origins.

---

## 9. Dependency Graph (Services)

```
API Layer
  └── ProjectStore (async I/O)
  └── LLMProvider (via registry)
  └── IngestQueue → IngestPipeline
                      └── FileRepository
                      └── LLMProvider
                      └── EmbeddingPipeline → VectorRepository
                      └── IngestCache
                      └── ReviewStore
  └── HybridSearch
        └── BM25Index
        └── VectorSearch → VectorRepository
  └── GraphBuilder → CommunityDetector
  └── ReviewStore
  └── LintRunner
```

No circular dependencies — each layer only imports downward.

---

## 10. Tech Stack

| Component | Library | Version |
|-----------|---------|---------|
| Web framework | FastAPI | ≥0.115 |
| HTTP client | httpx | ≥0.27 |
| LLM SDK | openai | ≥1.50 |
| Vector DB | chromadb | ≥0.5 |
| Graph | networkx + python-louvain | ≥3.3 / ≥0.16 |
| Config | pydantic + pydantic-settings | ≥2.7 |
| Async I/O | aiofiles | ≥24.1 |
| Markdown | markdown-it-py | ≥3.0 |
| SSE | sse-starlette | ≥2.1 |
| Linter | ruff | ≥0.5 |
| Tests | pytest + pytest-asyncio | ≥8.2 |
