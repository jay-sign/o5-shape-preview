import React, { memo } from 'react'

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

export const UserMessageCard = memo(function UserMessageCard({
  prompt = '',
  files = [],
  projectPath,
  onOpenMedia
}) {
  if (!prompt) return null

  // Format prompt paragraphs cleanly
  const paragraphs = prompt
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean)

  const validFiles = (files || []).filter(Boolean)

  return (
    <div className="o5-user-msg-wrap">
      <div className="o5-user-bubble">
        {paragraphs.map((para, i) => {
          const isConstraint = para.startsWith('*')
          return (
            <p key={i} className={isConstraint ? 'constraint' : ''}>
              {para}
            </p>
          )
        })}

        {validFiles.length > 0 && (
          <div className="o5-chips">
            {validFiles.map((file, i) => {
              const name = typeof file === 'string' ? file.split(/[\\/]/).pop() : file.name || 'file'
              const filePath = typeof file === 'string' ? file : file?.previewUrl || file?.path || ''
              const mediaSrc = typeof file === 'object' && file?.previewUrl ? file.previewUrl : resolveMediaUrl(filePath, projectPath)
              const isImg = /\.(png|jpg|jpeg|webp|gif|svg)$/i.test(name) || (typeof file === 'object' && file?.type?.startsWith('image/'))
              return (
                <span
                  key={i}
                  className="o5-chip"
                  onClick={() => isImg && onOpenMedia?.({ src: mediaSrc, type: 'image', name })}
                  title={name}
                  style={{ cursor: isImg && onOpenMedia ? 'pointer' : 'default' }}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                    {isImg ? (
                      <rect x="3" y="3" width="18" height="18" rx="2" />
                    ) : (
                      <>
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </>
                    )}
                  </svg>
                  {name}
                </span>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
})
