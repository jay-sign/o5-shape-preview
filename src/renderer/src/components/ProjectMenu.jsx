import { useState, useRef, useEffect, useCallback } from 'react'
import { createPortal } from 'react-dom'

export default function ProjectMenu({ project, onRename, onDelete, disableDelete = false }) {
  const [open, setOpen] = useState(false)
  const [coords, setCoords] = useState(null)
  const btnRef = useRef(null)
  const menuRef = useRef(null)

  const updatePosition = useCallback(() => {
    if (btnRef.current) {
      const rect = btnRef.current.getBoundingClientRect()
      const menuHeight = 78
      const fitsBelow = rect.bottom + 4 + menuHeight <= window.innerHeight
      setCoords({
        top: fitsBelow ? rect.bottom + 4 : Math.max(8, rect.top - menuHeight - 4),
        right: Math.max(8, window.innerWidth - rect.right),
      })
    }
  }, [])

  useEffect(() => {
    if (!open) return

    updatePosition()

    const handleClickOutside = (e) => {
      if (
        menuRef.current && !menuRef.current.contains(e.target) &&
        btnRef.current && !btnRef.current.contains(e.target)
      ) {
        setOpen(false)
      }
    }

    const handleScrollOrResize = () => {
      setOpen(false)
    }

    document.addEventListener('mousedown', handleClickOutside, true)
    window.addEventListener('scroll', handleScrollOrResize, true)
    window.addEventListener('resize', handleScrollOrResize)

    return () => {
      document.removeEventListener('mousedown', handleClickOutside, true)
      window.removeEventListener('scroll', handleScrollOrResize, true)
      window.removeEventListener('resize', handleScrollOrResize)
    }
  }, [open, updatePosition])

  const handleToggle = (e) => {
    e.stopPropagation()
    if (!open && btnRef.current) {
      const rect = btnRef.current.getBoundingClientRect()
      const menuHeight = 78
      const fitsBelow = rect.bottom + 4 + menuHeight <= window.innerHeight
      setCoords({
        top: fitsBelow ? rect.bottom + 4 : Math.max(8, rect.top - menuHeight - 4),
        right: Math.max(8, window.innerWidth - rect.right),
      })
    }
    setOpen((prev) => !prev)
  }

  const handleRename = (e) => {
    e.stopPropagation()
    setOpen(false)
    onRename?.(project)
  }

  const handleDelete = (e) => {
    e.stopPropagation()
    setOpen(false)
    onDelete?.(project)
  }

  return (
    <div className="project-menu-wrapper">
      <button
        ref={btnRef}
        className={`project-menu-btn${open ? ' active' : ''}`}
        onClick={handleToggle}
        title="Project options"
        aria-label="Project options"
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12" cy="12" r="1.8" />
          <circle cx="19" cy="12" r="1.8" />
          <circle cx="5" cy="12" r="1.8" />
        </svg>
      </button>

      {open && coords && createPortal(
        <div
          ref={menuRef}
          className="project-menu-dropdown"
          style={{
            position: 'fixed',
            top: `${coords.top}px`,
            right: `${coords.right}px`,
            margin: 0,
            zIndex: 99999,
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <button className="project-menu-item" onClick={handleRename}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
            </svg>
            <span>Rename</span>
          </button>
          {!disableDelete && (
            <button className="project-menu-item danger" onClick={handleDelete}>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 6h18" />
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
              </svg>
              <span>Delete</span>
            </button>
          )}
        </div>,
        document.body
      )}
    </div>
  )
}
