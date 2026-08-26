import React, { useState, useRef, useEffect, useMemo, useCallback, memo } from 'react'
import villageCover from '../assets/starters/village.jpg'
import classroomCover from '../assets/starters/classroom.jpg'
import stationCover from '../assets/starters/station.jpg'
import hillsideTownCover from '../assets/starters/hillside_town.jpg'

const STARTER_PROMPTS = [
  {
    id: 'village',
    label: 'European village',
    name: 'Quiet European village.jpg',
    filename: 'village.jpg',
    prompt: 'A small European village in early summer, old stone houses, crooked streets, flower boxes, and tall grass growing freely between everything, cozy hand-painted anime style.',
    image: villageCover,
  },
  {
    id: 'classroom',
    label: 'Warm classroom',
    name: 'Warm school classroom.jpg',
    filename: 'classroom.jpg',
    prompt: 'A warm school classroom on a quiet afternoon, wooden desks, bookshelves, student drawings on the walls, scattered school supplies, and gentle sunlight streaming through the windows.',
    image: classroomCover,
  },
  {
    id: 'station',
    label: 'Countryside station',
    name: 'Old countryside train station.jpg',
    filename: 'station.jpg',
    prompt: 'A tiny countryside train station surrounded by wild grass and flowers, an old wooden platform, rusty signs, bicycles, and distant rolling hills, nostalgic anime style.',
    image: stationCover,
  },
  {
    id: 'hillside_town',
    label: 'Rainy hillside town',
    name: 'Rainy hillside town.jpg',
    filename: 'hillside_town.jpg',
    prompt: 'A little hillside town after rain, narrow stone streets, warm windows, flower-covered balconies, wet rooftops, and misty green hills in the distance, cozy hand-painted anime style.',
    image: hillsideTownCover,
  },
]

// ── Format tool activity into human-readable text ──────────────────────

// Tool name → activity verb. These are the real tool names: the schema the model
// sees is derived from the function signatures in ai/tools/*.py, so this is the
// complete set of names the backend can emit. Anything unmapped falls through to
// a title-cased default.
const TOOL_LABELS = {
  // edit_tools
  write_file: 'Writing File',
  write_file_chunked: 'Writing File',
  append_to_file: 'Appending File',
  replace_in_file: 'Editing File',
  replace_lines: 'Editing File',
  insert_at_line: 'Editing File',
  delete_lines: 'Editing File',
  replace_symbol: 'Refactoring Symbol',
  delete_symbol: 'Deleting Symbol',
  insert_into_class: 'Editing Class',
  rollback_file: 'Reverting File',
  validate_syntax: 'Checking Syntax',
  // search_tools
  search_code: 'Searching Codebase',
  get_file_outline: 'Outlining File',
  get_symbol_definition: 'Reading Definition',
  read_file_chunk: 'Reading File',
  // shell_tools
  run_command: 'Executing Script',
  run_background: 'Running Background',
  get_process_status: 'Checking Process',
  get_process_output: 'Reading Output',
  kill_process: 'Stopping Process',
  list_background_processes: 'Listing Processes',
  // vision_tools
  view_image: 'Inspecting Render',
  inspect_scene_renders: 'Reviewing Renders',
  // web_tools
  fetch_url: 'Fetching URL',
  post_url: 'Posting URL',
  scrape_page: 'Scraping Web',
  download_file: 'Downloading Asset',
  fetch_json: 'Fetching JSON',
  // shape_tools — sub-agent design tools
  design_rock: 'Designing Rock',
  design_tree: 'Designing Tree',
  design_tree_realistic: 'Designing Realistic Tree',
  design_building: 'Designing Architecture',
  design_terrain: 'Designing Terrain',
  design_cloud: 'Designing Clouds',
  design_city: 'Designing City Layout',
  design_material: 'Crafting Material',
  design_lighting: 'Configuring Lighting',
  review_scene: 'Reviewing Scene',
  list_generators: 'Cataloging Generators',
  generator_reference: 'Reading Generator Docs',
  list_surfaces: 'Cataloging Surfaces',
  list_lighting: 'Cataloging Lighting',
  // reasoning_tools — cognitive workspace
  deliberate: 'Deliberating',
  predict_outcome: 'Predicting Outcome',
  record_outcome: 'Recording Outcome',
}

const PROCESS_TOOLS = new Set([
  'get_process_status', 'get_process_output', 'kill_process',
])

const truncate = (s, n) => (s && s.length > n ? s.slice(0, n) + '…' : s || '')

function titleCase(name) {
  return name.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase())
}

function cleanLogText(text) {
  if (!text) return ''
  // Strip code fences (```python ... ```)
  let clean = text.replace(/```[a-zA-Z0-9_-]*\n?/g, '').replace(/```/g, '')
  // Strip markdown headers like ### or ##
  clean = clean.replace(/^#+\s*/gm, '')
  // Collapse whitespace
  clean = clean.replace(/\s+/g, ' ').trim()
  return truncate(clean, 65)
}

function extractProjectDuration(project) {
  if (!project) return 0
  if (typeof project.duration === 'number' && project.duration > 0) {
    return project.duration
  }
  const log = Array.isArray(project.log) ? project.log : []
  if (log.length > 0) {
    const elapseds = log.map((e) => typeof e?.elapsed === 'number' ? e.elapsed : null).filter(Boolean)
    if (elapseds.length > 0) {
      const sum = elapseds.reduce((a, b) => a + b, 0)
      if (sum > 0) return sum
    }
  }
  return 0
}

function formatDuration(totalSeconds) {
  if (totalSeconds == null || isNaN(totalSeconds)) return '0s'
  const s = Math.max(0, Math.round(totalSeconds))
  const days = Math.floor(s / 86400)
  const hrs = Math.floor((s % 86400) / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60
  if (days > 0) {
    return `${days}d ${hrs}h ${mins.toString().padStart(2, '0')}m`
  }
  if (hrs > 0) {
    return `${hrs}h ${mins.toString().padStart(2, '0')}m ${secs.toString().padStart(2, '0')}s`
  }
  if (mins > 0) {
    return `${mins}m ${secs.toString().padStart(2, '0')}s`
  }
  return `${secs}s`
}

function formatContinuationTime(entry, project) {
  if (typeof entry?.duration === 'number' && entry.duration > 0) {
    return formatDuration(entry.duration)
  }
  if (typeof entry?.elapsed === 'number' && entry.elapsed > 0) {
    return formatDuration(entry.elapsed)
  }
  if (typeof project?.duration === 'number' && project.duration > 0) {
    return formatDuration(project.duration)
  }
  return null
}

function formatLogTime(elapsed) {
  if (elapsed == null || isNaN(elapsed)) return null
  const num = parseFloat(elapsed)
  if (isNaN(num) || num <= 0) return null
  if (num < 1.0) {
    return `${Math.round(num * 10) / 10}s`
  }
  return formatDuration(num)
}

function formatActivity(entry, project) {
  if (entry.type === 'continuation') {
    const timeLabel = formatContinuationTime(entry, project)
    return {
      label: timeLabel ? `Continuing from ${timeLabel}` : 'Continuing Session',
      detail: cleanLogText(entry.text || entry.instruction || '')
    }
  }
  if (entry.type === 'user_guidance') {
    return { label: 'User Instruction', detail: cleanLogText(entry.text) }
  }
  if (entry.type === 'thought') {
    const clean = cleanLogText(entry.text)
    return { label: 'Thinking', detail: clean || 'Analyzing next step' }
  }
  if (entry.type === 'design_step') {
    return { label: entry.label || 'Designing', detail: cleanLogText(entry.text) }
  }
  if (entry.type === 'error') {
    return { label: 'Error', detail: cleanLogText(entry.text) }
  }
  if (entry.type === 'warning') {
    return { label: 'Note', detail: cleanLogText(entry.text) }
  }

  const { name = '', args = {} } = entry
  const file = args.file_path || args.path || args.save_path || args.filename || ''
  const fileName = file ? file.split(/[\\/]/).pop() : ''
  const command = args.command || ''
  const label = TOOL_LABELS[name] || titleCase(name) || 'Working'

  // Shape design tools — show description / focus
  if (name.startsWith('design_') || name === 'review_scene') {
    const desc = cleanLogText(args.description || args.focus || args.script || '')
    return { label, detail: truncate(desc, 60) }
  }
  // Reasoning tools — show goal
  if (name === 'deliberate') {
    return { label: 'Deep Deliberation', detail: truncate(cleanLogText(args.goal || ''), 60) }
  }
  if (name === 'predict_outcome') {
    return { label: 'Predicting Outcome', detail: truncate(cleanLogText(args.action || args.goal || ''), 60) }
  }
  if (name === 'record_outcome') {
    return { label: 'Recording Experience', detail: truncate(cleanLogText(args.actual_outcome || ''), 60) }
  }
  // Generator reference tools — show kind
  if (name === 'generator_reference') {
    return { label, detail: args.kind ? `Generator: ${args.kind}` : '' }
  }

  if (name === 'run_command' || name === 'run_background') {
    const script = command.match(/([\w.\-]+\.py)/i)
    if (script) return { label: 'Running Script', detail: script[1] }
    return { label, detail: truncate(command, 40) }
  }
  if (name === 'view_image') {
    return { label: 'Inspecting Render', detail: fileName || truncate(args.image_path || '', 40) }
  }
  if (name === 'search_code') {
    return { label, detail: args.query || fileName }
  }
  if (PROCESS_TOOLS.has(name)) {
    return { label, detail: args.process_id || '' }
  }
  if (args.url) {
    return { label, detail: truncate(args.url, 40) }
  }

  const symbol = args.symbol_name || args.class_name || ''
  if (symbol && fileName) return { label, detail: `${symbol} in ${fileName}` }
  return { label, detail: symbol || fileName }
}


function isImageFile(pathOrName) {
  if (!pathOrName || typeof pathOrName !== 'string') return false
  return /\.(jpe?g|png|webp|gif|bmp|svg|avif|tiff?)$/i.test(pathOrName.split('?')[0])
}

function isVideoFile(pathOrName) {
  if (!pathOrName || typeof pathOrName !== 'string') return false
  return /\.(mp4|webm|mov|mkv|avi|m4v|ogv)$/i.test(pathOrName.split('?')[0])
}


function resolveMediaSrc(imgSrc, projectPath, version) {
  if (!imgSrc || typeof imgSrc !== 'string') return ''
  if (imgSrc.startsWith('blob:') || imgSrc.startsWith('data:') || imgSrc.startsWith('http:') || imgSrc.startsWith('https:') || imgSrc.startsWith('media:')) {
    if (version && !imgSrc.includes('?')) {
      return `${imgSrc}?t=${version}`
    }
    return imgSrc
  }
  let fullPath = imgSrc
  if (projectPath && !imgSrc.startsWith('/') && !imgSrc.includes(':')) {
    const cleanProjectPath = projectPath.replace(/\\/g, '/').replace(/\/$/, '')
    const cleanImgSrc = imgSrc.replace(/\\/g, '/').replace(/^\.\//, '')
    fullPath = `${cleanProjectPath}/${cleanImgSrc}`
  }
  const cleanPath = fullPath.replace(/\\/g, '/')
  const url = `media://local/${encodeURIComponent(cleanPath)}`
  return version ? `${url}?t=${version}` : url
}


function PromptDisplay({ prompt, files = [], projectPath, onOpenMedia }) {
  if (!prompt) return null

  const [isExpanded, setIsExpanded] = useState(false)
  const [expandRefs, setExpandRefs] = useState(false)

  const validFiles = (files || []).filter(Boolean)
  const isLong = (prompt.length > 200) || (prompt.split('\n').filter(Boolean).length > 2)

  const MAX_VISIBLE_REFS = 2
  const hasMoreRefs = validFiles.length > MAX_VISIBLE_REFS
  const visibleFiles = (hasMoreRefs && !expandRefs) ? validFiles.slice(0, MAX_VISIBLE_REFS) : validFiles

  return (
    <div className="prompt-display-section">
      <div className="prompt-display-content">
        <div className={`prompt-display-text ${isLong && !isExpanded ? 'is-collapsed' : ''}`}>{prompt}</div>
        {isLong && (
          <button
            type="button"
            className="prompt-expand-btn"
            onClick={() => setIsExpanded(!isExpanded)}
            title={isExpanded ? 'Show less of prompt' : 'Show full prompt'}
          >
            <span>{isExpanded ? 'Show less' : 'Show more'}</span>
            <svg
              width="11"
              height="11"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              style={{
                transform: isExpanded ? 'rotate(180deg)' : 'rotate(0deg)',
                transition: 'transform 180ms ease'
              }}
            >
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
        )}
      </div>
      {validFiles.length > 0 && (
        <div className="prompt-display-attachments">
          <div className="prompt-attachments-header">
            <div className="prompt-attachments-label">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
              <span>References ({validFiles.length})</span>
            </div>
            {hasMoreRefs && expandRefs && (
              <button
                type="button"
                className="prompt-refs-collapse-chip"
                onClick={() => setExpandRefs(false)}
                title="Collapse extra references"
              >
                <span>Show less</span>
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="18 15 12 9 6 15" />
                </svg>
              </button>
            )}
          </div>
          <div className="prompt-attachments-grid">
            {visibleFiles.map((file, i) => {
              const filePath = typeof file === 'string' ? file : file?.path || ''
              const name = typeof file === 'string' ? file.split(/[\\/]/).pop() : file?.name || filePath.split(/[\\/]/).pop() || 'Reference'
              const previewUrl = typeof file === 'object' ? file?.previewUrl : null
              const isImg = isImageFile(filePath) || isImageFile(name)
              const isVid = isVideoFile(filePath) || isVideoFile(name)
              const mediaSrc = previewUrl || ((isImg || isVid) ? resolveMediaSrc(filePath, projectPath) : null)

              return (
                <div
                  key={i}
                  className={`prompt-attachment-card ${(isImg || isVid) && mediaSrc ? 'has-preview' : ''}`}
                  onClick={() => (isImg || isVid) && mediaSrc && onOpenMedia?.({ src: mediaSrc, type: isVid ? 'video' : 'image', name })}
                  title={(isImg || isVid) ? `Click to inspect: ${name}` : name}
                >
                  {isImg && mediaSrc ? (
                    <div className="prompt-attachment-thumb-wrap">
                      <img src={mediaSrc} alt={name} className="prompt-attachment-thumb" loading="lazy" />
                      <div className="prompt-attachment-zoom-icon">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                          <circle cx="11" cy="11" r="8" />
                          <line x1="21" y1="21" x2="16.65" y2="16.65" />
                          <line x1="11" y1="8" x2="11" y2="14" />
                          <line x1="8" y1="11" x2="14" y2="11" />
                        </svg>
                      </div>
                    </div>
                  ) : isVid && mediaSrc ? (
                    <div className="prompt-attachment-thumb-wrap is-video">
                      <video src={mediaSrc} className="prompt-attachment-thumb" preload="metadata" muted />
                      <div className="prompt-attachment-zoom-icon is-play">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                          <polygon points="5 3 19 12 5 21 5 3" />
                        </svg>
                      </div>
                    </div>
                  ) : (
                    <div className="prompt-attachment-icon">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </svg>
                    </div>
                  )}
                  <span className="prompt-attachment-name">{name}</span>
                </div>
              )
            })}

            {hasMoreRefs && !expandRefs && (
              <div
                className="prompt-attachment-card prompt-attachment-more-card"
                onClick={() => setExpandRefs(true)}
                title={`Click to view all ${validFiles.length} attached references`}
              >
                <div className="prompt-attachment-thumb-wrap is-stack">
                  {(() => {
                    const nextFile = validFiles[MAX_VISIBLE_REFS]
                    const nextPath = typeof nextFile === 'string' ? nextFile : nextFile?.path || ''
                    const nextPreview = typeof nextFile === 'object' ? nextFile?.previewUrl : null
                    const nextSrc = nextPreview || resolveMediaSrc(nextPath, projectPath)
                    return nextSrc ? (
                      <img src={nextSrc} alt="" className="prompt-attachment-thumb" loading="lazy" />
                    ) : (
                      <div className="prompt-attachment-icon">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        </svg>
                      </div>
                    )
                  })()}
                  <div className="prompt-attachment-stack-overlay">
                    <span>+{validFiles.length - MAX_VISIBLE_REFS}</span>
                  </div>
                </div>
                <span className="prompt-attachment-name">+{validFiles.length - MAX_VISIBLE_REFS} more</span>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}


function MediaLightboxModal({ media, onClose }) {
  if (!media) return null

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  const src = typeof media === 'string' ? media : media?.src || ''
  const name = typeof media === 'object' ? media?.name || '' : ''
  const isVideo = (typeof media === 'object' && media?.type === 'video') || isVideoFile(src) || isVideoFile(name)

  if (!src) return null

  return (
    <div className="image-lightbox-backdrop" onClick={onClose}>
      <div className="image-lightbox-wrapper" onClick={(e) => e.stopPropagation()}>
        {isVideo ? (
          <video
            src={src}
            controls
            autoPlay
            playsInline
            className="image-lightbox-video"
          />
        ) : (
          <img src={src} alt={name || "Media Preview"} className="image-lightbox-img" />
        )}
        <button className="image-lightbox-close" onClick={onClose} title="Close (Esc)" aria-label="Close preview">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
        {name && <div className="image-lightbox-caption">{name}</div>}
      </div>
    </div>
  )
}


const LogRow = memo(function LogRow({ entry, idx, onOpenImage, projectPath, project }) {
  const { label, detail } = formatActivity(entry, project)
  const isRunning = entry.status === 'running'
  const isFailed = entry.status === 'failed' || !!entry.error
  const images = entry.images || (entry.preview ? [entry.preview] : [])

  return (
    <div
      className={`log-row ${entry.type || 'tool'}${isFailed ? ' failed' : ''}${isRunning ? ' running' : ''}`}
    >
      <div className="log-spine-node">
        {isRunning ? (
          <span className="log-node-spinner" />
        ) : isFailed ? (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="log-node-icon error">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        ) : entry.type === 'continuation' ? (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className="log-node-icon continuation">
            <polyline points="9 10 4 15 9 20" />
            <path d="M20 4v7a4 4 0 0 1-4 4H4" />
          </svg>
        ) : entry.type === 'user_guidance' ? (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className="log-node-icon user_guidance">
            <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
            <circle cx="12" cy="7" r="4" />
          </svg>
        ) : (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className={`log-node-icon ${entry.type || 'done'}`}>
            <polyline points="20 6 9 17 4 12" />
          </svg>
        )}
      </div>

      <div className="log-content">
        <div className="log-row-header">
          <span className="log-label">{label}</span>
          {detail && (
            <span className="log-detail" title={detail}>
              {detail}
            </span>
          )}
        </div>

        {images && images.length > 0 && (
          <div className="log-images-strip">
            {images.map((imgSrc, imgIdx) => {
              const version = entry.time ? Math.floor(entry.time) : (entry.elapsed || imgIdx)
              const resolvedSrc = resolveMediaSrc(imgSrc, projectPath, version)
              return (
                <div
                  key={imgIdx}
                  className="log-image-thumb-card"
                  onClick={(e) => {
                    e.stopPropagation()
                    onOpenImage?.(resolvedSrc)
                  }}
                  title="Click to expand full preview"
                >
                  <img src={resolvedSrc} alt="Preview Render" className="log-image-thumb" loading="lazy" />
                  <div className="log-image-overlay-badge">
                    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                      <circle cx="11" cy="11" r="8" />
                      <line x1="21" y1="21" x2="16.65" y2="16.65" />
                      <line x1="11" y1="8" x2="11" y2="14" />
                      <line x1="8" y1="11" x2="14" y2="11" />
                    </svg>
                    <span>Preview</span>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {formatLogTime(entry.elapsed) && (
        <span className="log-time">{formatLogTime(entry.elapsed)}</span>
      )}
    </div>
  )
})

const ActivityLog = memo(function ActivityLog({ entries, endRef, onOpenImage, projectPath, project }) {
  if (!entries || entries.length === 0) return null

  return (
    <div className="generation-log-wrapper">
      <div className="generation-log">
        {entries.map((entry, idx) => (
          <LogRow
            key={entry.callId || entry.call_id || entry.id || idx}
            entry={entry}
            idx={idx}
            onOpenImage={onOpenImage}
            projectPath={projectPath}
            project={project}
          />
        ))}
        {endRef && <div ref={endRef} />}
      </div>
    </div>
  )
})

const LiveTimer = memo(function LiveTimer({ startTime, isGenerating }) {
  const [elapsed, setElapsed] = useState(() => {
    if (!startTime) return 0
    return Math.max(0, Math.floor((Date.now() - startTime) / 1000))
  })

  useEffect(() => {
    if (!startTime) {
      setElapsed(0)
      return
    }
    const update = () => {
      setElapsed(Math.max(0, Math.floor((Date.now() - startTime) / 1000)))
    }
    update()
    if (!isGenerating) return
    const interval = setInterval(update, 1000)
    return () => clearInterval(interval)
  }, [startTime, isGenerating])

  return <span className="tuple-timer">{formatDuration(elapsed)}</span>
})


// ── Main Component ─────────────────────────────────────────────────────

export default function ProjectView({
  selectedProject,
  selectedSlug,
  generatingSlug,
  generatingStartTime,
  isGenerating,
  isCancelling,
  liveLog,
  liveText,
  livePrompt,
  liveFiles = [],
  liveProjectPath,
  liveGlbPath,
  liveBlendPath,
  backendReady,
  serviceStatus,
  onGenerate,
  onCancel,
  onExplore,
  onRenameProject,
  onDeleteProject,
  onSelectProject,
  onSendGuidance,
  onResumeBuild,
  onNewProject,
}) {
  const [promptText, setPromptText] = useState('')
  const [attachments, setAttachments] = useState([])
  const [logExpanded, setLogExpanded] = useState(true)
  const [lightboxMedia, setLightboxMedia] = useState(null)
  const [continuationInput, setContinuationInput] = useState('')
  const [liveSteeringText, setLiveSteeringText] = useState('')
  const [continueText, setContinueText] = useState('')
  const [pendingInstruction, setPendingInstruction] = useState(null)
  const inputRef = useRef(null)
  const fileInputRef = useRef(null)
  const logEndRef = useRef(null)
  const containerRef = useRef(null)
  const steeringTextareaRef = useRef(null)
  const continueTextareaRef = useRef(null)
  const [showScrollBottom, setShowScrollBottom] = useState(false)
  const userScrolledUpRef = useRef(false)

  const handleAutoResize = useCallback((e) => {
    const el = e?.target || e
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [])

  const handleScroll = useCallback(() => {
    const el = containerRef.current
    if (!el) return
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    const isAway = distanceFromBottom > 160
    setShowScrollBottom(isAway)
    userScrolledUpRef.current = isAway
  }, [])

  const scrollToBottom = useCallback(() => {
    const el = containerRef.current
    if (!el) return
    userScrolledUpRef.current = false
    setShowScrollBottom(false)
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [])

  // Reset scroll status when switching projects
  useEffect(() => {
    userScrolledUpRef.current = false
    setShowScrollBottom(false)
  }, [selectedSlug])

  // Clear pending instruction when it arrives in liveLog or when generation ends
  useEffect(() => {
    if (!isGenerating) {
      setPendingInstruction(null)
      return
    }
    if (pendingInstruction && liveLog.some((e) => e.type === 'user_guidance' && e.text === pendingInstruction)) {
      setPendingInstruction(null)
    }
  }, [liveLog, isGenerating, pendingInstruction])

  // Clean activity log directly from project data
  const savedLog = selectedProject?.log || []

  // Auto-resize textarea
  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.style.height = 'auto'
      inputRef.current.style.height = Math.min(inputRef.current.scrollHeight, 200) + 'px'
    }
  }, [promptText])

  // Auto-scroll live log unless the user intentionally scrolled up to read earlier logs
  useEffect(() => {
    if (logEndRef.current && isGenerating && !userScrolledUpRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [liveLog, isGenerating])

  const handleSubmit = () => {
    if (promptText.trim() && !isGenerating) {
      onGenerate(promptText, attachments)
      setPromptText('')
      setAttachments([])
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const [isDragging, setIsDragging] = useState(false)

  const processFileList = (fileList) => {
    const files = Array.from(fileList || [])
    const resolved = files.map((f) => {
      const path = window.api?.getPathForFile?.(f) || ''
      const isImg = isImageFile(f.name) || (f.type && f.type.startsWith('image/'))
      const isVid = isVideoFile(f.name) || (f.type && f.type.startsWith('video/'))
      let previewUrl = ''
      try {
        if (isImg || isVid) {
          previewUrl = URL.createObjectURL(f)
        }
      } catch (err) {
        console.warn('[ProjectView] Could not create preview URL:', err)
      }
      return {
        name: f.name || (isImg ? 'reference-image.png' : 'reference-file'),
        path: path,
        previewUrl: previewUrl,
        type: isVid ? 'video' : isImg ? 'image' : 'file',
      }
    }).filter((f) => f.path || f.previewUrl)

    if (resolved.length > 0) {
      setAttachments((prev) => [...prev, ...resolved])
    }
  }

  const handleAttach = () => fileInputRef.current?.click()

  const handleFileSelect = (e) => {
    processFileList(e.target.files)
    e.target.value = ''
  }

  const handlePaste = (e) => {
    const items = Array.from(e.clipboardData?.items || [])
    const fileItems = items.filter((item) => item.kind === 'file')
    if (fileItems.length > 0) {
      const files = fileItems.map((item) => item.getAsFile()).filter(Boolean)
      if (files.length > 0) {
        processFileList(files)
      }
    }
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    e.stopPropagation()
    if (!isDragging) setIsDragging(true)
  }

  const handleDragLeave = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
  }

  const handleDrop = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
      processFileList(e.dataTransfer.files)
    }
  }

  const removeAttachment = (idx) => {
    setAttachments((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleSelectStarter = async (starter) => {
    setPromptText(starter.prompt)
    let diskPath = ''
    if (window.api?.getStarterAssetPath && starter.filename) {
      try {
        diskPath = await window.api.getStarterAssetPath(starter.filename)
      } catch (err) {
        console.warn('[ProjectView] Could not resolve starter asset path:', err)
      }
    }
    setAttachments([{
      name: starter.name || starter.filename,
      path: diskPath,
      previewUrl: starter.image,
      type: 'image'
    }])
    if (inputRef.current) {
      inputRef.current.focus()
      setTimeout(() => {
        if (inputRef.current) {
          inputRef.current.style.height = 'auto'
          inputRef.current.style.height = Math.min(inputRef.current.scrollHeight, 200) + 'px'
        }
      }, 0)
    }
  }

  // ── STATE 1: Empty / New Project ──────────────────────────────────

  if (!selectedSlug) {
    return (
      <div className="project-view empty-state">
        <div className="empty-content">
          {isGenerating && generatingSlug && (
            <div
              className="background-generating-banner"
              onClick={() => onSelectProject?.({ slug: generatingSlug })}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '12px',
                padding: '10px 16px',
                marginBottom: '20px',
                background: 'rgba(99, 102, 241, 0.12)',
                border: '1px solid rgba(99, 102, 241, 0.3)',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '13px',
                color: '#e0e7ff',
                width: '100%',
                maxWidth: '680px',
              }}
              title="Click to view live generation progress"
            >
              <div className="generating-spinner" style={{ width: '12px', height: '12px' }} />
              <span>
                Generation running in background for <strong>"{livePrompt ? (livePrompt.length > 40 ? livePrompt.slice(0, 40) + '…' : livePrompt) : 'project'}"</strong>
              </span>
              <span style={{ marginLeft: 'auto', color: '#818cf8', fontWeight: 500 }}>
                View Live Progress →
              </span>
            </div>
          )}

          <h1 className="empty-title">o5 Shape</h1>
          <p className="empty-sub">Describe a 3D environment to generate</p>

          {attachments.length > 0 && (
            <div className="attachments-row">
              {attachments.map((att, i) => {
                const filePath = att.path || ''
                const name = att.name || filePath.split(/[\\/]/).pop() || 'Attachment'
                const previewUrl = att.previewUrl
                const isImg = att.type === 'image' || isImageFile(filePath) || isImageFile(name)
                const isVid = att.type === 'video' || isVideoFile(filePath) || isVideoFile(name)
                const mediaSrc = previewUrl || ((isImg || isVid) && filePath ? resolveMediaSrc(filePath) : null)

                return (
                  <div key={i} className={`attachment-chip ${isImg || isVid ? 'has-thumb' : ''}`}>
                    {isImg && mediaSrc ? (
                      <div
                        className="attachment-chip-thumb-wrap"
                        onClick={(e) => {
                          e.stopPropagation()
                          setLightboxMedia({ src: mediaSrc, type: 'image', name })
                        }}
                        title={`Click to preview ${name}`}
                      >
                        <img src={mediaSrc} alt="" className="attachment-chip-thumb" />
                      </div>
                    ) : isVid && mediaSrc ? (
                      <div
                        className="attachment-chip-thumb-wrap is-video"
                        onClick={(e) => {
                          e.stopPropagation()
                          setLightboxMedia({ src: mediaSrc, type: 'video', name })
                        }}
                        title={`Click to play video: ${name}`}
                      >
                        <video src={mediaSrc} className="attachment-chip-thumb" preload="metadata" muted />
                        <div className="attachment-chip-play-badge">▶</div>
                      </div>
                    ) : (
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.6, flexShrink: 0 }}>
                        <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                      </svg>
                    )}
                    <span className="attachment-name" title={filePath}>{name}</span>
                    <button className="attachment-remove" onClick={() => removeAttachment(i)} title="Remove attachment">×</button>
                  </div>
                )
              })}
            </div>
          )}

          {serviceStatus && !serviceStatus.enabled && (
            <div className="service-status-banner">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="service-status-icon">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <span className="service-status-msg">
                {serviceStatus.message || 'Generation service is currently offline for maintenance.'}
              </span>
            </div>
          )}

          <div
            className={`prompt-input-box ${isDragging ? 'is-dragging' : ''} ${serviceStatus && !serviceStatus.enabled ? 'service-disabled' : ''}`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept="image/*,video/*,.gltf,.glb,.obj,.fbx"
              style={{ display: 'none' }}
              onChange={handleFileSelect}
            />
            <button className="prompt-action-btn" onClick={handleAttach} title="Attach files (or drag & drop / paste)">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
            <textarea
              ref={inputRef}
              className="prompt-input"
              placeholder={
                serviceStatus && !serviceStatus.enabled
                  ? "Service is currently offline for maintenance..."
                  : !backendReady
                  ? "Starting up..."
                  : isGenerating
                  ? "Generation in progress..."
                  : "A medieval castle on a floating island with waterfalls..."
              }
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              onKeyDown={handleKeyDown}
              onPaste={handlePaste}
              disabled={!backendReady || isGenerating || (serviceStatus && !serviceStatus.enabled)}
              rows={1}
            />
            <button
              className="prompt-action-btn send-btn"
              onClick={handleSubmit}
              disabled={!backendReady || !promptText.trim() || isGenerating || (serviceStatus && !serviceStatus.enabled)}
              title={
                serviceStatus && !serviceStatus.enabled
                  ? "Generation service is disabled"
                  : !backendReady
                  ? "Connecting to backend..."
                  : isGenerating
                  ? "A build is currently running"
                  : "Generate"
              }
            >
              {!backendReady ? (
                <div className="generating-spinner" style={{ width: '13px', height: '13px' }} />
              ) : (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="12" y1="19" x2="12" y2="5" />
                  <polyline points="5 12 12 5 19 12" />
                </svg>
              )}
            </button>
          </div>

          <div className="starters-pills-row">
            {STARTER_PROMPTS.map((starter) => (
              <div key={starter.id} className="starter-pill-wrapper">
                <button
                  type="button"
                  className="starter-pill"
                  onClick={() => handleSelectStarter(starter)}
                  disabled={!backendReady || isGenerating}
                >
                  <img src={starter.image} alt="" className="starter-pill-thumb" />
                  <span className="starter-pill-label">{starter.label}</span>
                </button>
                <div className="starter-hover-popover">
                  <div className="starter-popover-media">
                    <img src={starter.image} alt="" className="starter-popover-img" />
                  </div>
                  <p className="starter-popover-text">{starter.prompt}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <MediaLightboxModal media={lightboxMedia} onClose={() => setLightboxMedia(null)} />
      </div>
    )
  }

  // ── STATE 2: Generating Active Project ─────────────────────────────

  if (isGenerating && (!generatingSlug || selectedSlug === generatingSlug)) {
    const latest = liveLog.length > 0 ? liveLog[liveLog.length - 1] : null
    const latestFormatted = latest ? formatActivity(latest) : null
    const pendingStepNote = latestFormatted?.label ? `Next after ${latestFormatted.label}` : 'Next after current step'
    const currentProjectPath = liveProjectPath || selectedProject?.path

    return (
      <div className="project-view chat-layout" ref={containerRef} onScroll={handleScroll}>
        <header className="chat-sticky-header">
          <div className="chat-header-inner">
            <PromptDisplay
              prompt={livePrompt || '...'}
              files={liveFiles && liveFiles.length > 0 ? liveFiles : attachments}
              projectPath={currentProjectPath}
              onOpenMedia={setLightboxMedia}
            />

            <div className="generating-meta" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
              <div className="status-tuple">
                <div className="generating-spinner" />
                <span className="tuple-label">
                  {isCancelling ? 'Stopping' : latestFormatted ? latestFormatted.label : 'Generating'}
                </span>
                {!isCancelling && latestFormatted?.detail && (
                  <span
                    className={`tuple-detail${latest.type === 'tool' ? '' : ' prose'}`}
                    title={latestFormatted.detail}
                  >
                    {latestFormatted.detail}
                  </span>
                )}
                <LiveTimer startTime={generatingStartTime} isGenerating={isGenerating} />
                <button
                  className="stop-btn"
                  onClick={onCancel}
                  disabled={isCancelling}
                  title="Stop generation"
                >
                  <svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor">
                    <rect x="5" y="5" width="14" height="14" rx="2" />
                  </svg>
                  {isCancelling ? 'Stopping…' : 'Stop'}
                </button>
              </div>

              {(liveBlendPath || liveGlbPath) && (
                <button
                  className="explore-btn"
                  onClick={() => onExplore({ slug: generatingSlug || selectedSlug, blend_path: liveBlendPath, glb_path: liveGlbPath, prompt: livePrompt })}
                  title="Walk through the live environment with real-time rendering on demand"
                >
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <polygon points="5 3 19 12 5 21 5 3" />
                  </svg>
                  Explore Environment
                </button>
              )}
            </div>
          </div>

          {liveLog.length > 0 && (
            <div className="chat-pinned-pill-bar">
              <div className="chat-pinned-pill-inner">
                <button
                  className={`log-toggle-pill ${logExpanded ? 'expanded' : ''}`}
                  onClick={() => setLogExpanded(!logExpanded)}
                  title={logExpanded ? 'Hide activity log' : 'Show activity log'}
                >
                  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="log-toggle-chevron">
                    <polyline points="6 9 12 15 18 9" />
                  </svg>
                  <span>{logExpanded ? 'Hide Activity' : `${liveLog.length} ${liveLog.length === 1 ? 'Activity' : 'Activities'}`}</span>
                </button>
              </div>
            </div>
          )}
        </header>

        <div className="chat-timeline-area">
          <div className="chat-timeline-inner">
            {logExpanded && (
              <ActivityLog
                entries={liveLog}
                endRef={logEndRef}
                onOpenImage={(img) => setLightboxMedia({ src: img, type: 'image' })}
                projectPath={currentProjectPath}
                project={selectedProject}
              />
            )}
          </div>
        </div>

        <footer className="chat-bottom-dock">
          {showScrollBottom && (
            <button
              type="button"
              className="scroll-bottom-fab"
              onClick={scrollToBottom}
              title="Scroll to bottom"
              aria-label="Scroll to bottom"
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>
          )}
          {pendingInstruction && (
            <div className="dock-pending-instruction">
              <span className="pending-label">Pending Instruction:</span>
              <span className="pending-text">"{pendingInstruction}"</span>
              <span className="pending-note">{pendingStepNote}</span>
            </div>
          )}
          <div className="chat-dock-inner">
            <textarea
              ref={steeringTextareaRef}
              rows={1}
              className="chat-dock-input"
              placeholder={isCancelling ? "Generation is stopping..." : "Give instructions while generating..."}
              value={liveSteeringText}
              disabled={isCancelling}
              onChange={(e) => {
                setLiveSteeringText(e.target.value)
                handleAutoResize(e)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  if (liveSteeringText.trim() && !isCancelling) {
                    const text = liveSteeringText.trim()
                    onSendGuidance?.(text)
                    setLiveSteeringText('')
                    setPendingInstruction(text)
                    if (steeringTextareaRef.current) {
                      steeringTextareaRef.current.style.height = 'auto'
                    }
                  }
                }
              }}
            />
            <button
              type="button"
              className="chat-dock-send-btn"
              disabled={!liveSteeringText.trim() || isCancelling}
              onClick={() => {
                if (liveSteeringText.trim() && !isCancelling) {
                  const text = liveSteeringText.trim()
                  onSendGuidance?.(text)
                  setLiveSteeringText('')
                  setPendingInstruction(text)
                  if (steeringTextareaRef.current) {
                    steeringTextareaRef.current.style.height = 'auto'
                  }
                }
              }}
              title="Send guidance"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <line x1="12" y1="19" x2="12" y2="5" />
                <polyline points="5 12 12 5 19 12" />
              </svg>
            </button>
          </div>
        </footer>

        <MediaLightboxModal media={lightboxMedia} onClose={() => setLightboxMedia(null)} />
      </div>
    )
  }

  // ── STATE 3: Completed / Saved Project ────────────────────────────

  const project = selectedProject
  const prompt = project?.prompt || ''
  const log = savedLog
  const status = project?.status || 'unknown'
  const errorMessage = project?.error || ''

  const isLiveSelected = selectedSlug === generatingSlug
  const hasBlend = Boolean(project?.has_blend || (isLiveSelected && liveBlendPath))
  const blendPath = (hasBlend && project?.blend_path) || (isLiveSelected ? liveBlendPath : null)
  const hasGlb = Boolean(project?.has_glb || (isLiveSelected && liveGlbPath))
  const glbPath = (hasGlb && project?.glb_path) || (isLiveSelected ? liveGlbPath : null)

  const resolvedStatus = (!isGenerating && status === 'generating') ? 'interrupted' : status
  const statusText = {
    complete: 'Complete',
    stopped: 'Stopped',
    cancelled: 'Stopped',
    interrupted: 'Interrupted',
    generating: 'Interrupted',
    error: 'Incomplete',
    failed: 'Incomplete',
  }[resolvedStatus] || resolvedStatus

  // Calculate duration
  const durationSec = extractProjectDuration(project)
  const duration = durationSec > 0 ? formatDuration(durationSec) : ''

  return (
    <div className="project-view chat-layout" ref={containerRef} onScroll={handleScroll}>
      {isGenerating && generatingSlug && selectedSlug !== generatingSlug && (
        <div
          className="background-generating-banner"
          onClick={() => onSelectProject?.({ slug: generatingSlug })}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            padding: '10px 16px',
            margin: '16px auto 0',
            maxWidth: '1040px',
            width: 'calc(100% - 104px)',
            background: 'rgba(99, 102, 241, 0.12)',
            border: '1px solid rgba(99, 102, 241, 0.3)',
            borderRadius: '8px',
            cursor: 'pointer',
            fontSize: '13px',
            color: '#e0e7ff',
          }}
          title="Click to view live generation progress"
        >
          <div className="generating-spinner" style={{ width: '12px', height: '12px' }} />
          <span>
            Generation running in background for <strong>"{livePrompt ? (livePrompt.length > 50 ? livePrompt.slice(0, 50) + '…' : livePrompt) : 'project'}"</strong>
          </span>
          <span style={{ marginLeft: 'auto', color: '#818cf8', fontWeight: 500 }}>
            View Live Progress →
          </span>
        </div>
      )}

      {!project ? (
        <div className="skeleton-chat-layout">
          <header className="chat-sticky-header">
            <div className="chat-header-inner">
              <div className="skeleton-abstract-prompt">
                <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '68%', height: '18px' }} />
                <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '42%', height: '18px', marginTop: '8px' }} />
              </div>
              <div className="skeleton-abstract-meta">
                <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '110px', height: '14px', borderRadius: '4px' }} />
              </div>
            </div>
          </header>

          <div className="chat-timeline-area">
            <div className="chat-timeline-inner skeleton-abstract-timeline">
              <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '45%', height: '13px' }} />
              <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '70%', height: '13px' }} />
              <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '32%', height: '13px' }} />
              <div className="skeleton-shimmer skeleton-abstract-line" style={{ width: '55%', height: '13px' }} />
            </div>
          </div>
        </div>
      ) : (
        <>
          <header className="chat-sticky-header">
            <div className="chat-header-inner">
              <PromptDisplay
                prompt={prompt}
                files={project?.files || []}
                projectPath={project?.path}
                onOpenMedia={setLightboxMedia}
              />

              <div className="project-meta" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
                <div className="status-tuple">
                  <span className={`tuple-badge ${resolvedStatus}`}>{statusText}</span>
                  {log.length > 0 && (
                    <span className="tuple-item">{log.length} logs</span>
                  )}
                  {duration && (
                    <span className="tuple-item">{duration}</span>
                  )}
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginLeft: 'auto' }}>
                  {hasBlend && blendPath && (
                    <button
                      className="explore-btn"
                      onClick={() => onExplore(project || { slug: selectedSlug, blend_path: blendPath, prompt })}
                      title="Walk through the live environment with real-time rendering on demand"
                    >
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polygon points="5 3 19 12 5 21 5 3" />
                      </svg>
                      Explore Environment
                    </button>
                  )}

                  {!hasBlend && hasGlb && glbPath && (
                    <button
                      className="explore-btn"
                      onClick={() => onExplore(glbPath)}
                      title="Explore 3D WebGL preview"
                    >
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polygon points="5 3 19 12 5 21 5 3" />
                      </svg>
                      Explore 3D Preview
                    </button>
                  )}
                </div>
              </div>
            </div>

            {log.length > 0 && (
              <div className="chat-pinned-pill-bar">
                <div className="chat-pinned-pill-inner">
                  <button
                    className={`log-toggle-pill ${logExpanded ? 'expanded' : ''}`}
                    onClick={() => setLogExpanded(!logExpanded)}
                    title={logExpanded ? 'Hide activity log' : 'Show activity log'}
                  >
                    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="log-toggle-chevron">
                      <polyline points="6 9 12 15 18 9" />
                    </svg>
                    <span>{logExpanded ? 'Hide Activity' : `Activity Log (${log.length})`}</span>
                  </button>
                </div>
              </div>
            )}
          </header>

          <div className="chat-timeline-area">
            <div className="chat-timeline-inner">
              {errorMessage && (
                <div className="project-notices">
                  <div className="project-notice error">{errorMessage}</div>
                </div>
              )}

              {logExpanded && log.length > 0 && (
                <ActivityLog
                  entries={log}
                  onOpenImage={(img) => setLightboxMedia({ src: img, type: 'image' })}
                  projectPath={project?.path || selectedProject?.path}
                  project={project || selectedProject}
                />
              )}

              {!hasBlend && !hasGlb && status !== 'generating' && (
                <div className="no-env-message">
                  {status === 'cancelled' || status === 'stopped'
                    ? 'Generation was stopped before a 3D scene was saved.'
                    : 'Environment generation failed — no 3D output was produced.'}
                </div>
              )}
            </div>
          </div>

          <footer className="chat-bottom-dock">
            {showScrollBottom && (
              <button
                type="button"
                className="scroll-bottom-fab"
                onClick={scrollToBottom}
                title="Scroll to bottom"
                aria-label="Scroll to bottom"
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="6 9 12 15 18 9" />
                </svg>
              </button>
            )}
            <div className={`chat-dock-inner${isGenerating ? ' is-disabled' : ''}`}>
              <textarea
                ref={continueTextareaRef}
                rows={1}
                className="chat-dock-input"
                disabled={isGenerating}
                placeholder={
                  isGenerating
                    ? "Generation in progress on another project..."
                    : status === 'interrupted' || status === 'stopped' || status === 'cancelled'
                    ? "Resume generation, add details, or make changes..."
                    : "Add or change anything in this scene..."
                }
                value={continueText}
                onChange={(e) => {
                  setContinueText(e.target.value)
                  handleAutoResize(e)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    if (isGenerating || !continueText.trim()) return
                    onResumeBuild?.(project.slug, continueText.trim())
                    setContinueText('')
                    if (continueTextareaRef.current) {
                      continueTextareaRef.current.style.height = 'auto'
                    }
                  }
                }}
              />
              <button
                type="button"
                className="chat-dock-continue-btn"
                disabled={isGenerating || !continueText.trim()}
                onClick={() => {
                  if (isGenerating || !continueText.trim()) return
                  onResumeBuild?.(project.slug, continueText.trim())
                  setContinueText('')
                  if (continueTextareaRef.current) {
                    continueTextareaRef.current.style.height = 'auto'
                  }
                }}
                title={isGenerating ? "Generation is currently running in background" : "Continue building scene"}
              >
                <span>Continue</span>
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="9 18 15 12 9 6" />
                </svg>
              </button>
            </div>
          </footer>
        </>
      )}

      <MediaLightboxModal media={lightboxMedia} onClose={() => setLightboxMedia(null)} />
    </div>
  )
}
