# Contributing to LLM Wiki

Thanks for your interest in contributing! This guide covers how to set up the project, the conventions we follow, and how to submit a great pull request.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Development Workflow](#development-workflow)
- [Coding Conventions](#coding-conventions)
- [Commit Messages](#commit-messages)
- [Pull Request Process](#pull-request-process)
- [Reporting Bugs](#reporting-bugs)
- [Requesting Features](#requesting-features)

## Code of Conduct

Be respectful and constructive. Harassment, discriminatory language, or hostile behavior will not be tolerated. By participating, you agree to keep every discussion civil and focused on the project.

## Getting Started

1. **Fork** the repository and clone your fork:

   ```bash
   git clone git@github.com:<your-username>/wiki-llm.git
   cd wiki-llm
   ```

2. **Create a branch** for your change:

   ```bash
   git checkout -b feat/short-description
   ```

3. **Set up the backend**:

   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows: .\venv\Scripts\activate
   pip install -e ".[dev]"

   # Configure secrets locally (never commit this file)
   cp config.json.example config.json
   # create .env with your COPILOT_GITHUB_TOKEN / OPENAI_API_KEY, etc.

   # Start the API server
   uvicorn wiki.main:app --reload --host 127.0.0.1 --port 8765
   ```

4. **Set up the web UI / desktop / VS Code extension** as needed:

   ```bash
   cd web && npm install && npm run dev
   cd wiki-desktop && npm install && npm run dev
   cd wiki-vscode && npm install
   ```

5. **Verify your change** before opening a pull request (see [Development Workflow](#development-workflow)).

## Project Structure

| Directory | Purpose |
|---|---|
| `wiki/api` | FastAPI route handlers (projects, ingest, search, chat, graph, lint) |
| `wiki/domain` | Pydantic models and configuration |
| `wiki/infra` | File repository, project store, ChromaDB adapter |
| `wiki/llm` | LLM provider registry and provider implementations |
| `wiki/services` | Ingest, search, embedding, graph, and lint pipelines |
| `wiki/static` | Built web assets served by the API |
| `web` | React + TypeScript web UI (Vite) |
| `wiki-desktop` | Electron desktop app |
| `wiki-vscode` | VS Code extension |
| `tests` | Unit and integration tests |
| `docs` | Architecture, design, usage docs and localized READMEs |

## Development Workflow

- Keep changes small and focused; one logical change per pull request.
- Run the linters, type checker, and tests before pushing.
- Add or update tests for new logic when applicable.
- Update documentation (including the README if behavior or setup changes).

### Checks

**Backend**

```bash
ruff check .
mypy wiki
pytest
```

**Web**

```bash
cd web
npm run build      # runs tsc + vite build
```

**Desktop**

```bash
cd wiki-desktop
npm run compile
```

## Coding Conventions

### General

- Write clear, self-documenting code and keep functions small.
- Prefer descriptive names over comments; use comments only to explain *why*.
- Do not commit secrets, `.env` files, or generated artifacts (see `.gitignore`).

### Backend (Python)

- Follow PEP 8 and the existing layering (`api → services → domain / infra`).
- Use Pydantic models for request/response validation.
- Register new LLM providers in `wiki/llm/registry.py` and implement the `LLMProvider` interface.
- Keep async I/O async (files, HTTP, vector DB).

### Web / Desktop (TypeScript)

- Use function components and hooks.
- Keep API calls in the `api/` client layer.
- Follow the existing Tailwind CSS styling patterns.
- Ensure TypeScript passes (`npm run build` / `npm run compile`) with no errors.

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short summary>
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`.

Examples:

```
feat(search): fuse BM25 and vector results with RRF
fix(chat): handle empty wiki context gracefully
docs(readme): add multi-language links
```

## Pull Request Process

1. Make sure your branch is up to date with `main`.
2. Verify `ruff`, `mypy`, `pytest`, and the web/desktop builds pass.
3. Fill in the pull request template: what changed, why, and how it was tested.
4. Link related issues (e.g. `Closes #12`).
5. Be responsive to review feedback. Maintainers may request changes or ask questions.
6. A maintainer will merge once the PR is approved and CI is green.

## Reporting Bugs

Open an issue with:

- A clear, descriptive title
- Steps to reproduce
- Expected vs. actual behavior
- Environment (OS, browser, Python/Node versions, LLM provider)
- Logs, stack traces, or screenshots when possible

Please search existing issues first to avoid duplicates.

## Requesting Features

Open an issue describing:

- The problem you're trying to solve
- Your proposed solution
- Any alternatives you considered

For larger changes, discuss the approach in an issue before writing code so we can align early.

---

Thanks for helping make LLM Wiki better!
