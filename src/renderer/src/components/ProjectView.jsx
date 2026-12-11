import React, { useState, useRef, useEffect, useLayoutEffect, useCallback, memo } from 'react'
import ExperimentPage from './o5/ExperimentPage'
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
  // experiment & simulation tools
  create_experiment_design: 'Designing Experiment Contract',
  update_experiment_design: 'Updating Experiment Contract',
  read_experiment_design: 'Reading Experiment Contract',
  run_simulation: 'Running Physics Simulation',
  evaluate_policy: 'Evaluating Simulation Policy',
  train_surrogate: 'Training Surrogate Model',
  predict_surrogate: 'Predicting with Surrogate',
  record_artifact: 'Publishing Deliverable',
  publish_video: 'Rendering Rollout Video',
  log_telemetry: 'Logging Telemetry Data',
  verify_gates: 'Verifying Gate Acceptance',
  audit_deliverables: 'Auditing Deliverables',
  ask_user: 'Requesting User Input',
  // o5 Shape studio workflows & tools
  run_visual_physics: 'Simulating Visual Physics',
  run_experiment: 'Running Simulation Experiment',
  run_script: 'Running Script',
  calc: 'Calculating',
  run_drop_impact: 'Simulating Drop Impact',
  run_seismic_structural: 'Running Seismic Analysis',
  run_domino_cascade: 'Simulating Domino Cascade',
  run_ballistics_trajectory: 'Simulating Trajectory',
  generate_world: 'Generating 3D Environment',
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
  const str = typeof text === 'string' ? text : String(text)
  // Pre-slice to 200 characters before running regex so massive code dumps or tool logs don't stall the UI thread
  const slice = str.length > 200 ? str.slice(0, 200) : str
  // Strip code fences (```python ... ```)
  let clean = slice.replace(/```[a-zA-Z0-9_-]*\n?/g, '').replace(/```/g, '')
  // Strip markdown headers like ### or ##
  clean = clean.replace(/^#+\s*/gm, '')
  // Collapse whitespace
  clean = clean.replace(/\s+/g, ' ').trim()
  return truncate(clean, 65)
}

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
  if (entry.type === 'phase') {
    return { label: entry.phase || 'Stage', detail: cleanLogText(entry.note || entry.text || '') }
  }
  if (entry.type === 'review') {
    return { label: 'Review Audit', detail: cleanLogText(entry.text || '') }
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

  // Shape design tools — show short focus
  if (name.startsWith('design_') || name === 'review_scene') {
    const desc = cleanLogText(args.description || args.focus || args.script || '')
    return { label, detail: truncate(desc, 24) }
  }
  // Reasoning tools — show clean label
  if (name === 'deliberate') {
    return { label: 'Deep Deliberation', detail: '' }
  }
  if (name === 'predict_outcome') {
    return { label: 'Predicting Outcome', detail: '' }
  }
  if (name === 'record_outcome') {
    return { label: 'Recording Experience', detail: '' }
  }
  // Generator reference tools — show kind
  if (name === 'generator_reference') {
    return { label, detail: args.kind ? `Generator: ${args.kind}` : '' }
  }

  if (name === 'run_command' || name === 'run_background') {
    const script = command.match(/([\w.\-]+\.py)/i)
    if (script) return { label: 'Running Script', detail: script[1] }
    return { label, detail: truncate(command, 24) }
  }
  if (name === 'view_image') {
    return { label: 'Inspecting Render', detail: fileName || truncate(args.image_path || '', 24) }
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
    let cleanProjectPath = projectPath.replace(/\\/g, '/').replace(/\/$/, '')
    const cleanImgSrc = imgSrc.replace(/\\/g, '/').replace(/^\.\//, '')
    // If cleanImgSrc already contains experiments/ or chats/, ensure cleanProjectPath is at the project root level
    if ((cleanImgSrc.startsWith('experiments/') || cleanImgSrc.startsWith('chats/')) &&
        (cleanProjectPath.includes('/experiments/') || cleanProjectPath.includes('/chats/'))) {
      cleanProjectPath = cleanProjectPath.replace(/\/(experiments|chats)\/[^/]+$/, '')
    }
    fullPath = `${cleanProjectPath}/${cleanImgSrc}`
  }
  const cleanPath = fullPath.replace(/\\/g, '/')
  const url = `media://local/${encodeURIComponent(cleanPath)}`
  return version ? `${url}?t=${version}` : url
}


function PromptDisplay({ prompt, files = [], projectPath, onOpenMedia }) {
  // Hooks first: returning before them changes the hook count between renders (React "static flag" error)
  const [isExpanded, setIsExpanded] = useState(false)
  const [expandRefs, setExpandRefs] = useState(false)
  if (!prompt) return null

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
  useEffect(() => {
    if (!media) return undefined
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [media, onClose])

  if (!media) return null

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
            key={`pv-row-${entry.callId || entry.call_id || entry.id || idx}-${idx}`}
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

const ExperimentWorkbench = memo(function ExperimentWorkbench({ project, onOpenMedia }) {
  const [activeTab, setActiveTab] = useState('deliverables')

  const contract = project?.contract
  const review = project?.review
  const answer = project?.answer
  const artifacts = project?.artifacts_list || []

  if (!contract && !review && !answer && artifacts.length === 0) {
    return null
  }

  return (
    <div className="experiment-workbench">
      <div className="workbench-tabs">
        <button
          type="button"
          className={`workbench-tab ${activeTab === 'deliverables' ? 'active' : ''}`}
          onClick={() => setActiveTab('deliverables')}
        >
          Deliverables ({artifacts.length})
        </button>
        {contract && (
          <button
            type="button"
            className={`workbench-tab ${activeTab === 'contract' ? 'active' : ''}`}
            onClick={() => setActiveTab('contract')}
          >
            Contract
          </button>
        )}
        {review && (
          <button
            type="button"
            className={`workbench-tab ${activeTab === 'review' ? 'active' : ''}`}
            onClick={() => setActiveTab('review')}
          >
            Review Audit
          </button>
        )}
      </div>

      <div className="workbench-tab-content">
        {activeTab === 'deliverables' && (
          <div className="workbench-deliverables-view">
            {answer && (
              <div className="workbench-answer-card">
                <div className="answer-card-header">
                  <span className="answer-badge">Final Answer</span>
                  <span className="answer-status">{answer.status || 'Verified'}</span>
                </div>
                <div className="answer-card-body">
                  <pre className="answer-json-view">{JSON.stringify(answer, null, 2)}</pre>
                </div>
              </div>
            )}

            {artifacts.length > 0 ? (
              <div className="workbench-artifacts-grid">
                {artifacts.map((art, idx) => {
                  const isImg = isImageFile(art.name)
                  const isVid = isVideoFile(art.name)
                  const mediaSrc = resolveMediaSrc(art.path)

                  return (
                    <div
                      key={`pv-art-${art.name || idx}-${idx}`}
                      className="workbench-artifact-card"
                      onClick={() => (isImg || isVid) && onOpenMedia?.({ src: mediaSrc, type: isVid ? 'video' : 'image', name: art.name })}
                      title={art.name}
                    >
                      {isImg ? (
                        <div className="artifact-media-wrap">
                          <img src={mediaSrc} alt={art.name} loading="lazy" />
                        </div>
                      ) : isVid ? (
                        <div className="artifact-media-wrap video-wrap">
                          <video src={mediaSrc} preload="metadata" muted />
                          <div className="video-play-icon">▶</div>
                        </div>
                      ) : (
                        <div className="artifact-file-wrap">
                          <span className="artifact-ext">{art.ext ? art.ext.replace('.', '').toUpperCase() : 'FILE'}</span>
                        </div>
                      )}
                      <div className="artifact-card-footer">
                        <span className="artifact-name" title={art.name}>{art.name}</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="workbench-empty-note" style={{ color: 'var(--text-muted)', fontSize: '13px' }}>
                No deliverables recorded for this experiment.
              </div>
            )}
          </div>
        )}

        {activeTab === 'contract' && (
          <div className="workbench-markdown-view">
            <pre className="markdown-plain-view">{contract}</pre>
          </div>
        )}

        {activeTab === 'review' && (
          <div className="workbench-markdown-view">
            <pre className="markdown-plain-view">{review}</pre>
          </div>
        )}
      </div>
    </div>
  )
})


// ── Main Component ─────────────────────────────────────────────────────

export default function ProjectView({
  projects = [],
  openChat,
  selectedProject, // fallback
  targetProject,
  activeProject, // fallback
  targetProjectSlug,
  activeProjectSlug, // fallback
  activeChatId,
  loadingChatId,
  generatingSlug,
  generatingChatId,
  generatingStartTime,
  isGenerating,
  isCancelling,
  liveLog,
  liveText,
  livePrompt,
  liveFiles = [],
  liveProjectPath,
  liveExperimentPath,
  liveArtifacts = [],
  liveGlbPath,
  liveBlendPath,
  backendReady,
  serviceStatus,
  onGenerate,
  onCancel,
  onExplore,
  onRenameProject,
  onDeleteProject,
  onOpenProject,
  onSelectProject, // fallback
  onSetTargetProject,
  onSelectProjectContext, // fallback
  onCloseChat,
  onBack, // fallback
  onStartNewProject,
  onNewProject, // fallback
  onSelectFolder,
  onSendGuidance,
  onCancelGuidance,
  onResumeBuild,
  onOpenBackgroundRun,
}) {
  // Unified intuitive variables
  const currentChat = openChat || selectedProject || null
  const currentTarget = targetProject || activeProject || null
  const currentTargetSlug = targetProjectSlug || activeProjectSlug || null
  const targetProjectName = currentTarget?.name || currentTarget?.prompt || (currentTargetSlug ? currentTargetSlug.split('__')[0].replace(/_/g, ' ') : '')

  const handleSetTarget = onSetTargetProject || onSelectProjectContext
  const handleOpenProj = onOpenProject || onSelectProject
  const handleStartNew = onSelectFolder || onStartNewProject || onNewProject
  const handleClose = onCloseChat || onBack || onStartNewProject || onNewProject

  const [projectDropdownOpen, setProjectDropdownOpen] = useState(false)
  const projectDropdownRef = useRef(null)

  useEffect(() => {
    if (!projectDropdownOpen) return
    const handleClickOutside = (e) => {
      if (projectDropdownRef.current && !projectDropdownRef.current.contains(e.target)) {
        setProjectDropdownOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [projectDropdownOpen])
  const [promptText, setPromptText] = useState('')
  const [attachments, setAttachments] = useState([])
  const [attachmentError, setAttachmentError] = useState('')
  const [lightboxMedia, setLightboxMedia] = useState(null)
  const [pendingInstruction, setPendingInstruction] = useState(null)
  const inputRef = useRef(null)
  const fileInputRef = useRef(null)
  const attachmentsRef = useRef(attachments)
  attachmentsRef.current = attachments

  const revokeBlobUrl = useCallback((url) => {
    if (typeof url === 'string' && url.startsWith('blob:')) {
      try {
        URL.revokeObjectURL(url)
      } catch {}
    }
  }, [])

  useEffect(() => {
    return () => {
      for (const att of attachmentsRef.current || []) {
        revokeBlobUrl(att?.previewUrl)
      }
    }
  }, [revokeBlobUrl])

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
  const savedLog = currentChat?.log || []

  // Synchronous and robust auto-resize for prompt textarea
  const adjustTextareaHeight = useCallback((el) => {
    if (!el) return
    el.style.height = 'auto'
    const scrollHeight = el.scrollHeight
    const maxHeight = 180
    if (scrollHeight <= maxHeight) {
      el.style.height = `${scrollHeight}px`
      el.style.overflowY = 'hidden'
    } else {
      el.style.height = `${maxHeight}px`
      el.style.overflowY = 'auto'
    }
  }, [])

  useLayoutEffect(() => {
    if (inputRef.current) {
      adjustTextareaHeight(inputRef.current)
    }
  }, [promptText, adjustTextareaHeight])

  useEffect(() => {
    if (!inputRef.current) return
    const ro = new ResizeObserver(() => {
      adjustTextareaHeight(inputRef.current)
    })
    ro.observe(inputRef.current)
    return () => ro.disconnect()
  }, [adjustTextareaHeight])

  const handleSubmit = () => {
    if ((promptText.trim() || attachments.length > 0) && !isGenerating) {
      onGenerate(promptText, attachments, currentTargetSlug)
      setPromptText('')
      setAttachments([])
      setAttachmentError('')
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
    })
    const accessible = resolved.filter((file) => Boolean(file.path))
    for (const file of resolved) {
      if (!file.path && file.previewUrl) URL.revokeObjectURL(file.previewUrl)
    }

    if (accessible.length !== resolved.length) {
      setAttachmentError('Some files could not be accessed from disk. Attach them from a local file or folder.')
    } else if (accessible.length > 0) {
      setAttachmentError('')
    }

    if (accessible.length > 0) {
      setAttachments((prev) => [...prev, ...accessible])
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
    setAttachments((prev) => {
      const removed = prev[idx]
      revokeBlobUrl(removed?.previewUrl)
      return prev.filter((_, i) => i !== idx)
    })
  }

  const handleSelectStarter = async (starter) => {
    setPromptText(starter.prompt)
    setAttachmentError('')
    let diskPath = ''
    if (window.api?.getStarterAssetPath && starter.filename) {
      try {
        diskPath = await window.api.getStarterAssetPath(starter.filename)
      } catch (err) {
        console.warn('[ProjectView] Could not resolve starter asset path:', err)
      }
    }
    if (starter.filename && !diskPath) {
      setAttachmentError('The starter reference image could not be accessed from disk.')
    }
    setAttachments([{
      name: starter.name || starter.filename,
      path: diskPath,
      previewUrl: starter.image,
      type: 'image'
    }])
    requestAnimationFrame(() => {
      if (inputRef.current) {
        inputRef.current.focus()
        adjustTextareaHeight(inputRef.current)
      }
    })
  }

  // ── STATE 0: Experiment Loading (Minimalist circle) ───────────────

  const isViewingActiveGeneratingExp = Boolean(
    isGenerating &&
    (
      (!currentChat && !generatingSlug && !currentTargetSlug) ||
      (
        generatingSlug &&
        currentTargetSlug === generatingSlug &&
        (
          (!currentChat && (
            activeChatId === generatingChatId ||
            generatingChatId === null ||
            (generatingChatId === 'world_setup' && String(activeChatId || '').startsWith('exp_')) ||
            (activeChatId === 'world_setup' && String(generatingChatId || '').startsWith('exp_'))
          )) ||
          (currentChat && (
            !generatingChatId ||
            currentChat.experiment_id === generatingChatId ||
            currentChat.chat_id === generatingChatId ||
            currentChat.id === generatingChatId ||
            (generatingChatId === 'world_setup' && String(currentChat.experiment_id || currentChat.id || '').startsWith('exp_')) ||
            (String(currentChat.experiment_id || currentChat.id || '') === 'world_setup' && String(generatingChatId || '').startsWith('exp_'))
          ))
        )
      )
    )
  )

  const isLoadingExperiment = Boolean(
    (loadingChatId || (!currentChat && activeChatId && activeChatId !== generatingChatId)) &&
    !isViewingActiveGeneratingExp
  )

  if (isLoadingExperiment) {
    return (
      <div className="project-view experiment-loading-view" aria-busy="true" aria-label="Loading experiment">
        <div className="minimal-spinner" />
      </div>
    )
  }

  // ── STATE 1: Home / New Prompt ────────────────────────────────────

  if (!currentChat && !isViewingActiveGeneratingExp) {
    return (
      <div className="project-view empty-state">
        <div className="empty-content">
          {isGenerating && generatingSlug && (
            <div
              className="background-generating-banner"
              onClick={() => {
                if (onOpenBackgroundRun) onOpenBackgroundRun()
                else handleOpenProj?.({ slug: generatingSlug })
              }}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '12px',
                padding: '10px 16px',
                marginBottom: '20px',
                background: 'rgba(255, 255, 255, 0.05)',
                border: '1px solid rgba(255, 255, 255, 0.1)',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '13px',
                color: '#eceae6',
                width: '100%',
                maxWidth: '680px',
              }}
              title="Click to view live generation progress"
            >
              <div className="generating-spinner" style={{ width: '12px', height: '12px' }} />
              <span>
                Generation running in background for <strong>"{livePrompt ? (livePrompt.length > 40 ? livePrompt.slice(0, 40) + '…' : livePrompt) : 'project'}"</strong>
              </span>
              <span style={{ marginLeft: 'auto', color: '#b9b4aa', fontWeight: 500 }}>
                View Live Progress →
              </span>
            </div>
          )}

          <h1 className="empty-title">What should we test?</h1>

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
          {attachmentError && (
            <div role="status" style={{ color: '#f0b997', fontSize: 12, marginTop: 8 }}>
              {attachmentError}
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

          <div className="input-project-bar input-context-bar" ref={projectDropdownRef}>
            <button
              type="button"
              className={`input-project-pill input-context-pill project-selector-pill ${projectDropdownOpen ? 'active' : ''}`}
              onClick={() => setProjectDropdownOpen((v) => !v)}
              title="Switch or create project"
            >
              <svg className="context-pill-icon" width="13" height="13" viewBox="0 0 24 24" fill="none">
                <path d="M4.5 4h5.086a1 1 0 0 1 .707.293L11.707 5.707A1 1 0 0 0 12.414 6H19.5a2.5 2.5 0 0 1 2.5 2.5V10H2V6.5A2.5 2.5 0 0 1 4.5 4z" fill="currentColor" opacity="0.75" />
                <path d="M2.5 10h19a1 1 0 0 1 .97 1.24l-2.25 8.5A1.5 1.5 0 0 1 18.76 21H5.24a1.5 1.5 0 0 1-1.46-1.26L1.53 11.24A1 1 0 0 1 2.5 10z" fill="currentColor" />
              </svg>
              <span className="context-pill-text">
                {targetProjectName || 'New project'}
              </span>
              <svg className="context-pill-chevron" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="6 9 12 15 18 9" />
              </svg>
            </button>

            <div className="input-project-pill input-context-pill static-pill">
              <svg className="context-pill-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="2" y="3" width="20" height="14" rx="2" ry="2" />
                <line x1="2" y1="20" x2="22" y2="20" />
              </svg>
              <span className="context-pill-text">Local</span>
            </div>

            {currentTarget?.has_blend && (
              <button
                type="button"
                className="input-project-pill input-context-pill explore-world-pill"
                onClick={() => onExplore({ ...currentTarget, slug: currentTarget?.slug || currentTargetSlug, project_slug: currentTarget?.project_slug || currentTargetSlug, blend_path: currentTarget?.blend_path || currentTarget?.chats?.[0]?.blend_path || null, glb_path: currentTarget?.glb_path || currentTarget?.chats?.[0]?.glb_path || (currentTarget?.scene_path?.endsWith('.glb') ? currentTarget.scene_path : null) })}
                title="Explore this 3D world"
              >
                <svg className="context-pill-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M4.5 4.5l15 6.5-6.3 2.2L11 19.5z" />
                </svg>
                <span>Explore World</span>
              </button>
            )}

            {projectDropdownOpen && (
              <div className="project-dropdown-menu">
                <div className="project-dropdown-header">Projects</div>
                <div className="project-dropdown-list">
                  <div
                    className={`project-dropdown-item ${!currentTargetSlug ? 'selected' : ''}`}
                    onClick={() => {
                      if (handleSetTarget) {
                        handleSetTarget(null)
                      }
                      setProjectDropdownOpen(false)
                    }}
                  >
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" opacity="0.75">
                      <line x1="12" y1="5" x2="12" y2="19" />
                      <line x1="5" y1="12" x2="19" y2="12" />
                    </svg>
                    <span className="dropdown-item-title">New project</span>
                    {!currentTargetSlug && (
                      <svg className="dropdown-check" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    )}
                  </div>
                  {!backendReady ? (
                    <div className="project-dropdown-loading">
                      <div className="sidebar-section-spinner" />
                      <span>Loading projects...</span>
                    </div>
                  ) : (!projects || projects.length === 0) ? (
                    <div className="project-dropdown-empty">No projects yet</div>
                  ) : (
                    projects.map((p, pIdx) => {
                      const isCur = p.slug === currentTargetSlug
                      const pName = p.name || p.prompt || p.slug
                      return (
                        <div
                          key={p.slug}
                          className={`project-dropdown-item ${isCur ? 'selected' : ''}`}
                          onClick={() => {
                            if (handleSetTarget) {
                              handleSetTarget(p)
                            } else {
                              handleOpenProj(p)
                            }
                            setProjectDropdownOpen(false)
                          }}
                        >
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" opacity="0.7">
                            <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
                          </svg>
                          <span className="dropdown-item-title" title={pName}>{pName}</span>
                          {isCur && (
                            <svg className="dropdown-check" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                              <polyline points="20 6 9 17 4 12" />
                            </svg>
                          )}
                        </div>
                      )
                    })
                  )}
                </div>
                <div className="project-dropdown-divider" />
                <button
                  type="button"
                  className="project-dropdown-action"
                  onClick={() => {
                    setProjectDropdownOpen(false)
                    handleStartNew?.()
                  }}
                >
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
                    <line x1="12" y1="11" x2="12" y2="17" />
                    <line x1="9" y1="14" x2="15" y2="14" />
                  </svg>
                  <span>Select folder for new project...</span>
                </button>
              </div>
            )}
          </div>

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
            <button className="prompt-action-btn attach-btn" onClick={handleAttach} title="Attach files or reference images (or drag & drop / paste)">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.7" strokeLinecap="round">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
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
                  : "Ask o5 Shape..."
              }
              value={promptText}
              onChange={(e) => {
                setPromptText(e.target.value)
                adjustTextareaHeight(e.target)
              }}
              onKeyDown={handleKeyDown}
              onPaste={(e) => {
                handlePaste(e)
                setTimeout(() => {
                  if (inputRef.current) adjustTextareaHeight(inputRef.current)
                }, 0)
              }}
              disabled={!backendReady || isGenerating || (serviceStatus && !serviceStatus.enabled)}
              rows={1}
            />
            <button
              className={`prompt-action-btn send-btn ${promptText.trim() || attachments.length ? 'has-text' : ''}`}
              onClick={handleSubmit}
              disabled={!backendReady || (!promptText.trim() && attachments.length === 0) || isGenerating || (serviceStatus && !serviceStatus.enabled)}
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
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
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

  // ── STATE 2: Active experiment ─────────────────────────────────────

  if (isViewingActiveGeneratingExp) {
    const isResumedRun = Boolean(
      currentChat &&
      (
        !generatingChatId ||
        currentChat.experiment_id === generatingChatId ||
        currentChat.chat_id === generatingChatId ||
        currentChat.id === generatingChatId
      )
    )
    const currentProjectName = currentTarget?.slug || currentTargetSlug || currentTarget?.name || activeProject?.slug || activeProject?.name || 'Project'
    const activeExpId = generatingChatId || activeChatId || currentChat?.experiment_id || currentChat?.id
    const resolvedProjPath = liveProjectPath || currentChat?.project_path || currentTarget?.path || currentChat?.path || null
    const resolvedExpPath = (
      liveExperimentPath ||
      (isResumedRun ? currentChat?.experiment_path : null) ||
      (activeExpId && activeExpId !== 'world_setup' && resolvedProjPath
        ? `${String(resolvedProjPath).replace(/\\/g, '/').replace(/\/$/, '')}/experiments/${activeExpId}`
        : resolvedProjPath)
    )
    const activeArtifactsList = (Array.isArray(liveArtifacts) && liveArtifacts.length > 0)
      ? liveArtifacts
      : (isResumedRun && Array.isArray(currentChat?.artifacts_list) ? currentChat.artifacts_list : [])
    const activeArtifactsNames = activeArtifactsList.length > 0
      ? activeArtifactsList.map((a) => a.name).filter(Boolean)
      : (isResumedRun && Array.isArray(currentChat?.artifacts) ? currentChat.artifacts : [])

    const activeExpProject = {
      ...(isResumedRun ? currentChat : {}),
      experiment_id: activeExpId,
      chat_id: activeExpId,
      id: activeExpId,
      slug: currentTargetSlug,
      project_slug: currentTargetSlug,
      name: currentChat?.name || currentProjectName,
      world_name: currentChat?.world_name || currentTarget?.world_name || currentTarget?.name || currentProjectName,
      has_world: Boolean(
        currentChat?.has_world ||
        currentTarget?.has_world ||
        currentChat?.has_scene ||
        currentTarget?.has_scene ||
        currentChat?.has_blend ||
        currentTarget?.has_blend ||
        currentChat?.scene_path ||
        currentTarget?.scene_path ||
        currentChat?.blend_path ||
        currentTarget?.blend_path ||
        liveBlendPath
      ),
      has_scene: Boolean(currentChat?.has_scene || currentTarget?.has_scene || currentChat?.scene_path || currentTarget?.scene_path),
      scene_path: currentChat?.scene_path || currentTarget?.scene_path || null,
      has_blend: Boolean(liveBlendPath || currentChat?.has_blend || currentTarget?.has_blend || currentChat?.blend_path || currentTarget?.blend_path),
      blend_path: liveBlendPath || currentChat?.blend_path || currentTarget?.blend_path || null,
      has_glb: Boolean(liveGlbPath || currentChat?.has_glb || currentTarget?.has_glb || currentTarget?.glb_path || currentTarget?.glb_path),
      glb_path: liveGlbPath || currentChat?.glb_path || currentTarget?.glb_path || null,
      experiment_path: resolvedExpPath,
      path: resolvedProjPath,
      project_path: resolvedProjPath,
      artifacts_list: activeArtifactsList,
      artifacts: activeArtifactsNames,
    }
    const currentProjectPath = liveProjectPath || activeExpProject?.project_path || currentTarget?.path || activeExpProject?.path

    return (
      <>
        <ExperimentPage
          mode="running"
          project={activeExpProject}
          projectName={currentProjectName}
          prompt={isResumedRun ? (activeExpProject?.prompt || activeExpProject?.title || livePrompt || '') : (livePrompt || activeExpProject?.prompt || activeExpProject?.title || '')}
          livePrompt={livePrompt}
          files={liveFiles?.length ? liveFiles : (activeExpProject?.files || [])}
          liveAttachments={liveFiles || []}
          projectPath={currentProjectPath}
          status="generating"
          duration={extractProjectDuration(activeExpProject) > 0 ? formatDuration(extractProjectDuration(activeExpProject)) : ''}
          isCancelling={isCancelling}
          liveLog={liveLog}
          savedLog={isResumedRun ? savedLog : []}
          liveText={liveText}
          generatingStartTime={generatingStartTime}
          formatActivity={formatActivity}
          resolveMediaSrc={resolveMediaSrc}
          hasBlend={Boolean(liveBlendPath || activeExpProject?.has_blend || currentTarget?.has_blend || currentTarget?.blend_path)}
          blendPath={liveBlendPath || activeExpProject?.blend_path || currentTarget?.blend_path || null}
          hasGlb={Boolean(liveGlbPath || activeExpProject?.has_glb || currentTarget?.has_glb || currentTarget?.glb_path)}
          glbPath={liveGlbPath || activeExpProject?.glb_path || currentTarget?.glb_path || null}
          onBack={handleClose}
          onCancel={onCancel}
          onExplore={(target) => onExplore(target && typeof target === 'object' ? target : {
            slug: generatingSlug || currentTargetSlug,
            project_slug: generatingSlug || currentTargetSlug,
            blend_path: target || liveBlendPath || currentTarget?.blend_path,
            glb_path: target || liveGlbPath || currentTarget?.glb_path,
            prompt: livePrompt,
          })}
          onOpenMedia={setLightboxMedia}
          onSendGuidance={onSendGuidance}
          onCancelGuidance={onCancelGuidance}
          onResumeBuild={onResumeBuild}
          onGenerate={(text, files, explicitSlug, explicitExpId) => onGenerate?.(text, files, explicitSlug || currentTargetSlug || generatingSlug, explicitExpId || generatingChatId || activeChatId)}
          pendingInstruction={pendingInstruction}
          setPendingInstruction={setPendingInstruction}
        />
        <MediaLightboxModal media={lightboxMedia} onClose={() => setLightboxMedia(null)} />
      </>
    )
  }
  const project = currentChat
  const prompt = project?.prompt || ''
  const log = savedLog
  const status = project?.status || 'unknown'
  const errorMessage = project?.error || ''

  const isLiveSelected = currentTargetSlug === generatingSlug
  const hasBlend = Boolean(project?.has_blend || currentTarget?.has_blend || (isLiveSelected && liveBlendPath))
  const blendPath = (hasBlend && (project?.blend_path || currentTarget?.blend_path || project?.scene_path || currentTarget?.scene_path)) || (isLiveSelected ? liveBlendPath : null)
  const hasGlb = Boolean(project?.has_glb || currentTarget?.has_glb || (isLiveSelected && liveGlbPath))
  const glbPath = (hasGlb && (project?.glb_path || currentTarget?.glb_path)) || (isLiveSelected ? liveGlbPath : null)

  const resolvedStatus = (!isGenerating && status === 'generating') ? 'interrupted' : status

  // Calculate duration
  const durationSec = extractProjectDuration(project)
  const duration = durationSec > 0 ? formatDuration(durationSec) : ''

  const currentProjectName = currentTarget?.slug || currentTargetSlug || currentTarget?.name || activeProject?.slug || activeProject?.name || 'Project'
  const mergedProject = {
    ...currentTarget,
    ...project,
    name: project?.slug || project?.name || currentProjectName,
    world_name: project?.slug || project?.name || currentProjectName,
    has_world: Boolean(
      project?.has_world ||
      currentTarget?.has_world ||
      project?.has_scene ||
      currentTarget?.has_scene ||
      project?.world_name ||
      currentTarget?.world_name ||
      hasBlend ||
      hasGlb ||
      (project?.artifacts_list || []).some((a) => a.name === 'world.xml' || a.name?.endsWith('.blend') || a.name?.endsWith('.glb'))
    )
  }

  return (
    <>
      <ExperimentPage
        mode="completed"
        project={mergedProject}
        projectName={currentProjectName}
        prompt={prompt || livePrompt || ''}
        files={project?.files || []}
        projectPath={project?.project_path || currentTarget?.path || project?.path}
        status={resolvedStatus}
        errorMessage={errorMessage}
        liveLog={liveLog}
        savedLog={log}
        liveText={liveText}
        livePrompt={livePrompt}
        duration={duration}
        formatActivity={formatActivity}
        resolveMediaSrc={resolveMediaSrc}
        hasBlend={hasBlend}
        blendPath={blendPath}
        hasGlb={hasGlb}
        glbPath={glbPath}
        backgroundGeneration={Boolean(
          isGenerating &&
          generatingSlug &&
          (currentTargetSlug !== generatingSlug || (activeChatId && generatingChatId && activeChatId !== generatingChatId))
        )}
        backgroundPrompt={livePrompt}
        onBack={handleClose}
        onOpenBackgroundRun={() => (onOpenBackgroundRun ? onOpenBackgroundRun() : handleOpenProj?.({ slug: generatingSlug }))}
        onExplore={onExplore}
        onOpenMedia={setLightboxMedia}
        onSendGuidance={onSendGuidance}
        onCancelGuidance={onCancelGuidance}
        onResumeBuild={onResumeBuild}
        onGenerate={(text, files, explicitSlug, explicitExpId) => onGenerate?.(text, files, explicitSlug || currentTargetSlug || project?.slug, explicitExpId || project?.experiment_id || project?.chat_id || project?.id || activeChatId)}
      />
      <MediaLightboxModal media={lightboxMedia} onClose={() => setLightboxMedia(null)} />
    </>
  )
}
