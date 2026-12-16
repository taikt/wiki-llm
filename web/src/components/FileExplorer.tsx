import { useEffect, useState, useRef, useCallback, type ReactNode } from 'react'
import { RefreshCw, Plus, FolderPlus, ChevronRight, ChevronDown, Folder, X, Trash2, FileText, Upload, Pencil, Copy, Files, FolderOpen, ArrowUpRight, PanelLeftClose, type LucideIcon } from 'lucide-react'
import { fileIcon } from '../utils/fileIcon'
import { api } from '../api/client'
import { useWikiStore } from '../store/useWikiStore'
import type { WikiPage } from '../types'

type NewItemMode = null | 'folder' | 'file'
type ContextMenu = { x: number; y: number; page: WikiPage } | null
type FolderContextMenu = { x: number; y: number; folderPath: string } | null

type FileNode = { kind: 'file'; page: WikiPage }
type FolderNode = { kind: 'folder'; name: string; path: string; children: TreeNode[] }
type TreeNode = FileNode | FolderNode

function countFiles(nodes: TreeNode[]): number {
  let n = 0
  for (const t of nodes) n += t.kind === 'file' ? 1 : countFiles(t.children)
  return n
}

function buildTree(pages: WikiPage[], extraFolders: string[] = []): TreeNode[] {
  const root: TreeNode[] = []
  const dirMap = new Map<string, FolderNode>()

  function ensureFolder(folderPath: string): FolderNode {
    if (dirMap.has(folderPath)) return dirMap.get(folderPath)!
    const lastSlash = folderPath.lastIndexOf('/')
    const name = lastSlash === -1 ? folderPath : folderPath.slice(lastSlash + 1)
    const node: FolderNode = { kind: 'folder', name, path: folderPath, children: [] }
    dirMap.set(folderPath, node)
    if (lastSlash === -1) {
      root.push(node)
    } else {
      ensureFolder(folderPath.slice(0, lastSlash)).children.push(node)
    }
    return node
  }

  // Ensure all extra (possibly empty) folders exist in the tree
  for (const fp of extraFolders) {
    if (fp) ensureFolder(fp)
  }

  for (const p of pages) {
    const lastSlash = p.path.lastIndexOf('/')
    if (lastSlash === -1) {
      root.push({ kind: 'file', page: p })
    } else {
      ensureFolder(p.path.slice(0, lastSlash)).children.push({ kind: 'file', page: p })
    }
  }
  return root
}

interface Props {
  width?: number
}

export default function FileExplorer({ width = 240 }: Props) {
  const {
    activeProject, pages, setPages,
    openPageTab, closePageTab, activeTabPath, openTabs, setActiveTab, renameTab, navigateWithinTab,
    setIngestToast, toggleFileExplorer,
  } = useWikiStore()

  const [loading, setLoading] = useState(false)
  const [newItemMode, setNewItemMode] = useState<NewItemMode>(null)
  const [newItemName, setNewItemName] = useState('')
  const [creating, setCreating] = useState(false)
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set())
  const [contextMenu, setContextMenu] = useState<ContextMenu>(null)
  const [folderContextMenu, setFolderContextMenu] = useState<FolderContextMenu>(null)
  const [newItemParentFolder, setNewItemParentFolder] = useState<string>('')
  const [ingesting, setIngesting] = useState(false)
  // forceReIngestPageRef: stores the page needing force re-ingest (used by custom event)
  const forceReIngestPageRef = useRef<WikiPage | null>(null)
  const newInputRef = useRef<HTMLInputElement>(null)
  const [draggedPath, setDraggedPath] = useState<string | null>(null)
  const [dragOverTarget, setDragOverTarget] = useState<string | null>(null) // '' = root, folderName = folder
  const [renamingPath, setRenamingPath] = useState<string | null>(null)
  const [renameValue, setRenameValue] = useState('')
  const [copiedPath, setCopiedPath] = useState(false)
  const renameInputRef = useRef<HTMLInputElement>(null)
  const [renamingFolder, setRenamingFolder] = useState<string | null>(null)
  const [renameFolderValue, setRenameFolderValue] = useState('')
  const renameFolderRef = useRef<HTMLInputElement>(null)
  // Track locally created empty folders (backend .gitkeep is filtered out of pages)
  const [extraFolders, setExtraFolders] = useState<string[]>([])
  // Multi-select
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set())
  const lastClickedPathRef = useRef<string | null>(null)
  // Delete confirmation modal (files)
  const [deleteTarget, setDeleteTarget] = useState<WikiPage[] | null>(null)
  // Delete folder modal
  const [deleteFolderTarget, setDeleteFolderTarget] = useState<{ path: string; name: string } | null>(null)
  const loadPages = useCallback(async () => {
    if (!activeProject) return
    setLoading(true)
    try {
      const ps = await api.wiki.listPages(activeProject.id)
      setPages(ps)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }, [activeProject, setPages])

  const handleIngest = useCallback(async (page: WikiPage, force = false) => {
    if (!activeProject) return
    setContextMenu(null)
    setIngesting(true)
    setIngestToast(null)
    const filename = page.path.split('/').pop()!
    try {
      const { task_id } = await api.ingest.enqueue(activeProject.id, {
        source_path: `${activeProject.path}/${page.path}`,
        force,
      })
      setIngestToast({ text: `Ingesting ${filename}`, status: 'progress' })
      const timer = setInterval(async () => {
        try {
          const t = await api.ingest.taskStatus(task_id)
          if (t.status === 'done') {
            clearInterval(timer); setIngesting(false)
            setIngestToast({ text: `Done — ${filename}`, status: 'done' })
            setTimeout(() => setIngestToast(null), 4000)
          } else if (t.status === 'skipped') {
            clearInterval(timer); setIngesting(false)
            forceReIngestPageRef.current = page
            setIngestToast({
              text: `Skipped — ${filename} unchanged`,
              status: 'warning',
              canForce: true,
            })
            setTimeout(() => setIngestToast(null), 10000)
          } else if (t.status === 'failed') {
            clearInterval(timer); setIngesting(false)
            setIngestToast({ text: `Failed — ${t.error ?? 'unknown error'}`, status: 'error' })
            setTimeout(() => setIngestToast(null), 6000)
          }
        } catch { clearInterval(timer); setIngesting(false) }
      }, 2000)
    } catch (e) {
      setIngesting(false)
      setIngestToast({ text: `Error — ${e}`, status: 'error' })
      setTimeout(() => setIngestToast(null), 6000)
    }
  }, [activeProject, setIngestToast])

  const handleImportFile = useCallback(async () => {
    if (!activeProject) return
    const result = await api.ingest.browse('file')
    if (result.cancelled || !result.path) return
    const filename = result.path.split('/').pop()!
    setIngesting(true)
    setIngestToast({ text: `Importing ${filename}`, status: 'progress' })
    try {
      const { task_id } = await api.ingest.enqueue(activeProject.id, {
        source_path: result.path,
      })
      const timer = setInterval(async () => {
        try {
          const t = await api.ingest.taskStatus(task_id)
          if (t.status === 'done') {
            clearInterval(timer); setIngesting(false)
            setIngestToast({ text: `Imported — ${filename}`, status: 'done' })
            loadPages()
            setTimeout(() => setIngestToast(null), 4000)
          } else if (t.status === 'failed') {
            clearInterval(timer); setIngesting(false)
            setIngestToast({ text: `Failed — ${t.error ?? 'unknown error'}`, status: 'error' })
            setTimeout(() => setIngestToast(null), 6000)
          }
        } catch { clearInterval(timer); setIngesting(false) }
      }, 2000)
    } catch (e) {
      setIngesting(false)
      setIngestToast({ text: `Import error — ${e}`, status: 'error' })
      setTimeout(() => setIngestToast(null), 6000)
    }
  }, [activeProject, setIngestToast, loadPages])

  // Listen for the custom event from App.tsx toast "Force Re-ingest"
  useEffect(() => {
    const handler = () => {
      if (forceReIngestPageRef.current) {
        handleIngest(forceReIngestPageRef.current, true)
      }
    }
    window.addEventListener('wiki:force-reingest', handler)
    return () => window.removeEventListener('wiki:force-reingest', handler)
  }, [handleIngest])

  // ── Direct create file in folder (no inline input — Obsidian-style) ───────
  const createFileDirectly = async (folderPath: string) => {
    if (!activeProject) return
    setFolderContextMenu(null)
    const existingPaths = pages.map(p => p.path)
    const prefix = folderPath ? `${folderPath}/` : ''
    let fileName = `${prefix}Untitled.md`
    let titleLine = '# Untitled'
    let i = 1
    while (existingPaths.includes(fileName)) {
      fileName = `${prefix}Untitled ${i}.md`
      titleLine = `# Untitled ${i}`
      i++
    }
    try {
      const created = await api.wiki.createPage(activeProject.id, fileName, titleLine + '\n')
      await loadPages()
      if (folderPath) setExpandedFolders(prev => new Set([...prev, folderPath]))
      openPageTab(created)
      setActiveTab('pages')
      window.dispatchEvent(new CustomEvent('wiki:focus-editor', { detail: { titleLen: titleLine.length } }))
    } catch (e) { console.error('Failed to create file', e) }
  }

  useEffect(() => { loadPages() }, [activeProject?.id, loadPages])

  // ── Create file (inline input) ─────────────────────────────────────────────
  const openFileInput = (parentFolder = '') => {
    setNewItemParentFolder(parentFolder)
    setNewItemMode('file')
    setNewItemName('')
    setTimeout(() => newInputRef.current?.focus(), 50)
  }

  const commitNewFile = async () => {
    if (!activeProject) { cancelNewItem(); return }
    const rawName = newItemName.trim()
    const baseName = rawName || 'Untitled'
    // Strip any .md the user may have typed, then re-add it
    const stem = baseName.replace(/\.md$/i, '')
    setCreating(true)
    try {
      const existingPaths = pages.map(p => p.path)
      const prefix = newItemParentFolder ? `${newItemParentFolder}/` : ''
      let fileName = `${prefix}${stem}.md`
      let titleLine = `# ${stem}`
      if (!rawName) {
        // Find unique Untitled N
        let i = 1
        while (existingPaths.includes(fileName)) {
          fileName = `${prefix}Untitled ${i}.md`
          titleLine = `# Untitled ${i}`
          i++
        }
      }
      const created = await api.wiki.createPage(activeProject.id, fileName, titleLine + '\n')
      await loadPages()
      openPageTab(created)
      setActiveTab('pages')
      window.dispatchEvent(new CustomEvent('wiki:focus-editor', { detail: { titleLen: titleLine.length } }))
    } catch (e) { console.error('Failed to create file', e) }
    finally { setCreating(false); cancelNewItem() }
  }

  // ── Move file (drag & drop) ────────────────────────────────────────────────
  const handleMoveFile = async (oldPath: string, targetFolder: string | '') => {
    if (!activeProject) return
    const filename = oldPath.split('/').pop()!
    const newPath = targetFolder ? `${targetFolder}/${filename}` : filename
    if (oldPath === newPath) return
    try {
      const updated = await api.wiki.renamePage(activeProject.id, oldPath, newPath)
      renameTab(oldPath, updated.path, updated.title)
      await loadPages()
    } catch (e) { console.error('Move failed', e) }
  }

  // ── Delete page ────────────────────────────────────────────────────────────
  const confirmDelete = (pagesToDelete: WikiPage[]) => {
    setContextMenu(null)
    const skip = localStorage.getItem('wiki:skipDeleteConfirm') === 'true'
    if (skip) {
      executeDelete(pagesToDelete)
    } else {
      setDeleteTarget(pagesToDelete)
    }
  }

  const executeDelete = async (pagesToDelete: WikiPage[], dontAskAgain = false) => {
    setDeleteTarget(null)
    if (!activeProject) return
    if (dontAskAgain) localStorage.setItem('wiki:skipDeleteConfirm', 'true')
    for (const page of pagesToDelete) {
      try {
        await api.wiki.deletePage(activeProject.id, page.path)
        closePageTab(page.path)
      } catch (e) { console.error('Delete failed', e) }
    }
    setSelectedPaths(new Set())
    await loadPages()
  }

  // ── Delete folder ──────────────────────────────────────────────────────────
  const confirmDeleteFolder = (folderPath: string) => {
    setFolderContextMenu(null)
    const name = folderPath.split('/').pop() ?? folderPath
    const skip = localStorage.getItem('wiki:skipDeleteConfirm') === 'true'
    if (skip) {
      executeFolderDelete(folderPath)
    } else {
      setDeleteFolderTarget({ path: folderPath, name })
    }
  }

  const executeFolderDelete = async (folderPath: string, dontAskAgain = false) => {
    setDeleteFolderTarget(null)
    if (!activeProject) return
    if (dontAskAgain) localStorage.setItem('wiki:skipDeleteConfirm', 'true')
    try {
      await api.wiki.deleteFolder(activeProject.id, folderPath)
      // Close any tabs that were inside this folder
      const inside = openTabs.filter(t => t.path.startsWith(folderPath + '/'))
      inside.forEach(t => closePageTab(t.path))
      setExtraFolders(prev => prev.filter(f => f !== folderPath && !f.startsWith(folderPath + '/')))
      setExpandedFolders(prev => {
        const next = new Set(prev)
        next.delete(folderPath)
        return next
      })
      await loadPages()
    } catch (e) { console.error('Delete folder failed', e) }
  }

  // ── External file drop (from Finder/OS) ───────────────────────────────────
  const handleExternalFileDrop = async (files: File[], targetFolder: string) => {
    if (!activeProject) return
    for (const file of files) {
      try {
        const text = await file.text()
        const fileName = targetFolder ? `${targetFolder}/${file.name}` : file.name
        await api.wiki.createPage(activeProject.id, fileName, text)
      } catch (e) { console.error('External file drop failed', e) }
    }
    if (targetFolder) setExpandedFolders(prev => new Set([...prev, targetFolder]))
    await loadPages()
  }

  // Close context menu on outside click
  useEffect(() => {
    if (!contextMenu) return
    const close = () => setContextMenu(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [contextMenu])

  // Close folder context menu on outside click
  useEffect(() => {
    if (!folderContextMenu) return
    const close = () => setFolderContextMenu(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [folderContextMenu])

  // ── Rename page ───────────────────────────────────────────────────────────
  const startRename = (page: WikiPage) => {
    setContextMenu(null)
    const stem = page.path.split('/').pop()!.replace(/\.md$/i, '')
    setRenameValue(stem)
    setRenamingPath(page.path)
  }

  useEffect(() => {
    if (renamingPath) setTimeout(() => renameInputRef.current?.focus(), 30)
  }, [renamingPath])

  const commitRename = async () => {
    if (!activeProject || !renamingPath || !renameValue.trim()) {
      setRenamingPath(null); return
    }
    const oldPath = renamingPath
    const dir = oldPath.includes('/') ? oldPath.split('/').slice(0, -1).join('/') : ''
    const safeName = renameValue.trim().replace(/\.md$/i, '')
    const newPath = dir ? `${dir}/${safeName}.md` : `${safeName}.md`
    if (oldPath === newPath) { setRenamingPath(null); return }
    try {
      const updated = await api.wiki.renamePage(activeProject.id, oldPath, newPath)
      renameTab(oldPath, updated.path, updated.title)
      await loadPages()
    } catch (e) { console.error('Rename failed', e) }
    finally { setRenamingPath(null) }
  }

  // ── Duplicate page ────────────────────────────────────────────────────────
  const duplicatePage = async (page: WikiPage) => {
    if (!activeProject) return
    setContextMenu(null)
    const dir = page.path.includes('/') ? page.path.split('/').slice(0, -1).join('/') : ''
    const stem = page.path.split('/').pop()!.replace(/\.md$/i, '')
    const existingPaths = pages.map(p => p.path)
    let newPath = ''
    let i = 2
    do {
      const candidate = `${stem} ${i}.md`
      newPath = dir ? `${dir}/${candidate}` : candidate
      i++
    } while (existingPaths.includes(newPath))
    try {
      const fullPage = await api.wiki.getPage(activeProject.id, page.path)
      const created = await api.wiki.createPage(activeProject.id, newPath, fullPage.content ?? '')
      await loadPages()
      openPageTab(created)
      setActiveTab('pages')
    } catch (e) { console.error('Duplicate failed', e) }
  }

  // ── Folder rename ───────────────────────────────────────────────────────────
  useEffect(() => {
    if (renamingFolder) setTimeout(() => renameFolderRef.current?.focus(), 30)
  }, [renamingFolder])

  const commitFolderRename = async () => {
    if (!activeProject || !renamingFolder || !renameFolderValue.trim()) {
      setRenamingFolder(null); return
    }
    const baseName = renameFolderValue.trim().replace(/[/\\]/g, '')
    const parentPath = renamingFolder.includes('/')
      ? renamingFolder.split('/').slice(0, -1).join('/')
      : ''
    const newFolderPath = parentPath ? `${parentPath}/${baseName}` : baseName
    if (newFolderPath === renamingFolder) { setRenamingFolder(null); return }
    try {
      // Rename all pages inside folder by replacing path prefix
      const affected = pages.filter(p => p.path === renamingFolder + '/Untitled.md'
        || p.path.startsWith(renamingFolder + '/'))
      for (const p of affected) {
        const newPath = newFolderPath + p.path.slice(renamingFolder.length)
        await api.wiki.renamePage(activeProject.id, p.path, newPath)
      }
      await loadPages()
      setExtraFolders(prev => {
        const next = prev.filter(f => f !== renamingFolder)
        // Add new name if it was an empty folder tracked locally
        if (prev.includes(renamingFolder!)) next.push(newFolderPath)
        return next
      })
      setExpandedFolders(prev => {
        const next = new Set(prev)
        next.delete(renamingFolder!)
        next.add(newFolderPath)
        return next
      })
    } catch (e) { console.error('Folder rename failed', e) }
    finally { setRenamingFolder(null) }
  }

  // ── Create folder directly (Untitled, like Obsidian) ──────────────────────
  const createFolderDirectly = async (parentFolder = '') => {
    if (!activeProject) return
    setFolderContextMenu(null)
    const existingFolders = new Set([
      ...pages
        .map(p => p.path.includes('/') ? p.path.split('/').slice(0, -1).join('/') : '')
        .filter(Boolean),
      ...extraFolders,
    ])
    const makeName = (n: number) => n === 0 ? 'Untitled' : `Untitled ${n}`
    let i = 0
    let folderName = parentFolder ? `${parentFolder}/${makeName(i)}` : makeName(i)
    while (existingFolders.has(folderName)) {
      i++
      folderName = parentFolder ? `${parentFolder}/${makeName(i)}` : makeName(i)
    }
    setCreating(true)
    try {
      await api.wiki.createFolder(activeProject.id, folderName)
      // Track locally — backend .gitkeep is filtered from pages list so folder won't appear otherwise
      setExtraFolders(prev => [...prev, folderName])
      setExpandedFolders(prev => {
        const next = new Set([...prev, folderName])
        if (parentFolder) next.add(parentFolder)
        return next
      })
      // Enter rename mode for the new folder
      setRenameFolderValue(folderName.split('/').pop()!)
      setRenamingFolder(folderName)
    } catch (e) { console.error('Failed to create folder', e) }
    finally { setCreating(false) }
  }

  // ── Folder ─────────────────────────────────────────────────────────────────
  const openFolderInput = (parentFolder = '') => {
    setNewItemParentFolder(parentFolder)
    setNewItemMode('folder')
    setNewItemName('')
    setTimeout(() => newInputRef.current?.focus(), 50)
  }

  const cancelNewItem = () => {
    setNewItemMode(null)
    setNewItemName('')
    setNewItemParentFolder('')
  }

  const commitNewItem = () => {
    if (newItemMode === 'file') commitNewFile()
    else if (newItemMode === 'folder') commitNewFolder()
  }

  const commitNewFolder = async () => {
    if (!activeProject || !newItemName.trim()) { cancelNewItem(); return }
    setCreating(true)
    try {
      const baseName = newItemName.trim().replace(/[/\\]/g, '')
      const folderName = newItemParentFolder ? `${newItemParentFolder}/${baseName}` : baseName
      // Create the folder first
      await api.wiki.createFolder(activeProject.id, folderName)

      // Auto-create Untitled.md inside the folder so the tree shows it
      const existingPaths = pages.map(p => p.path)
      let fileName = `${folderName}/Untitled.md`
      let titleLine = '# Untitled'
      let i = 1
      while (existingPaths.includes(fileName)) {
        fileName = `${folderName}/Untitled ${i}.md`
        titleLine = `# Untitled ${i}`
        i++
      }
      const created = await api.wiki.createPage(activeProject.id, fileName, titleLine + '\n')
      await loadPages()
      setExpandedFolders(prev => {
        const next = new Set([...prev, folderName])
        if (newItemParentFolder) next.add(newItemParentFolder)
        return next
      })
      openPageTab(created)
      setActiveTab('pages')
      window.dispatchEvent(new CustomEvent('wiki:focus-editor', { detail: { titleLen: titleLine.length } }))
    } catch (e) { console.error('Failed to create folder', e) }
    finally { setCreating(false); cancelNewItem() }
  }

  const toggleFolder = (path: string) => {
    setExpandedFolders(prev => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }

  // ── File row ───────────────────────────────────────────────────────────────
  const renderFileRow = (p: WikiPage, depth = 0) => {
    const isActive = activeTabPath === p.path
    const isOpen = openTabs.some(t => t.path === p.path)
    const filename = p.path.split('/').pop() ?? p.path
    const isMd = filename.endsWith('.md')
    const displayName = isMd ? filename.replace(/\.md$/i, '') : filename
    const IconComp = fileIcon(p.path)

    // ── Inline rename mode ──────────────────────────────────────────────────
    if (renamingPath === p.path) {
      return (
        <div
          key={p.path}
          className="w-full py-0.5 flex items-center gap-1.5"
          style={{ paddingLeft: 12 + depth * 16, paddingRight: 8 }}
        >
          <IconComp size={12} style={{ flexShrink: 0, color: 'var(--accent)' }} />
          <input
            ref={renameInputRef}
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            onKeyDown={(e) => {
              e.stopPropagation()
              if (e.key === 'Enter') { e.preventDefault(); commitRename() }
              if (e.key === 'Escape') setRenamingPath(null)
            }}
            onBlur={commitRename}
            className="flex-1 text-xs px-1.5 py-0.5 rounded outline-none min-w-0"
            style={{
              background: 'var(--bg)',
              border: '1px solid var(--accent)',
              color: 'var(--fg)',
              boxShadow: '0 0 0 2px color-mix(in srgb, var(--accent) 25%, transparent)',
            }}
          />
        </div>
      )
    }

    const isSelected = selectedPaths.has(p.path)

    return (
      <button
        key={p.path}
        draggable
        onDragStart={(e) => {
          e.dataTransfer.effectAllowed = 'move'
          e.dataTransfer.setData('text/plain', p.path)
          setDraggedPath(p.path)
        }}
        onDragEnd={() => { setDraggedPath(null); setDragOverTarget(null) }}
        onClick={(e) => {
          if (e.shiftKey && lastClickedPathRef.current) {
            // Range select
            const flat = pages.map(pg => pg.path)
            const from = flat.indexOf(lastClickedPathRef.current)
            const to = flat.indexOf(p.path)
            if (from !== -1 && to !== -1) {
              const [lo, hi] = from < to ? [from, to] : [to, from]
              setSelectedPaths(new Set(flat.slice(lo, hi + 1)))
              return
            }
          }
          if (e.metaKey || e.ctrlKey) {
            // Toggle individual selection
            lastClickedPathRef.current = p.path
            setSelectedPaths(prev => {
              const next = new Set(prev)
              if (next.has(p.path)) next.delete(p.path)
              else next.add(p.path)
              return next
            })
            return
          }
          lastClickedPathRef.current = p.path
          setSelectedPaths(new Set([p.path]))
          if (activeTabPath) {
            navigateWithinTab(activeTabPath, p)
          } else {
            openPageTab(p)
          }
          setActiveTab('pages')
        }}
        onContextMenu={(e) => {
          e.preventDefault()
          // If this file isn't in selection, reset selection to just this file
          if (!selectedPaths.has(p.path)) {
            setSelectedPaths(new Set([p.path]))
            lastClickedPathRef.current = p.path
          }
          setContextMenu({ x: e.clientX, y: e.clientY, page: p })
        }}
        className="w-full text-left py-1 text-xs flex items-center gap-1.5 transition-colors"
        title={p.path}
        style={{
          paddingLeft: 12 + depth * 16,
          paddingRight: 8,
          background: isActive ? 'var(--bg-active)' : isSelected ? 'color-mix(in srgb, var(--accent) 18%, transparent)' : draggedPath === p.path ? 'var(--bg-hover)' : 'transparent',
          color: isActive ? 'var(--accent-fg, #c9b8ff)' : 'var(--fg-muted)',
          borderLeft: isActive ? '2px solid var(--accent)' : isSelected ? '2px solid color-mix(in srgb, var(--accent) 60%, transparent)' : '2px solid transparent',
          opacity: draggedPath === p.path ? 0.5 : 1,
          cursor: draggedPath === p.path ? 'grabbing' : 'default',
        }}
        onMouseEnter={(e) => { if (!isActive && !isSelected) (e.currentTarget as HTMLButtonElement).style.background = 'var(--bg-hover)' }}
        onMouseLeave={(e) => { if (!isActive) (e.currentTarget as HTMLButtonElement).style.background = isSelected ? 'color-mix(in srgb, var(--accent) 18%, transparent)' : draggedPath === p.path ? 'var(--bg-hover)' : 'transparent' }}
      >
        <IconComp size={12} style={{ flexShrink: 0, color: isActive ? 'var(--accent)' : isOpen ? 'var(--fg-muted)' : 'var(--fg-subtle)' }} />
        <span className="truncate">{displayName}</span>
        {isOpen && !isActive && (
          <span className="ml-auto w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ background: 'var(--accent)', opacity: 0.5 }} />
        )}
      </button>
    )
  }

  // ── Recursive folder/file node renderer ──────────────────────────────────────
  const renderNode = (node: TreeNode, depth = 0): ReactNode => {
    if (node.kind === 'file') return renderFileRow(node.page, depth)

    const isExpanded = expandedFolders.has(node.path)
    const isDragOver = dragOverTarget === node.path
    const fileCount = countFiles(node.children)

    return (
      <div
        key={node.path}
        onDragOver={(e) => {
          const hasFiles = e.dataTransfer.types.includes('Files')
          if (!draggedPath && !hasFiles) return
          e.preventDefault()
          e.stopPropagation()
          e.dataTransfer.dropEffect = draggedPath ? 'move' : 'copy'
          setDragOverTarget(node.path)
        }}
        onDragLeave={(e) => {
          if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) {
            setDragOverTarget(null)
          }
        }}
        onDrop={(e) => {
          e.preventDefault()
          e.stopPropagation()
          if (draggedPath) {
            handleMoveFile(draggedPath, node.path)
          } else if (e.dataTransfer.files.length > 0) {
            handleExternalFileDrop(Array.from(e.dataTransfer.files), node.path)
          }
          setDraggedPath(null); setDragOverTarget(null)
        }}
        style={{
          borderRadius: 4,
          background: isDragOver ? 'var(--accent-muted, rgba(139,92,246,0.15))' : 'transparent',
          outline: isDragOver ? '1px dashed var(--accent)' : 'none',
        }}
      >
        <button
          onClick={() => toggleFolder(node.path)}
          onDoubleClick={(e) => {
            e.preventDefault()
            setRenameFolderValue(node.name)
            setRenamingFolder(node.path)
          }}
          onContextMenu={(e) => {
            e.preventDefault()
            e.stopPropagation()
            setFolderContextMenu({ x: e.clientX, y: e.clientY, folderPath: node.path })
          }}
          className="w-full text-left py-1 text-xs flex items-center gap-1.5 transition-colors hover:bg-[var(--bg-hover)]"
          style={{ paddingLeft: depth * 16 + 12, paddingRight: 8, color: 'var(--fg-muted)' }}
        >
          {isExpanded
            ? <ChevronDown size={11} style={{ flexShrink: 0, color: 'var(--fg-subtle)' }} />
            : <ChevronRight size={11} style={{ flexShrink: 0, color: 'var(--fg-subtle)' }} />}
          <Folder size={12} style={{ flexShrink: 0, color: 'var(--accent)', opacity: isDragOver ? 1 : 0.8 }} />
          {renamingFolder === node.path ? (
            <input
              ref={renameFolderRef}
              value={renameFolderValue}
              onChange={(e) => setRenameFolderValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') { e.preventDefault(); commitFolderRename() }
                if (e.key === 'Escape') setRenamingFolder(null)
              }}
              onBlur={commitFolderRename}
              className="flex-1 text-xs bg-transparent outline outline-1 rounded px-1"
              style={{ outlineColor: 'var(--accent)', color: 'var(--fg)' }}
              onClick={(e) => e.stopPropagation()}
            />
          ) : (
            <>
              <span className="truncate font-medium">{node.name}</span>
              <span className="ml-auto text-[10px]" style={{ color: 'var(--fg-subtle)' }}>{fileCount}</span>
            </>
          )}
        </button>
        {isExpanded && node.children.map(child => renderNode(child, depth + 1))}
      </div>
    )
  }

  const tree = buildTree(pages, extraFolders)

  return (
    <>
      {/* ── File tree panel ── */}
      <div
        className="flex-shrink-0 border-r flex flex-col h-full"
        style={{ background: 'var(--bg-sidebar)', borderColor: 'var(--border)', width }}
      >
        {/* Header */}
        <div
          className="flex items-center justify-between px-3 py-2 border-b"
          style={{ borderColor: 'var(--border)' }}
        >
          <span className="text-xs font-semibold uppercase tracking-widest" style={{ color: 'var(--fg-subtle)' }}>
            Files
          </span>
          <div className="flex items-center gap-0.5">
            <button
              onClick={toggleFileExplorer}
              className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors"
              style={{ color: 'var(--fg-subtle)' }}
              title="Collapse file panel"
            >
              <PanelLeftClose size={13} />
            </button>
            <button
              onClick={loadPages}
              disabled={loading}
              className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors"
              style={{ color: 'var(--fg-subtle)' }}
              title="Refresh"
            >
              <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
            </button>
            <button
              onClick={() => createFolderDirectly()}
              className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors"
              style={{ color: 'var(--fg-subtle)' }}
              title="New folder"
            >
              <FolderPlus size={12} />
            </button>
            <button
              onClick={() => createFileDirectly('')}
              disabled={creating || !activeProject}
              className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors disabled:opacity-40"
              style={{ color: 'var(--fg-subtle)' }}
              title="New note"
            >
              <Plus size={12} />
            </button>
            <button
              onClick={handleImportFile}
              disabled={ingesting || !activeProject}
              className="p-1 rounded hover:bg-[var(--bg-hover)] transition-colors disabled:opacity-40"
              style={{ color: 'var(--fg-subtle)' }}
              title="Import file (docx, xlsx, pdf, pptx…)"
            >
              <Upload size={12} />
            </button>
          </div>
        </div>

        {/* New file / folder inline input */}
        {newItemMode && (
          <div
            className="flex items-center gap-1 px-3 py-1.5 border-b"
            style={{ borderColor: 'var(--border)', background: 'var(--bg-panel)' }}
          >
            {newItemMode === 'folder'
              ? <ChevronRight size={11} style={{ color: 'var(--fg-subtle)', flexShrink: 0 }} />
              : <FileText size={11} style={{ color: 'var(--accent)', flexShrink: 0 }} />
            }
            <input
              ref={newInputRef}
              value={newItemName}
              onChange={(e) => setNewItemName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commitNewItem()
                if (e.key === 'Escape') cancelNewItem()
              }}
              placeholder={
                newItemMode === 'file'
                  ? (newItemParentFolder ? `filename in ${newItemParentFolder}/` : 'filename (no .md needed)')
                  : (newItemParentFolder ? `subfolder in ${newItemParentFolder}/` : 'folder-name')
              }
              disabled={creating}
              className="flex-1 text-xs bg-transparent outline-none"
              style={{ color: 'var(--fg)' }}
            />
            <button
              onClick={cancelNewItem}
              className="p-0.5 rounded hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--fg-subtle)' }}
            >
              <X size={10} />
            </button>
          </div>
        )}

        {!activeProject && (
          <p className="text-xs px-3 py-3" style={{ color: 'var(--fg-subtle)' }}>
            Open a vault to view files.
          </p>
        )}

        {/* File tree — root is also a drop zone */}
        <div
          className="flex-1 overflow-y-auto py-1"
          onDragOver={(e) => {
            const hasFiles = e.dataTransfer.types.includes('Files')
            if (!draggedPath && !hasFiles) return
            e.preventDefault()
            e.dataTransfer.dropEffect = draggedPath ? 'move' : 'copy'
            setDragOverTarget('')
          }}
          onDragLeave={(e) => {
            // Only clear if leaving the entire list (not entering a child)
            if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) {
              setDragOverTarget(null)
            }
          }}
          onDrop={(e) => {
            e.preventDefault()
            if (dragOverTarget !== '') { setDraggedPath(null); setDragOverTarget(null); return }
            if (draggedPath) {
              handleMoveFile(draggedPath, '')
            } else if (e.dataTransfer.files.length > 0) {
              handleExternalFileDrop(Array.from(e.dataTransfer.files), '')
            }
            setDraggedPath(null); setDragOverTarget(null)
          }}
          style={{
            outline: dragOverTarget === '' && draggedPath
              ? '2px dashed var(--accent)' : 'none',
            outlineOffset: -2,
          }}
        >
          {tree.map((node) => renderNode(node))}
        </div>
      </div>

      {/* ── Folder right-click context menu ── */}
      {folderContextMenu && (() => {
        const { folderPath } = folderContextMenu
        const folderName = folderPath.split('/').pop() ?? folderPath
        const menuH = 160
        const top = folderContextMenu.y + menuH > window.innerHeight - 8
          ? folderContextMenu.y - menuH
          : folderContextMenu.y
        const left = folderContextMenu.x + 200 > window.innerWidth - 8
          ? folderContextMenu.x - 200
          : folderContextMenu.x

        const FolderMenuItem = ({
          icon: Icon, label, onClick: handler, danger = false,
        }: { icon: typeof Plus; label: string; onClick: () => void; danger?: boolean }) => (
          <button
            onClick={handler}
            className="w-full text-left flex items-center gap-2.5 px-3 py-[5px] text-[13px] transition-colors"
            style={{ color: danger ? 'var(--error, #f87171)' : 'var(--fg-muted)' }}
            onMouseEnter={(e) => {
              const el = e.currentTarget as HTMLButtonElement
              el.style.background = danger
                ? 'color-mix(in srgb, var(--error, #f87171) 12%, transparent)'
                : 'var(--bg-hover)'
              el.style.color = danger ? 'var(--error, #f87171)' : 'var(--fg)'
            }}
            onMouseLeave={(e) => {
              const el = e.currentTarget as HTMLButtonElement
              el.style.background = 'transparent'
              el.style.color = danger ? 'var(--error, #f87171)' : 'var(--fg-muted)'
            }}
          >
            <Icon size={14} className="flex-shrink-0" />
            <span>{label}</span>
          </button>
        )

        const FDivider = () => (
          <div style={{ height: 1, background: 'var(--border)', margin: '3px 6px', opacity: 0.6 }} />
        )

        return (
          <div
            className="fixed z-50 py-1.5"
            style={{
              left,
              top: Math.max(8, top),
              minWidth: 210,
              background: 'var(--bg-panel)',
              border: '1px solid color-mix(in srgb, var(--border) 80%, transparent)',
              borderRadius: 8,
              boxShadow: '0 8px 32px rgba(0,0,0,0.45), 0 2px 8px rgba(0,0,0,0.3)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Folder label */}
            <div
              className="px-3 py-1.5 text-[11px] font-semibold truncate border-b"
              style={{ color: 'var(--fg-subtle)', borderColor: 'var(--border)' }}
            >
              📁 {folderName}
            </div>

            <FolderMenuItem
              icon={Plus}
              label="New note here"
              onClick={() => createFileDirectly(folderPath)}
            />
            <FolderMenuItem
              icon={FolderPlus}
              label="New subfolder here"
              onClick={() => createFolderDirectly(folderPath)}
            />

            <FDivider />

            <FolderMenuItem
              icon={Pencil}
              label="Rename folder"
              onClick={() => {
                setFolderContextMenu(null)
                setRenameFolderValue(folderName)
                setRenamingFolder(folderPath)
              }}
            />

            <FolderMenuItem
              icon={Copy}
              label="Copy path"
              onClick={async () => {
                await navigator.clipboard.writeText(folderPath)
                setFolderContextMenu(null)
              }}
            />
            <FolderMenuItem
              icon={FolderOpen}
              label="Reveal in Finder"
              onClick={async () => {
                setFolderContextMenu(null)
                if (!activeProject) return
                // Reveal by using a placeholder .md path inside the folder
                const anyChild = pages.find(p => p.path.startsWith(folderPath + '/'))
                if (anyChild) {
                  try { await api.wiki.revealInFinder(activeProject.id, anyChild.path) } catch {}
                }
              }}
            />

            <FDivider />

            <FolderMenuItem
              icon={Trash2}
              label="Delete folder"
              danger
              onClick={() => confirmDeleteFolder(folderPath)}
            />
          </div>
        )
      })()}

      {/* ── Right-click context menu — Obsidian style ── */}
      {contextMenu && (() => {
        const page = contextMenu.page
        const menuH = 280 // estimated height
        const top = contextMenu.y + menuH > window.innerHeight - 8
          ? contextMenu.y - menuH
          : contextMenu.y
        const left = contextMenu.x + 200 > window.innerWidth - 8
          ? contextMenu.x - 200
          : contextMenu.x

        const MenuItem = ({
          icon: Icon, label, shortcut, onClick: handler, danger = false, disabled = false,
        }: {
          icon: LucideIcon
          label: string
          shortcut?: string
          onClick: () => void
          danger?: boolean
          disabled?: boolean
        }) => (
          <button
            disabled={disabled}
            onClick={handler}
            className="w-full text-left flex items-center gap-2.5 px-3 py-[5px] text-[13px] transition-colors disabled:opacity-40"
            style={{ color: danger ? 'var(--error, #f87171)' : 'var(--fg-muted)' }}
            onMouseEnter={(e) => {
              if (!disabled) {
                const el = e.currentTarget as HTMLButtonElement
                el.style.background = danger
                  ? 'color-mix(in srgb, var(--error, #f87171) 12%, transparent)'
                  : 'var(--bg-hover)'
                el.style.color = danger ? 'var(--error, #f87171)' : 'var(--fg)'
              }
            }}
            onMouseLeave={(e) => {
              const el = e.currentTarget as HTMLButtonElement
              el.style.background = 'transparent'
              el.style.color = danger ? 'var(--error, #f87171)' : 'var(--fg-muted)'
            }}
          >
            <Icon size={14} className="flex-shrink-0" />
            <span className="flex-1">{label}</span>
            {shortcut && (
              <span className="text-[11px] opacity-40 ml-2">{shortcut}</span>
            )}
          </button>
        )

        const Divider = () => (
          <div style={{ height: 1, background: 'var(--border)', margin: '3px 6px', opacity: 0.6 }} />
        )

        return (
          <div
            className="fixed z-50 py-1.5"
            style={{
              left,
              top: Math.max(8, top),
              minWidth: 200,
              background: 'var(--bg-panel)',
              border: '1px solid color-mix(in srgb, var(--border) 80%, transparent)',
              borderRadius: 8,
              boxShadow: '0 8px 32px rgba(0,0,0,0.45), 0 2px 8px rgba(0,0,0,0.3)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Group 1: open */}
            <MenuItem
              icon={ArrowUpRight}
              label="Open in new tab"
              onClick={() => { setContextMenu(null); openPageTab(page); setActiveTab('pages') }}
            />

            <Divider />

            {/* Group 2: file ops */}
            <MenuItem
              icon={Pencil}
              label="Rename…"
              shortcut="F2"
              onClick={() => startRename(page)}
            />
            <MenuItem
              icon={Files}
              label="Duplicate"
              onClick={() => duplicatePage(page)}
            />

            <Divider />

            {/* Group 3: path & system */}
            <MenuItem
              icon={Copy}
              label={copiedPath ? 'Copied!' : 'Copy path'}
              onClick={async () => {
                await navigator.clipboard.writeText(page.path)
                setCopiedPath(true)
                setTimeout(() => { setCopiedPath(false); setContextMenu(null) }, 1200)
              }}
            />
            <MenuItem
              icon={FolderOpen}
              label="Reveal in Finder"
              onClick={async () => {
                setContextMenu(null)
                if (!activeProject) return
                try { await api.wiki.revealInFinder(activeProject.id, page.path) } catch {}
              }}
            />

            <Divider />

            {/* Group 4: ingest */}
            <MenuItem
              icon={Upload}
              label={ingesting ? 'Ingesting…' : 'Ingest'}
              disabled={ingesting}
              onClick={() => handleIngest(page)}
            />

            <Divider />

            {/* Group 5: danger */}
            {selectedPaths.size > 1 && selectedPaths.has(page.path) && (
              <MenuItem
                icon={Trash2}
                label={`Delete ${selectedPaths.size} files`}
                danger
                onClick={() => {
                  const toDelete = pages.filter(p => selectedPaths.has(p.path))
                  confirmDelete(toDelete)
                }}
              />
            )}
            <MenuItem
              icon={Trash2}
              label="Delete"
              danger
              onClick={() => confirmDelete([page])}
            />
          </div>
        )
      })()}
      {/* ── Delete confirmation modal (Obsidian-style) ── */}
      {deleteTarget && (() => {
        const count = deleteTarget.length
        const title = count === 1
          ? (deleteTarget[0].title || deleteTarget[0].path.split('/').pop()?.replace(/\.md$/i, '') || deleteTarget[0].path)
          : `${count} files`
        let dontAskChecked = false
        return (
          <div
            className="fixed inset-0 z-[60] flex items-center justify-center"
            style={{ background: 'rgba(0,0,0,0.55)' }}
            onClick={(e) => { if (e.target === e.currentTarget) setDeleteTarget(null) }}
          >
            <div
              className="rounded-xl shadow-2xl p-6 flex flex-col gap-4"
              style={{
                background: 'var(--bg-panel)',
                border: '1px solid var(--border)',
                minWidth: 340,
                maxWidth: 440,
              }}
            >
              {/* Header */}
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-[15px] font-semibold" style={{ color: 'var(--fg)' }}>
                  {count === 1 ? 'Delete file' : `Delete ${count} files`}
                </h3>
                <button
                  onClick={() => setDeleteTarget(null)}
                  className="p-0.5 rounded hover:bg-[var(--bg-hover)] transition-colors flex-shrink-0"
                  style={{ color: 'var(--fg-subtle)' }}
                >
                  <X size={14} />
                </button>
              </div>

              {/* Body */}
              <p className="text-[13px] leading-relaxed" style={{ color: 'var(--fg-muted)' }}>
                Are you sure you want to delete{' '}
                <strong style={{ color: 'var(--fg)' }}>"{title}"</strong>?
                <br />
                <span style={{ color: 'var(--fg-subtle)' }}>It will be moved to your system trash.</span>
              </p>

              {/* Don't ask again */}
              <label className="flex items-center gap-2 cursor-pointer select-none">
                <input
                  type="checkbox"
                  defaultChecked={false}
                  onChange={(e) => { dontAskChecked = e.target.checked }}
                  className="w-3.5 h-3.5 rounded"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-[12px]" style={{ color: 'var(--fg-muted)' }}>Don't ask again</span>
              </label>

              {/* Actions */}
              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  onClick={() => setDeleteTarget(null)}
                  className="px-4 py-1.5 text-[13px] rounded-lg transition-colors hover:bg-[var(--bg-hover)]"
                  style={{ color: 'var(--fg-muted)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button
                  onClick={() => executeDelete(deleteTarget, dontAskChecked)}
                  className="px-4 py-1.5 text-[13px] rounded-lg font-medium transition-colors"
                  style={{ background: 'var(--error, #ef4444)', color: '#fff' }}
                  onMouseEnter={(e) => (e.currentTarget.style.opacity = '0.85')}
                  onMouseLeave={(e) => (e.currentTarget.style.opacity = '1')}
                >
                  Delete
                </button>
              </div>
            </div>
          </div>
        )
      })()}

      {/* ── Delete folder confirmation modal ── */}
      {deleteFolderTarget && (() => {
        let dontAskChecked = false
        const { path: folderPath, name: folderName } = deleteFolderTarget
        const fileCount = pages.filter(p => p.path.startsWith(folderPath + '/')).length
        return (
          <div
            className="fixed inset-0 z-[60] flex items-center justify-center"
            style={{ background: 'rgba(0,0,0,0.55)' }}
            onClick={(e) => { if (e.target === e.currentTarget) setDeleteFolderTarget(null) }}
          >
            <div
              className="rounded-xl shadow-2xl p-6 flex flex-col gap-4"
              style={{
                background: 'var(--bg-panel)',
                border: '1px solid var(--border)',
                minWidth: 340,
                maxWidth: 440,
              }}
            >
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-[15px] font-semibold" style={{ color: 'var(--fg)' }}>Delete folder</h3>
                <button
                  onClick={() => setDeleteFolderTarget(null)}
                  className="p-0.5 rounded hover:bg-[var(--bg-hover)] transition-colors flex-shrink-0"
                  style={{ color: 'var(--fg-subtle)' }}
                >
                  <X size={14} />
                </button>
              </div>
              <p className="text-[13px] leading-relaxed" style={{ color: 'var(--fg-muted)' }}>
                Are you sure you want to delete folder{' '}
                <strong style={{ color: 'var(--fg)' }}>"{folderName}"</strong>
                {fileCount > 0 && (
                  <> and all <strong style={{ color: 'var(--error, #f87171)' }}>{fileCount} file{fileCount > 1 ? 's' : ''}</strong> inside</>
                )}?
                <br />
                <span style={{ color: 'var(--fg-subtle)' }}>This action cannot be undone.</span>
              </p>
              <label className="flex items-center gap-2 cursor-pointer select-none">
                <input
                  type="checkbox"
                  defaultChecked={false}
                  onChange={(e) => { dontAskChecked = e.target.checked }}
                  className="w-3.5 h-3.5 rounded"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-[12px]" style={{ color: 'var(--fg-muted)' }}>Don't ask again</span>
              </label>
              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  onClick={() => setDeleteFolderTarget(null)}
                  className="px-4 py-1.5 text-[13px] rounded-lg transition-colors hover:bg-[var(--bg-hover)]"
                  style={{ color: 'var(--fg-muted)', border: '1px solid var(--border)' }}
                >
                  Cancel
                </button>
                <button
                  onClick={() => executeFolderDelete(folderPath, dontAskChecked)}
                  className="px-4 py-1.5 text-[13px] rounded-lg font-medium transition-colors"
                  style={{ background: 'var(--error, #ef4444)', color: '#fff' }}
                  onMouseEnter={(e) => (e.currentTarget.style.opacity = '0.85')}
                  onMouseLeave={(e) => (e.currentTarget.style.opacity = '1')}
                >
                  Delete
                </button>
              </div>
            </div>
          </div>
        )
      })()}

      {/* Ingest toast is rendered in App.tsx (global, survives navigation) */}
    </>
  )
}
