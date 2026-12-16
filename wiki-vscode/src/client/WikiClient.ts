/**
 * WikiClient — HTTP client to communicate with the Wiki FastAPI server.
 * Similar to CortexClient but simpler (no separate SSE transport class needed).
 */

export class WikiClient {
  private _baseUrl: string;

  constructor(baseUrl: string) {
    this._baseUrl = baseUrl.replace(/\/$/, '');
  }

  get baseUrl(): string { return this._baseUrl; }

  setBaseUrl(url: string): void {
    this._baseUrl = url.replace(/\/$/, '');
  }

  // ── Health ─────────────────────────────────────────────────────────────────

  async ping(): Promise<boolean> {
    try {
      const res = await fetch(`${this._baseUrl}/health`, { signal: AbortSignal.timeout(3000) });
      return res.ok;
    } catch {
      return false;
    }
  }

  // ── Projects ───────────────────────────────────────────────────────────────

  async listProjects(): Promise<Array<{ id: string; name: string; path: string }>> {
    return this._get('/api/projects');
  }

  // ── Search ─────────────────────────────────────────────────────────────────

  async search(projectId: string, query: string, topK = 10): Promise<Array<{ path: string; title: string; score: number; snippet?: string }>> {
    return this._get(`/api/search/${projectId}?q=${encodeURIComponent(query)}&top_k=${topK}`);
  }

  // ── Ingest ─────────────────────────────────────────────────────────────────

  async ingestFile(projectId: string, filePath: string): Promise<{ queued: boolean; task_id: string }> {
    return this._post('/api/ingest', {
      project_id: projectId,
      source_path: filePath,
      folder_context: '',
    });
  }

  // ── Chat (SSE streaming) ───────────────────────────────────────────────────

  streamChat(opts: {
    projectId: string;
    messages: Array<{ role: string; content: string }>;
    onDelta: (delta: string) => void;
    onDone: (fullText: string) => void;
    onError: (msg: string) => void;
  }): () => void {
    const abort = new AbortController();
    let fullText = '';

    fetch(`${this._baseUrl}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        project_id: opts.projectId,
        messages: opts.messages,
      }),
      signal: abort.signal,
    }).then(async (res) => {
      if (!res.ok) {
        opts.onError(`HTTP ${res.status}`);
        return;
      }
      const reader = res.body!.getReader();
      const dec = new TextDecoder();
      let buf = '';
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split('\n\n');
        buf = parts.pop() ?? '';
        for (const part of parts) {
          if (!part.startsWith('data: ')) continue;
          const json = part.slice(6).trim();
          if (!json || json === '[DONE]') continue;
          try {
            const ev = JSON.parse(json);
            if (ev.type === 'delta' && ev.delta) {
              fullText += ev.delta;
              opts.onDelta(ev.delta);
            } else if (ev.type === 'done') {
              opts.onDone(fullText);
            } else if (ev.type === 'error') {
              opts.onError(ev.message ?? 'Unknown error');
            }
          } catch {}
        }
      }
      opts.onDone(fullText);
    }).catch((e) => {
      if ((e as Error).name !== 'AbortError') opts.onError(String(e));
    });

    return () => abort.abort();
  }

  // ── Helpers ────────────────────────────────────────────────────────────────

  private async _get<T>(path: string): Promise<T> {
    const res = await fetch(`${this._baseUrl}${path}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
    return res.json() as Promise<T>;
  }

  private async _post<T>(path: string, body: object): Promise<T> {
    const res = await fetch(`${this._baseUrl}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
    return res.json() as Promise<T>;
  }
}
