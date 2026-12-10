import { contextBridge, ipcRenderer, webUtils } from 'electron'

/**
 * Secure bridge between the renderer (React) and the main process.
 * Only exposes a minimal API — no direct Node.js or Electron access.
 */
contextBridge.exposeInMainWorld('api', {
  /**
   * Check if backend is already ready and retrieve cached projects.
   */
  getBackendStatus: () => ipcRenderer.invoke('get-backend-status'),

  /**
   * Send a request to the Python backend.
   * Returns the request ID (number) for tracking streaming events.
   */
  send: (method, params) => ipcRenderer.invoke('send-to-backend', method, params),

  /**
   * Send live steering guidance to an active generation.
   */
  sendGuidance: (message, files = []) =>
    ipcRenderer.invoke('send-to-backend', 'send_guidance', { message, files }),

  /**
   * Cancel a queued steering guidance message for the active generation.
   */
  cancelGuidance: (message) =>
    ipcRenderer.invoke('send-to-backend', 'cancel_guidance', { message }),

  /**
   * Resume/continue generation on an existing project.
   */
  resumeBuild: (slug, instruction = '', files = []) =>
    ipcRenderer.invoke('send-to-backend', 'resume_build', { slug, instruction, files }),

  createProject: (name, path) => ipcRenderer.invoke('send-to-backend', 'create_project', { name, path }),
  openProject: (path, name) => ipcRenderer.invoke('send-to-backend', 'open_project', { path, name }),
  listChats: (project) => ipcRenderer.invoke('send-to-backend', 'list_chats', { project }),
  newChat: (project, prompt) => ipcRenderer.invoke('send-to-backend', 'new_chat', { project, prompt }),
  getChat: (project, chatId) => ipcRenderer.invoke('send-to-backend', 'get_chat', { project, chat_id: chatId }),
  deleteChat: (project, chatId) => ipcRenderer.invoke('send-to-backend', 'delete_chat', { project, chat_id: chatId }),

  /**
   * Read a binary file from disk (for loading .glb into Three.js).
   * Returns an ArrayBuffer or null on error.
   */
  readFile: (filePath) => ipcRenderer.invoke('read-file', filePath),

  /**
   * Open a folder in the system file explorer.
   */
  openFolder: (folderPath) => ipcRenderer.invoke('open-folder', folderPath),

  /**
   * Select a project folder from the system file picker dialog.
   */
  selectDirectory: () => ipcRenderer.invoke('select-directory'),

  /**
   * Open a file (e.g. .blend) with the system default application.
   */
  openFile: (filePath) => ipcRenderer.invoke('open-file', filePath),

  /**
   * Open an external URL in the user's default browser.
   */
  openUrl: (url) => ipcRenderer.invoke('open-url', url),

  /**
   * Open an isolated Google sign-in window for optional Gemini Web cookie capture.
   */
  captureGeminiWebLogin: () => ipcRenderer.invoke('capture-gemini-web-login'),

  /**
   * Clear isolated Gemini Web login session cookies.
   */
  clearGeminiWebLoginSession: () => ipcRenderer.invoke('clear-gemini-web-login-session'),

  /**
   * Resolve the absolute disk path of a File from an <input type="file"> or a
   * drag-and-drop. `File.path` was removed in Electron 33 — this is the
   * documented replacement. Returns '' if the path can't be resolved.
   */
  getPathForFile: (file) => {
    try {
      return webUtils.getPathForFile(file)
    } catch {
      return ''
    }
  },

  /**
   * Get the absolute disk path for bundled starter template images.
   */
  getStarterAssetPath: (filename) => ipcRenderer.invoke('get-starter-asset-path', filename),

  /**
   * Listen for messages from the Python backend.
   * Returns a cleanup function to remove the listener.
   */
  onBackendMessage: (callback) => {
    const handler = (_event, msg) => callback(msg)
    ipcRenderer.on('backend-message', handler)
    return () => ipcRenderer.removeListener('backend-message', handler)
  },

  /** Remove all backend message listeners. */
  removeAllBackendListeners: () => {
    ipcRenderer.removeAllListeners('backend-message')
  },
})
