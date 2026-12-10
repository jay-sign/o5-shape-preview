import { spawn } from 'child_process'
import { join, delimiter } from 'path'
import { existsSync } from 'fs'
import { EventEmitter } from 'events'

/**
 * Manages the Python backend child process.
 *
 * Communication is via stdin/stdout JSON-RPC:
 * - Electron writes JSON lines to Python's stdin
 * - Python writes JSON lines to stdout (events + responses)
 * - Python writes debug logs to stderr
 */
export class PythonBridge extends EventEmitter {
  constructor(isDev) {
    super()
    this.isDev = isDev
    this.process = null
    this.requestId = 0
    this.buffer = '' // partial-line buffer for stdout
    this.stopping = false
  }

  start() {
    this.stopping = false
    let command, args, cwd, customEnv = {}

    if (this.isDev) {
      // Development — run server.py with the project's venv Python
      const root = join(__dirname, '../..')
      command =
        process.platform === 'win32'
          ? join(root, '.venv', 'Scripts', 'python.exe')
          : join(root, '.venv', 'bin', 'python')

      if (!existsSync(command)) {
        const parentCandidate =
          process.platform === 'win32'
            ? join(root, '..', '..', '.venv', 'Scripts', 'python.exe')
            : join(root, '..', '..', '.venv', 'bin', 'python')
        if (existsSync(parentCandidate)) {
          command = parentCandidate
        }
      }
      args = [join(root, 'server.py')]
      cwd = root
    } else {
      // Production — run embedded standalone Python with bundled server.py
      const backendDir = join(process.resourcesPath, 'backend')
      const pythonDir = join(backendDir, 'python')
      
      let sitePackages = join(pythonDir, 'Lib', 'site-packages')
      if (!existsSync(sitePackages)) {
        sitePackages = join(pythonDir, 'lib', 'python3.11', 'site-packages')
      }
      if (!existsSync(sitePackages)) {
        sitePackages = join(pythonDir, 'lib', 'site-packages')
      }
      
      const pythonCandidates =
        process.platform === 'win32'
          ? [join(pythonDir, 'python.exe'), join(pythonDir, 'Scripts', 'python.exe')]
          : [
              join(pythonDir, 'bin', 'python3'),
              join(pythonDir, 'bin', 'python3.11'),
              join(pythonDir, 'bin', 'python'),
            ]
      command = pythonCandidates.find((p) => existsSync(p)) || pythonCandidates[0]

      const serverScript = existsSync(join(backendDir, 'server.py'))
        ? join(backendDir, 'server.py')
        : join(backendDir, 'server.pyc')
      args = [serverScript]
      cwd = backendDir
      customEnv = {
        PYTHONHOME: pythonDir,
        PYTHONPATH: `${backendDir}${delimiter}${sitePackages}`,
      }
      const pythonLibDir = join(pythonDir, 'lib')
      if (process.platform === 'linux') {
        customEnv.LD_LIBRARY_PATH = process.env.LD_LIBRARY_PATH
          ? `${pythonLibDir}${delimiter}${process.env.LD_LIBRARY_PATH}`
          : pythonLibDir
      } else if (process.platform === 'darwin') {
        customEnv.DYLD_FALLBACK_LIBRARY_PATH = process.env.DYLD_FALLBACK_LIBRARY_PATH
          ? `${pythonLibDir}${delimiter}${process.env.DYLD_FALLBACK_LIBRARY_PATH}`
          : pythonLibDir
      }
    }

    console.log(`[PythonBridge] Starting: ${command} ${args.join(' ')}`)

    this.process = spawn(command, args, {
      stdio: ['pipe', 'pipe', 'pipe'],
      cwd,
      env: {
        ...process.env,
        PYTHONUNBUFFERED: '1',
        PYTHONIOENCODING: 'utf-8',
        PYTHONUTF8: '1',
        ...customEnv,
      },
    })

    // Parse stdout line-by-line as JSON-RPC messages with high-performance Buffer chunking
    let parts = []
    this.process.stdout.on('data', (chunk) => {
      let start = 0
      let idx
      while ((idx = chunk.indexOf(10, start)) !== -1) {
        parts.push(chunk.subarray(start, idx))
        const lineBuf = Buffer.concat(parts)
        parts = []
        start = idx + 1

        const trimmed = lineBuf.toString('utf8').trim()
        if (!trimmed) continue
        try {
          this.emit('message', JSON.parse(trimmed))
        } catch (err) {
          // Check if this looks like a JSON message that failed due to non-standard tokens (e.g. unquoted NaN)
          if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
            try {
              const healed = trimmed.replace(/(?<=[:\[,\s])(?:NaN|Infinity|-Infinity)(?=[,\}\]\s])/g, 'null')
              const parsed = JSON.parse(healed)
              console.warn('[PythonBridge] Self-healed invalid non-standard tokens in JSON line:', err.message)
              this.emit('message', parsed)
              continue
            } catch (healErr) {
              console.error('[PythonBridge] Malformed JSON message from backend:', healErr.message, trimmed.slice(0, 200))
            }
          }
          // Not valid JSON — stray print() output, ignore
        }
      }
      if (start < chunk.length) {
        parts.push(chunk.subarray(start))
      }
    })

    // Pipe stderr through to Electron's console
    this.process.stderr.on('data', (chunk) => {
      process.stderr.write(chunk)
    })

    this.process.on('exit', (code) => {
      console.log(`[PythonBridge] Exited (code ${code})`)
      this.process = null
      this.emit('exit', code, this.stopping)
    })

    this.process.on('error', (err) => {
      console.error('[PythonBridge] Spawn error:', err.message)
      this.emit('error', err)
    })
  }

  /**
   * Send a JSON-RPC message to the Python backend.
   * Returns the auto-incremented request ID.
   */
  send(method, params = {}) {
    if (!this.process || !this.process.stdin || !this.process.stdin.writable) return -1
    const id = ++this.requestId
    try {
      this.process.stdin.write(JSON.stringify({ id, method, params }) + '\n')
      return id
    } catch (err) {
      console.error('[PythonBridge] Failed to write to stdin:', err)
      return -1
    }
  }

  stop() {
    this.stopping = true
    if (this.process) {
      try {
        this.process.stdin.end()
      } catch { /* already closed */ }
      this.process.kill()
      this.process = null
    }
  }
}
