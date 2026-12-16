# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · Tiếng Việt

> Wiki cá nhân bật bằng LLM — nhập tài liệu, tìm kiếm bằng RAG kết hợp, trò chuyện với tri thức của bạn và khám phá đồ thị tri thức liên kết.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Tính năng

- 📥 **Nhập tài liệu** — chuyển PDF, DOCX, PPTX, XLSX, HTML, ảnh thành trang wiki Markdown (qua `docling` / `markitdown`)
- 🔍 **Tìm kiếm kết hợp** — BM25 + embedding vector hợp nhất bằng RRF trên ChromaDB
- 🤖 **Chat kèm trích dẫn** — câu trả lời streaming SSE dựa trên trang wiki, có `[[WikiLinks]]` bấm được
- 🕸️ **Đồ thị tri thức** — liên kết thực thể và phát hiện cộng đồng (NetworkX + Louvain)
- 🧠 **Embedding** — endpoint HTTP (LM Studio / Ollama / OpenAI) hoặc `sentence-transformers` local
- 🔌 **Nhiều nhà cung cấp LLM** — GitHub Copilot, OpenAI, Anthropic, Ollama và endpoint tùy chỉnh tương thích OpenAI
- 🌐 **Tìm kiếm web tùy chọn** — Tavily hoặc SerpAPI đưa vào ngữ cảnh
- 🧹 **Lint wiki** — kiểm tra cấu trúc (trang mồ côi, liên kết hỏng) và lint ngữ nghĩa bằng LLM
- 🖥️ **Nhiều giao diện** — Web UI (React), ứng dụng Electron (macOS / Linux / Windows) và extension VS Code
- 📝 **Ưu tiên Markdown** — trình soạn CodeMirror, YAML frontmatter, cú pháp `[[WikiLink]]`

## Vì sao chọn LLM Wiki

| | LLM Wiki |
|---|---|
| Truy cập | Tự lưu trữ, mã nguồn mở (MIT) |
| Dữ liệu | Ghi chú, vector và đồ thị nằm trên máy của bạn |
| Tìm kiếm | Kết hợp BM25 + vector (RRF) + đồ thị tri thức |
| Mô hình | Tự mang nhà cung cấp (Copilot, OpenAI, Anthropic, Ollama, tùy chỉnh) |
| Giao diện | Web, desktop và VS Code trên cùng một API |

## Công nghệ

| Tầng | Công nghệ |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **Tầng LLM** | Registry nhà cung cấp dạng plugin |
| **Embedding** | Endpoint HTTP hoặc `sentence-transformers` local |
| **Xử lý tài liệu** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Desktop** | Electron 31 + electron-builder |
| **IDE** | Extension VS Code (`wiki-vscode`) |
| **Kiểm thử** | pytest, ruff, mypy |

## Kiến trúc

```mermaid
flowchart LR
    UI[Web UI / Desktop / VS Code] -->|REST + SSE /api| API[Backend FastAPI]
    API --> REG[Registry nhà cung cấp LLM]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Tùy chỉnh)]
    API --> IDX[(ChromaDB)]
    API --> GRAPH[(Đồ thị tri thức)]
    API --> FS[(Markdown wiki / tệp gốc)]
    API --> EMB[Pipeline embedding]
    API --> SEARCH[Tìm kiếm kết hợp: BM25 + vector RRF]
```

## Bắt đầu nhanh

### 1. Clone repository

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # hoặc ".[markitdown]"
pip install -e ".[local-embed]" # embedding local

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# hoặc: ./start.sh
```

- Tài liệu API: <http://127.0.0.1:8765/docs>
- Health check: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # xuất ra wiki/static/
```

### 4. Ứng dụng desktop (Electron)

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
# Nhấn F5 để chạy Extension Development Host, hoặc đóng gói VSIX:
npx vsce package
```

## Cấu hình

### Bí mật — `.env`

Tạo tệp `.env` ở thư mục gốc repo (không bao giờ commit):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# Nhà cung cấp tùy chọn
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Tìm kiếm web tùy chọn
TAVILY_API_KEY=

# Server
HOST=127.0.0.1
PORT=8765
```

### Cấu hình dự án — `.llm-wiki/config.json`

Đặt `config.json` trong thư mục `.llm-wiki/` của mỗi dự án wiki:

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

Giá trị `llm.provider` hỗ trợ: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Biến môi trường

| Biến | Mô tả |
|---|---|
| `COPILOT_GITHUB_TOKEN` | GitHub OAuth token cho nhà cung cấp Copilot |
| `OPENAI_API_KEY` | Khóa API OpenAI |
| `ANTHROPIC_API_KEY` | Khóa API Anthropic |
| `TAVILY_API_KEY` | Khóa tìm kiếm web Tavily (tùy chọn) |
| `HOST` / `PORT` | Địa chỉ và cổng lắng nghe (mặc định `127.0.0.1:8765`) |

## Cấu trúc dự án

```
wiki-llm/
├── wiki/                    # Backend Python (FastAPI)
│   ├── api/                 # Route handler REST + SSE
│   ├── domain/              # Model Pydantic và cấu hình
│   ├── infra/               # File repository, project store, adapter ChromaDB
│   ├── llm/                 # Registry và cài đặt nhà cung cấp
│   ├── services/            # Pipeline ingest, tìm kiếm, embedding, đồ thị, lint
│   └── static/              # Assets web đã build
├── web/                     # Web UI React + TypeScript (Vite)
├── wiki-desktop/            # Ứng dụng Electron
├── wiki-vscode/             # Extension VS Code
├── tests/                   # Kiểm thử unit & tích hợp
├── docs/                    # Tài liệu kiến trúc, thiết kế, sử dụng + i18n
├── design/                  # Sơ đồ PlantUML
├── LICENSE                  # Giấy phép MIT
└── CONTRIBUTING.md          # Hướng dẫn đóng góp
```

## Tổng quan API

Mọi endpoint nằm dưới `/api` (tài liệu tương tác tại `/docs`).

| Nhóm | Endpoint |
|---|---|
| Dự án | `GET/POST /api/projects` |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Tìm kiếm | `GET /api/search/{project_id}?q=...` |
| Chat | `POST /api/chat` (SSE streaming + trích dẫn) |
| Trang | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Đồ thị | `GET /api/graph/{project_id}?communities=true` |
| Lint | Lint cấu trúc + ngữ nghĩa |

Xem ví dụ request trong [docs/USAGE.md](../../docs/USAGE.md).

## Tài liệu

- [Hướng dẫn sử dụng](../../docs/USAGE.md)
- [Kiến trúc](../../docs/ARCHITECTURE.md)
- [Tổng quan thiết kế](../../docs/DESIGN.md)

## Đóng góp

Rất hoan nghênh đóng góp! Vui lòng đọc [CONTRIBUTING.md](../../CONTRIBUTING.md) để biết quy trình, quy ước và cách chạy kiểm tra trước khi mở pull request.

## Giấy phép

Phát hành theo [Giấy phép MIT](../../LICENSE). Miễn phí cho cả mục đích cá nhân và thương mại.
