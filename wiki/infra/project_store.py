"""
Infra: Project store — load/save ProjectConfig and the project registry.

Structure:
  {project_path}/.llm-wiki/config.json     — per-project LLM/embedding/search config
  ~/.llm-wiki/projects.json                — global registry of all projects
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import aiofiles
import aiofiles.os

from ..domain.config import LlmConfig, ProjectConfig
from ..domain.models import WikiProject

logger = logging.getLogger(__name__)

_GLOBAL_REGISTRY = Path.home() / ".llm-wiki" / "projects.json"
_LOCAL_CONFIG_DIR = ".llm-wiki"
_LOCAL_CONFIG_FILE = "config.json"

# Global fallback config path — set from main.py on startup
_global_config_path: Path | None = None


def set_global_config_path(path: Path) -> None:
    """Set the path to the global config file (wiki server directory/config.json)."""
    global _global_config_path
    _global_config_path = path
    logger.info("Global config path: %s", path)


def _config_from_env() -> ProjectConfig | None:
    """
    Read ProjectConfig from WIKI_LLM_* env vars passed by Electron.
    Returns None if WIKI_LLM_PROVIDER is not set.

    Note: api_key is not read here because each provider reads its own key
    (COPILOT_GITHUB_TOKEN, OPENAI_API_KEY...) from env.
    """
    provider = os.environ.get("WIKI_LLM_PROVIDER", "").strip()
    if not provider:
        return None

    llm = LlmConfig(
        provider=provider,  # type: ignore[arg-type]
        model=os.environ.get("WIKI_LLM_MODEL", "").strip() or "gpt-4o",
        base_url=os.environ.get("WIKI_LLM_BASE_URL", "").strip(),
        account=os.environ.get("WIKI_LLM_ACCOUNT", "").strip() or None,
        temperature=float(os.environ.get("WIKI_LLM_TEMPERATURE", "0.3")),
        max_tokens=int(os.environ.get("WIKI_LLM_MAX_TOKENS", "4096")),
    )
    logger.info("Config from env vars: provider=%s model=%s", llm.provider, llm.model)
    return ProjectConfig(llm=llm)


async def _load_config_from_file(path: Path) -> ProjectConfig | None:
    """Read ProjectConfig from a file, return None if missing or on error."""
    try:
        async with aiofiles.open(path, "r", encoding="utf-8") as f:
            data = json.loads(await f.read())
        # Skip the _comment key (it's only a note)
        data.pop("_comment", None)
        return ProjectConfig.model_validate(data)
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, Exception) as e:
        logger.warning("Could not read config %s: %s", path, e)
        return None


class ProjectStore:
    """
    Load/save ProjectConfig (per-project) and the WikiProject registry (global).

    Per-project config: {project_path}/.llm-wiki/config.json
    Global registry:    ~/.llm-wiki/projects.json
    """

    # ── Per-project config ─────────────────────────────────────────────────────

    @staticmethod
    async def load_project_config(project_path: Path) -> ProjectConfig:
        """
        Load ProjectConfig in priority order:
          1. {project_path}/.llm-wiki/config.json  (per-project)
          2. global config in the wiki server directory (if set)
          3. ProjectConfig() defaults
        """
        # 1. Per-project config
        project_cfg_path = project_path / _LOCAL_CONFIG_DIR / _LOCAL_CONFIG_FILE
        cfg = await _load_config_from_file(project_cfg_path)
        if cfg is not None:
            logger.debug("Config from project: %s", project_cfg_path)
            return cfg

        # 2. Global fallback
        if _global_config_path is not None:
            cfg = await _load_config_from_file(_global_config_path)
            if cfg is not None:
                logger.info(
                    "Project %s has no config, using global config: %s",
                    project_path.name, _global_config_path,
                )
                return cfg

        # 3. Env vars fallback (passed by Electron via WIKI_LLM_*)
        cfg = _config_from_env()
        if cfg is not None:
            return cfg

        # 4. Hardcode-free default
        logger.info("Project %s: no config found, using ProjectConfig()", project_path.name)
        return ProjectConfig()

    @staticmethod
    async def save_project_config(project_path: Path, config: ProjectConfig) -> None:
        """Save ProjectConfig to {project_path}/.llm-wiki/config.json."""
        config_dir = project_path / _LOCAL_CONFIG_DIR
        await aiofiles.os.makedirs(config_dir, exist_ok=True)
        config_path = config_dir / _LOCAL_CONFIG_FILE
        async with aiofiles.open(config_path, "w", encoding="utf-8") as f:
            await f.write(
                json.dumps(config.model_dump(exclude_none=True), indent=2, ensure_ascii=False)
            )
        logger.debug("Saved project config → %s", config_path)

    # ── Global project registry ────────────────────────────────────────────────

    @staticmethod
    async def load_registry() -> list[WikiProject]:
        """Load the list of projects from ~/.llm-wiki/projects.json."""
        try:
            async with aiofiles.open(_GLOBAL_REGISTRY, "r", encoding="utf-8") as f:
                data = json.loads(await f.read())
            return [WikiProject.model_validate(p) for p in data]
        except FileNotFoundError:
            return []
        except (json.JSONDecodeError, Exception) as e:
            logger.warning("Could not read project registry: %s", e)
            return []

    @staticmethod
    async def save_registry(projects: list[WikiProject]) -> None:
        """Save the list of projects to ~/.llm-wiki/projects.json."""
        await aiofiles.os.makedirs(_GLOBAL_REGISTRY.parent, exist_ok=True)
        async with aiofiles.open(_GLOBAL_REGISTRY, "w", encoding="utf-8") as f:
            await f.write(
                json.dumps(
                    [p.model_dump() for p in projects],
                    indent=2,
                    ensure_ascii=False,
                )
            )

    @staticmethod
    async def add_project(project: WikiProject) -> list[WikiProject]:
        """Add a project to the registry (idempotent by id)."""
        projects = await ProjectStore.load_registry()
        # Avoid duplicates
        projects = [p for p in projects if p.id != project.id]
        projects.append(project)
        await ProjectStore.save_registry(projects)
        return projects

    @staticmethod
    async def remove_project(project_id: str) -> list[WikiProject]:
        """Remove a project from the registry."""
        projects = await ProjectStore.load_registry()
        projects = [p for p in projects if p.id != project_id]
        await ProjectStore.save_registry(projects)
        return projects

    @staticmethod
    async def get_project(project_id: str) -> WikiProject | None:
        """Find a project by ID."""
        projects = await ProjectStore.load_registry()
        for p in projects:
            if p.id == project_id:
                return p
        return None
