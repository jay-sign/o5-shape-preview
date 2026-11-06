import React, { memo } from 'react'

export const DeliverableFigure = memo(function DeliverableFigure({
  artifact,
  onOpenMedia,
  onExplore
}) {
  if (!artifact) return null

  const { name, src, meta = '', type = 'image' } = artifact
  const isVideo = type === 'video' || /\.(mp4|webm|mov)$/i.test(src || name)
  const is3D = type === '3d' || /\.(glb|gltf|blend)$/i.test(src || name)
  const isImg = type === 'image' || /\.(png|jpe?g|webp|gif|svg)$/i.test(src || name)

  // Non-media deliverables (code, JSON, logs) belong in the Deliverables rail, not as 16:9 media cards
  if (!isVideo && !is3D && !isImg) {
    return null
  }

  return (
    <figure className="o5-media-card">
      <div className="o5-med-container">
        {isVideo ? (
          <video
            src={src}
            controls
            playsInline
            preload="metadata"
            style={{ width: '100%', height: '100%', objectFit: 'contain' }}
          />
        ) : is3D ? (
          <div className="o5-3d-card-inner">
            <div className="o5-3d-cube-icon">
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
                <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
                <line x1="12" y1="22.08" x2="12" y2="12" />
              </svg>
            </div>
            <button
              type="button"
              className="explore-btn o5-3d-explore-pill"
              onClick={() => onExplore?.(src)}
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
                <polygon points="5 3 19 12 5 21 5 3" />
              </svg>
              Explore 3D Environment
            </button>
          </div>
        ) : isImg ? (
          <img
            src={src}
            alt={name}
            onClick={() => onOpenMedia?.({ src, type: 'image', name })}
            style={{ cursor: 'pointer', width: '100%', height: '100%', objectFit: 'contain' }}
          />
        ) : (
          <div className="o5-generic-doc-box">
            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
            </svg>
            <span style={{ fontSize: '12px', fontFamily: 'var(--font-jetbrains)', color: '#a0aab8' }}>
              {name}
            </span>
          </div>
        )}
        <i className="bar" />
      </div>

      <figcaption className="o5-figcaption">
        <b>{name}</b>
        <span>{meta || (isVideo ? 'Simulation Video' : is3D ? '3D Scene Asset' : 'Telemetry Plot')}</span>
        <span className="r">
          <button
            type="button"
            title={is3D ? "Explore 3D Environment" : "Expand view"}
            aria-label={is3D ? "Explore 3D Environment" : "Expand view"}
            onClick={() => is3D ? onExplore?.(src) : onOpenMedia?.({ src, type: isVideo ? 'video' : 'image', name })}
          >
            {is3D ? (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                <polygon points="5 3 19 12 5 21 5 3" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                <path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3" />
              </svg>
            )}
          </button>
        </span>
      </figcaption>
    </figure>
  )
})
