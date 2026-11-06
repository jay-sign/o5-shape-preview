import React, { memo } from 'react'

function formatBytes(bytes) {
  if (typeof bytes === 'string') return bytes
  if (!bytes || typeof bytes !== 'number' || isNaN(bytes)) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function getFileDetails(filename = '', item = {}) {
  const ext = (filename.split('.').pop() || '').toLowerCase()
  const formattedSize = formatBytes(item.size)

  if (['mp4', 'webm', 'mov', 'avi'].includes(ext)) {
    return {
      extUpper: 'MP4',
      meta: formattedSize || 'Video',
      color: '#60a5fa',
      icon: (
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polygon points="5 3 19 12 5 21 5 3" />
        </svg>
      )
    }
  }

  if (['glb', 'gltf', 'blend', 'obj'].includes(ext)) {
    return {
      extUpper: ext === 'blend' ? 'BLEND' : 'GLB',
      meta: formattedSize || '3D',
      color: '#c084fc',
      icon: (
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
        </svg>
      )
    }
  }

  if (['csv', 'tsv', 'parquet'].includes(ext)) {
    return {
      extUpper: 'CSV',
      meta: formattedSize || 'Data',
      color: '#4ade80',
      icon: (
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <line x1="18" y1="20" x2="18" y2="10" />
          <line x1="12" y1="20" x2="12" y2="4" />
          <line x1="6" y1="20" x2="6" y2="14" />
        </svg>
      )
    }
  }

  if (['json', 'py', 'js', 'yaml', 'yml', 'xml'].includes(ext)) {
    return {
      extUpper: ext.toUpperCase(),
      meta: formattedSize || 'Config',
      color: '#facc15',
      icon: (
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="16 18 22 12 16 6" />
          <polyline points="8 6 2 12 8 18" />
        </svg>
      )
    }
  }

  if (['png', 'jpg', 'jpeg', 'webp', 'svg'].includes(ext)) {
    return {
      extUpper: 'IMG',
      meta: formattedSize || 'Image',
      color: '#f472b6',
      icon: (
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <circle cx="8.5" cy="8.5" r="1.5" />
          <polyline points="21 15 16 10 5 21" />
        </svg>
      )
    }
  }

  return {
    extUpper: 'MD',
    meta: formattedSize || 'Doc',
    color: '#94a3b8',
    icon: (
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      </svg>
    )
  }
}

export const FloatingShapeWidget = memo(function FloatingShapeWidget({
  artifacts = [],
  changes = [],
  isGenerating = false,
  isOpen = true,
  onToggle,
  onOpenArtifact,
  onExplore
}) {
  const rawList = artifacts && artifacts.length > 0 ? artifacts : changes
  const normalizedList = (rawList || [])
    .map((item) => {
      if (!item) return null
      if (typeof item === 'string') return { name: item, path: item }
      return {
        name: item.name || item.filename || item.path?.split(/[\\/]/).pop() || 'deliverable',
        path: item.path || item.name,
        ext: item.ext || item.name?.split('.').pop(),
        size: item.size
      }
    })
    .filter(Boolean)

  const seen = new Set()
  const artifactItems = normalizedList.filter((item) => {
    if (seen.has(item.name)) return false
    seen.add(item.name)
    return true
  })

  const count = artifactItems.length

  const handleItemClick = (item) => {
    const ext = (item.name.split('.').pop() || '').toLowerCase()
    if (['glb', 'gltf', 'blend'].includes(ext) && onExplore) {
      onExplore(item.path || item.name)
    } else if (['mp4', 'webm', 'png', 'jpg', 'jpeg'].includes(ext) && onOpenArtifact) {
      onOpenArtifact({
        src: item.path || item.name,
        type: ['mp4', 'webm'].includes(ext) ? 'video' : 'image',
        name: item.name
      })
    } else if (window?.api?.openFile && item.path) {
      window.api.openFile(item.path)
    }
  }

  return (
    <aside
      className={`o5-artifacts-dock ${isOpen ? 'open' : 'collapsed'}`}
      aria-label="Experiment deliverables"
    >
      <div className="dock-header">
        <div className="dock-header-title">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
          </svg>
          <span>Deliverables</span>
          {count > 0 && <span className="dock-count-badge">{count}</span>}
        </div>

        {onToggle && (
          <button
            type="button"
            className="dock-collapse-btn"
            onClick={onToggle}
            title="Close panel"
            aria-label="Close panel"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        )}
      </div>

      <div className="dock-body">
        {artifactItems.length === 0 ? (
          <div className="dock-empty-state">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
            </svg>
            <span>{isGenerating ? 'Artifacts stream here as generated…' : 'No deliverables recorded for this run'}</span>
          </div>
        ) : (
          <div className="dock-files-list">
            {artifactItems.map((item, idx) => {
              const details = getFileDetails(item.name, item)
              return (
                <div
                  key={idx}
                  className="dock-file-item"
                  onClick={() => handleItemClick(item)}
                  title={item.name}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      handleItemClick(item)
                    }
                  }}
                >
                  <div className="dock-file-ic" style={{ color: details.color }}>
                    {details.icon}
                  </div>
                  <span className="dock-file-name">{item.name}</span>
                  <span className="dock-file-badge">{details.meta || details.extUpper}</span>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </aside>
  )
})
