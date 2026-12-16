/**
 * Preload — safe bridge between renderer and main process.
 * contextIsolation=true: only expose API via contextBridge.
 */
import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('wikiDesktop', {
  // Setup
  runSetup: () => ipcRenderer.invoke('setup:run'),
  onSetupProgress: (cb: (p: object) => void) => {
    ipcRenderer.on('setup:progress', (_e, p) => cb(p))
  },

  // Settings
  loadSettings: () => ipcRenderer.invoke('settings:load'),
  saveSettings: (config: object) => ipcRenderer.invoke('settings:save', config),

  // Server
  startServer: () => ipcRenderer.invoke('server:start'),
  stopServer: () => ipcRenderer.invoke('server:stop'),
  getServerState: () => ipcRenderer.invoke('server:state'),
  onServerState: (cb: (s: object) => void) => {
    ipcRenderer.on('server-state', (_e, s) => cb(s))
  },

  // Server log stream (Python stdout/stderr)
  onServerLog: (cb: (log: { level: string; message: string }) => void) => {
    ipcRenderer.on('server-log', (_e, log) => cb(log))
  },

  // Copilot
  detectCopilotToken: () => ipcRenderer.invoke('copilot:detect-token'),
  loginCopilotDeviceCode: () => ipcRenderer.invoke('copilot:login-device-code'),
  onCopilotDeviceCode: (cb: (data: { userCode: string; verificationUri: string }) => void) => {
    ipcRenderer.on('copilot:device-code', (_e, data) => cb(data))
  },

  // Native file/folder picker (Electron only)
  browsePath: (type: 'file' | 'folder') => ipcRenderer.invoke('dialog:browse', type),

  // External URL
  openExternal: (url: string) => ipcRenderer.send('open-external', url),

  // Open Settings window
  openSettings: () => ipcRenderer.send('open-settings'),

  // Converter tool installation
  installConverter: (tool: string) => ipcRenderer.invoke('converter:install', tool),
  onConverterInstallLog: (cb: (line: string) => void) => {
    ipcRenderer.on('converter:install-log', (_e, line) => cb(line))
  },
})
