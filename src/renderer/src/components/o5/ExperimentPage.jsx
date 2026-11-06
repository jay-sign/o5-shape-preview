import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import './experiment-page.css'
import ToolIcon, { Icon } from './ToolIcon'
import ArtifactDetailViewer, { smart, formatFilename, formatFileSize, COMPUTE_POLICIES, CloudPolicyIcon } from './ArtifactViewer'
import ReferenceCard, { PaperSvg, isImageFile, isPdfOrDoc } from './ReferenceCard'

export function formatDigitalTimer(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds || 0))
  const days = Math.floor(s / 86400)
  const hrs = Math.floor((s % 86400) / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60

  if (days > 0) {
    return `${days}d ${hrs}h ${String(mins).padStart(2, '0')}m`
  }
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

export function formatDuration(totalSeconds) {
  if (totalSeconds == null || isNaN(totalSeconds) || totalSeconds <= 0) return '0s'
  const s = Math.max(0, Math.round(totalSeconds))
  const days = Math.floor(s / 86400)
  const hrs = Math.floor((s % 86400) / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60

  if (days > 0) {
    return `${days}d ${hrs}h ${String(mins).padStart(2, '0')}m`
  }
  if (hrs > 0) {
    return mins > 0
      ? `${hrs}h ${String(mins).padStart(2, '0')}m ${String(secs).padStart(2, '0')}s`
      : `${hrs}h ${String(secs).padStart(2, '0')}s`
  }
  if (mins > 0) {
    return `${mins}m ${String(secs).padStart(2, '0')}s`
  }
  return `${secs}s`
}

const formatSeconds = formatDigitalTimer

export function getArtifactKind(name = '') {
  const info = getArtifactInfo(name)
  if (info.type === 'image') return 'p'
  if (info.type === 'video') return 'v'
  if (info.type === '3d') return 'm'
  if (info.type === 'tabular') return 'csv'
  if (info.type === 'document') return 'md'
  return 'file'
}

export const TYPE_NAMES = {
  v: 'Video',
  p: 'Chart / Visual',
  m: '3D model',
  csv: 'Data',
  md: 'Report',
  file: 'File',
}

export function getArtifactInfo(name = '') {
  const ext = String(name || '').split('.').pop()?.toLowerCase() || ''

  // Visual / Media
  if (['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'bmp'].includes(ext)) {
    return {
      category: 'media',
      type: 'image',
      label: 'Image / Visual',
      extLabel: ext.toUpperCase(),
      color: '#c4896a',
      accentBg: 'rgba(196, 137, 106, 0.12)',
      borderAccent: 'rgba(196, 137, 106, 0.28)',
      isVisual: true,
    }
  }
  if (['mp4', 'webm', 'mov', 'avi', 'mkv'].includes(ext)) {
    return {
      category: 'media',
      type: 'video',
      label: 'Simulation Video',
      extLabel: ext.toUpperCase(),
      color: '#e5c07b',
      accentBg: 'rgba(229, 192, 123, 0.12)',
      borderAccent: 'rgba(229, 192, 123, 0.28)',
      isVisual: true,
    }
  }
  if (['glb', 'gltf'].includes(ext)) {
    return {
      category: 'media',
      type: '3d',
      label: '3D Model',
      extLabel: ext.toUpperCase(),
      color: '#61afef',
      accentBg: 'rgba(97, 175, 239, 0.12)',
      borderAccent: 'rgba(97, 175, 239, 0.28)',
      isVisual: true,
    }
  }
  if (['blend', 'obj', 'fbx', 'stl'].includes(ext)) {
    return {
      category: 'file',
      type: '3d',
      label: ext === 'blend' ? '3D Scene Asset' : '3D Asset',
      extLabel: ext.toUpperCase(),
      color: '#61afef',
      accentBg: 'rgba(97, 175, 239, 0.08)',
      borderAccent: 'rgba(97, 175, 239, 0.24)',
      isVisual: false,
    }
  }
  if (['html', 'htm'].includes(ext)) {
    return {
      category: 'media',
      type: 'interactive',
      label: 'Interactive View',
      extLabel: 'HTML',
      color: '#98c379',
      accentBg: 'rgba(152, 195, 121, 0.12)',
      borderAccent: 'rgba(152, 195, 121, 0.28)',
      isVisual: true,
    }
  }

  // Non-media Files with dedicated icons and styling
  if (['csv', 'tsv', 'parquet', 'arrow', 'xlsx', 'xls'].includes(ext)) {
    return {
      category: 'file',
      type: 'tabular',
      label: 'Data Sheet',
      extLabel: ext.toUpperCase(),
      color: '#4ec9b0', // teal / emerald
      accentBg: 'rgba(78, 201, 176, 0.08)',
      borderAccent: 'rgba(78, 201, 176, 0.24)',
      isVisual: false,
    }
  }
  if (['md', 'markdown', 'txt', 'rtf', 'rst'].includes(ext)) {
    return {
      category: 'file',
      type: 'document',
      label: 'Document Report',
      extLabel: ext === 'markdown' ? 'MD' : ext.toUpperCase(),
      color: '#7aa2f7', // cool slate blue
      accentBg: 'rgba(122, 162, 247, 0.08)',
      borderAccent: 'rgba(122, 162, 247, 0.24)',
      isVisual: false,
    }
  }
  if (ext === 'pdf') {
    return {
      category: 'file',
      type: 'pdf',
      label: 'PDF Document',
      extLabel: 'PDF',
      color: '#f7768e', // terracotta / soft coral
      accentBg: 'rgba(247, 118, 142, 0.08)',
      borderAccent: 'rgba(247, 118, 142, 0.24)',
      isVisual: false,
    }
  }
  if (['py', 'pyw', 'ipynb'].includes(ext)) {
    return {
      category: 'file',
      type: 'python',
      label: 'Python Script',
      extLabel: 'PY',
      color: '#e0af68', // warm amber
      accentBg: 'rgba(224, 175, 104, 0.08)',
      borderAccent: 'rgba(224, 175, 104, 0.24)',
      isVisual: false,
    }
  }
  if (['js', 'ts', 'jsx', 'tsx', 'mjs', 'cjs'].includes(ext)) {
    return {
      category: 'file',
      type: 'script',
      label: 'Code Script',
      extLabel: ext.toUpperCase(),
      color: '#e5c07b',
      accentBg: 'rgba(229, 192, 123, 0.08)',
      borderAccent: 'rgba(229, 192, 123, 0.24)',
      isVisual: false,
    }
  }
  if (['json', 'jsonl', 'yaml', 'yml', 'toml', 'xml', 'ini', 'env'].includes(ext)) {
    return {
      category: 'file',
      type: 'config',
      label: 'Data / Config',
      extLabel: ext.toUpperCase(),
      color: '#bb9af7', // iris / purple
      accentBg: 'rgba(187, 154, 247, 0.08)',
      borderAccent: 'rgba(187, 154, 247, 0.24)',
      isVisual: false,
    }
  }
  if (['zip', 'tar', 'gz', 'tgz', '7z', 'rar', 'bz2'].includes(ext)) {
    return {
      category: 'file',
      type: 'archive',
      label: 'Archive Package',
      extLabel: 'ZIP',
      color: '#f0c674',
      accentBg: 'rgba(240, 198, 116, 0.08)',
      borderAccent: 'rgba(240, 198, 116, 0.24)',
      isVisual: false,
    }
  }

  // Fallback generic file
  return {
    category: 'file',
    type: 'generic',
    label: 'File Deliverable',
    extLabel: (ext || 'FILE').toUpperCase().slice(0, 4),
    color: '#98948b',
    accentBg: 'rgba(152, 148, 139, 0.06)',
    borderAccent: 'rgba(152, 148, 139, 0.18)',
    isVisual: false,
  }
}

export function getArtifactFileIconName(filename = '') {
  const ext = (filename.split('.').pop() || '').toLowerCase()
  if (['csv', 'tsv'].includes(ext)) return 'table'
  if (['md', 'markdown', 'txt'].includes(ext)) return 'report'
  if (['pdf'].includes(ext)) return 'file'
  if (['xlsx', 'xls'].includes(ext)) return 'heat'
  if (['pptx', 'ppt', 'deck'].includes(ext)) return 'deck'
  if (['py'].includes(ext)) return 'py'
  if (['blend', 'obj', 'fbx', 'stl', 'glb', 'gltf'].includes(ext)) return 'cube'
  if (['json', 'yaml', 'yml', 'js', 'jsx', 'ts', 'tsx', 'cpp', 'c', 'h', 'rs', 'go', 'sh', 'xml'].includes(ext)) return 'code'
  if (['form'].includes(ext)) return 'ask'
  return 'file'
}

export function ArtifactFileIcon({ filename, type, size = 18 }) {
  const iconName = filename ? getArtifactFileIconName(filename) : (type === 'tabular' ? 'table' : type === 'python' ? 'py' : type === 'document' ? 'report' : 'file')
  return <ToolIcon name={iconName} className="ic" style={{ width: size, height: size }} />
}

function FileEmblem({ info }) {
  return (
    <div
      className="file-emblem"
      style={{
        borderColor: info.borderAccent,
        background: `linear-gradient(180deg, ${info.accentBg} 0%, rgba(255, 255, 255, 0.015) 100%)`,
      }}
    >
      <div className="file-emblem-icon">
        <ArtifactFileIcon type={info.type} color={info.color} size={18} />
      </div>
      <span className="file-emblem-badge" style={{ color: info.color }}>
        {info.extLabel}
      </span>
    </div>
  )
}

export function isPrimaryDeliverable(filename = '') {
  const name = String(filename || '').toLowerCase()
  const ext = (name.split('.').pop() || '').toLowerCase()

  // Internal test scripts and scratch runners are NEVER deliverables
  if (/^test_|_test\.py$|^temp_|^check_|\.sh$/i.test(name)) return false

  // Intermediate builder / renderer scripts used to create figures/videos
  if (/^build_|^generate_|^render_/i.test(name)) return false

  // Internal XML mesh parts, fixtures, entities
  if (/^e_.*\.xml$|scene\.blend|scene\.py/i.test(name)) return false

  // Internal dev notes, tracking state, and markdown scratchpads
  if (['deviations.md', 'review.md', 'progress.json', 'experiment.md', 'design.md', 'todo.md', 'readme.md'].includes(name)) {
    return false
  }

  // Primary deliverables:
  // 1. Core summary reports
  if (['report.md', 'summary.md', 'report.pdf', 'paper.pdf'].includes(name) || ext === 'pdf') return true

  // 2. Structured answer/results
  if (['answer.json', 'results.json', 'summary.json'].includes(name)) return true

  // 3. Telemetry, tables, spreadsheets
  if (['csv', 'tsv', 'xlsx', 'xls'].includes(ext)) return true

  // 4. Primary runnable simulation entry script
  if (['simulation.py', 'drop_test.py', 'run.py', 'rerun.py', 'main.py'].includes(name)) return true

  // 5. Slides, decks, forms
  if (['pptx', 'ppt', 'deck', 'form'].includes(ext)) return true

  // 6. User-facing reports in markdown
  if (ext === 'md') return true

  return false
}

export function getArtifactSubtitle(art, info = {}) {
  if (art?.description && typeof art.description === 'string' && art.description.trim()) {
    return art.description.trim()
  }
  const name = String(art?.name || '').toLowerCase()
  const size = formatFileSize(art?.size, art?.content)

  if (info?.type === 'video') {
    if (name.includes('rollout')) return `Simulation rollout · ${size}`
    if (name.includes('terrain') || name.includes('nav')) return `Terrain navigation · ${size}`
    if (name.includes('showcase')) return `Showcase recording · ${size}`
    return `Simulation rollout · ${size}`
  }
  if (info?.type === 'image') {
    if (name.includes('stability') || name.includes('comparison')) return `Stability comparison · ${size}`
    if (name.includes('curve') || name.includes('chart')) return `Performance chart · ${size}`
    if (name.includes('frame') || name.includes('render')) return `Camera render · ${size}`
    return `Performance chart · ${size}`
  }
  if (info?.type === 'html') {
    return 'Interactive 3D replay'
  }
  if (info?.type === '3d') {
    return `3D model mesh · ${size}`
  }
  if (info?.type === 'tabular' || name.endsWith('.csv') || name.endsWith('.tsv')) {
    return `Telemetry data · ${size}`
  }
  if (info?.type === 'document' || name.endsWith('.md')) {
    if (name.includes('report')) return 'Summary and ranking'
    return 'Summary report · MD'
  }
  if (info?.type === 'pdf' || name.endsWith('.pdf')) {
    return `Report document · ${size}`
  }
  if (info?.type === 'python' || name.endsWith('.py')) {
    if (name.includes('rerun') || name.includes('simulation') || name.includes('run')) {
      return 'Simulation script'
    }
    return `Python script · ${size}`
  }
  if (name.endsWith('.json')) {
    if (name.includes('answer')) return 'Structured result'
    return `JSON data · ${size}`
  }
  if (['pptx', 'ppt', 'deck'].some((e) => name.endsWith('.' + e))) {
    return `Results deck · ${size}`
  }
  if (name.endsWith('.form')) {
    return 'Settings for next run'
  }
  return info?.label || 'Deliverable'
}

function MediaThumb({ info, art, src }) {
  const [imgError, setImgError] = useState(false)

  useEffect(() => {
    setImgError(false)
  }, [src])

  if (info.type === 'image') {
    if (imgError || !src) {
      return (
        <div style={{ display: 'grid', placeItems: 'center', width: '100%', height: '100%', color: 'var(--mut)', background: '#0e0e0e' }}>
          <ToolIcon name="img" style={{ width: 20, height: 20, color: 'var(--mut)' }} />
        </div>
      )
    }
    return (
      <img
        src={src}
        alt={art.name}
        onError={() => setImgError(true)}
        style={{ width: '100%', height: '100%', objectFit: 'cover', background: '#0e0e0e', display: 'block' }}
      />
    )
  }

  if (info.type === 'video') {
    return (
      <div style={{ position: 'relative', width: '100%', height: '100%', background: '#0e0e0e', overflow: 'hidden' }}>
        {src && !imgError ? (
          <video
            src={src}
            muted
            preload="auto"
            playsInline
            onError={(e) => {
              const code = e.currentTarget?.error?.code
              if (code && code !== 1) {
                setImgError(true)
              }
            }}
            onLoadedMetadata={(e) => {
              try {
                if (e.currentTarget.currentTime === 0) {
                  e.currentTarget.currentTime = 0.1
                }
              } catch (_) {}
            }}
            style={{ width: '100%', height: '100%', objectFit: 'cover', background: '#0e0e0e', display: 'block' }}
          />
        ) : (
          <div style={{ display: 'grid', placeItems: 'center', width: '100%', height: '100%', color: 'var(--mut)', background: '#0e0e0e' }}>
            <ToolIcon name="vid" style={{ width: 20, height: 20 }} />
          </div>
        )}
      </div>
    )
  }

  if (info.type === '3d') {
    return (
      <div style={{ width: '100%', height: '100%', background: '#0e0e0e', display: 'grid', placeItems: 'center' }}>
        <svg viewBox="0 0 76 48" style={{ width: '100%', height: '100%', display: 'block' }} aria-hidden="true">
          <g stroke="#4b4943" strokeWidth="1.4" fill="none" strokeLinecap="round" strokeLinejoin="round">
            <path d="M38 10l20 11.5v15L38 48 18 36.5v-15z" />
            <path d="M18 21.5l20 11.5 20-11.5M38 33v15" />
          </g>
        </svg>
      </div>
    )
  }

  // Interactive HTML - Authentic parameter slider schematic from o5 Shape v2.html
  return (
    <div style={{ width: '100%', height: '100%', background: '#0e0e0e', display: 'grid', placeItems: 'center' }}>
      <svg viewBox="0 0 76 48" style={{ width: '100%', height: '100%', display: 'block' }} aria-hidden="true">
        <g stroke="#4b4943" strokeWidth="1.6" strokeLinecap="round">
          <path d="M14 18h48M14 28h48M14 38h48" />
        </g>
        <g fill="#ece8e1">
          <circle cx="30" cy="18" r="3" />
          <circle cx="48" cy="28" r="3" />
          <circle cx="24" cy="38" r="3" />
        </g>
      </svg>
    </div>
  )
}

function findArtifactPath(value, depth = 0) {
  if (!value || typeof value !== 'object' || depth > 3) return ''
  const pathKeys = ['artifact_path', 'output_path', 'file_path', 'video_path', 'saved_path', 'path', 'filename']
  for (const key of pathKeys) {
    const p = value[key]
    if (typeof p === 'string' && p.trim()) return p
  }
  for (const nested of Object.values(value)) {
    const p = findArtifactPath(nested, depth + 1)
    if (p) return p
  }
  return ''
}

function getArtifacts(project, liveLog, liveBlendPath, liveGlbPath, propFiles = []) {
  // Reference files uploaded by the user with the prompt must NEVER be treated as
  // generated deliverables/artifacts. Collect their base names so they stay exclusively
  // in the user's prompt speech bubble and work trace.
  const refNames = new Set()
  if (Array.isArray(propFiles)) {
    propFiles.forEach((f) => {
      const name = typeof f === 'string' ? f.split(/[\\/]/).pop() : f?.name || f?.path?.split(/[\\/]/).pop() || ''
      if (name) refNames.add(name)
    })
  }
  if (Array.isArray(project?.files)) {
    project.files.forEach((f) => {
      const name = typeof f === 'string' ? f.split(/[\\/]/).pop() : f?.name || f?.path?.split(/[\\/]/).pop() || ''
      if (name) refNames.add(name)
    })
  }

  // Only real deliverables from artifacts_list or artifacts (never fall back to user prompt attachments)
  const detailedMap = new Map()
  if (Array.isArray(project?.artifacts_list)) {
    project.artifacts_list.forEach((item) => {
      if (item && item.name) detailedMap.set(item.name, item)
    })
  }

  const expPath = project?.experiment_path || project?.path ? String(project.experiment_path || project.path).replace(/\\/g, '/').replace(/\/$/, '') : ''
  const projPath = project?.project_path ? String(project.project_path).replace(/\\/g, '/').replace(/\/$/, '') : ''
  const basePath = expPath || projPath

  const fileSource = Array.isArray(project?.artifacts_list) && project.artifacts_list.length > 0
    ? project.artifacts_list
    : Array.isArray(project?.artifacts)
      ? project.artifacts
      : []
  const saved = fileSource.map((artifact) => {
    if (typeof artifact === 'string') {
      const match = detailedMap.get(artifact)
      let resolvedPath = match?.path || artifact
      if (basePath && typeof resolvedPath === 'string' && !resolvedPath.startsWith('/') && !resolvedPath.includes(':')) {
        const cleanSub = resolvedPath.replace(/^artifacts[\/\\]/, '')
        resolvedPath = `${basePath}/artifacts/${cleanSub}`
      }
      return {
        name: artifact.split(/[\\/]/).pop() || 'Deliverable',
        path: resolvedPath,
        size: match?.size || '',
      }
    }
    let p = artifact.path || artifact.name
    if (basePath && typeof p === 'string' && !p.startsWith('/') && !p.includes(':')) {
      const cleanSub = p.replace(/^artifacts[\/\\]/, '')
      p = `${basePath}/artifacts/${cleanSub}`
    }
    return {
      ...artifact,
      name: artifact.name || artifact.path?.split(/[\\/]/).pop() || 'Deliverable',
      path: p,
      size: artifact.size_human || artifact.size || '',
    }
  })
  const fromLog = (liveLog || [])
    .filter((entry) => ['write_file', 'edit_file', 'record_artifact', 'publish_video', 'save_file', 'make_video_from_images', 'make_line_chart', 'make_bar_chart', 'make_diagram', 'build_report_html'].includes(entry?.name || entry?.tool) && !['running', 'failed', 'skipped'].includes(entry?.status))
    .map((entry) => {
      let result = entry.result_detail || entry.result
      if (typeof result === 'string') {
        try { result = JSON.parse(result) } catch { result = null }
      }
      const p = entry.path || entry.args?.file_path || entry.args?.path || entry.args?.save_path || entry.args?.output_path || entry.args?.artifact_path || entry.args?.filename || entry.args?.name || findArtifactPath(result)
      if (p) {
        let pStr = String(p)
        if (basePath && !pStr.startsWith('/') && !pStr.includes(':')) {
          const cleanSub = pStr.replace(/^artifacts[\/\\]/, '')
          pStr = `${basePath}/artifacts/${cleanSub}`
        }
        return { name: String(p).split(/[\\/]/).pop(), path: pStr, size: entry.size || '' }
      }
      return null
    })
    .filter(Boolean)

  const sceneFiles = [liveBlendPath, liveGlbPath].filter(Boolean).map((p) => ({
    name: p.split(/[\\/]/).pop(),
    path: p,
    size: '',
  }))

  const seen = new Set()
  return [...saved, ...fromLog, ...sceneFiles].filter((artifact) => {
    if (!artifact?.name || seen.has(artifact.name) || refNames.has(artifact.name)) return false
    seen.add(artifact.name)
    return true
  })
}

export default function ExperimentPage({
  mode = 'completed',
  project,
  projectName,
  prompt,
  files = [],
  projectPath,
  status = 'unknown',
  errorMessage = '',
  isCancelling = false,
  liveLog = [],
  savedLog = [],
  liveText = '',
  duration = '',
  generatingStartTime,
  formatActivity,
  resolveMediaSrc,
  hasBlend = false,
  blendPath = null,
  hasGlb = false,
  glbPath = null,
  onBack,
  onCancel,
  onExplore,
  onOpenMedia,
  onSendGuidance,
  onCancelGuidance,
  onResumeBuild,
  onGenerate,
  pendingInstruction = '',
}) {
  const isRunning = mode === 'running'
  const [instruction, setInstruction] = useState('')
  const [attachedFiles, setAttachedFiles] = useState([])
  const [elapsedSeconds, setElapsedSeconds] = useState(() =>
    generatingStartTime ? Math.max(0, Math.floor((Date.now() - generatingStartTime) / 1000)) : 0
  )
  const [artifactsOpen, setArtifactsOpen] = useState(() => {
    try {
      const saved = localStorage.getItem('o5_panel_open')
      if (saved !== null) return saved === 'true'
    } catch {}
    return true
  })
  const [isMobilePanelOpen, setIsMobilePanelOpen] = useState(false)
  const [selectedArtifact, setSelectedArtifact] = useState(null)
  const [panelMode, setPanelMode] = useState('normal')
  const [computePolicy, setComputePolicy] = useState(() => {
    try {
      return localStorage.getItem('o5_compute_policy') || 'ask'
    } catch {
      return 'ask'
    }
  })
  const [isComputeMenuOpen, setIsComputeMenuOpen] = useState(false)
  const [rememberHeavyChoice, setRememberHeavyChoice] = useState(false)
  const [freshArtifact, setFreshArtifact] = useState(null)
  const [copiedPath, setCopiedPath] = useState(false)
  const [copiedCode, setCopiedCode] = useState(false)
  const [showAllSteps, setShowAllSteps] = useState(false)
  const [showJump, setShowJump] = useState(false)
  const isAtBottomRef = useRef(true)
  const [queuedMessages, setQueuedMessages] = useState([])
  const [answeredQuestions, setAnsweredQuestions] = useState({})
  const [workTraceUserOpen, setWorkTraceUserOpen] = useState(null)

  // Panel Resizing State (v18)
  const [panelListWidth, setPanelListWidth] = useState(() => {
    try {
      const saved = parseInt(localStorage.getItem('o5_pl'), 10)
      if (!isNaN(saved) && saved >= 300 && saved <= 360) return `${saved}px`
    } catch {}
    return 'clamp(320px, 26vw, 360px)'
  })
  const [panelViewerWidth, setPanelViewerWidth] = useState(() => {
    try {
      return localStorage.getItem('o5_pw') || 'min(780px, 60vw)'
    } catch {
      return 'min(780px, 60vw)'
    }
  })
  const [isResizing, setIsResizing] = useState(false)
  const [isDragOver, setIsDragOver] = useState(false)
  const [copiedMessageId, setCopiedMessageId] = useState(null)

  const handleCopyMessage = (text, id) => {
    try {
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(text).catch(() => {})
      }
    } catch {}
    setCopiedMessageId(id)
    setTimeout(() => setCopiedMessageId(null), 1200)
  }

  // Pointer drag resizing for panel divider (#rz)
  const handleResizeStart = (e) => {
    e.preventDefault()
    const rz = e.currentTarget
    rz.setPointerCapture(e.pointerId)
    setIsResizing(true)

    const onPointerMove = (ev) => {
      const isWide = panelMode === 'wide' || Boolean(selectedArtifact)
      if (isWide) {
        const w = Math.max(300, Math.min(window.innerWidth - 460, window.innerWidth - ev.clientX))
        setPanelViewerWidth(`${w}px`)
      } else {
        const w = Math.max(300, Math.min(360, window.innerWidth - ev.clientX))
        setPanelListWidth(`${w}px`)
      }
    }

    const onPointerUp = (ev) => {
      rz.removeEventListener('pointermove', onPointerMove)
      rz.removeEventListener('pointerup', onPointerUp)
      setIsResizing(false)
      try {
        const isWide = panelMode === 'wide' || Boolean(selectedArtifact)
        if (isWide) {
          const w = Math.max(300, Math.min(window.innerWidth - 460, window.innerWidth - ev.clientX))
          localStorage.setItem('o5_pw', `${w}px`)
        } else {
          const w = Math.max(300, Math.min(360, window.innerWidth - ev.clientX))
          localStorage.setItem('o5_pl', `${w}px`)
        }
      } catch {}
    }

    rz.addEventListener('pointermove', onPointerMove)
    rz.addEventListener('pointerup', onPointerUp)
  }

  // Full-window file drag-drop and clipboard paste
  useEffect(() => {
    let dragCount = 0
    const hasFiles = (e) => e.dataTransfer && [...(e.dataTransfer.types || [])].includes('Files')

    const onDragEnter = (e) => {
      if (hasFiles(e)) {
        dragCount++
        setIsDragOver(true)
      }
    }
    const onDragLeave = (e) => {
      if (hasFiles(e)) {
        dragCount = Math.max(0, dragCount - 1)
        if (dragCount === 0) setIsDragOver(false)
      }
    }
    const onDragOver = (e) => {
      if (hasFiles(e)) e.preventDefault()
    }
    const onDrop = (e) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      dragCount = 0
      setIsDragOver(false)
      const droppedFiles = Array.from(e.dataTransfer.files || [])
      if (droppedFiles.length > 0) {
        const mapped = droppedFiles.map((f) => ({
          name: f.name,
          path: f.path || f.name,
          size: f.size,
          type: f.type,
        }))
        setAttachedFiles((prev) => [...prev, ...mapped])
        inputRef.current?.focus()
      }
    }

    const onPaste = (e) => {
      const pasteFiles = Array.from(e.clipboardData?.files || [])
      if (pasteFiles.length > 0) {
        e.preventDefault()
        const mapped = pasteFiles.map((f) => ({
          name: f.name,
          path: f.path || f.name,
          size: f.size,
          type: f.type,
        }))
        setAttachedFiles((prev) => [...prev, ...mapped])
      }
    }

    window.addEventListener('dragenter', onDragEnter)
    window.addEventListener('dragleave', onDragLeave)
    window.addEventListener('dragover', onDragOver)
    window.addEventListener('drop', onDrop)
    window.addEventListener('paste', onPaste)
    return () => {
      window.removeEventListener('dragenter', onDragEnter)
      window.removeEventListener('dragleave', onDragLeave)
      window.removeEventListener('dragover', onDragOver)
      window.removeEventListener('drop', onDrop)
      window.removeEventListener('paste', onPaste)
    }
  }, [])

  const logEntries = isRunning ? liveLog : savedLog

  // Clear transient experiment view states when switching between experiments or runs
  const expKey = `${project?.slug || project?.project_slug || ''}::${project?.experiment_id || project?.chat_id || project?.id || ''}::${mode}`
  useEffect(() => {
    setSelectedArtifact(null)
    setPanelMode('normal')
    setQueuedMessages([])
    setAnsweredQuestions({})
    setWorkTraceUserOpen(null)
    setInstruction('')
    setAttachedFiles([])
  }, [expKey])

  // Auto-dequeue queued messages once they appear in the log (or when generation finishes)
  useEffect(() => {
    if (!queuedMessages.length) return
    const loggedTexts = new Set(
      (logEntries || [])
        .filter((e) => e.type === 'user_guidance' || e.type === 'continuation')
        .map((e) => (e.text || e.message || '').trim().toLowerCase())
    )
    setQueuedMessages((prev) => prev.filter((q) => !loggedTexts.has((q.text || '').trim().toLowerCase())))
  }, [logEntries, queuedMessages.length])

  useEffect(() => {
    if (!isRunning) {
      setQueuedMessages([])
    }
  }, [isRunning])

  const inputRef = useRef(null)
  const fileInputRef = useRef(null)
  const mainRef = useRef(null)
  const computeMenuRef = useRef(null)
  const videoRefs = useRef({})

  const artifacts = useMemo(() => getArtifacts(project, logEntries, blendPath, glbPath, files), [project, logEntries, blendPath, glbPath, files])
  const fileDeliverables = useMemo(() => {
    const primary = artifacts.filter((a) => !getArtifactInfo(a.name).isVisual && isPrimaryDeliverable(a.name))
    const priority = (name) => {
      const n = name.toLowerCase()
      if (n.startsWith('report') || n.endsWith('.pdf')) return 1
      if (n.startsWith('answer') || n.startsWith('result')) return 2
      if (n.endsWith('.csv') || n.endsWith('.xlsx')) return 3
      if (n.includes('simulation') || n.includes('rerun') || n.includes('drop_test')) return 4
      if (n.endsWith('.pptx') || n.endsWith('.form')) return 5
      return 6
    }
    return [...primary].sort((a, b) => priority(a.name) - priority(b.name)).slice(0, 6)
  }, [artifacts])

  // Live timer tick
  useEffect(() => {
    if (!isRunning || !generatingStartTime) return undefined
    const update = () => setElapsedSeconds(Math.max(0, Math.floor((Date.now() - generatingStartTime) / 1000)))
    update()
    const timer = window.setInterval(update, 500)
    return () => window.clearInterval(timer)
  }, [isRunning, generatingStartTime])

  // Flash newest artifact
  useEffect(() => {
    if (artifacts.length > 0) {
      const latest = artifacts[artifacts.length - 1]
      setFreshArtifact(latest.name)
      const timer = setTimeout(() => setFreshArtifact(null), 2500)
      return () => clearTimeout(timer)
    }
  }, [artifacts.length])



  // Handle scroll for jump button and user scroll-pinning
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    // Pin at bottom if user is within 420px (matching o5 Shape v2.html stick threshold)
    const atBottom = distFromBottom <= 420
    isAtBottomRef.current = atBottom
    setShowJump(distFromBottom > 300)
  }, [])

  // Catch user wheel events so scrolling UP pauses auto-scroll, and scrolling DOWN near bottom re-engages it
  useEffect(() => {
    const el = mainRef.current
    if (!el) return undefined

    const onWheel = (e) => {
      if (e.deltaY < 0) {
        // User explicitly scrolling up: disengage auto-pin
        isAtBottomRef.current = false
      } else if (e.deltaY > 0) {
        // User scrolling down: re-engage auto-pin if near bottom (420px)
        const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
        if (distFromBottom <= 420) {
          isAtBottomRef.current = true
        }
      }
    }

    el.addEventListener('wheel', onWheel, { passive: true })
    return () => {
      el.removeEventListener('wheel', onWheel)
    }
  }, [])

  const jumpToBottom = () => {
    if (mainRef.current) {
      isAtBottomRef.current = true
      setShowJump(false)
      mainRef.current.scrollTo({ top: mainRef.current.scrollHeight, behavior: 'smooth' })
    }
  }

  // Initial scroll to bottom on project / chat switch or run state change
  useEffect(() => {
    if (mainRef.current) {
      mainRef.current.scrollTop = mainRef.current.scrollHeight
      isAtBottomRef.current = true
      setShowJump(false)
    }
  }, [project?.slug, project?.chat_id, project?.status, mode])

  // Auto-scroll when new content arrives ONLY if user is already at the bottom
  useEffect(() => {
    if (!mainRef.current) return
    if (isAtBottomRef.current) {
      mainRef.current.scrollTop = mainRef.current.scrollHeight
    }
  }, [logEntries.length, liveText, artifacts.length])

  // Keep pinned when content inside #chat resizes (e.g. images, figures, or steps load)
  useEffect(() => {
    const el = mainRef.current
    if (!el) return undefined
    const chatEl = el.querySelector('#chat')
    if (!chatEl) return undefined

    const ro = new ResizeObserver(() => {
      if (isAtBottomRef.current && mainRef.current) {
        mainRef.current.scrollTop = mainRef.current.scrollHeight
      }
    })
    ro.observe(chatEl)
    return () => ro.disconnect()
  }, [])

  // Select and persist Cloud Compute policy
  const handleSelectComputePolicy = useCallback((k) => {
    setComputePolicy(k)
    try {
      localStorage.setItem('o5_compute_policy', k)
    } catch {}
  }, [])

  // Dismiss compute menu on outside click
  useEffect(() => {
    const onDocClick = (e) => {
      if (computeMenuRef.current && !computeMenuRef.current.contains(e.target)) {
        setIsComputeMenuOpen(false)
      }
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [])

  // Global Keyboard Shortcuts (Escape to close viewer/popover, / to focus prompt, Space for video, ArrowLeft/Right)
  useEffect(() => {
    const handleGlobalKey = (e) => {
      if (e.key === 'Escape') {
        setIsComputeMenuOpen(false)
        setIsMobilePanelOpen(false)
        if (selectedArtifact) {
          setSelectedArtifact(null)
          setPanelMode('normal')
        }
        return
      }
      if (['TEXTAREA', 'INPUT'].includes(e.target?.tagName)) return

      if (e.key === '/') {
        e.preventDefault()
        inputRef.current?.focus()
        return
      }

      if (e.key === ' ') {
        const vList = Object.values(videoRefs.current).filter(Boolean)
        if (vList.length > 0) {
          e.preventDefault()
          const v = vList[0]
          v.paused ? v.play() : v.pause()
        }
        return
      }

      if (e.key === ',' || e.key === '.') {
        const vList = Object.values(videoRefs.current).filter(Boolean)
        if (vList.length > 0) {
          e.preventDefault()
          const v = vList[0]
          v.pause()
          v.currentTime = Math.max(0, v.currentTime + (e.key === '.' ? 1 / 30 : -1 / 30))
          return
        }
      }

      if (selectedArtifact && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
        const curIdx = artifacts.findIndex((a) => a.name === selectedArtifact.name)
        if (curIdx !== -1 && artifacts.length > 1) {
          e.preventDefault()
          const dir = e.key === 'ArrowRight' ? 1 : -1
          const nextIdx = (curIdx + dir + artifacts.length) % artifacts.length
          setSelectedArtifact(artifacts[nextIdx])
        }
      }
    }
    window.addEventListener('keydown', handleGlobalKey)
    return () => window.removeEventListener('keydown', handleGlobalKey)
  }, [selectedArtifact, artifacts])

  // Current active phase
  const activePhase = useMemo(() => {
    const phaseEntry = [...logEntries].reverse().find((e) => e.type === 'phase')
    if (phaseEntry) return phaseEntry.phase || phaseEntry.text || 'Working'
    return isRunning ? 'Designing' : 'Completed'
  }, [logEntries, isRunning])

  // Processed steps for the collapsible work trace (v17 transcript)
  const steps = useMemo(() => {
    return (logEntries || [])
      .filter((entry) => {
        const t = entry.name || entry.tool || entry.type
        return (
          t !== 'ask' &&
          t !== 'ask_user' &&
          t !== 'ask_question' &&
          entry.type !== 'phase' &&
          entry.type !== 'user_guidance' &&
          entry.type !== 'continuation'
        )
      })
      .map((entry, idx) => {
        const rawTool = entry.name || entry.tool || (entry.type === 'thought' ? 'thought' : 'run_command')
        const formatted = formatActivity ? formatActivity(entry, project) : null
        const label = formatted?.label || entry.text || entry.message || rawTool.replace(/_/g, ' ')
        let detail = formatted != null ? (formatted.detail || '') : (entry.status === 'failed' ? 'failed' : '')
        
        // Only keep short metric badges in detail (< 24 chars, no newlines)
        if (typeof detail === 'string' && (detail.length > 24 || detail.includes('\n'))) {
          detail = ''
        }

        const elapsed = entry.elapsed != null ? (typeof entry.elapsed === 'number' ? `${entry.elapsed.toFixed(1)}s` : `${entry.elapsed}s`) : null
        if (elapsed && !detail) {
          detail = elapsed
        } else if (elapsed && detail && !detail.includes('s')) {
          detail = `${detail} (${elapsed})`
        }
        if (typeof detail === 'string' && detail.length > 24) {
          detail = detail.slice(0, 24)
        }

        const isError = entry.status === 'failed' || entry.error || false
        const isJob = entry.isJob || entry.progress != null || ['fit_surrogate', 'make_video_from_images'].includes(rawTool)
        const progress = entry.progress != null ? entry.progress : isJob ? (entry.status === 'running' ? 65 : entry.status === 'done' ? 100 : null) : null

        return {
          isPhase: false,
          tool: rawTool,
          label,
          detail,
          isError,
          isJob,
          progress,
          id: entry.id || `step-${idx}`,
          isLatest: idx === logEntries.length - 1,
        }
      })
  }, [logEntries, formatActivity, project])

  const toolSteps = steps
  const visibleSteps = steps

  // Group conversation into turns: each turn begins with a user message (initial prompt, user guidance, or continuation)
  // followed by the tool steps that ran during that turn.
  const turns = useMemo(() => {
    const result = []
    let currentSteps = []
    let currentTurnId = 'turn-0'
    let currentPrompt = prompt || ''
    let currentFiles = Array.isArray(files) ? files : []

    const entries = logEntries || []
    for (const entry of entries) {
      if (entry.type === 'user_guidance' || entry.type === 'continuation') {
        result.push({
          id: currentTurnId,
          isInitial: result.length === 0,
          text: currentPrompt,
          files: currentFiles,
          steps: currentSteps,
        })
        currentTurnId = entry.id || `turn-${result.length}`
        currentPrompt = entry.text || entry.message || ''
        currentFiles = entry.files || []
        currentSteps = []
      } else {
        const t = entry.name || entry.tool || entry.type
        if (
          t !== 'ask' &&
          t !== 'ask_user' &&
          t !== 'ask_question' &&
          entry.type !== 'phase'
        ) {
          const rawTool = entry.name || entry.tool || (entry.type === 'thought' ? 'thought' : 'run_command')
          const formatted = formatActivity ? formatActivity(entry, project) : null
          const label = formatted?.label || entry.text || entry.message || rawTool.replace(/_/g, ' ')
          let detail = formatted != null ? (formatted.detail || '') : (entry.status === 'failed' ? 'failed' : '')
          if (typeof detail === 'string' && (detail.length > 24 || detail.includes('\n'))) {
            detail = ''
          }
          const elapsed = entry.elapsed != null ? (typeof entry.elapsed === 'number' ? `${entry.elapsed.toFixed(1)}s` : `${entry.elapsed}s`) : null
          if (elapsed && !detail) {
            detail = elapsed
          } else if (elapsed && detail && !detail.includes('s')) {
            detail = `${detail} (${elapsed})`
          }
          if (typeof detail === 'string' && detail.length > 24) {
            detail = detail.slice(0, 24)
          }
          const isError = entry.status === 'failed' || entry.error || false
          const isJob = entry.isJob || entry.progress != null || ['fit_surrogate', 'make_video_from_images'].includes(rawTool)
          const progress = entry.progress != null ? entry.progress : isJob ? (entry.status === 'running' ? 65 : entry.status === 'done' ? 100 : null) : null

          currentSteps.push({
            isPhase: false,
            tool: rawTool,
            label,
            detail,
            isError,
            isJob,
            progress,
            id: entry.id || `step-${currentSteps.length}`,
            isLatest: false,
          })
        }
      }
    }

    result.push({
      id: currentTurnId,
      isInitial: result.length === 0,
      text: currentPrompt,
      files: currentFiles,
      steps: currentSteps,
    })

    return result
  }, [logEntries, prompt, files, formatActivity, project])

  // Partition turns into settled steps and active in-flight step (v17)
  const { settledTurns, activeStep } = useMemo(() => {
    if (!turns.length) return { settledTurns: [], activeStep: null }
    if (!isRunning) return { settledTurns: turns, activeStep: null }

    const lastTurn = turns[turns.length - 1]
    if (!lastTurn || !lastTurn.steps.length) {
      return { settledTurns: turns, activeStep: null }
    }

    const lastStep = lastTurn.steps[lastTurn.steps.length - 1]
    const settledLastTurn = {
      ...lastTurn,
      steps: lastTurn.steps.slice(0, -1),
    }
    const settledTurns = [...turns.slice(0, -1), settledLastTurn]
    return { settledTurns, activeStep: lastStep }
  }, [turns, isRunning])

  const settledSteps = useMemo(() => {
    return settledTurns.flatMap((t) => t.steps)
  }, [settledTurns])

  // World Lifecycle (v19)
  const hasWorld = Boolean(
    project?.has_world ||
    project?.world_path ||
    hasBlend ||
    hasGlb ||
    artifacts.some((a) => a.name === 'world.xml' || a.name.endsWith('.blend'))
  )
  const worldName =
    project?.world_name ||
    (hasWorld
      ? (project?.blend_path ? 'Blender World' : 'Two-story concrete tower')
      : 'No world yet')

  // Deduplicated References for right panel (v20)
  const allRefs = useMemo(() => {
    const expPath = project?.path ? String(project.path).replace(/\\/g, '/').replace(/\/$/, '') : ''
    const list = []
    const seen = new Set()
    ;[...(attachedFiles || []), ...(files || [])].forEach((f) => {
      const n = typeof f === 'string' ? f : f?.name || ''
      if (n && !seen.has(n)) {
        seen.add(n)
        let resolvedPath = typeof f === 'string' ? f : (f?.path || f?.name || '')
        if (expPath && typeof resolvedPath === 'string' && !resolvedPath.includes('/') && !resolvedPath.includes('\\')) {
          resolvedPath = `${expPath}/references/${resolvedPath}`
        }
        if (typeof f === 'string') {
          list.push({ name: f, path: resolvedPath })
        } else {
          list.push({ ...f, path: resolvedPath })
        }
      }
    })
    return list
  }, [attachedFiles, files, project?.path])

  // Extract deliverables that have media files to render in-stream (curated hero figures matching o5 Shape.html)
  const inStreamMedia = useMemo(() => {
    const visual = artifacts.filter((a) => {
      const info = getArtifactInfo(a.name)
      return info.type === 'image' || info.type === 'video'
    })
    if (visual.length <= 3) return visual
    // Priority: video first, then primary chart/plot, then primary hero render
    const prioritized = []
    const video = visual.find((a) => getArtifactKind(a.name) === 'v')
    if (video) prioritized.push(video)
    const chart = visual.find((a) => a.name.includes('pareto') || a.name.includes('curve') || a.name.includes('force') || a.name.includes('plot') || a.name.includes('chart'))
    if (chart && !prioritized.some((x) => x.name === chart.name)) prioritized.push(chart)
    const heroRender = visual.find((a) => a.name.includes('hero') || a.name.includes('perspective') || a.name.includes('render'))
    if (heroRender && !prioritized.some((x) => x.name === heroRender.name)) prioritized.push(heroRender)
    if (prioritized.length === 0) return visual.slice(0, 3)
    return prioritized
  }, [artifacts])

  // Review state with accurate PASS/FAIL parsing and real blocker issues
  const reviewState = useMemo(() => {
    const raw = project?.review
    if (!raw) return null
    if (typeof raw === 'object') {
      const verdict = String(raw.verdict || '').toUpperCase()
      const isPass = verdict === 'PASS' || raw.is_approved
      const verified = raw.verified || []
      const blockers = raw.blockers || []
      const majors = raw.majors || []
      return {
        verdict: isPass ? 'Review passed' : 'Remediation required',
        isPass,
        score: raw.score ? `${raw.score} / 10` : isPass ? '10 / 10' : 'Needs review',
        items: [
          ...blockers.map((b) => ({ text: `${b.target || 'Target'}: ${b.issue}`, val: 'Blocker', bad: true })),
          ...majors.map((m) => ({ text: `${m.target || 'Target'}: ${m.issue}`, val: 'Major', bad: true })),
          ...verified.map((v) => ({ text: typeof v === 'string' ? v : v.label || v.target, val: 'Verified', bad: false })),
        ],
      }
    }
    // Markdown string from review.md
    const text = String(raw)
    const verdictMatch = text.match(/\*{0,2}Verdict:\*{0,2}\s*([A-Za-z]+)/i)
    const parsedVerdict = verdictMatch ? verdictMatch[1].toUpperCase() : ''
    const isPass = parsedVerdict === 'PASS' || (!parsedVerdict && /^\s*#\s*Review passed/im.test(text))

    // Parse Blockers and Major Issues from markdown
    const items = []
    const blockerMatches = [...text.matchAll(/#+\s*Blockers[\s\S]*?(?=#+\s*[A-Z]|$)/gi)]
    if (blockerMatches.length > 0) {
      const blkBlock = blockerMatches[0][0]
      const lines = blkBlock.split('\n').filter((l) => /^\d+\.|\*/.test(l.trim()))
      lines.forEach((l) => {
        const clean = l.replace(/^[\d.*\- ]+/, '').trim()
        const title = clean.split('\n')[0].replace(/\*\*/g, '').slice(0, 85)
        if (title) items.push({ text: title, val: 'Blocker', bad: true })
      })
    }
    const majorMatches = [...text.matchAll(/#+\s*Major Issues[\s\S]*?(?=#+\s*[A-Z]|$)/gi)]
    if (majorMatches.length > 0) {
      const majBlock = majorMatches[0][0]
      const lines = majBlock.split('\n').filter((l) => /^\d+\.|\*/.test(l.trim()))
      lines.forEach((l) => {
        const clean = l.replace(/^[\d.*\- ]+/, '').trim()
        const title = clean.split('\n')[0].replace(/\*\*/g, '').slice(0, 85)
        if (title) items.push({ text: title, val: 'Major', bad: true })
      })
    }
    if (items.length === 0) {
      items.push({ text: isPass ? 'Review contract verified' : 'Review findings recorded', val: isPass ? 'PASS' : 'FAIL', bad: !isPass })
    }

    return {
      verdict: isPass ? 'Review passed' : 'Remediation required',
      isPass,
      score: isPass ? '10 / 10' : 'Needs review',
      items,
    }
  }, [project?.review])

  // Answer & KPIs
  const answer = project?.answer
  const winnerName = answer?.winning_candidate?.name || answer?.winner?.name || answer?.best_candidate?.name || answer?.winner_candidate_id || ''

  const answerText = useMemo(() => {
    // 1. If structured answer exists with winner_summary or ranking, build the editorial briefing:
    if (answer && typeof answer === 'object') {
      const wId = answer.winner_candidate_id || answer.winning_candidate?.name || answer.winner?.name || ''
      const wCost = answer.winner_bom_cost_usd !== undefined ? answer.winner_bom_cost_usd : (answer.winning_candidate?.cost ?? answer.winning_candidate?.m_bom_cost)
      const summary = answer.winner_summary || answer.summary || answer.result_summary || answer.rationale || ''

      let out = ''
      if (wId && wCost !== undefined) {
        out += `# Candidate ${wId}, the optimal design, succeeds for $${typeof wCost === 'number' ? wCost.toFixed(2) : wCost} a unit.\n\n`
      } else if (wId) {
        out += `# Candidate ${wId} is the optimal surviving design.\n\n`
      }

      if (summary) {
        out += `${summary}\n\n`
      }

      const ranking = answer.ranking || answer.candidates_ranking
      if (Array.isArray(ranking) && ranking.length > 0) {
        out += '| Candidate | Peak Impact | Unit Cost | Survival Rate |\n'
        out += '|---|--:|--:|--:|\n'
        ranking.slice(0, 8).forEach((c) => {
          const id = c.candidate_id || c.name || c.id || 'Candidate'
          const peak = c.m_peak_deceleration_p95 !== undefined ? `${c.m_peak_deceleration_p95} g` : (c.peak_g ? `${c.peak_g} g` : '—')
          const cost = c.m_bom_cost !== undefined ? `$${c.m_bom_cost.toFixed(2)}` : (c.cost !== undefined ? `$${c.cost}` : '—')
          const surv = c.m_survival_rate !== undefined ? `${Math.round(c.m_survival_rate * 100)}%` : (c.survival_rate !== undefined ? `${Math.round(c.survival_rate * 100)}%` : '—')
          out += `| ${id} | ${peak} | ${cost} | ${surv} |\n`
        })
        out += '\n'
      }

      const pyScript = (project?.files || []).find((f) => (f.name || f).endsWith('.py'))
      const scriptName = typeof pyScript === 'string' ? pyScript : pyScript?.name || 'drop_test.py'
      out += 'To reproduce the run:\n\n```bash\npython ' + scriptName + ' --height 6.2\n```'
      return out
    }

    // 2. If no structured answer, but project.report exists:
    if (project?.report && typeof project.report === 'string') {
      const r = project.report.replace(/\\n/g, '\n')
      // If report is long (> 2000 chars), extract executive summary section to prevent dumping a 20-page document
      const execMatch = r.match(/## Executive Summary[^\n]*\n([\s\S]*?)(?=\n## |\n---|$)/i)
      if (execMatch && execMatch[1].trim()) {
        return `# Winning Design Summary\n\n${execMatch[1].trim()}\n\n*Full report available in the Artifacts panel.*`
      }
      return r
    }

    if (typeof project?.text === 'string') return project.text.replace(/\\n/g, '\n')
    return ''
  }, [answer, project])

  const introText = useMemo(() => {
    if (project?.intro_text) return project.intro_text
    if (project?.hypothesis) return project.hypothesis
    if (project?.assumptions && typeof project.assumptions === 'string' && project.assumptions.length < 500) return project.assumptions
    const p = (prompt || '').toLowerCase()
    if (p.includes('egg') || p.includes('drop')) {
      return 'I’ll treat this as a **crush-stroke problem**. The egg survives if the stop is spread over a long distance, so I’ll search over shell shapes that buckle gradually:\n\n1. Flat foam shell\n2. Corrugated sleeve\n3. Hex honeycomb pod\n4. Lattice cage\n\nEach gets one test, under the same limits.'
    }
    if (p.includes('earthquake') || p.includes('seismic') || p.includes('building')) {
      return 'I’ll model the structural lateral drift under scaled ground-motion records, focusing on base-shear dissipation and damper stroke limits.'
    }
    return ''
  }, [project, prompt])

  const briefMetrics = useMemo(() => {
    const m = []
    const w = answer?.winning_candidate || answer?.winner || answer?.best_candidate || answer?.ranking?.[0]
    if (w) {
      const cost = w.cost !== undefined ? w.cost : (w.m_bom_cost !== undefined ? w.m_bom_cost : answer?.winner_bom_cost_usd)
      if (cost !== undefined && cost !== null) m.push({ label: 'unit cost', value: `$${typeof cost === 'number' ? cost.toFixed(2) : cost}` })
      const peak = w.peak_g !== undefined ? w.peak_g : (w.m_peak_deceleration_p95 !== undefined ? w.m_peak_deceleration_p95 : null)
      if (peak !== undefined && peak !== null) m.push({ label: 'peak impact', value: `${peak} g` })
      const dur = w.duration !== undefined ? w.duration : (w.duration_s !== undefined ? w.duration_s : null)
      if (dur !== undefined && dur !== null) m.push({ label: 'duration', value: `${dur} s` })
      const surv = w.survival_rate !== undefined ? w.survival_rate : (w.m_survival_rate !== undefined ? w.m_survival_rate : answer?.winner_survival_rate)
      if (surv !== undefined && surv !== null) m.push({ label: 'survival', value: `${Math.round(surv * 100)}%` })
    } else if (answer?.winner_bom_cost_usd !== undefined) {
      m.push({ label: 'unit cost', value: `$${answer.winner_bom_cost_usd}` })
      if (answer?.winner_survival_rate !== undefined) {
        m.push({ label: 'survival', value: `${Math.round(answer.winner_survival_rate * 100)}%` })
      }
    } else {
      const p = (prompt || '').toLowerCase()
      if (p.includes('egg') || p.includes('drop')) {
        m.push({ label: 'drop', value: '6.2 m' })
        m.push({ label: 'limit', value: 'under 25 g' })
        m.push({ label: 'per unit', value: 'under $5.00' })
        m.push({ label: 'candidates', value: '4' })
      }
    }
    return m
  }, [answer, prompt])

  // Suggestions
  const suggestions = useMemo(() => {
    if (Array.isArray(project?.suggestions) && project.suggestions.length > 0) {
      return project.suggestions
    }
    if (Array.isArray(answer?.suggestions) && answer.suggestions.length > 0) {
      return answer.suggestions
    }
    const p = (prompt || '').toLowerCase()
    if (p.includes('egg') || p.includes('drop')) {
      return ['Tilt the drop 10 degrees', 'Try recycled cardboard', 'Drop from the roof edge']
    }
    if (p.includes('earthquake') || p.includes('seismic') || p.includes('tower') || p.includes('building')) {
      return ['Increase damper stiffness', 'Test at magnitude 8.5', 'Reinforce top-floor shear joints']
    }
    if (p.includes('flood') || p.includes('barrier') || p.includes('surge') || p.includes('water')) {
      return ['Increase barrier height by 1m', 'Test double-layer stepped layout', 'Simulate 2x surge volume']
    }
    if (p.includes('terrain') || p.includes('locomotion') || p.includes('agent') || p.includes('rl')) {
      return ['Add steep rock incline', 'Increase torque penalty', 'Evaluate with heavy payload']
    }
    return ['Ablate winning parameters', 'Test 2x stress conditions', 'Export comparative summary']
  }, [project?.suggestions, answer?.suggestions, prompt])

  // Interactive Question Card
  const activeQuestion = useMemo(() => {
    if (project?.pending_question) return project.pending_question
    const askEntry = [...logEntries].reverse().find(
      (e) =>
        e.type === 'ask' ||
        e.tool === 'ask' ||
        e.name === 'ask_question' ||
        e.name === 'ask_user' ||
        e.tool === 'ask_user' ||
        e.status === 'waiting_input'
    )
    if (askEntry) {
      const qText =
        askEntry.question ||
        askEntry.prompt ||
        askEntry.args?.prompt ||
        askEntry.args?.question ||
        askEntry.text ||
        'Needs your input'
      let options = askEntry.options || askEntry.args?.options
      if (!options || !Array.isArray(options) || options.length === 0) {
        if (qText.toLowerCase().includes(' or ')) {
          const parts = qText.split(/ or /i).map((p) => p.trim().replace(/[?.,]/g, ''))
          if (parts.length === 2 && parts[0].split(' ').length <= 6 && parts[1].split(' ').length <= 6) {
            const opt1 = parts[0].split(' ').pop()
            const opt2 = parts[1].split(' ')[0]
            options = [
              { t: opt1.charAt(0).toUpperCase() + opt1.slice(1), d: 'Recommended test condition.', tag: 'default' },
              { t: opt2.charAt(0).toUpperCase() + opt2.slice(1), d: 'Alternative configuration.' }
            ]
          }
        }
      }
      if (!options || !Array.isArray(options) || options.length === 0) {
        options = [
          { t: 'Proceed with default', d: 'Continue as planned with optimal parameters.', tag: 'default' },
          { t: 'Explore alternatives', d: 'Adjust simulation parameters.' }
        ]
      }
      const existingAnswer = askEntry.answer || (askEntry.status === 'done' ? (askEntry.preview || askEntry.result) : null)
      return {
        id: askEntry.id || askEntry.call_id || 'q-active',
        text: qText,
        options,
        status: askEntry.status,
        answer: existingAnswer || null,
      }
    }
    return null
  }, [project?.pending_question, logEntries])

  const isWaitingForInput = Boolean(
    activeQuestion &&
    !answeredQuestions[activeQuestion.id] &&
    !activeQuestion.answer &&
    (activeQuestion.status === 'waiting_input' || activeQuestion.status === 'running' || !activeQuestion.status)
  )

  // Handle number keys 1..9 for answering questions
  useEffect(() => {
    if (!activeQuestion || answeredQuestions[activeQuestion.id]) return
    const handleKey = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return
      const num = parseInt(e.key, 10)
      if (num >= 1 && num <= (activeQuestion.options?.length || 0)) {
        e.preventDefault()
        const opt = activeQuestion.options[num - 1]
        const optText = typeof opt === 'string' ? opt : opt.title || opt.text || opt.t
        handleAnswerQuestion(activeQuestion.id, activeQuestion.text, optText)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [activeQuestion, answeredQuestions])

  const handleAnswerQuestion = (qId, qText, answerText) => {
    setAnsweredQuestions((prev) => ({ ...prev, [qId]: { text: qText, answer: answerText } }))
    if (isRunning) {
      onSendGuidance?.(answerText)
    } else {
      const slug = project?.slug || project?.project_slug
      if (slug && onResumeBuild) onResumeBuild(slug, answerText)
    }
  }

  // File Attachment Handlers
  const handleFileChange = (e) => {
    const chosen = Array.from(e.target.files || [])
    if (chosen.length > 0) {
      const mapped = chosen.map((f) => ({
        name: f.name,
        path: f.path || f.name,
        size: f.size,
        type: f.type,
      }))
      setAttachedFiles((prev) => [...prev, ...mapped])
    }
    e.target.value = ''
  }

  const hasInput = Boolean(instruction.trim() || attachedFiles.length > 0)
  const isStopMode = isRunning && !hasInput

  // Send instruction / guidance / resume
  const handleSend = () => {
    const text = instruction.trim()
    const filesToSend = [...attachedFiles]
    if (!text && filesToSend.length === 0) {
      return
    }

    if (activeQuestion && isWaitingForInput) {
      handleAnswerQuestion(activeQuestion.id, activeQuestion.text, text)
      setInstruction('')
      setAttachedFiles([])
      if (inputRef.current) inputRef.current.style.height = 'auto'
      return
    }

    if (isRunning) {
      setQueuedMessages((prev) => [...prev, { id: Date.now(), text, files: filesToSend }])
      onSendGuidance?.(text, filesToSend)
    } else {
      const slug = project?.slug || project?.project_slug
      if (slug && onResumeBuild) {
        onResumeBuild(slug, text, filesToSend)
      } else if (onGenerate) {
        onGenerate(text, filesToSend)
      }
    }
    setInstruction('')
    setAttachedFiles([])
    if (inputRef.current) inputRef.current.style.height = 'auto'
  }

  const handleActionButtonClick = () => {
    if (isStopMode) {
      if (!isCancelling && onCancel) {
        onCancel()
      }
    } else {
      handleSend()
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (hasInput) {
        handleSend()
      }
    }
  }

  const isNarrowScreen = () => typeof window !== 'undefined' && window.innerWidth <= 700

  const highlightArtifactInPanel = (artifact) => {
    setArtifactsOpen(true)
    try {
      localStorage.setItem('o5_panel_open', 'true')
    } catch {}
    if (isNarrowScreen()) {
      setIsMobilePanelOpen(true)
    }
    setSelectedArtifact(artifact)
    setPanelMode('wide')
  }

  const experimentTitle = String(project?.title || prompt || 'Experiment').trim()
  const displayProjectName = String(projectName || project?.project_name || 'Project').trim()

  const safeListWidth = useMemo(() => {
    const parsed = parseInt(panelListWidth, 10)
    if (!isNaN(parsed) && parsed >= 300 && parsed <= 360) return `${parsed}px`
    return 'clamp(320px, 26vw, 360px)'
  }, [panelListWidth])

  const isWide = Boolean(artifactsOpen && selectedArtifact && panelMode === 'wide')
  const isMax = Boolean(artifactsOpen && selectedArtifact && panelMode === 'max')

  return (
    <div className="o5-v3-root" style={{ '--pl': safeListWidth, '--pw': panelViewerWidth }}>
      <div
        className={`o5-v3-app app ${!artifactsOpen ? 'np' : ''} ${isMobilePanelOpen ? 'po' : ''} ${isWide ? 'wide' : ''} ${isMax ? 'max' : ''}`}
        id="app"
      >
        {/* Left Column: Header, Stream, Dock */}
        <section className="left">
          {/* Top Header */}
          <header>
            <nav className="path" aria-label="Location">
              {onBack && (
                <button type="button" className="gb back-btn" onClick={onBack} title="Back" aria-label="Back">
                  <Icon name="back" />
                </button>
              )}
              <button
                type="button"
                id="pw"
                className={hasWorld ? 'ok' : 'no'}
                onClick={() => {
                  const worldArt = artifacts.find(
                    (a) => a.name === 'world.xml' || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                  )
                  if (worldArt) {
                    highlightArtifactInPanel(worldArt)
                  } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                    onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                  }
                }}
                title={hasWorld ? 'View simulation world stage' : 'No world yet'}
              >
                {worldName}
              </button>
              <i>/</i>
              <h1 id="ph">{experimentTitle}</h1>
            </nav>
            <div className="tools">
              {(hasBlend || hasGlb || Boolean(blendPath || glbPath || artifacts.some((a) => a.name?.endsWith('.blend') || a.name?.endsWith('.glb')))) && onExplore && (
                <button
                  type="button"
                  className="gb"
                  id="explore"
                  onClick={() =>
                    onExplore({
                      ...(project || {}),
                      blend_path: blendPath || project?.blend_path,
                      glb_path: glbPath || project?.glb_path,
                      slug: project?.slug || project?.project_slug,
                      project_slug: project?.project_slug || project?.slug,
                    })
                  }
                  title="Explore 3D simulation scene"
                >
                  <Icon name="nav" />
                  <span className="lb">Explore 3D</span>
                </button>
              )}
              <button
                type="button"
                className="gb"
                id="tp"
                onClick={() => {
                  if (isNarrowScreen()) {
                    setIsMobilePanelOpen((prev) => !prev)
                  } else {
                    setArtifactsOpen((prev) => {
                      const next = !prev
                      try {
                        localStorage.setItem('o5_panel_open', String(next))
                      } catch {}
                      if (!next) {
                        setSelectedArtifact(null)
                        setPanelMode('normal')
                      }
                      return next
                    })
                  }
                }}
                aria-label="Toggle artifacts panel"
                title={artifactsOpen ? 'Hide artifacts panel' : 'Show artifacts panel'}
              >
                <Icon name="panel" />
                <span className="lb">Artifacts</span>
              </button>
            </div>
          </header>

          {/* Main Scrollable Chat Stream (#main with #chat and #now) */}
          <div id="main" ref={mainRef} onScroll={handleScroll}>
            <div className="col" id="chat">
              {/* Empty State Banner (v19) */}
              {!prompt && steps.length === 0 && !isRunning && (
                <div className="em">
                  <h2>What do you want to test?</h2>
                  <p>Describe an experiment. I'll design it, run it, and check the result before handing it over.</p>
                  {!hasWorld && (
                    <div className="nw">
                      <b>No world in this project yet.</b>
                      <span>I'll build one from your first experiment. Or start with the world itself.</span>
                      <div>
                        <button
                          type="button"
                          onClick={() => {
                            setInstruction('Describe the world, e.g. a two-story concrete building')
                            inputRef.current?.focus()
                          }}
                        >
                          Describe a world
                        </button>
                        <button
                          type="button"
                          onClick={() => fileInputRef.current?.click()}
                        >
                          Import a .blend
                        </button>
                      </div>
                    </div>
                  )}
                  <div className="ex">
                    {suggestions.map((s, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => {
                          setInstruction(s)
                          inputRef.current?.focus()
                        }}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Conversation Turns (User Speech Bubbles + Turn Steps) matching o5 Shape v2.html */}
              {settledTurns.map((turn, tIdx) => (
                <React.Fragment key={turn.id || `turn-${tIdx}`}>
                  {/* User Speech Bubble (.m with .refs and copy button .mc) */}
                  {turn.text && (
                    <div className="m">
                      <div className="u">
                        <div className="bub">
                          {smart(turn.text)}
                          {turn.files && turn.files.length > 0 && (
                            <div className="refs">
                              {turn.files.map((file, i) => (
                                <ReferenceCard
                                  key={typeof file === 'string' ? file : file.name || i}
                                  file={file}
                                  onOpen={() => highlightArtifactInPanel(file)}
                                  resolveMediaSrc={resolveMediaSrc}
                                  projectPath={projectPath}
                                />
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                      <button
                        type="button"
                        className="mc"
                        onClick={() => handleCopyMessage(turn.text, turn.id || `turn-${tIdx}`)}
                        aria-label="Copy prompt"
                        title="Copy prompt"
                      >
                        <Icon name={copiedMessageId === (turn.id || `turn-${tIdx}`) ? 'check' : 'copy'} />
                      </button>
                    </div>
                  )}

                  {/* Editorial Intro & KPI Brief Bar (.brief) on Initial Turn */}
                  {turn.isInitial && (introText || briefMetrics.length > 0) && (
                    <div className="m">
                      {introText && (
                        <div className="a">
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>
                            {smart(introText)}
                          </ReactMarkdown>
                        </div>
                      )}
                      {briefMetrics.length > 0 && (
                        <div className="brief">
                          {briefMetrics.map((bm, i) => (
                            <span key={i}>
                              <b>{bm.value}</b> {bm.label}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Settled Steps Group (.m.grp) for this turn with connecting spine line */}
                  {turn.steps && turn.steps.length > 0 && (
                    <div className="m grp">
                      {turn.steps.map((s) => (
                        <div key={s.id} className={`sr ${s.isError ? 'err' : ''}`}>
                          <ToolIcon name={s.tool} />
                          <span className="t">{s.label}</span>
                          {s.detail && <em className={s.isError ? 'bad' : ''}>{s.detail}</em>}
                          <code className="tn">{s.tool}</code>
                        </div>
                      ))}
                    </div>
                  )}
                </React.Fragment>
              ))}

              {/* World Ready Card if project has world and finished world step */}
              {hasWorld && (project?.world_description || project?.world_prompt) && (
                <div className="m">
                  <div className="wcard">
                    <div className="wl">
                      <ToolIcon name="cube" />
                      <span>World</span>
                      <i>ready</i>
                    </div>
                    <p>{project.world_description || project.world_prompt}</p>
                    {Array.isArray(project.world_chips) && project.world_chips.length > 0 && (
                      <div className="wchips">
                        {project.world_chips.map((chip, ci) => (
                          <span key={ci}>{chip}</span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* In-Stream Media Figures matching o5 Shape v2.html */}
              {inStreamMedia.map((art, idx) => {
                const kind = getArtifactKind(art.name)
                const src = resolveMediaSrc ? resolveMediaSrc(art.path, projectPath) : art.path
                return (
                  <figure key={art.name || idx}>
                    <div className="med">
                      {kind === 'v' ? (
                        <video
                          ref={(el) => (videoRefs.current[art.name] = el)}
                          src={src}
                          controls
                          playsInline
                          style={{ width: '100%', height: '100%' }}
                        />
                      ) : kind === 'p' ? (
                        <img src={src} alt={art.name} loading="lazy" />
                      ) : (
                        <div style={{ display: 'grid', placeItems: 'center', height: '100%', color: 'var(--mut)' }}>
                          <ToolIcon name="cube" style={{ width: 48, height: 48, opacity: 0.8 }} />
                        </div>
                      )}
                      <i className="bar" />
                    </div>
                    <figcaption>
                      <b onClick={() => highlightArtifactInPanel(art)} title="View in artifacts panel">
                        {art.name}
                      </b>
                      <span>{TYPE_NAMES[kind] || 'Deliverable'}</span>
                      <span className="r">
                        {kind === 'v' && (
                          <button
                            type="button"
                            onClick={() => {
                              const v = videoRefs.current[art.name]
                              if (v) v.paused ? v.play() : v.pause()
                            }}
                            aria-label="Play or pause video"
                          >
                            <Icon name="play" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onOpenMedia && onOpenMedia({ src, type: kind === 'v' ? 'video' : 'image', name: art.name })}
                          aria-label="Open fullscreen preview"
                        >
                          <Icon name="full" />
                        </button>
                      </span>
                    </figcaption>
                  </figure>
                )
              })}

              {/* Settled Answered Question Card */}
              {activeQuestion && (answeredQuestions[activeQuestion.id] || activeQuestion.answer) && (
                <div className="m">
                  <div className="askd">
                    <Icon name="check" />
                    <span>{activeQuestion.text}</span>
                    <b>{answeredQuestions[activeQuestion.id]?.answer || activeQuestion.answer}</b>
                  </div>
                </div>
              )}

              {/* Reviewer Audit Card matching o5 Shape v2.html */}
              {reviewState && (
                <details className="aud" open={!reviewState.isPass}>
                  <summary>
                    <Icon name="check" />
                    {reviewState.verdict}
                    {reviewState.score && <b>{reviewState.score}</b>}
                  </summary>
                  <ul>
                    {reviewState.items.map((item, i) => (
                      <li key={i}>
                        <Icon name="check" style={item.bad ? { color: 'var(--bad)' } : {}} />
                        {item.text}
                        <em className={item.bad ? 'bad' : ''}>{item.val}</em>
                      </li>
                    ))}
                  </ul>
                </details>
              )}

              {/* Live Streaming AI Text */}
              {isRunning && liveText && (
                <div className="m">
                  <div className="a">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {typeof liveText === 'string' ? liveText.replace(/\\n/g, '\n') : liveText}
                    </ReactMarkdown>
                  </div>
                </div>
              )}

              {/* Narrative Findings & Winning Summary with copy button .mc */}
              {!isRunning && answerText && (
                <div className="m">
                  <div className="a">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        pre({ children }) {
                          return <>{children}</>
                        },
                        code({ node, className, children, ...props }) {
                          const match = /language-(\w+)/.exec(className || '')
                          const lang = match ? match[1] : ''
                          const codeString = String(children).replace(/\n$/, '')
                          const isBlock = Boolean(match || codeString.includes('\n'))
                          if (isBlock) {
                            return (
                              <div className="cb">
                                <div className="ch">
                                  <span>{lang || 'code'}</span>
                                  <button
                                    type="button"
                                    className="cc"
                                    onClick={() => {
                                      try {
                                        if (navigator.clipboard?.writeText) {
                                          navigator.clipboard.writeText(codeString).catch(() => {})
                                        }
                                      } catch {}
                                    }}
                                    aria-label="Copy code"
                                    title="Copy code"
                                  >
                                    <Icon name="copy" />
                                  </button>
                                </div>
                                <pre>
                                  <code>{codeString}</code>
                                </pre>
                              </div>
                            )
                          }
                          return <code className={`ic-code ${className || ''}`} {...props}>{children}</code>
                        },
                        table({ children }) {
                          return (
                            <div className="tw2">
                              <table>{children}</table>
                            </div>
                          )
                        }
                      }}
                    >
                      {smart(answerText)}
                    </ReactMarkdown>
                  </div>
                  <button
                    type="button"
                    className="mc"
                    onClick={() => handleCopyMessage(answerText, 'answer')}
                    aria-label="Copy answer"
                    title="Copy answer"
                  >
                    <Icon name={copiedMessageId === 'answer' ? 'check' : 'copy'} />
                  </button>
                </div>
              )}

              {/* End-of-Run Deliverable Chips (.atts) and Follow-up Suggestions (.sug) in .m.tight */}
              {!isRunning && (fileDeliverables.length > 0 || suggestions.length > 0) && (
                <div className="m tight">
                  {fileDeliverables.length > 0 && (
                    <div className="atts">
                      {fileDeliverables.map((art) => {
                        const { base, ext } = formatFilename(art.name)
                        const info = getArtifactInfo(art.name)
                        return (
                          <button
                            key={art.name}
                            type="button"
                            className="ac"
                            onClick={() => highlightArtifactInPanel(art)}
                            title={`${getArtifactSubtitle(art, info)} · ${formatFileSize(art.size, art.content)}`}
                          >
                            <span className="fi">
                              <ToolIcon name={getArtifactFileIconName(art.name)} />
                            </span>
                            <b>
                              {base}
                              <u>{ext}</u>
                            </b>
                          </button>
                        )
                      })}
                    </div>
                  )}

                  {suggestions.length > 0 && (
                    <div className="sug">
                      {suggestions.map((s, i) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => {
                            setInstruction(s)
                            if (inputRef.current) {
                              inputRef.current.focus()
                              inputRef.current.style.height = 'auto'
                              const sh = inputRef.current.scrollHeight
                              inputRef.current.style.height = `${Math.min(sh, 150)}px`
                              inputRef.current.style.overflowY = sh > 150 ? 'auto' : 'hidden'
                            }
                          }}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Error Notification */}
              {errorMessage && (
                <div className="m">
                  <div className="a" style={{ color: 'var(--bad)' }}>
                    <p>{errorMessage}</p>
                  </div>
                </div>
              )}
            </div>

            {/* Live Active Slot (#now) for In-Flight Step and Interactive Question Card (v17) */}
            <div className="col" id="now">
              {isRunning && activeStep && (
                <div className={`sr now ${activeStep.isError ? 'err' : ''}`}>
                  <ToolIcon name={activeStep.tool} />
                  <span className="t">{activeStep.label}</span>
                  {activeStep.detail && <em className={activeStep.isError ? 'bad' : ''}>{activeStep.detail}</em>}
                  <code className="tn">{activeStep.tool}</code>
                  <time>{formatDigitalTimer(elapsedSeconds)}</time>
                  {activeStep.progress != null && (
                    <i className="pg">
                      <b style={{ width: `${activeStep.progress}%` }} />
                    </i>
                  )}
                </div>
              )}

              {/* Interactive Question Card inside #now */}
              {activeQuestion && !answeredQuestions[activeQuestion.id] && !activeQuestion.answer && (
                (() => {
                  const isHeavy = Boolean(
                    activeQuestion.remember ||
                    activeQuestion.isHeavy ||
                    activeQuestion.type === 'compute' ||
                    /cloud|gpu|cluster|surrogate|blender|render/i.test(activeQuestion.text)
                  )
                  return (
                    <div className={`ask ${isHeavy ? 'hv' : ''}`}>
                      <div className="ak">
                        <ToolIcon name={isHeavy ? 'cloud' : 'ask'} />
                        {isHeavy ? 'Heavy task' : 'Needs your input'}
                      </div>
                      <p className="aq">{smart(activeQuestion.text)}</p>
                      <div className="ao">
                        {activeQuestion.options?.map((opt, i) => {
                          const optText = typeof opt === 'string' ? opt : opt.title || opt.text || opt.t
                          const optDesc = typeof opt === 'object' ? opt.description || opt.d || '' : ''
                          const optTag = typeof opt === 'object' ? opt.tag || (i === 0 ? 'default' : '') : ''
                          const optIcon = typeof opt === 'object' ? opt.ic || opt.icon : null
                          return (
                            <button
                              key={i}
                              type="button"
                              onClick={() => {
                                if (isHeavy && rememberHeavyChoice) {
                                  const policyToSet = /cloud/i.test(optText)
                                    ? 'cloud'
                                    : /device|local|machine/i.test(optText)
                                    ? 'device'
                                    : 'ask'
                                  if (policyToSet !== 'ask') {
                                    handleSelectComputePolicy(policyToSet)
                                  }
                                }
                                handleAnswerQuestion(activeQuestion.id, activeQuestion.text, optText)
                              }}
                            >
                              {isHeavy ? (
                                <span className="oi">
                                  <ToolIcon name={optIcon || (i === 0 ? 'cloud' : i === 1 ? 'term' : 'close')} />
                                </span>
                              ) : (
                                <kbd>{i + 1}</kbd>
                              )}
                              <span>
                                <b>{optText}</b>
                                {optDesc && <i>{optDesc}</i>}
                              </span>
                              {optTag && <em>{optTag}</em>}
                            </button>
                          )
                        })}
                      </div>
                      {isHeavy ? (
                        <div className="rm">
                          <button
                            type="button"
                            className="sw"
                            role="switch"
                            aria-checked={rememberHeavyChoice}
                            onClick={() => setRememberHeavyChoice(!rememberHeavyChoice)}
                            aria-label="Use this choice for every heavy task"
                          />
                          <span>
                            Use this choice for every heavy task
                            <i>You can change it any time from the cloud button next to Send.</i>
                          </span>
                        </div>
                      ) : (
                        <div className="af">Or type your own answer below</div>
                      )}
                    </div>
                  )
                })()
              )}
            </div>
          </div>

          {/* Floating Bottom Dock */}
          <div className="dock">
            <div className="dk">
              {showJump && (
                <button className="jump" onClick={jumpToBottom} aria-label="Jump to latest">
                  <Icon name="down" />
                </button>
              )}

              {/* Queued Steering Messages */}
              {queuedMessages.length > 0 && (
                <div className="qd">
                  {queuedMessages.map((q) => (
                    <div className="q" key={q.id}>
                      <span className="t">{q.text}</span>
                      <small>Queued</small>
                      <button
                        type="button"
                        onClick={() => {
                          setQueuedMessages((prev) => prev.filter((x) => x.id !== q.id))
                          onCancelGuidance?.(q.text)
                        }}
                        aria-label="Remove queued message"
                      >
                        <Icon name="close" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Active Execution / Waiting Status Bar */}
              {isRunning && (
                <div className={`run ${isWaitingForInput ? 'wait' : ''}`} id="run">
                  <span id="rs">{isWaitingForInput ? 'Waiting for your answer' : activePhase}</span>
                  <time id="rt">{formatDigitalTimer(elapsedSeconds)}</time>
                </div>
              )}

              {/* Attached Reference Cards in Dock (.atr) matching o5 Shape v2.html */}
              {attachedFiles.length > 0 && (
                <div className="atr" id="atr">
                  {attachedFiles.map((file, i) => (
                    <ReferenceCard
                      key={file.name || i}
                      file={file}
                      onRemove={() => setAttachedFiles((prev) => prev.filter((_, idx) => idx !== i))}
                      onOpen={() => highlightArtifactInPanel(file)}
                      resolveMediaSrc={resolveMediaSrc}
                      projectPath={projectPath}
                    />
                  ))}
                </div>
              )}

              {/* Input Capsule Box */}
              <div className="box">
                <button
                  type="button"
                  className="att"
                  onClick={() => fileInputRef.current?.click()}
                  title="Attach reference files or images"
                  aria-label="Attach files"
                >
                  <svg
                    className="ic"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.1"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <line x1="12" y1="5" x2="12" y2="19" />
                    <line x1="5" y1="12" x2="19" y2="12" />
                  </svg>
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  style={{ display: 'none' }}
                  onChange={handleFileChange}
                />

                <textarea
                  ref={inputRef}
                  rows={1}
                  value={instruction}
                  disabled={isRunning && isCancelling}
                  placeholder={
                    isWaitingForInput
                      ? 'Waiting for your answer'
                      : isRunning
                      ? 'Steer the run'
                      : 'Ask or keep iterating'
                  }
                  onChange={(e) => {
                    setInstruction(e.target.value)
                    e.target.style.height = 'auto'
                    const sh = e.target.scrollHeight
                    e.target.style.height = `${Math.min(sh, 150)}px`
                    e.target.style.overflowY = sh > 150 ? 'auto' : 'hidden'
                  }}
                  onKeyDown={handleKeyDown}
                  aria-label="Experiment message"
                />

                {/* Cloud Compute Policy Capsule (v13) */}
                <div
                  className={`cpg ${isComputeMenuOpen ? 'open' : ''}`}
                  data-m={computePolicy}
                  ref={computeMenuRef}
                >
                  <div className="cpo" role="radiogroup" aria-label="Cloud compute">
                    {[
                      { k: 'ask', t: 'Ask each time', d: 'Asks before sending heavy work' },
                      { k: 'cloud', t: 'Always use cloud', d: 'Heavy work always goes to cloud' },
                      { k: 'device', t: 'Never use cloud', d: 'Everything stays on this device' },
                    ].map(({ k, t, d }) => (
                      <button
                        key={k}
                        type="button"
                        className={computePolicy === k ? 'on' : ''}
                        role="radio"
                        aria-checked={computePolicy === k}
                        onClick={() => {
                          handleSelectComputePolicy(k)
                          setIsComputeMenuOpen(false)
                        }}
                      >
                        <CloudPolicyIcon policy={k} />
                        <span>
                          <b>{t}</b>
                          <i>{d}</i>
                        </span>
                        <u>
                          <Icon name="check" />
                        </u>
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    className="cpb"
                    onClick={(e) => {
                      e.stopPropagation()
                      setIsComputeMenuOpen(!isComputeMenuOpen)
                    }}
                    aria-expanded={isComputeMenuOpen}
                    aria-label="Cloud compute settings"
                    title={`Cloud compute: ${COMPUTE_POLICIES[computePolicy]?.label || 'Ask'}`}
                  >
                    <CloudPolicyIcon policy={computePolicy} />
                  </button>
                </div>

                <button
                  type="button"
                  className={`send ${isStopMode ? 'stop' : hasInput ? '' : 'idle'}`}
                  onClick={handleActionButtonClick}
                  aria-label={isStopMode ? (isCancelling ? 'Stopping execution' : 'Stop execution') : 'Send'}
                  title={isStopMode ? (isCancelling ? 'Stopping...' : 'Stop execution') : 'Send'}
                >
                  {isStopMode ? (
                    <svg className="ic" viewBox="0 0 24 24" aria-hidden="true">
                      <rect x="4" y="4" width="16" height="16" rx="4.4" fill="currentColor" />
                    </svg>
                  ) : (
                    <svg className="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M12 19V5M6 11l6-6 6 6" />
                    </svg>
                  )}
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Mobile Scrim (v21) */}
        <div
          className="scrim"
          id="scrim"
          onClick={() => {
            setIsMobilePanelOpen(false)
            if (selectedArtifact) {
              setSelectedArtifact(null)
              setPanelMode('normal')
            }
          }}
        />

        {/* Right Artifacts Panel */}
        <aside className={`panel ${selectedArtifact ? 'vw' : ''}`} id="panel" aria-label="Experiment artifacts">
          {/* Draggable Layout Resize Handle (v18) */}
          <div
            id="rz"
            className={`rz ${isResizing ? 'on' : ''}`}
            onPointerDown={handleResizeStart}
            title="Drag to resize panel"
          />

          <div className="ph2">
            Artifacts
            <span id="pc">{artifacts.length || ''}</span>
          </div>

          <div id="pbody" style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
            {selectedArtifact ? (
              <ArtifactDetailViewer
                artifact={selectedArtifact}
                artifacts={artifacts}
                project={project}
                projectPath={projectPath}
                resolveMediaSrc={resolveMediaSrc}
                onBack={() => {
                  setSelectedArtifact(null)
                  setPanelMode('normal')
                  setIsMobilePanelOpen(false)
                }}
                onExplore={onExplore}
                onOpenMedia={onOpenMedia}
                onSendGuidance={(text) => {
                  setInstruction(text)
                  if (inputRef.current) {
                    inputRef.current.focus()
                    inputRef.current.style.height = 'auto'
                    inputRef.current.style.height = `${Math.min(inputRef.current.scrollHeight, 150)}px`
                  }
                }}
                panelMode={panelMode}
                setPanelMode={setPanelMode}
              />
            ) : (
              /* List View (.pl) matching o5 Shape.html */
              <div className="pl">
                {artifacts.length === 0 && allRefs.length === 0 ? (
                  <div className="empty">
                    Videos, charts, models, files and tools show up here as they are made.
                  </div>
                ) : (
                  (() => {
                    const mediaItems = artifacts.filter((a) => getArtifactInfo(a.name).isVisual)
                    const primaryFiles = artifacts.filter((a) => !getArtifactInfo(a.name).isVisual && isPrimaryDeliverable(a.name))
                    const secondaryFiles = artifacts.filter((a) => !getArtifactInfo(a.name).isVisual && !isPrimaryDeliverable(a.name))
                    return (
                      <>
                        {mediaItems.map((art) => {
                          const info = getArtifactInfo(art.name)
                          const effProjPath = projectPath || project?.project_path || project?.path
                          const src = resolveMediaSrc ? resolveMediaSrc(art.path, effProjPath) : art.path
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={art.name}
                              className={`f ${isFresh ? 'fresh' : ''}`}
                              onClick={() => {
                                setSelectedArtifact(art)
                                setPanelMode('wide')
                                if (isNarrowScreen()) {
                                  setIsMobilePanelOpen(true)
                                }
                              }}
                              draggable
                              onDragStart={(e) => e.dataTransfer.setData('text/plain', `@${art.name} `)}
                            >
                              <div className="tb">
                                <MediaThumb info={info} art={art} src={src} />
                              </div>
                              <div>
                                <b>{art.name}</b>
                                <span>{getArtifactSubtitle(art, info)}</span>
                              </div>
                            </button>
                          )
                        })}

                        {primaryFiles.length > 0 && (
                          <div className="gl">Files</div>
                        )}

                        {primaryFiles.map((art) => {
                          const { base, ext } = formatFilename(art.name)
                          const info = getArtifactInfo(art.name)
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={art.name}
                              className={`f fr ${isFresh ? 'fresh' : ''}`}
                              onClick={() => {
                                setSelectedArtifact(art)
                                setPanelMode('wide')
                                if (isNarrowScreen()) {
                                  setIsMobilePanelOpen(true)
                                }
                              }}
                              draggable
                              onDragStart={(e) => e.dataTransfer.setData('text/plain', `@${art.name} `)}
                            >
                              <span className="fi">
                                <ToolIcon name={getArtifactFileIconName(art.name)} />
                              </span>
                              <div>
                                <b>
                                  {base}
                                  <u>{ext}</u>
                                </b>
                                <span>{getArtifactSubtitle(art, info)}</span>
                              </div>
                              <small className="sz">{formatFileSize(art.size, art.content)}</small>
                            </button>
                          )
                        })}

                        {secondaryFiles.length > 0 && (
                          <div className="gl">Internal Scripts & Fixtures</div>
                        )}

                        {secondaryFiles.map((art) => {
                          const { base, ext } = formatFilename(art.name)
                          const info = getArtifactInfo(art.name)
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={art.name}
                              className={`f fr ${isFresh ? 'fresh' : ''}`}
                              onClick={() => {
                                setSelectedArtifact(art)
                                setPanelMode('wide')
                                if (isNarrowScreen()) {
                                  setIsMobilePanelOpen(true)
                                }
                              }}
                              draggable
                              onDragStart={(e) => e.dataTransfer.setData('text/plain', `@${art.name} `)}
                            >
                              <span className="fi">
                                <ToolIcon name={getArtifactFileIconName(art.name)} />
                              </span>
                              <div>
                                <b>
                                  {base}
                                  <u>{ext}</u>
                                </b>
                                <span>{getArtifactSubtitle(art, info)}</span>
                              </div>
                              <small className="sz">{formatFileSize(art.size, art.content)}</small>
                            </button>
                          )
                        })}

                        {/* Dedicated References Group in Right Panel (v20) */}
                        {allRefs.length > 0 && (
                          <>
                            <div className="gl">References</div>
                            {allRefs.map((ref, idx) => {
                              const refName = typeof ref === 'string' ? ref.split(/[\\/]/).pop() : ref.name || 'File'
                              const { base, ext } = formatFilename(refName)
                              const isImg = isImageFile(ref)
                              const isPdf = isPdfOrDoc(ref)
                              return (
                                <button
                                  type="button"
                                  key={idx}
                                  className="f fr"
                                  onClick={() => highlightArtifactInPanel(ref)}
                                >
                                  {isImg ? (
                                    <span className="rt">
                                      <img
                                        src={
                                          ref?.url ||
                                          (resolveMediaSrc
                                            ? resolveMediaSrc(ref?.path || ref, projectPath)
                                            : typeof ref === 'string'
                                              ? ref
                                              : ref?.path || '')
                                        }
                                        alt={refName}
                                        style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
                                        onError={(e) => {
                                          e.currentTarget.style.display = 'none'
                                        }}
                                      />
                                    </span>
                                  ) : isPdf ? (
                                    <span className="rt rp">
                                      <PaperSvg />
                                    </span>
                                  ) : (
                                    <span className="fi" style={{ width: 44 }}>
                                      <ToolIcon name="code" />
                                    </span>
                                  )}
                                  <div>
                                    <b>
                                      {base}
                                      <u>{ext}</u>
                                    </b>
                                    <span>Attached reference</span>
                                  </div>
                                  {ref.size ? (
                                    <small className="sz">{formatFileSize(ref.size)}</small>
                                  ) : null}
                                </button>
                              )
                            })}
                          </>
                        )}
                      </>
                    )
                  })()
                )}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Full Window Drag and Drop Overlay (#dz) (v18) */}
      <div className={`dz ${isDragOver ? 'on' : ''}`} id="dz">
        <div>Drop to attach</div>
      </div>
    </div>
  )
}
