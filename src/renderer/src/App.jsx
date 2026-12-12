import { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import Sidebar from './components/Sidebar'
import ProjectView from './components/ProjectView'
import SceneViewer from './components/SceneViewer'
import ExplorerViewer from './components/ExplorerViewer'
import { RenameModal, DeleteConfirmModal } from './components/Modals'
import SettingsView from './components/o5/SettingsView'
import { DEFAULT_AI_CONFIG } from './utils/aiConfig'

function extractProjectDuration(project) {
  if (!project) return 0
  const parsedDur = typeof project.duration === 'number' ? project.duration : parseFloat(project.duration)
  if (typeof parsedDur === 'number' && !isNaN(parsedDur) && parsedDur > 0) {
    return parsedDur
  }
  const log = Array.isArray(project.log) ? project.log : []
  if (log.length > 0) {
    const times = log.map((e) => typeof e?.time === 'number' ? e.time : null).filter(Boolean)
    if (times.length >= 2) {
      const delta = Math.max(...times) - Math.min(...times)
      if (delta > 0 && delta < 14400) return delta
    } else if (times.length === 1 && typeof project.created === 'number') {
      const delta = times[0] - project.created
      if (delta > 0 && delta < 14400) return delta
    }
    const elapseds = log.map((e) => typeof e?.elapsed === 'number' ? e.elapsed : null).filter(Boolean)
    if (elapseds.length > 0) {
      const sum = elapseds.reduce((a, b) => a + b, 0)
      if (sum > 0) return sum
    }
  }
  if (typeof project.created === 'number' && typeof project.completed === 'number') {
    const delta = project.completed - project.created
    if (delta > 0 && delta < 14400) return delta
  }
  return 0
}

let logSeq = 0
const nextLogId = () => `l${++logSeq}`

export default function App() {
  const [projects, setProjects] = useState([])
  const [projectsLoaded, setProjectsLoaded] = useState(false)
  const [backendReady, setBackendReady] = useState(false)
  const [backendTimedOut, setBackendTimedOut] = useState(false)

  // Target project (the 3D world to prompt on) & inspected chat state
  const [targetProjectSlug, setTargetProjectSlug] = useState(null)
  const [activeChatId, setActiveChatId] = useState(null)
  const [openChat, setOpenChat] = useState(null) // loaded chat data when inspecting a run
  const [loadingChatId, setLoadingChatId] = useState(null) // experiment ID currently loading
  const [isGenerating, setIsGenerating] = useState(false)
  const [generatingSlug, setGeneratingSlug] = useState(null)
  const [generatingChatId, setGeneratingChatId] = useState(null)
  const [generatingStartTime, setGeneratingStartTime] = useState(null)
  const [liveLog, setLiveLog] = useState([])         // live activity during generation
  const [liveText, setLiveText] = useState('')        // live AI text during generation
  const [livePrompt, setLivePrompt] = useState('')    // prompt text for current generation
  const [liveFiles, setLiveFiles] = useState([])      // attached reference files for current generation
  const [liveProjectPath, setLiveProjectPath] = useState(null) // absolute directory of active generation
  const [liveExperimentPath, setLiveExperimentPath] = useState(null) // active experiment directory (updated on chat_rebound)
  const [liveArtifacts, setLiveArtifacts] = useState([]) // live on-disk deliverables pushed by backend
  const [liveGlbPath, setLiveGlbPath] = useState(null)
  const [liveBlendPath, setLiveBlendPath] = useState(null)
  const [isCancelling, setIsCancelling] = useState(false)
  const [aiConfig, setAiConfig] = useState(() => window.__o5AiConfig || DEFAULT_AI_CONFIG)
  const [computeConfig, setComputeConfig] = useState(() => window.__o5ComputeConfig || null)
  const [appInfo, setAppInfo] = useState(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [settingsSection, setSettingsSection] = useState('models')
  const [pendingComputePolicy, setPendingComputePolicy] = useState(null)

  const applyAiConfigSnapshot = useCallback((snap) => {
    if (!snap || typeof snap !== 'object') return
    window.__o5AiConfig = snap
    setAiConfig(snap)
    window.dispatchEvent(new CustomEvent('o5:ai-updated', { detail: snap }))
  }, [])

  const applyComputeConfigSnapshot = useCallback((cfg) => {
    if (!cfg || typeof cfg !== 'object') return
    const effectivePolicy = cfg.configured ? (cfg.policy || 'device') : 'device'
    const detail = { ...cfg, policy: effectivePolicy }
    try {
      localStorage.setItem('o5_compute_policy', effectivePolicy)
    } catch {}
    window.__o5ComputeConfig = detail
    setComputeConfig(detail)
    window.dispatchEvent(new CustomEvent('o5:compute-updated', { detail }))
  }, [])

  const openSettings = useCallback((section = 'models', pendingPolicy = null) => {
    setSettingsSection(section || 'models')
    setPendingComputePolicy(pendingPolicy || null)
    setSettingsOpen(true)
    window.api?.send?.('get_app_info', {})
  }, [])

  const closeSettings = useCallback(() => {
    setSettingsOpen(false)
    setPendingComputePolicy(null)
  }, [])

  // Derived target project object
  const targetProject = useMemo(() => {
    return projects.find((p) => p.slug === targetProjectSlug) || null
  }, [projects, targetProjectSlug])

  // The backend message handler is installed once, so it can't read state
  // directly — livePrompt would be frozen at its initial '' and every new
  // sidebar entry would have a blank title until the next list_projects.
  const livePromptRef = useRef('')
  const liveFilesRef = useRef([])
  const liveArtifactsRef = useRef([])
  const liveExperimentPathRef = useRef(null)
  const appMountTimeRef = useRef(Date.now())

  // Transition away from splash loading screen once backend is ready AND projects are loaded
  useEffect(() => {
    if (backendReady && (projectsLoaded || projects.length > 0)) {
      window.__appReady = true
      const elapsed = Date.now() - appMountTimeRef.current
      const minSplashTime = 550 // Snappy, clean, minimalist display
      const delay = Math.max(0, minSplashTime - elapsed)
      const timer = setTimeout(() => {
        if (typeof window.finishLoading === 'function') {
          window.finishLoading()
        }
      }, delay)
      return () => clearTimeout(timer)
    }
  }, [backendReady, projectsLoaded, projects.length])

  // Failsafe: dismiss splash after 15s max even if backend connection was delayed
  useEffect(() => {
    const failsafe = setTimeout(() => {
      window.__appReady = true
      setBackendTimedOut(true)
      if (typeof window.finishLoading === 'function') {
        window.finishLoading()
      }
    }, 15000)
    return () => clearTimeout(failsafe)
  }, [])
  const initialProjectSelectedRef = useRef(false)
  const isGeneratingRef = useRef(false)
  const activeBuildReqIdRef = useRef(null)
  const pendingGuidanceReqsRef = useRef(new Map())
  const targetProjectSlugRef = useRef(null)
  const activeChatIdRef = useRef(null)
  const openChatRef = useRef(null)
  const generatingBaseChatRef = useRef(null)
  const generatingSlugRef = useRef(null)
  const generatingChatIdRef = useRef(null)
  const navEpochRef = useRef(0)
  const lastRequestedChatRef = useRef(null)
  const liveLogRef = useRef([])
  const liveTextRef = useRef('')

  useEffect(() => { isGeneratingRef.current = isGenerating }, [isGenerating])
  useEffect(() => { targetProjectSlugRef.current = targetProjectSlug }, [targetProjectSlug])
  useEffect(() => { activeChatIdRef.current = activeChatId }, [activeChatId])
  useEffect(() => { openChatRef.current = openChat }, [openChat])
  useEffect(() => { generatingSlugRef.current = generatingSlug }, [generatingSlug])
  useEffect(() => { generatingChatIdRef.current = generatingChatId }, [generatingChatId])
  useEffect(() => { liveLogRef.current = liveLog }, [liveLog])
  useEffect(() => { liveTextRef.current = liveText }, [liveText])

  // Viewer / Explorer
  const [viewMode, setViewMode] = useState('project') // 'project' | 'viewer' | 'explorer'
  const [viewerGlbPath, setViewerGlbPath] = useState(null)
  const [explorerProject, setExplorerProject] = useState(null)

  // Modals
  const [renameTarget, setRenameTarget] = useState(null) // { slug, prompt }
  const [deleteTarget, setDeleteTarget] = useState(null) // { slug, prompt }

  useEffect(() => {
    const onOpenSettings = (e) => {
      openSettings(e?.detail?.section || 'models', e?.detail?.pendingPolicy || null)
    }
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === ',') {
        e.preventDefault()
        setSettingsOpen((prev) => {
          if (!prev) window.api?.send?.('get_app_info', {})
          else setPendingComputePolicy(null)
          return !prev
        })
      } else if (e.key === 'Escape' && settingsOpen && !renameTarget && !deleteTarget) {
        closeSettings()
      }
    }
    window.addEventListener('o5:open-settings', onOpenSettings)
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('o5:open-settings', onOpenSettings)
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [openSettings, closeSettings, settingsOpen, renameTarget, deleteTarget])

  // Service status (Kill Switch / Maintenance)
  const [serviceStatus, setServiceStatus] = useState(null) // { enabled: boolean, message: string }

  // Sidebar collapsed rail state (toggled via button or Cmd/Ctrl+B)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  // Auto-collapse: narrow windows, and mid-size windows while an artifact is open beside the chat.
  // Expanding it by hand wins until the condition clears.
  const [winW, setWinW] = useState(() => window.innerWidth)
  const [viewerOpen, setViewerOpen] = useState(false)
  const [autoDismissed, setAutoDismissed] = useState(false)
  useEffect(() => {
    const onResize = () => setWinW(window.innerWidth)
    const onViewer = (e) => setViewerOpen(Boolean(e.detail))
    window.addEventListener('resize', onResize)
    window.addEventListener('o5:viewer', onViewer)
    return () => {
      window.removeEventListener('resize', onResize)
      window.removeEventListener('o5:viewer', onViewer)
    }
  }, [])
  const autoCollapseWanted = winW <= 900 || (viewerOpen && winW < 1700)
  useEffect(() => { if (!autoCollapseWanted) setAutoDismissed(false) }, [autoCollapseWanted])
  const sidebarIsCollapsed = sidebarCollapsed || (autoCollapseWanted && !autoDismissed)
  const toggleSidebar = useCallback(() => {
    if (autoCollapseWanted && !autoDismissed && !sidebarCollapsed) setAutoDismissed(true)
    else setSidebarCollapsed((v) => !v)
  }, [autoCollapseWanted, autoDismissed, sidebarCollapsed])

  // ── Backend message handler ──────────────────────────────────────────

  useEffect(() => {
    if (!window.api) return

    let computeRequested = false
    const requestInitialData = (status) => {
      setBackendReady(true)
      if (status.projects && Array.isArray(status.projects)) {
        setProjects((prev) => prev.length === 0 ? status.projects : prev)
        if (status.projects.length > 0) setProjectsLoaded(true)
      }
      window.api.send('list_projects', {})
      if (!computeRequested) {
        computeRequested = true
        window.api.send('get_compute_config', {})
        window.api.send('get_ai_config', {})
        window.api.send('get_app_info', {})
      }
    }

    // 1. Immediate startup check: query if backend is already ready
    window.api.getBackendStatus?.().then((status) => {
      if (status?.ready) {
        requestInitialData(status)
      }
    }).catch((err) => console.warn('[App] Error querying backend status:', err))

    // 2. Fallback startup probe: if backend is not ready, poll every 600ms (stops once ready)
    const startupInterval = setInterval(() => {
      window.api.getBackendStatus?.().then((status) => {
        if (status?.ready) {
          requestInitialData(status)
          clearInterval(startupInterval)
        }
      }).catch(() => {})
    }, 600)

    const cleanup = window.api.onBackendMessage((msg) => {
      if (msg.event === 'ready') {
        setBackendReady(true)
        if (msg.projects && Array.isArray(msg.projects)) {
          setProjects(msg.projects)
          setProjectsLoaded(true)
        }
        window.api.send('list_projects', {})
        clearInterval(startupInterval)
        return
      }

      // Handle results from get_project / list_projects / list_chats / get_chat / new_chat / list_experiments / get_experiment
      if ('error' in msg && !msg.event) {
        setLoadingChatId(null)
        if (msg.id != null && pendingGuidanceReqsRef.current.has(msg.id)) {
          const guidanceEntry = pendingGuidanceReqsRef.current.get(msg.id)
          pendingGuidanceReqsRef.current.delete(msg.id)
          console.warn('Guidance rejected by backend:', msg.error, guidanceEntry)
          window.dispatchEvent(new CustomEvent('o5:guidance-rejected', {
            detail: { ...(guidanceEntry || {}), error: msg.error },
          }))
          return
        }
        if (msg.id != null && msg.id === activeBuildReqIdRef.current) {
          activeBuildReqIdRef.current = null
          setIsGenerating(false)
          isGeneratingRef.current = false
          setIsCancelling(false)
          setGeneratingSlug(null)
          setGeneratingChatId(null)
          generatingSlugRef.current = null
          generatingChatIdRef.current = null
        }
        return
      }

      if ('result' in msg) {
        if (msg.id != null && pendingGuidanceReqsRef.current.has(msg.id)) {
          pendingGuidanceReqsRef.current.delete(msg.id)
        }
        if (msg.result?.started === false) {
          if (msg.id != null && msg.id === activeBuildReqIdRef.current) {
            activeBuildReqIdRef.current = null
            setIsGenerating(false)
            isGeneratingRef.current = false
            setIsCancelling(false)
            setGeneratingSlug(null)
            setGeneratingChatId(null)
            generatingSlugRef.current = null
            generatingChatIdRef.current = null
            const errMsg = msg.result?.error || 'Could not start generation'
            setOpenChat((prev) => (prev && prev.status === 'error' ? prev : {
              id: 'err_' + Date.now(),
              experiment_id: null,
              chat_id: null,
              slug: targetProjectSlugRef.current,
              project_slug: targetProjectSlugRef.current,
              name: 'Build failed',
              prompt: livePromptRef.current || 'Build failed',
              status: 'error',
              error: errMsg,
              created: Date.now() / 1000,
              artifacts: [],
              has_blend: false,
              has_glb: false,
              log: [],
            }))
          }
          return
        }
        if (Array.isArray(msg.result)) {
          setProjects(msg.result)
          setProjectsLoaded(true)
          setBackendReady(true)
          clearInterval(startupInterval)
          window.api?.send?.('get_compute_config', {})
          window.api?.send?.('get_ai_config', {})
          window.api?.send?.('get_app_info', {})
          if (!initialProjectSelectedRef.current) {
            initialProjectSelectedRef.current = true
            // Land on clean home screen ("What should we test?") on app startup; do not auto-open a past chat
            setActiveChatId(null)
            activeChatIdRef.current = null
            setOpenChat(null)
            openChatRef.current = null
            setLoadingChatId(null)
          }
        } else if (msg.result && typeof msg.result.configured === 'boolean' && 'active_provider' in msg.result) {
          applyComputeConfigSnapshot(msg.result)
        } else if (msg.result && typeof msg.result.projects_dir === 'string' && 'data_dir' in msg.result) {
          setAppInfo(msg.result)
        } else if (msg.result && typeof msg.result.client_type === 'string' && msg.result.accounts) {
          applyAiConfigSnapshot(msg.result)
        } else if (msg.result?.type === 'open_project') {
          const proj = msg.result.project || msg.result.data || msg.result
          const slug = msg.result.slug || proj?.slug
          if (slug) {
            setTargetProjectSlug(slug)
          }
          setActiveChatId(null)
          setOpenChat(null)
          setLoadingChatId(null)
          setViewMode('project')
          if (proj?.slug) {
            setProjects((prev) => {
              const exists = prev.some((p) => p.slug === proj.slug)
              if (exists) {
                return prev.map((p) => (p.slug === proj.slug ? { ...p, ...proj } : p))
              }
              return [proj, ...prev]
            })
          }
        } else if (msg.result?.type === 'project') {
          const projData = msg.result.data
          setLoadingChatId(null)
          if (projData?.slug) {
            setProjects((prev) =>
              prev.map((p) => (p.slug === projData.slug ? { ...p, ...projData } : p))
            )
            const isGeneratingCurrentProj = Boolean(
              isGeneratingRef.current && generatingSlugRef.current === projData.slug
            )
            if (targetProjectSlugRef.current === projData.slug && !openChatRef.current && !isGeneratingCurrentProj) {
              const exps = projData.experiments || projData.chats || []
              if (exps.length > 0) {
                const targetExp = exps[0]
                const expId = targetExp.experiment_id || targetExp.chat_id || targetExp.id || 'world_setup'
                setActiveChatId(expId)
                activeChatIdRef.current = expId
                navEpochRef.current += 1
                lastRequestedChatRef.current = { epoch: navEpochRef.current, slug: projData.slug, expId }
                window.api.send('get_chat', { project: projData.slug, experiment_id: expId, chat_id: expId })
              }
            }
          }
        } else if (msg.result?.type === 'chat' || msg.result?.type === 'experiment') {
          const chatData = msg.result.data || msg.result.experiment || msg.result.chat
          const resSlug = chatData?.project_slug || chatData?.slug || null
          const expId = chatData?.experiment_id || chatData?.chat_id || chatData?.id || null
          const pendingReq = lastRequestedChatRef.current
          if (pendingReq && expId === pendingReq.expId && (!resSlug || !pendingReq.slug || resSlug === pendingReq.slug)) {
            const isStale = pendingReq.epoch !== navEpochRef.current
            lastRequestedChatRef.current = null
            if (isStale) {
              setLoadingChatId(null)
              return
            }
          }
          const isRunningThisChat = Boolean(
            isGeneratingRef.current &&
            expId &&
            generatingChatIdRef.current === expId &&
            (!generatingSlugRef.current || !resSlug || generatingSlugRef.current === resSlug)
          )
          const normalizedChatData = isRunningThisChat ? { ...chatData, status: 'generating', error: null } : chatData
          if (normalizedChatData?.project_slug) {
            setTargetProjectSlug(normalizedChatData.project_slug)
            targetProjectSlugRef.current = normalizedChatData.project_slug
          } else if (normalizedChatData?.slug) {
            setTargetProjectSlug(normalizedChatData.slug)
            targetProjectSlugRef.current = normalizedChatData.slug
          }
          if (expId) {
            setActiveChatId(expId)
            activeChatIdRef.current = expId
          }
          setOpenChat((prev) => {
            if (!prev) {
              openChatRef.current = normalizedChatData
              if (isRunningThisChat) generatingBaseChatRef.current = normalizedChatData
              return normalizedChatData
            }
            const isSameChat = Boolean(
              (normalizedChatData.experiment_id && (prev.experiment_id === normalizedChatData.experiment_id || prev.id === normalizedChatData.experiment_id)) ||
              (normalizedChatData.chat_id && (prev.chat_id === normalizedChatData.chat_id || prev.id === normalizedChatData.chat_id)) ||
              (normalizedChatData.id && prev.id === normalizedChatData.id)
            )
            if (!isSameChat) {
              openChatRef.current = normalizedChatData
              if (isRunningThisChat) generatingBaseChatRef.current = normalizedChatData
              return normalizedChatData
            }
            const merged = {
              ...prev,
              ...normalizedChatData,
              log: (Array.isArray(normalizedChatData?.log) && normalizedChatData.log.length > 0) ? normalizedChatData.log : (prev.log || []),
              text: normalizedChatData?.text || prev.text || '',
              prompt: normalizedChatData?.prompt || prev.prompt || '',
              files: (Array.isArray(normalizedChatData?.files) && normalizedChatData.files.length > 0) ? normalizedChatData.files : (prev.files || []),
              artifacts: (Array.isArray(normalizedChatData?.artifacts) && normalizedChatData.artifacts.length > 0) ? normalizedChatData.artifacts : (prev.artifacts || []),
              conversation_messages: (Array.isArray(normalizedChatData?.conversation_messages) && normalizedChatData.conversation_messages.length > 0)
                ? normalizedChatData.conversation_messages
                : (prev.conversation_messages || []),
              blend_path: normalizedChatData?.blend_path || prev.blend_path || null,
              glb_path: normalizedChatData?.glb_path || prev.glb_path || null,
              has_blend: Boolean(normalizedChatData?.blend_path || prev.blend_path || normalizedChatData?.has_blend || prev.has_blend),
              has_glb: Boolean(normalizedChatData?.glb_path || prev.glb_path || normalizedChatData?.has_glb || prev.has_glb),
            }
            openChatRef.current = merged
            if (isRunningThisChat) generatingBaseChatRef.current = merged
            return merged
          })
          if (!isGeneratingRef.current) {
            setLiveLog([])
            liveLogRef.current = []
            setLivePrompt('')
            livePromptRef.current = ''
            setLiveText('')
            liveTextRef.current = ''
          }
          setLoadingChatId(null)
        } else if (msg.result?.type === 'chats' || msg.result?.type === 'experiments') {
          const expList = msg.result.data || msg.result.experiments || msg.result.chats || []
          setProjects((prev) =>
            prev.map((p) =>
              p.slug === msg.result.project
                ? {
                    ...p,
                    experiments: expList,
                    chats: expList,
                    experiment_count: expList.length,
                    chat_count: expList.length,
                  }
                : p
            )
          )
        } else if (msg.result?.type === 'new_chat' || msg.result?.type === 'new_experiment') {
          setTargetProjectSlug(msg.result.project)
          const newId = msg.result.experiment_id || msg.result.chat_id
          setActiveChatId(newId)
          setOpenChat(null)
          setLoadingChatId(null)
        } else if (msg.result?.new_slug && msg.result?.slug) {
          const { slug: oldSlug, new_slug: newSlug } = msg.result
          if (targetProjectSlugRef.current === oldSlug) {
            setTargetProjectSlug(newSlug)
            targetProjectSlugRef.current = newSlug
          }
          setOpenChat((prev) => {
            if (!prev) return prev
            if (prev.slug !== oldSlug && prev.project_slug !== oldSlug) return prev
            const updated = {
              ...prev,
              slug: prev.slug === oldSlug ? newSlug : prev.slug,
              project_slug: prev.project_slug === oldSlug ? newSlug : prev.project_slug,
            }
            openChatRef.current = updated
            return updated
          })
        }
        return
      }

      switch (msg.event) {
        case 'build_started': {
          const slug = msg.data?.slug || null
          const experimentId = msg.data?.experiment_id || msg.data?.chat_id || null
          const projectDir = msg.data?.project_dir || null
          const isResumed = !!msg.data?.resumed
          const promptText = msg.data?.prompt || livePromptRef.current || ''
          const nowTs = Date.now() / 1000
          if (msg.data?.prompt) {
            livePromptRef.current = msg.data.prompt
            setLivePrompt(msg.data.prompt)
          } else if (promptText && !livePromptRef.current) {
            livePromptRef.current = promptText
            setLivePrompt(promptText)
          }

          if (msg.id != null) {
            activeBuildReqIdRef.current = msg.id
          }
          setIsGenerating(true)
          isGeneratingRef.current = true
          setGeneratingSlug(slug)
          setGeneratingChatId(experimentId)
          generatingSlugRef.current = slug
          generatingChatIdRef.current = experimentId
          setIsCancelling(false)
          setLoadingChatId(null)
          setViewMode('project')
          if (!isResumed) {
            setGeneratingStartTime((prev) => prev || Date.now())
          } else {
            const prevElapsed = (typeof msg.data?.duration === 'number' && msg.data.duration > 0)
              ? msg.data.duration
              : extractProjectDuration(openChatRef.current)
            setGeneratingStartTime((prev) => {
              if (prevElapsed > 0) return Date.now() - (prevElapsed * 1000)
              return prev || Date.now()
            })
          }
          const initialExpPath = msg.data?.experiment_path || (
            experimentId && experimentId !== 'world_setup' && projectDir
              ? `${String(projectDir).replace(/\\/g, '/').replace(/\/$/, '')}/experiments/${experimentId}`
              : projectDir
          )
          setLiveProjectPath(projectDir)
          setLiveExperimentPath(initialExpPath)
          liveExperimentPathRef.current = initialExpPath
          const isSameExperiment = Boolean(
            experimentId &&
            openChatRef.current &&
            (openChatRef.current.experiment_id || openChatRef.current.chat_id || openChatRef.current.id) === experimentId
          )
          if (Array.isArray(msg.data?.artifacts_list)) {
            setLiveArtifacts(msg.data.artifacts_list)
            liveArtifactsRef.current = msg.data.artifacts_list
          } else if (!isResumed && !isSameExperiment) {
            setLiveArtifacts([])
            liveArtifactsRef.current = []
          }
          if (msg.data?.glb_path) setLiveGlbPath(msg.data.glb_path)
          if (msg.data?.blend_path) setLiveBlendPath(msg.data.blend_path)
          if (slug) {
            setTargetProjectSlug(slug)
            targetProjectSlugRef.current = slug
          }
          if (experimentId) {
            setActiveChatId(experimentId)
            activeChatIdRef.current = experimentId
          }
          if (!isResumed && !isSameExperiment) {
            setOpenChat(null)
            openChatRef.current = null
            generatingBaseChatRef.current = null
          } else if (isSameExperiment) {
            setOpenChat((prev) => {
              if (!prev) return prev
              const next = { ...prev, status: 'generating', error: null }
              openChatRef.current = next
              generatingBaseChatRef.current = next
              return next
            })
          }

          // Add to sidebar immediately with valid created timestamp and true user prompt
          if (slug) {
            setProjects((prev) => {
              const baseExpEntry = experimentId ? {
                id: experimentId,
                experiment_id: experimentId,
                chat_id: experimentId,
                is_world: Boolean(msg.data?.is_world),
                prompt: msg.data?.experiment_prompt || promptText,
                created: nowTs,
                status: 'generating'
              } : null

              const exists = prev.find((p) => p.slug === slug)
              if (exists) {
                const currentExps = exists.experiments || exists.chats || []
                const existingExp = currentExps.find((e) => (e.experiment_id || e.chat_id || e.id) === experimentId)
                const expEntry = baseExpEntry ? {
                  ...existingExp,
                  ...baseExpEntry,
                  prompt: existingExp?.prompt || existingExp?.title || msg.data?.experiment_prompt || promptText,
                  created: existingExp?.created || nowTs,
                  status: 'generating',
                } : null

                const filtered = currentExps.filter((e) => (e.experiment_id || e.chat_id || e.id) !== experimentId)
                const updatedExps = expEntry ? [expEntry, ...filtered] : currentExps
                return prev.map((p) => (p.slug === slug ? {
                  ...p,
                  status: 'generating',
                  experiments: updatedExps,
                  chats: updatedExps,
                  experiment_count: updatedExps.length,
                  chat_count: updatedExps.length,
                  created: p.created || nowTs
                } : p))
              }
              const newExps = baseExpEntry ? [baseExpEntry] : []
              return [{
                slug,
                name: msg.data?.name || promptText,
                experiments: newExps,
                chats: newExps,
                experiment_count: newExps.length,
                chat_count: newExps.length,
                prompt: promptText,
                status: 'generating',
                created: nowTs,
                has_glb: false,
                glb_path: null,
                has_blend: false,
                blend_path: null,
              }, ...prev]
            })
          }
          break
        }

        case 'chat_rebound': {
          const reboundSlug = msg.data?.slug || null
          const oldExpId = msg.data?.old_experiment_id || 'world_setup'
          const newExpId = msg.data?.experiment_id || msg.data?.chat_id || null
          const newExpPath = msg.data?.experiment_path || null
          if (!reboundSlug || !newExpId) break

          if (
            generatingSlugRef.current === reboundSlug &&
            (!generatingChatIdRef.current || generatingChatIdRef.current === oldExpId)
          ) {
            setGeneratingChatId(newExpId)
            generatingChatIdRef.current = newExpId
          }
          if (
            targetProjectSlugRef.current === reboundSlug &&
            (!activeChatIdRef.current || activeChatIdRef.current === oldExpId)
          ) {
            setActiveChatId(newExpId)
            activeChatIdRef.current = newExpId
          }
          if (newExpPath && (generatingSlugRef.current === reboundSlug || targetProjectSlugRef.current === reboundSlug)) {
            setLiveExperimentPath(newExpPath)
            liveExperimentPathRef.current = newExpPath
          }
          if (generatingBaseChatRef.current) {
            const cached = generatingBaseChatRef.current
            const sameProj = cached.slug === reboundSlug || cached.project_slug === reboundSlug
            const prevId = cached.experiment_id || cached.chat_id || cached.id
            if (sameProj && (!prevId || prevId === oldExpId)) {
              generatingBaseChatRef.current = {
                ...cached,
                id: newExpId,
                experiment_id: newExpId,
                chat_id: newExpId,
                ...(newExpPath ? { experiment_path: newExpPath } : {}),
                is_world: Boolean(msg.data?.is_world),
                ...(msg.data?.title ? { title: msg.data.title } : {}),
              }
            }
          }
          setOpenChat((prev) => {
            if (!prev) return prev
            const sameProj = prev.slug === reboundSlug || prev.project_slug === reboundSlug
            const prevId = prev.experiment_id || prev.chat_id || prev.id
            if (!sameProj || (prevId && prevId !== oldExpId)) return prev
            const updated = {
              ...prev,
              id: newExpId,
              experiment_id: newExpId,
              chat_id: newExpId,
              ...(newExpPath ? { experiment_path: newExpPath } : {}),
              is_world: Boolean(msg.data?.is_world),
              ...(msg.data?.title ? { title: msg.data.title } : {}),
            }
            openChatRef.current = updated
            if (generatingChatIdRef.current === newExpId) {
              generatingBaseChatRef.current = updated
            }
            return updated
          })
          setProjects((prev) =>
            prev.map((p) => {
              if (p.slug !== reboundSlug) return p
              const currentExps = p.experiments || p.chats || []
              const withoutDup = currentExps.filter((e) => {
                const eid = e.experiment_id || e.chat_id || e.id
                return eid !== newExpId
              })
              const replaced = withoutDup.map((e) => {
                const eid = e.experiment_id || e.chat_id || e.id
                if (eid !== oldExpId) return e
                return {
                  ...e,
                  id: newExpId,
                  experiment_id: newExpId,
                  chat_id: newExpId,
                  ...(newExpPath ? { experiment_path: newExpPath } : {}),
                  is_world: Boolean(msg.data?.is_world),
                  ...(msg.data?.title ? { title: msg.data.title } : {}),
                }
              })
              return {
                ...p,
                experiments: replaced,
                chats: replaced,
                experiment_count: replaced.length,
                chat_count: replaced.length,
              }
            })
          )
          break
        }

        case 'artifacts_updated': {
          const updSlug = msg.data?.slug || null
          const updExpId = msg.data?.experiment_id || msg.data?.chat_id || null
          const nextList = Array.isArray(msg.data?.artifacts_list) ? msg.data.artifacts_list : []
          const nextNames = Array.isArray(msg.data?.artifacts) ? msg.data.artifacts : nextList.map((a) => a.name).filter(Boolean)
          const matchesViewing = Boolean(updSlug && (updSlug === targetProjectSlugRef.current || updSlug === generatingSlugRef.current))

          if (matchesViewing && (
            !updExpId ||
            updExpId === generatingChatIdRef.current ||
            updExpId === activeChatIdRef.current
          )) {
            setLiveArtifacts(nextList)
            liveArtifactsRef.current = nextList
            if (msg.data?.experiment_path) {
              setLiveExperimentPath(msg.data.experiment_path)
              liveExperimentPathRef.current = msg.data.experiment_path
            }
            if (msg.data?.blend_path) setLiveBlendPath(msg.data.blend_path)
            if (msg.data?.glb_path) setLiveGlbPath(msg.data.glb_path)
          }

          if (generatingBaseChatRef.current) {
            const cached = generatingBaseChatRef.current
            const sameProj = cached.slug === updSlug || cached.project_slug === updSlug
            const prevId = cached.experiment_id || cached.chat_id || cached.id
            if (sameProj && (!updExpId || !prevId || prevId === updExpId)) {
              generatingBaseChatRef.current = {
                ...cached,
                artifacts_list: nextList,
                artifacts: nextNames,
                ...(msg.data?.experiment_path ? { experiment_path: msg.data.experiment_path } : {}),
                ...(msg.data?.blend_path ? { blend_path: msg.data.blend_path, has_blend: true } : {}),
                ...(msg.data?.glb_path ? { glb_path: msg.data.glb_path, has_glb: true } : {}),
              }
            }
          }

          setOpenChat((prev) => {
            if (!prev) return prev
            const sameProj = prev.slug === updSlug || prev.project_slug === updSlug
            const prevId = prev.experiment_id || prev.chat_id || prev.id
            if (!sameProj || (updExpId && prevId && prevId !== updExpId)) return prev
            const updated = {
              ...prev,
              artifacts_list: nextList,
              artifacts: nextNames,
              ...(msg.data?.experiment_path ? { experiment_path: msg.data.experiment_path } : {}),
              ...(msg.data?.blend_path ? { blend_path: msg.data.blend_path, has_blend: true } : {}),
              ...(msg.data?.glb_path ? { glb_path: msg.data.glb_path, has_glb: true } : {}),
            }
            openChatRef.current = updated
            return updated
          })

          if (updSlug && updExpId) {
            setProjects((prev) =>
              prev.map((p) => {
                if (p.slug !== updSlug) return p
                const exps = p.experiments || p.chats || []
                const nextExps = exps.map((e) => {
                  const eid = e.experiment_id || e.chat_id || e.id
                  if (eid !== updExpId) return e
                  return { ...e, artifacts: nextNames }
                })
                return { ...p, experiments: nextExps, chats: nextExps }
              })
            )
          }
          break
        }

        case 'ask_question':
          setLiveLog((prev) => [
            ...prev,
            {
              id: msg.data?.id || nextLogId(),
              type: 'ask',
              msgType: msg.data?.type || 'ask',
              isHeavy: Boolean(msg.data?.isHeavy),
              remember: Boolean(msg.data?.remember),
              question: msg.data?.question || msg.data?.prompt || '',
              prompt: msg.data?.prompt || msg.data?.question || '',
              options: msg.data?.options || [],
              status: 'waiting_input',
              time: msg.data?.time || Date.now() / 1000,
            },
          ])
          break

        case 'question_answered': {
          const { id, answer } = msg.data || {}
          setLiveLog((prev) =>
            prev.map((item) =>
              item.id === id ? { ...item, status: 'answered', answer } : item
            )
          )
          break
        }

        case 'user_turn':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              type: 'user_turn',
              text: msg.data?.prompt || '',
              files: msg.data?.files || [],
              time: msg.data?.time || Date.now() / 1000,
              ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
            },
          ])
          break

        case 'user_guidance':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              type: 'user_guidance',
              text: msg.data?.message || '',
              files: msg.data?.files || [],
              time: msg.data?.time || Date.now() / 1000,
              ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
            },
          ])
          break

        case 'guidance_unconsumed':
          window.dispatchEvent(new CustomEvent('o5:guidance-unconsumed', { detail: msg.data || {} }))
          break

        case 'continuation':
          setLiveLog((prev) => {
            const txt = msg.data?.instruction || ''
            const files = msg.data?.files || []
            const duration = msg.data?.duration
            const time = msg.data?.time || Date.now() / 1000
            if (prev.length > 0 && prev[prev.length - 1].type === 'continuation' && prev[prev.length - 1].text === txt) {
              return prev.map((e, idx) => (idx === prev.length - 1 ? { ...e, duration: duration || e.duration, files: files.length ? files : e.files } : e))
            }
            return [
              ...prev,
              {
                id: nextLogId(),
                type: 'continuation',
                text: txt,
                files,
                time,
                duration,
                ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
              },
            ]
          })
          break

        case 'thought':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              type: 'thought',
              text: msg.data.topic,
              time: msg.data?.time || Date.now() / 1000,
              ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
            },
          ])
          break

        case 'deliberation_step':
          // Internal deliberation steps hidden from UI
          break

        case 'phase_started':
          setLiveLog((prev) => [
            ...prev.map((e) => (e.type === 'phase' && e.active !== false ? { ...e, active: false } : e)),
            {
              id: nextLogId(),
              type: 'phase',
              phase: msg.data?.phase,
              text: msg.data?.note ? `${msg.data.phase}: ${msg.data.note}` : msg.data?.phase,
              progress: null,
              active: true,
              detail: msg.data?.note || '',
              time: Date.now() / 1000,
              ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
            },
          ])
          break

        case 'phase_ended':
          setLiveLog((prev) => {
            const targetPhase = msg.data?.phase || null
            return prev.map((e) => {
              if (e.type !== 'phase' || e.active === false) return e
              if (targetPhase && e.phase !== targetPhase) return e
              return { ...e, active: false }
            })
          })
          break

        case 'phase_progress':
          setLiveLog((prev) => {
            const list = [...prev]
            const idx = list.slice().reverse().findIndex((e) => e.type === 'phase')
            if (idx !== -1) {
              const actual = list.length - 1 - idx
              const nextProg = typeof msg.data?.progress === 'number' ? msg.data.progress : list[actual].progress
              list[actual] = {
                ...list[actual],
                progress: nextProg,
                active: nextProg === 100 ? false : true,
                detail: msg.data?.detail || list[actual].detail,
                text: msg.data?.note || list[actual].text,
              }
              return list
            }
            return [
              ...prev,
              {
                id: nextLogId(),
                type: 'phase',
                phase: msg.data?.phase || 'Setup',
                text: msg.data?.note || msg.data?.phase,
                progress: typeof msg.data?.progress === 'number' ? msg.data.progress : null,
                active: msg.data?.progress === 100 ? false : true,
                detail: msg.data?.detail || '',
                time: Date.now() / 1000,
              },
            ]
          })
          break

        case 'step_progress':
          setLiveLog((prev) => {
            const list = [...prev]
            let idx = -1
            if (msg.data?.call_id) {
              idx = list.slice().reverse().findIndex((e) =>
                e.status === 'running' && (e.callId === msg.data.call_id || e.id === msg.data.call_id)
              )
            }
            if (idx === -1 && msg.data?.name) {
              idx = list.slice().reverse().findIndex((e) =>
                e.status === 'running' && (e.name === msg.data.name || e.tool === msg.data.name)
              )
            }
            if (idx === -1) {
              idx = list.slice().reverse().findIndex((e) => e.status === 'running')
            }
            if (idx !== -1) {
              const actual = list.length - 1 - idx
              list[actual] = {
                ...list[actual],
                progress: msg.data?.progress != null ? msg.data.progress : list[actual].progress,
                detail: msg.data?.detail || list[actual].detail,
                etaSeconds: msg.data?.eta_s != null ? msg.data.eta_s : list[actual].etaSeconds,
              }
              return list
            }
            return prev
          })
          break

        case 'draft_ready':
          // A quick first version of a film or chart: shown at once while the final is still being made.
          setLiveLog((prev) => [
            ...prev.filter((e) => !(e.type === 'draft' && e.name === msg.data?.name)),
            { id: nextLogId(), type: 'draft', name: msg.data?.name, path: msg.data?.path, text: msg.data?.note || 'Draft', time: Date.now() / 1000 },
          ])
          break

        case 'review_updated':
          if (msg.data?.review) {
            setOpenChat((prev) => (prev ? { ...prev, review: msg.data.review } : prev))
            setLiveLog((prev) => [
              ...prev,
              {
                id: nextLogId(),
                type: 'review',
                review: msg.data.review,
                time: msg.data?.time || Date.now() / 1000,
              },
            ])
          }
          break

        case 'design_step':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              type: 'design_step',
              kind: msg.data?.kind,
              label: msg.data?.label || 'Designing',
              attempt: msg.data?.attempt,
              total: msg.data?.total,
              ok: msg.data?.ok,
              status: msg.data?.ok ? 'done' : 'failed',
              elapsed: msg.data?.seconds,
              text: msg.data?.text || '',
              images: msg.data?.images || [],
              time: msg.data?.time || Date.now() / 1000,
            },
          ])
          break

        case 'text': {
          // Each message the model writes becomes its own log entry, so tool groups sit between messages
          const chunk = msg.data?.content || ''
          if (!chunk) break
          setLiveText((prev) => prev + chunk)
          setLiveLog((prev) => {
            const last = prev[prev.length - 1]
            if (last && last.type === 'assistant_text' && last.streaming) {
              return [...prev.slice(0, -1), { ...last, text: last.text + chunk }]
            }
            return [
              ...prev,
              {
                id: nextLogId(),
                type: 'assistant_text',
                text: chunk,
                streaming: true,
                time: Date.now() / 1000,
                ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
              },
            ]
          })
          break
        }

        case 'text_done':
          setLiveText((prev) => (prev.endsWith('\n') || prev === '' ? prev : prev + '\n'))
          setLiveLog((prev) => {
            const last = prev[prev.length - 1]
            return last && last.type === 'assistant_text' && last.streaming
              ? [...prev.slice(0, -1), { ...last, streaming: false }]
              : prev
          })
          break

        case 'tool_call':
          setLiveLog((prev) => [
            ...prev.map((x, i) => (i === prev.length - 1 && x.type === 'assistant_text' && x.streaming ? { ...x, streaming: false } : x)),
            {
              id: nextLogId(),
              callId: msg.data.call_id,
              type: 'tool',
              name: msg.data.name,
              args: msg.data.args,
              input: msg.data.input || '',
              status: 'running',
              images: msg.data.images || [],
              time: msg.data?.time || Date.now() / 1000,
              ...(msg.data?.turn != null ? { turn: msg.data.turn } : {}),
            },
          ])
          break

        case 'tool_result': {
          const callId = msg.data.call_id
          setLiveLog((prev) => {
            let idx = -1
            if (callId) {
              idx = prev.findIndex((e) => e.callId === callId)
            }
            if (idx === -1) {
              for (let i = prev.length - 1; i >= 0; i--) {
                if (prev[i].type === 'tool' && prev[i].name === msg.data.name &&
                    prev[i].status === 'running') { idx = i; break }
              }
            }
            if (idx === -1) {
              // Fallback: any running tool
              for (let i = prev.length - 1; i >= 0; i--) {
                if (prev[i].status === 'running') { idx = i; break }
              }
            }
            if (idx === -1) return prev
            const next = prev.slice()
            next[idx] = {
              ...next[idx],
              status: msg.data.error ? 'failed' : msg.data.skipped ? 'skipped' : 'done',
              elapsed: msg.data.elapsed,
              preview: msg.data.preview ?? next[idx].preview ?? '',
              result_detail: msg.data.result_detail ?? next[idx].result_detail ?? '',
              error: msg.data.error || null,
              skipped: !!msg.data.skipped,
              images: msg.data.images || next[idx].images || [],
              produced: msg.data.produced || next[idx].produced || [],
            }
            return next
          })
          break
        }

        case 'scene_available': {
          const blendPath = msg.data?.blend_path || null
          const slug = msg.data?.slug
          setLiveBlendPath(blendPath)
          if (slug) {
            setProjects((prev) =>
              prev.map((p) =>
                p.slug === slug ? { ...p, has_blend: true, blend_path: blendPath } : p
              )
            )
          }
          break
        }

        case 'warning':
          setLiveLog((prev) => [
            ...prev,
            { id: nextLogId(), type: 'warning', text: msg.data?.message || '' },
          ])
          break

        // 'needs_attention' = finished, but the reviewer did not approve. It carries the
        // same payload as 'complete', so the UI closes the run the same way.
        case 'needs_attention':
        case 'complete': {
          const finishedSlug = msg.data?.slug || generatingSlugRef.current
          const finishedChatId = msg.data?.experiment_id || msg.data?.chat_id || generatingChatIdRef.current || 'world_setup'
          const isWatchingRun = Boolean(
            targetProjectSlugRef.current === finishedSlug &&
            (!activeChatIdRef.current || activeChatIdRef.current === finishedChatId || activeChatIdRef.current === generatingChatIdRef.current || !generatingChatIdRef.current)
          )

          activeBuildReqIdRef.current = null
          setIsGenerating(false)
          isGeneratingRef.current = false
          setIsCancelling(false)
          setGeneratingSlug(null)
          setGeneratingChatId(null)
          generatingSlugRef.current = null
          generatingChatIdRef.current = null
          setLiveGlbPath(msg.data?.glb_path || null)
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          // Resolve any remaining running log entries to done and close active phases
          const updatedLiveLog = (liveLogRef.current || []).map((e) => (
            e.status === 'running'
              ? { ...e, status: 'done' }
              : e.type === 'phase' && e.active !== false
                ? { ...e, active: false }
                : e
          ))
          setLiveLog(updatedLiveLog)
          liveLogRef.current = updatedLiveLog
          const fallbackBase = generatingBaseChatRef.current
          generatingBaseChatRef.current = null
          // Refresh projects list and load the completed experiment
          window.api.send('list_projects', {})

          if (isWatchingRun && finishedSlug && finishedChatId) {
            setTargetProjectSlug(finishedSlug)
            targetProjectSlugRef.current = finishedSlug
            setActiveChatId(finishedChatId)
            activeChatIdRef.current = finishedChatId
            // Seamless transition: populate openChat immediately with completed run data
            // to avoid flashing to the minimal loading spinner or dropping log / text
            setOpenChat((prev) => {
              const isSameChat = Boolean(
                prev &&
                (prev.experiment_id === finishedChatId || prev.id === finishedChatId || prev.chat_id === finishedChatId)
              )
              const cachedSame = Boolean(
                fallbackBase &&
                (fallbackBase.slug === finishedSlug || fallbackBase.project_slug === finishedSlug) &&
                (fallbackBase.experiment_id === finishedChatId || fallbackBase.id === finishedChatId || fallbackBase.chat_id === finishedChatId)
              )
              const base = isSameChat ? prev : (cachedSame ? fallbackBase : {})
              const baseLog = Array.isArray(base?.log) ? base.log : []
              const currentText = liveTextRef.current || base.text || msg.data?.text || ''
              const currentPrompt = livePromptRef.current || base.prompt || ''
              const currentFiles = (liveFilesRef.current && liveFilesRef.current.length > 0) ? liveFilesRef.current : (base.files || [])
              const mergedLog = (() => {
                if (baseLog.length === 0) {
                  return updatedLiveLog.length > 0 ? updatedLiveLog : (Array.isArray(msg.data?.log) ? msg.data.log : [])
                }
                const seen = new Set()
                baseLog.forEach((e) => {
                  if (e.callId || e.call_id) seen.add(String(e.callId || e.call_id))
                  if (e.id != null) seen.add(String(e.id))
                })
                const extra = updatedLiveLog.filter((e) => {
                  const cid = e.callId || e.call_id
                  if (cid && seen.has(String(cid))) return false
                  if (e.id != null && seen.has(String(e.id))) return false
                  return true
                })
                return [...baseLog, ...extra]
              })()
              const mergedConversation = (() => {
                const prevMsgs = Array.isArray(base.conversation_messages) ? base.conversation_messages : []
                if (prevMsgs.length === 0) {
                  return currentText ? [{ role: 'user', content: currentPrompt }, { role: 'assistant', content: currentText }] : []
                }
                if (!currentPrompt) return prevMsgs
                const lastUser = [...prevMsgs].reverse().find((m) => m.role === 'user')
                if (lastUser && String(lastUser.content || '').trim() === String(currentPrompt).trim()) {
                  return prevMsgs
                }
                const nextMsgs = [...prevMsgs, { role: 'user', content: currentPrompt }]
                if (currentText) nextMsgs.push({ role: 'assistant', content: currentText })
                return nextMsgs
              })()

              return {
                ...base,
                id: finishedChatId,
                experiment_id: finishedChatId,
                chat_id: finishedChatId,
                slug: finishedSlug,
                project_slug: finishedSlug,
                prompt: (isSameChat && base.prompt) ? base.prompt : currentPrompt,
                text: currentText,
                files: currentFiles,
                conversation_messages: mergedConversation,
                intro_text: base.intro_text || msg.data?.intro_text || null,
                answer: base.answer || msg.data?.answer || currentText,
                review: base.review || msg.data?.review || null,
                status: 'complete',
                error: null,
                duration: msg.data?.duration || base.duration,
                artifacts: (Array.isArray(msg.data?.artifacts) && msg.data.artifacts.length > 0)
                  ? msg.data.artifacts
                  : (liveArtifactsRef.current.length > 0 ? liveArtifactsRef.current.map((a) => a.name) : (base.artifacts || [])),
                artifacts_list: (Array.isArray(msg.data?.artifacts_list) && msg.data.artifacts_list.length > 0)
                  ? msg.data.artifacts_list
                  : (liveArtifactsRef.current.length > 0 ? liveArtifactsRef.current : (base.artifacts_list || [])),
                ...(msg.data?.experiment_path || liveExperimentPathRef.current
                  ? { experiment_path: msg.data?.experiment_path || liveExperimentPathRef.current }
                  : {}),
                blend_path: msg.data?.blend_path || base.blend_path || null,
                glb_path: msg.data?.glb_path || base.glb_path || null,
                has_blend: Boolean(msg.data?.blend_path || base.blend_path),
                has_glb: Boolean(msg.data?.glb_path || base.glb_path),
                log: mergedLog,
              }
            })
            window.api.send('get_chat', { project: finishedSlug, experiment_id: finishedChatId, chat_id: finishedChatId })
          } else if (isWatchingRun && finishedSlug) {
            window.api.send('get_project', { slug: finishedSlug })
          }
          break
        }

        case 'cancelled': {
          const finishedSlug = msg.data?.slug || generatingSlugRef.current || targetProjectSlug
          const finishedChatId = msg.data?.experiment_id || msg.data?.chat_id || generatingChatIdRef.current || 'world_setup'
          const isWatchingRun = Boolean(
            targetProjectSlugRef.current === finishedSlug &&
            (!activeChatIdRef.current || activeChatIdRef.current === finishedChatId || activeChatIdRef.current === generatingChatIdRef.current || !generatingChatIdRef.current)
          )

          activeBuildReqIdRef.current = null
          setIsGenerating(false)
          isGeneratingRef.current = false
          setIsCancelling(false)
          setGeneratingSlug(null)
          setGeneratingChatId(null)
          generatingSlugRef.current = null
          generatingChatIdRef.current = null
          setLiveGlbPath(msg.data?.glb_path || null)
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          const updatedLiveLog = [
            ...(liveLogRef.current || []).map((e) => e.status === 'running' ? { ...e, status: 'failed' } : e),
            { id: nextLogId(), type: 'warning', text: 'Generation stopped' },
          ]
          setLiveLog(updatedLiveLog)
          liveLogRef.current = updatedLiveLog
          const fallbackBase = generatingBaseChatRef.current
          generatingBaseChatRef.current = null
          window.api.send('list_projects', {})

          if (isWatchingRun && finishedSlug && finishedChatId) {
            setTargetProjectSlug(finishedSlug)
            targetProjectSlugRef.current = finishedSlug
            setActiveChatId(finishedChatId)
            activeChatIdRef.current = finishedChatId
            setOpenChat((prev) => {
              const isSameChat = Boolean(
                prev &&
                (prev.experiment_id === finishedChatId || prev.id === finishedChatId || prev.chat_id === finishedChatId)
              )
              const cachedSame = Boolean(
                fallbackBase &&
                (fallbackBase.slug === finishedSlug || fallbackBase.project_slug === finishedSlug) &&
                (fallbackBase.experiment_id === finishedChatId || fallbackBase.id === finishedChatId || fallbackBase.chat_id === finishedChatId)
              )
              const base = isSameChat ? prev : (cachedSame ? fallbackBase : {})
              const baseLog = Array.isArray(base?.log) ? base.log : []
              const currentPrompt = livePromptRef.current || base.prompt || ''
              const seen = new Set()
              baseLog.forEach((e) => {
                if (e.callId || e.call_id) seen.add(String(e.callId || e.call_id))
                if (e.id != null) seen.add(String(e.id))
              })
              const extraLog = updatedLiveLog.filter((e) => {
                const cid = e.callId || e.call_id
                if (cid && seen.has(String(cid))) return false
                if (e.id != null && seen.has(String(e.id))) return false
                return true
              })
              const prevMsgs = Array.isArray(base.conversation_messages) ? base.conversation_messages : []
              const lastUser = [...prevMsgs].reverse().find((m) => m.role === 'user')
              const nextMsgs = (currentPrompt && (!lastUser || String(lastUser.content || '').trim() !== String(currentPrompt).trim()))
                ? [...prevMsgs, { role: 'user', content: currentPrompt }]
                : prevMsgs
              return {
                ...base,
                id: finishedChatId,
                experiment_id: finishedChatId,
                chat_id: finishedChatId,
                slug: finishedSlug,
                project_slug: finishedSlug,
                prompt: (isSameChat && base.prompt) ? base.prompt : currentPrompt,
                text: liveTextRef.current || base.text || '',
                files: (liveFilesRef.current && liveFilesRef.current.length > 0) ? liveFilesRef.current : (base.files || []),
                conversation_messages: nextMsgs,
                status: 'cancelled',
                error: null,
                log: baseLog.length > 0 ? [...baseLog, ...extraLog] : updatedLiveLog,
              }
            })
            window.api.send('get_chat', { project: finishedSlug, experiment_id: finishedChatId, chat_id: finishedChatId })
          } else if (isWatchingRun && finishedSlug) {
            window.api.send('get_project', { slug: finishedSlug })
          }
          break
        }

        case 'service_status':
          setServiceStatus(msg.data)
          break

        case 'ai_config_updated':
          if (msg.data) applyAiConfigSnapshot(msg.data)
          break

        case 'provider_auth_result':
          if (msg.data?.ok && msg.data?.config) {
            applyAiConfigSnapshot(msg.data.config)
          }
          window.dispatchEvent(new CustomEvent('o5:provider-auth-result', { detail: msg.data }))
          break

        case 'error': {
          const finishedSlug = msg.data?.slug || generatingSlugRef.current || targetProjectSlug
          const finishedChatId = msg.data?.experiment_id || msg.data?.chat_id || generatingChatIdRef.current
          const slugMatches = finishedSlug ? targetProjectSlugRef.current === finishedSlug : !targetProjectSlugRef.current
          const isWatchingRun = Boolean(
            slugMatches &&
            (!activeChatIdRef.current || activeChatIdRef.current === finishedChatId || activeChatIdRef.current === generatingChatIdRef.current)
          )

          activeBuildReqIdRef.current = null
          setIsGenerating(false)
          isGeneratingRef.current = false
          setIsCancelling(false)
          setGeneratingSlug(null)
          setGeneratingChatId(null)
          generatingSlugRef.current = null
          generatingChatIdRef.current = null
          generatingBaseChatRef.current = null
          setLoadingChatId(null)
          if (msg.data?.message && (msg.data.message.includes('disabled') || msg.data.message.includes('offline') || msg.data.message.includes('maintenance'))) {
            setServiceStatus({ enabled: false, message: msg.data.message })
          }
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          const errorMsg = msg.data?.message || 'Build failed'
          if (isWatchingRun) {
            // Show the failure at once. get_chat below can fail (the run may have died before it saved anything),
            // and without this the page would sit on the loading spinner with the reason lost.
            setOpenChat((prev) => {
              const sameChat = Boolean(prev && finishedChatId &&
                (prev.experiment_id === finishedChatId || prev.chat_id === finishedChatId || prev.id === finishedChatId))
              if (sameChat) return { ...prev, status: 'error', error: errorMsg }
              return {
                id: finishedChatId || 'err_' + Date.now(),
                experiment_id: finishedChatId,
                chat_id: finishedChatId,
                slug: finishedSlug,
                project_slug: finishedSlug,
                name: 'Build failed',
                prompt: livePromptRef.current || 'Build failed',
                status: 'error',
                error: errorMsg,
                created: Date.now() / 1000,
                artifacts: [],
                has_blend: false,
                has_glb: false,
                log: [],
              }
            })
          }
          setLiveLog((prev) => [
            ...prev,
            { id: nextLogId(), type: 'error', text: errorMsg },
          ])
          window.api.send('list_projects', {})

          if (isWatchingRun && finishedSlug && finishedChatId) {
            setTargetProjectSlug(finishedSlug)
            targetProjectSlugRef.current = finishedSlug
            setActiveChatId(finishedChatId)
            activeChatIdRef.current = finishedChatId
            window.api.send('get_chat', { project: finishedSlug, experiment_id: finishedChatId, chat_id: finishedChatId })
          } else if (isWatchingRun) {
            // Keep error visible on screen so user knows what went wrong rather than being dumped to empty state
            setOpenChat({
              id: finishedChatId || 'err_' + Date.now(),
              experiment_id: finishedChatId,
              chat_id: finishedChatId,
              slug: finishedSlug,
              project_slug: finishedSlug,
              name: 'Build failed',
              prompt: livePromptRef.current || 'Build failed',
              status: 'error',
              error: errorMsg,
              created: Date.now() / 1000,
              artifacts: [],
              has_blend: false,
              has_glb: false,
              log: [],
            })
          }
          break
        }
      }
    })

    return () => {
      clearInterval(startupInterval)
      cleanup?.()
    }
  }, [])

  // ── Actions ──────────────────────────────────────────────────────────

  const handleGenerate = useCallback(async (prompt, attachments = [], explicitProjectSlug, explicitExperimentId) => {
    const requestedPrompt = typeof prompt === 'string' ? prompt.trim() : ''
    const files = (attachments || [])
      .map((attachment) => (typeof attachment === 'string' ? attachment : attachment?.path))
      .filter(Boolean)
    if ((!requestedPrompt && files.length === 0) || isGenerating || isGeneratingRef.current || !backendReady || !window.api) return
    const trimmed = requestedPrompt || 'Use the attached files as references to guide this generation.'

    const effectiveSlug = explicitProjectSlug || targetProjectSlug || openChatRef.current?.slug || openChatRef.current?.project_slug || undefined
    const existingProj = effectiveSlug ? projects.find((p) => p.slug === effectiveSlug) : null

    const rawExperimentId = explicitExperimentId || (openChatRef.current?.experiment_id || openChatRef.current?.chat_id || (openChatRef.current ? activeChatIdRef.current : undefined)) || undefined
    const experimentId = String(rawExperimentId || '').startsWith('err_') ? undefined : rawExperimentId
    const openChatId = openChatRef.current?.experiment_id || openChatRef.current?.chat_id || openChatRef.current?.id || null
    const isContinuingOpenChat = Boolean(experimentId && openChatRef.current && openChatId === experimentId)

    // 1. Optimistic transition: Immediately switch view to ExperimentPage in running mode
    navEpochRef.current += 1
    if (!isContinuingOpenChat) {
      generatingBaseChatRef.current = null
      setOpenChat(null)
      openChatRef.current = null
      setActiveChatId(experimentId || null)
      activeChatIdRef.current = experimentId || null
      if (!effectiveSlug) {
        setTargetProjectSlug(null)
        targetProjectSlugRef.current = null
      }
      setLiveArtifacts([])
      liveArtifactsRef.current = []
      setLiveExperimentPath(null)
      liveExperimentPathRef.current = null
    } else {
      generatingBaseChatRef.current = openChatRef.current
      const keptArtifacts = Array.isArray(openChatRef.current?.artifacts_list) ? openChatRef.current.artifacts_list : []
      setLiveArtifacts(keptArtifacts)
      liveArtifactsRef.current = keptArtifacts
      const keptExpPath = openChatRef.current?.experiment_path || null
      setLiveExperimentPath(keptExpPath)
      liveExperimentPathRef.current = keptExpPath
    }
    setLoadingChatId(null)
    setLiveLog([])
    liveLogRef.current = []
    setLiveText('')
    liveTextRef.current = ''
    setLivePrompt(trimmed)
    setLiveFiles(attachments || [])
    livePromptRef.current = trimmed
    liveFilesRef.current = attachments || []
    setGeneratingStartTime(Date.now())
    setLiveGlbPath(existingProj?.glb_path || null)
    setLiveBlendPath(existingProj?.blend_path || null)
    setLiveProjectPath(existingProj?.path || null)
    setIsGenerating(true)
    isGeneratingRef.current = true
    setIsCancelling(false)
    setGeneratingSlug(effectiveSlug || null)
    generatingSlugRef.current = effectiveSlug || null
    setGeneratingChatId(experimentId || null)
    generatingChatIdRef.current = experimentId || null
    if (effectiveSlug) {
      setTargetProjectSlug(effectiveSlug)
      targetProjectSlugRef.current = effectiveSlug
    }
    setViewMode('project')

    try {
      let computePolicy = 'device'
      try {
        computePolicy = localStorage.getItem('o5_compute_policy') || 'device'
      } catch {}
      const reqId = await window.api.send('build', {
        prompt: trimmed,
        files,
        project: effectiveSlug,
        experiment_id: experimentId,
        from_experiment_chat: Boolean(experimentId),
        compute_policy: computePolicy,
      })
      if (typeof reqId === 'number' && reqId > 0 && !activeBuildReqIdRef.current) {
        activeBuildReqIdRef.current = reqId
      }
    } catch (err) {
      console.error('[handleGenerate] Failed to dispatch build:', err)
      activeBuildReqIdRef.current = null
      setIsGenerating(false)
      isGeneratingRef.current = false
      setGeneratingSlug(null)
      setGeneratingChatId(null)
      generatingSlugRef.current = null
      generatingChatIdRef.current = null
    }
  }, [isGenerating, backendReady, targetProjectSlug, projects])

  const handleCancel = useCallback(async () => {
    if (!isGenerating || !window.api) return
    setIsCancelling(true)
    await window.api.send('cancel', {})
  }, [isGenerating])

  // Open a specific experiment from the sidebar
  const handleOpenChat = useCallback((chat, explicitProjectSlug) => {
    if (!chat) return
    navEpochRef.current += 1
    const projectSlug = explicitProjectSlug || chat.project_slug || chat.projectSlug || chat.slug || targetProjectSlug
    if (projectSlug) {
      setTargetProjectSlug(projectSlug)
      targetProjectSlugRef.current = projectSlug
    }
    const expId = typeof chat === 'string' ? chat : (chat.experiment_id || chat.chat_id || chat.id)
    if (expId) {
      setActiveChatId(expId)
      activeChatIdRef.current = expId
    }

    // Check if user is clicking the currently generating experiment
    const activeGen = isGenerating || isGeneratingRef.current
    const activeGenSlug = generatingSlug || generatingSlugRef.current
    const activeGenExpId = generatingChatId || generatingChatIdRef.current
    const isThisActiveGeneratingExp = Boolean(
      activeGen &&
      activeGenSlug &&
      projectSlug === activeGenSlug &&
      (
        expId === activeGenExpId ||
        (!activeGenExpId && expId === 'world_setup')
      )
    )

    if (isThisActiveGeneratingExp) {
      // Return directly to the live running generation view and restore any cached prior chat history
      const openId = openChatRef.current?.experiment_id || openChatRef.current?.chat_id || openChatRef.current?.id || null
      if (!openChatRef.current || openId !== expId) {
        const cached = generatingBaseChatRef.current
        const cachedId = cached?.experiment_id || cached?.chat_id || cached?.id || null
        const sameCachedProj = cached && (cached.slug === projectSlug || cached.project_slug === projectSlug)
        if (cached && sameCachedProj && cachedId === expId) {
          setOpenChat(cached)
          openChatRef.current = cached
        } else {
          setOpenChat(null)
          openChatRef.current = null
          if (projectSlug && expId && expId !== 'world_setup') {
            lastRequestedChatRef.current = { epoch: navEpochRef.current, slug: projectSlug, expId }
            if (window.api?.getChat) {
              window.api.getChat(projectSlug, expId)
            } else {
              window.api?.send('get_chat', { project: projectSlug, experiment_id: expId, chat_id: expId })
            }
          }
        }
      }
      setLoadingChatId(null)
      setViewMode('project')
      return
    }

    setLoadingChatId(expId)
    if (!activeGen) {
      setLiveLog([])
      liveLogRef.current = []
      setLivePrompt('')
      livePromptRef.current = ''
      setLiveText('')
      liveTextRef.current = ''
    }
    // If chat already has the full loaded log in memory, use it directly.
    // Otherwise clear openChat so the main view displays the centered loader until get_chat returns.
    if (typeof chat === 'object' && Array.isArray(chat.log) && chat.log.length > 0) {
      setOpenChat(chat)
      openChatRef.current = chat
      setLoadingChatId(null)
    } else {
      setOpenChat(null)
      openChatRef.current = null
    }
    setViewMode('project')

    if (projectSlug && expId) {
      lastRequestedChatRef.current = { epoch: navEpochRef.current, slug: projectSlug, expId }
      if (window.api?.getChat) {
        window.api.getChat(projectSlug, expId)
      } else {
        window.api?.send('get_chat', { project: projectSlug, experiment_id: expId, chat_id: expId })
      }
    }
  }, [targetProjectSlug, isGenerating, generatingSlug, generatingChatId])

  // Select a project from the sidebar (opens project and its latest experiment)
  const handleOpenProject = useCallback((project) => {
    if (!project) return
    const slug = typeof project === 'string' ? project : project.slug
    setTargetProjectSlug(slug)
    targetProjectSlugRef.current = slug
    setViewMode('project')

    const projObj = typeof project === 'object' ? project : projects.find((p) => p.slug === slug)
    const exps = projObj?.experiments || projObj?.chats || []
    const latestExp = exps[0]
    const latestId = latestExp?.experiment_id || latestExp?.chat_id || latestExp?.id
    if (latestId) {
      handleOpenChat(latestExp, slug)
    } else if (projObj?.has_world || projObj?.has_scene || projObj?.has_blend) {
      handleOpenChat({
        experiment_id: 'world_setup',
        chat_id: 'world_setup',
        id: 'world_setup',
        title: projObj.world_name || 'World Setup',
        prompt: projObj.prompt,
        project_slug: slug,
        slug: slug,
      }, slug)
    } else {
      setActiveChatId(null)
      activeChatIdRef.current = null
      setOpenChat(null)
      setLoadingChatId(null)
    }

    if (slug) {
      if (window.api?.listChats) {
        window.api.listChats(slug)
      } else {
        window.api?.send('list_chats', { project: slug })
      }
    }
  }, [projects, handleOpenChat])

  // Set target project in the prompt bar pill (without opening chat)
  const handleSetTargetProject = useCallback((project) => {
    navEpochRef.current += 1
    if (!project) {
      setTargetProjectSlug(null)
      targetProjectSlugRef.current = null
      setActiveChatId(null)
      activeChatIdRef.current = null
      setOpenChat(null)
      openChatRef.current = null
      setLoadingChatId(null)
      return
    }
    const slug = typeof project === 'string' ? project : project.slug
    setTargetProjectSlug(slug)
    targetProjectSlugRef.current = slug
    setActiveChatId(null)
    activeChatIdRef.current = null
    setOpenChat(null)
    openChatRef.current = null
    setLoadingChatId(null)
  }, [])

  // Close open chat and return to prompt bar
  const handleCloseChat = useCallback(() => {
    navEpochRef.current += 1
    setOpenChat(null)
    openChatRef.current = null
    setActiveChatId(null)
    activeChatIdRef.current = null
    setLoadingChatId(null)
    setViewMode('project')
  }, [])

  // Start a new chat targeting an existing project
  const handleStartNewChat = useCallback((projectSlug) => {
    navEpochRef.current += 1
    const slug = projectSlug || targetProjectSlug
    if (slug) {
      setTargetProjectSlug(slug)
      targetProjectSlugRef.current = slug
    }
    setActiveChatId(null)
    activeChatIdRef.current = null
    setOpenChat(null)
    openChatRef.current = null
    setLoadingChatId(null)
    setViewMode('project')
  }, [targetProjectSlug])

  // Return to clean home screen without popping file browser
  const handleReturnHome = useCallback(() => {
    navEpochRef.current += 1
    setSidebarCollapsed(false)
    setTargetProjectSlug(null)
    targetProjectSlugRef.current = null
    setActiveChatId(null)
    activeChatIdRef.current = null
    setOpenChat(null)
    openChatRef.current = null
    setLoadingChatId(null)
    setViewMode('project')
  }, [])

  // Select a folder on device to make that project dir
  const handleStartNewProject = useCallback(async () => {
    try {
      if (window.api?.selectDirectory) {
        const folderPath = await window.api.selectDirectory()
        if (!folderPath) {
          // User cancelled selection
          return
        }

        // Open/register this folder as the project directory
        if (window.api?.openProject) {
          await window.api.openProject(folderPath)
        } else {
          await window.api?.send('open_project', { path: folderPath })
        }
      } else {
        // Fallback if directory dialog is unavailable
        setTargetProjectSlug(null)
        setActiveChatId(null)
        setOpenChat(null)
        setLoadingChatId(null)
        setViewMode('project')
      }
    } catch (err) {
      console.error('Failed to select project directory:', err)
    }
  }, [])

  useEffect(() => {
    const handleKeyDown = (e) => {
      // Cmd/Ctrl+B to toggle collapsed state of sidebar
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        toggleSidebar()
      }
      // Cmd/Ctrl+N to return to home screen to create new project (when not typing in an input/textarea)
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'n' && !e.shiftKey) {
        if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return
        e.preventDefault()
        setSidebarCollapsed(false)
        setAutoDismissed(true)
        handleReturnHome()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [handleReturnHome, toggleSidebar])

  const handleExplore = useCallback((target) => {
    if (!target) return
    if (typeof target === 'object') {
      const resolvedSlug = target.slug || target.project_slug || targetProjectSlug
      const normalized = {
        ...target,
        slug: resolvedSlug,
        project_slug: resolvedSlug,
        blend_path: target.blend_path || openChat?.blend_path || liveBlendPath || null,
        glb_path: target.glb_path || openChat?.glb_path || liveGlbPath || null,
        prompt: target.prompt || target.title || openChat?.prompt || '',
      }
      if (normalized.blend_path || normalized.has_blend) {
        setExplorerProject(normalized)
        setViewMode('explorer')
      } else if (normalized.glb_path) {
        setViewerGlbPath(normalized.glb_path)
        setViewMode('viewer')
      } else {
        setExplorerProject(normalized)
        setViewMode('explorer')
      }
    } else if (typeof target === 'string') {
      const extension = target.split(/[?#]/, 1)[0].split('.').pop()?.toLowerCase()
      if (extension === 'blend') {
        const p = openChat || targetProject || { slug: targetProjectSlug, project_slug: targetProjectSlug }
        setExplorerProject({ ...p, slug: p.slug || p.project_slug || targetProjectSlug, project_slug: p.project_slug || p.slug || targetProjectSlug, blend_path: target })
        setViewMode('explorer')
      } else if (extension === 'glb' || extension === 'gltf') {
        setViewerGlbPath(target)
        setViewMode('viewer')
      } else if (extension === 'xml') {
        // MuJoCo XML is source data, not a GLB. Open the paired scene when one
        // exists and keep showing the XML viewer otherwise.
        const project = openChat || targetProject || projects.find((item) => item.slug === targetProjectSlug)
        const blendPath = project?.blend_path || liveBlendPath
        const glbPath = project?.glb_path || liveGlbPath
        if (blendPath) {
          setExplorerProject({
            ...project,
            slug: project?.slug || project?.project_slug || targetProjectSlug,
            project_slug: project?.project_slug || project?.slug || targetProjectSlug,
            blend_path: blendPath,
          })
          setViewMode('explorer')
        } else if (glbPath) {
          setViewerGlbPath(glbPath)
          setViewMode('viewer')
        }
      }
    }
  }, [openChat, targetProject, targetProjectSlug, liveBlendPath, liveGlbPath, projects])

  const handleBackFromViewer = useCallback(() => {
    setViewMode('project')
    setExplorerProject(null)
    setViewerGlbPath(null)
    window.api?.send('stop_explorer', {})
  }, [])

  // ── Project Rename & Delete Modal Triggers ───────────────────────────

  const handleOpenRename = useCallback((project) => {
    if (!project) return
    const p = typeof project === 'string' ? { slug: project, prompt: project } : project
    setRenameTarget(p)
  }, [])

  const handleConfirmRename = useCallback((newPrompt) => {
    if (!renameTarget || !newPrompt.trim()) return
    const slug = renameTarget.slug
    const trimmed = newPrompt.trim()
    setRenameTarget(null)
    window.api?.send('rename_project', { slug, prompt: trimmed })
  }, [renameTarget])

  const handleOpenDelete = useCallback((project) => {
    if (!project) return
    const p = typeof project === 'string' ? { slug: project, prompt: project } : project
    if ((isGenerating || isGeneratingRef.current) && p.slug && p.slug === (generatingSlug || generatingSlugRef.current)) {
      console.warn('[handleOpenDelete] Cannot delete a project while a generation is active.')
      return
    }
    setDeleteTarget(p)
  }, [isGenerating, generatingSlug])

  const handleConfirmDelete = useCallback(async () => {
    if (!deleteTarget) return
    const slug = deleteTarget.slug
    if ((isGenerating || isGeneratingRef.current) && slug === (generatingSlug || generatingSlugRef.current)) {
      setDeleteTarget(null)
      return
    }
    setDeleteTarget(null)

    if (targetProjectSlug === slug) {
      navEpochRef.current += 1
      setTargetProjectSlug(null)
      targetProjectSlugRef.current = null
      setActiveChatId(null)
      activeChatIdRef.current = null
      setOpenChat(null)
      openChatRef.current = null
      setLoadingChatId(null)
      if (!isGenerating && !isGeneratingRef.current) {
        setLiveLog([])
        liveLogRef.current = []
        setLiveText('')
        liveTextRef.current = ''
        setLiveGlbPath(null)
      }
    }

    setProjects((prev) => prev.filter((p) => p.slug !== slug))
    await window.api?.send('delete_project', { slug })
    window.api?.send('list_projects', {})
  }, [deleteTarget, targetProjectSlug, isGenerating, generatingSlug])

  // ── Live Steering & Resumption Handlers ──────────────────────────────

  const handleSendGuidance = useCallback(async (message, files = []) => {
    const text = typeof message === 'string' ? message.trim() : ''
    const filePaths = (files || [])
      .map((file) => (typeof file === 'string' ? file : file?.path))
      .filter(Boolean)
    if ((!text && filePaths.length === 0) || (!isGenerating && !isGeneratingRef.current)) return
    const guidance = text || 'Use the attached files as additional references for the current build.'
    try {
      const reqId = await (window.api?.sendGuidance
        ? window.api.sendGuidance(guidance, filePaths)
        : window.api?.send('send_guidance', { message: guidance, files: filePaths }))
      if (typeof reqId === 'number' && reqId > 0) {
        pendingGuidanceReqsRef.current.set(reqId, { guidance, text })
      }
    } catch (err) {
      console.error('Failed to send guidance:', err)
      window.dispatchEvent(new CustomEvent('o5:guidance-rejected', {
        detail: { guidance, text, error: err?.message || 'Failed to send guidance' },
      }))
    }
  }, [isGenerating])

  const handleCancelGuidance = useCallback(async (message) => {
    if (!message) return
    try {
      await (window.api?.cancelGuidance ? window.api.cancelGuidance(message) : window.api?.send('cancel_guidance', { message }))
    } catch (err) {
      console.error('Failed to cancel guidance:', err)
    }
  }, [])

  const handleResumeBuild = useCallback(async (slug, instruction = '', files = []) => {
    if (!slug || isGenerating) return
    const insText = instruction.trim()
    if (!insText && (!files || files.length === 0)) return

    const chatId = activeChatId || openChat?.experiment_id || openChat?.chat_id || undefined
    const filePaths = (files || []).map((f) => (typeof f === 'string' ? f : f?.path)).filter(Boolean)
    try {
      navEpochRef.current += 1
      if (openChat && (openChat.slug === slug || openChat.project_slug === slug)) {
        generatingBaseChatRef.current = openChat
      } else {
        generatingBaseChatRef.current = null
      }
      if (openChat && (openChat.slug === slug || openChat.project_slug === slug) && Array.isArray(openChat.log)) {
        const initialLog = openChat.log.map((entry, idx) => ({
          ...entry,
          id: entry.id || `prev-${idx}`,
        }))
        const prevElapsed = extractProjectDuration(openChat)
        if (insText) {
          initialLog.push({
            id: nextLogId(),
            type: 'continuation',
            text: insText,
            files: filePaths,
            time: Date.now() / 1000,
            duration: prevElapsed > 0 ? prevElapsed : undefined,
          })
        }
        setLiveLog(initialLog)
        setLiveText(openChat.text || '')
        livePromptRef.current = openChat.prompt || slug
        setLivePrompt(openChat.prompt || slug)
        setLiveFiles(openChat.files || [])

        // Carry forward previous generation time so live timer continues smoothly
        setGeneratingStartTime(Date.now() - (prevElapsed * 1000))
      }
      setIsGenerating(true)
      isGeneratingRef.current = true
      setIsCancelling(false)
      setGeneratingSlug(slug)
      generatingSlugRef.current = slug
      if (chatId) {
        setGeneratingChatId(chatId)
        generatingChatIdRef.current = chatId
      }
      let computePolicy = 'device'
      try {
        computePolicy = localStorage.getItem('o5_compute_policy') || 'device'
      } catch {}
      const reqId = await window.api?.send('resume_build', {
        slug,
        experiment_id: chatId,
        chat_id: chatId,
        instruction: insText,
        files: filePaths,
        compute_policy: computePolicy,
      })
      if (typeof reqId === 'number' && reqId > 0 && !activeBuildReqIdRef.current) {
        activeBuildReqIdRef.current = reqId
      }
    } catch (err) {
      console.error('Failed to resume build:', err)
      activeBuildReqIdRef.current = null
      setIsGenerating(false)
      isGeneratingRef.current = false
      setGeneratingSlug(null)
      setGeneratingChatId(null)
      generatingSlugRef.current = null
      generatingChatIdRef.current = null
    }
  }, [openChat, activeChatId, isGenerating])

  const handleDeleteChat = useCallback(async (projectSlug, chatId) => {
    if (!projectSlug || !chatId || !window.api) return
    if (isGenerating && projectSlug === generatingSlug && (chatId === generatingChatId || chatId === generatingChatIdRef.current)) {
      console.warn('[handleDeleteChat] Cannot delete an experiment while it is generating.')
      return
    }
    if (activeChatId === chatId && targetProjectSlug === projectSlug) {
      setActiveChatId(null)
      activeChatIdRef.current = null
      setOpenChat(null)
      openChatRef.current = null
      setLoadingChatId(null)
    }
    await (window.api.deleteChat ? window.api.deleteChat(projectSlug, chatId) : window.api.send('delete_chat', { project: projectSlug, experiment_id: chatId, chat_id: chatId }))
    window.api.send('list_projects', {})
  }, [activeChatId, targetProjectSlug, isGenerating, generatingSlug, generatingChatId])

  const handleOpenBackgroundRun = useCallback(() => {
    if (!isGenerating || !generatingSlugRef.current) return
    navEpochRef.current += 1
    const genSlug = generatingSlugRef.current
    const genChatId = generatingChatIdRef.current
    setTargetProjectSlug(genSlug)
    targetProjectSlugRef.current = genSlug
    setActiveChatId(genChatId)
    activeChatIdRef.current = genChatId
    const cached = generatingBaseChatRef.current
    const cachedId = cached?.experiment_id || cached?.chat_id || cached?.id || null
    const sameCachedProj = cached && (cached.slug === genSlug || cached.project_slug === genSlug)
    if (cached && sameCachedProj && cachedId === genChatId) {
      setOpenChat(cached)
      openChatRef.current = cached
    } else {
      setOpenChat(null)
      openChatRef.current = null
      if (genSlug && genChatId && genChatId !== 'world_setup') {
        lastRequestedChatRef.current = { epoch: navEpochRef.current, slug: genSlug, expId: genChatId }
        if (window.api?.getChat) {
          window.api.getChat(genSlug, genChatId)
        } else {
          window.api?.send('get_chat', { project: genSlug, experiment_id: genChatId, chat_id: genChatId })
        }
      }
    }
    setLoadingChatId(null)
    setViewMode('project')
  }, [isGenerating])

  // ── Render ───────────────────────────────────────────────────────────

  if (viewMode === 'explorer' && explorerProject) {
    return <ExplorerViewer project={explorerProject} onBack={handleBackFromViewer} />
  }

  if (viewMode === 'viewer' && viewerGlbPath) {
    return <SceneViewer glbPath={viewerGlbPath} onBack={handleBackFromViewer} />
  }

  return (
    <div className="app">
      {backendTimedOut && !backendReady && (
        <div
          role="alert"
          style={{
            position: 'fixed',
            top: 12,
            left: '50%',
            transform: 'translateX(-50%)',
            zIndex: 10000,
            maxWidth: 'min(640px, calc(100vw - 32px))',
            padding: '10px 14px',
            border: '1px solid #805b3d',
            borderRadius: 8,
            background: '#30251d',
            color: '#f3d6bb',
            fontSize: 13,
            boxShadow: '0 6px 24px rgba(0,0,0,.35)',
          }}
        >
          The Python backend did not start. Generation is unavailable; restart the app after checking its startup logs.
        </div>
      )}
      <Sidebar
        projects={projects}
        projectsLoaded={projectsLoaded}
        targetProjectSlug={targetProjectSlug}
        activeProjectSlug={targetProjectSlug}
        activeChatId={activeChatId}
        loadingChatId={loadingChatId}
        generatingSlug={generatingSlug}
        generatingChatId={generatingChatId}
        isGenerating={isGenerating}
        isCollapsed={sidebarIsCollapsed}
        onToggleCollapse={toggleSidebar}
        backendReady={backendReady}
        onNewProject={() => {
          setSidebarCollapsed(false)
          handleReturnHome()
        }}
        onStartNewProject={handleReturnHome}
        onSelectProject={handleOpenProject}
        onOpenProject={handleOpenProject}
        onSelectChat={handleOpenChat}
        onOpenChat={handleOpenChat}
        onNewChat={handleStartNewChat}
        onStartNewChat={handleStartNewChat}
        onRenameProject={handleOpenRename}
        onDeleteProject={handleOpenDelete}
        onDeleteChat={handleDeleteChat}
        aiConfig={aiConfig}
        isSettingsOpen={settingsOpen}
        settingsSection={settingsSection}
        onOpenSettings={(sec) => openSettings(typeof sec === 'string' ? sec : 'models')}
        onCloseSettings={closeSettings}
        onSelectSettingsSection={(sec) => {
          setSettingsSection(sec)
          if (sec !== 'compute') setPendingComputePolicy(null)
        }}
      />
      <main className="main">
        {settingsOpen && (
          <SettingsView
            section={settingsSection}
            aiConfig={aiConfig}
            computeConfig={computeConfig}
            pendingComputePolicy={pendingComputePolicy}
            appInfo={appInfo}
            onSelectSection={(sec) => {
              setSettingsSection(sec)
              if (sec !== 'compute') setPendingComputePolicy(null)
            }}
            onAiUpdated={applyAiConfigSnapshot}
            onComputeUpdated={(saved) => {
              applyComputeConfigSnapshot(saved)
              setPendingComputePolicy(null)
            }}
          />
        )}
        <div style={settingsOpen ? { display: 'none' } : { display: 'contents' }}>
          <ProjectView
            projects={projects}
            openChat={openChat}
            selectedProject={openChat}
            targetProject={targetProject}
            activeProject={targetProject}
            targetProjectSlug={targetProjectSlug}
            activeProjectSlug={targetProjectSlug}
            activeChatId={activeChatId}
            loadingChatId={loadingChatId}
            generatingSlug={generatingSlug}
            generatingChatId={generatingChatId}
            generatingStartTime={generatingStartTime}
            isGenerating={isGenerating}
            isCancelling={isCancelling}
            liveLog={liveLog}
            liveText={liveText}
            livePrompt={livePrompt}
            liveFiles={liveFiles}
            liveProjectPath={liveProjectPath}
            liveExperimentPath={liveExperimentPath}
            liveArtifacts={liveArtifacts}
            liveGlbPath={liveGlbPath}
            liveBlendPath={liveBlendPath}
            backendReady={backendReady}
            serviceStatus={serviceStatus}
            onGenerate={handleGenerate}
            onCancel={handleCancel}
            onExplore={handleExplore}
            onRenameProject={handleOpenRename}
            onDeleteProject={handleOpenDelete}
            onOpenProject={handleOpenProject}
            onSelectProject={handleOpenProject}
            onSetTargetProject={handleSetTargetProject}
            onSelectProjectContext={handleSetTargetProject}
            onCloseChat={handleCloseChat}
            onBack={handleCloseChat}
            onStartNewProject={handleStartNewProject}
            onNewProject={handleStartNewProject}
            onSelectFolder={handleStartNewProject}
            onSendGuidance={handleSendGuidance}
            onCancelGuidance={handleCancelGuidance}
            onResumeBuild={handleResumeBuild}
            onOpenBackgroundRun={handleOpenBackgroundRun}
          />
        </div>
      </main>

      <RenameModal
        isOpen={!!renameTarget}
        initialValue={renameTarget?.name || renameTarget?.slug || renameTarget?.prompt || ''}
        onSave={handleConfirmRename}
        onClose={() => setRenameTarget(null)}
      />

      <DeleteConfirmModal
        isOpen={!!deleteTarget}
        projectName={deleteTarget?.name || deleteTarget?.slug || deleteTarget?.prompt || ''}
        onConfirm={handleConfirmDelete}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}
