import { useState, useEffect, useCallback, useRef } from 'react'
import Sidebar from './components/Sidebar'
import ProjectView from './components/ProjectView'
import SceneViewer from './components/SceneViewer'
import ExplorerViewer from './components/ExplorerViewer'
import { RenameModal, DeleteConfirmModal } from './components/Modals'

function extractProjectDuration(project) {
  if (!project) return 0
  if (typeof project.duration === 'number' && project.duration > 0) {
    return project.duration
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
  const [backendReady, setBackendReady] = useState(false)

  // Current project state
  const [selectedSlug, setSelectedSlug] = useState(null)
  const [selectedProject, setSelectedProject] = useState(null) // full project data from get_project
  const [isGenerating, setIsGenerating] = useState(false)
  const [generatingSlug, setGeneratingSlug] = useState(null)
  const [generatingStartTime, setGeneratingStartTime] = useState(null)
  const [liveLog, setLiveLog] = useState([])         // live activity during generation
  const [liveText, setLiveText] = useState('')        // live AI text during generation
  const [livePrompt, setLivePrompt] = useState('')    // prompt text for current generation
  const [liveFiles, setLiveFiles] = useState([])      // attached reference files for current generation
  const [liveProjectPath, setLiveProjectPath] = useState(null) // absolute directory of active generation
  const [liveGlbPath, setLiveGlbPath] = useState(null)
  const [liveBlendPath, setLiveBlendPath] = useState(null)
  const [isCancelling, setIsCancelling] = useState(false)

  // The backend message handler is installed once, so it can't read state
  // directly — livePrompt would be frozen at its initial '' and every new
  // sidebar entry would have a blank title until the next list_projects.
  const livePromptRef = useRef('')

  // Viewer / Explorer
  const [viewMode, setViewMode] = useState('project') // 'project' | 'viewer' | 'explorer'
  const [viewerGlbPath, setViewerGlbPath] = useState(null)
  const [explorerProject, setExplorerProject] = useState(null)

  // Modals
  const [renameTarget, setRenameTarget] = useState(null) // { slug, prompt }
  const [deleteTarget, setDeleteTarget] = useState(null) // { slug, prompt }

  // Service status (Kill Switch / Maintenance)
  const [serviceStatus, setServiceStatus] = useState(null) // { enabled: boolean, message: string }

  // Sidebar collapsed rail state (toggled via button or Cmd/Ctrl+B)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  // ── Backend message handler ──────────────────────────────────────────

  useEffect(() => {
    if (!window.api) return

    // 1. Immediate startup check: query if backend is already ready
    window.api.getBackendStatus?.().then((status) => {
      if (status?.ready) {
        setBackendReady(true)
        if (status.projects && Array.isArray(status.projects)) {
          setProjects(status.projects)
        }
        window.api.send('list_projects', {})
      }
    }).catch((err) => console.warn('[App] Error querying backend status:', err))

    // 2. Fallback startup probe: if backend is not ready, poll every 600ms (stops once ready)
    const startupInterval = setInterval(() => {
      window.api.getBackendStatus?.().then((status) => {
        if (status?.ready) {
          setBackendReady(true)
          if (status.projects && Array.isArray(status.projects)) {
            setProjects((prev) => prev.length === 0 ? status.projects : prev)
          }
          window.api.send('list_projects', {})
          clearInterval(startupInterval)
        }
      }).catch(() => {})
    }, 600)

    const cleanup = window.api.onBackendMessage((msg) => {
      if (msg.event === 'ready') {
        setBackendReady(true)
        window.api.send('list_projects', {})
        clearInterval(startupInterval)
        return
      }

      // Handle results from get_project / list_projects
      if ('result' in msg) {
        if (Array.isArray(msg.result)) {
          setProjects(msg.result)
          setBackendReady(true)
          clearInterval(startupInterval)
        } else if (msg.result?.type === 'project') {
          setSelectedProject(msg.result.data)
        }
        return
      }

      switch (msg.event) {
        case 'build_started': {
          const slug = msg.data?.slug || null
          const projectDir = msg.data?.project_dir || null
          const isResumed = !!msg.data?.resumed
          setIsGenerating(true)
          setGeneratingSlug(slug)
          setIsCancelling(false)
          if (!isResumed) {
            setLiveLog([])
            setLiveText('')
            setGeneratingStartTime((prev) => prev || Date.now())
          } else {
            const prevElapsed = (typeof msg.data?.duration === 'number' && msg.data.duration > 0)
              ? msg.data.duration
              : extractProjectDuration(selectedProject)
            setGeneratingStartTime((prev) => {
              if (prevElapsed > 0) return Date.now() - (prevElapsed * 1000)
              return prev || Date.now()
            })
          }
          setLiveProjectPath(projectDir)
          setLiveGlbPath(null)
          setLiveBlendPath(null)
          setSelectedSlug(slug)
          setSelectedProject(null)
          // Add to sidebar immediately with valid created timestamp
          if (slug) {
            const nowTs = Date.now() / 1000
            setProjects((prev) => {
              if (prev.some((p) => p.slug === slug)) {
                return prev.map((p) => (p.slug === slug ? { ...p, status: 'generating', created: p.created || nowTs } : p))
              }
              return [{
                slug,
                prompt: livePromptRef.current,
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

        case 'user_guidance':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              type: 'user_guidance',
              text: msg.data?.message || '',
              time: msg.data?.time || Date.now() / 1000,
            },
          ])
          break

        case 'continuation':
          setLiveLog((prev) => {
            const txt = msg.data?.instruction || ''
            const duration = msg.data?.duration
            const time = msg.data?.time || Date.now() / 1000
            if (prev.length > 0 && prev[prev.length - 1].type === 'continuation' && prev[prev.length - 1].text === txt) {
              return prev.map((e, idx) => (idx === prev.length - 1 ? { ...e, duration: duration || e.duration } : e))
            }
            return [
              ...prev,
              {
                id: nextLogId(),
                type: 'continuation',
                text: txt,
                time,
                duration,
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
            },
          ])
          break

        case 'deliberation_step':
          // Internal deliberation steps hidden from UI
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

        case 'text':
          setLiveText((prev) => prev + msg.data.content)
          break

        case 'text_done':
          // The model finished a message. Keep the narration on screen, but mark
          // it settled so the next turn's text starts a fresh block.
          setLiveText((prev) => (prev.endsWith('\n') || prev === '' ? prev : prev + '\n'))
          break

        case 'tool_call':
          setLiveLog((prev) => [
            ...prev,
            {
              id: nextLogId(),
              callId: msg.data.call_id,
              type: 'tool',
              name: msg.data.name,
              args: msg.data.args,
              status: 'running',
              images: [],
              time: msg.data?.time || Date.now() / 1000,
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
              status: msg.data.error ? 'failed' : 'done',
              elapsed: msg.data.elapsed,
              error: msg.data.error || null,
              skipped: !!msg.data.skipped,
              images: msg.data.images || next[idx].images || [],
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

        case 'complete':
          setIsGenerating(false)
          setIsCancelling(false)
          setGeneratingSlug(null)
          setLiveGlbPath(msg.data?.glb_path || null)
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          // Resolve any remaining running log entries to done
          setLiveLog((prev) => prev.map((e) => e.status === 'running' ? { ...e, status: 'done' } : e))
          // Refresh projects list and load the completed project
          window.api.send('list_projects', {})
          if (msg.data?.slug) {
            window.api.send('get_project', { slug: msg.data.slug })
          }
          break

        case 'cancelled':
          setIsGenerating(false)
          setIsCancelling(false)
          setGeneratingSlug(null)
          setLiveGlbPath(msg.data?.glb_path || null)
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          setLiveLog((prev) => [
            ...prev.map((e) => e.status === 'running' ? { ...e, status: 'failed' } : e),
            { id: nextLogId(), type: 'warning', text: 'Generation stopped' },
          ])
          window.api.send('list_projects', {})
          if (msg.data?.slug) {
            window.api.send('get_project', { slug: msg.data.slug })
          }
          break

        case 'service_status':
          setServiceStatus(msg.data)
          break

        case 'error':
          setIsGenerating(false)
          setIsCancelling(false)
          setGeneratingSlug(null)
          if (msg.data?.message && (msg.data.message.includes('disabled') || msg.data.message.includes('offline') || msg.data.message.includes('maintenance'))) {
            setServiceStatus({ enabled: false, message: msg.data.message })
          }
          if (msg.data?.blend_path) {
            setLiveBlendPath(msg.data.blend_path)
          }
          setLiveLog((prev) => [
            ...prev,
            { id: nextLogId(), type: 'error', text: msg.data?.message || 'Unknown error' },
          ])
          window.api.send('list_projects', {})
          break
      }
    })

    return () => {
      clearInterval(startupInterval)
      cleanup?.()
    }
  }, [])

  // ── Actions ──────────────────────────────────────────────────────────

  const handleGenerate = useCallback(async (prompt, attachments = []) => {
    if (!prompt.trim() || isGenerating || !backendReady || !window.api) return
    // Clear previous project selection and save prompt
    const trimmed = prompt.trim()
    const files = (attachments || []).map((a) => a?.path).filter(Boolean)
    setSelectedProject(null)
    setLiveLog([])
    setLiveText('')
    setLivePrompt(trimmed)
    setLiveFiles(attachments || [])
    setGeneratingStartTime(Date.now())
    livePromptRef.current = trimmed
    setLiveGlbPath(null)
    await window.api.send('build', { prompt: trimmed, files })
  }, [isGenerating, backendReady])

  const handleCancel = useCallback(async () => {
    if (!isGenerating || !window.api) return
    setIsCancelling(true)
    await window.api.send('cancel', {})
  }, [isGenerating])

  const handleSelectProject = useCallback((project) => {
    if (!project) return
    const slug = typeof project === 'string' ? project : project.slug
    setSelectedSlug(slug)
    setViewMode('project')

    if (slug === generatingSlug) {
      setSelectedProject(null)
    } else {
      setSelectedProject(null) // clear while loading
      window.api.send('get_project', { slug })
    }
  }, [generatingSlug])

  const handleNewProject = useCallback(() => {
    setSelectedSlug(null)
    setSelectedProject(null)
    setViewMode('project')
  }, [])

  useEffect(() => {
    const handleKeyDown = (e) => {
      // Cmd/Ctrl+B to toggle collapsed state of sidebar
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setSidebarCollapsed((v) => !v)
      }
      // Cmd/Ctrl+N to create new project (when not typing in an input/textarea)
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'n' && !e.shiftKey) {
        if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return
        e.preventDefault()
        setSidebarCollapsed(false)
        handleNewProject()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [handleNewProject])

  const handleExplore = useCallback((target) => {
    if (!target) return
    if (typeof target === 'object') {
      if (target.has_blend || target.blend_path) {
        setExplorerProject(target)
        setViewMode('explorer')
      } else if (target.glb_path) {
        setViewerGlbPath(target.glb_path)
        setViewMode('viewer')
      } else {
        setExplorerProject(target)
        setViewMode('explorer')
      }
    } else if (typeof target === 'string') {
      if (target.endsWith('.blend')) {
        setExplorerProject(selectedProject || { slug: selectedSlug, blend_path: target })
        setViewMode('explorer')
      } else {
        setViewerGlbPath(target)
        setViewMode('viewer')
      }
    }
  }, [selectedProject, selectedSlug])

  const handleBackFromViewer = useCallback(() => {
    setViewMode('project')
    setExplorerProject(null)
    setViewerGlbPath(null)
  }, [])

  // ── Project Rename & Delete Modal Triggers ───────────────────────────

  const handleOpenRename = useCallback((project) => {
    if (!project) return
    const p = typeof project === 'string' ? { slug: project, prompt: project } : project
    setRenameTarget(p)
  }, [])

  const handleConfirmRename = useCallback(async (newPrompt) => {
    if (!renameTarget || !newPrompt.trim()) return
    const slug = renameTarget.slug
    const trimmed = newPrompt.trim()
    setRenameTarget(null)

    // Optimistic update
    setProjects((prev) =>
      prev.map((p) => (p.slug === slug ? { ...p, prompt: trimmed } : p))
    )
    setSelectedProject((prev) => (prev && prev.slug === slug ? { ...prev, prompt: trimmed } : prev))

    await window.api?.send('rename_project', { slug, prompt: trimmed })
    window.api?.send('list_projects', {})
  }, [renameTarget])

  const handleOpenDelete = useCallback((project) => {
    if (!project) return
    const p = typeof project === 'string' ? { slug: project, prompt: project } : project
    setDeleteTarget(p)
  }, [])

  const handleConfirmDelete = useCallback(async () => {
    if (!deleteTarget) return
    const slug = deleteTarget.slug
    setDeleteTarget(null)

    if (selectedSlug === slug) {
      setSelectedSlug(null)
      setSelectedProject(null)
      setLiveLog([])
      setLiveText('')
      setLiveGlbPath(null)
    }

    setProjects((prev) => prev.filter((p) => p.slug !== slug))
    await window.api?.send('delete_project', { slug })
    window.api?.send('list_projects', {})
  }, [deleteTarget, selectedSlug])

  // ── Live Steering & Resumption Handlers ──────────────────────────────

  const handleSendGuidance = useCallback(async (message, files = []) => {
    if (!message || !message.trim() || !isGenerating) return
    const text = message.trim()
    try {
      await (window.api?.sendGuidance ? window.api.sendGuidance(text, files) : window.api?.send('send_guidance', { message: text, files }))
    } catch (err) {
      console.error('Failed to send guidance:', err)
    }
  }, [isGenerating])

  const handleResumeBuild = useCallback(async (slug, instruction = '', files = []) => {
    if (!slug || isGenerating) return
    const insText = instruction.trim()
    try {
      if (selectedProject && selectedProject.slug === slug && Array.isArray(selectedProject.log)) {
        const initialLog = selectedProject.log.map((entry, idx) => ({
          ...entry,
          id: entry.id || `prev-${idx}`,
        }))
        const prevElapsed = extractProjectDuration(selectedProject)
        if (insText) {
          initialLog.push({
            id: nextLogId(),
            type: 'continuation',
            text: insText,
            time: Date.now() / 1000,
            duration: prevElapsed > 0 ? prevElapsed : undefined,
          })
        }
        setLiveLog(initialLog)
        setLiveText(selectedProject.text || '')
        livePromptRef.current = selectedProject.prompt || slug
        setLivePrompt(selectedProject.prompt || slug)
        setLiveFiles(selectedProject.files || [])

        // Carry forward previous generation time so live timer continues smoothly
        setGeneratingStartTime(Date.now() - (prevElapsed * 1000))
      }
      await (window.api?.resumeBuild
        ? window.api.resumeBuild(slug, insText, files)
        : window.api?.send('resume_build', { slug, instruction: insText, files }))
    } catch (err) {
      console.error('Failed to resume build:', err)
    }
  }, [selectedProject, isGenerating])

  // ── Render ───────────────────────────────────────────────────────────

  if (viewMode === 'explorer' && explorerProject) {
    return <ExplorerViewer project={explorerProject} onBack={handleBackFromViewer} />
  }

  if (viewMode === 'viewer' && viewerGlbPath) {
    return <SceneViewer glbPath={viewerGlbPath} onBack={handleBackFromViewer} />
  }

  return (
    <div className="app">
      <Sidebar
        projects={projects}
        selectedSlug={selectedSlug}
        generatingSlug={generatingSlug}
        isGenerating={isGenerating}
        isCollapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
        backendReady={backendReady}
        onNewProject={() => {
          setSidebarCollapsed(false)
          handleNewProject()
        }}
        onSelectProject={handleSelectProject}
        onRenameProject={handleOpenRename}
        onDeleteProject={handleOpenDelete}
      />
      <main className="main">
        <ProjectView
          selectedProject={selectedProject}
          selectedSlug={selectedSlug}
          generatingSlug={generatingSlug}
          generatingStartTime={generatingStartTime}
          isGenerating={isGenerating}
          isCancelling={isCancelling}
          liveLog={liveLog}
          liveText={liveText}
          livePrompt={livePrompt}
          liveFiles={liveFiles}
          liveProjectPath={liveProjectPath}
          liveGlbPath={liveGlbPath}
          liveBlendPath={liveBlendPath}
          backendReady={backendReady}
          serviceStatus={serviceStatus}
          onGenerate={handleGenerate}
          onCancel={handleCancel}
          onExplore={handleExplore}
          onRenameProject={handleOpenRename}
          onDeleteProject={handleOpenDelete}
          onSelectProject={handleSelectProject}
          onSendGuidance={handleSendGuidance}
          onResumeBuild={handleResumeBuild}
        />
      </main>

      <RenameModal
        isOpen={!!renameTarget}
        initialValue={renameTarget?.prompt || renameTarget?.slug || ''}
        onSave={handleConfirmRename}
        onClose={() => setRenameTarget(null)}
      />

      <DeleteConfirmModal
        isOpen={!!deleteTarget}
        projectName={deleteTarget?.prompt || deleteTarget?.slug || ''}
        onConfirm={handleConfirmDelete}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}
