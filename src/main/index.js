import { app, BrowserWindow, ipcMain, shell, Menu, protocol, net } from 'electron'
import { join } from 'path'
import { pathToFileURL } from 'url'
import { readFile } from 'fs/promises'
import { existsSync } from 'fs'
import { PythonBridge } from './pythonBridge'

// Fix GPU rendering issues on some Windows machines
app.disableHardwareAcceleration()

// Register media protocol scheme as privileged before app is ready
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'media',
    privileges: {
      secure: true,
      standard: true,
      supportFetchAPI: true,
      corsEnabled: true,
      bypassCSP: true,
    },
  },
])

const isDev = !app.isPackaged

let mainWindow
let bridge

// Internal data directory for projects
const dataDir = join(app.getPath('userData'), 'o5-shape-data')

function createWindow() {
  Menu.setApplicationMenu(null)

  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    icon: join(__dirname, '../../resources/icon.ico'),
    backgroundColor: '#0a0a0b',
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  })

  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
    mainWindow.focus()
  })

  // Dev → Vite dev server, Prod → built HTML
  if (isDev && process.env['ELECTRON_RENDERER_URL']) {
    mainWindow.loadURL(process.env['ELECTRON_RENDERER_URL'])
  } else {
    mainWindow.loadFile(join(__dirname, '../renderer/index.html'))
  }

  // Fallback: force show after 3 seconds no matter what
  setTimeout(() => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.show()
      mainWindow.focus()
    }
  }, 3000)
}

app.whenReady().then(() => {
  // Handle media:// requests for local preview images, videos & assets
  protocol.handle('media', async (request) => {
    try {
      let raw = request.url.replace(/^media:\/\/(local\/)?/i, '')
      let decoded = decodeURIComponent(raw)
      let filePath = decoded.split('?')[0].split('#')[0]
      // On Windows, fix leading slash if present: e.g. /C:/ -> C:/
      if (process.platform === 'win32' && filePath.startsWith('/') && filePath.length > 2 && filePath[2] === ':') {
        filePath = filePath.slice(1)
      }
      if (!existsSync(filePath)) {
        return new Response('File not found', { status: 404 })
      }
      return await net.fetch(pathToFileURL(filePath).toString()).catch(() => {
        return new Response('File not found', { status: 404 })
      })
    } catch {
      return new Response('File not found', { status: 404 })
    }
  })

  let isBackendReady = false
  let cachedProjects = null

  // Start the Python backend as a child process
  bridge = new PythonBridge(isDev)
  bridge.start()

  // Forward every backend message to the renderer and track lifecycle
  bridge.on('message', (msg) => {
    if (msg.event === 'ready') {
      isBackendReady = true
      bridge.send('set_data_dir', { path: dataDir })
    }
    if (msg.result && Array.isArray(msg.result)) {
      cachedProjects = msg.result
    }
    mainWindow?.webContents.send('backend-message', msg)
  })

  // Expose backend status check to avoid startup race conditions
  ipcMain.handle('get-backend-status', () => {
    return {
      ready: isBackendReady,
      projects: cachedProjects,
    }
  })

  // Handle requests from the renderer → forward to Python
  ipcMain.handle('send-to-backend', (_event, method, params) => {
    return bridge.send(method, params)
  })

  // Read a binary file (for loading .glb into Three.js)
  ipcMain.handle('read-file', async (_event, filePath) => {
    try {
      const buffer = await readFile(filePath)
      return buffer
    } catch (err) {
      console.error('[read-file] Error:', err.message)
      return null
    }
  })

  // Open a folder in the system file explorer
  ipcMain.handle('open-folder', (_event, folderPath) => {
    if (folderPath) shell.openPath(folderPath)
  })

  // Open a file (e.g. .blend) with the system default application
  ipcMain.handle('open-file', (_event, filePath) => {
    if (filePath) shell.openPath(filePath)
  })

  // Open an external URL in the user's default browser
  ipcMain.handle('open-url', (_event, url) => {
    if (url) shell.openExternal(url)
  })

  // Get absolute disk path for starter template reference images
  ipcMain.handle('get-starter-asset-path', (_event, filename) => {
    try {
      const candidatePaths = [
        join(__dirname, '../../resources/starters', filename),
        join(process.resourcesPath, 'starters', filename),
        join(process.resourcesPath, 'resources', 'starters', filename),
        join(app.getAppPath(), 'resources', 'starters', filename),
      ]
      for (const p of candidatePaths) {
        if (existsSync(p)) return p
      }
      return candidatePaths[isDev ? 0 : 1]
    } catch (err) {
      console.error('[get-starter-asset-path] Error:', err)
      return null
    }
  })

  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  bridge?.stop()
  if (process.platform !== 'darwin') app.quit()
})

app.on('before-quit', () => {
  bridge?.stop()
})
