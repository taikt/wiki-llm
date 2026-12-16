# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · Bahasa Indonesia · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> Wiki pribadi bertenaga LLM — impor dokumen Anda, cari dengan RAG hibrida, ajak bicara dengan pengetahuan Anda, dan jelajahi graf pengetahuan yang terhubung.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Fitur

- 📥 **Impor dokumen** — ubah PDF, DOCX, PPTX, XLSX, HTML, dan gambar menjadi halaman wiki Markdown (`docling` / `markitdown`)
- 🔍 **Pencarian hibrida** — BM25 + embedding vektor digabung dengan RRF pada ChromaDB
- 🤖 **Chat dengan sitasi** — jawaban streaming SSE berdasarkan halaman wiki, dengan `[[WikiLinks]]` yang dapat diklik
- 🕸️ **Graf pengetahuan** — penautan entitas dan deteksi komunitas (NetworkX + Louvain)
- 🧠 **Embedding** — endpoint HTTP (LM Studio / Ollama / OpenAI) atau `sentence-transformers` lokal
- 🔌 **Banyak penyedia LLM** — GitHub Copilot, OpenAI, Anthropic, Ollama, dan endpoint kustom kompatibel OpenAI
- 🌐 **Pencarian web opsional** — Tavily atau SerpAPI dimasukkan ke konteks
- 🧹 **Lint wiki** — cek struktural (halaman yatim, tautan rusak) dan lint semantik berbasis LLM
- 🖥️ **Berbagai antarmuka** — Web UI (React), aplikasi Electron (macOS / Linux / Windows), dan ekstensi VS Code
- 📝 **Markdown dulu** — editor CodeMirror, frontmatter YAML, sintaks `[[WikiLink]]`

## Mengapa LLM Wiki

| | LLM Wiki |
|---|---|
| Akses | Self-hosted, open source (MIT) |
| Data | Catatan, vektor, dan graf tersimpan di mesin Anda |
| Pencarian | Hibrida BM25 + vektor (RRF) + graf pengetahuan |
| Model | Bawa penyedia sendiri (Copilot, OpenAI, Anthropic, Ollama, kustom) |
| Antarmuka | Web, desktop, dan VS Code di atas satu API |

## Stack Teknologi

| Lapisan | Stack |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **Lapisan LLM** | Registry penyedia yang dapat dipasang |
| **Embedding** | Endpoint HTTP atau `sentence-transformers` lokal |
| **Parsing dokumen** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Desktop** | Electron 31 + electron-builder |
| **IDE** | Ekstensi VS Code (`wiki-vscode`) |
| **Pengujian** | pytest, ruff, mypy |

## Arsitektur

```mermaid
flowchart LR
    UI[Web UI / Desktop / VS Code] -->|REST + SSE /api| API[Backend FastAPI]
    API --> REG[Registry penyedia LLM]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Kustom)]
    API --> IDX[(Penyimpanan vektor ChromaDB)]
    API --> GRAPH[(Graf pengetahuan)]
    API --> FS[(Markdown wiki / file mentah)]
    API --> EMB[Pipeline embedding]
    API --> SEARCH[Pencarian hibrida: BM25 + vektor RRF]
```

## Mulai Cepat

### 1. Kloning repositori

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # atau ".[markitdown]"
pip install -e ".[local-embed]" # embedding lokal

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# atau: ./start.sh
```

- Dokumentasi API: <http://127.0.0.1:8765/docs>
- Health check: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # keluaran di wiki/static/
```

### 4. Aplikasi desktop (Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. Ekstensi VS Code

```bash
cd wiki-vscode
npm install
# Tekan F5 untuk Extension Development Host, atau paketkan VSIX:
npx vsce package
```

## Konfigurasi

### Rahasia — `.env`

Buat file `.env` di akar repositori (jangan pernah di-commit):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Penyedia opsional
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Pencarian web opsional
TAVILY_API_KEY=

# Server
HOST=127.0.0.1
PORT=8765
```

### Konfigurasi proyek — `.llm-wiki/config.json`

Tempatkan `config.json` di folder `.llm-wiki/` setiap proyek wiki:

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

Nilai `llm.provider` yang didukung: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Variabel Lingkungan

| Variabel | Deskripsi |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Token OAuth GitHub untuk penyedia Copilot |
| `OPENAI_API_KEY` | Kunci API OpenAI |
| `ANTHROPIC_API_KEY` | Kunci API Anthropic |
| `TAVILY_API_KEY` | Kunci pencarian web Tavily (opsional) |
| `HOST` / `PORT` | Alamat dan port server (default `127.0.0.1:8765`) |

## Struktur Proyek

```
wiki-llm/
├── wiki/                    # Backend Python (FastAPI)
│   ├── api/                 # Handler REST + SSE
│   ├── domain/              # Model Pydantic & konfigurasi
│   ├── infra/               # Repositori file, project store, adaptor ChromaDB
│   ├── llm/                 # Registry & implementasi penyedia
│   ├── services/            # Pipeline ingest, pencarian, embedding, graf, lint
│   └── static/              # Aset web hasil build
├── web/                     # Web UI React + TypeScript (Vite)
├── wiki-desktop/            # Aplikasi Electron
├── wiki-vscode/             # Ekstensi VS Code
├── tests/                   # Pengujian unit & integrasi
├── docs/                    # Dokumen arsitektur, desain, penggunaan + i18n
├── design/                  # Diagram PlantUML
├── LICENSE                  # Lisensi MIT
└── CONTRIBUTING.md          # Panduan kontribusi
```

## Ikhtisar API

Semua endpoint berada di bawah `/api` (dokumen interaktif di `/docs`).

| Grup | Endpoint |
|---|---|
| Proyek | `GET/POST /api/projects` |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Pencarian | `GET /api/search/{project_id}?q=...` |
| Chat | `POST /api/chat` (SSE streaming + sitasi) |
| Halaman | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Graf | `GET /api/graph/{project_id}?communities=true` |
| Lint | Lint struktural + semantik |

Contoh permintaan ada di [docs/USAGE.md](../../docs/USAGE.md).

## Dokumentasi

- [Panduan penggunaan](../../docs/USAGE.md)
- [Arsitektur](../../docs/ARCHITECTURE.md)
- [Ikhtisar desain](../../docs/DESIGN.md)

## Berkontribusi

Kontribusi sangat diterima! Baca [CONTRIBUTING.md](../../CONTRIBUTING.md) untuk alur kerja, konvensi, dan cara menjalankan pemeriksaan sebelum membuka pull request.

## Lisensi

Dirilis di bawah [Lisensi MIT](../../LICENSE). Gratis untuk penggunaan pribadi maupun komersial.
