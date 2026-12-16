# LLM Wiki

![LLM Wiki](docs/assets/social-preview.png)

English · [简体中文](docs/i18n/README.zh-CN.md) · [日本語](docs/i18n/README.ja.md) · [한국어](docs/i18n/README.ko.md) · [Français](docs/i18n/README.fr.md) · [Português (BR)](docs/i18n/README.pt-BR.md) · [Türkçe](docs/i18n/README.tr.md) · [Bahasa Indonesia](docs/i18n/README.id.md) · [Español](docs/i18n/README.es.md) · [Tiếng Việt](docs/i18n/README.vi.md)

> An LLM-powered personal wiki — ingest your documents, search them with hybrid RAG, chat with your knowledge, and explore a connected knowledge graph.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Features

- 📥 **Document ingest** — turn PDF, DOCX, PPTX, XLSX, HTML and images into Markdown wiki pages (via `docling` or `markitdown`)
- 🔍 **Hybrid search** — BM25 + vector embeddings fused with Reciprocal Rank Fusion (RRF) over ChromaDB
- 🤖 **Chat with citations** — SSE-streamed answers grounded in your wiki pages, with clickable `[[WikiLinks]]`
- 🕸️ **Knowledge graph** — entity linking and community detection (NetworkX + Louvain)
- 🧠 **Embeddings** — HTTP endpoint (LM Studio / Ollama / OpenAI) or local `sentence-transformers`
- 🔌 **Multiple LLM providers** — GitHub Copilot, OpenAI, Anthropic, Ollama, and custom OpenAI-compatible endpoints
- 🌐 **Optional web search** — Tavily or SerpAPI grounded into chat context
- 🧹 **Wiki linting** — structural checks (orphans, broken links) and LLM-based semantic lint
- 🖥️ **Multiple interfaces** — Web UI (React), Electron desktop app (macOS / Linux / Windows), and a VS Code extension
- 📝 **Markdown-first** — CodeMirror editor, YAML frontmatter, `[[WikiLink]]` syntax

## Why LLM Wiki

| | LLM Wiki |
|---|---|
| Access | Self-hosted, open source (MIT) |
| Data | Your notes, vectors and graph stay on your machine |
| Retrieval | Hybrid BM25 + vector search with RRF, plus a knowledge graph |
| Models | Bring your own provider (Copilot, OpenAI, Anthropic, Ollama, custom) |
| Interfaces | Web, desktop, and VS Code — all backed by one API |

## Tech Stack

| Layer | Stack |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **LLM layer** | Pluggable provider registry (Copilot, OpenAI, Anthropic, Ollama, custom) |
| **Embeddings** | HTTP endpoint or local `sentence-transformers` |
| **Document parsing** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Desktop** | Electron 31 + electron-builder (macOS, Linux, Windows) |
| **IDE** | VS Code extension (`wiki-vscode`) |
| **Tests** | pytest, ruff, mypy |

## Architecture

```mermaid
flowchart LR
    UI[Web UI / Desktop / VS Code] -->|REST + SSE /api| API[FastAPI Backend]
    API --> REG[LLM Provider Registry]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Custom)]
    API --> IDX[(ChromaDB Vector Store)]
    API --> GRAPH[(Knowledge Graph)]
    API --> FS[(Wiki Markdown / Raw Files)]
    API --> EMB[Embedding Pipeline]
    API --> SEARCH[Hybrid Search: BM25 + Vector RRF]
```

## Quick Start

### 1. Clone the repository

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

# Optional extras
pip install -e ".[docling]"     # or ".[markitdown]" for document conversion
pip install -e ".[local-embed]" # for local sentence-transformers embeddings

# Configure secrets (see Configuration)
cp config.json.example config.json

# Start the API server
uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# or: ./start.sh
```

- API docs (Swagger UI): <http://127.0.0.1:8765/docs>
- Health check: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
# Production build → served by the backend at / :
npm run build      # outputs to wiki/static/
```

### 4. Desktop app (Electron)

```bash
cd wiki-desktop
npm install
npm run dev          # dev mode
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. VS Code extension

```bash
cd wiki-vscode
npm install
# Press F5 to launch the Extension Development Host, or package a VSIX:
npx vsce package
```

## Configuration

### Secrets — `.env`

Create a `.env` file at the repository root (never commit it):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Optional providers
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Optional web search
TAVILY_API_KEY=

# Server
HOST=127.0.0.1
PORT=8765
```

### Project config — `.llm-wiki/config.json`

Place a `config.json` inside the `.llm-wiki/` folder of each wiki project:

```json
{
  "llm": {
    "provider": "copilot",
    "model": "gpt-4.1",
    "account": "your-account"
  },
  "embedding": { "enabled": false }
}
```

Supported `llm.provider` values: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Environment Variables

| Variable | Description |
|---|---|
| `COPILOT_GITHUB_TOKEN` | GitHub OAuth token for the Copilot provider |
| `OPENAI_API_KEY` | OpenAI API key (also used by the optional embedding/web search) |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `TAVILY_API_KEY` | Tavily web search key (optional) |
| `HOST` / `PORT` | Server bind address and port (default `127.0.0.1:8765`) |

## Project Structure

```
wiki-llm/
├── wiki/                    # Python backend (FastAPI)
│   ├── main.py              # App entry point + CLI
│   ├── api/                 # REST + SSE route handlers
│   ├── domain/              # Pydantic models & config
│   ├── infra/               # File repository, project store, ChromaDB adapter
│   ├── llm/                 # Provider registry + providers (copilot, openai, ...)
│   ├── services/            # Ingest, search, embedding, graph, lint pipelines
│   └── static/              # Built web assets (served by the API)
├── web/                     # React + TypeScript web UI (Vite)
├── wiki-desktop/            # Electron desktop app (macOS / Linux / Windows)
├── wiki-vscode/             # VS Code extension
├── tests/                   # Unit + integration tests
├── docs/                    # Architecture, design, usage docs + i18n READMEs
├── design/                  # PlantUML sequence & component diagrams
├── LICENSE                  # MIT License
└── CONTRIBUTING.md          # Contribution guide
```

## API Overview

All endpoints are under `/api` (interactive docs at `/docs`).

| Group | Endpoints |
|---|---|
| Projects | `GET/POST /api/projects`, project config |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Search | `GET /api/search/{project_id}?q=...` (hybrid BM25 + vector) |
| Chat | `POST /api/chat` (SSE streaming with citations) |
| Pages | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Graph | `GET /api/graph/{project_id}?communities=true` |
| Lint | Structural + semantic lint endpoints |

See [docs/USAGE.md](docs/USAGE.md) for request examples.

## Documentation

- [Usage guide](docs/USAGE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Design overview](docs/DESIGN.md)

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, coding conventions, and how to run checks before opening a pull request.

## Related projects

More open-source projects by the same author:

| Project | What it is |
|---|---|
| [Javis Notebook](https://github.com/taikt/javis-notebook) | Open-source NotebookLM alternative — upload documents, RAG chat with citations (FastAPI + React) |
| [free-llm-picker](https://github.com/taikt/free-llm-picker) | VS Code extension: use free LLM providers (OpenRouter, Groq, Gemini, NVIDIA NIM…) inside Copilot Chat |
| [llm-wiki-skill](https://github.com/taikt/llm-wiki-skill) | Agent skill that turns your notes and documents into a personal markdown LLM wiki |
| [cpp-executor](https://github.com/taikt/cpp-executor) | High-performance C++20 event loop framework — messages, timers, promises and coroutines |

---

## License

Released under the [MIT License](LICENSE). Free for personal and commercial use.
