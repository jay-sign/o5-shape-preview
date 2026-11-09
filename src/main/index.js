import { app, BrowserWindow, ipcMain, shell, Menu, protocol, net, dialog } from 'electron'
import { join, resolve, sep } from 'path'
import { pathToFileURL } from 'url'
import { readFile } from 'fs/promises'
import { existsSync } from 'fs'
import { PythonBridge } from './pythonBridge'

// Prefer GPU acceleration for the 3D viewer. Machines that need the legacy
// fallback can opt in without penalizing every user.
if (process.env.O5_SHAPE_DISABLE_GPU === '1') app.disableHardwareAcceleration()

// Register media protocol scheme as privileged before app is ready
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'media',
    privileges: {
      secure: true,
      standard: true,
      supportFetchAPI: true,
      corsEnabled: true,
      bypassCSP: false,
      stream: true,
    },
  },
])

const isDev = !app.isPackaged

let mainWindow
let bridge
const approvedFileRoots = new Set()

function addApprovedFileRoot(candidate) {
  if (!candidate) return
  try {
    approvedFileRoots.add(resolve(candidate))
  } catch {}
}

function isInsideApprovedRoot(candidate) {
  try {
    const resolved = resolve(candidate)
    return [...approvedFileRoots].some((root) => resolved === root || resolved.startsWith(root + sep))
  } catch {
    return false
  }
}

function rememberProjectPaths(value) {
  if (!value) return
  if (Array.isArray(value)) {
    value.forEach(rememberProjectPaths)
    return
  }
  if (typeof value !== 'object') return
  if (typeof value.path === 'string') addApprovedFileRoot(value.path)
  if (typeof value.project_dir === 'string') addApprovedFileRoot(value.project_dir)
  if (value.project) rememberProjectPaths(value.project)
  if (value.data) rememberProjectPaths(value.data)
}

// Internal data directory for projects
const dataDir = isDev
  ? join(__dirname, '../..')
  : join(app.getPath('userData'), 'o5-shape-data')

function createWindow() {
  Menu.setApplicationMenu(null)

  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    icon: join(__dirname, '../../resources/icon.ico'),
    backgroundColor: '#121212',
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  })

  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
    mainWindow.focus()
  })

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url)
    return { action: 'deny' }
  })
  mainWindow.webContents.on('will-navigate', (event, url) => {
    const allowed = isDev
      ? url.startsWith(process.env.ELECTRON_RENDERER_URL || '')
      : url.startsWith('file:')
    if (!allowed) event.preventDefault()
  })

  // Keyboard shortcut to toggle DevTools (F12 or Ctrl+Shift+I) or Reload (F5 or Ctrl+R)
  mainWindow.webContents.on('before-input-event', (event, input) => {
    if (input.key === 'F12' || (input.control && input.shift && input.key.toLowerCase() === 'i')) {
      mainWindow.webContents.toggleDevTools()
      event.preventDefault()
    }
    if (input.key === 'F5' || (input.control && input.key.toLowerCase() === 'r')) {
      mainWindow.webContents.reload()
      event.preventDefault()
    }
  })

  // Forward renderer console logs to Electron terminal
  mainWindow.webContents.on('console-message', (_e, level, message, line, sourceId) => {
    console.log(`[Renderer] ${message} (${sourceId}:${line})`)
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
  addApprovedFileRoot(dataDir)
  addApprovedFileRoot(join(process.resourcesPath, 'starters'))
  // Catch all child webContents (such as explorer iframes)
  app.on('web-contents-created', (_event, contents) => {
    contents.on('console-message', (_e, level, message, line, sourceId) => {
      console.log(`[Child WebContents ${contents.id}] ${message} (${sourceId}:${line})`)
    })
    contents.on('did-fail-load', (_e, errorCode, errorDescription, validatedURL) => {
      console.error(`[Child WebContents ${contents.id} FAIL LOAD] ${validatedURL}: ${errorDescription} (${errorCode})`)
      if (
        validatedURL &&
        (validatedURL.includes('127.0.0.1') || validatedURL.includes('localhost')) &&
        [-15, -102, -101, -105].includes(errorCode)
      ) {
        setTimeout(() => {
          if (!contents.isDestroyed()) {
            console.log(`[Child WebContents ${contents.id}] Retrying connection to ${validatedURL}...`)
            contents.loadURL(validatedURL).catch(() => {})
          }
        }, 400)
      }
    })
  })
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
        // Also check if the asset is inside an artifacts/ or references/ subdirectory
        const dir = join(filePath, '..')
        const base = filePath.split(/[\\/]/).pop()
        const candArtifacts = join(dir, 'artifacts', base)
        const candReferences = join(dir, 'references', base)
        if (existsSync(candArtifacts)) {
          filePath = candArtifacts
        } else if (existsSync(candReferences)) {
          filePath = candReferences
        } else {
          return new Response('File not found', { status: 404 })
        }
      }
      if (!isInsideApprovedRoot(filePath)) {
        return new Response('File access is not permitted', { status: 403 })
      }
      return await net.fetch(pathToFileURL(filePath).toString(), {
        headers: request.headers
      }).catch(() => {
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
    rememberProjectPaths(msg?.data)
    rememberProjectPaths(msg?.result)
    rememberProjectPaths(msg?.projects)
    if (msg.event === 'ready') {
      bridge.send('set_data_dir', { path: dataDir })
      // Hold ready notification to renderer until set_data_dir has initialized projects
      return
    }
    if (msg.result && Array.isArray(msg.result)) {
      cachedProjects = msg.result
      if (!isBackendReady) {
        isBackendReady = true
        mainWindow?.webContents.send('backend-message', { event: 'ready', projects: cachedProjects })
      }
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
      if (!isInsideApprovedRoot(filePath)) return null
      const buffer = await readFile(filePath)
      return buffer
    } catch (err) {
      console.error('[read-file] Error:', err.message)
      return null
    }
  })

  // Open a folder in the system file explorer
  ipcMain.handle('open-folder', (_event, folderPath) => {
    if (folderPath && isInsideApprovedRoot(folderPath)) shell.openPath(folderPath)
  })

  // Open a file (e.g. .blend) with the system default application
  ipcMain.handle('open-file', (_event, filePath) => {
    if (filePath && isInsideApprovedRoot(filePath)) shell.openPath(filePath)
  })

  // Open an external URL in the user's default browser
  ipcMain.handle('open-url', (_event, url) => {
    if (typeof url === 'string' && /^https?:\/\//i.test(url)) shell.openExternal(url)
  })

  // Select a directory from system file picker
  ipcMain.handle('select-directory', async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ['openDirectory', 'createDirectory'],
      title: 'Select Project Folder',
    })
    if (!result.canceled && result.filePaths && result.filePaths.length > 0) {
      return result.filePaths[0]
    }
    return null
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
