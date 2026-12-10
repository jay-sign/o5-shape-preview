import { app, BrowserWindow, ipcMain, shell, Menu, protocol, net, dialog, session } from 'electron'
import { join, resolve, sep, dirname, extname } from 'path'
import { pathToFileURL } from 'url'
import { readFile } from 'fs/promises'
import { existsSync, readdirSync, statSync, createReadStream } from 'fs'
import { PythonBridge } from './pythonBridge'

const MEDIA_MIME_TYPES = {
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
  '.mov': 'video/quicktime',
  '.mkv': 'video/x-matroska',
  '.avi': 'video/x-msvideo',
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
}

function createFileRangeResponse(filePath, rangeHeader, method = 'GET') {
  const stat = statSync(filePath)
  const size = stat.size
  const ext = extname(filePath).toLowerCase()
  const contentType = MEDIA_MIME_TYPES[ext] || 'application/octet-stream'

  const baseHeaders = {
    'Content-Type': contentType,
    'Accept-Ranges': 'bytes',
  }

  let status = 200
  let start = 0
  let end = size > 0 ? size - 1 : 0
  let contentLength = size

  if (rangeHeader) {
    const match = /^bytes=(\d*)-(\d*)$/i.exec(String(rangeHeader).trim())
    if (!match || (match[1] === '' && match[2] === '') || size === 0) {
      return new Response(null, {
        status: 416,
        headers: { 'Content-Range': `bytes */${size}` },
      })
    }
    if (match[1] === '') {
      const suffixLen = Number(match[2])
      start = Math.max(0, size - suffixLen)
      end = size - 1
    } else {
      start = Number(match[1])
      end = match[2] === '' ? size - 1 : Math.min(size - 1, Number(match[2]))
    }
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || start > end || start >= size) {
      return new Response(null, {
        status: 416,
        headers: { 'Content-Range': `bytes */${size}` },
      })
    }
    status = 206
    contentLength = end - start + 1
    baseHeaders['Content-Range'] = `bytes ${start}-${end}/${size}`
  }

  baseHeaders['Content-Length'] = String(contentLength)
  if (method === 'HEAD' || size === 0) {
    return new Response(null, { status, headers: baseHeaders })
  }

  let fileStream = null
  const body = new ReadableStream({
    start(controller) {
      fileStream = createReadStream(filePath, { start, end })
      fileStream.on('data', (chunk) => {
        try {
          controller.enqueue(chunk)
        } catch {
          fileStream?.destroy()
        }
      })
      fileStream.on('end', () => {
        try {
          controller.close()
        } catch {}
      })
      fileStream.on('error', (err) => {
        try {
          controller.error(err)
        } catch {}
      })
    },
    cancel() {
      if (fileStream && !fileStream.destroyed) {
        fileStream.destroy()
      }
    },
  })

  return new Response(body, { status, headers: baseHeaders })
}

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
    const res = resolve(candidate)
    approvedFileRoots.add(res)
    // If this candidate is inside an experiments/ or chats/ subfolder, also approve the enclosing project root
    if (res.includes(`${sep}experiments${sep}`) || res.includes(`${sep}chats${sep}`)) {
      const parts = res.split(sep)
      const expIdx = parts.findIndex((p) => p === 'experiments' || p === 'chats')
      if (expIdx > 0) {
        approvedFileRoots.add(parts.slice(0, expIdx).join(sep))
      }
    }
  } catch {}
}

const OPENABLE_EXTENSIONS = new Set([
  '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.mp4', '.webm', '.mov', '.mp3', '.wav',
  '.pdf', '.txt', '.md', '.json', '.csv', '.log', '.docx', '.pptx', '.xlsx',
  '.blend', '.glb', '.gltf', '.obj', '.stl', '.xml', '.usd', '.usda', '.usdz',
])

function isInsideApprovedRoot(candidate) {
  try {
    const resolved = resolve(candidate)
    const cmp = process.platform === 'win32' ? resolved.toLowerCase() : resolved
    return [...approvedFileRoots].some((root) => {
      const r = process.platform === 'win32' ? root.toLowerCase() : root
      return cmp === r || cmp.startsWith(r + sep)
    })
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
  if (typeof value.project_path === 'string') addApprovedFileRoot(value.project_path)
  if (typeof value.experiment_path === 'string') addApprovedFileRoot(value.experiment_path)
  if (value.project) rememberProjectPaths(value.project)
  if (value.data) rememberProjectPaths(value.data)
}

// Internal data directory for projects
const dataDir = process.env.O5_DATA_DIR
  ? resolve(process.env.O5_DATA_DIR)
  : isDev
    ? join(__dirname, '../..')
    : join(app.getPath('userData'), 'o5-shape-data')

function resolveAppIconPath() {
  const iconFile = process.platform === 'win32' ? 'icon.ico' : 'icon.png'
  const candidates = [
    join(__dirname, '../../resources', iconFile),
    join(process.resourcesPath, 'icons', iconFile),
    join(process.resourcesPath, 'resources', iconFile),
    join(app.getAppPath(), 'resources', iconFile),
  ]
  return candidates.find((p) => existsSync(p))
}

function createWindow() {
  Menu.setApplicationMenu(null)

  const windowIcon = resolveAppIconPath()
  if (process.platform === 'darwin' && isDev && windowIcon) {
    app.dock?.setIcon(windowIcon)
  }

  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    ...(windowIcon ? { icon: windowIcon } : {}),
    backgroundColor: '#121212',
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  })

  mainWindow.once('ready-to-show', () => {
    mainWindow?.show()
    mainWindow?.focus()
  })

  mainWindow.on('closed', () => {
    mainWindow = null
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

// Content-Security-Policy for the packaged app (dev keeps the Vite HMR channel open).
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'",
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' data: https://fonts.gstatic.com",
  "img-src 'self' data: blob: media:",
  "media-src 'self' blob: media:",
  "connect-src 'self' data: blob: media: http://127.0.0.1:* http://localhost:*",
  "frame-src 'self' http://127.0.0.1:* http://localhost:*",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'none'",
].join('; ')

app.whenReady().then(() => {
  if (!isDev) {
    session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
      callback({ responseHeaders: { ...details.responseHeaders, 'Content-Security-Policy': [CSP] } })
    })
  }
  addApprovedFileRoot(dataDir)
  addApprovedFileRoot(join(dataDir, 'projects'))
  addApprovedFileRoot(join(dataDir, 'demos'))
  addApprovedFileRoot(join(process.resourcesPath, 'starters'))
  addApprovedFileRoot(app.getPath('userData'))
  if (process.env.LOCALAPPDATA) {
    addApprovedFileRoot(join(process.env.LOCALAPPDATA, 'o5-shape-preview'))
  }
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
        const base = filePath.split(/[\\/]/).pop()
        const dir = dirname(filePath)
        const candidates = [
          join(dir, base),
          join(dir, '..', base),
          join(dir, '..', '..', base),
          join(dir, 'artifacts', base),
          join(dir, 'references', base),
          join(dir, '.snapshots', base),
          join(dir, 'snapshots', base),
          join(dir, '..', 'artifacts', base),
          join(dir, '..', 'references', base),
          join(dir, '..', '.snapshots', base),
          join(dir, '..', 'snapshots', base),
          join(dir, '..', '..', 'artifacts', base),
          join(dir, '..', '..', 'references', base),
          join(dir, '..', '..', '.snapshots', base),
          join(dir, '..', '..', 'snapshots', base),
          join(dir, '..', '..', '..', '.snapshots', base),
          join(dir, '..', '..', '..', 'snapshots', base),
          join(dir, '..', '..', '..', 'artifacts', base),
          join(dir, '..', '..', '..', 'references', base),
        ]
        let found = candidates.find((c) => existsSync(c))

        // Check snapshot prefix matching (e.g. tool_*_<base> or *_<base>)
        if (!found) {
          const snapshotDirs = [
            join(dir, '.snapshots'),
            join(dir, '..', '.snapshots'),
            join(dir, '..', '..', '.snapshots'),
          ]
          for (const sDir of snapshotDirs) {
            if (existsSync(sDir)) {
              try {
                const files = readdirSync(sDir)
                const match = files.find((f) => f === base || f.endsWith(`_${base}`))
                if (match) {
                  found = join(sDir, match)
                  break
                }
              } catch {}
            }
          }
        }

        // Check subdirectories in experiments/ if dir is project root or sibling
        if (!found) {
          const expsDir = existsSync(join(dir, 'experiments'))
            ? join(dir, 'experiments')
            : existsSync(join(dir, '..', 'experiments'))
            ? join(dir, '..', 'experiments')
            : null
          if (expsDir) {
            try {
              const exps = readdirSync(expsDir)
              for (const e of exps) {
                const expFolder = join(expsDir, e)
                const possible = [
                  join(expFolder, base),
                  join(expFolder, 'artifacts', base),
                ]
                const matched = possible.find((p) => existsSync(p))
                if (matched) {
                  found = matched
                  break
                }
                const snapDir = join(expFolder, '.snapshots')
                if (existsSync(snapDir)) {
                  try {
                    const snapFiles = readdirSync(snapDir)
                    const sMatch = snapFiles.find((f) => f === base || f.endsWith(`_${base}`))
                    if (sMatch) {
                      found = join(snapDir, sMatch)
                      break
                    }
                  } catch {}
                }
              }
            } catch {}
          }
        }

        if (found) {
          filePath = found
        } else {
          return new Response('File not found', { status: 404 })
        }
      }
      if (!isInsideApprovedRoot(filePath)) {
        return new Response('File access is not permitted', { status: 403 })
      }
      const mediaExt = extname(filePath).toLowerCase()
      if (MEDIA_MIME_TYPES[mediaExt]) {
        return createFileRangeResponse(filePath, request.headers.get('range'), request.method)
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

  // If the backend dies (a crashed solver, an out-of-memory kill), tell the UI instead of leaving it waiting
  // forever, and restart it a few times. A build that was running is lost; its status shows as interrupted.
  let backendRestarts = 0
  bridge.on('exit', (code, intentional) => {
    if (intentional) return
    isBackendReady = false
    const willRestart = backendRestarts < 3
    mainWindow?.webContents.send('backend-message', {
      event: 'error',
      data: {
        message: `The backend stopped unexpectedly (exit ${code}). ` +
          (willRestart ? 'Restarting it now; the run that was in progress was interrupted.' : 'Please restart the app.'),
      },
    })
    if (willRestart) {
      backendRestarts += 1
      setTimeout(() => bridge.start(), 1000 * backendRestarts)
    }
  })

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
    if (!filePath || !isInsideApprovedRoot(filePath)) return
    // Only open known document, media and 3D types. Anything else (a script or program an experiment wrote)
    // is revealed in the file manager instead of being launched.
    if (OPENABLE_EXTENSIONS.has(extname(String(filePath)).toLowerCase())) shell.openPath(filePath)
    else shell.showItemInFolder(filePath)
  })

  // Open an external URL in the user's default browser
  ipcMain.handle('open-url', (_event, url) => {
    if (typeof url === 'string' && /^https?:\/\//i.test(url)) shell.openExternal(url)
  })

  // Isolated Google login capture for optional Gemini Web cookies (4 Neon / 4 Carbon)
  let activeGeminiWebWin = null
  ipcMain.handle('capture-gemini-web-login', async () => {
    if (activeGeminiWebWin && !activeGeminiWebWin.isDestroyed()) {
      activeGeminiWebWin.focus()
      return { ok: false, error: 'A Google sign-in window is already open.' }
    }

    const partition = 'persist:gemini-web-auth'
    const authSes = session.fromPartition(partition)
    const REQUIRED_KEYS = ['__Secure-1PSID', '__Secure-3PSID', 'SID', 'SAPISID']

    const collectAuthCookies = async () => {
      const [googleCookies, geminiCookies] = await Promise.all([
        authSes.cookies.get({ domain: '.google.com' }),
        authSes.cookies.get({ url: 'https://gemini.google.com' }),
      ])
      const map = {}
      for (const c of [...googleCookies, ...geminiCookies]) {
        if (c?.name && c?.value) map[c.name] = c.value
      }
      const hasPrimary = Boolean(map['__Secure-1PSID'])
      const hasCompanion = REQUIRED_KEYS.slice(1).some((k) => Boolean(map[k]))
      return hasPrimary && hasCompanion ? map : null
    }

    const isSettledGeminiApp = (rawUrl) => {
      try {
        const parsed = new URL(String(rawUrl || ''))
        return parsed.hostname === 'gemini.google.com' && (parsed.pathname === '/app' || parsed.pathname.startsWith('/app/') || parsed.pathname === '/')
      } catch {
        return false
      }
    }

    return await new Promise((resolve) => {
      let settled = false
      let pollTimer = null
      const win = new BrowserWindow({
        width: 520,
        height: 680,
        minWidth: 420,
        minHeight: 540,
        parent: mainWindow || undefined,
        modal: Boolean(mainWindow),
        autoHideMenuBar: true,
        backgroundColor: '#121212',
        title: 'Connect Google Account — Gemini Web',
        webPreferences: {
          partition,
          contextIsolation: true,
          nodeIntegration: false,
          sandbox: true,
          webSecurity: true,
        },
      })
      activeGeminiWebWin = win

      const finish = (payload) => {
        if (settled) return
        settled = true
        if (pollTimer) clearInterval(pollTimer)
        if (activeGeminiWebWin === win) activeGeminiWebWin = null
        if (!win.isDestroyed()) {
          win.removeAllListeners('closed')
          win.close()
        }
        resolve(payload)
      }

      const tryComplete = async () => {
        if (settled || win.isDestroyed()) return
        const currentUrl = win.webContents.getURL()
        if (!isSettledGeminiApp(currentUrl)) return
        try {
          const cookies = await collectAuthCookies()
          if (cookies) {
            let avatarUrl = ''
            try {
              avatarUrl = await win.webContents.executeJavaScript(`(() => {
                try {
                  const imgs = Array.from(document.querySelectorAll('img'));
                  for (const img of imgs) {
                    const src = (img && img.src) || '';
                    if (/^https:\\/\\/lh\\d*\\.googleusercontent\\.com\\//i.test(src) && !src.includes('default-user')) {
                      return src;
                    }
                  }
                } catch {}
                return '';
              })()`, true)
            } catch {}
            finish({ ok: true, cookies, avatarUrl: typeof avatarUrl === 'string' ? avatarUrl : '' })
          }
        } catch {}
      }

      win.webContents.on('did-navigate', () => {
        setTimeout(tryComplete, 450)
      })
      win.webContents.on('did-finish-load', () => {
        setTimeout(tryComplete, 550)
      })
      pollTimer = setInterval(tryComplete, 900)

      win.on('closed', () => {
        if (!settled) {
          settled = true
          if (pollTimer) clearInterval(pollTimer)
          if (activeGeminiWebWin === win) activeGeminiWebWin = null
          resolve({ ok: false, cancelled: true })
        }
      })

      win.loadURL('https://gemini.google.com/app').catch((err) => {
        finish({ ok: false, error: err?.message || 'Failed to open Gemini login page.' })
      })
    })
  })

  ipcMain.handle('clear-gemini-web-login-session', async () => {
    try {
      const authSes = session.fromPartition('persist:gemini-web-auth')
      await authSes.clearStorageData({ storages: ['cookies'] })
      return { ok: true }
    } catch (err) {
      return { ok: false, error: err?.message || 'Failed to clear login session' }
    }
  })

  // Select a directory from system file picker
  ipcMain.handle('select-directory', async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ['openDirectory', 'createDirectory'],
      title: 'Select Project Folder',
    })
    if (!result.canceled && result.filePaths && result.filePaths.length > 0) {
      addApprovedFileRoot(result.filePaths[0])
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
    if (!bridge?.process) {
      isBackendReady = false
      cachedProjects = null
      backendRestarts = 0
      bridge?.start()
    }
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    bridge?.stop()
    app.quit()
  }
})

app.on('before-quit', () => {
  bridge?.stop()
})
