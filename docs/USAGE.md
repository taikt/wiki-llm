# LLM Wiki — Usage Guide

## Installation

```bash
# Clone the repo, create a venv, and install dependencies
python -m venv venv && source venv/bin/activate
pip install -e .
```

## Configuration

### 1. Secrets (`.env`)

Create a `.env` file at the project root:

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Server
HOST=127.0.0.1
PORT=8765
```

### 2. LLM Provider (`config.json`)

Place a `config.json` file in each wiki project's `.llm-wiki/` directory:

```
your-project/
  .llm-wiki/
    config.json     ← config specific to this project
  wiki/
    ...             ← the .md files
```

Contents of `config.json`:

```json
{
  "llm": {
    "provider": "copilot",
    "model": "gpt-4.1",
    "account": "taikt"
  },
  "embedding": {
    "enabled": false
  }
}
```

**Supported providers:**

| provider | example model | Notes |
|----------|-------------|---------|
| `copilot` | `gpt-4.1`, `claude-sonnet-4-5` | Needs `account` + GitHub token in `.env` |
| `openai` | `gpt-4o-mini` | Needs `OPENAI_API_KEY` |

---

## Starting the server

```bash
source venv/bin/activate
uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
```

The API auto-reloads when code changes. Swagger UI: http://127.0.0.1:8765/docs

---

## API nhanh

### Projects

```bash
# Create a new project (point it to a directory with a wiki/ subdirectory)
curl -X POST http://localhost:8765/api/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "My Wiki", "path": "/absolute/path/to/project"}'

# List projects
curl http://localhost:8765/api/projects
```

### Ingest (import documents)

```bash
# Put a file into the processing queue
curl -X POST http://localhost:8765/api/ingest \
  -H "Content-Type: application/json" \
  -d '{"project_id": "uuid-here", "source_path": "raw/docs/spec.pdf"}'

# Check the queue status
curl http://localhost:8765/api/ingest/status/{project_id}
```

### Search

```bash
curl "http://localhost:8765/api/search/{project_id}?q=kubernetes&top_k=5"
```

### Chat (SSE streaming)

```bash
curl -N -X POST http://localhost:8765/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "uuid-here",
    "messages": [{"role": "user", "content": "Explain the system architecture"}],
    "context_page_paths": ["wiki/architecture.md"]
  }'
```

Chat automatically uses the provider/model from the project's `.llm-wiki/config.json`.

### Wiki pages

```bash
# List pages
curl http://localhost:8765/api/wiki/{project_id}/pages

# Read a page
curl http://localhost:8765/api/wiki/{project_id}/pages/wiki/entities/foo.md

# Update a page
curl -X PUT http://localhost:8765/api/wiki/{project_id}/pages/wiki/foo.md \
  -H "Content-Type: application/json" \
  -d '{"content": "# Title\n\nContent..."}'
```

### Graph

```bash
curl "http://localhost:8765/api/graph/{project_id}?communities=true"
```

### Lint

```bash
# Structural lint (orphan pages, broken links)
curl http://localhost:8765/api/lint/{project_id}/structural

# Semantic lint (LLM-based, for one page)
curl -X POST http://localhost:8765/api/lint/{project_id}/semantic \
  -H "Content-Type: application/json" \
  -d '{"page_path": "wiki/entities/foo.md", "provider": "copilot", "model": "gpt-4.1"}'
```

---

## Web UI (React)

```bash
cd web
npm install
npm run dev     # Dev server at http://localhost:5175
```

Build for production (output into `wiki/static/`):

```bash
npm run build
```

After building, static files are served automatically at `http://localhost:8765/`.

---

## VS Code Extension

```bash
cd wiki-vscode
npm install
# F5 to launch the Extension Development Host
# Or build the VSIX:
npx vsce package
```

The extension automatically connects to `http://localhost:8765`.

---

## Test the LLM connection

```bash
# Test Copilot
python test_copilot.py

# Test streaming
python test_copilot.py stream
```

---

## Wiki project directory structure

```
your-project/
  .llm-wiki/
    config.json     ← LLM provider config
  wiki/             ← the wiki pages (Markdown)
    entities/
    concepts/
  raw/              ← raw documents to ingest (PDF, MD, TXT...)
```

Wiki pages use `[[WikiLink]]` syntax to link to each other and YAML frontmatter:

```markdown
---
title: Kubernetes Overview
tags: [infrastructure, container]
created: 2026-04-30
---

# Kubernetes Overview

Kubernetes is... See also [[Docker]] and [[Helm]].
```
