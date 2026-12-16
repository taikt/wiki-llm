/**
 * Platform abstraction — all OS-dependent logic is isolated here.
 *
 * How to extend:
 *   1. Add a new class implementing Platform
 *   2. Register it in the PLATFORMS map
 *   getPlatform() will automatically select the correct platform at runtime.
 */
import * as cp from 'child_process'
import * as path from 'path'
import * as fs from 'fs'

// ── Interface ────────────────────────────────────────────────────────────────

export interface Platform {
  /** Platform name (used for logging) */
  readonly name: string

  /**
   * List of Python executables to try, in priority order.
   * Will be filtered by checkPythonVersion() to pick the first one >= minVersion.
   */
  pythonCandidates(): string[]

  /**
   * Path to the directory containing executables inside the venv.
   * - macOS/Linux: <venv>/bin
   * - Windows:     <venv>/Scripts
   */
  venvBinDir(venvRoot: string): string

  /**
   * Path to an executable (adds .exe on Windows).
   */
  venvBin(venvRoot: string, name: string): string

  /**
   * Instructions for installing Python shown to the user when Python is not found.
   */
  pythonInstallHint(): string
}

// ── macOS ────────────────────────────────────────────────────────────────────

export class MacOSPlatform implements Platform {
  readonly name = 'macOS'

  pythonCandidates(): string[] {
    return [
      '/opt/homebrew/bin/python3.13',
      '/opt/homebrew/bin/python3.12',
      '/opt/homebrew/bin/python3.11',
      '/usr/local/bin/python3.13',
      '/usr/local/bin/python3.12',
      '/usr/local/bin/python3.11',
      '/Library/Frameworks/Python.framework/Versions/3.12/bin/python3',
      '/Library/Frameworks/Python.framework/Versions/3.11/bin/python3',
      'python3.13',
      'python3.12',
      'python3.11',
      'python3',
    ]
  }

  venvBinDir(venvRoot: string): string {
    return path.join(venvRoot, 'bin')
  }

  venvBin(venvRoot: string, name: string): string {
    return path.join(this.venvBinDir(venvRoot), name)
  }

  pythonInstallHint(): string {
    return (
      'Install Python 3.11+ via Homebrew:\n' +
      '  brew install python@3.12\n\n' +
      'Or download from: https://www.python.org/downloads/'
    )
  }
}

// ── Linux ────────────────────────────────────────────────────────────────────

export class LinuxPlatform implements Platform {
  readonly name = 'Linux'

  pythonCandidates(): string[] {
    return [
      '/usr/bin/python3.13',
      '/usr/bin/python3.12',
      '/usr/bin/python3.11',
      '/usr/local/bin/python3.13',
      '/usr/local/bin/python3.12',
      '/usr/local/bin/python3.11',
      '/snap/bin/python3.12',
      '/snap/bin/python3.11',
      'python3.13',
      'python3.12',
      'python3.11',
      'python3',
    ]
  }

  venvBinDir(venvRoot: string): string {
    return path.join(venvRoot, 'bin')
  }

  venvBin(venvRoot: string, name: string): string {
    return path.join(this.venvBinDir(venvRoot), name)
  }

  pythonInstallHint(): string {
    return (
      'Install Python 3.11+ via package manager:\n' +
      '  Ubuntu/Debian: sudo apt install python3.12 python3.12-venv\n' +
      '  Fedora/RHEL:   sudo dnf install python3.12\n' +
      '  Arch:          sudo pacman -S python\n\n' +
      'Or download from: https://www.python.org/downloads/'
    )
  }
}

// ── Windows ──────────────────────────────────────────────────────────────────

export class WindowsPlatform implements Platform {
  readonly name = 'Windows'

  pythonCandidates(): string[] {
    const localAppData = process.env.LOCALAPPDATA ?? ''
    const programFiles = process.env.ProgramFiles ?? 'C:\\Program Files'
    const programFilesX86 = process.env['ProgramFiles(x86)'] ?? 'C:\\Program Files (x86)'

    return [
      // Python Launcher (Windows-specific, highest priority)
      'py',
      // Windows Store Python (AppData\Local\Microsoft\WindowsApps)
      path.join(localAppData, 'Microsoft', 'WindowsApps', 'python3.exe'),
      path.join(localAppData, 'Microsoft', 'WindowsApps', 'python.exe'),
      // User-level installation (default for non-admin installs)
      path.join(localAppData, 'Programs', 'Python', 'Python313', 'python.exe'),
      path.join(localAppData, 'Programs', 'Python', 'Python312', 'python.exe'),
      path.join(localAppData, 'Programs', 'Python', 'Python311', 'python.exe'),
      // Official installer default paths (system-wide)
      path.join(programFiles, 'Python313', 'python.exe'),
      path.join(programFiles, 'Python312', 'python.exe'),
      path.join(programFiles, 'Python311', 'python.exe'),
      path.join(programFilesX86, 'Python313', 'python.exe'),
      path.join(programFilesX86, 'Python312', 'python.exe'),
      path.join(programFilesX86, 'Python311', 'python.exe'),
      // PATH fallbacks
      'python3',
      'python',
    ]
  }

  venvBinDir(venvRoot: string): string {
    return path.join(venvRoot, 'Scripts')
  }

  venvBin(venvRoot: string, name: string): string {
    const base = path.join(this.venvBinDir(venvRoot), name)
    // Add .exe if not already present
    return base.endsWith('.exe') ? base : base + '.exe'
  }

  pythonInstallHint(): string {
    return (
      'Install Python 3.11+ from:\n' +
      '  https://www.python.org/downloads/windows/\n\n' +
      'Or via Windows Store:\n' +
      '  winget install Python.Python.3.12\n\n' +
      'Make sure to check "Add Python to PATH" during installation.'
    )
  }
}

// ── Registry & factory ───────────────────────────────────────────────────────

const PLATFORMS: Record<string, Platform> = {
  darwin: new MacOSPlatform(),
  linux: new LinuxPlatform(),
  win32: new WindowsPlatform(),
}

/** Get the Platform matching the current OS. */
export function getPlatform(): Platform {
  const p = PLATFORMS[process.platform]
  if (!p) throw new Error(`Unsupported platform: ${process.platform}`)
  return p
}

// ── Python version check ─────────────────────────────────────────────────────

/** Check Python version, returns a number (e.g. 312 = 3.12). Returns 0 if it cannot be run. */
export function checkPythonVersion(cmd: string): number {
  const args = ['-c', 'import sys; print(sys.version_info.major*100+sys.version_info.minor)']
  // Python Launcher on Windows requires the -3 flag
  const actualArgs = cmd === 'py' ? ['-3', ...args] : args
  // On Windows, short command names (e.g. 'py', 'python') need shell to resolve PATH.
  // Full paths (e.g. C:\Python312\python.exe) work with shell: false.
  const needsShell = process.platform === 'win32' && !path.isAbsolute(cmd)
  try {
    const out = cp.execFileSync(cmd, actualArgs, {
      timeout: 5000,
      encoding: 'utf-8',
      shell: needsShell,
    }).trim()
    return parseInt(out, 10) || 0
  } catch {
    return 0
  }
}

/** Find the first Python >= minVersion from the platform's candidate list. */
export function findPython(platform: Platform, minVersion = 311): string | null {
  for (const cmd of platform.pythonCandidates()) {
    if (checkPythonVersion(cmd) >= minVersion) return cmd
  }
  return null
}

// ── Command runner ───────────────────────────────────────────────────────────

export interface RunOpts {
  cwd?: string
  env?: NodeJS.ProcessEnv
  /** Timeout in ms (default: 10 minutes) */
  timeout?: number
  /** Callback receiving each line of stdout */
  onStdout?: (line: string) => void
  /** Callback receiving each line of stderr */
  onStderr?: (line: string) => void
}

/** Run an external process, reject if exit code != 0. */
export function runProcess(cmd: string, args: string[], opts: RunOpts = {}): Promise<void> {
  return new Promise((resolve, reject) => {
    // Use shell only for short command names on Windows (e.g. 'py').
    // Full absolute paths must NOT use shell — cmd.exe splits on spaces
    // and would break paths like C:\Users\John Smith\...\python.exe.
    const needsShell = process.platform === 'win32' && !path.isAbsolute(cmd)
    const proc = cp.spawn(cmd, args, {
      cwd: opts.cwd,
      env: opts.env ?? process.env,
      stdio: ['ignore', 'pipe', 'pipe'],
      shell: needsShell,
      timeout: opts.timeout,
    })

    let stdout = ''
    let stderr = ''

    // Buffer partial lines so each callback receives complete lines
    let stdoutBuf = ''
    let stderrBuf = ''

    proc.stdout?.on('data', (d: Buffer) => {
      const chunk = d.toString()
      stdout += chunk
      if (opts.onStdout) {
        stdoutBuf += chunk
        const lines = stdoutBuf.split('\n')
        stdoutBuf = lines.pop() ?? ''
        for (const line of lines) {
          const trimmed = line.trim()
          if (trimmed) opts.onStdout(trimmed)
        }
      }
    })
    proc.stderr?.on('data', (d: Buffer) => {
      const chunk = d.toString()
      stderr += chunk
      if (opts.onStderr) {
        stderrBuf += chunk
        const lines = stderrBuf.split('\n')
        stderrBuf = lines.pop() ?? ''
        for (const line of lines) {
          const trimmed = line.trim()
          if (trimmed) opts.onStderr(trimmed)
        }
      }
    })

    proc.on('close', (code) => {
      if (code === 0) {
        resolve()
      } else {
        reject(new Error(
          `${path.basename(cmd)} failed (code ${code})\n` +
          (stderr || stdout).slice(-800)
        ))
      }
    })

    proc.on('error', (err) => reject(new Error(`Cannot run ${cmd}: ${err.message}`)))
  })
}

// ── venv helpers ─────────────────────────────────────────────────────────────

/** Check if a binary exists in the venv bin directory. */
export function venvHasBin(platform: Platform, venvRoot: string, name: string): boolean {
  return fs.existsSync(platform.venvBin(venvRoot, name))
}
