"""
API: Projects — CRUD cho WikiProject.
"""
from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..domain.models import WikiProject
from ..infra.project_store import ProjectStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/projects", tags=["projects"])


class CreateProjectRequest(BaseModel):
    name: str
    path: str
    description: str = ""
    create_if_missing: bool = False  # auto-create the directory if it does not exist


@router.get("", response_model=list[WikiProject])
async def list_projects():
    """List all projects."""
    registry = await ProjectStore.load_registry()
    return registry


@router.post("", response_model=WikiProject, status_code=201)
async def create_project(req: CreateProjectRequest):
    """Create a new project, automatically scaffolding the required directory structure."""
    import json
    from pathlib import Path
    from ..domain.config import ProjectConfig
    from ..infra.project_store import _global_config_path

    p = Path(req.path)
    if req.create_if_missing and not p.exists():
        p.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        raise HTTPException(status_code=400, detail=f"Path does not exist: {req.path}")

    # Create the standard directory structure
    (p / "wiki").mkdir(exist_ok=True)
    (p / "raw").mkdir(exist_ok=True)
    llm_wiki_dir = p / ".llm-wiki"
    llm_wiki_dir.mkdir(exist_ok=True)

    # Create a default config.json if none exists
    config_path = llm_wiki_dir / "config.json"
    if not config_path.exists():
        # Use the global config as a template if available, otherwise use default
        if _global_config_path and _global_config_path.exists():
            template = json.loads(_global_config_path.read_text(encoding="utf-8"))
            template.pop("_comment", None)
        else:
            template = ProjectConfig().model_dump(exclude_none=True)
        config_path.write_text(
            json.dumps(template, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    project = WikiProject(
        id=str(uuid.uuid4()),
        name=req.name,
        path=req.path,
        description=req.description,
    )
    await ProjectStore.add_project(project)
    return project


@router.get("/{project_id}", response_model=WikiProject)
async def get_project(project_id: str):
    """Get a project's info."""
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return project


@router.get("/{project_id}/config", status_code=200)
async def get_project_config(project_id: str):
    """Get the project's current config (llm, search, converter, embedding)."""
    from pathlib import Path
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    config = await ProjectStore.load_project_config(Path(project.path))
    return config.model_dump(exclude_none=True)


class UpdateProjectConfigRequest(BaseModel):
    llm: dict = {}
    search_api: dict = {}
    converter: dict = {}
    embedding: dict = {}


@router.put("/{project_id}/config", status_code=200)
async def update_project_config(project_id: str, req: UpdateProjectConfigRequest):
    """Update the project's LLM/search config (web save button)."""
    import traceback
    from pathlib import Path
    from ..domain.config import ProjectConfig, LlmConfig, SearchApiConfig, ExternalConverterConfig, EmbeddingConfig

    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    try:
        existing = await ProjectStore.load_project_config(Path(project.path))

        # Merge LLM fields
        if req.llm:
            llm_data = existing.llm.model_dump()
            llm_data.update({k: v for k, v in req.llm.items() if v is not None})
            existing.llm = LlmConfig(**llm_data)

        # Merge search_api fields
        if req.search_api:
            sa_data = existing.search_api.model_dump()
            sa_data.update({k: v for k, v in req.search_api.items() if v is not None})
            existing.search_api = SearchApiConfig(**sa_data)

        # Merge converter fields
        if req.converter:
            cv_data = existing.converter.model_dump()
            cv_data.update({k: v for k, v in req.converter.items() if v is not None})
            existing.converter = ExternalConverterConfig(**cv_data)

        # Merge embedding fields
        if req.embedding:
            emb_data = existing.embedding.model_dump()
            emb_data.update({k: v for k, v in req.embedding.items() if v is not None})
            existing.embedding = EmbeddingConfig(**emb_data)

        await ProjectStore.save_project_config(Path(project.path), existing)

        # If the provider is copilot and api_key was just updated → propagate the token to all caches
        # Makes the token take effect immediately without restarting the server
        if existing.llm.provider == "copilot" and existing.llm.api_key.startswith("gh"):
            try:
                from ..llm.providers.copilot_provider import save_github_token_and_invalidate_cache
                account = existing.llm.account.strip() or None
                save_github_token_and_invalidate_cache(existing.llm.api_key, account=account)
                logger.info("update_project_config: propagated new Copilot token (account=%s)", account)
            except Exception as _e:
                logger.warning("update_project_config: failed to propagate Copilot token: %s", _e)

        return {"ok": True}

    except Exception as exc:
        logger.error("update_project_config error:\n%s", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to save config: {exc}") from exc


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: str, delete_metadata: bool = False):
    """Remove a project from the registry. If delete_metadata=true, also delete the .llm-wiki/ folder in the vault."""
    import shutil
    from pathlib import Path

    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")

    if delete_metadata:
        llm_wiki_dir = Path(project.path) / ".llm-wiki"
        if llm_wiki_dir.exists() and llm_wiki_dir.is_dir():
            shutil.rmtree(llm_wiki_dir)
            logger.info("Deleted metadata folder: %s", llm_wiki_dir)

    await ProjectStore.remove_project(project_id)
