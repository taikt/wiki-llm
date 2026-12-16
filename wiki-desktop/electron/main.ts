/**
 * Electron main process — entry point for Wiki Desktop.
 *
 * Flow:
 *   1. App opens → check venv (isVenvReady)
 *   2. If not ready → show setup window (progress)
 *   3. After ready → start Python server
 *   4. Load UI in main window
 *   5. Tray icon with Start/Stop/Settings/Quit
 */
import {
  app,
  BrowserWindow,
  Tray,
  Menu,
  ipcMain,
  shell,
  nativeImage,
  dialog,
  MenuItemConstructorOptions,
} from 'electron'
import * as path from 'path'
import { SettingsManager } from './settings-manager'
import { setupVenv, isVenvReady, getVenvPath } from './setup-env'
import { ServerManager } from './server-manager'

// ── Single instance lock ─────────────────────────────────────────────────────
// Prevent a second launch from starting a new server (which crashes the first).
// When a second instance is started, focus the existing window instead.
const gotSingleInstanceLock = app.requestSingleInstanceLock()
if (!gotSingleInstanceLock) {
  app.quit()
}

app.on('second-instance', () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore()
    mainWindow.show()
    mainWindow.focus()
  } else {
    openMainWindow()
  }
})

// ── Globals ──────────────────────────────────────────────────────────────────

const settings = new SettingsManager()
const server = new ServerManager()
let mainWindow: BrowserWindow | null = null
let setupWindow: BrowserWindow | null = null
let tray: Tray | null = null
let isQuitting = false

// ── App lifecycle ─────────────────────────────────────────────────────────────

app.whenReady().then(async () => {
  // Set App User Model ID for proper Windows taskbar grouping
  if (process.platform === 'win32') {
    app.setAppUserModelId('com.wiki.desktop')
  }

  // Set macOS dock icon programmatically (ensures new logo is applied at runtime)
  if (process.platform === 'darwin' && app.dock) {
    const iconRoots = [
      path.join(__dirname, '..', '..', 'assets'),
      path.join(process.resourcesPath ?? '', 'assets'),
      path.join(app.getAppPath(), 'assets'),
    ]
    for (const root of iconRoots) {
      try {
        const img = nativeImage.createFromPath(path.join(root, 'icon.png'))
        if (!img.isEmpty()) {
          app.dock.setIcon(img)
          break
        }
      } catch { /* try next */ }
    }
  }

  setupIpcHandlers()

  if (isVenvReady()) {
    await startServerAndOpenApp()
  } else {
    openSetupWindow()
  }
})

app.on('window-all-closed', () => {
  // Keep app running in tray (macOS / Windows behavior)
  // Only quit when user selects Quit from tray
})

// macOS: clicking the dock icon when all windows are closed should reopen the UI.
app.on('activate', () => {
  const state = server.getState()
  if (state.status === 'running') {
    openMainWindow()
  } else if (mainWindow === null && setupWindow === null && !isQuitting) {
    // App was launched via dock but server is not running yet — restart it.
    startServerAndOpenApp()
  }
})

app.on('will-quit', (event) => {
  // Prevent recursion: if already in quitting flow, allow quit
  if (isQuitting) return

  // If server is already stopped, allow Electron to quit normally.
  if (server.getState().status === 'stopped') return

  // Prevent immediate quit; wait for server to stop gracefully (max 3 s).
  event.preventDefault()
  isQuitting = true
  Promise.race([
    server.stop(),
    new Promise<void>(r => setTimeout(r, 3000)),
  ]).finally(() => {
    tray?.destroy()
    tray = null
    app.quit()
  })
})

// ── Server ────────────────────────────────────────────────────────────────────

let serverListenersAttached = false

async function startServerAndOpenApp(): Promise<void> {
  const config = settings.load()

  // Attach event listeners only once for the lifetime of the server singleton.
  // Calling startServerAndOpenApp() more than once (e.g. after first-time setup)
  // must not duplicate the listeners.
  if (!serverListenersAttached) {
    serverListenersAttached = true

    server.on('state', (state) => {
      updateTrayMenu()
      mainWindow?.webContents.send('server-state', state)
    })

    server.on('log', (log: { level: string; message: string }) => {
      // Visible in Electron DevTools (main process) when running from terminal
      console.log(`[wiki-server] ${log.message}`)
      // Forward to renderer → visible in renderer DevTools Console (Cmd+Option+I)
      mainWindow?.webContents.send('server-log', log)
    })

    server.on('crashed', () => {
      dialog.showErrorBox(
        'Wiki Server Crashed',
        'The server stopped unexpectedly. Check the logs or restart from the tray.'
      )
      updateTrayMenu()
    })
  }

  try {
    await server.start(config)
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err)
    dialog.showErrorBox('Server Startup Error', msg)
    return
  }

  openMainWindow()
  setupTray()
}

// ── Main window ───────────────────────────────────────────────────────────────

function openMainWindow(): void {
  if (mainWindow) {
    mainWindow.show()
    return
  }

  const config = settings.load()
  const port = config.server_port ?? 8765

  // Resolve app icon path (works in both dev and packaged builds)
  const iconRoots = [
    path.join(__dirname, '..', '..', 'assets'),
    path.join(process.resourcesPath ?? '', 'assets'),
    path.join(app.getAppPath(), 'assets'),
  ]
  let appIcon: Electron.NativeImage | undefined
  for (const root of iconRoots) {
    const iconFile = process.platform === 'win32' ? 'icon.ico' : 'icon.png'
    try {
      const img = nativeImage.createFromPath(path.join(root, iconFile))
      if (!img.isEmpty()) { appIcon = img; break }
    } catch { /* try next */ }
  }

  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    title: 'Wiki',
    icon: appIcon,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  // Clear HTTP cache on every launch so updated static assets are always loaded fresh
  mainWindow.webContents.session.clearCache().catch(() => {})

  mainWindow.loadURL(`http://127.0.0.1:${port}`)
  mainWindow.on('closed', () => { mainWindow = null })

  // Inject server-log listener so Python logs appear in renderer DevTools Console
  mainWindow.webContents.on('did-finish-load', () => {
    mainWindow?.webContents.executeJavaScript(`
      if (window.wikiDesktop && window.wikiDesktop.onServerLog) {
        window.wikiDesktop.onServerLog(function(log) {
          console.log('[wiki-server]', log.level.toUpperCase(), log.message)
        })
      }
    `).catch(() => {})
  })

  // Open DevTools automatically in dev mode
  if (process.env.WIKI_DEV === '1' || !app.isPackaged) {
    mainWindow.webContents.openDevTools()
  }
}

// ── Setup window ──────────────────────────────────────────────────────────────

function openSetupWindow(): void {
  setupWindow = new BrowserWindow({
    width: 700,
    height: 540,
    resizable: false,
    title: 'Wiki — First-time Setup',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  setupWindow.loadFile(path.join(__dirname, '..', 'renderer', 'setup.html'))
  setupWindow.on('closed', () => { setupWindow = null })
}

// ── Settings window ───────────────────────────────────────────────────────────

function openSettingsWindow(): void {
  // Navigate the main React window to the Settings tab instead of opening
  // a separate settings.html, so both web and desktop share the same UI.
  if (mainWindow) {
    mainWindow.show()
    mainWindow.focus()
    mainWindow.webContents
      .executeJavaScript('window.__wikiNavigateSettings && window.__wikiNavigateSettings()')
      .catch(console.error)
  } else {
    // Server not running yet — open main window first, then navigate
    openMainWindow()
    const win = mainWindow as BrowserWindow | null
    win?.webContents.once('did-finish-load', () => {
      setTimeout(() => {
        win?.webContents
          .executeJavaScript('window.__wikiNavigateSettings && window.__wikiNavigateSettings()')
          .catch(console.error)
      }, 800)
    })
  }
}

// ── Tray ──────────────────────────────────────────────────────────────────────

function getTrayIcon(): Electron.NativeImage {
  // On Windows, prefer ICO for proper system-tray rendering.
  const trayFiles = process.platform === 'win32'
    ? ['tray-icon.ico', 'icon.ico', 'tray-icon.png']
    : ['tray-icon.png']

  // __dirname in dev  = <project>/dist/electron
  // __dirname packaged = <resources>/app.asar/dist/electron (or unpacked)
  const roots = [
    path.join(__dirname, '..', '..', 'assets'),          // dev: dist/electron → project/assets
    path.join(process.resourcesPath ?? '', 'assets'),    // packaged extraResources
    path.join(app.getAppPath(), 'assets'),               // fallback
    path.join(__dirname, '..', 'assets'),                // legacy path
  ]

  for (const root of roots) {
    for (const file of trayFiles) {
      try {
        const img = nativeImage.createFromPath(path.join(root, file))
        if (!img.isEmpty()) return img
      } catch { /* try next */ }
    }
  }
  return nativeImage.createEmpty()
}

function setupTray(): void {
  const icon = getTrayIcon()
  tray = new Tray(icon)
  tray.setToolTip('Wiki')
  updateTrayMenu()
  tray.on('double-click', openMainWindow)
}

function updateTrayMenu(): void {
  if (!tray) return
  const state = server.getState()
  const isRunning = state.status === 'running'

  const items: MenuItemConstructorOptions[] = [
    {
      label: 'Open Wiki',
      click: openMainWindow,
      enabled: isRunning,
    },
    { type: 'separator' },
    {
      label: isRunning ? '● Server running' : '○ Server stopped',
      enabled: false,
    },
    {
      label: 'Start server',
      enabled: !isRunning,
      click: async () => {
        const config = settings.load()
        await server.start(config).catch((err) =>
          dialog.showErrorBox('Error', (err as Error).message)
        )
        if (mainWindow) {
          mainWindow.show()
          mainWindow.webContents.reload()
        } else {
          openMainWindow()
        }
      },
    },
    {
      label: 'Stop server',
      enabled: isRunning,
      click: () => server.stop(),
    },
    { type: 'separator' },
    { label: 'Settings', click: openSettingsWindow },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        // Do not reset isQuitting if a shutdown sequence is already running.
        // A concurrent click would start a second sequence and cause double app.quit().
        if (isQuitting) return
        app.quit()
      },
    },
  ]

  tray.setContextMenu(Menu.buildFromTemplate(items))
}

// ── IPC Handlers ──────────────────────────────────────────────────────────────

function setupIpcHandlers(): void {
  // Setup window: start venv installation
  ipcMain.handle('setup:run', async (_event) => {
    try {
      await setupVenv((progress) => {
        setupWindow?.webContents.send('setup:progress', progress)
      })
      // After done → close setup, start server
      setupWindow?.close()
      await startServerAndOpenApp()
      return { ok: true }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      return { ok: false, error: msg }
    }
  })

  // Settings: load config
  ipcMain.handle('settings:load', () => settings.load())

  // Settings: save config → restart server if running
  ipcMain.handle('settings:save', async (_event, config) => {
    settings.save(config)
    if (server.getState().status === 'running') {
      await server.stop()
      await server.start(config).catch((err) => {
        dialog.showErrorBox('Server Restart Error', (err as Error).message)
      })
    }
    return { ok: true }
  })

  // Server control
  ipcMain.handle('server:start', async () => {
    const config = settings.load()
    await server.start(config)
    return server.getState()
  })

  ipcMain.handle('server:stop', () => {
    server.stop()
    return server.getState()
  })

  ipcMain.handle('server:state', () => server.getState())

  // Open external links
  ipcMain.on('open-external', (_event, url: string) => {
    shell.openExternal(url)
  })

  // Open Settings window (callable from renderer)
  ipcMain.on('open-settings', () => {
    openSettingsWindow()
  })

  // Copilot token detection
  ipcMain.handle('copilot:detect-token', () => {
    return settings.detectCopilotToken()
  })

  // Copilot Device Code login flow
  ipcMain.handle('copilot:login-device-code', async (event) => {
    const https = require('https')
    const COPILOT_CLIENT_ID = 'Iv1.b507a08c87ecfe98'

    // Step 1: request device code
    const deviceData: Record<string, string> = await new Promise((resolve, reject) => {
      const body = `client_id=${COPILOT_CLIENT_ID}&scope=read%3Auser`
      const req = https.request({
        hostname: 'github.com',
        path: '/login/device/code',
        method: 'POST',
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/x-www-form-urlencoded',
          'Content-Length': Buffer.byteLength(body),
        },
      }, (res: any) => {
        let raw = ''
        res.on('data', (c: Buffer) => { raw += c })
        res.on('end', () => { try { resolve(JSON.parse(raw)) } catch { reject(new Error('Parse error')) } })
      })
      req.on('error', reject)
      req.write(body)
      req.end()
    })

    if (!deviceData.device_code || !deviceData.user_code) {
      throw new Error('Failed to get device code from GitHub')
    }

    // Push user code to renderer so UI can display it
    const verificationUri = deviceData.verification_uri ?? 'https://github.com/login/device'
    event.sender.send('copilot:device-code', {
      userCode: deviceData.user_code,
      verificationUri,
    })

    // Open browser for user to enter the code
    shell.openExternal(verificationUri)

    const interval = (deviceData.interval ? parseInt(deviceData.interval) : 5) * 1000
    const expiresAt = Date.now() + (deviceData.expires_in ? parseInt(deviceData.expires_in) : 900) * 1000

    // Step 2: poll for access token
    while (Date.now() < expiresAt) {
      await new Promise(r => setTimeout(r, interval))
      const pollBody = `client_id=${COPILOT_CLIENT_ID}&device_code=${deviceData.device_code}&grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Adevice_code`
      const pollData: Record<string, string> = await new Promise((resolve, reject) => {
        const req = https.request({
          hostname: 'github.com',
          path: '/login/oauth/access_token',
          method: 'POST',
          headers: {
            'Accept': 'application/json',
            'Content-Type': 'application/x-www-form-urlencoded',
            'Content-Length': Buffer.byteLength(pollBody),
          },
        }, (res: any) => {
          let raw = ''
          res.on('data', (c: Buffer) => { raw += c })
          res.on('end', () => { try { resolve(JSON.parse(raw)) } catch { reject(new Error('Parse error')) } })
        })
        req.on('error', reject)
        req.write(pollBody)
        req.end()
      })
      if (pollData.access_token) return { token: pollData.access_token, userCode: deviceData.user_code }
      if (pollData.error === 'access_denied') throw new Error('Login cancelled')
      // authorization_pending or slow_down → keep polling
    }
    throw new Error('Login timed out')
  })

  // Native file/folder picker
  ipcMain.handle('dialog:browse', async (_event, type: 'file' | 'folder') => {
    const win = BrowserWindow.getFocusedWindow() ?? mainWindow ?? undefined
    if (type === 'folder') {
      const result = await dialog.showOpenDialog(win!, {
        title: 'Select Folder',
        properties: ['openDirectory'],
      })
      return { path: result.canceled ? null : (result.filePaths[0] ?? null), cancelled: result.canceled }
    } else {
      const result = await dialog.showOpenDialog(win!, {
        title: 'Select File',
        properties: ['openFile'],
        filters: [
          { name: 'All files', extensions: ['*'] },
          { name: 'Documents', extensions: ['pdf', 'docx', 'doc', 'pptx', 'xlsx', 'epub', 'md', 'txt', 'rst', 'html'] },
        ],
      })
      return { path: result.canceled ? null : (result.filePaths[0] ?? null), cancelled: result.canceled }
    }
  })

  // Install optional converter tool into the app venv
  ipcMain.handle('converter:install', async (event, tool: string) => {
    const TOOL_PACKAGES: Record<string, string> = {
      docling: 'docling>=2.0',
      markitdown: "markitdown[all]>=0.1",
    }
    const pkg = TOOL_PACKAGES[tool]
    if (!pkg) return { ok: false, error: `Unknown tool: ${tool}` }

    const { getPlatform } = await import('./platform')
    const { getVenvPath } = await import('./setup-env')
    const cp = await import('child_process')

    const pythonBin = getPlatform().venvBin(getVenvPath(), 'python')

    return new Promise((resolve) => {
      const proc = cp.spawn(pythonBin, ['-m', 'pip', 'install', pkg, '--no-color'], {
        stdio: ['ignore', 'pipe', 'pipe'],
      })

      const sendLog = (line: string) => {
        event.sender.send('converter:install-log', line)
      }

      proc.stdout?.on('data', (d: Buffer) => {
        d.toString().split('\n').filter(Boolean).forEach(sendLog)
      })
      proc.stderr?.on('data', (d: Buffer) => {
        d.toString().split('\n').filter(Boolean).forEach(sendLog)
      })
      proc.on('close', (code) => {
        if (code === 0) resolve({ ok: true })
        else resolve({ ok: false, error: `pip exited with code ${code}` })
      })
      proc.on('error', (err) => resolve({ ok: false, error: err.message }))
    })
  })
}
