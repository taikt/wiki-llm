# LLM Wiki

![LLM Wiki](../assets/social-preview.png)

[English](../../README.md) · 简体中文 · [日本語](README.ja.md) · [한국어](README.ko.md) · [Français](README.fr.md) · [Português (BR)](README.pt-BR.md) · [Türkçe](README.tr.md) · [Bahasa Indonesia](README.id.md) · [Español](README.es.md) · [Tiếng Việt](README.vi.md)

> LLM 驱动的个人知识库 —— 导入文档、用混合 RAG 检索、与你的知识对话，并探索互联的知识图谱。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-5-646cff.svg)](https://vite.dev/)
[![Electron](https://img.shields.io/badge/Electron-31-47848f.svg)](https://www.electronjs.org/)

## 功能特性

- 📥 **文档导入** —— 将 PDF、DOCX、PPTX、XLSX、HTML 及图片转为 Markdown wiki 页面（`docling` / `markitdown`）
- 🔍 **混合检索** —— BM25 + 向量嵌入，在 ChromaDB 上以 RRF（倒数排名融合）合并
- 🤖 **带引用的对话** —— 基于 wiki 页面、SSE 流式回答，含可点击的 `[[WikiLinks]]`
- 🕸️ **知识图谱** —— 实体链接与社区发现（NetworkX + Louvain）
- 🧠 **嵌入** —— HTTP 端点（LM Studio / Ollama / OpenAI）或本地 `sentence-transformers`
- 🔌 **多 LLM 提供商** —— GitHub Copilot、OpenAI、Anthropic、Ollama 及自定义 OpenAI 兼容端点
- 🌐 **可选联网搜索** —— Tavily 或 SerpAPI 结果并入上下文
- 🧹 **Wiki 检查** —— 结构检查（孤立页、断链）与基于 LLM 的语义检查
- 🖥️ **多端界面** —— Web UI（React）、Electron 桌面应用（macOS / Linux / Windows）与 VS Code 扩展
- 📝 **Markdown 优先** —— CodeMirror 编辑器、YAML frontmatter、`[[WikiLink]]` 语法

## 为什么选择 LLM Wiki

| | LLM Wiki |
|---|---|
| 获取方式 | 自托管、开源（MIT） |
| 数据 | 笔记、向量与图谱保存在你的机器上 |
| 检索 | BM25 + 向量混合检索（RRF）+ 知识图谱 |
| 模型 | 自带提供商（Copilot、OpenAI、Anthropic、Ollama、自定义） |
| 界面 | Web、桌面与 VS Code，共用同一后端 API |

## 技术栈

| 层 | 技术 |
|---|---|
| **后端** | FastAPI、Pydantic v2、ChromaDB、NetworkX、python-louvain、markdown-it-py、httpx、openai |
| **LLM 层** | 可插拔提供商注册表（Copilot、OpenAI、Anthropic、Ollama、自定义） |
| **嵌入** | HTTP 端点或本地 `sentence-transformers` |
| **文档解析** | `docling` / `markitdown`、`pypdf`、`python-docx`、`python-pptx`、`openpyxl` |
| **Web UI** | React 18、TypeScript、Vite 5、Tailwind CSS 3、CodeMirror、d3、Zustand |
| **桌面** | Electron 31 + electron-builder（macOS、Linux、Windows） |
| **IDE** | VS Code 扩展（`wiki-vscode`） |
| **测试** | pytest、ruff、mypy |

## 架构

```mermaid
flowchart LR
    UI[Web UI / 桌面 / VS Code] -->|REST + SSE /api| API[FastAPI 后端]
    API --> REG[LLM 提供商注册表]
    REG --> LLM[(Copilot / OpenAI / Anthropic / Ollama / 自定义)]
    API --> IDX[(ChromaDB 向量库)]
    API --> GRAPH[(知识图谱)]
    API --> FS[(Wiki Markdown / 原始文件)]
    API --> EMB[嵌入流水线]
    API --> SEARCH[混合检索：BM25 + 向量 RRF]
```

## 快速开始

### 1. 克隆仓库

```bash
git clone git@github.com:taikt/wiki-llm.git
cd wiki-llm
```

### 2. 后端（Python）

```bash
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -e .

# 可选扩展
pip install -e ".[docling]"     # 或 ".[markitdown]"
pip install -e ".[local-embed]" # 本地 sentence-transformers 嵌入

cp config.json.example config.json

# 启动 API 服务
uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
# 或: ./start.sh
```

- API 文档（Swagger UI）：<http://127.0.0.1:8765/docs>
- 健康检查：<http://127.0.0.1:8765/health>

### 3. Web UI（React）

```bash
cd web
npm install
npm run dev        # => http://localhost:5175
npm run build      # 输出到 wiki/static/
```

### 4. 桌面应用（Electron）

```bash
cd wiki-desktop
npm install
npm run dev          # 开发模式
npm run build:mac    # → dist/*.dmg
npm run build:linux  # → dist/*.AppImage + *.deb
npm run build:win    # → dist/*.exe (NSIS)
```

### 5. VS Code 扩展

```bash
cd wiki-vscode
npm install
# 按 F5 启动扩展开发宿主，或打包 VSIX：
npx vsce package
```

## 配置

### 密钥 —— `.env`

在仓库根目录创建 `.env`（切勿提交）：

```env
# GitHub Copilot
COPILOT_GITHUB_TOKEN=ghu_xxxx

# 可选提供商
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# 可选联网搜索
TAVILY_API_KEY=

# 服务器
HOST=127.0.0.1
PORT=8765
```

### 项目配置 —— `.llm-wiki/config.json`

在每个 wiki 项目的 `.llm-wiki/` 目录放置 `config.json`：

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

支持的 `llm.provider`：`copilot`、`openai`、`anthropic`、`ollama`、`custom`。

### 环境变量

| 变量 | 说明 |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Copilot 提供商的 GitHub OAuth token |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `TAVILY_API_KEY` | Tavily 联网搜索 key（可选） |
| `HOST` / `PORT` | 服务监听地址与端口（默认 `127.0.0.1:8765`） |

## 项目结构

```
wiki-llm/
├── wiki/                    # Python 后端（FastAPI）
│   ├── api/                 # REST + SSE 路由
│   ├── domain/              # Pydantic 模型与配置
│   ├── infra/               # 文件仓储、项目存储、ChromaDB 适配
│   ├── llm/                 # 提供商注册表与实现
│   ├── services/            # 导入、检索、嵌入、图谱、检查流水线
│   └── static/              # 构建后的 Web 资源
├── web/                     # React + TypeScript Web UI（Vite）
├── wiki-desktop/            # Electron 桌面应用
├── wiki-vscode/             # VS Code 扩展
├── tests/                   # 单元与集成测试
├── docs/                    # 架构、设计、使用文档 + 多语言 README
├── design/                  # PlantUML 时序与组件图
├── LICENSE                  # MIT 许可证
└── CONTRIBUTING.md          # 贡献指南
```

## API 概览

所有端点均位于 `/api` 下（交互式文档在 `/docs`）。

| 分组 | 端点 |
|---|---|
| 项目 | `GET/POST /api/projects`、项目配置 |
| 导入 | `POST /api/ingest`、`GET /api/ingest/status/{project_id}` |
| 检索 | `GET /api/search/{project_id}?q=...`（混合 BM25 + 向量） |
| 对话 | `POST /api/chat`（SSE 流式、带引用） |
| 页面 | `GET/PUT /api/wiki/{project_id}/pages/...` |
| 图谱 | `GET /api/graph/{project_id}?communities=true` |
| 检查 | 结构 + 语义 lint 端点 |

请求示例见 [docs/USAGE.md](../../docs/USAGE.md)。

## 文档

- [使用指南](../../docs/USAGE.md)
- [架构](../../docs/ARCHITECTURE.md)
- [设计概览](../../docs/DESIGN.md)

## 参与贡献

欢迎贡献！请阅读 [CONTRIBUTING.md](../../CONTRIBUTING.md) 了解工作流程、编码规范，以及提交 PR 前如何运行检查。

## 许可证

基于 [MIT 许可证](../../LICENSE) 发布。可免费用于个人与商业用途。
