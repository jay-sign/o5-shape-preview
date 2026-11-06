import React from 'react'
import ToolIcon, { Icon } from './ToolIcon'

export function PaperSvg() {
  return (
    <svg viewBox="0 0 40 52" aria-hidden="true" style={{ width: '100%', height: '100%', display: 'block' }}>
      <rect x=".5" y=".5" width="39" height="51" rx="3" fill="#f1eee6" stroke="#cfc9bd" />
      <rect x="6" y="8" width="16" height="3" rx="1.5" fill="#2a2926" />
      <path d="M6 17h28M6 22h28M6 27h20" stroke="#b8b3a7" strokeWidth="2" strokeLinecap="round" />
      <rect x="6" y="34" width="28" height="11" rx="2" fill="#e3dfd3" />
    </svg>
  )
}

export function isImageFile(file) {
  const name = typeof file === 'string' ? file : file?.name || ''
  const type = typeof file === 'object' ? file?.type || '' : ''
  return type.startsWith('image/') || /\.(png|jpe?g|webp|gif|svg)$/i.test(name)
}

export function isPdfOrDoc(file) {
  const name = typeof file === 'string' ? file : file?.name || ''
  const type = typeof file === 'object' ? file?.type || '' : ''
  return type === 'application/pdf' || /\.(pdf|spec)$/i.test(name)
}

export default function ReferenceCard({
  file,
  mini = false,
  onOpen,
  onRemove,
  resolveMediaSrc,
  projectPath,
}) {
  const name = typeof file === 'string' ? file.split(/[\\/]/).pop() : file?.name || 'File'
  const isImg = isImageFile(file)
  const isPdf = isPdfOrDoc(file)
  const mc = mini ? ' mini' : ''

  let imgSrc = null
  if (isImg) {
    if (file?.url) {
      imgSrc = file.url
    } else if (file?.path) {
      imgSrc = resolveMediaSrc ? resolveMediaSrc(file.path, projectPath) : file.path
    } else if (typeof file === 'string') {
      imgSrc = resolveMediaSrc ? resolveMediaSrc(file, projectPath) : file
    }
  }

  const cardContent = isImg ? (
    <button
      type="button"
      className={`rf rimg${mc}`}
      onClick={() => onOpen?.(file)}
      title={name}
      aria-label={name}
    >
      {imgSrc ? (
        <img src={imgSrc} alt={name} loading="lazy" />
      ) : (
        <div style={{ width: '100%', height: '100%', display: 'grid', placeItems: 'center', background: '#141413' }}>
          <ToolIcon name="eye" style={{ width: mini ? 14 : 20, height: mini ? 14 : 20, opacity: 0.6 }} />
        </div>
      )}
    </button>
  ) : isPdf ? (
    <button
      type="button"
      className={`rf rpdf${mc}`}
      onClick={() => onOpen?.(file)}
      title={name}
      aria-label={name}
    >
      <PaperSvg />
    </button>
  ) : (
    <button
      type="button"
      className={`rf rchip${mc}`}
      onClick={() => onOpen?.(file)}
      title={name}
      aria-label={name}
    >
      <ToolIcon name="code" style={{ width: mini ? 12 : 14, height: mini ? 12 : 14 }} />
      <b>{name}</b>
    </button>
  )

  if (onRemove) {
    return (
      <div className="at">
        {cardContent}
        <button
          type="button"
          className="atx"
          onClick={(e) => {
            e.stopPropagation()
            onRemove(file)
          }}
          aria-label={`Remove attachment ${name}`}
          title="Remove"
        >
          <Icon name="close" />
        </button>
      </div>
    )
  }

  return cardContent
}
