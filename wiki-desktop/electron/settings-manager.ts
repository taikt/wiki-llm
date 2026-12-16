/**
 * SettingsManager — reads/writes LLM config for the Wiki desktop app.
 * Config stored at ~/Library/Application Support/Wiki/config.json
 */
import * as fs from 'fs'
import * as path from 'path'
import { app } from 'electron'

export type LLMProvider = 'copilot' | 'openai' | 'anthropic' | 'ollama' | 'custom'

export interface AppConfig {
  llm: {
    provider: LLMProvider
    api_key: string
    model: string
    base_url: string
    account: string      // Copilot account name
    temperature: number
    max_tokens: number
  }
  search_api: {
    provider: 'tavily' | 'none'
    api_key: string
  }
  converter: {
    enabled: boolean
    tool: 'docling' | 'markitdown' | string
    formats: string[]
  }
  embedding: {
    enabled: boolean
    endpoint: string
    api_key: string
    model: string
  }
  server_port: number
}

const DEFAULT_CONFIG: AppConfig = {
  llm: {
    provider: 'copilot',
    api_key: '',
    model: 'gpt-4o',
    base_url: '',
    account: '',
    temperature: 0.0,
    max_tokens: 8192,
  },
  search_api: { provider: 'none', api_key: '' },
  embedding: {
    enabled: false,
    endpoint: 'http://127.0.0.1:1234/v1/embeddings',
    api_key: '',
    model: 'text-embedding-3-small',
  },
  converter: {
    enabled: false,
    tool: 'docling',
    formats: ['pdf', 'docx', 'pptx', 'xlsx', 'xls', 'html', 'htm', 'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'webp'],
  },
  server_port: 8765,
}

export class SettingsManager {
  private configPath: string

  constructor() {
    const userData = app.getPath('userData')
    fs.mkdirSync(userData, { recursive: true })
    this.configPath = path.join(userData, 'config.json')
  }

  getConfigPath(): string {
    return this.configPath
  }

  load(): AppConfig {
    if (!fs.existsSync(this.configPath)) {
      this.save(DEFAULT_CONFIG)
      return DEFAULT_CONFIG
    }
    try {
      const raw = fs.readFileSync(this.configPath, 'utf-8')
      const parsed = JSON.parse(raw)
      // Merge with defaults for forward-compat
      return {
        ...DEFAULT_CONFIG,
        ...parsed,
        llm: { ...DEFAULT_CONFIG.llm, ...(parsed.llm ?? {}) },
        search_api: { ...DEFAULT_CONFIG.search_api, ...(parsed.search_api ?? {}) },
        converter: { ...DEFAULT_CONFIG.converter, ...(parsed.converter ?? {}) },
        embedding: { ...DEFAULT_CONFIG.embedding, ...(parsed.embedding ?? {}) },
      }
    } catch {
      return DEFAULT_CONFIG
    }
  }

  save(config: AppConfig): void {
    fs.writeFileSync(this.configPath, JSON.stringify(config, null, 2), 'utf-8')
  }

  /** Convert AppConfig → env vars for Python server */
  toEnv(config: AppConfig): NodeJS.ProcessEnv {
    const llm = config.llm
    return {
      WIKI_LLM_PROVIDER: llm.provider,
      WIKI_LLM_API_KEY: llm.api_key,
      WIKI_LLM_MODEL: llm.model,
      WIKI_LLM_BASE_URL: llm.base_url,
      WIKI_LLM_ACCOUNT: llm.account,
      WIKI_LLM_TEMPERATURE: String(llm.temperature),
      WIKI_LLM_MAX_TOKENS: String(llm.max_tokens),
      WIKI_SEARCH_PROVIDER: config.search_api.provider,
      WIKI_SEARCH_API_KEY: config.search_api.api_key,
      WIKI_CONVERTER_ENABLED: String(config.converter.enabled),
      WIKI_CONVERTER_TOOL: config.converter.tool,
      WIKI_CONVERTER_FORMATS: config.converter.formats.join(','),
      WIKI_EMBEDDING_ENABLED: String(config.embedding?.enabled ?? false),
      WIKI_EMBEDDING_ENDPOINT: config.embedding?.endpoint ?? '',
      WIKI_EMBEDDING_API_KEY: config.embedding?.api_key ?? '',
      WIKI_EMBEDDING_MODEL: config.embedding?.model ?? '',
      WIKI_SERVER_PORT: String(config.server_port),
    }
  }

  /** Auto-detect Copilot token from VSCode/GitHub CLI */
  detectCopilotToken(): string {
    const home = process.env.HOME ?? process.env.USERPROFILE ?? ''
    const appData = process.env.APPDATA ?? ''
    const localAppData = process.env.LOCALAPPDATA ?? ''

    // ── 1. hosts.json (GitHub Copilot CLI — macOS/Linux/Windows) ─────────────
    const hostsJsonCandidates = [
      // macOS — GitHub Copilot CLI
      path.join(home, 'Library', 'Application Support', 'github-copilot', 'hosts.json'),
      // macOS/Linux — GitHub Copilot CLI alt path
      path.join(home, '.config', 'github-copilot', 'hosts.json'),
      // Windows — GitHub Copilot CLI (APPDATA)
      path.join(appData, 'GitHub Copilot', 'hosts.json'),
      path.join(appData, 'github-copilot', 'hosts.json'),
      // Windows — GitHub Copilot CLI (LOCALAPPDATA)
      path.join(localAppData, 'GitHub Copilot', 'hosts.json'),
    ]

    for (const p of hostsJsonCandidates) {
      try {
        if (!fs.existsSync(p)) continue
        const data = JSON.parse(fs.readFileSync(p, 'utf-8'))
        const entry = data['github.com'] ?? data[Object.keys(data)[0]]
        if (entry?.oauth_token) return entry.oauth_token as string
      } catch { /* continue */ }
    }

    // ── 2. VSCode extension globalStorage (Windows — Copilot extension) ──────
    // On Windows, the Copilot VSCode extension stores the GitHub token in
    // globalStorage JSON files (not in Windows Credential Manager for all versions).
    if (process.platform === 'win32') {
      const vscodeStorageBases = [
        path.join(appData, 'Code', 'User', 'globalStorage'),
        path.join(appData, 'Code - Insiders', 'User', 'globalStorage'),
      ]
      const copilotExtDirs = ['github.copilot', 'github.copilot-nightly']
      for (const base of vscodeStorageBases) {
        for (const extDir of copilotExtDirs) {
          const storageDir = path.join(base, extDir)
          if (!fs.existsSync(storageDir)) continue
          // Check common file names used by Copilot extension
          for (const fname of ['session.json', 'token.json', 'hosts.json']) {
            try {
              const fpath = path.join(storageDir, fname)
              if (!fs.existsSync(fpath)) continue
              const data = JSON.parse(fs.readFileSync(fpath, 'utf-8'))
              // Different formats used across versions
              const token =
                data?.['github.com']?.oauth_token ??
                data?.oauth_token ??
                data?.token ??
                data?.accessToken
              if (token && typeof token === 'string' && token.startsWith('gh')) return token
            } catch { /* continue */ }
          }
        }
      }
    }

    // ── 3. gh auth token CLI (works if GitHub CLI is installed) ──────────────
    try {
      const { execSync } = require('child_process')
      const token = execSync('gh auth token', { encoding: 'utf-8', timeout: 3000 }).trim()
      if (token && token.startsWith('gh')) return token
    } catch { /* gh not installed or not authenticated */ }

    return ''
  }
}
