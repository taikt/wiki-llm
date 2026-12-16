# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · Français · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> Un wiki personnel propulsé par LLM — importez vos documents, recherchez avec un RAG hybride, discutez avec vos connaissances et explorez un graphe de connaissances connecté.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Fonctionnalités

- 📥 **Ingestion de documents** — convertit PDF, DOCX, PPTX, XLSX, HTML et images en pages wiki Markdown (`docling` / `markitdown`)
- 🔍 **Recherche hybride** — BM25 + embeddings vectoriels fusionnés par RRF sur ChromaDB
- 🤖 **Chat avec citations** — réponses en streaming SSE fondées sur vos pages wiki, avec `[[WikiLinks]]` cliquables
- 🕸️ **Graphe de connaissances** — liaison d'entités et détection de communautés (NetworkX + Louvain)
- 🧠 **Embeddings** — endpoint HTTP (LM Studio / Ollama / OpenAI) ou `sentence-transformers` local
- 🔌 **Multiples fournisseurs LLM** — GitHub Copilot, OpenAI, Anthropic, Ollama, et endpoints personnalisés compatibles OpenAI
- 🌐 **Recherche web optionnelle** — Tavily ou SerpAPI injectés dans le contexte
- 🧹 **Lint du wiki** — contrôles structurels (orphelins, liens cassés) et lint sémantique par LLM
- 🖥️ **Multiples interfaces** — Web UI (React), application Electron (macOS / Linux / Windows) et extension VS Code
- 📝 **Markdown d'abord** — éditeur CodeMirror, frontmatter YAML, syntaxe `[[WikiLink]]`

## Pourquoi LLM Wiki

| | LLM Wiki |
|---|---|
| Accès | Auto-hébergé, open source (MIT) |
| Données | Notes, vecteurs et graphe restent sur votre machine |
| Recherche | Hybride BM25 + vecteurs (RRF) + graphe de connaissances |
| Modèles | Apportez votre fournisseur (Copilot, OpenAI, Anthropic, Ollama, personnalisé) |
| Interfaces | Web, desktop et VS Code, sur une seule API |

## Stack technique

| Couche | Stack |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **Couche LLM** | Registre de fournisseurs enfichables |
| **Embeddings** | Endpoint HTTP ou `sentence-transformers` local |
| **Analyse de documents** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Desktop** | Electron 31 + electron-builder |
| **IDE** | Extension VS Code (`wiki-vscode`) |
| **Tests** | pytest, ruff, mypy |

## Architecture

```mermaid
flowchart LR
    UI[Web UI / Desktop / VS Code] -->|REST + SSE /api| API[Backend FastAPI]
    API --> REG[Registre de fournisseurs LLM]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Personnalisé)]
    API --> IDX[(ChromaDB)]
    API --> GRAPH[(Graphe de connaissances)]
    API --> FS[(Markdown wiki / fichiers bruts)]
    API --> EMB[Pipeline d'embeddings]
    API --> SEARCH[Recherche hybride : BM25 + vecteurs RRF]
```

## Démarrage rapide

### 1. Cloner le dépôt

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows : .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # ou ".[markitdown]"
pip install -e ".[local-embed]" # embeddings locaux

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# ou : ./start.sh
```

- Docs API : <http://127.0.0.1:8765/docs>
- Health check : <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # sortie dans wiki/static/
```

### 4. Application desktop (Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. Extension VS Code

```bash
cd wiki-vscode
npm install
# F5 pour lancer l'Extension Development Host, ou empaqueter un VSIX :
npx vsce package
```

## Configuration

### Secrets — `.env`

Créez un fichier `.env` à la racine (ne le committez jamais) :

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Fournisseurs optionnels
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Recherche web optionnelle
TAVILY_API_KEY=

# Serveur
HOST=127.0.0.1
PORT=8765
```

### Config projet — `.llm-wiki/config.json`

Placez un `config.json` dans le dossier `.llm-wiki/` de chaque projet wiki :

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

Valeurs `llm.provider` prises en charge : `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Variables d'environnement

| Variable | Description |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Token OAuth GitHub pour le fournisseur Copilot |
| `OPENAI_API_KEY` | Clé API OpenAI |
| `ANTHROPIC_API_KEY` | Clé API Anthropic |
| `TAVILY_API_KEY` | Clé de recherche web Tavily (optionnelle) |
| `HOST` / `PORT` | Adresse et port d'écoute (défaut `127.0.0.1:8765`) |

## Structure du projet

```
wiki-llm/
├── wiki/                    # Backend Python (FastAPI)
│   ├── api/                 # Handlers REST + SSE
│   ├── domain/              # Modèles Pydantic et config
│   ├── infra/               # Dépôt fichier, project store, adaptateur ChromaDB
│   ├── llm/                 # Registre et implémentations de fournisseurs
│   ├── services/            # Pipelines ingest, recherche, embeddings, graphe, lint
│   └── static/              # Assets web compilés
├── web/                     # Web UI React + TypeScript (Vite)
├── wiki-desktop/            # Application Electron
├── wiki-vscode/             # Extension VS Code
├── tests/                   # Tests unitaires et d'intégration
├── docs/                    # Docs architecture, design, usage + i18n
├── design/                  # Diagrammes PlantUML
├── LICENSE                  # Licence MIT
└── CONTRIBUTING.md          # Guide de contribution
```

## Aperçu de l'API

Tous les endpoints sont sous `/api` (docs interactives à `/docs`).

| Groupe | Endpoints |
|---|---|
| Projets | `GET/POST /api/projects` |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Recherche | `GET /api/search/{project_id}?q=...` |
| Chat | `POST /api/chat` (SSE streaming avec citations) |
| Pages | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Graphe | `GET /api/graph/{project_id}?communities=true` |
| Lint | Lint structurel + sémantique |

Exemples de requêtes dans [docs/USAGE.md](../../docs/USAGE.md).

## Documentation

- [Guide d'utilisation](../../docs/USAGE.md)
- [Architecture](../../docs/ARCHITECTURE.md)
- [Aperçu de conception](../../docs/DESIGN.md)

## Contribuer

Les contributions sont les bienvenues ! Consultez [CONTRIBUTING.md](../../CONTRIBUTING.md) pour le workflow, les conventions et les vérifications avant une pull request.

## Licence

Publié sous la [licence MIT](../../LICENSE). Gratuit pour un usage personnel et commercial.
