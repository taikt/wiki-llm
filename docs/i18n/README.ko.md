# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · 한국어 · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> LLM 기반 개인 위키 — 문서를 업로드하고 하이브리드 RAG로 검색하며, 지식과 대화하고 연결된 지식 그래프를 탐색하세요.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## 기능

- 📥 **문서 수집** — PDF, DOCX, PPTX, XLSX, HTML, 이미지를 Markdown 위키 페이지로 변환 (`docling` / `markitdown`)
- 🔍 **하이브리드 검색** — ChromaDB에서 BM25 + 벡터 임베딩을 RRF로 결합
- 🤖 **인용 포함 채팅** — 위키 페이지 기반 SSE 스트리밍 응답, 클릭 가능한 `[[WikiLinks]]`
- 🕸️ **지식 그래프** — 엔터티 연결과 커뮤니티 탐지 (NetworkX + Louvain)
- 🧠 **임베딩** — HTTP 엔드포인트(LM Studio / Ollama / OpenAI) 또는 로컬 `sentence-transformers`
- 🔌 **다양한 LLM 제공자** — GitHub Copilot, OpenAI, Anthropic, Ollama, 사용자 지정 OpenAI 호환 엔드포인트
- 🌐 **선택적 웹 검색** — Tavily 또는 SerpAPI 결과를 컨텍스트에 통합
- 🧹 **위키 린트** — 구조 검사(고립 페이지, 끊긴 링크)와 LLM 기반 의미 린트
- 🖥️ **다양한 인터페이스** — Web UI(React), Electron 데스크톱(macOS / Linux / Windows), VS Code 확장
- 📝 **Markdown 우선** — CodeMirror 편집기, YAML frontmatter, `[[WikiLink]]` 문법

## 왜 LLM Wiki 인가요

| | LLM Wiki |
|---|---|
| 접근성 | 셀프 호스팅, 오픈소스(MIT) |
| 데이터 | 노트, 벡터, 그래프가 내 장비에 저장 |
| 검색 | BM25 + 벡터 하이브리드(RRF) + 지식 그래프 |
| 모델 | 자체 제공자 사용(Copilot, OpenAI, Anthropic, Ollama, 사용자 지정) |
| 인터페이스 | Web·데스크톱·VS Code가 하나의 API 공유 |

## 기술 스택

| 계층 | 기술 |
|---|---|
| **백엔드** | FastAPI, Pydantic v2, ChromaDB, NetworkX, python-louvain, markdown-it-py, httpx, openai |
| **LLM 계층** | 플러그인 가능한 제공자 레지스트리 |
| **임베딩** | HTTP 엔드포인트 또는 로컬 `sentence-transformers` |
| **문서 파싱** | `docling` / `markitdown`, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **Web UI** | React 18, TypeScript, Vite 5, Tailwind CSS 3, CodeMirror, d3, Zustand |
| **데스크톱** | Electron 31 + electron-builder |
| **IDE** | VS Code 확장(`wiki-vscode`) |
| **테스트** | pytest, ruff, mypy |

## 아키텍처

```mermaid
flowchart LR
    UI[Web UI / 데스크톱 / VS Code] -->|REST + SSE /api| API[FastAPI 백엔드]
    API --> REG[LLM 제공자 레지스트리]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / 사용자 지정)]
    API --> IDX[(ChromaDB 벡터 저장소)]
    API --> GRAPH[(지식 그래프)]
    API --> FS[(Wiki Markdown / 원본 파일)]
    API --> EMB[임베딩 파이프라인]
    API --> SEARCH[하이브리드 검색: BM25 + 벡터 RRF]
```

## 빠른 시작

### 1. 저장소 클론

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. 백엔드(Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

pip install -e ".[docling]"     # 또는 ".[markitdown]"
pip install -e ".[local-embed]" # 로컬 sentence-transformers

cp config.json.example config.json

uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# 또는: ./start.sh
```

- API 문서: <http://127.0.0.1:8765/docs>
- 헬스 체크: <http://127.0.0.1:8765/health>

### 3. Web UI(React)

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # wiki/static/에 출력
```

### 4. 데스크톱 앱(Electron)

```bash
cd wiki-desktop
npm install
npm run dev
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. VS Code 확장

```bash
cd wiki-vscode
npm install
# F5로 Extension Development Host 실행, 또는 VSIX 패키징:
npx vsce package
```

## 설정

### 시크릿 — `.env`

저장소 루트에 `.env` 파일을 만드세요(커밋 금지):

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# 선택적 제공자
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# 선택적 웹 검색
TAVILY_API_KEY=

# 서버
HOST=127.0.0.1
PORT=8765
```

### 프로젝트 설정 — `.llm-wiki/config.json`

각 위키 프로젝트의 `.llm-wiki/`에 `config.json`을 둡니다:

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

지원 `llm.provider`: `copilot`, `openai`, `anthropic`, `ollama`, `custom`.

### 환경 변수

| 변수 | 설명 |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Copilot 제공자용 GitHub OAuth token |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `TAVILY_API_KEY` | Tavily 웹 검색 key(선택) |
| `HOST` / `PORT` | 바인드 주소와 포트(기본 `127.0.0.1:8765`) |

## 프로젝트 구조

```
wiki-llm/
├── wiki/                    # Python 백엔드(FastAPI)
│   ├── api/                 # REST + SSE 핸들러
│   ├── domain/              # Pydantic 모델과 설정
│   ├── infra/               # 파일·프로젝트·ChromaDB 어댑터
│   ├── llm/                 # 제공자 레지스트리와 구현
│   ├── services/            # 수집·검색·임베딩·그래프·린트 파이프라인
│   └── static/              # 빌드된 웹 에셋
├── web/                     # React + TypeScript Web UI(Vite)
├── wiki-desktop/            # Electron 데스크톱 앱
├── wiki-vscode/             # VS Code 확장
├── tests/                   # 단위·통합 테스트
├── docs/                    # 아키텍처·설계·사용 문서 + i18n
├── design/                  # PlantUML 다이어그램
├── LICENSE                  # MIT 라이선스
└── CONTRIBUTING.md          # 기여 가이드
```

## API 개요

모든 엔드포인트는 `/api` 하위(대화형 문서 `/docs`).

| 그룹 | 엔드포인트 |
|---|---|
| 프로젝트 | `GET/POST /api/projects` |
| 수집 | `POST /api/ingest`, `GET /api/ingest/status/{project_id}` |
| 검색 | `GET /api/search/{project_id}?q=...` |
| 채팅 | `POST /api/chat`(SSE 스트리밍 + 인용) |
| 페이지 | `GET/PUT /api/wiki/{project_id}/pages/...` |
| 그래프 | `GET /api/graph/{project_id}?communities=true` |
| 린트 | 구조·의미 lint |

요청 예시는 [docs/USAGE.md](../../docs/USAGE.md)를 참고하세요.

## 문서

- [사용 가이드](../../docs/USAGE.md)
- [아키텍처](../../docs/ARCHITECTURE.md)
- [설계 개요](../../docs/DESIGN.md)

## 기여하기

기여를 환영합니다! 워크플로, 규칙, PR 전 검사 방법은 [CONTRIBUTING.md](../../CONTRIBUTING.md)를 참고하세요.

## 라이선스

[MIT 라이선스](../../LICENSE)로 배포됩니다. 개인 및 상업적 사용 모두 무료입니다.
