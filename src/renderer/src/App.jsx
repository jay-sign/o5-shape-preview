import { useState, useEffect, useCallback, useRef } from 'react'
import Sidebar from './components/Sidebar'
import ProjectView from './components/ProjectView'
import SceneViewer from './components/SceneViewer'
import ExplorerViewer from './components/ExplorerViewer'
import { RenameModal, DeleteConfirmModal } from './components/Modals'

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
          setIsGenerating(true)
          setGeneratingSlug(slug)
          setGeneratingStartTime(Date.now())
          setIsCancelling(false)
          setLiveLog([])
          setLiveText('')
          setLiveProjectPath(projectDir)
          setLiveGlbPath(null)
          setLiveBlendPath(null)
          setSelectedSlug(slug)
          setSelectedProject(null)
          // Add to sidebar immediately
          if (slug) {
            setProjects((prev) => {
              if (prev.some((p) => p.slug === slug)) return prev
              return [{
                slug,
                prompt: livePromptRef.current,
                status: 'generating',
                has_glb: false,
                glb_path: null,
                has_blend: false,
                blend_path: null,
              }, ...prev]
            })
          }
          break
        }

        case 'thought':
          setLiveLog((prev) => [
            ...prev,
            { id: nextLogId(), type: 'thought', text: msg.data.topic },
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
        activeSlug={selectedSlug}
        isGenerating={isGenerating}
        onNewProject={handleNewProject}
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
