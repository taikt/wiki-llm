import * as vscode from 'vscode';
import { WikiWebview } from './views/WikiWebview.js';
import { WikiClient } from './client/WikiClient.js';

let wikiWebview: WikiWebview;
let wikiClient: WikiClient;

export function activate(context: vscode.ExtensionContext): void {
  const config = vscode.workspace.getConfiguration('wiki');
  const serverUrl: string = config.get('serverUrl') ?? 'http://localhost:8765';

  wikiClient = new WikiClient(serverUrl);
  wikiWebview = new WikiWebview(context.extensionUri, wikiClient);

  // Register sidebar webview
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(WikiWebview.viewId, wikiWebview, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
  );

  // Command: Open panel
  context.subscriptions.push(
    vscode.commands.registerCommand('wiki.openPanel', () => {
      vscode.commands.executeCommand('wiki.mainView.focus');
    }),
  );

  // Command: Search wiki
  context.subscriptions.push(
    vscode.commands.registerCommand('wiki.search', async () => {
      const query = await vscode.window.showInputBox({ prompt: 'Search wiki…', placeHolder: 'Enter search query' });
      if (query) {
        wikiWebview.postMessage({ type: 'navigate', tab: 'search', query });
      }
    }),
  );

  // Command: Chat with wiki
  context.subscriptions.push(
    vscode.commands.registerCommand('wiki.chat', () => {
      vscode.commands.executeCommand('wiki.mainView.focus');
      wikiWebview.postMessage({ type: 'navigate', tab: 'chat' });
    }),
  );

  // Command: Ingest current file
  context.subscriptions.push(
    vscode.commands.registerCommand('wiki.ingestFile', async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        vscode.window.showWarningMessage('No active file to ingest.');
        return;
      }
      const filePath = editor.document.uri.fsPath;
      const config = vscode.workspace.getConfiguration('wiki');
      const projectId: string = config.get('defaultProjectId') ?? '';

      if (!projectId) {
        vscode.window.showWarningMessage('Set wiki.defaultProjectId in settings first.');
        return;
      }

      try {
        await wikiClient.ingestFile(projectId, filePath);
        vscode.window.showInformationMessage(`Queued for ingest: ${filePath}`);
        wikiWebview.postMessage({ type: 'navigate', tab: 'ingest' });
      } catch (e) {
        vscode.window.showErrorMessage(`Ingest failed: ${e}`);
      }
    }),
  );

  // Reload when settings change
  vscode.workspace.onDidChangeConfiguration((e) => {
    if (e.affectsConfiguration('wiki.serverUrl')) {
      const newUrl: string = vscode.workspace.getConfiguration('wiki').get('serverUrl') ?? 'http://localhost:8765';
      wikiClient.setBaseUrl(newUrl);
    }
  }, null, context.subscriptions);
}

export function deactivate(): void {}
