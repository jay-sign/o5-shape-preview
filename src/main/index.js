import { app, BrowserWindow, ipcMain, shell, Menu, protocol, net } from 'electron'
import { join } from 'path'
import { readFile } from 'fs/promises'
import { pathToFileURL } from 'url'
import { PythonBridge } from './pythonBridge'

// Register shape-file scheme as privileged before app is ready
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'shape-file',
    privileges: {
      secure: true,
      standard: true,
      supportFetchAPI: true,
      bypassCSP: true,
      stream: true,
    },
  },
])

// Fix GPU rendering issues on some Windows machines
app.disableHardwareAcceleration()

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
  // Handle shape-file:// URLs for direct, high-performance image loading
  protocol.handle('shape-file', (request) => {
    let url = request.url.replace(/^shape-file:\/\//, '')
    if (url.startsWith('/') && process.platform === 'win32') {
      url = url.slice(1)
    }
    const decoded = decodeURIComponent(url)
    return net.fetch(pathToFileURL(decoded).toString())
  })

  // Start the Python backend as a child process
  bridge = new PythonBridge(isDev)
  bridge.start()

  // Forward every backend message to the renderer
  bridge.on('message', (msg) => {
    mainWindow?.webContents.send('backend-message', msg)
  })

  // Once backend is ready, tell it where to store projects
  bridge.on('message', (msg) => {
    if (msg.event === 'ready') {
      bridge.send('set_data_dir', { path: dataDir })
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
