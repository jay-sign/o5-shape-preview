import { useState, useRef, useEffect } from 'react'

export default function ProjectMenu({ project, onRename, onDelete }) {
  const [open, setOpen] = useState(false)
  const menuRef = useRef(null)

  useEffect(() => {
    if (!open) return
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [open])

  const handleToggle = (e) => {
    e.stopPropagation()
    setOpen((prev) => !prev)
  }

  const handleRename = (e) => {
    e.stopPropagation()
    setOpen(false)
    onRename(project)
  }

  const handleDelete = (e) => {
    e.stopPropagation()
    setOpen(false)
    onDelete(project)
  }

  return (
    <div className="project-menu-wrapper" ref={menuRef}>
      <button
        className={`project-menu-btn${open ? ' active' : ''}`}
        onClick={handleToggle}
        title="Project options"
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12" cy="12" r="1.8" />
          <circle cx="19" cy="12" r="1.8" />
          <circle cx="5" cy="12" r="1.8" />
        </svg>
      </button>

      {open && (
        <div className="project-menu-dropdown">
          <button className="project-menu-item" onClick={handleRename}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
            </svg>
            <span>Rename</span>
          </button>
          <button className="project-menu-item danger" onClick={handleDelete}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 6h18" />
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
            </svg>
            <span>Delete</span>
          </button>
        </div>
      )}
    </div>
  )
}
