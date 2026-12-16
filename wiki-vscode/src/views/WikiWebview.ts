import * as vscode from 'vscode';
import * as path from 'node:path';
import * as fs from 'node:fs';
import type { WikiClient } from '../client/WikiClient.js';

type ToWebview =
  | { type: 'navigate'; tab: string; query?: string }
  | { type: 'ingest_file'; filePath: string }
  | { type: 'server_url'; url: string };

type ToExtension =
  | { type: 'ready' }
  | { type: 'ingest_file'; projectId: string; filePath: string }
  | { type: 'open_external'; url: string };

export class WikiWebview implements vscode.WebviewViewProvider {
  static readonly viewId = 'wiki.mainView';

  private _view?: vscode.WebviewView;

  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly client: WikiClient,
  ) {}

  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _ctx: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken,
  ): void {
    this._view = webviewView;

    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [
        vscode.Uri.joinPath(this.extensionUri, 'out'),
        vscode.Uri.joinPath(this.extensionUri, '..', 'web', 'dist'),
      ],
    };

    webviewView.webview.html = this._buildHtml(webviewView.webview);

    // Handle messages from webview
    webviewView.webview.onDidReceiveMessage((msg: ToExtension) => {
      switch (msg.type) {
        case 'ready':
          this._onReady();
          break;
        case 'ingest_file':
          this.client.ingestFile(msg.projectId, msg.filePath).catch(console.error);
          break;
        case 'open_external':
          vscode.env.openExternal(vscode.Uri.parse(msg.url));
          break;
      }
    });
  }

  postMessage(msg: ToWebview): void {
    this._view?.webview.postMessage(msg);
  }

  private _onReady(): void {
    const url = this.client.baseUrl;
    this.postMessage({ type: 'server_url', url });
  }

  private _buildHtml(webview: vscode.Webview): string {
    // Try to load the built React app from ../web/dist
    const distPath = vscode.Uri.joinPath(this.extensionUri, '..', 'web', 'dist');
    const indexPath = path.join(distPath.fsPath, 'index.html');

    if (fs.existsSync(indexPath)) {
      let html = fs.readFileSync(indexPath, 'utf8');
      // Rewrite asset paths to use vscode-resource URIs
      const distUri = webview.asWebviewUri(distPath).toString();
      html = html
        .replace(/(src|href)="\/([^"]+)"/g, `$1="${distUri}/$2"`)
        .replace(/(src|href)="\.\//g, `$1="${distUri}/`);
      return html;
    }

    // Fallback: inline iframe pointing to the dev server
    const serverUrl = this.client.baseUrl;
    return /* html */ `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${serverUrl} http://localhost:5175; script-src 'unsafe-inline'; style-src 'unsafe-inline';" />
  <title>LLM Wiki</title>
  <style>
    html, body { margin: 0; padding: 0; height: 100%; background: #0d1117; }
    iframe { width: 100%; height: 100vh; border: none; }
    .no-server { display: flex; align-items: center; justify-content: center; height: 100vh; color: #9ca3af; font-family: sans-serif; text-align: center; }
  </style>
</head>
<body>
  <iframe src="${serverUrl}" id="wiki-frame" onerror="showFallback()"></iframe>
  <script>
    const vscode = acquireVsCodeApi();
    window.addEventListener('message', (ev) => {
      if (ev.data?.type === 'navigate') {
        const frame = document.getElementById('wiki-frame');
        if (frame) frame.contentWindow?.postMessage(ev.data, '*');
      }
    });
  </script>
</body>
</html>`;
  }
}
