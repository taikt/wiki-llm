# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · 日本語 · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> LLM 搭載のパーソナル wiki — ドキュメントを取り込み、ハイブリッド RAG で検索し、知識と対話し、つながった知識グラフを探索できます。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## 機能

- 📥 **ドキュメント取り込み** — PDF、DOCX、PPTX、XLSX、HTML、画像を Markdown wiki ページに変換（`docling` / `markitdown`）
- 🔍 **ハイブリッド検索** — BM25 + ベクトル埋め込みを ChromaDB 上で RRF により統合
- 🤖 **引用付きチャット** — wiki ページに基づく SSE ストリーミング回答、`[[WikiLinks]]` はクリック可能
- 🕸️ **知識グラフ** — エンティティリンクとコミュニティ検出（NetworkX + Louvain）
- 🧠 **埋め込み** — HTTP エンドポイント（LM Studio / Ollama / OpenAI）またはローカル `sentence-transformers`
- 🔌 **複数 LLM プロバイダー** — GitHub Copilot、OpenAI、Anthropic、Ollama、カスタム OpenAI 互換エンドポイント
- 🌐 **任意のウェブ検索** — Tavily または SerpAPI をコンテキストに統合
- 🧹 **Wiki リント** — 構造チェック（孤立・リンク切れ）と LLM ベースの意味リント
- 🖥️ **複数インターフェース** — Web UI（React）、Electron デスクトップ（macOS / Linux / Windows）、VS Code 拡張
- 📝 **Markdown ファースト** — CodeMirror エディタ、YAML frontmatter、`[[WikiLink]]` 記法

## なぜ LLM Wiki なのか

| | LLM Wiki |
|---|---|
| 入手方法 | セルフホスト・オープンソース（MIT） |
| データ | ノート・ベクトル・グラフは自分のマシンに保存 |
| 検索 | BM25 + ベクトルのハイブリッド（RRF）+ 知識グラフ |
| モデル | プロバイダー持ち込み（Copilot、OpenAI、Anthropic、Ollama、カスタム） |
| インターフェース | Web・デスクトップ・VS Code が同一 API を共有 |

## 技術スタック

| レイヤー | 技術 |
|---|---|
| **バックエンド** | FastAPI、Pydantic v2、ChromaDB、NetworkX、python-louvain、markdown-it-py、httpx、openai |
| **LLM 層** | プラグイン可能なプロバイダーレジストリ |
| **埋め込み** | HTTP エンドポイントまたはローカル `sentence-transformers` |
| **ドキュメント解析** | `docling` / `markitdown`、`pypdf`、`python-docx`、`python-pptx`、`openpyxl` |
| **Web UI** | React 18、TypeScript、Vite 5、Tailwind CSS 3、CodeMirror、d3、Zustand |
| **デスクトップ** | Electron 31 + electron-builder |
| **IDE** | VS Code 拡張（`wiki-vscode`） |
| **テスト** | pytest、ruff、mypy |

## アーキテクチャ

```mermaid
flowchart LR
    UI[Web UI / デスクトップ / VS Code] -->|REST + SSE /api| API[FastAPI バックエンド]
    API --> REG[LLM プロバイダーレジストリ]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / カスタム)]
    API --> IDX[(ChromaDB ベクトルストア)]
    API --> GRAPH[(知識グラフ)]
    API --> FS[(Wiki Markdown / 生ファイル)]
    API --> EMB[埋め込みパイプライン]
    API --> SEARCH[ハイブリッド検索: BM25 + ベクトル RRF]
```

## クイックスタート

### 1. リポジトリをクローン

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. バックエンド（Python）

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # または ".[markitdown]"
pip install -e ".[local-embed]" # ローカル埋め込み

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# または: ./start.sh
```

- API ドキュメント: <http://127.0.0.1:8765/docs>
- ヘルスチェック: <http://127.0.0.1:8765/health>

### 3. Web UI（React）

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # wiki/static/ に出力
```

### 4. デスクトップアプリ（Electron）

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. VS Code 拡張

```bash
cd wiki-vscode
npm install
# F5 で Extension Development Host を起動、または VSIX をパッケージ:
npx vsce package
```

## 設定

### シークレット — `.env`

リポジトリルートに `.env` を作成（コミットしないでください）:

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# 任意のプロバイダー
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# 任意のウェブ検索
TAVILY_API_KEY=

# サーバー
HOST=127.0.0.1
PORT=8765
```

### プロジェクト設定 — `.llm-wiki/config.json`

各 wiki プロジェクトの `.llm-wiki/` に `config.json` を置きます:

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

`llm.provider`: `copilot`、`openai`、`anthropic`、`ollama`、`custom` に対応。

### 環境変数

| 変数 | 説明 |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Copilot プロバイダー用 GitHub OAuth token |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `TAVILY_API_KEY` | Tavily ウェブ検索 key（任意） |
| `HOST` / `PORT` | バインド先とポート（既定 `127.0.0.1:8765`） |

## プロジェクト構成

```
wiki-llm/
├── wiki/                    # Python バックエンド（FastAPI）
│   ├── api/                 # REST + SSE ハンドラ
│   ├── domain/              # Pydantic モデルと設定
│   ├── infra/               # ファイル・プロジェクト・ChromaDB アダプタ
│   ├── llm/                 # プロバイダーレジストリと実装
│   ├── services/            # 取り込み・検索・埋め込み・グラフ・リント
│   └── static/              # ビルド済み Web アセット
├── web/                     # React + TypeScript Web UI（Vite）
├── wiki-desktop/            # Electron デスクトップアプリ
├── wiki-vscode/             # VS Code 拡張
├── tests/                   # ユニット・統合テスト
├── docs/                    # アーキテクチャ・設計・使用ドキュメント + i18n
├── design/                  # PlantUML 図
├── LICENSE                  # MIT ライセンス
└── CONTRIBUTING.md          # コントリビューションガイド
```

## API 概要

すべてのエンドポイントは `/api` 配下（対話的ドキュメントは `/docs`）。

| グループ | エンドポイント |
|---|---|
| プロジェクト | `GET/POST /api/projects` |
| 取り込み | `POST /api/ingest`、`GET /api/ingest/status/{project_id}` |
| 検索 | `GET /api/search/{project_id}?q=...` |
| チャット | `POST /api/chat`（SSE ストリーミング + 引用） |
| ページ | `GET/PUT /api/wiki/{project_id}/pages/...` |
| グラフ | `GET /api/graph/{project_id}?communities=true` |
| リント | 構造・意味 lint |

リクエスト例は [docs/USAGE.md](../../docs/USAGE.md) を参照。

## ドキュメント

- [使用ガイド](../../docs/USAGE.md)
- [アーキテクチャ](../../docs/ARCHITECTURE.md)
- [設計概要](../../docs/DESIGN.md)

## コントリビューション

コントリビューションを歓迎します！ワークフロー、規約、PR 前のチェック方法は [CONTRIBUTING.md](../../CONTRIBUTING.md) をご覧ください。

## ライセンス

[MIT ライセンス](../../LICENSE) の下で公開。個人利用・商用利用ともに無料です。
