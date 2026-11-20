import React, { memo, useState, useEffect } from 'react'

function formatSeconds(sec = 0) {
  const s = Math.max(0, Math.floor(sec || 0))
  const hrs = Math.floor(s / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

function resolveMediaUrl(src, projectPath) {
  if (!src) return ''
  if (src.startsWith('http://') || src.startsWith('https://') || src.startsWith('data:') || src.startsWith('media://') || src.startsWith('blob:')) {
    return src
  }
  let fullPath = src
  if (projectPath && !src.startsWith('/') && !src.includes(':')) {
    const cleanProjectPath = projectPath.replace(/\\/g, '/').replace(/\/$/, '')
    const cleanImgSrc = src.replace(/\\/g, '/').replace(/^\.\//, '')
    fullPath = `${cleanProjectPath}/${cleanImgSrc}`
  }
  const cleanPath = fullPath.replace(/\\/g, '/')
  return `media://local/${encodeURIComponent(cleanPath)}`
}

export const CollapsibleWorkLog = memo(function CollapsibleWorkLog({
  entries = [],
  isGenerating = false,
  startTime,
  duration,
  defaultOpen,
  formatActivity,
  onOpenImage,
  projectPath,
  project
}) {
  const [elapsed, setElapsed] = useState(0)
  const [isOpen, setIsOpen] = useState(() => defaultOpen !== undefined ? defaultOpen : isGenerating)

  useEffect(() => {
    if (!startTime) return
    const update = () => {
      setElapsed(Math.max(0, Math.floor((Date.now() - startTime) / 1000)))
    }
    update()
    if (!isGenerating) return
    const timer = setInterval(update, 1000)
    return () => clearInterval(timer)
  }, [startTime, isGenerating])

  if (!entries || entries.length === 0) return null

  const displayTime = duration || (elapsed > 0 ? formatSeconds(elapsed) : formatSeconds(entries.length * 4))
  const summaryText = isGenerating
    ? `Running for ${formatSeconds(elapsed)}, ${entries.length} steps`
    : `Worked for ${displayTime}, ${entries.length} steps`

  const firstEntryTime = entries[0]?.time || (entries[0]?.timestamp ? entries[0].timestamp : null)

  return (
    <details className="o5-work" open={isOpen} onToggle={(e) => setIsOpen(e.currentTarget.open)}>
      <summary>
        <svg className="ic-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="9 18 15 12 9 6" />
        </svg>
        <span>{summaryText}</span>
        <time>{displayTime}</time>
      </summary>
      <ul>
        {entries.map((entry, idx) => {
          const formatted = formatActivity ? formatActivity(entry, project) : null
          const label = formatted?.label || entry.label || entry.name || entry.tool || entry.type || 'Step'
          const detail = formatted?.detail || entry.detail || entry.text || entry.phase || ''
          const isFailed = entry.status === 'failed' || !!entry.error || entry.ok === false

          // Calculate clean relative timestamp
          let stepSec = idx * 4
          if (entry.time && firstEntryTime && entry.time >= firstEntryTime) {
            stepSec = Math.floor(entry.time - firstEntryTime)
          } else if (typeof entry.elapsed === 'number') {
            stepSec = Math.floor(entry.elapsed)
          }
          const stepTime = formatSeconds(stepSec)
          const images = entry.images || (entry.preview ? [entry.preview] : [])

          return (
            <li key={idx} className={isFailed ? 'is-failed' : ''}>
              <time>{stepTime}</time>
              <span>
                <b>{label}</b>
                {detail && ` (${detail})`}
                {images.length > 0 && (
                  <div className="work-log-thumbs">
                    {images.map((imgSrc, imgIdx) => {
                      const resolved = resolveMediaUrl(imgSrc, projectPath)
                      return (
                        <img
                          key={imgIdx}
                          src={resolved}
                          alt="Render preview"
                          onClick={(e) => {
                            e.stopPropagation()
                            onOpenImage?.(resolved)
                          }}
                          className="work-log-thumb-img"
                          title="Click to view full preview"
                        />
                      )
                    })}
                  </div>
                )}
              </span>
            </li>
          )
        })}
      </ul>
    </details>
  )
})
