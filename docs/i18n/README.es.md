# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · Español · [Tiếng Việt](README.vi.md)

> Una wiki personal impulsada por LLM — importa tus documentos, busca con RAG híbrido, conversa con tu conocimiento y explora un grafo de conocimiento conectado.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Características

- 📥 **Ingesta de documentos** — convierte PDF, DOCX, PPTX, XLSX, HTML e imágenes en páginas wiki Markdown (`docling` / `markitdown`)
- 🔍 **Búsqueda híbrida** — BM25 + embeddings vectoriales fusionados con RRF sobre ChromaDB
- 🤖 **Chat con citas** — respuestas en streaming SSE basadas en tus páginas wiki, con `[[WikiLinks]]` clicables
- 🕸️ **Grafo de conocimiento** — enlazado de entidades y detección de comunidades (NetworkX + Louvain)
- 🧠 **Embeddings** — endpoint HTTP (LM Studio / Ollama / OpenAI) o `sentence-transformers` local
- 🔌 **Múltiples proveedores LLM** — GitHub Copilot, OpenAI, Anthropic, Ollama y endpoints personalizados compatibles con OpenAI
- 🌐 **Búsqueda web opcional** — Tavily o SerpAPI añadidos al contexto
- 🧹 **Lint de la wiki** — comprobaciones estructurales (huérfanas, enlaces rotos) y lint semántico con LLM
- 🖥️ **Múltiples interfaces** — Web UI (React), app Electron (macOS / Linux / Windows) y extensión de VS Code
- 📝 **Markdown primero** — editor CodeMirror, frontmatter YAML, sintaxis `[[WikiLink]]`

## Por qué LLM Wiki

| | LLM Wiki |
|---|---|
| Acceso | Autoalojado, código abierto (MIT) |
| Datos | Notas, vectores y grafo permanecen en tu máquina |
| Búsqueda | Híbrida BM25 + vectores (RRF) + grafo de conocimiento |
| Modelos | Trae tu propio proveedor (Copilot, OpenAI, Anthropic, Ollama, personalizado) |
| Interfaces | Web, escritorio y VS Code sobre una sola API |

## Stack tecnológico

| Capa | Stack |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **Capa LLM** | Registro de proveedores conectable |
| **Embeddings** | Endpoint HTTP o `sentence-transformers` local |
| **Análisis de documentos** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Escritorio** | Electron 31 + electron-builder |
| **IDE** | Extensión de VS Code (`wiki-vscode`) |
| **Pruebas** | pytest, ruff, mypy |

## Arquitectura

```mermaid
flowchart LR
    UI[Web UI / Escritorio / VS Code] -->|REST + SSE /api| API[Backend FastAPI]
    API --> REG[Registro de proveedores LLM]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Personalizado)]
    API --> IDX[(ChromaDB)]
    API --> GRAPH[(Grafo de conocimiento)]
    API --> FS[(Markdown de la wiki / archivos crudos)]
    API --> EMB[Pipeline de embeddings]
    API --> SEARCH[Búsqueda híbrida: BM25 + vectores RRF]
```

## Inicio rápido

### 1. Clona el repositorio

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # o ".[markitdown]"
pip install -e ".[local-embed]" # embeddings locales

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# o: ./start.sh
```

- Docs de la API: <http://127.0.0.1:8765/docs>
- Health check: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # salida en wiki/static/
```

### 4. App de escritorio (Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. Extensión de VS Code

```bash
cd wiki-vscode
npm install
# Pulsa F5 para el Extension Development Host, o empaqueta un VSIX:
npx vsce package
```

## Configuración

### Secretos — `.env`

Crea un archivo `.env` en la raíz (nunca lo subas):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Proveedores opcionales
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Búsqueda web opcional
TAVILY_API_KEY=

# Servidor
HOST=127.0.0.1
PORT=8765
```

### Config del proyecto — `.llm-wiki/config.json`

Coloca un `config.json` dentro de la carpeta `.llm-wiki/` de cada proyecto wiki:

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

Valores admitidos de `llm.provider`: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Variables de entorno

| Variable | Descripción |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Token OAuth de GitHub para el proveedor Copilot |
| `OPENAI_API_KEY` | Clave API de OpenAI |
| `ANTHROPIC_API_KEY` | Clave API de Anthropic |
| `TAVILY_API_KEY` | Clave de búsqueda web Tavily (opcional) |
| `HOST` / `PORT` | Dirección y puerto del servidor (por defecto `127.0.0.1:8765`) |

## Estructura del proyecto

```
wiki-llm/
├── wiki/                    # Backend Python (FastAPI)
│   ├── api/                 # Handlers REST + SSE
│   ├── domain/              # Modelos Pydantic y config
│   ├── infra/               # Repositorio de archivos, project store, adaptador ChromaDB
│   ├── llm/                 # Registro e implementaciones de proveedores
│   ├── services/            # Pipelines de ingesta, búsqueda, embeddings, grafo, lint
│   └── static/              # Assets web compilados
├── web/                     # Web UI React + TypeScript (Vite)
├── wiki-desktop/            # App Electron
├── wiki-vscode/             # Extensión VS Code
├── tests/                   # Pruebas unitarias y de integración
├── docs/                    # Docs de arquitectura, diseño, uso + i18n
├── design/                  # Diagramas PlantUML
├── LICENSE                  # Licencia MIT
└── CONTRIBUTING.md          # Guía de contribución
```

## Descripción general de la API

Todos los endpoints están bajo `/api` (docs interactivas en `/docs`).

| Grupo | Endpoints |
|---|---|
| Proyectos | `GET/POST /api/projects` |
| Ingesta | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Búsqueda | `GET /api/search/{project_id}?q=...` |
| Chat | `POST /api/chat` (SSE streaming con citas) |
| Páginas | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Grafo | `GET /api/graph/{project_id}?communities=true` |
| Lint | Lint estructural + semántico |

Ejemplos de peticiones en [docs/USAGE.md](../../docs/USAGE.md).

## Documentación

- [Guía de uso](../../docs/USAGE.md)
- [Arquitectura](../../docs/ARCHITECTURE.md)
- [Descripción del diseño](../../docs/DESIGN.md)

## Contribuir

¡Las contribuciones son bienvenidas! Lee [CONTRIBUTING.md](../../CONTRIBUTING.md) para el flujo de trabajo, las convenciones y cómo ejecutar las comprobaciones antes de abrir un pull request.

## Licencia

Publicado bajo la [Licencia MIT](../../LICENSE). Gratis para uso personal y comercial.
