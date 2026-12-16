# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · Türkçe · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> LLM destekli kişisel bir wiki — belgelerinizi yükleyin, hibrit RAG ile arayın, bilginizle sohbet edin ve bağlantılı bir bilgi grafiğini keşfedin.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## Özellikler

- 📥 **Belge içe aktarma** — PDF, DOCX, PPTX, XLSX, HTML ve görselleri Markdown wiki sayfalarına dönüştürür (`docling` / `markitdown`)
- 🔍 **Hibrit arama** — ChromaDB üzerinde BM25 + vektör gömmeleri RRF ile birleştirir
- 🤖 **Alıntılı sohbet** — wiki sayfalarına dayalı SSE akışlı yanıtlar, tıklanabilir `[[WikiLinks]]`
- 🕸️ **Bilgi grafiği** — varlık bağlama ve topluluk tespiti (NetworkX + Louvain)
- 🧠 **Gömmeler** — HTTP uç noktası (LM Studio / Ollama / OpenAI) veya yerel `sentence-transformers`
- 🔌 **Birden çok LLM sağlayıcısı** — GitHub Copilot, OpenAI, Anthropic, Ollama ve özel OpenAI uyumlu uç noktalar
- 🌐 **İsteğe bağlı web araması** — Tavily veya SerpAPI bağlam içine eklenir
- 🧹 **Wiki lint** — yapısal kontroller (yalnız sayfalar, bozuk bağlantılar) ve LLM tabanlı anlamsal lint
- 🖥️ **Çoklu arayüz** — Web UI (React), Electron masaüstü (macOS / Linux / Windows) ve VS Code uzantısı
- 📝 **Markdown öncelikli** — CodeMirror düzenleyici, YAML frontmatter, `[[WikiLink]]` sözdizimi

## Neden LLM Wiki

| | LLM Wiki |
|---|---|
| Erişim | Kendi sunucunuzda, açık kaynak (MIT) |
| Veri | Notlar, vektörler ve grafik cihazınızda kalır |
| Arama | BM25 + vektör hibrit (RRF) + bilgi grafiği |
| Modeller | Kendi sağlayıcınızı getirin (Copilot, OpenAI, Anthropic, Ollama, özel) |
| Arayüzler | Web, masaüstü ve VS Code tek API üzerinde |

## Teknoloji Yığını

| Katman | Yığın |
|---|---|
| **Backend** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **LLM katmanı** | Eklenti tabanlı sağlayıcı kaydı |
| **Gömmeler** | HTTP uç noktası veya yerel `sentence-transformers` |
| **Belge ayrıştırma** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **Masaüstü** | Electron 31 + electron-builder |
| **IDE** | VS Code uzantısı (`wiki-vscode`) |
| **Testler** | pytest, ruff, mypy |

## Mimari

```mermaid
flowchart LR
    UI[Web UI / Masaüstü / VS Code] -->|REST + SSE /api| API[FastAPI Backend]
    API --> REG[LLM sağlayıcı kaydı]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / Özel)]
    API --> IDX[(ChromaDB vektör deposu)]
    API --> GRAPH[(Bilgi grafiği)]
    API --> FS[(Wiki Markdown / ham dosyalar)]
    API --> EMB[Gömme işlem hattı]
    API --> SEARCH[Hibrit arama: BM25 + vektör RRF]
```

## Hızlı Başlangıç

### 1. Depoyu klonlayın

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. Backend (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # veya ".[markitdown]"
pip install -e ".[local-embed]" # yerel gömmeler

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# veya: ./start.sh
```

- API belgeleri: <http://127.0.0.1:8765/docs>
- Sağlık kontrolü: <http://127.0.0.1:8765/health>

### 3. Web UI (React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # çıktı: wiki/static/
```

### 4. Masaüstü uygulaması (Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. VS Code uzantısı

```bash
cd wiki-vscode
npm install
# Extension Development Host için F5, ya da VSIX paketleyin:
npx vsce package
```

## Yapılandırma

### Sırlar — `.env`

Depo kökünde bir `.env` dosyası oluşturun (asla commit etmeyin):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# İsteğe bağlı sağlayıcılar
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# İsteğe bağlı web araması
TAVILY_API_KEY=

# Sunucu
HOST=127.0.0.1
PORT=8765
```

### Proje yapılandırması — `.llm-wiki/config.json`

Her wiki projesinin `.llm-wiki/` klasörüne bir `config.json` koyun:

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

Desteklenen `llm.provider`: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### Ortam Değişkenleri

| Değişken | Açıklama |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Copilot sağlayıcısı için GitHub OAuth token |
| `OPENAI_API_KEY` | OpenAI API anahtarı |
| `ANTHROPIC_API_KEY` | Anthropic API anahtarı |
| `TAVILY_API_KEY` | Tavily web arama anahtarı (isteğe bağlı) |
| `HOST` / `PORT` | Dinleme adresi ve portu (varsayılan `127.0.0.1:8765`) |

## Proje Yapısı

```
wiki-llm/
├── wiki/                    # Python backend (FastAPI)
│   ├── api/                 # REST + SSE işleyicileri
│   ├── domain/              # Pydantic modelleri ve config
│   ├── infra/               # Dosya deposu, project store, ChromaDB bağdaştırıcısı
│   ├── llm/                 # Sağlayıcı kaydı ve uygulamaları
│   ├── services/            # Ingest, arama, gömme, grafik, lint hatları
│   └── static/              # Derlenmiş web varlıkları
├── web/                     # React + TypeScript Web UI (Vite)
├── wiki-desktop/            # Electron masaüstü uygulaması
├── wiki-vscode/             # VS Code uzantısı
├── tests/                   # Birim ve entegrasyon testleri
├── docs/                    # Mimari, tasarım, kullanım belgeleri + i18n
├── design/                  # PlantUML diyagramları
├── LICENSE                  # MIT Lisansı
└── CONTRIBUTING.md          # Katkı rehberi
```

## API Genel Bakış

Tüm uç noktalar `/api` altında (etkileşimli belgeler `/docs`).

| Grup | Uç noktalar |
|---|---|
| Projeler | `GET/POST /api/projects` |
| Ingest | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| Arama | `GET /api/search/{project_id}?q=...` |
| Sohbet | `POST /api/chat` (SSE akış + alıntılar) |
| Sayfalar | `GET/PUT /api/wiki/{project_id}/pages/...` |
| Grafik | `GET /api/graph/{project_id}?communities=true` |
| Lint | Yapısal + anlamsal lint |

İstek örnekleri: [docs/USAGE.md](../../docs/USAGE.md).

## Belgeler

- [Kullanım kılavuzu](../../docs/USAGE.md)
- [Mimari](../../docs/ARCHITECTURE.md)
- [Tasarım genel bakış](../../docs/DESIGN.md)

## Katkıda Bulunma

Katkılarınızı bekliyoruz! İş akışı, kod kuralları ve PR öncesi kontroller için [CONTRIBUTING.md](../../CONTRIBUTING.md) dosyasını okuyun.

## Lisans

[MIT Lisansı](../../LICENSE) altında yayınlanmıştır. Kişisel ve ticari kullanım için ücretsizdir.
