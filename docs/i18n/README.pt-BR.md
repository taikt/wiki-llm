# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · Português (BR) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> Uma wiki pessoal com LLM — envie seus documentos, pesquise com RAG híbrido, converse com seu conhecimento e explore um grafo de conhecimento conectado.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Funcionalidades

- 📥 **Ingestão de documentos** — converte PDF, DOCX, PPTX, XLSX, HTML e imagens em páginas wiki Markdown (`docling` / `markitdown`)
- 🔍 **Busca híbrida** — BM25 + embeddings vetoriais fundidos por RRF no ChromaDB
- 🤖 **Chat com citações** — respostas em streaming SSE baseadas nas páginas da wiki, com `[[WikiLinks]]` clicáveis
- 🕸️ **Grafo de conhecimento** — vinculação de entidades e detecção de comunidades (NetworkX + Louvain)
- 🧠 **Embeddings** — endpoint HTTP (LM Studio / Ollama / OpenAI) ou `sentence-transformers` local
- 🔌 **Múltiplos provedores LLM** — GitHub Copilot, OpenAI, Anthropic, Ollama e endpoints personalizados compatíveis com OpenAI
- 🌐 **Busca na web opcional** — Tavily ou SerpAPI incluídos no contexto
- 🧹 **Lint da wiki** — verificações estruturais (órfãs, links quebrados) e lint semântico via LLM
- 🖥️ **Múltiplas interfaces** — Web UI (React), aplicativo Electron (macOS / Linux / Windows) e extensão VS Code
- 📝 **Markdown primeiro** — editor CodeMirror, frontmatter YAML, sintaxe `[[WikiLink]]`

## Por que LLM Wiki

| | LLM Wiki |
|---|---|
| Acesso | Auto-hospedado, código aberto (MIT) |
| Dados | Notas, vetores e grafo ficam na sua máquina |
| Busca | Híbrida BM25 + vetores (RRF) + grafo de conhecimento |
| Modelos | Traga seu provedor (Copilot, OpenAI, Anthropic, Ollama, personalizado) |
| Interfaces | Web, desktop e VS Code sobre uma única API |

## Stack tecnológico

| Camada | Stack |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **Camada LLM** | Registro de provedores plugável |
| **Embeddings** | Endpoint HTTP ou `sentence-transformers` local |
| **Análise de documentos** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Desktop** | Electron 31 + electron-builder |
| **IDE** | Extensão VS Code (`wiki-vscode`) |
| **Testes** | pytest, ruff, mypy |

## Arquitetura

```mermaid
flowchart LR
    UI[Web UI / Desktop / VS Code] -->|REST + SSE /api| API[Backend FastAPI]
    API --> REG[Registro de provedores LLM]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Personalizado)]
    API --> IDX[(ChromaDB)]
    API --> GRAPH[(Grafo de conhecimento)]
    API --> FS[(Markdown da wiki / arquivos brutos)]
    API --> EMB[Pipeline de embeddings]
    API --> SEARCH[Busca híbrida: BM25 + vetores RRF]
```

## Início rápido

### 1. Clone o repositório

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # ou ".[markitdown]"
pip install -e ".[local-embed]" # embeddings locais

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# ou: ./start.sh
```

- Docs da API: <http://127.0.0.1:8765/docs>
- Health check: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # saída em wiki/static/
```

### 4. Aplicativo desktop (Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. Extensão VS Code

```bash
cd wiki-vscode
npm install
# Pressione F5 para o Extension Development Host, ou empacote um VSIX:
npx vsce package
```

## Configuração

### Segredos — `.env`

Crie um arquivo `.env` na raiz (nunca faça commit):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Provedores opcionais
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Busca na web opcional
TAVILY_API_KEY=

# Servidor
HOST=127.0.0.1
PORT=8765
```

### Config do projeto — `.llm-wiki/config.json`

Coloque um `config.json` dentro da pasta `.llm-wiki/` de cada projeto wiki:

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

Valores aceitos de `llm.provider`: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Variáveis de ambiente

| Variável | Descrição |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Token OAuth do GitHub para o provedor Copilot |
| `OPENAI_API_KEY` | Chave da API OpenAI |
| `ANTHROPIC_API_KEY` | Chave da API Anthropic |
| `TAVILY_API_KEY` | Chave de busca web Tavily (opcional) |
| `HOST` / `PORT` | Endereço e porta do servidor (padrão `127.0.0.1:8765`) |

## Estrutura do projeto

```
wiki-llm/
├── wiki/                    # Backend Python (FastAPI)
│   ├── api/                 # Handlers REST + SSE
│   ├── domain/              # Modelos Pydantic e config
│   ├── infra/               # Repositório de arquivos, project store, adaptador ChromaDB
│   ├── llm/                 # Registro e implementações de provedores
│   ├── services/            # Pipelines de ingest, busca, embeddings, grafo, lint
│   └── static/              # Assets web compilados
├── web/                     # Web UI React + TypeScript (Vite)
├── wiki-desktop/            # Aplicativo Electron
├── wiki-vscode/             # Extensão VS Code
├── tests/                   # Testes unitários e de integração
├── docs/                    # Docs de arquitetura, design, uso + i18n
├── design/                  # Diagramas PlantUML
├── LICENSE                  # Licença MIT
└── CONTRIBUTING.md          # Guia de contribuição
```

## Visão geral da API

Todos os endpoints ficam em `/api` (docs interativas em `/docs`).

| Grupo | Endpoints |
|---|---|
| Projetos | `GET/POST /api/projects` |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Busca | `GET /api/search/{project_id}?q=...` |
| Chat | `POST /api/chat` (SSE streaming com citações) |
| Páginas | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Grafo | `GET /api/graph/{project_id}?communities=true` |
| Lint | Lint estrutural + semântico |

Exemplos de requisição em [docs/USAGE.md](../../docs/USAGE.md).

## Documentação

- [Guia de uso](../../docs/USAGE.md)
- [Arquitetura](../../docs/ARCHITECTURE.md)
- [Visão geral do design](../../docs/DESIGN.md)

## Como contribuir

Contribuições são bem-vindas! Leia o [CONTRIBUTING.md](../../CONTRIBUTING.md) para o fluxo de trabalho, convenções e verificações antes de abrir um pull request.

## Licença

Publicado sob a [Licença MIT](../../LICENSE). Gratuito para uso pessoal e comercial.
