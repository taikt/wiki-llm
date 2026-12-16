/**
 * SetupEnv — checks and installs the Python venv for the Wiki desktop app.
 *
 * Uses platform.ts to handle cross-platform differences (macOS / Linux / Windows).
 * Venv stored at: <Electron userData>/venv/
 * Wiki source: Resources/wiki_src/ (packaged) or parent directory (dev mode)
 */
import * as fs from 'fs'
import * as path from 'path'
import { app } from 'electron'
import {
  getPlatform,
  findPython,
  runProcess,
  venvHasBin,
  type RunOpts,
} from './platform'

// ── Types ─────────────────────────────────────────────────────────────────────

export interface SetupProgress {
  step: string
  detail?: string
  /** true when this step completed successfully */
  done?: boolean
}

export type ProgressCallback = (p: SetupProgress) => void

// ── Paths ─────────────────────────────────────────────────────────────────────

/** Path to the wiki Python source (bundled or dev). */
export function getWikiSrcPath(): string {
  if (process.env.WIKI_DEV === '1') {
    // Dev: wiki-desktop/dist/electron/../../.. → repo root
    return path.join(__dirname, '..', '..', '..')
  }
  return path.join(process.resourcesPath, 'wiki_src')
}

/** Venv path inside userData. */
export function getVenvPath(): string {
  return path.join(app.getPath('userData'), 'venv')
}

/** Python binary inside the venv (cross-platform). */
export function getPythonBin(): string {
  return getPlatform().venvBin(getVenvPath(), 'python')
}

// ── State ─────────────────────────────────────────────────────────────────────

/** Check if the venv is ready (has python + uvicorn). */
export function isVenvReady(): boolean {
  const platform = getPlatform()
  const venv = getVenvPath()
  return (
    venvHasBin(platform, venv, 'python') &&
    venvHasBin(platform, venv, 'uvicorn')
  )
}

// ── Setup ─────────────────────────────────────────────────────────────────────

/**
 * Install venv + dependencies.
 * Called on first run or when reinstall is needed (e.g. after app upgrade).
 *
 * @throws Error with a clear message to display to the user.
 */
export async function setupVenv(onProgress: ProgressCallback): Promise<void> {
  const platform = getPlatform()
  const venvPath = getVenvPath()
  const wikiSrc = getWikiSrcPath()
  const pyprojectPath = path.join(wikiSrc, 'pyproject.toml')

  // 0. Check pyproject.toml exists
  if (!fs.existsSync(pyprojectPath)) {
    throw new Error(
      `pyproject.toml not found at:\n${pyprojectPath}\n\n` +
      'The installation may be corrupted. Please try reinstalling the app.'
    )
  }

  // 1. Find system Python
  onProgress({ step: 'Find Python 3.11+...' })
  const pythonCmd = findPython(platform)
  if (!pythonCmd) {
    throw new Error(
      `Python 3.11+ not found on ${platform.name}.\n\n` +
      platform.pythonInstallHint()
    )
  }
  onProgress({ step: 'Find Python 3.11+...', detail: `Using: ${pythonCmd}`, done: true })
  // Report venv path to user
  onProgress({ step: 'Create virtual environment...', detail: `Venv path: ${venvPath}` })

  // 2. Create venv (if not yet present)
  if (!venvHasBin(platform, venvPath, 'python')) {
    onProgress({ step: 'Create virtual environment...' })
    await run(pythonCmd, ['-m', 'venv', venvPath], {})
    onProgress({ step: 'Create virtual environment...', detail: `Venv path: ${venvPath}`, done: true })
  } else {
    // Venv already exists, still report the path
    onProgress({ step: 'Create virtual environment...', detail: `Venv path: ${venvPath}`, done: true })
  }

  const pythonBin = platform.venvBin(venvPath, 'python')
  const pipBin = platform.venvBin(venvPath, 'pip')

  // 3. Upgrade pip
  // NOTE: On Windows, calling pip.exe to upgrade itself fails with
  // "To modify pip, please run: python.exe -m pip install --upgrade pip".
  // Always use "python -m pip" for this step on all platforms.
  onProgress({ step: 'Upgrade pip...' })
  await run(pythonBin, ['-m', 'pip', 'install', '--upgrade', 'pip', '--no-color'], {
    onStdout: (line) => {
      const m = line.match(/^Successfully installed (.+)/)
      if (m) onProgress({ step: 'Upgrade pip...', detail: `Updated: ${m[1]}` })
      else if (line.startsWith('Collecting') || line.startsWith('Downloading')) {
        onProgress({ step: 'Upgrade pip...', detail: line })
      }
    },
    onStderr: (line) => {
      if (line.startsWith('Collecting') || line.startsWith('Downloading') || line.startsWith('Successfully')) {
        onProgress({ step: 'Upgrade pip...', detail: line })
      }
    },
  })
  onProgress({ step: 'Upgrade pip...', done: true })

  // 4. Install wiki and all dependencies from pyproject.toml
  onProgress({ step: 'Install packages (this may take a few minutes)...', detail: `Venv: ${venvPath}` })

  /** Parse pip output lines (stdout or stderr) and report progress */
  function parsePipLine(line: string) {
    // "Collecting <pkg>==<ver>" or "Collecting <pkg>"
    const mCollect = line.match(/^Collecting ([^\s;]+)/)
    if (mCollect) {
      onProgress({ step: 'Install packages...', detail: `Collecting: ${mCollect[1]}` })
      return
    }
    // "Downloading <filename> (X MB)"
    const mDownload = line.match(/^Downloading (.+)/)
    if (mDownload) {
      onProgress({ step: 'Install packages...', detail: `Downloading: ${mDownload[1]}` })
      return
    }
    // "Installing collected packages: a, b, c"
    const mInstall = line.match(/^Installing collected packages:\s*(.+)/)
    if (mInstall) {
      onProgress({ step: 'Install packages...', detail: `Installing: ${mInstall[1]}` })
      return
    }
    // "Successfully installed a-1.0 b-2.0"
    const mDone = line.match(/^Successfully installed (.+)/)
    if (mDone) {
      onProgress({ step: 'Install packages...', detail: `Done: ${mDone[1]}` })
    }
  }

  await run(
    pythonBin,
    ['-m', 'pip', 'install', '-e', wikiSrc, '--no-color'],
    {
      cwd: wikiSrc,
      timeout: 10 * 60 * 1000,
      onStdout: parsePipLine,
      onStderr: parsePipLine,
    }
  )
  onProgress({ step: 'Install packages...', done: true })

  onProgress({ step: 'Completed!', done: true })
}

// ── Private helper ─────────────────────────────────────────────────────────────

function run(cmd: string, args: string[], opts: RunOpts): Promise<void> {
  return runProcess(cmd, args, opts)
}
