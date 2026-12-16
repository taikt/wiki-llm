"""
API: Wiki pages — CRUD cho wiki .md files.
"""
from __future__ import annotations

from pathlib import Path as FilePath

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..infra.fs import FileRepository

# Extensions that can be read as UTF-8 text
_TEXT_EXTS: frozenset[str] = frozenset({
    'txt', 'log', 'csv', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'env',
    'py', 'js', 'ts', 'tsx', 'jsx', 'go', 'rs', 'cpp', 'c', 'h', 'hpp',
    'java', 'kt', 'swift', 'sh', 'bash', 'zsh', 'fish',
    'xml', 'html', 'htm', 'css', 'scss', 'sass', 'sql',
    'rst', 'tex', 'r', 'lua', 'rb', 'php', 'pl', 'vim',
})
from ..infra.project_store import ProjectStore
from ..services.wiki.frontmatter import extract_title

router = APIRouter(prefix="/api/wiki", tags=["wiki"])


async def _get_project(project_id: str):
    project = await ProjectStore.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist.")
    return project


class WikiPageResponse(BaseModel):
    path: str
    title: str
    content: str


class UpdatePageRequest(BaseModel):
    content: str


class CreateFolderRequest(BaseModel):
    folder_path: str  # relative path in the vault, e.g. "notes/work"


class RenamePageRequest(BaseModel):
    new_path: str  # new (relative) path, e.g. "notes/new-name.md"


@router.get("/{project_id}/pages", response_model=list[WikiPageResponse])
async def list_pages(project_id: str):
    """List all files (all types) in the vault."""
    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    pages = []
    for path in await repo.walk_all_files():
        try:
            rel = path.relative_to(repo._base).as_posix()
            is_md = path.suffix.lower() == ".md"
            if is_md:
                content = await repo.read_text(rel)
                title = extract_title(content) or path.stem
            else:
                content = ""
                title = path.name  # keep the full name including the extension
            pages.append(WikiPageResponse(path=rel, title=title, content=content))
        except Exception:
            pass
    return pages


@router.get("/{project_id}/pages/{page_path:path}", response_model=WikiPageResponse)
async def get_page(project_id: str, page_path: str):
    """Get a file's content. If the exact path is not found, fall back to searching by stem in wiki/."""
    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    if not await repo.exists(page_path):
        # Fallback: find the file by stem across the whole project (prefer wiki/)
        stem = FilePath(page_path).stem.lower()
        found: str | None = None
        project_root = FilePath(project.path)
        # Prefer wiki/ first
        for search_dir in ("wiki", ""):
            base = project_root / search_dir if search_dir else project_root
            if not base.exists():
                continue
            for f in base.rglob("*.md"):
                if f.stem.lower() == stem:
                    found = f.relative_to(project_root).as_posix()
                    break
            if found:
                break
        if not found:
            raise HTTPException(status_code=404, detail=f"Page does not exist: {page_path}")
        page_path = found
    ext = FilePath(page_path).suffix.lstrip('.').lower()
    is_md = ext == 'md'
    is_text = is_md or ext in _TEXT_EXTS
    if is_text:
        try:
            content = await repo.read_text(page_path)
        except (UnicodeDecodeError, ValueError):
            content = ''
        title = extract_title(content) if is_md else FilePath(page_path).name
    else:
        content = ''
        title = FilePath(page_path).name
    return WikiPageResponse(path=page_path, title=title, content=content)


@router.get("/{project_id}/files/{page_path:path}")
async def serve_raw_file(project_id: str, page_path: str):
    """Serve raw file bytes — used for previewing images, PDFs, etc."""
    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    if not await repo.exists(page_path):
        raise HTTPException(status_code=404, detail=f"File does not exist: {page_path}")
    abs_path = repo.resolve(page_path)
    return FileResponse(str(abs_path))


@router.put("/{project_id}/pages/{page_path:path}", response_model=WikiPageResponse)
async def update_page(project_id: str, page_path: str, req: UpdatePageRequest):
    """Create or update a wiki page."""
    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    await repo.write_text(page_path, req.content)
    title = extract_title(req.content) or page_path.split("/")[-1].replace(".md", "")
    return WikiPageResponse(path=page_path, title=title, content=req.content)


@router.post("/{project_id}/folders")
async def create_folder(project_id: str, req: CreateFolderRequest):
    """Create a new directory in the vault (creates .gitkeep if empty)."""
    import aiofiles.os
    from pathlib import Path as FilePath

    project = await _get_project(project_id)
    folder_abs = FilePath(project.path) / req.folder_path.lstrip("/")
    await aiofiles.os.makedirs(folder_abs, exist_ok=True)
    # create .gitkeep so the folder exists in git
    gitkeep = folder_abs / ".gitkeep"
    if not gitkeep.exists():
        gitkeep.write_text("")
    return {"created": True, "folder_path": req.folder_path}


@router.delete("/{project_id}/folders/{folder_path:path}", status_code=204)
async def delete_folder(project_id: str, folder_path: str):
    """Delete a directory and all its contents (irreversible)."""
    import shutil
    from pathlib import Path as FilePath

    project = await _get_project(project_id)
    folder_abs = FilePath(project.path) / folder_path.lstrip("/")
    # Guard: do not allow deletion outside the vault
    try:
        folder_abs.resolve().relative_to(FilePath(project.path).resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid path")
    if not folder_abs.exists():
        raise HTTPException(status_code=404, detail=f"Directory does not exist: {folder_path}")
    if not folder_abs.is_dir():
        raise HTTPException(status_code=400, detail="Not a directory")
    shutil.rmtree(folder_abs)


@router.delete("/{project_id}/pages/{page_path:path}", status_code=204)
async def delete_page(project_id: str, page_path: str):
    """Delete a wiki page and clean up stale wikilinks in index/overview."""
    from pathlib import Path
    from ..services.wiki.cleanup import DeletedPageInfo, cleanup_wiki_after_delete
    from ..services.wiki.frontmatter import parse_frontmatter

    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    if not await repo.exists(page_path):
        raise HTTPException(status_code=404, detail=f"Page does not exist: {page_path}")

    # Get the title before deleting
    page_title = ""
    try:
        content = await repo.read_text(page_path)
        page_title = extract_title(content) or ""
    except Exception:
        pass

    page_slug = Path(page_path).stem
    await repo.delete(page_path)

    # Clean up wikilinks and index after deletion
    try:
        await cleanup_wiki_after_delete(
            [DeletedPageInfo(slug=page_slug, title=page_title)],
            project_path=project.path,
        )
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("wiki-cleanup after deletion failed: %s", e)


@router.post("/{project_id}/pages/{page_path:path}/rename", response_model=WikiPageResponse)
async def rename_page(project_id: str, page_path: str, req: RenamePageRequest):
    """Rename / move a wiki page to a new path."""
    import aiofiles.os
    from pathlib import Path as FilePath
    project = await _get_project(project_id)
    repo = FileRepository(project.path)
    if not await repo.exists(page_path):
        raise HTTPException(status_code=404, detail=f"Page does not exist: {page_path}")
    content = await repo.read_text(page_path)
    # Ensure the target directory exists
    new_abs = FilePath(project.path) / req.new_path.lstrip("/")
    await aiofiles.os.makedirs(new_abs.parent, exist_ok=True)
    await repo.write_text(req.new_path, content)
    await repo.delete(page_path)
    title = extract_title(content) or req.new_path.split("/")[-1].replace(".md", "")
    return WikiPageResponse(path=req.new_path, title=title, content=content)


@router.post("/{project_id}/pages/{page_path:path}/reveal", status_code=204)
async def reveal_page(project_id: str, page_path: str):
    """Reveal file trong Finder / Explorer."""
    import subprocess
    import sys
    from pathlib import Path as FilePath
    project = await _get_project(project_id)
    abs_path = str(FilePath(project.path) / page_path.lstrip("/"))
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", abs_path])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer", f"/select,{abs_path}"])
    else:
        subprocess.Popen(["xdg-open", str(FilePath(abs_path).parent)])

