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

export const STEP_CATEGORY_VOCABULARY = {
  read: ['read', 'file', 'files'],
  write: ['wrote', 'file', 'files'],
  sim: ['tested', 'candidate', 'candidates'],
  run: ['ran', 'command', 'commands'],
  make: ['made', 'artifact', 'artifacts'],
  check: ['checked', 'result', 'results'],
  cloud: ['sent', 'job to the cloud', 'jobs to the cloud'],
  tool: ['used', 'tool', 'tools'],
}

const STEP_TOOL_NAMES = {
  'book:info': 'derive_world_prompt',
  'cube:plus': 'generate_world',
  'code:edit': 'build_mjcf',
  'cube:check': 'validate_world',
  'file:arrow': 'blend_to_mujoco',
  'cloud:up': 'submit_cloud_job',
  'cloud:check': 'poll_cloud_job',
  'term:play': 'run_command',
  'cube:down': 'export_model',
  'cube:play': 'run_evaluations',
  'vid:play': 'run_visual_physics',
  'py:play': 'run_script',
  'cube': 'world_setup',
}

export function getStepCategory(key) {
  const t = STEP_TOOL_NAMES[key] || key || ''
  if (/^run_evaluations|evaluate_candidate|drop_test|simulation/.test(t)) return 'sim'
  if (/cloud/.test(t)) return 'cloud'
  if (/^(view_|read_|attach|fetch_|scrape|get_|list_|describe|inspect|search_|find_|derive_)/.test(t)) return 'read'
  if (/^(write_|append|replace_|insert|delete|rename|copy|move|create_|save)/.test(t)) return 'write'
  if (/^(run_|start_|wait_|predict|fit_|screen|acquire|solve|benchmark)/.test(t)) return 'run'
  if (/^(make_|build_|generate_|export_)/.test(t)) return 'make'
  if (/validate|check_|review|verify_gates|audit/.test(t)) return 'check'
  return 'tool'
}

export function getGroupSummary(allSteps) {
  if (!allSteps || !allSteps.length) return 'Activity steps'
  // Thoughts, warnings and errors are notes, not tool calls: do not count them as "tools used".
  const steps = allSteps.filter((s) => !s.isNote)
  if (!steps.length) {
    const warnings = allSteps.filter((s) => s.noteKind === 'warning').length
    const errors = allSteps.filter((s) => s.noteKind === 'error').length
    const guidances = allSteps.filter((s) => s.noteKind === 'user_guidance').length
    if (errors) return errors > 1 ? `${errors} errors` : 'Error'
    if (warnings) return warnings > 1 ? `${warnings} notes` : 'Note'
    if (guidances) return guidances > 1 ? `${guidances} instructions` : 'User instruction'
    return 'Thinking'
  }
  const counts = {}
  const order = []
  steps.forEach((s) => {
    const rawKey = s.tool || s.name || ''
    const c = getStepCategory(rawKey)
    if (!counts[c]) {
      counts[c] = 0
      order.push(c)
    }
    counts[c]++
  })

  order.sort((a, b) => counts[b] - counts[a])
  const parts = order.slice(0, 2).map((c) => {
    const [verb, sing, plur] = STEP_CATEGORY_VOCABULARY[c] || ['used', 'tool', 'tools']
    return `${verb} ${counts[c]} ${counts[c] > 1 ? plur : sing}`
  })

  let text = parts.join(', ')
  if (order.length > 2) {
    const rem = steps.length - (counts[order[0]] + counts[order[1]])
    if (rem > 0) text += ` and ${rem} more`
  }
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : 'Activity steps'
}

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

// every file a world can be kept as (MuJoCo physics, Blender, glTF, 2D image or vector)
const WORLD_FORM_FILES = ['world.xml', 'scene.blend', 'scene.glb', 'world.png', 'world.svg']

export function getArtifactInfo(name = '') {
  const ext = String(name || '').split('.').pop()?.toLowerCase() || ''

  // MuJoCo World Stage Deliverable
  if (name === 'world.xml' || (ext === 'xml' && name.includes('world')) || name === 'scene.blend' || name === 'scene.glb') {
    return {
      category: 'media',
      type: 'world',
      label: 'World Stage',
      extLabel: 'XML',
      color: '#9db89f',
      accentBg: 'rgba(157, 184, 159, 0.12)',
      borderAccent: 'rgba(157, 184, 159, 0.28)',
      isVisual: true,
    }
  }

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

  // 2. Structured answer/results & numeric telemetry
  if (['answer.json', 'results.json', 'summary.json', 'metrics.json'].includes(name) || ext === 'npz') return true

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
    if (name.includes('rollout')) return `Simulation rollout, ${size}`
    if (name.includes('terrain')) return `Terrain navigation, ${size}`
    if (name.includes('nav') || name.includes('maze')) return `Agent navigation, ${size}`
    if (name.includes('showcase')) return `Showcase recording, ${size}`
    return `Simulation video, ${size}`
  }
  if (info?.type === 'image') {
    if (name.includes('stability') || name.includes('comparison')) return `Stability comparison, ${size}`
    if (name.includes('curve') || name.includes('chart')) return `Performance chart, ${size}`
    if (name.includes('poster')) return `Poster, ${size}`
    if (name.includes('filmstrip')) return `Filmstrip, ${size}`
    if (name.includes('frame') || name.includes('render')) return `Camera render, ${size}`
    return `Figure, ${size}`
  }
  if (info?.type === 'html') {
    return 'Interactive 3D replay'
  }
  if (info?.type === '3d') {
    return `3D model mesh, ${size}`
  }
  if (info?.type === 'tabular' || name.endsWith('.csv') || name.endsWith('.tsv')) {
    return `Telemetry data, ${size}`
  }
  if (info?.type === 'document' || name.endsWith('.md')) {
    if (name.includes('report')) return 'Summary and ranking'
    return 'Summary report, MD'
  }
  if (info?.type === 'pdf' || name.endsWith('.pdf')) {
    return `Report document, ${size}`
  }
  if (info?.type === 'python' || name.endsWith('.py')) {
    if (name.includes('rerun') || name.includes('simulation') || name.includes('run')) {
      return 'Simulation script'
    }
    return `Python script, ${size}`
  }
  if (name.endsWith('.json')) {
    if (name.includes('answer')) return 'Structured result'
    return `JSON data, ${size}`
  }
  if (['pptx', 'ppt', 'deck'].some((e) => name.endsWith('.' + e))) {
    return `Results deck, ${size}`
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
            src={src.includes('#') ? src : `${src}#t=0.1`}
            muted
            preload="metadata"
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

  if (info.type === 'world') {
    return (
      <div style={{ width: '100%', height: '100%', background: '#0e0e0e', display: 'grid', placeItems: 'center' }}>
        <svg viewBox="0 0 76 48" style={{ width: '100%', height: '100%', display: 'block' }} aria-hidden="true">
          <g stroke="#4b4943" strokeWidth="1.2" fill="none">
            <line x1="16" y1="36" x2="60" y2="36" />
            <line x1="26" y1="36" x2="26" y2="16" />
            <line x1="50" y1="36" x2="50" y2="16" />
            <line x1="26" y1="16" x2="50" y2="16" />
            <line x1="26" y1="26" x2="50" y2="26" />
          </g>
          <g stroke="#9db89f" strokeWidth="1.4" fill="none">
            <rect x="23" y="14" width="30" height="2" />
          </g>
        </svg>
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
    if (typeof p === 'string' && p.length < 500 && p.trim()) return p
  }
  for (const nested of Object.values(value)) {
    if (typeof nested === 'object' && nested !== null) {
      const p = findArtifactPath(nested, depth + 1)
      if (p) return p
    }
  }
  return ''
}

// Which files each workflow tool is known to write (used only for logs saved before tool results listed what they produced)
const LEGACY_TOOL_MEDIA = [
  [/cinematic_replay/, /cinematic/i],
  [/policy_training/, /untrained_vs_trained|training_curve/i],
  [/route_navigation/, /untrained_vs_trained|training_curve/i],
  [/creature_evolution/, /evolved_vs_default|map_elites|evolution|fitness/i],
  [/visual_physics/, /drive|simulation_preview|animated/i],
]

export function extractMediaFromEntry(entry) {
  if (!entry) return []
  if (Array.isArray(entry.images) && entry.images.length > 0) return entry.images
  if (typeof entry.images === 'string' && entry.images.trim()) return [entry.images.trim()]
  const list = []
  const mediaExts = /\.(png|jpe?g|webp|gif|bmp|svg|mp4|webm|mov|mkv)$/i
  const check = (val) => {
    if (typeof val === 'string' && mediaExts.test(val.split('?')[0]) && !list.includes(val)) {
      list.push(val)
    }
  }
  if (entry.preview && typeof entry.preview === 'string') check(entry.preview)
  if (Array.isArray(entry.files)) entry.files.forEach(check)
  if (entry.args && typeof entry.args === 'object') {
    Object.values(entry.args).forEach((v) => {
      if (typeof v === 'string') check(v)
      else if (Array.isArray(v)) v.forEach(check)
    })
  }
  let result = entry.result_detail || entry.result
  if (typeof result === 'string') {
    try { result = JSON.parse(result) } catch {}
  }
  if (result && typeof result === 'object') {
    if (Array.isArray(result.files)) result.files.forEach(check)
    if (Array.isArray(result.images)) result.images.forEach(check)
    if (Array.isArray(result.previews)) result.previews.forEach(check)
    if (typeof result.preview === 'string') check(result.preview)
    if (typeof result.video === 'string') check(result.video)
    if (typeof result.video_path === 'string') check(result.video_path)
    if (typeof result.path === 'string') check(result.path)
  }
  return list
}

function isScratchOrInternalArtifactPath(rawPath = '') {
  const norm = String(rawPath || '').trim().replace(/\\/g, '/').replace(/^\.\//, '')
  if (!norm) return true
  const lower = norm.toLowerCase()
  if (/^(?:temp|scratch|\.snapshots)(?:\/|$)/.test(lower)) return true
  if (/\/(?:temp|scratch|\.snapshots)\//.test(lower)) return true
  return false
}

const LOG_ARTIFACT_DIR_TOOLS = new Set([
  'record_artifact',
  'publish_video',
  'save_file',
  'make_video_from_images',
  'make_video_from_frames',
  'make_line_chart',
  'make_bar_chart',
  'make_comparison_chart',
  'make_interactive_chart',
  'make_diagram',
  'make_interactive_diagram',
  'make_table_image',
  'build_report_html',
  'build_results_report',
  'run_visual_physics',
])

const LOG_ARTIFACT_TOOLS = new Set([
  'write_file',
  'edit_file',
  'record_artifact',
  'publish_video',
  'save_file',
  'make_video_from_images',
  'make_video_from_frames',
  'make_line_chart',
  'make_bar_chart',
  'make_comparison_chart',
  'make_interactive_chart',
  'make_diagram',
  'make_interactive_diagram',
  'make_table_image',
  'build_report_html',
  'build_results_report',
  'run_visual_physics',
  'run_script',
  'run_evaluations',
  'generate_world_2d',
  'generate_world',
  'build_mjcf',
  'export_model',
])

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

  const expPath = project?.experiment_path ? String(project.experiment_path).replace(/\\/g, '/').replace(/\/$/, '') : ''
  const projPath = (project?.project_path || project?.path) ? String(project.project_path || project.path).replace(/\\/g, '/').replace(/\/$/, '') : ''
  const basePath = expPath || projPath

  const resolveRel = (rawPath, toolName = '') => {
    let pStr = String(rawPath || '')
    if (!pStr) return ''
    if (basePath && !pStr.startsWith('/') && !pStr.includes(':')) {
      const cleanRel = pStr.replace(/^\.\//, '').replace(/^[\/\\]+/, '')
      if (/^(?:experiments|chats)[\/\\]/i.test(cleanRel) && projPath) {
        pStr = `${projPath}/${cleanRel}`
      } else if (/^artifacts[\/\\]/i.test(cleanRel) || LOG_ARTIFACT_DIR_TOOLS.has(toolName)) {
        const cleanSub = cleanRel.replace(/^artifacts[\/\\]/i, '')
        pStr = `${basePath}/artifacts/${cleanSub}`
      } else {
        pStr = `${basePath}/${cleanRel}`
      }
    }
    return pStr
  }

  const fileSource = Array.isArray(project?.artifacts_list) && project.artifacts_list.length > 0
    ? project.artifacts_list
    : Array.isArray(project?.artifacts)
      ? project.artifacts
      : []
  const saved = fileSource.map((artifact) => {
    if (typeof artifact === 'string') {
      const match = detailedMap.get(artifact)
      const resolvedPath = resolveRel(match?.path || artifact, 'save_file')
      return {
        name: artifact.split(/[\\/]/).pop() || 'Deliverable',
        path: resolvedPath,
        relative_path: match?.relative_path || artifact,
        size: match?.size || '',
        mtime_ms: match?.mtime_ms || match?.mtime || undefined,
      }
    }
    const p = resolveRel(artifact.path || artifact.relative_path || artifact.name, '')
    return {
      ...artifact,
      name: artifact.name || artifact.path?.split(/[\\/]/).pop() || 'Deliverable',
      path: p,
      size: artifact.size_human || artifact.size || '',
    }
  })

  const fromLog = []
  ;(liveLog || []).forEach((entry) => {
    const toolName = entry?.name || entry?.tool || ''
    if (['running', 'failed', 'skipped'].includes(entry?.status)) return
    const producedList = Array.isArray(entry?.produced) ? entry.produced : []
    const hasKnownTool = LOG_ARTIFACT_TOOLS.has(toolName)
    if (!hasKnownTool && producedList.length === 0) return

    let result = entry.result_detail || entry.result
    if (typeof result === 'string') {
      try { result = JSON.parse(result) } catch { result = null }
    }
    const mediaList = extractMediaFromEntry(entry)
    const candidates = [
      ...producedList,
      entry.path,
      entry.args?.file_path,
      entry.args?.path,
      entry.args?.save_path,
      entry.args?.output_path,
      entry.args?.artifact_path,
      entry.args?.filename,
      entry.args?.name,
      ...(mediaList.length > 0 ? mediaList : []),
      findArtifactPath(result),
    ].filter(Boolean)

    candidates.forEach((rawCandidate) => {
      const pStr = resolveRel(rawCandidate, toolName)
      if (!pStr || isScratchOrInternalArtifactPath(pStr)) return
      const name = pStr.split(/[\\/]/).pop()
      if (!name || /^(?:chat|project|experiment|activity|headline|conversation)\.json$|^runs\.jsonl$/i.test(name)) return
      fromLog.push({ name, path: pStr, size: entry.size || '' })
    })
  })

  const sceneFiles = [liveBlendPath, liveGlbPath].filter(Boolean).map((p) => ({
    name: p.split(/[\\/]/).pop(),
    path: p,
    size: '',
  }))

  const seenKeys = new Set()
  return [...saved, ...fromLog, ...sceneFiles].filter((artifact) => {
    if (!artifact?.name || refNames.has(artifact.name)) return false
    const key = artifact.relative_path ? String(artifact.relative_path).replace(/\\/g, '/') : artifact.path ? String(artifact.path).replace(/\\/g, '/').toLowerCase() : artifact.name
    if (seenKeys.has(key) || seenKeys.has(artifact.name)) return false
    seenKeys.add(key)
    seenKeys.add(artifact.name)
    return true
  })
}

export default function ExperimentPage({
  mode = 'completed',
  project,
  projectName,
  prompt,
  livePrompt = '',
  files = [],
  liveAttachments = [],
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
  const [attachmentError, setAttachmentError] = useState('')
  const [showSecondaryFiles, setShowSecondaryFiles] = useState(false)

  const addFileAttachments = (fileList) => {
    const selected = Array.from(fileList || []).map((file) => ({
      name: file.name,
      path: window.api?.getPathForFile?.(file) || '',
      size: file.size,
      type: file.type,
    }))
    const accessible = selected.filter((file) => Boolean(file.path))
    if (accessible.length !== selected.length) {
      setAttachmentError('Some files could not be accessed from disk. Attach them from a local file or folder.')
    } else if (accessible.length > 0) {
      setAttachmentError('')
    }
    if (accessible.length > 0) {
      setAttachedFiles((prev) => [...prev, ...accessible])
    }
  }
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
  // Tell the app shell when an artifact is open beside the chat so it can give the chat room (auto-collapses the sidebar).
  useEffect(() => {
    window.dispatchEvent(new CustomEvent('o5:viewer', { detail: Boolean(selectedArtifact) }))
    return () => window.dispatchEvent(new CustomEvent('o5:viewer', { detail: false }))
  }, [selectedArtifact])
  const [panelMode, setPanelMode] = useState('normal')
  const [computePolicy, setComputePolicy] = useState(() => {
    try {
      const cached = window.__o5ComputeConfig
      if (cached) return cached.configured ? cached.policy || 'device' : 'device'
      return localStorage.getItem('o5_compute_policy') || 'device'
    } catch {
      return 'device'
    }
  })
  const [computeConfig, setComputeConfig] = useState(() => window.__o5ComputeConfig || null)
  const [isComputeMenuOpen, setIsComputeMenuOpen] = useState(false)

  useEffect(() => {
    const onComputeUpdated = (e) => {
      const cfg = e?.detail
      if (!cfg) return
      window.__o5ComputeConfig = cfg
      setComputeConfig(cfg)
      const effective = cfg.configured ? cfg.policy || 'device' : 'device'
      setComputePolicy(effective)
      try {
        localStorage.setItem('o5_compute_policy', effective)
      } catch {}
    }
    window.addEventListener('o5:compute-updated', onComputeUpdated)
    window.api?.send?.('get_compute_config', {})
    return () => window.removeEventListener('o5:compute-updated', onComputeUpdated)
  }, [])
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
  const [openGroups, setOpenGroups] = useState({})
  const [isLocallyStopped, setIsLocallyStopped] = useState(false)

  const toggleGroup = useCallback((id, currentOpen = false) => {
    setOpenGroups((prev) => ({
      ...prev,
      [id]: !currentOpen,
    }))
  }, [])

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
        addFileAttachments(droppedFiles)
        inputRef.current?.focus()
      }
    }

    const onPaste = (e) => {
      const pasteFiles = Array.from(e.clipboardData?.files || [])
      if (pasteFiles.length > 0) {
        e.preventDefault()
        addFileAttachments(pasteFiles)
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

  const logEntries = useMemo(() => {
    const hasSaved = Array.isArray(savedLog) && savedLog.length > 0
    const hasLive = Array.isArray(liveLog) && liveLog.length > 0
    const markLive = (items) => (items || []).map((e) => (e._live ? e : { ...e, _live: true }))
    if (!isRunning) {
      if (!hasSaved) return markLive(liveLog)
      if (!hasLive) return savedLog
      // Merge: preserve rich images/artifacts from liveLog if savedLog is missing them
      const liveMap = new Map()
      ;(liveLog || []).forEach((e) => {
        const k = e.id || e.call_id || e.callId
        if (k) liveMap.set(k, e)
      })
      return (savedLog || []).map((entry) => {
        const k = entry.id || entry.call_id || entry.callId
        const liveMatch = k ? liveMap.get(k) : null
        if (liveMatch) {
          const entryImgs = extractMediaFromEntry(entry)
          const liveImgs = extractMediaFromEntry(liveMatch)
          if (entryImgs.length === 0 && liveImgs.length > 0) {
            return { ...entry, images: liveImgs }
          }
        }
        return entry
      })
    }
    if (!hasSaved) return markLive(liveLog)
    const seenKeys = new Set()
    const savedUserTurns = []
    let lastSavedAsstIdx = -1
    let lastSavedUserIdx = -1
    ;(savedLog || []).forEach((e, idx) => {
      if (e.id != null) seenKeys.add(String(e.id))
      if (e.call_id != null) seenKeys.add(String(e.call_id))
      if (e.callId != null) seenKeys.add(String(e.callId))
      if (e.time && e.type) seenKeys.add(`${e.type}_${e.time}`)
      if (e.type === 'user_turn') {
        savedUserTurns.push(e)
        lastSavedUserIdx = idx
      } else if (e.type === 'assistant_text' && String(e.text || '').trim()) {
        lastSavedAsstIdx = idx
      }
    })
    const lastSavedUserTurn = savedUserTurns.length > 0 ? savedUserTurns[savedUserTurns.length - 1] : null
    const hasOpenSavedUserTurn = Boolean(lastSavedUserTurn && lastSavedUserIdx > lastSavedAsstIdx)
    const savedSaid = new Set((savedLog || []).filter((e) => e.type === 'assistant_text').map((e) => String(e.text || '').trim()))
    const freshLive = markLive((liveLog || []).filter((e) => {
      if (e.type === 'assistant_text' && savedSaid.has(String(e.text || '').trim())) return false
      if (e.type === 'user_turn') {
        const eNorm = String(e.text || e.prompt || '').trim().toLowerCase()
        if (
          e.turn != null &&
          savedUserTurns.some((s) => s.turn != null && Number(s.turn) === Number(e.turn) && String(s.text || s.prompt || '').trim().toLowerCase() === eNorm)
        ) return false
        if (hasOpenSavedUserTurn && String(lastSavedUserTurn.text || lastSavedUserTurn.prompt || '').trim().toLowerCase() === eNorm) return false
      }
      if (e.id != null && seenKeys.has(String(e.id))) return false
      if (e.call_id != null && seenKeys.has(String(e.call_id))) return false
      if (e.callId != null && seenKeys.has(String(e.callId))) return false
      if (e.time && e.type && seenKeys.has(`${e.type}_${e.time}`)) return false
      return true
    }))
    return [...savedLog, ...freshLive]
  }, [isRunning, liveLog, savedLog])

  // Clear transient experiment view states when switching between experiments or projects
  const expKey = `${project?.slug || project?.project_slug || ''}::${project?.experiment_id || project?.chat_id || project?.id || ''}`
  const prevExpRef = useRef({ key: expKey, isRunning })
  useEffect(() => {
    const prev = prevExpRef.current
    prevExpRef.current = { key: expKey, isRunning }
    if (prev.key === expKey) return
    const [prevSlug, prevId] = String(prev.key || '').split('::')
    const [nextSlug] = String(expKey || '').split('::')
    const isRunningHydrationOrRebind = Boolean(
      isRunning &&
      prev.isRunning &&
      (
        (!prevSlug && nextSlug) ||
        (prevSlug === nextSlug && (!prevId || prevId === 'world_setup'))
      )
    )
    if (isRunningHydrationOrRebind) {
      return
    }
    setSelectedArtifact(null)
    setPanelMode('normal')
    setQueuedMessages([])
    setAnsweredQuestions({})
    setWorkTraceUserOpen(null)
    setOpenGroups({})
    setInstruction('')
    setAttachedFiles([])
    setAttachmentError('')
    setIsLocallyStopped(false)
  }, [expKey, isRunning])

  const prevRunningForStopRef = useRef(isRunning)
  useEffect(() => {
    const wasRunning = prevRunningForStopRef.current
    prevRunningForStopRef.current = isRunning
    if (isRunning) {
      setAttachmentError('')
      if (!wasRunning) {
        setIsLocallyStopped(false)
      }
    } else if (['done', 'completed', 'complete', 'success'].includes(String(status || '').toLowerCase())) {
      setIsLocallyStopped(false)
    }
  }, [isRunning, status])

  // Auto-dequeue queued messages once they appear in the log (consumed by agent, or when generation finishes)
  useEffect(() => {
    if (!queuedMessages.length) return
    const loggedTexts = (logEntries || [])
      .filter((e) => e.type === 'user_guidance' || e.type === 'continuation' || e.type === 'user_turn')
      .map((e) => (e.text || e.message || e.prompt || '').trim().toLowerCase())
      .filter(Boolean)
    setQueuedMessages((prev) =>
      prev.filter((q) => {
        const matchText = (q.guidanceText || q.text || '').trim().toLowerCase()
        if (!matchText) return (q.files || []).length > 0
        return !loggedTexts.includes(matchText)
      })
    )
  }, [logEntries, queuedMessages.length])

  const queuedMessagesRef = useRef([])
  useEffect(() => {
    queuedMessagesRef.current = queuedMessages
  }, [queuedMessages])

  const restoreGuidanceToComposer = useCallback((items) => {
    if (!Array.isArray(items) || !items.length) return
    const restoredTexts = items
      .map((it) => String(it?.text || it?.message || it?.guidanceText || '').trim())
      .filter(Boolean)
    const restoredFiles = items
      .flatMap((it) => (Array.isArray(it?.files) ? it.files : []))
      .filter(Boolean)
    if (restoredTexts.length > 0) {
      setInstruction((prev) => {
        const cur = String(prev || '').trim()
        const combined = restoredTexts.join('\n')
        if (!cur) return combined
        return cur.includes(combined) ? cur : `${cur}\n${combined}`
      })
    }
    if (restoredFiles.length > 0) {
      setAttachedFiles((prev) => {
        const seen = new Set(prev.map((f) => (typeof f === 'string' ? f : f?.path || f?.name)))
        const next = [...prev]
        restoredFiles.forEach((f) => {
          const key = typeof f === 'string' ? f : f?.path || f?.name
          if (key && !seen.has(key)) {
            seen.add(key)
            next.push(f)
          }
        })
        return next
      })
    }
  }, [])

  useEffect(() => {
    const onGuidanceRejected = (e) => {
      const detail = e?.detail || {}
      const rejectedText = String(detail.guidance || detail.text || '').trim()
      if (rejectedText) {
        setQueuedMessages((prev) =>
          prev.filter((q) => String(q.guidanceText || q.text || '').trim() !== rejectedText)
        )
      }
      if (detail.error) {
        setAttachmentError(detail.error)
      }
    }
    const onGuidanceUnconsumed = (e) => {
      const items = Array.isArray(e?.detail?.items) ? e.detail.items : []
      if (!items.length) return
      restoreGuidanceToComposer(items)
      setQueuedMessages([])
    }
    window.addEventListener('o5:guidance-rejected', onGuidanceRejected)
    window.addEventListener('o5:guidance-unconsumed', onGuidanceUnconsumed)
    return () => {
      window.removeEventListener('o5:guidance-rejected', onGuidanceRejected)
      window.removeEventListener('o5:guidance-unconsumed', onGuidanceUnconsumed)
    }
  }, [restoreGuidanceToComposer])

  const prevRunningQueueRef = useRef(isRunning)
  useEffect(() => {
    const wasRunning = prevRunningQueueRef.current
    prevRunningQueueRef.current = isRunning
    if (wasRunning && !isRunning) {
      const currentQueue = queuedMessagesRef.current || []
      if (currentQueue.length > 0) {
        const loggedTexts = new Set(
          (logEntries || [])
            .filter((e) => e.type === 'user_guidance' || e.type === 'continuation' || e.type === 'user_turn')
            .map((e) => (e.text || e.message || e.prompt || '').trim().toLowerCase())
            .filter(Boolean)
        )
        const unconsumed = currentQueue.filter((q) => {
          const mt = (q.guidanceText || q.text || '').trim().toLowerCase()
          return !mt || !loggedTexts.has(mt)
        })
        if (unconsumed.length > 0) {
          restoreGuidanceToComposer(unconsumed)
        }
        setQueuedMessages([])
      }
    } else if (!isRunning) {
      setQueuedMessages([])
    }
  }, [isRunning, logEntries, restoreGuidanceToComposer])

  const inputRef = useRef(null)
  const fileInputRef = useRef(null)
  const mainRef = useRef(null)
  const computeMenuRef = useRef(null)
  const videoRefs = useRef({})
  const activeVideoKeyRef = useRef(null)
  const [playingVideos, setPlayingVideos] = useState({})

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
    if ((k === 'ask' || k === 'cloud') && !computeConfig?.configured) {
      setIsComputeMenuOpen(false)
      window.dispatchEvent(new CustomEvent('o5:open-settings', { detail: { section: 'compute', pendingPolicy: k } }))
      return
    }
    setComputePolicy(k)
    try {
      localStorage.setItem('o5_compute_policy', k)
    } catch {}
    window.api?.send?.('set_compute_config', { policy: k })
  }, [computeConfig])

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
        const activeVid = activeVideoKeyRef.current ? videoRefs.current[activeVideoKeyRef.current] : null
        const v = activeVid || Object.values(videoRefs.current).find(Boolean)
        if (v) {
          e.preventDefault()
          v.paused ? v.play().catch(() => {}) : v.pause()
        }
        return
      }

      if (e.key === ',' || e.key === '.') {
        const activeVid = activeVideoKeyRef.current ? videoRefs.current[activeVideoKeyRef.current] : null
        const v = activeVid || Object.values(videoRefs.current).find(Boolean)
        if (v) {
          e.preventDefault()
          v.pause()
          v.currentTime = Math.max(0, v.currentTime + (e.key === '.' ? 1 / 30 : -1 / 30))
          return
        }
      }

      if (selectedArtifact && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
        const ext = String(selectedArtifact.name || '').split('.').pop()?.toLowerCase() || ''
        const isDeck = ['pptx', 'ppt', 'deck'].includes(ext)
        if (isDeck) {
          // Slide deck navigation takes precedence; let DeckArtifactViewer handle slide advancement
          return
        }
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
        if (typeof detail === 'string' && detail.length > 140) {
          detail = detail.slice(0, 140)
        }

        const isError = entry.status === 'failed' || entry.error || false
        const isJob = entry.isJob || entry.progress != null || ['fit_surrogate', 'make_video_from_images'].includes(rawTool)
        const progress = typeof entry.progress === 'number' ? entry.progress : null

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



  // World Lifecycle (v19)
  const hasWorld = Boolean(
    project?.has_world ||
    project?.has_scene ||
    project?.world_path ||
    project?.scene_path ||
    hasBlend ||
    hasGlb ||
    artifacts.some((a) => WORLD_FORM_FILES.includes(a.name) || a.name.endsWith('.blend'))
  )
  const worldName = hasWorld
    ? (project?.slug || project?.project_slug || projectName || project?.name || 'Simulation World')
    : 'No world yet'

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
    // Every deliverable video and chart is shown (a run can make several); videos first, then charts and renders
    const rank = (a) => (getArtifactKind(a.name) === 'v' ? 0 : 1)
    return [...visual].sort((x, y) => rank(x) - rank(y))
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

      const pyScript = (project?.files || []).find((f) => (f.name || f).endsWith('.py')) ||
        (project?.artifacts_list || []).find((a) => String(a?.name || '').endsWith('.py'))
      const isWorldSetup = Boolean(project?.is_world || project?.experiment_id === 'world_setup')
      if (!isWorldSetup && pyScript) {
        const scriptName = typeof pyScript === 'string' ? pyScript : pyScript?.name || 'simulation.py'
        out += 'To reproduce the run:\n\n```bash\npython ' + scriptName + '\n```'
      }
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
    if (p.includes('rotate') || p.includes('roll') || p.includes('tumble') || p.includes('classroom')) {
      return 'I’ll model the physical environment with dynamic rigid-body participants under gravity, evaluating collision dynamics and continuous boundary containment.'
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
    }
    return m
  }, [answer, prompt])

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
        type: askEntry.msg_type || askEntry.msgType || (askEntry.type !== 'ask' ? askEntry.type : 'ask'),
        isHeavy: Boolean(askEntry.isHeavy),
        remember: Boolean(askEntry.remember),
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

  const isQuestionHeavy = useCallback((q) => Boolean(
    q && (
      q.remember ||
      q.isHeavy ||
      q.type === 'compute' ||
      q.msgType === 'compute' ||
      q.msg_type === 'compute' ||
      /send to cloud|cloud compute|offload|gpu cluster|heavy task/i.test(q.text || '')
    )
  ), [])

  useEffect(() => {
    setRememberHeavyChoice(false)
  }, [activeQuestion?.id, expKey])

  const handleAnswerQuestion = useCallback((qId, qText, answerText, files = []) => {
    const text = answerText || (files.length ? 'Use the attached files to answer this question.' : '')
    setAnsweredQuestions((prev) => ({ ...prev, [qId]: { text: qText, answer: text } }))
    if (isRunning) {
      onSendGuidance?.(text, files)
    } else {
      const slug = project?.slug || project?.project_slug
      const expId = project?.experiment_id || project?.chat_id || project?.id
      if (onGenerate) {
        onGenerate(text, files, slug, expId)
      } else if (slug && onResumeBuild) {
        onResumeBuild(slug, text, files)
      }
    }
  }, [isRunning, onSendGuidance, project, onGenerate, onResumeBuild])

  const submitQuestionChoice = useCallback((q, optText, files = []) => {
    if (!q) return
    if (isQuestionHeavy(q) && rememberHeavyChoice) {
      const policyToSet = /cloud/i.test(optText)
        ? 'cloud'
        : /device|local|machine/i.test(optText)
        ? 'device'
        : 'ask'
      if (policyToSet !== 'ask') {
        handleSelectComputePolicy(policyToSet)
      }
    }
    handleAnswerQuestion(q.id, q.text, optText, files)
  }, [isQuestionHeavy, rememberHeavyChoice, handleSelectComputePolicy, handleAnswerQuestion])

  // Active in-flight step for #now (v17 live slot)
  const activeStep = useMemo(() => {
    if (!isRunning || isLocallyStopped) return null

    const WRAPPER_TOOLS = new Set(['run_experiment', 'o5_studio'])
    const liveItems = Array.isArray(liveLog) ? liveLog : []

    // Prefer the currently executing inner/leaf tool (first running non-wrapper in execution order,
    // or one with active step_progress detail/progress) over workflow wrappers like run_experiment.
    const runningEntries = liveItems.filter((e) => (
      e.status === 'running' && (e.type === 'tool' || Boolean(e.name || e.tool || e.callId))
    ))
    const runningLeaves = runningEntries.filter((e) => !WRAPPER_TOOLS.has(e.name || e.tool))
    const runningLeaf =
      runningLeaves.find((e) => typeof e.progress === 'number' || Boolean(e.detail)) ||
      runningLeaves[0] ||
      null
    const latestActivePhase = [...liveItems].reverse().find(
      (e) => e.type === 'phase' && e.active !== false && e.phase !== 'World Ready' && e.progress !== 100
    )
    const latestThought = [...liveItems].reverse().find((e) => e.type === 'thought' && e.text)
    const lastEntry = liveItems[liveItems.length - 1]
    const runningLiveEntry = runningLeaf || (!latestActivePhase ? runningEntries[runningEntries.length - 1] : null)

    if (!runningLiveEntry) {
      if (latestActivePhase) {
        const label = latestActivePhase.text || latestActivePhase.phase || 'Working'
        const isFreshThought = lastEntry?.type === 'thought' && latestThought?.text
        const detail = isFreshThought ? latestThought.text : (latestActivePhase.detail || '')
        const progress = typeof latestActivePhase.progress === 'number' && latestActivePhase.progress > 0
          ? latestActivePhase.progress
          : null
        return {
          isPhase: true,
          tool: '',
          label,
          detail,
          isError: false,
          isJob: progress != null,
          progress,
          images: [],
          id: latestActivePhase.id || 'active-phase',
          isLatest: true,
        }
      }
      if (lastEntry?.type === 'thought' && lastEntry.text) {
        return {
          isPhase: false,
          isThoughtOnly: true,
          tool: 'thought',
          label: 'Thinking',
          detail: lastEntry.text,
          isError: false,
          isJob: false,
          progress: null,
          images: [],
          id: lastEntry.id || 'active-thought',
          isLatest: true,
        }
      }
      return null
    }

    const rawTool = runningLiveEntry.name || runningLiveEntry.tool || (runningLiveEntry.type === 'thought' ? 'thought' : '')
    if (!rawTool) return null

    const formatted = formatActivity ? formatActivity(runningLiveEntry, project) : null
    const label = formatted?.label || runningLiveEntry.text || runningLiveEntry.message || rawTool.replace(/_/g, ' ')
    let detail = runningLiveEntry.detail || (formatted != null ? (formatted.detail || '') : (runningLiveEntry.status === 'failed' ? 'failed' : ''))
    if (typeof detail === 'string' && detail.includes('\n')) {
      detail = detail.split('\n')[0].trim()
    }
    const elapsed = runningLiveEntry.elapsed != null ? (typeof runningLiveEntry.elapsed === 'number' ? `${runningLiveEntry.elapsed.toFixed(1)}s` : `${runningLiveEntry.elapsed}s`) : null
    if (elapsed && !detail) {
      detail = elapsed
    } else if (elapsed && detail && !detail.includes('s')) {
      detail = `${detail} (${elapsed})`
    }
    if (typeof detail === 'string' && detail.length > 140) {
      detail = detail.slice(0, 140)
    }
    const isError = runningLiveEntry.status === 'failed' || runningLiveEntry.error || false
    const progress = typeof runningLiveEntry.progress === 'number' && runningLiveEntry.progress > 0
      ? runningLiveEntry.progress
      : null
    const isJob = progress != null
    const images = extractMediaFromEntry(runningLiveEntry)

    return {
      etaSeconds: typeof runningLiveEntry.etaSeconds === 'number' ? runningLiveEntry.etaSeconds : null,
      isPhase: false,
      tool: rawTool,
      label,
      detail,
      isError,
      isJob,
      progress,
      images,
      id: runningLiveEntry.id || runningLiveEntry.callId || 'active-step',
      isLatest: true,
    }
  }, [liveLog, isRunning, isLocallyStopped, formatActivity, project])

  // Chronological Stream Compiler (matching true o5 Shape v3/v4 interleaved stream architecture)
  const streamBlocks = useMemo(() => {
    const blocks = []
    let groupCounter = 0
    const normTxt = (t) => String(t || '').trim().toLowerCase()

    const convMsgs = Array.isArray(project?.conversation_messages) ? project.conversation_messages : []

    // 1. Identify all conversation turns, reconciling conversation.json against logged user_turn markers
    // so aborted Turn-1 promotions or active multi-turn sessions never orphan earlier turns or shift indices.
    const convTurns = []
    let curTurn = null

    for (let i = 0; i < convMsgs.length; i++) {
      const m = convMsgs[i]
      if (m.role === 'user') {
        if (curTurn) convTurns.push(curTurn)
        curTurn = {
          index: convTurns.length,
          userMessage: {
            id: m.id || `conv-user-${i}`,
            text: m.content || m.text || '',
            files: m.attachments || m.files || [],
            created: m.created || 0,
          },
          assistantMessage: null,
          entries: [],
          isLive: false,
        }
      } else if (m.role === 'assistant' && curTurn) {
        curTurn.assistantMessage = {
          id: m.id || `conv-assistant-${i}`,
          text: m.content || m.text || '',
          created: m.created || 0,
        }
      }
    }
    if (curTurn) convTurns.push(curTurn)

    const logUserTurns = (logEntries || []).filter(
      (e) => e && e.type === 'user_turn' && String(e.text || e.prompt || '').trim()
    )
    const turns = [...convTurns]
    const makeTurnFromLog = (ut, idx) => ({
      index: idx,
      userMessage: {
        id: ut.id || `log-user-${idx}`,
        text: ut.text || ut.prompt || '',
        files: Array.isArray(ut.files) && ut.files.length > 0 ? ut.files : (idx === 0 && Array.isArray(files) ? files : []),
        created: ut.time || 0,
      },
      assistantMessage: null,
      entries: [],
      isLive: false,
    })

    if (turns.length > 0 && logUserTurns.length > 0) {
      const firstConvNorm = normTxt(turns[0]?.userMessage?.text)
      const firstLogNorm = normTxt(logUserTurns[0]?.text || logUserTurns[0]?.prompt)
      let logScanStart = 0
      if (firstConvNorm && firstLogNorm && firstConvNorm !== firstLogNorm) {
        const matchIdx = logUserTurns.findIndex(
          (ut, idx) => idx > 0 && normTxt(ut.text || ut.prompt) === firstConvNorm
        )
        if (matchIdx > 0) {
          const leading = logUserTurns.slice(0, matchIdx).map((ut, idx) => makeTurnFromLog(ut, idx))
          turns.unshift(...leading)
          logScanStart = matchIdx
        }
      }
      // Walk forward to append any logged user_turn not yet persisted in conversation_messages
      let convMatchCursor = 0
      for (let li = logScanStart; li < logUserTurns.length; li++) {
        const ut = logUserTurns[li]
        const uNorm = normTxt(ut.text || ut.prompt)
        if (!uNorm) continue
        let foundAt = -1
        for (let ci = convMatchCursor; ci < turns.length; ci++) {
          const cNorm = normTxt(turns[ci]?.userMessage?.text)
          if (cNorm && (cNorm === uNorm || cNorm.includes(uNorm) || uNorm.includes(cNorm))) {
            foundAt = ci
            break
          }
        }
        if (foundAt >= 0) {
          if (!turns[foundAt].userMessage.created && ut.time) {
            turns[foundAt].userMessage.created = ut.time
          }
          convMatchCursor = foundAt + 1
        } else if (li >= logScanStart && convMatchCursor >= turns.length) {
          const prevTurn = turns.length > 0 ? turns[turns.length - 1] : null
          const isDuplicateOpenLiveTurn = Boolean(
            ut._live &&
            prevTurn &&
            !prevTurn.assistantMessage &&
            normTxt(prevTurn.userMessage?.text) === uNorm
          )
          if (!isDuplicateOpenLiveTurn) {
            turns.push(makeTurnFromLog(ut, turns.length))
          }
          convMatchCursor = turns.length
        }
      }
    } else if (turns.length === 0 && logUserTurns.length > 0) {
      logUserTurns.forEach((ut, idx) => turns.push(makeTurnFromLog(ut, idx)))
    }

    // Fallback: If no structured convMsgs and no user_turn markers, seed Turn 0 from initial prompt or active log entries
    if (turns.length === 0 && (prompt || livePrompt || (Array.isArray(logEntries) && logEntries.length > 0))) {
      turns.push({
        index: 0,
        userMessage: {
          id: 'turn-user-0',
          text: prompt || livePrompt || '',
          files: Array.isArray(files) ? files : [],
          created: 0,
        },
        assistantMessage: null,
        entries: [],
        isLive: isRunning,
      })
    }

    // Active live prompt turn
    if (isRunning && livePrompt) {
      const lastTurn = turns.length > 0 ? turns[turns.length - 1] : null
      const lastUserText = normTxt(lastTurn?.userMessage?.text)
      const liveTextClean = normTxt(livePrompt)
      if (!lastTurn || (lastUserText !== liveTextClean && !lastTurn.isLive)) {
        turns.push({
          index: turns.length,
          userMessage: {
            id: 'live-followup-user',
            text: livePrompt,
            files: Array.isArray(liveAttachments) && liveAttachments.length > 0 ? liveAttachments : [],
            created: Date.now() / 1000,
          },
          assistantMessage: null,
          entries: [],
          isLive: true,
        })
      } else if (lastTurn) {
        lastTurn.isLive = true
      }
    } else if (isRunning && turns.length > 0) {
      turns[turns.length - 1].isLive = true
    }

    turns.forEach((t, idx) => { t.index = idx })

    // Exclude the currently executing leaf tool from completed entries so it renders in #now
    const lastStepEntry = (isRunning && !isLocallyStopped && activeStep && !activeStep.isPhase && !activeStep.isThoughtOnly)
      ? (logEntries || []).find((e) => (e.id === activeStep.id || e.callId === activeStep.id))
      : null
    const entriesToProcess = lastStepEntry ? (logEntries || []).filter((e) => e !== lastStepEntry) : (logEntries || [])

    // 2. Partition entriesToProcess strictly monotonically into chronological turns.
    if (turns.length <= 1) {
      if (turns.length === 1) turns[0].entries = entriesToProcess.filter((e) => e.type !== 'user_turn')
    } else {
      let turnIdx = 0
      const lastTurnIdx = turns.length - 1
      const firstMarker = entriesToProcess.find((e) => e.type === 'user_turn')
      const hasTurn0Marker = Boolean(
        firstMarker && normTxt(firstMarker.text || firstMarker.prompt) === normTxt(turns[0]?.userMessage?.text)
      )
      const turnNumbers = entriesToProcess.map((e) => e.turn).filter((t) => t != null)
      const maxTurnNum = turnNumbers.length > 0 ? Math.max(...turnNumbers) : 0
      const hasReliableStamps = turnNumbers.length > 0 && (hasTurn0Marker || maxTurnNum >= turns.length)
      const offset = hasTurn0Marker ? 1 : 0

      entriesToProcess.forEach((entry) => {
        if (entry.type === 'user_turn') {
          const entryText = normTxt(entry.text || entry.prompt)
          if (entryText) {
            for (let t = turnIdx; t < turns.length; t++) {
              const ut = normTxt(turns[t]?.userMessage?.text)
              if (ut && (ut === entryText || ut.includes(entryText) || entryText.includes(ut))) {
                turnIdx = t
                break
              }
            }
          }
          return
        }

        if (hasReliableStamps && entry.turn != null) {
          turnIdx = Math.min(lastTurnIdx, Math.max(turnIdx, Number(entry.turn) - offset))
        } else if (
          entry._live &&
          isRunning &&
          turns[lastTurnIdx]?.isLive &&
          (!entry.time || !turns[lastTurnIdx]?.userMessage?.created || entry.time >= turns[lastTurnIdx].userMessage.created - 0.5)
        ) {
          turnIdx = lastTurnIdx
        } else {
          while (
            turnIdx < lastTurnIdx &&
            turns[turnIdx + 1]?.userMessage?.created &&
            entry.time &&
            entry.time >= turns[turnIdx + 1].userMessage.created - 0.5
          ) {
            turnIdx += 1
          }
        }
        turns[turnIdx].entries.push(entry)
      })
    }

    const emittedMedia = new Set()
    const emittedQuestions = new Set()
    let introEmitted = false
    let reviewEmitted = false
    let worldEmitted = false

    const formatEntryToStep = (entry, idx) => {
      const rawTool = entry.name || entry.tool || (
        entry.type === 'thought' ? 'thought' :
        entry.type === 'user_guidance' ? 'user_guidance' :
        entry.type === 'tool' ? 'tool' : ''
      )
      const isGuidance = entry.type === 'user_guidance'
      const formatted = formatActivity ? formatActivity(entry, project) : null
      const label = formatted?.label || entry.text || entry.message || (rawTool ? rawTool.replace(/_/g, ' ') : 'Activity step')
      let detail = isGuidance ? '' : (formatted != null ? (formatted.detail || '') : (entry.status === 'failed' ? 'failed' : ''))
      if (typeof detail === 'string' && (detail.length > 24 || detail.includes('\n'))) {
        detail = ''
      }
      const elapsed = entry.elapsed != null ? (typeof entry.elapsed === 'number' ? `${entry.elapsed.toFixed(1)}s` : `${entry.elapsed}s`) : null
      if (!isGuidance) {
        if (elapsed && !detail) {
          detail = elapsed
        } else if (elapsed && detail && !detail.includes('s')) {
          detail = `${detail} (${elapsed})`
        }
      }
      if (typeof detail === 'string' && detail.length > 140) {
        detail = detail.slice(0, 140)
      }
      const isNote = entry.type === 'warning' || entry.type === 'error' || entry.type === 'thought' || isGuidance
      const isError = entry.status === 'failed' || entry.error || entry.type === 'error' || false
      const isJob = entry.isJob || (typeof entry.progress === 'number' && entry.progress > 0) || ['fit_surrogate', 'make_video_from_images'].includes(rawTool)
      const progress = (typeof entry.progress === 'number' && entry.progress > 0 && entry.progress < 100) ? entry.progress : null
      const images = extractMediaFromEntry(entry)
      // Warnings, errors, thoughts and mid-run user instructions keep their full message under the row.
      const rawNote = isNote || entry.type === 'design_step' ? (entry.text || entry.message || formatted?.detail || '') : ''
      const note = typeof rawNote === 'string' ? rawNote.replace(/\s+/g, ' ').trim().slice(0, 600) : ''

      return {
        isPhase: false,
        tool: rawTool,
        label,
        detail,
        note,
        noteKind: entry.type,
        isNote,
        isError,
        isJob,
        progress,
        images,
        id: entry.id || `step-${idx}`,
      }
    }

    // 3. Compile blocks sequentially turn by turn
    const statusLower = String(status || '').toLowerCase()
    const isStoppedOrCancelled = !isRunning && (
      statusLower === 'interrupted' ||
      statusLower === 'cancelled' ||
      statusLower === 'stopped' ||
      isLocallyStopped
    )
    const isErrorStatus = !isRunning && (statusLower === 'error' || statusLower === 'failed')
    const isCompleted = !isRunning && !isStoppedOrCancelled && !isErrorStatus && (
      statusLower === 'done' ||
      statusLower === 'completed' ||
      statusLower === 'complete' ||
      statusLower === 'success' ||
      mode === 'completed'
    )

    const turnEnds = []
    turns.forEach((turn, tIdx) => {
      // 3A. User message speech bubble
      if (turn.userMessage?.text) {
        blocks.push({
          type: 'user_bubble',
          id: turn.userMessage.id || `turn-user-${tIdx}`,
          text: turn.userMessage.text,
          files: turn.userMessage.files || [],
        })
      }

      // 3B. Turn 0 world card if available before steps
      if (tIdx === 0 && !worldEmitted && hasWorld && (project?.world_description || project?.world_prompt)) {
        blocks.push({
          type: 'world_card',
          id: 'world-ready-card',
        })
        worldEmitted = true
      }

      // 3C. Activity steps and intermediate cards for this turn
      let currentStepBuffer = []
      let pendingFigures = []
      const flushTurnGroup = () => {
        if (currentStepBuffer.length > 0) {
          blocks.push({
            type: 'activity_group',
            id: `grp-${groupCounter++}`,
            steps: [...currentStepBuffer],
          })
          currentStepBuffer = []
        }
        // Videos and charts appear right after the group of tool calls that made them
        pendingFigures.forEach((art) => blocks.push({ type: 'in_stream_figure', id: `fig-${art.name}`, artifact: art }))
        pendingFigures = []
      }

      for (let i = 0; i < turn.entries.length; i++) {
        const entry = turn.entries[i]
        const t = entry.name || entry.tool || entry.type

        // Resumed follow-ups ('continuation') and consumed live steering ('user_guidance') render visibly in chat
        if (entry.type === 'continuation' || entry.type === 'user_guidance') {
          flushTurnGroup()
          const rawMsg = entry.text || entry.message || ''
          const gFiles = entry.files || []
          if (rawMsg || gFiles.length > 0) {
            blocks.push({
              type: 'user_bubble',
              id: entry.id || `user-guidance-${tIdx}-${i}`,
              text: rawMsg || 'Attached files',
              files: gFiles,
              isSteering: entry.type === 'user_guidance',
            })
          }
          continue
        }

        // What the assistant said between tool calls. Tools group between these messages, nothing else.
        if (entry.type === 'assistant_text') {
          const body = (entry.text || '').trim()
          if (body) {
            flushTurnGroup()
            blocks.push({
              type: 'answer_narrative',
              id: entry.id || `assistant-${tIdx}-${i}`,
              text: body,
              streaming: Boolean(entry.streaming),
            })
          }
          continue
        }

        // Settled Question card (.askd)
        if (
          t === 'ask' ||
          t === 'ask_user' ||
          t === 'ask_question' ||
          entry.type === 'ask' ||
          entry.status === 'waiting_input'
        ) {
          const qId = entry.id || entry.call_id || `q-${tIdx}-${i}`
          const qText = entry.question || entry.prompt || entry.args?.prompt || entry.args?.question || entry.text || 'Question'
          const ans = answeredQuestions[qId]?.answer || entry.answer || (entry.status === 'done' ? (entry.preview || entry.result) : null)

          if (ans) {
            flushTurnGroup()
            emittedQuestions.add(qId)
            blocks.push({
              type: 'answered_question',
              id: `askd-${qId}`,
              question: qText,
              answer: ans,
            })
          }
          continue
        }

        if (entry.type === 'phase') {
          if (entry.phase && entry.phase !== 'World Ready') {
            currentStepBuffer.push({
              isPhaseDivider: true,
              isNote: true,
              tool: 'phase',
              id: entry.id || `phase-${i}`,
              label: entry.phase,
              note: entry.note || entry.detail || '',
            })
          }
          continue
        }

        const stepItem = formatEntryToStep(entry, i)
        currentStepBuffer.push(stepItem)

        // Visual Artifact Producer (Charts, Videos, 3D models)
        const rawTool = stepItem.tool.toLowerCase()
        const isVisualProducer =
          rawTool.includes('chart') ||
          rawTool.includes('plot') ||
          (rawTool.includes('video') && !rawTool.includes('sample') && !rawTool.includes('frames')) ||
          (rawTool.includes('model') && !rawTool.includes('review')) ||
          rawTool === 'cube:down' ||
          rawTool === 'export_model' ||
          rawTool === 'make_line_chart' ||
          rawTool === 'make_video_from_images' ||
          rawTool === 'run_visual_physics' ||
          rawTool === 'render_hero'

        // Show each video/chart under the tool call that made it (the backend reports `produced` file names);
        // older logs without that field fall back to matching the tool kind, never to "any unused file".
        const entryProduced = Array.isArray(entry.produced) ? entry.produced : []
        // Only deliverables go into the chat as big figures: videos, and charts/renders from tools whose job is
        // to make them. Pictures a tool merely saved so the agent could look at them (views, frames, screenshots)
        // stay as small thumbnails on that tool's row.
        const isDeliverable = (art) =>
          getArtifactKind(art.name) === 'v' ||
          isVisualProducer ||
          LEGACY_TOOL_MEDIA.some(([toolRe]) => toolRe.test(rawTool)) ||
          /curve|chart|plot|vs_|_vs|hero|summary|fitness|map_elites|comparison|final/i.test(art.name)
        let matchedArts = entryProduced
          .map((n) => inStreamMedia.find((art) => art.name === n && !emittedMedia.has(art.name)))
          .filter((art) => art && isDeliverable(art))
        if (matchedArts.length === 0 && entryProduced.length === 0) {
          // Logs saved before `produced` existed: workflow tools are known to write specific files
          const known = LEGACY_TOOL_MEDIA.find(([toolRe]) => toolRe.test(rawTool))
          if (known) {
            matchedArts = inStreamMedia.filter((art) => !emittedMedia.has(art.name) && known[1].test(art.name))
          }
        }
        if (matchedArts.length === 0 && entryProduced.length === 0 && isVisualProducer) {
          const legacy = inStreamMedia.find((art) => {
            if (emittedMedia.has(art.name)) return false
            const kind = getArtifactKind(art.name)
            if (rawTool.includes('video') && kind === 'v') return true
            if ((rawTool.includes('chart') || rawTool.includes('plot')) && kind === 'p') return true
            if ((rawTool.includes('model') || rawTool.includes('cube:down')) && kind === 'm') return true
            return false
          })
          if (legacy) matchedArts = [legacy]
        }
        matchedArts.forEach((matchedArt) => {
          emittedMedia.add(matchedArt.name)
          pendingFigures.push(matchedArt)
        })

        // Review Audit Card
        const isReviewStep =
          rawTool.includes('validate') ||
          rawTool.includes('check_numbers') ||
          rawTool.includes('audit') ||
          rawTool.includes('review')
        if (isReviewStep && reviewState && !reviewEmitted) {
          flushTurnGroup()
          blocks.push({
            type: 'review_audit',
            id: 'review-audit',
            audit: reviewState,
          })
          reviewEmitted = true
        }
      }

      flushTurnGroup()

      // Turn 0 fallbacks for World Card and Intro
      if (tIdx === 0) {
        if (!worldEmitted && hasWorld && (project?.world_description || project?.world_prompt)) {
          blocks.push({
            type: 'world_card',
            id: 'world-ready-card',
          })
          worldEmitted = true
        }
        const hasOwnNarration = turn.entries.some((e) => e.type === 'assistant_text' && (e.text || '').trim())
        if (!introEmitted && !hasOwnNarration && (introText || briefMetrics.length > 0)) {
          blocks.push({
            type: 'editorial_intro',
            id: 'editorial-intro',
            text: introText,
            briefMetrics,
          })
          introEmitted = true
        }
      }

      // 3D. The turn's final message. It is usually already in the log as the last assistant_text entry.
      const lastSaid = [...turn.entries].reverse().find((e) => e.type === 'assistant_text')
      const allowAnswerFallback = turns.length === 1 || (!isErrorStatus && !isStoppedOrCancelled)
      const closingText = turn.assistantMessage?.text ||
        (!isRunning && allowAnswerFallback && tIdx === turns.length - 1 && !(lastSaid && normTxt(lastSaid.text)) ? answerText : '')
      const alreadyShown = lastSaid && normTxt(lastSaid.text) === normTxt(closingText)
      if (closingText && !alreadyShown) {
        blocks.push({
          type: 'answer_narrative',
          id: turn.assistantMessage?.id || `answer-narrative-turn-${tIdx}`,
          text: closingText,
        })
      }
      turnEnds[tIdx] = blocks.length
    })

    // Media nobody claimed goes at the end of the last turn that actually did work only if no video
    // has been shown inline yet (otherwise secondary cuts/clips stay accessible in the Artifacts drawer).
    const hasEmittedVideo = Array.from(emittedMedia).some((name) => getArtifactKind(name) === 'v')
    let leftovers = []
    if (!hasEmittedVideo) {
      const unclaimedVideos = inStreamMedia.filter((art) => !emittedMedia.has(art.name) && getArtifactKind(art.name) === 'v')
      const nonClipVideos = unclaimedVideos.filter((art) => !/(?:^|[/\\])clip_\d+\./i.test(art.name))
      leftovers = (nonClipVideos.length > 0 ? nonClipVideos : unclaimedVideos).slice(0, 2)
    }
    if (leftovers.length > 0) {
      let target = -1
      turns.forEach((t, i) => { if (t.entries.length > 0) target = i })
      if (target < 0) target = turns.length - 1
      const at = target >= 0 ? turnEnds[target] : blocks.length
      const figs = leftovers.map((art) => {
        emittedMedia.add(art.name)
        return { type: 'in_stream_figure', id: `fig-${art.name}`, artifact: art }
      })
      blocks.splice(at, 0, ...figs)
    }

    if (reviewState && !reviewEmitted) {
      blocks.push({
        type: 'review_audit',
        id: 'review-audit',
        audit: reviewState,
      })
      reviewEmitted = true
    }

    // Include settled active question if answered
    if (activeQuestion && (answeredQuestions[activeQuestion.id] || activeQuestion.answer)) {
      if (!emittedQuestions.has(activeQuestion.id)) {
        emittedQuestions.add(activeQuestion.id)
        blocks.push({
          type: 'answered_question',
          id: `askd-${activeQuestion.id}`,
          question: activeQuestion.text,
          answer: answeredQuestions[activeQuestion.id]?.answer || activeQuestion.answer,
        })
      }
    }

    // Terminal Stream Blocks: Stopped message vs Completed deliverables
    // (isStoppedOrCancelled, isErrorStatus, isCompleted computed above)

    // Footer stats describe the turn that just finished, not the whole experiment
    const lastTurnEntries = turns.length > 0 ? (turns[turns.length - 1].entries || []) : []
    const stamps = lastTurnEntries.map((e) => Number(e.time || e.created || 0)).filter((n) => n > 1e9)
    const turnSeconds = stamps.length >= 2 ? Math.max(...stamps) - Math.min(...stamps) : 0
    const runDuration = turns.length > 1 && turnSeconds > 0
      ? formatDuration(turnSeconds)
      : (duration || (elapsedSeconds > 0 ? formatDuration(elapsedSeconds) : '0s'))
    const finStats = {
      duration: runDuration,
      steps: turns.length > 1 ? lastTurnEntries.length : entriesToProcess.length,
      files: artifacts.length,
      stopped: isStoppedOrCancelled,
    }

    if (isStoppedOrCancelled) {
      blocks.push({
        type: 'stop_message',
        id: 'stopped-msg',
        text: 'Stopped. Everything produced so far is kept.',
        finStats,
      })
    } else if (isCompleted) {
      blocks.push({
        type: 'tight_deliverables',
        id: 'tight-deliverables',
        files: fileDeliverables,
        finStats,
      })
    }

    return blocks
  }, [
    prompt,
    livePrompt,
    files,
    liveAttachments,
    logEntries,
    introText,
    briefMetrics,
    inStreamMedia,
    reviewState,
    activeQuestion,
    answeredQuestions,
    status,
    isCancelling,
    isRunning,
    isLocallyStopped,
    mode,
    answerText,
    liveText,
    project,
    hasWorld,
    fileDeliverables,
    formatActivity,
    elapsedSeconds,
    duration,
    artifacts.length,
  ])

  // File Attachment Handlers
  const handleFileChange = (e) => {
    const chosen = Array.from(e.target.files || [])
    if (chosen.length > 0) {
      addFileAttachments(chosen)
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
      handleAnswerQuestion(activeQuestion.id, activeQuestion.text, text, filesToSend)
      setInstruction('')
      setAttachedFiles([])
      setAttachmentError('')
      if (inputRef.current) inputRef.current.style.height = 'auto'
      return
    }

    if (isRunning) {
      const guidanceText = text || 'Use the attached files as additional references for the current build.'
      const label = text || filesToSend.map((f) => f?.name || (typeof f === 'string' ? f.split(/[\\/]/).pop() : 'Attachment')).filter(Boolean).join(', ') || 'Attached reference'
      setQueuedMessages((prev) => [...prev, { id: Date.now(), text, guidanceText, label, files: filesToSend }])
      onSendGuidance?.(text, filesToSend)
    } else {
      const slug = project?.slug || project?.project_slug || projectName
      const expId = project?.experiment_id || project?.chat_id || project?.id
      if (onGenerate) {
        onGenerate(text, filesToSend, slug, expId)
      } else if (slug && onResumeBuild) {
        onResumeBuild(slug, text, filesToSend)
      }
    }
    setInstruction('')
    setAttachedFiles([])
    setAttachmentError('')
    if (inputRef.current) inputRef.current.style.height = 'auto'
  }

  const handleActionButtonClick = () => {
    if (isStopMode) {
      setIsLocallyStopped(true)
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

  // Global keyboard shortcuts matching v3 lines 1019-1025
  useEffect(() => {
    const handleGlobalKeyDown = (e) => {
      const tag = e.target?.tagName
      if (e.key === 'Escape') {
        setIsComputeMenuOpen(false)
        if (selectedArtifact) {
          setSelectedArtifact(null)
          setPanelMode('normal')
          if (isNarrowScreen()) setIsMobilePanelOpen(false)
        }
        return
      }
      if (tag === 'TEXTAREA' || tag === 'INPUT') return

      if (e.key === '/') {
        e.preventDefault()
        inputRef.current?.focus()
        return
      }

      if (activeQuestion && !answeredQuestions[activeQuestion.id] && !activeQuestion.answer && /^[1-9]$/.test(e.key)) {
        const idx = parseInt(e.key, 10) - 1
        const opts = activeQuestion.options || []
        if (opts[idx]) {
          e.preventDefault()
          const optText = typeof opts[idx] === 'string' ? opts[idx] : opts[idx].title || opts[idx].text || opts[idx].t
          submitQuestionChoice(activeQuestion, optText)
        }
        return
      }
    }
    window.addEventListener('keydown', handleGlobalKeyDown)
    return () => window.removeEventListener('keydown', handleGlobalKeyDown)
  }, [selectedArtifact, activeQuestion, answeredQuestions, submitQuestionChoice])

  const isNarrowScreen = () => (
    typeof window !== 'undefined' &&
    (window.matchMedia ? window.matchMedia('(max-width: 900px)').matches : window.innerWidth <= 900)
  )

  const [highlightedArtifactName, setHighlightedArtifactName] = useState(null)

  const highlightArtifactInPanel = (artifact, mode = 'view') => {
    setArtifactsOpen(true)
    try {
      localStorage.setItem('o5_panel_open', 'true')
    } catch {}
    if (isNarrowScreen()) {
      setIsMobilePanelOpen(true)
    }

    const artName = typeof artifact === 'string' ? artifact : artifact?.name || ''

    if (mode === 'list') {
      setSelectedArtifact(null)
      setPanelMode('normal')
      setHighlightedArtifactName(artName)

      setTimeout(() => {
        try {
          const el = document.querySelector(`.pl [data-id="${CSS.escape(artName)}"]`)
          if (el) {
            el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
          }
        } catch (_) {}
      }, 50)

      setTimeout(() => {
        setHighlightedArtifactName((curr) => (curr === artName ? null : curr))
      }, 1600)
    } else {
      setSelectedArtifact(artifact)
      setPanelMode('wide')
    }
  }

  const expId = project?.experiment_id || project?.chat_id || project?.id
  const experimentTitle = String(expId || project?.title || prompt || 'Experiment').trim()
  const displayProjectName = String(projectName || project?.project_name || 'Project').trim()

  const safeListWidth = useMemo(() => {
    const parsed = parseInt(panelListWidth, 10)
    if (!isNaN(parsed) && parsed >= 300 && parsed <= 360) return `${parsed}px`
    return 'clamp(320px, 26vw, 360px)'
  }, [panelListWidth])

  const isWide = Boolean(artifactsOpen && selectedArtifact && panelMode === 'wide')
  const isMax = Boolean(artifactsOpen && selectedArtifact && panelMode === 'max')

  // Multi-tier markdown image path resolver (resolving artifacts, snapshots, and relative disk assets)
  const resolveMarkdownImageSrc = useCallback((src) => {
    if (!src || typeof src !== 'string') return ''
    if (src.startsWith('blob:') || src.startsWith('data:') || src.startsWith('http:') || src.startsWith('https:') || src.startsWith('media:')) {
      return src
    }
    const cleanName = src.split('?')[0].split(/[/\\]/).pop()
    if (!cleanName) return src

    // 1. Check generated deliverables/artifacts
    const matchedArt = (artifacts || []).find((a) => a.name === cleanName || a.path?.endsWith(cleanName))
    if (matchedArt?.path) {
      return resolveMediaSrc ? resolveMediaSrc(matchedArt.path, projectPath) : matchedArt.path
    }

    // 2. Check snapshot images in activity log
    for (const entry of (logEntries || [])) {
      const imgs = extractMediaFromEntry(entry)
      const matchedImg = imgs.find((img) => img.endsWith(cleanName) || img.includes(cleanName))
      if (matchedImg) {
        return resolveMediaSrc ? resolveMediaSrc(matchedImg, projectPath) : matchedImg
      }
    }

    // 3. Fallback to active experiment or project directory
    const effPath = project?.experiment_path || projectPath || project?.project_path || project?.path
    return resolveMediaSrc ? resolveMediaSrc(src, effPath) : src
  }, [artifacts, logEntries, project, projectPath, resolveMediaSrc])

  // Custom ReactMarkdown components matching true o5 Shape v4.html visual design language
  const markdownComponents = useMemo(() => ({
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
    },
    img({ src, alt, ...props }) {
      const resolved = resolveMarkdownImageSrc(src)
      const fileName = typeof src === 'string' ? src.split('?')[0].split(/[/\\]/).pop() : ''
      const title = alt || fileName || 'Image'

      return (
        <figure className="cg med-img" style={{ margin: '18px 0 28px' }}>
          <div
            className="med"
            onClick={() => onOpenMedia?.({ src: resolved, type: 'image', name: title })}
            style={{ cursor: 'zoom-in' }}
            title={`Click to view ${title} full screen`}
          >
            <img
              src={resolved}
              alt={alt || ''}
              loading="lazy"
              style={{ width: '100%', height: '100%', objectFit: 'contain', display: 'block' }}
              onError={(e) => {
                e.currentTarget.style.opacity = '0.5'
              }}
              {...props}
            />
            <i className="bar" />
          </div>
          <figcaption>
            <b
              onClick={() => onOpenMedia?.({ src: resolved, type: 'image', name: title })}
              style={{ cursor: 'pointer' }}
              title="Click to view full screen"
            >
              {title}
            </b>
            {fileName && title !== fileName && <span>{fileName}</span>}
            <span className="r">
              <button
                type="button"
                onClick={() => onOpenMedia?.({ src: resolved, type: 'image', name: title })}
                aria-label="Full screen"
                title="Full screen"
              >
                <Icon name="full" />
              </button>
            </span>
          </figcaption>
        </figure>
      )
    },
  }), [resolveMarkdownImageSrc, onOpenMedia])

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
            <nav className="path" aria-label="Location" style={{ display: 'flex', alignItems: 'center', flexWrap: 'nowrap', minWidth: 0, overflow: 'hidden' }}>
              {onBack && (
                <button type="button" className="gb back-btn" onClick={onBack} title="Back" aria-label="Back" style={{ flexShrink: 0 }}>
                  <Icon name="back" />
                </button>
              )}
              <span
                id="pw"
                role={hasWorld ? 'button' : undefined}
                tabIndex={hasWorld ? 0 : undefined}
                className={hasWorld ? 'ok' : 'no'}
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  display: 'inline-block',
                  maxWidth: '46%',
                  flex: '0 1 auto',
                  minWidth: 0,
                }}
                onClick={() => {
                  if (!hasWorld) return
                  const worldArt = artifacts.find(
                    (a) => WORLD_FORM_FILES.includes(a.name) || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                  )
                  if (worldArt) {
                    highlightArtifactInPanel(worldArt)
                  } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                    onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                  }
                }}
                onKeyDown={(e) => {
                  if (!hasWorld) return
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    const worldArt = artifacts.find(
                      (a) => WORLD_FORM_FILES.includes(a.name) || a.name.endsWith('.blend') || a.name.endsWith('.glb')
                    )
                    if (worldArt) {
                      highlightArtifactInPanel(worldArt)
                    } else if (hasWorld && (hasBlend || hasGlb) && onExplore) {
                      onExplore({ ...(project || {}), blend_path: blendPath, glb_path: glbPath })
                    }
                  }
                }}
                title={hasWorld ? (worldName ? `${worldName} — View simulation world stage` : 'View simulation world stage') : 'No world yet'}
              >
                {worldName}
              </span>
              <i style={{ flex: 'none', userSelect: 'none' }}>/</i>
              <h1
                id="ph"
                title={experimentTitle}
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  flex: '0 1 auto',
                  minWidth: 0,
                }}
              >
                {experimentTitle}
              </h1>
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
                aria-label="Toggle artifacts"
                title={artifactsOpen ? 'Hide artifacts' : 'Show artifacts'}
              >
                <Icon name="panel" />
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
                </div>
              )}

              {/* Chronological Stream Blocks (Interleaved groups, cards, figures, narrative matching v3) */}
              {(() => {
                const latestGroupId = isRunning
                  ? ([...streamBlocks].reverse().find((b) => b.type === 'activity_group')?.id || null)
                  : null
                return streamBlocks.map((block, blockIdx) => {
                if (block.type === 'user_bubble') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <div className="u">
                        <div className="bub">
                          {smart(block.text)}
                          {block.files && block.files.length > 0 && (
                            <div className="refs">
                              {block.files.map((file, i) => (
                                <ReferenceCard
                                  key={typeof file === 'string' ? `${file}-${i}` : `${file.name || 'ref'}-${i}`}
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
                        onClick={() => handleCopyMessage(block.text, block.id)}
                        aria-label="Copy prompt"
                        title="Copy prompt"
                      >
                        <Icon name={copiedMessageId === block.id ? 'check' : 'copy'} />
                      </button>
                    </div>
                  )
                }

                if (block.type === 'editorial_intro') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      {block.text && (
                        <div className="a">
                          <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                            {smart(block.text)}
                          </ReactMarkdown>
                        </div>
                      )}
                      {block.briefMetrics && block.briefMetrics.length > 0 && (
                        <div className="brief">
                          {block.briefMetrics.map((bm, i) => (
                            <span key={i}>
                              <b>{bm.value}</b> {bm.label}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                }

                if (block.type === 'world_card') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <div className="wcard">
                        <div className="wl">
                          <ToolIcon name="cube" />
                          <span>World</span>
                          <i>ready</i>
                        </div>
                        <p>{project?.world_description || project?.world_prompt}</p>
                        {Array.isArray(project?.world_chips) && project.world_chips.length > 0 && (
                          <div className="wchips">
                            {project.world_chips.map((chip, ci) => (
                              <span key={ci}>{chip}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  )
                }

                if (block.type === 'activity_group') {
                  const defaultOpen = Boolean(isRunning && latestGroupId && block.id === latestGroupId)
                  const isOpen = openGroups[block.id] !== undefined ? Boolean(openGroups[block.id]) : defaultOpen
                  const uniqueTools = Array.from(
                    new Set((block.steps.some((s) => !s.isNote) ? block.steps.filter((s) => !s.isNote) : block.steps).map((s) => s.tool || s.name))
                  ).slice(0, 3)
                  const summaryText = getGroupSummary(block.steps)

                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className={`m grp ${isOpen ? 'open' : ''}`}>
                      <button
                        type="button"
                        className="gh"
                        aria-expanded={isOpen}
                        onClick={() => toggleGroup(block.id, isOpen)}
                      >
                        <span className="gi">
                          {uniqueTools.map((tName, tIdx) => (
                            <ToolIcon key={tIdx} name={tName} />
                          ))}
                        </span>
                        <span className="ct">{summaryText}</span>
                        <Icon name="chev" className="ic" />
                      </button>
                      <div className="gbody">
                        {block.steps.map((s, sIdx) => (
                          s.isPhaseDivider ? (
                            <div key={`${block.id}-phase-${s.id || sIdx}-${sIdx}`} className="sr phase-div">
                              <span className="t">{s.label}</span>
                              {s.note ? <em>{s.note}</em> : null}
                            </div>
                          ) : (
                          <div key={`${block.id}-step-${s.id || sIdx}-${sIdx}`} className={`sr ${s.isError ? 'err' : ''}`}>
                            <ToolIcon name={s.tool} />
                            <span className="t">{s.label}</span>
                            {s.images && s.images.length > 0 && (
                              <span className="mr">
                                {s.images.map((imgSrc, imgIdx) => {
                                  const resolved = resolveMediaSrc ? resolveMediaSrc(imgSrc, projectPath) : imgSrc
                                  const isVid = /\.(mp4|webm|mov|mkv)$/i.test(imgSrc.split('?')[0])
                                  const fileName = imgSrc ? imgSrc.split('?')[0].split(/[/\\]/).pop() : ''
                                  const previewTitle = `Inspect ${fileName || (isVid ? 'video' : 'preview')}`
                                  return (
                                    <button
                                      key={imgIdx}
                                      type="button"
                                      className={`rf mini ${isVid ? 'rvid' : 'rimg'}`}
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        onOpenMedia?.({ src: resolved, type: isVid ? 'video' : 'image', name: fileName || s.label })
                                      }}
                                      title={previewTitle}
                                      aria-label={previewTitle}
                                    >
                                      {isVid ? (
                                        <video
                                          src={resolved}
                                          muted
                                          playsInline
                                          preload="metadata"
                                          onError={(e) => {
                                            const btn = e.currentTarget.closest('button')
                                            if (btn) btn.style.display = 'none'
                                          }}
                                        />
                                      ) : (
                                        <img
                                          src={resolved}
                                          alt={fileName || 'preview'}
                                          loading="lazy"
                                          onError={(e) => {
                                            const btn = e.currentTarget.closest('button')
                                            if (btn) btn.style.display = 'none'
                                          }}
                                        />
                                      )}
                                    </button>
                                  )
                                })}
                              </span>
                            )}
                            {s.detail && <em className={s.isError ? 'bad' : ''}>{s.detail}</em>}
                            <code className="tn">{STEP_TOOL_NAMES[s.tool] || (s.tool ? s.tool.replace(':', '_') : '')}</code>
                            {s.note && <p className={`sn ${s.noteKind || ''}`} title={s.note}>{s.note}</p>}
                            {s.progress != null && s.progress > 0 && s.progress < 100 && (
                              <i className="pg">
                                <b style={{ width: `${s.progress}%` }} />
                              </i>
                            )}
                          </div>
                          )
                        ))}
                      </div>
                    </div>
                  )
                }

                if (block.type === 'answered_question') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <div className="askd">
                        <Icon name="check" />
                        <span>{block.question}</span>
                        <b>{block.answer}</b>
                      </div>
                    </div>
                  )
                }

                if (block.type === 'in_stream_figure') {
                  const art = block.artifact
                  const kind = getArtifactKind(art.name)
                  const src = resolveMediaSrc ? resolveMediaSrc(art.path, projectPath, art.mtime_ms || art.mtime) : art.path
                  const isVideo = kind === 'v'
                  const is3D = kind === 'm'
                  const info = getArtifactInfo(art.name)
                  const vidKey = `${block.id || blockIdx}:${art.name}`
                  const isVidPlaying = Boolean(playingVideos[vidKey])

                  return (
                    <figure key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className={`cg ${isVideo ? 'vid' : is3D ? 'm3d' : ''}`}>
                      <div className="med">
                        {isVideo ? (
                          <video
                            ref={(el) => {
                              if (el) videoRefs.current[vidKey] = el
                              else delete videoRefs.current[vidKey]
                            }}
                            src={src}
                            controls
                            playsInline
                            preload="metadata"
                            onPlay={() => {
                              activeVideoKeyRef.current = vidKey
                              setPlayingVideos((prev) => ({ ...prev, [vidKey]: true }))
                            }}
                            onPause={() => {
                              setPlayingVideos((prev) => ({ ...prev, [vidKey]: false }))
                            }}
                            onEnded={() => {
                              setPlayingVideos((prev) => ({ ...prev, [vidKey]: false }))
                            }}
                            style={{ width: '100%', height: '100%', display: 'block' }}
                          />
                        ) : kind === 'p' ? (
                          <img
                            src={src}
                            alt={art.name}
                            loading="lazy"
                            style={{ width: '100%', height: '100%', objectFit: 'contain', display: 'block' }}
                          />
                        ) : (
                          <div style={{ display: 'grid', placeItems: 'center', height: '100%', color: 'var(--mut)' }}>
                            <ToolIcon name="cube" style={{ width: 48, height: 48, opacity: 0.8 }} />
                          </div>
                        )}
                        <i className="bar" />
                      </div>
                      <figcaption>
                        <b onClick={() => highlightArtifactInPanel(art, 'list')} title="Highlight in artifacts list">
                          {art.title || art.name}
                        </b>
                        <span title={info.sub || art.name}>
                          {art.title ? art.name : (info.sub || TYPE_NAMES[kind] || 'Deliverable')}
                        </span>
                        <span className="r">
                          {isVideo && (
                            <button
                              type="button"
                              onClick={() => {
                                const v = videoRefs.current[vidKey]
                                if (!v) return
                                activeVideoKeyRef.current = vidKey
                                v.paused ? v.play().catch(() => {}) : v.pause()
                              }}
                              aria-label={isVidPlaying ? 'Pause video' : 'Play video'}
                              title={isVidPlaying ? 'Pause' : 'Play'}
                            >
                              <Icon name={isVidPlaying ? 'pause' : 'play'} />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => onOpenMedia && onOpenMedia({ src, type: isVideo ? 'video' : 'image', name: art.name })}
                            aria-label="Full screen"
                            title="Full screen"
                          >
                            <Icon name="full" />
                          </button>
                        </span>
                      </figcaption>
                    </figure>
                  )
                }

                if (block.type === 'review_audit') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <details className="aud" open={!block.audit.isPass}>
                        <summary>
                          <Icon name="check" />
                          {block.audit.verdict}
                          {block.audit.score && <b>{block.audit.score}</b>}
                        </summary>
                        <ul>
                          {block.audit.items.map((item, i) => (
                            <li key={i}>
                              <Icon name="check" style={item.bad ? { color: 'var(--bad)' } : {}} />
                              {item.text}
                              <em className={item.bad ? 'bad' : ''}>{item.val}</em>
                            </li>
                          ))}
                        </ul>
                      </details>
                    </div>
                  )
                }

                if (block.type === 'stop_message') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <div className="a">
                        <p>{block.text}</p>
                      </div>
                      {block.finStats && (
                        <div className="fin" style={{ marginTop: 14 }}>
                          <Icon name="check" />
                          <span>
                            Stopped after <b>{block.finStats.duration}</b>
                          </span>
                          <i>{block.finStats.steps} steps, {block.finStats.files} files</i>
                        </div>
                      )}
                      <button
                        type="button"
                        className="mc"
                        onClick={() => handleCopyMessage(block.text, block.id)}
                        aria-label="Copy message"
                        title="Copy message"
                      >
                        <Icon name={copiedMessageId === block.id ? 'check' : 'copy'} />
                      </button>
                    </div>
                  )
                }

                if (block.type === 'answer_narrative') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m">
                      <div className="a">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={markdownComponents}
                        >
                          {smart(block.text)}
                        </ReactMarkdown>
                      </div>
                      <button
                        type="button"
                        className="mc"
                        onClick={() => handleCopyMessage(block.text, block.id)}
                        aria-label="Copy answer"
                        title="Copy answer"
                      >
                        <Icon name={copiedMessageId === block.id ? 'check' : 'copy'} />
                      </button>
                    </div>
                  )
                }

                if (block.type === 'tight_deliverables') {
                  return (
                    <div key={`${block.type}-${block.id || blockIdx}-${blockIdx}`} className="m tight">
                      {block.finStats && (
                        <div className="fin">
                          <Icon name="check" />
                          <span>
                            {block.finStats.stopped ? 'Stopped after' : 'Finished in'}{' '}
                            <b>{block.finStats.duration}</b>
                          </span>
                          <i>{block.finStats.steps} steps, {block.finStats.files} files</i>
                        </div>
                      )}

                      {block.files && block.files.length > 0 && (
                        <div className="atts">
                          {block.files.map((art, artIdx) => {
                            const { base, ext } = formatFilename(art.name)
                            const info = getArtifactInfo(art.name)
                            return (
                              <button
                                key={`deliv-${art.name || artIdx}-${artIdx}`}
                                type="button"
                                className="ac"
                                onClick={() => highlightArtifactInPanel(art, 'view')}
                                title={`${getArtifactSubtitle(art, info)}, ${formatFileSize(art.size, art.content)}`}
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

                    </div>
                  )
                }

                return null
              })
              })()}

              {/* In-Flight Skeleton Figure Placeholder (only shown while an actual media/world tool is running) */}
              {isRunning && !isLocallyStopped && activeStep && !activeStep.isPhase && (() => {
                const tool = activeStep.tool || ''
                let skelInfo = null
                if (/^(?:generate_world|build_mjcf|blend_to_mujoco)$/.test(tool)) {
                  const hasWorldDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (WORLD_FORM_FILES.includes(b.artifact?.name) || b.artifact?.type === 'world'))
                  if (!hasWorldDeliverable) {
                    skelInfo = {
                      title: worldName !== 'No world yet' ? worldName : 'World simulation stage',
                      type: 'model',
                      status: 'Building 3D scene…',
                    }
                  }
                } else if (/^(?:make_video_from_images|record_video)$/.test(tool)) {
                  const hasVidDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (b.artifact?.type === 'video' || b.artifact?.name?.endsWith('.mp4')))
                  if (!hasVidDeliverable) {
                    skelInfo = {
                      title: 'Simulation video',
                      type: 'video',
                      status: 'Encoding video…',
                    }
                  }
                } else if (/^(?:make_line_chart|make_scatter_chart|make_comparison_chart)$/.test(tool)) {
                  const hasPlotDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && (b.artifact?.name?.includes('curves') || b.artifact?.name?.includes('force') || b.artifact?.name?.endsWith('.png')))
                  if (!hasPlotDeliverable) {
                    skelInfo = {
                      title: 'Telemetry curve',
                      type: 'chart',
                      status: 'Plotting chart…',
                    }
                  }
                } else if (tool === 'export_model') {
                  const hasGlbDeliverable = streamBlocks.some((b) => b.type === 'deliverable_figure' && b.artifact?.name?.endsWith('.glb'))
                  if (!hasGlbDeliverable) {
                    skelInfo = {
                      title: '3D scene model',
                      type: 'model',
                      status: 'Exporting model…',
                    }
                  }
                }

                if (!skelInfo) return null

                return (
                  <figure className="m filled" key="inflight-skel" style={{ marginBottom: 24 }}>
                    <div className="med skel">
                      {skelInfo.type === 'video' ? (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M296 150l60 30-60 30z" fill="none" stroke="#33312e" strokeWidth="2" strokeLinejoin="round" />
                        </svg>
                      ) : skelInfo.type === 'chart' ? (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M50 24v296h570" fill="none" stroke="#2a2927" strokeWidth="1.5" />
                          <path d="M50 300c90 0 120-210 200-210s100 210 200 210h170" fill="none" stroke="#262523" strokeWidth="2" strokeDasharray="4 6" />
                        </svg>
                      ) : (
                        <svg viewBox="0 0 640 360" aria-hidden="true">
                          <path d="M320 80l90 50v100l-90 50-90-50V130z" fill="none" stroke="#33312e" strokeWidth="2" />
                          <path d="M230 130l90 50 90-50M320 180v100" stroke="#262523" strokeWidth="2" fill="none" />
                        </svg>
                      )}
                    </div>
                    <figcaption>
                      <b>{skelInfo.title}</b>
                      <span className="busy">{skelInfo.status}</span>
                    </figcaption>
                  </figure>
                )
              })()}

              {/* Error Notification */}
              {errorMessage && (
                <div className="m">
                  <div className="a" style={{ color: 'var(--bad)' }}>
                    <p>{errorMessage}</p>
                  </div>
                </div>
              )}
            </div>

            {/* Live Active Slot (#now) matching o5 Shape v4.html */}
            <div className={`col ${isWaitingForInput ? 'wt' : ''}`} id="now">
              {/* One quiet status line: what is happening now and how long it has been going */}
              {isRunning && (
                <div className="lc" role="status" aria-live="polite">
                  <span className="ll">
                    {isWaitingForInput
                      ? 'Waiting for you'
                      : (isCancelling || isLocallyStopped)
                      ? 'Stopping...'
                      : (activeStep && activeStep.label) || 'Working'}
                  </span>
                  {!isWaitingForInput && !isCancelling && !isLocallyStopped && activeStep && activeStep.detail && <span className="ld">{activeStep.detail}</span>}
                  <time>
                    {formatDigitalTimer(elapsedSeconds)}
                    {!isWaitingForInput && activeStep && typeof activeStep.etaSeconds === 'number' && activeStep.etaSeconds > 5
                      ? ` · about ${activeStep.etaSeconds >= 90 ? `${Math.round(activeStep.etaSeconds / 60)} min` : `${Math.round(activeStep.etaSeconds / 5) * 5} s`} left`
                      : ''}
                  </time>
                  {!isWaitingForInput && activeStep && typeof activeStep.progress === 'number' && activeStep.progress > 0 && activeStep.progress < 100 && (
                    <i className="pg"><b style={{ width: `${activeStep.progress}%` }} /></i>
                  )}
                </div>
              )}

              {/* A draft shows up as soon as it exists; the final replaces it */}
              {isRunning && (() => {
                const drafts = (Array.isArray(liveLog) ? liveLog : []).filter((e) => e.type === 'draft' && e.path)
                const d = drafts[drafts.length - 1]
                if (!d) return null
                const src = resolveMediaSrc ? resolveMediaSrc(d.path, projectPath) : d.path
                const isVid = /\.(mp4|webm|mov)$/i.test(d.path)
                return (
                  <figure className={`cg draft ${isVid ? 'vid' : ''}`}>
                    <div className="med">
                      {isVid
                        ? <video src={src} controls muted playsInline style={{ width: '100%', height: '100%', display: 'block' }} />
                        : <img src={src} alt={d.name} style={{ width: '100%', height: '100%', objectFit: 'contain', display: 'block' }} />}
                    </div>
                    <figcaption><b>Draft</b><span>{d.text}</span></figcaption>
                  </figure>
                )
              })()}

              {/* Interactive Question Card inside #now */}
              {activeQuestion && !answeredQuestions[activeQuestion.id] && !activeQuestion.answer && (
                (() => {
                  const isHeavy = isQuestionHeavy(activeQuestion)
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
                              onClick={() => submitQuestionChoice(activeQuestion, optText)}
                            >
                              {isHeavy ? (
                                <span className="oi">
                                  <ToolIcon name={optIcon || (/cloud/i.test(optText || '') ? 'cloud' : /local|device|cpu|machine/i.test(optText || '') ? 'term' : i === 0 ? 'cloud' : i === 1 ? 'term' : 'close')} />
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
            <div className={`dk ${isComputeMenuOpen ? 'cpx' : ''}`}>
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
                      <span className="t">{q.label || q.text || 'Attached reference'}</span>
                      <small>Queued</small>
                      <button
                        type="button"
                        onClick={() => {
                          setQueuedMessages((prev) => prev.filter((x) => x.id !== q.id))
                          onCancelGuidance?.(q.guidanceText || q.text || 'Use the attached files as additional references for the current build.')
                        }}
                        aria-label="Remove queued message"
                      >
                        <Icon name="close" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Active Execution / Waiting Status Bar (Moved to in-chat .lc in v4) */}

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
              {attachmentError && (
                <div role="status" style={{ color: '#f0b997', fontSize: 12, padding: '0 12px 8px' }}>
                  {attachmentError}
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
                    {computeConfig?.configured && (
                      <div className="cpo-ft">
                        <span className="cpo-sum" title={computeConfig.summary || 'Configured'}>
                          {computeConfig.summary}
                        </span>
                        <button
                          type="button"
                          className="cpo-edit"
                          onClick={(e) => {
                            e.stopPropagation()
                            setIsComputeMenuOpen(false)
                            window.dispatchEvent(new CustomEvent('o5:open-settings', { detail: { section: 'compute' } }))
                          }}
                        >
                          Configure
                        </button>
                      </div>
                    )}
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
                    title={`Cloud compute: ${COMPUTE_POLICIES[computePolicy]?.label || 'On device'}`}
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
            {selectedArtifact ? (() => {
              const liveSelected = artifacts.find(
                (a) =>
                  (selectedArtifact.relative_path && a.relative_path === selectedArtifact.relative_path) ||
                  a.path === selectedArtifact.path ||
                  a.name === selectedArtifact.name
              ) || selectedArtifact
              return (
              <ArtifactDetailViewer
                key={`${liveSelected.path || liveSelected.name || 'artifact'}-${liveSelected.mtime_ms || ''}`}
                artifact={liveSelected}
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
              )
            })() : (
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
                        {mediaItems.map((art, idx) => {
                          const info = getArtifactInfo(art.name)
                          const effProjPath = project?.experiment_path || projectPath || project?.project_path || project?.path
                          const src = resolveMediaSrc ? resolveMediaSrc(art.path, effProjPath, art.mtime_ms || art.mtime) : art.path
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={`media-${art.name || idx}-${idx}`}
                              data-id={art.name}
                              className={`f ${isFresh ? 'fresh' : ''} ${highlightedArtifactName === art.name ? 'hl' : ''}`}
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
                                <b>{art.title || art.name}</b>
                                <span>{getArtifactSubtitle(art, info)}</span>
                              </div>
                            </button>
                          )
                        })}

                        {primaryFiles.length > 0 && (
                          <div className="gl">Files</div>
                        )}

                        {primaryFiles.map((art, idx) => {
                          const { base, ext } = formatFilename(art.name)
                          const info = getArtifactInfo(art.name)
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={`primary-${art.name || idx}-${idx}`}
                              data-id={art.name}
                              className={`f fr ${isFresh ? 'fresh' : ''} ${highlightedArtifactName === art.name ? 'hl' : ''}`}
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
                          <button
                            type="button"
                            className="gl gl-toggle"
                            onClick={() => setShowSecondaryFiles((v) => !v)}
                            aria-expanded={showSecondaryFiles}
                          >
                            <span>Scripts &amp; fixtures</span>
                            <i>{secondaryFiles.length}</i>
                            <Icon name="chev" className={`ic ${showSecondaryFiles ? 'open' : ''}`} />
                          </button>
                        )}

                        {(showSecondaryFiles || (mediaItems.length === 0 && primaryFiles.length === 0) ? secondaryFiles : []).map((art, idx) => {
                          const { base, ext } = formatFilename(art.name)
                          const info = getArtifactInfo(art.name)
                          const isFresh = art.name === freshArtifact
                          return (
                            <button
                              type="button"
                              key={`secondary-${art.name || idx}-${idx}`}
                              data-id={art.name}
                              className={`f fr ${isFresh ? 'fresh' : ''} ${highlightedArtifactName === art.name ? 'hl' : ''}`}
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
                                  key={`ref-${typeof ref === 'string' ? ref : ref.name || idx}-${idx}`}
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
