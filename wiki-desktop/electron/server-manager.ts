/**
 * ServerManager — manages the Python/uvicorn server lifecycle.
 *
 * Cross-platform: uses platform.ts to resolve binary paths.
 */
import * as cp from 'child_process'
import * as path from 'path'
import * as http from 'http'
import { EventEmitter } from 'events'
import { getPlatform, runProcess } from './platform'
import { getVenvPath, getWikiSrcPath } from './setup-env'
import type { AppConfig } from './settings-manager'

export type ServerStatus = 'stopped' | 'starting' | 'running' | 'error'

export interface ServerState {
  status: ServerStatus
  port: number
  pid?: number
  error?: string
}

export class ServerManager extends EventEmitter {
  private proc: cp.ChildProcess | null = null
  private state: ServerState = { status: 'stopped', port: 8765 }

  getState(): ServerState {
    return { ...this.state }
  }

  async start(config: AppConfig): Promise<void> {
    if (this.proc) return // already running

    const port = config.server_port ?? 8765
    const platform = getPlatform()
    const venvPath = getVenvPath()
    const uvicorn = platform.venvBin(venvPath, 'uvicorn')
    const wikiSrc = getWikiSrcPath()

    // Kill any stale process holding the port (e.g. from a previous crashed session)
    await killProcessOnPort(port)

    // Build env vars from config
    const env: NodeJS.ProcessEnv = {
      ...process.env,
      ...configToEnv(config),
      PYTHONPATH: wikiSrc,
      PYTHONUNBUFFERED: '1',
    }

    this._setState({ status: 'starting', port })

    this.proc = cp.spawn(
      uvicorn,
      ['wiki.main:app', '--host', '127.0.0.1', '--port', String(port), '--no-access-log'],
      {
        cwd: wikiSrc,
        env,
        stdio: ['ignore', 'pipe', 'pipe'],
        // Use shell: false — uvicorn is a full absolute path so there is no need
        // to go through cmd.exe; using shell: true would split paths with spaces.
        shell: false,
      }
    )

    this.proc.stdout?.on('data', (d: Buffer) => {
      const line = d.toString().trim()
      if (line) this.emit('log', { level: 'info', message: line })
    })

    // Collect stderr to display when the server crashes
    let stderrBuf = ''
    this.proc.stderr?.on('data', (d: Buffer) => {
      const line = d.toString().trim()
      if (line) {
        this.emit('log', { level: 'warn', message: line })
        stderrBuf += line + '\n'
        if (stderrBuf.length > 3000) stderrBuf = stderrBuf.slice(-3000)
      }
    })

    this.proc.on('exit', (code, signal) => {
      this.proc = null
      if (this.state.status === 'running') {
        // Crashed unexpectedly — only report when server was previously running,
        // not during startup (where start() will throw its own error).
        this._setState({
          status: 'error',
          port,
          error: `Server exited unexpectedly (code=${code} signal=${signal})`,
        })
        this.emit('crashed')
      }
    })

    this.proc.on('error', (err) => {
      this._setState({ status: 'error', port, error: err.message })
    })

    // Wait for server to be actually ready
    await this._waitReady(port, 30_000, () => stderrBuf)
    this._setState({ status: 'running', port, pid: this.proc?.pid })
  }

  stop(): Promise<void> {
    if (!this.proc) return Promise.resolve()
    this._setState({ status: 'stopped', port: this.state.port })

    return new Promise<void>((resolve) => {
      const proc = this.proc!
      this.proc = null

      // Wait for the process to actually exit so the port is free
      // before the caller starts a new server on the same port.
      proc.once('close', () => resolve())

      if (process.platform === 'win32') {
        // taskkill /f guarantees the process is gone synchronously;
        // 'close' will still fire, just resolve once it does.
        cp.spawnSync('taskkill', ['/pid', String(proc.pid), '/f', '/t'])
      } else {
        proc.kill('SIGTERM')
        // Safety: force-kill after 5 s if SIGTERM was ignored
        const forceKill = setTimeout(() => proc.kill('SIGKILL'), 5000)
        proc.once('close', () => clearTimeout(forceKill))
      }
    })
  }

  private _setState(state: ServerState): void {
    this.state = state
    this.emit('state', state)
  }

  /** Poll /health until ready, timeout, or process exits early */
  private _waitReady(port: number, timeoutMs: number, getStderr?: () => string): Promise<void> {
    return new Promise((resolve, reject) => {
      let settled = false
      const done = (err?: Error) => {
        if (settled) return
        settled = true
        clearTimeout(deadlineTimer)
        if (err) reject(err)
        else resolve()
      }

      // Fail immediately if server process exits before becoming ready
      const onExit = (code: number | null, signal: string | null) => {
        const stderr = getStderr?.() ?? ''
        const detail = stderr
          ? `\n\nServer log:\n${stderr.slice(-800)}`
          : `(exit code=${code} signal=${signal})`
        done(new Error(`Server process crashed before becoming ready.${detail}`))
      }
      this.proc?.once('exit', onExit)

      const deadlineTimer = setTimeout(() => {
        this.proc?.removeListener('exit', onExit)
        done(new Error(`Server failed to start after ${timeoutMs / 1000}s`))
      }, timeoutMs)

      const check = () => {
        if (settled) return
        const req = http.get(`http://127.0.0.1:${port}/health`, (res) => {
          if (res.statusCode === 200) {
            this.proc?.removeListener('exit', onExit)
            done()
          } else setTimeout(check, 500)
        })
        req.on('error', () => setTimeout(check, 500))
        req.setTimeout(1000, () => { req.destroy(); setTimeout(check, 500) })
      }
      setTimeout(check, 800) // initial delay
    })
  }
}

// ── Config → env vars ─────────────────────────────────────────────────────────

function configToEnv(config: AppConfig): NodeJS.ProcessEnv {
  const { llm, search_api } = config

  // Base env — generic vars consumed by wiki Python backend
  const env: NodeJS.ProcessEnv = {
    WIKI_LLM_PROVIDER:    llm.provider,
    WIKI_LLM_MODEL:       llm.model,
    WIKI_LLM_BASE_URL:    llm.base_url,
    WIKI_LLM_ACCOUNT:     llm.account ?? '',
    WIKI_LLM_TEMPERATURE: String(llm.temperature),
    WIKI_LLM_MAX_TOKENS:  String(llm.max_tokens),
    WIKI_SEARCH_PROVIDER: search_api.provider,
    WIKI_SEARCH_API_KEY:  search_api.api_key,
    WIKI_SERVER_PORT:     String(config.server_port),
  }

  // Provider-specific env vars expected directly by each Python provider
  switch (llm.provider) {
    case 'copilot':
      // Python CopilotProvider reads COPILOT_GITHUB_TOKEN
      env.COPILOT_GITHUB_TOKEN = llm.api_key
      if (llm.account) {
        const key = `COPILOT_GITHUB_TOKEN_${llm.account.toUpperCase()}`
        env[key] = llm.api_key
      }
      break

    case 'openai':
      env.OPENAI_API_KEY  = llm.api_key
      if (llm.base_url) env.OPENAI_BASE_URL = llm.base_url
      break

    case 'anthropic':
      env.ANTHROPIC_API_KEY = llm.api_key
      break

    case 'ollama':
      env.OLLAMA_BASE_URL = llm.base_url || 'http://localhost:11434/v1'
      break

    case 'custom':
      env.CUSTOM_LLM_API_KEY  = llm.api_key
      env.CUSTOM_LLM_BASE_URL = llm.base_url
      break
  }

  // Tavily search
  if (search_api.provider === 'tavily' && search_api.api_key) {
    env.TAVILY_API_KEY = search_api.api_key
  }

  // External converter (docling / markitdown)
  if (config.converter) {
    env.WIKI_CONVERTER_ENABLED = String(config.converter.enabled)
    env.WIKI_CONVERTER_TOOL    = config.converter.tool
    env.WIKI_CONVERTER_FORMATS = (config.converter.formats ?? []).join(',')
  }

  // Embedding (vector RAG)
  if (config.embedding) {
    env.WIKI_EMBEDDING_ENABLED  = String(config.embedding.enabled)
    env.WIKI_EMBEDDING_ENDPOINT = config.embedding.endpoint ?? ''
    env.WIKI_EMBEDDING_API_KEY  = config.embedding.api_key ?? ''
    env.WIKI_EMBEDDING_MODEL    = config.embedding.model ?? ''
  }

  return env
}

// ── Port cleanup helper ───────────────────────────────────────────────────────

/**
 * Kill any process currently listening on `port` so the server can bind.
 * Silently ignores errors (port may already be free).
 */
function killProcessOnPort(port: number): Promise<void> {
  return new Promise<void>((resolve) => {
    if (process.platform === 'win32') {
      // Windows: find PID via netstat, then taskkill
      const result = cp.spawnSync('netstat', ['-ano'], { encoding: 'utf8' })
      const lines = (result.stdout ?? '').split('\n')
      const pids = new Set<string>()
      for (const line of lines) {
        if (line.includes(`:${port}`) && line.includes('LISTENING')) {
          const parts = line.trim().split(/\s+/)
          const pid = parts[parts.length - 1]
          if (pid && /^\d+$/.test(pid) && pid !== '0') pids.add(pid)
        }
      }
      for (const pid of pids) {
        cp.spawnSync('taskkill', ['/pid', pid, '/f', '/t'])
      }
      setTimeout(resolve, 300)
    } else {
      // macOS / Linux: lsof -ti tcp:<port> gives PIDs, then kill -9
      const lsof = cp.spawn('lsof', ['-ti', `tcp:${port}`])
      let pids = ''
      lsof.stdout?.on('data', (d: Buffer) => { pids += d.toString() })
      lsof.on('close', () => {
        const pidList = pids.trim().split('\n').filter(p => /^\d+$/.test(p.trim()))
        if (pidList.length === 0) return resolve()
        // kill -9 all found PIDs
        cp.spawn('kill', ['-9', ...pidList])
        // Give OS a moment to release the port
        setTimeout(resolve, 500)
      })
      lsof.on('error', () => resolve()) // lsof not available — skip
    }
  })
}
