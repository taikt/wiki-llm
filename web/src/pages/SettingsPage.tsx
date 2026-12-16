import { useState, useEffect, useRef } from 'react'
import { ArrowLeft } from 'lucide-react'
import { useWikiStore } from '../store/useWikiStore'
import { api } from '../api/client'
import type { LLMConfig } from '../store/useWikiStore'

type NavSection = 'llm' | 'search' | 'converter' | 'embedding' | 'advanced' | 'appearance' | 'vault' | 'server'

// Electron bridge (only available in wiki-desktop)
type WikiDesktop = {
  loadSettings: () => Promise<any>
  saveSettings: (cfg: any) => Promise<{ ok: boolean }>
  detectCopilotToken: () => Promise<string | null>
  loginCopilotDeviceCode: () => Promise<{ token: string } | null>
  onCopilotDeviceCode: (cb: (d: { userCode: string; verificationUri: string }) => void) => void
  installConverter: (tool: string) => Promise<{ ok: boolean }>
  onConverterInstallLog: (cb: (line: string) => void) => void
}
const desktop = (): WikiDesktop | undefined => (window as any).wikiDesktop

// ── Provider definitions ───────────────────────────────────────────────────
const PROVIDERS = [
  { id: 'copilot',   label: 'GitHub Copilot' },
  { id: 'openai',    label: 'OpenAI' },
  { id: 'anthropic', label: 'Anthropic' },
  { id: 'ollama',    label: 'Ollama' },
  { id: 'custom',    label: 'Custom' },
]

const COPILOT_MODELS = ['gpt-4.1', 'gpt-4o', 'claude-sonnet-4-5', 'claude-opus-4-5', 'o3-mini', 'o4-mini']
const OPENAI_MODELS  = ['gpt-4.1', 'gpt-4o', 'gpt-4o-mini', 'o3-mini', 'o4-mini']
const ANTHROPIC_MODELS = ['claude-opus-4-5', 'claude-sonnet-4-5', 'claude-3-5-haiku-20241022']

export default function SettingsPage() {
  const {
    llmProvider, setLlmProvider,
    llmConfig, setLlmConfig,
    activeProject, theme, toggleTheme,
    converterEnabled, setConverterEnabled,
    converterTool, setConverterTool,
    converterFormats, setConverterFormats,
    searchProvider, setSearchProvider,
    searchApiKey, setSearchApiKey,
    embeddingEnabled, setEmbeddingEnabled,
    embeddingProvider, setEmbeddingProvider,
    embeddingEndpoint, setEmbeddingEndpoint,
    embeddingApiKey, setEmbeddingApiKey,
    embeddingModel, setEmbeddingModel,
    embeddingLocalModel, setEmbeddingLocalModel,
    embeddingLocalModelPath, setEmbeddingLocalModelPath,
    temperature, setTemperature,
    maxTokens, setMaxTokens,
  } = useWikiStore()

  const [section, setSection] = useState<NavSection>('llm')
  const [saveMsg, setSaveMsg] = useState('')
  const isElectron = !!desktop()

  // ── Load config from server when the active vault changes ──────────────────────
  useEffect(() => {
    if (!activeProject || isElectron) return
    api.projects.getConfig(activeProject.id).then((cfg: any) => {
      const llm = cfg?.llm ?? {}
      const provider = llm.provider ?? 'copilot'
      setLlmProvider(provider)
      // Populate the correct key per provider
      const key = llm.api_key ?? ''
      const model = llm.model ?? ''
      const baseUrl = llm.base_url ?? ''
      const account = llm.account ?? ''
      if (provider === 'copilot')    setLlmConfig({ copilotToken: key, copilotModel: model || 'gpt-4.1', copilotAccount: account })
      else if (provider === 'openai')   setLlmConfig({ openaiKey: key, openaiModel: model || 'gpt-4o', openaiBaseUrl: baseUrl })
      else if (provider === 'anthropic') setLlmConfig({ anthropicKey: key, anthropicModel: model || 'claude-sonnet-4-5' })
      else if (provider === 'ollama')    setLlmConfig({ ollamaModel: model, ollamaBaseUrl: baseUrl || 'http://localhost:11434/v1' })
      else if (provider === 'custom')    setLlmConfig({ customKey: key, customModel: model, customBaseUrl: baseUrl })
      if (llm.temperature !== undefined) setTemperature(llm.temperature)
      if (llm.max_tokens !== undefined)  setMaxTokens(llm.max_tokens)
      // Converter
      const conv = cfg?.converter ?? {}
      if (conv.enabled !== undefined) setConverterEnabled(conv.enabled)
      if (conv.tool)     setConverterTool(conv.tool)
      if (conv.formats)  setConverterFormats(Array.isArray(conv.formats) ? conv.formats.join(',') : conv.formats)
      // Embedding
      const emb = cfg?.embedding ?? {}
      if (emb.enabled !== undefined)   setEmbeddingEnabled(emb.enabled)
      if (emb.provider)                setEmbeddingProvider(emb.provider)
      if (emb.endpoint)                setEmbeddingEndpoint(emb.endpoint)
      if (emb.api_key !== undefined)   setEmbeddingApiKey(emb.api_key)
      if (emb.model)                   setEmbeddingModel(emb.model)
      if (emb.local_model)             setEmbeddingLocalModel(emb.local_model)
      if (emb.local_model_path !== undefined) setEmbeddingLocalModelPath(emb.local_model_path)
      // Search
      const sa = cfg?.search_api ?? {}
      if (sa.provider) setSearchProvider(sa.provider)
      if (sa.api_key !== undefined) setSearchApiKey(sa.api_key)
    }).catch(() => { /* ignore — use localStorage fallback */ })
  }, [activeProject?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  // ── Web save (browser version) ───────────────────────────────────────────
  async function saveToServer() {
    if (!activeProject) {
      setSaveMsg('✗ No active project')
      setTimeout(() => setSaveMsg(''), 3000)
      return
    }
    const keyMap: Record<string, string> = {
      copilot: cfg.copilotToken,
      openai: cfg.openaiKey, anthropic: cfg.anthropicKey,
      ollama: '', custom: cfg.customKey,
    }
    const modelMap: Record<string, string> = {
      copilot: cfg.copilotModel,
      openai: cfg.openaiModel, anthropic: cfg.anthropicModel,
      ollama: cfg.ollamaModel, custom: cfg.customModel,
    }
    const urlMap: Record<string, string> = {
      ollama: cfg.ollamaBaseUrl,
      openai: cfg.openaiBaseUrl, custom: cfg.customBaseUrl,
      copilot: '', anthropic: '',
    }
    try {
      await api.projects.saveConfig(activeProject.id, {
        llm: {
          provider: llmProvider,
          api_key: keyMap[llmProvider] ?? '',
          model: modelMap[llmProvider] ?? '',
          base_url: urlMap[llmProvider] ?? '',
          account: cfg.copilotAccount || undefined,
          temperature,
          max_tokens: maxTokens,
        },
        search_api: { provider: searchProvider, api_key: searchApiKey },
        converter: {
          enabled: converterEnabled,
          tool: converterTool,
          formats: converterFormats.split(',').map((s) => s.trim()).filter(Boolean),
        },
        embedding: {
          enabled: embeddingEnabled,
          provider: embeddingProvider,
          endpoint: embeddingEndpoint,
          api_key: embeddingApiKey,
          model: embeddingModel,
          local_model: embeddingLocalModel,
          local_model_path: embeddingLocalModelPath,
        },
      })
      setSaveMsg('✓ Saved')
    } catch (e: any) {
      setSaveMsg(`✗ ${e?.message ?? 'Save failed'}`)
    }
    setTimeout(() => setSaveMsg(''), 3000)
  }

  // Copilot device code state (Electron only)
  const [deviceCodeBox, setDeviceCodeBox] = useState<{ userCode: string; verificationUri: string } | null>(null)
  const [copilotLoginStatus, setCopilotLoginStatus] = useState('')
  const [isLoggingIn, setIsLoggingIn] = useState(false)

  // Converter install state (Electron only)
  const [installLog, setInstallLog] = useState('')
  const [installStatus, setInstallStatus] = useState('')
  const installLogRef = useRef<HTMLPreElement>(null)

  // Embedding (sentence-transformers) install state
  const [embInstallLog, setEmbInstallLog] = useState('')
  const [embInstallStatus, setEmbInstallStatus] = useState('')
  const embInstallLogRef = useRef<HTMLPreElement>(null)
  const embInstallAbortRef = useRef<(() => void) | null>(null)

  // Register Electron listeners once
  useEffect(() => {
    const d = desktop()
    if (!d) return
    d.onCopilotDeviceCode(({ userCode, verificationUri }) => {
      setDeviceCodeBox({ userCode, verificationUri })
      setCopilotLoginStatus('Waiting for authorization…')
    })
    d.onConverterInstallLog((line) => {
      setInstallLog((prev) => prev + line + '\n')
      setTimeout(() => {
        if (installLogRef.current) {
          installLogRef.current.scrollTop = installLogRef.current.scrollHeight
        }
      }, 0)
    })
  }, [])

  const set = (patch: Partial<LLMConfig>) => setLlmConfig(patch)
  const cfg = llmConfig

  // ── Electron save ────────────────────────────────────────────────────────
  async function saveToElectron() {
    const d = desktop()
    if (!d) return
    const getKeyForProvider = (): string => {
      const map: Record<string, string> = {
        copilot: cfg.copilotToken,
        openai: cfg.openaiKey,
        anthropic: cfg.anthropicKey,
        ollama: '',
        custom: cfg.customKey,
      }
      return map[llmProvider] ?? ''
    }
    const getModelForProvider = (): string => {
      const map: Record<string, string> = {
        copilot: cfg.copilotModel,
        openai: cfg.openaiModel,
        anthropic: cfg.anthropicModel,
        ollama: cfg.ollamaModel,
        custom: cfg.customModel,
      }
      return map[llmProvider] ?? ''
    }
    const getBaseUrlForProvider = (): string => {
      const map: Record<string, string> = {
        ollama: cfg.ollamaBaseUrl,
        openai: cfg.openaiBaseUrl,
        custom: cfg.customBaseUrl,
        copilot: '', anthropic: '',
      }
      return map[llmProvider] ?? ''
    }

    const config = {
      llm: {
        provider: llmProvider,
        api_key: getKeyForProvider(),
        model: getModelForProvider(),
        base_url: getBaseUrlForProvider(),
        account: cfg.copilotAccount,
        temperature,
        max_tokens: maxTokens,
      },
      search_api: { provider: searchProvider, api_key: searchApiKey },
      converter: {
        enabled: converterEnabled,
        tool: converterTool,
        formats: converterFormats.split(',').map((s) => s.trim()).filter(Boolean),
      },
      embedding: {
        enabled: embeddingEnabled,
        provider: embeddingProvider,
        endpoint: embeddingEndpoint,
        api_key: embeddingApiKey,
        model: embeddingModel,
        local_model: embeddingLocalModel,
        local_model_path: embeddingLocalModelPath,
      },
    }
    const result = await d.saveSettings(config)
    setSaveMsg(result.ok ? '✓ Saved & server restarted' : '✗ Save failed')
    setTimeout(() => setSaveMsg(''), 3000)
  }

  // ── Copilot detect / device-code (Electron only) ──────────────────────
  async function detectCopilotToken() {
    const d = desktop()
    let token: string | undefined
    if (d) {
      // Electron: use IPC (reads from OS credential store / hosts.json)
      token = await d.detectCopilotToken() ?? undefined
    } else {
      // Web: ask the Python backend to read from filesystem
      try {
        const res = await api.system.detectCopilotToken()
        token = res.token
      } catch {
        token = undefined
      }
    }
    if (token) {
      set({ copilotToken: token })
      setCopilotLoginStatus('✓ Token detected!')
      setTimeout(() => setCopilotLoginStatus(''), 3000)
    } else {
      setCopilotLoginStatus('✗ No token found. Use Login with GitHub.')
      setTimeout(() => setCopilotLoginStatus(''), 4000)
    }
  }

  async function loginCopilotDeviceCode() {
    if (isLoggingIn) return
    setIsLoggingIn(true)
    setDeviceCodeBox(null)
    setCopilotLoginStatus('')
    const d = desktop()
    if (d) {
      // Electron: use IPC
      try {
        const res = await d.loginCopilotDeviceCode()
        if (res?.token) {
          set({ copilotToken: res.token })
          setCopilotLoginStatus('✓ Token acquired!')
          setDeviceCodeBox(null)
        }
      } catch {
        setCopilotLoginStatus('✗ Login failed.')
      } finally {
        setIsLoggingIn(false)
      }
    } else {
      // Web: mirrors desktop — start flow, show code, then await ONE long-poll request
      try {
        const flow = await api.system.startCopilotDeviceCode()
        setDeviceCodeBox({ userCode: flow.user_code, verificationUri: flow.verification_uri })
        setCopilotLoginStatus('Waiting for authorization…')
        // Single long-poll: backend loops internally until GitHub returns the token
        const res = await api.system.awaitCopilotDeviceCode(flow.device_code)
        if (res.token) {
          set({ copilotToken: res.token })
          setCopilotLoginStatus('✓ Token acquired!')
          setDeviceCodeBox(null)
        }
      } catch (e: any) {
        const msg = e?.message ?? ''
        if (msg.includes('409') || msg.includes('Superseded') || msg.includes('superseded')) {
          // Silently ignore — this session was cancelled by a newer one
        } else if (msg.includes('408') || msg.includes('expired')) {
          setCopilotLoginStatus('✗ Device code expired. Please try again.')
        } else if (msg.includes('400') || msg.includes('cancelled')) {
          setCopilotLoginStatus('✗ Login cancelled.')
        } else {
          setCopilotLoginStatus(`✗ ${msg || 'Login failed.'}`)
        }
        setDeviceCodeBox(null)
      } finally {
        setIsLoggingIn(false)
      }
    }
  }

  // ── Converter install (Electron or web) ───────────────────────────────
  const installAbortRef = useRef<(() => void) | null>(null)
  function installConverter() {
    setInstallLog('')
    setInstallStatus(`Installing ${converterTool}…`)
    installAbortRef.current?.()  // cancel previous if any
    const d = desktop()
    if (d) {
      // Electron: use IPC
      d.installConverter(converterTool)
        .then((res) => setInstallStatus(res?.ok ? '✓ Installed!' : '✗ Failed'))
        .catch(() => setInstallStatus('✗ Error'))
    } else {
      // Web: stream via API
      installAbortRef.current = api.system.installConverter(
        converterTool,
        (line) => {
          setInstallLog((prev) => prev + line + '\n')
          setTimeout(() => {
            if (installLogRef.current)
              installLogRef.current.scrollTop = installLogRef.current.scrollHeight
          }, 0)
        },
        (ok) => setInstallStatus(ok ? '✓ Installed!' : '✗ Failed'),
      )
    }
  }

  // ── Embedding (sentence-transformers) install ─────────────────────────
  function installEmbedding() {
    setEmbInstallLog('')
    setEmbInstallStatus('Installing sentence-transformers…')
    embInstallAbortRef.current?.()
    const d = desktop()
    if (d) {
      d.installConverter('sentence-transformers')
        .then((res) => setEmbInstallStatus(res?.ok ? '✓ Installed!' : '✗ Failed'))
        .catch(() => setEmbInstallStatus('✗ Error'))
    } else {
      embInstallAbortRef.current = api.system.installConverter(
        'sentence-transformers',
        (line) => {
          setEmbInstallLog((prev) => prev + line + '\n')
          setTimeout(() => {
            if (embInstallLogRef.current)
              embInstallLogRef.current.scrollTop = embInstallLogRef.current.scrollHeight
          }, 0)
        },
        (ok) => setEmbInstallStatus(ok ? '✓ Installed!' : '✗ Failed'),
      )
    }
  }

  // ── Nav items ────────────────────────────────────────────────────────────
  const navItems: [NavSection, string][] = [
    ['llm', 'LLM Provider'],
    ['search', 'Search API'],
    ['converter', 'Converter'],
    ['embedding', 'Embedding'],
    ['advanced', 'Advanced'],
    ['appearance', 'Appearance'],
    ['vault', 'Vault'],
    ...(isElectron ? [['server', 'Server'] as [NavSection, string]] : []),
  ]

  return (
    <div className="flex h-full relative" style={{ background: 'var(--bg-base)', color: 'var(--fg)' }}>

      {/* ── Left sidebar nav ── */}
      <nav
        className="w-44 flex-shrink-0 border-r flex flex-col py-4 gap-1"
        style={{ background: 'var(--bg-panel)', borderColor: 'var(--border)' }}
      >
        <button
          onClick={() => useWikiStore.getState().setActiveTab('chat')}
          className="flex items-center gap-1.5 px-4 pb-2 text-xs transition-colors hover:text-[var(--fg)]"
          style={{ color: 'var(--fg-subtle)' }}
        >
          <ArrowLeft size={12} /> Back
        </button>
        <p className="px-4 pb-2 text-[11px] font-semibold uppercase tracking-wide" style={{ color: 'var(--fg-subtle)' }}>
          Settings
        </p>
        {navItems.map(([id, label]) => (
          <button
            key={id}
            onClick={() => setSection(id)}
            className="w-full text-left px-4 py-1.5 text-sm transition-colors"
            style={{
              background: section === id ? 'var(--bg-active)' : 'transparent',
              color: section === id ? 'var(--accent-fg, #c9b8ff)' : 'var(--fg-muted)',
              borderLeft: `3px solid ${section === id ? 'var(--accent)' : 'transparent'}`,
            }}
          >
            {label}
          </button>
        ))}
      </nav>

      {/* ── Main content ── */}
      <div className="flex-1 overflow-y-auto px-8 py-6">

        {/* ══════════════ LLM Provider ══════════════ */}
        {section === 'llm' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>LLM Provider</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Select an AI provider and enter your API key. The selected provider will be used for chat.
            </p>

            {/* Provider tabs */}
            <div className="flex flex-wrap gap-1.5 mb-6">
              {PROVIDERS.map((p) => (
                <button
                  key={p.id}
                  onClick={() => setLlmProvider(p.id)}
                  className="px-3 py-1.5 rounded text-xs font-medium border transition-all"
                  style={
                    llmProvider === p.id
                      ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
                      : { background: 'var(--bg-item)', color: 'var(--fg-muted)', borderColor: 'var(--border)' }
                  }
                >
                  {p.label}
                </button>
              ))}
            </div>

            {/* ── Copilot panel ── */}
            {llmProvider === 'copilot' && (
              <div className="flex flex-col gap-4">
                <Callout>
                  Wiki uses a GitHub OAuth token to authenticate with the Copilot API. The token is stored locally and never sent to a server.
                  <br />Requires: <strong>GitHub Copilot Individual/Business</strong> must be active.
                </Callout>

                <Field label="GitHub Token">
                  <PasswordInput
                    value={cfg.copilotToken}
                    onChange={(v) => set({ copilotToken: v })}
                    placeholder="ghp_xxxxxxxxxxxxxxxxxxxx or ghu_..."
                  />
                  <p className="text-[11px] mt-1" style={{ color: 'var(--fg-subtle)' }}>
                    Get token at: GitHub → Settings → Developer settings → Personal access tokens
                  </p>
                </Field>

                <Field label="Account (optional)">
                  <TextInput
                    value={cfg.copilotAccount}
                    onChange={(v) => set({ copilotAccount: v })}
                    placeholder="GitHub username (when using multiple accounts)"
                  />
                </Field>

                <Field label="Model">
                  <SelectInput
                    value={cfg.copilotModel}
                    onChange={(v) => set({ copilotModel: v })}
                    options={COPILOT_MODELS}
                  />
                </Field>

                {/* Detect + device code — available on web and desktop */}
                <div className="flex flex-col gap-3 pt-2">
                    <div className="flex gap-2">
                      <button
                        onClick={detectCopilotToken}
                        className="px-3 py-1.5 text-xs rounded border transition-colors"
                        style={{ borderColor: 'var(--border)', color: 'var(--fg-muted)', background: 'var(--bg-item)' }}
                      >
                        🔍 Auto-detect token
                      </button>
                      <button
                        onClick={loginCopilotDeviceCode}
                        disabled={isLoggingIn}
                        className="px-3 py-1.5 text-xs rounded border transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                        style={{ borderColor: 'var(--accent)', color: 'var(--accent)', background: 'var(--bg-item)' }}
                      >
                        {isLoggingIn ? '⏳ Waiting…' : '🔑 Login with GitHub (Device Code)'}
                      </button>
                    </div>
                    {deviceCodeBox && (
                      <div className="rounded p-3 text-xs flex flex-col gap-1.5"
                        style={{ background: 'color-mix(in srgb, var(--accent) 10%, transparent)', border: '1px solid color-mix(in srgb, var(--accent) 30%, transparent)' }}>
                        <p>Visit: <a href={deviceCodeBox.verificationUri} target="_blank" rel="noreferrer" className="underline">{deviceCodeBox.verificationUri}</a></p>
                        <p>Enter code: <strong className="font-mono text-[13px]">{deviceCodeBox.userCode}</strong></p>
                      </div>
                    )}
                    {copilotLoginStatus && (
                      <p className="text-xs" style={{ color: copilotLoginStatus.startsWith('✓') ? '#4caf50' : 'var(--fg-subtle)' }}>
                        {copilotLoginStatus}
                      </p>
                    )}
                  </div>
              </div>
            )}

            {/* ── OpenAI panel ── */}
            {llmProvider === 'openai' && (
              <div className="flex flex-col gap-4">
                <Field label="API Key">
                  <PasswordInput value={cfg.openaiKey} onChange={(v) => set({ openaiKey: v })} placeholder="sk-..." />
                </Field>
                <Field label="Model">
                  <SelectInput value={cfg.openaiModel} onChange={(v) => set({ openaiModel: v })} options={OPENAI_MODELS} />
                </Field>
                <Field label="Base URL (optional)">
                  <TextInput value={cfg.openaiBaseUrl} onChange={(v) => set({ openaiBaseUrl: v })} placeholder="https://api.openai.com/v1" />
                  <Hint>Leave blank to use the official OpenAI API.</Hint>
                </Field>
              </div>
            )}

            {/* ── Anthropic panel ── */}
            {llmProvider === 'anthropic' && (
              <div className="flex flex-col gap-4">
                <Field label="API Key">
                  <PasswordInput value={cfg.anthropicKey} onChange={(v) => set({ anthropicKey: v })} placeholder="sk-ant-..." />
                </Field>
                <Field label="Model">
                  <SelectInput value={cfg.anthropicModel} onChange={(v) => set({ anthropicModel: v })} options={ANTHROPIC_MODELS} />
                </Field>
              </div>
            )}

            {/* ── Ollama panel ── */}
            {llmProvider === 'ollama' && (
              <div className="flex flex-col gap-4">
                <Callout>
                  Ollama runs locally — no API key needed. Install Ollama and pull a model first.
                </Callout>
                <Field label="Base URL">
                  <TextInput value={cfg.ollamaBaseUrl} onChange={(v) => set({ ollamaBaseUrl: v })} placeholder="http://localhost:11434/v1" />
                </Field>
                <Field label="Model">
                  <TextInput value={cfg.ollamaModel} onChange={(v) => set({ ollamaModel: v })} placeholder="llama3.2, qwen2.5, mistral..." />
                </Field>
              </div>
            )}

            {/* ── Custom panel ── */}
            {llmProvider === 'custom' && (
              <div className="flex flex-col gap-4">
                <Callout>
                  Any OpenAI-compatible endpoint (Azure, Together AI, Groq, …).
                </Callout>
                <Field label="Base URL">
                  <TextInput value={cfg.customBaseUrl} onChange={(v) => set({ customBaseUrl: v })} placeholder="https://your-endpoint/v1" />
                </Field>
                <Field label="API Key">
                  <PasswordInput value={cfg.customKey} onChange={(v) => set({ customKey: v })} placeholder="Provider API key..." />
                </Field>
                <Field label="Model">
                  <TextInput value={cfg.customModel} onChange={(v) => set({ customModel: v })} placeholder="model name..." />
                </Field>
              </div>
            )}
          </div>
        )}

        {/* ══════════════ Embedding ══════════════ */}
        {section === 'embedding' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Embedding (Vector RAG)</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Enable vector search using ChromaDB. Search uses <strong>Hybrid BM25 + Vector</strong> (RRF fusion) — BM25 always runs as fallback.
            </p>

            <SectionGroup title="Status">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={embeddingEnabled}
                  onChange={(e) => setEmbeddingEnabled(e.target.checked)}
                  className="w-4 h-4 rounded"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-sm" style={{ color: 'var(--fg)' }}>Enable vector embedding (ChromaDB)</span>
              </label>
            </SectionGroup>

            <SectionGroup title="Provider">
              <Field label="Embedding Provider">
                <select
                  value={embeddingProvider}
                  onChange={(e) => setEmbeddingProvider(e.target.value as 'http' | 'local')}
                  className="w-full rounded border text-sm px-2 py-1.5 appearance-none"
                  style={{ background: 'var(--bg-input)', color: 'var(--fg)', borderColor: 'var(--border)' }}
                >
                  <option value="local">Local (sentence-transformers) — no external server needed</option>
                  <option value="http">HTTP — OpenAI-compatible endpoint (LM Studio, Ollama, OpenAI...)</option>
                </select>
              </Field>
              {embeddingProvider === 'local' ? (
                <Callout>
                  <strong>Local mode:</strong> Model runs directly in Python — no external server needed.
                  On first run, the model is auto-downloaded from HuggingFace and cached at <code>~/.cache/huggingface/</code>.
                  Requires: <code>pip install sentence-transformers</code>
                </Callout>
              ) : (
                <Callout>
                  <strong>HTTP mode:</strong> Calls an OpenAI-compatible endpoint. Requires LM Studio, Ollama, or an OpenAI API key.
                </Callout>
              )}
            </SectionGroup>

            {embeddingProvider === 'local' ? (
              <>
                <SectionGroup title="Local Model">
                  <Field label="HuggingFace Model Name">
                    <TextInput
                      value={embeddingLocalModel}
                      onChange={setEmbeddingLocalModel}
                      placeholder="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
                    />
                    <Hint>
                      Multilingual: <code>sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2</code> (~400MB)
                      or <code>BAAI/bge-m3</code> (higher quality, ~550MB)
                    </Hint>
                  </Field>
                  <Field label="Local Model Path (optional)">
                    <TextInput
                      value={embeddingLocalModelPath}
                      onChange={setEmbeddingLocalModelPath}
                      placeholder="/path/to/downloaded/model"
                    />
                    <Hint>
                      Leave empty to auto-download from HuggingFace (requires internet).<br />
                      Set an absolute path to a pre-downloaded model if HuggingFace is blocked on your network.
                      Example: <code>/opt/models/paraphrase-multilingual-MiniLM-L12-v2</code>
                    </Hint>
                  </Field>
                </SectionGroup>

                <SectionGroup title="Install sentence-transformers">
                  <div className="flex items-center gap-3">
                    <button
                      onClick={installEmbedding}
                      className="px-3 py-1.5 text-xs rounded border transition-colors"
                      style={{ borderColor: 'var(--accent)', color: 'var(--accent)', background: 'var(--bg-item)' }}
                    >
                      ⬇ Install sentence-transformers
                    </button>
                    {embInstallStatus && (
                      <span className="text-xs" style={{ color: embInstallStatus.startsWith('✓') ? '#4caf50' : 'var(--fg-subtle)' }}>
                        {embInstallStatus}
                      </span>
                    )}
                  </div>
                  <Hint>
                    Only needs to be installed once. After installing, click Save Settings and Re-ingest to build the vector index.
                  </Hint>
                  {embInstallLog && (
                    <pre
                      ref={embInstallLogRef}
                      className="rounded p-2 text-[10px] font-mono overflow-auto max-h-40 mt-1"
                      style={{ background: 'var(--bg-base)', color: 'var(--fg-muted)', border: '1px solid var(--border)' }}
                    >
                      {embInstallLog}
                    </pre>
                  )}
                </SectionGroup>
              </>
            ) : (
              <>
                <SectionGroup title="Endpoint">
                  <Field label="Embeddings API URL">
                    <TextInput
                      value={embeddingEndpoint}
                      onChange={setEmbeddingEndpoint}
                      placeholder="http://127.0.0.1:1234/v1/embeddings"
                    />
                    <Hint>LM Studio: http://127.0.0.1:1234/v1/embeddings · Ollama: http://localhost:11434/v1/embeddings</Hint>
                  </Field>
                  <Field label="API Key (optional)">
                    <PasswordInput
                      value={embeddingApiKey}
                      onChange={setEmbeddingApiKey}
                      placeholder="Leave blank for local endpoints"
                    />
                  </Field>
                </SectionGroup>
                <SectionGroup title="Model">
                  <Field label="Embedding Model">
                    <TextInput
                      value={embeddingModel}
                      onChange={setEmbeddingModel}
                      placeholder="text-embedding-3-small"
                    />
                    <Hint>OpenAI: text-embedding-3-small · Ollama: nomic-embed-text</Hint>
                  </Field>
                </SectionGroup>
              </>
            )}
          </div>
        )}

        {/* ══════════════ Appearance ══════════════ */}
        {section === 'appearance' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Appearance</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>Customize the application appearance.</p>

            <SectionGroup title="Theme">
              <button
                onClick={toggleTheme}
                className="flex items-center gap-2 px-4 py-2 rounded text-sm border transition-colors hover:border-[var(--accent)]"
                style={{ borderColor: 'var(--border)', color: 'var(--fg)', background: 'var(--bg-input)' }}
              >
                {theme === 'dark' ? '🌙 Dark mode' : '☀️ Light mode'}
                <span className="ml-1 text-xs" style={{ color: 'var(--fg-subtle)' }}>
                  → switch to {theme === 'dark' ? 'light' : 'dark'}
                </span>
              </button>
            </SectionGroup>
          </div>
        )}

        {/* ══════════════ Vault ══════════════ */}
        {section === 'vault' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Vault</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>Information about the currently open vault.</p>

            {activeProject ? (
              <div className="flex flex-col gap-0">
                <InfoRow label="Name" value={activeProject.name} />
                <InfoRow label="ID" value={activeProject.id} mono />
                <InfoRow label="Path" value={activeProject.path} mono />
                {activeProject.description && (
                  <InfoRow label="Description" value={activeProject.description} />
                )}
              </div>
            ) : (
              <p className="text-sm" style={{ color: 'var(--fg-subtle)' }}>No vault is currently open.</p>
            )}
          </div>
        )}

        {/* ══════════════ Converter ══════════════ */}
        {section === 'converter' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Document Converter</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Convert files (PDF, DOCX, PPT…) to Markdown when ingesting into the wiki.
            </p>

            <SectionGroup title="Status">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={converterEnabled}
                  onChange={(e) => setConverterEnabled(e.target.checked)}
                  className="w-4 h-4 rounded"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-sm" style={{ color: 'var(--fg)' }}>Enable document converter</span>
              </label>
            </SectionGroup>

            <SectionGroup title="Tool">
              <div className="flex gap-2">
                {(['docling', 'markitdown'] as const).map((tool) => (
                  <button
                    key={tool}
                    onClick={() => setConverterTool(tool)}
                    disabled={!converterEnabled}
                    className="px-3 py-1.5 rounded text-xs font-medium border transition-all disabled:opacity-40"
                    style={
                      converterTool === tool
                        ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
                        : { background: 'var(--bg-item)', color: 'var(--fg-muted)', borderColor: 'var(--border)' }
                    }
                  >
                    {tool}
                  </button>
                ))}
              </div>

              {converterTool === 'docling' && (
                <Callout>
                  <strong>Docling</strong> — supports PDF, DOCX, PPTX, XLSX, images (OCR), HTML…<br />
                  Install: <code className="font-mono text-[10px]">pip install docling</code>
                </Callout>
              )}
              {converterTool === 'markitdown' && (
                <Callout>
                  <strong>MarkItDown</strong> — lightweight (Microsoft); supports PDF, DOCX, PPTX, XLSX, HTML, CSV, images…<br />
                  Install: <code className="font-mono text-[10px]">pip install &apos;markitdown[all]&apos;</code>
                </Callout>
              )}
            </SectionGroup>

            <SectionGroup title="Supported Formats">
              <Field label="Extensions (comma-separated)">
                <TextInput
                  value={converterFormats}
                  onChange={setConverterFormats}
                  placeholder="pdf,docx,pptx,xlsx,html,png,jpg,..."
                />
                <Hint>File extensions that the converter will handle instead of reading as plain text.</Hint>
              </Field>
            </SectionGroup>

            {/* Install button — available for both Electron and web */}
            <SectionGroup title="Install Tool">
                <div className="flex items-center gap-3">
                  <button
                    onClick={installConverter}
                    disabled={!converterEnabled}
                    className="px-3 py-1.5 text-xs rounded border transition-colors disabled:opacity-40"
                    style={{ borderColor: 'var(--accent)', color: 'var(--accent)', background: 'var(--bg-item)' }}
                  >
                    ⬇ Install {converterTool}
                  </button>
                  {installStatus && (
                    <span className="text-xs" style={{ color: installStatus.startsWith('✓') ? '#4caf50' : 'var(--fg-subtle)' }}>
                      {installStatus}
                    </span>
                  )}
                </div>
                {installLog && (
                  <pre
                    ref={installLogRef}
                    className="rounded p-2 text-[10px] font-mono overflow-auto max-h-40 mt-1"
                    style={{ background: 'var(--bg-base)', color: 'var(--fg-muted)', border: '1px solid var(--border)' }}
                  >
                    {installLog}
                  </pre>
                )}
              </SectionGroup>
          </div>
        )}

        {/* ══════════════ Search API ══════════════ */}
        {section === 'search' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Search API</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Configure Web Search for RAG (Retrieval-Augmented Generation).
            </p>

            <SectionGroup title="Provider">
              <div className="flex gap-2">
                {(['none', 'serpapi', 'tavily'] as const).map((p) => (
                  <button
                    key={p}
                    onClick={() => setSearchProvider(p)}
                    className="px-3 py-1.5 rounded text-xs font-medium border transition-all"
                    style={
                      searchProvider === p
                        ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
                        : { background: 'var(--bg-item)', color: 'var(--fg-muted)', borderColor: 'var(--border)' }
                    }
                  >
                    {p === 'none' ? 'Disabled' : p === 'serpapi' ? 'SerpAPI' : 'Tavily'}
                  </button>
                ))}
              </div>
              {searchProvider === 'serpapi' && (
                <Callout>
                  SerpAPI queries Google Search. Get a free key at <strong>serpapi.com</strong>.
                </Callout>
              )}
              {searchProvider === 'tavily' && (
                <Callout>
                  Tavily is a search API designed for AI. Get your key at <strong>tavily.com</strong>.
                </Callout>
              )}
            </SectionGroup>

            {searchProvider === 'serpapi' && (
              <SectionGroup title="SerpAPI Key">
                <Field label="API Key">
                  <PasswordInput
                    value={searchApiKey}
                    onChange={setSearchApiKey}
                    placeholder="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                  />
                </Field>
              </SectionGroup>
            )}

            {searchProvider === 'tavily' && (
              <SectionGroup title="Tavily API Key">
                <Field label="API Key">
                  <PasswordInput
                    value={searchApiKey}
                    onChange={setSearchApiKey}
                    placeholder="tvly-xxxxxxxxxxxxxxxxxxxx"
                  />
                </Field>
              </SectionGroup>
            )}
          </div>
        )}

        {/* ══════════════ Advanced ══════════════ */}
        {section === 'advanced' && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Advanced</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Advanced parameters that affect the quality and length of AI responses.
            </p>

            <SectionGroup title="Temperature">
              <div className="flex items-center gap-4">
                <input
                  type="range"
                  min={0}
                  max={2}
                  step={0.05}
                  value={temperature}
                  onChange={(e) => setTemperature(parseFloat(e.target.value))}
                  className="flex-1"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-sm w-10 text-right font-mono" style={{ color: 'var(--fg)' }}>
                  {temperature.toFixed(2)}
                </span>
              </div>
              <Hint>0 = deterministic (precise), 2 = creative. Default: 0.00</Hint>
            </SectionGroup>

            <SectionGroup title="Max Tokens">
              <div className="flex items-center gap-4">
                <input
                  type="range"
                  min={512}
                  max={128000}
                  step={512}
                  value={maxTokens}
                  onChange={(e) => setMaxTokens(parseInt(e.target.value, 10))}
                  className="flex-1"
                  style={{ accentColor: 'var(--accent)' }}
                />
                <span className="text-sm w-16 text-right font-mono" style={{ color: 'var(--fg)' }}>
                  {maxTokens.toLocaleString()}
                </span>
              </div>
              <Hint>Limit on AI response length. Default: 8,192</Hint>
            </SectionGroup>
          </div>
        )}

        {/* ══════════════ Server (Electron only) ══════════════ */}
        {section === 'server' && isElectron && (
          <div className="max-w-lg">
            <h2 className="text-base font-semibold mb-1" style={{ color: 'var(--fg)' }}>Server</h2>
            <p className="text-xs mb-5" style={{ color: 'var(--fg-subtle)' }}>
              Python backend server settings.
            </p>
            <Callout>
              Changing the server port requires restarting the application. Default: <strong>8765</strong>.
            </Callout>
          </div>
        )}

      </div>

      {/* ── Electron save footer ── */}
      {isElectron && (
        <div
          className="absolute bottom-4 right-6 flex items-center gap-3"
          style={{ zIndex: 10 }}
        >
          {saveMsg && (
            <span
              className="text-xs"
              style={{ color: saveMsg.startsWith('✓') ? '#4caf50' : '#f44336' }}
            >
              {saveMsg}
            </span>
          )}
          <button
            onClick={saveToElectron}
            className="px-4 py-2 rounded text-sm font-medium transition-colors"
            style={{ background: 'var(--accent)', color: '#fff' }}
          >
            Save &amp; Restart Server
          </button>
        </div>
      )}

      {/* ── Web save footer (browser version) ── */}
      {!isElectron && (
        <div
          className="absolute bottom-4 right-6 flex items-center gap-3"
          style={{ zIndex: 10 }}
        >
          {saveMsg && (
            <span
              className="text-xs"
              style={{ color: saveMsg.startsWith('✓') ? '#4caf50' : '#f44336' }}
            >
              {saveMsg}
            </span>
          )}
          <button
            onClick={saveToServer}
            className="px-4 py-2 rounded text-sm font-medium transition-colors hover:opacity-90"
            style={{ background: 'var(--accent)', color: '#fff' }}
          >
            Save Settings
          </button>
        </div>
      )}
    </div>
  )
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium" style={{ color: 'var(--fg-muted)' }}>{label}</span>
      {children}
    </div>
  )
}

function SectionGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 pb-6 mb-6 border-b" style={{ borderColor: 'var(--border)' }}>
      <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: 'var(--fg-subtle)' }}>{title}</p>
      {children}
    </div>
  )
}

function Callout({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="text-xs px-3 py-2.5 rounded leading-relaxed"
      style={{
        background: 'color-mix(in srgb, var(--accent) 8%, transparent)',
        border: '1px solid color-mix(in srgb, var(--accent) 25%, transparent)',
        color: 'var(--fg-muted)',
      }}
    >
      {children}
    </div>
  )
}

function Hint({ children }: { children: React.ReactNode }) {
  return <p className="text-[11px] mt-0.5" style={{ color: 'var(--fg-subtle)' }}>{children}</p>
}

const inputStyle = {
  background: 'var(--bg-input)',
  border: '1px solid var(--border)',
  color: 'var(--fg)',
}
const inputClass = 'w-full px-3 py-1.5 rounded text-sm outline-none focus:border-[var(--accent)] transition-colors'

function TextInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return <input type="text" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className={inputClass} style={inputStyle} />
}

function PasswordInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return <input type="password" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className={inputClass} style={inputStyle} />
}

function SelectInput({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={`${inputClass} appearance-none`} style={inputStyle}>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  )
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-start gap-4 py-2 border-b" style={{ borderColor: 'var(--border)' }}>
      <span className="text-xs w-24 flex-shrink-0" style={{ color: 'var(--fg-subtle)' }}>{label}</span>
      <span className={`text-xs flex-1 break-all ${mono ? 'font-mono' : ''}`} style={{ color: 'var(--fg)' }}>{value}</span>
    </div>
  )
}
