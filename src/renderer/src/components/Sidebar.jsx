import { useState, useMemo, memo } from 'react'
import ProjectMenu from './ProjectMenu'

function formatRelativeTime(timestamp) {
  if (!timestamp) return ''
  const ms = timestamp > 1e11 ? timestamp : timestamp * 1000
  const diffSec = Math.floor((Date.now() - ms) / 1000)
  if (diffSec < 60) return 'Just now'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHours = Math.floor(diffMin / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  const diffDays = Math.floor(diffHours / 24)
  if (diffDays < 7) return `${diffDays}d ago`
  const date = new Date(ms)
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

const ProjectCardItem = memo(function ProjectCardItem({
  project,
  isSelected,
  isActuallyGenerating,
  onSelectProject,
  onRenameProject,
  onDeleteProject,
}) {
  const promptPreview = project.prompt
    ? project.prompt.length > 55 ? project.prompt.slice(0, 55) + '…' : project.prompt
    : project.slug.split('__')[0].replace(/_/g, ' ')
  const relTime = formatRelativeTime(project.created)

  return (
    <div
      className={`project-card project-item${isSelected ? ' active' : ''}${isActuallyGenerating ? ' generating' : ''}`}
      onClick={() => onSelectProject(project)}
    >
      <div className="project-card-icon-wrap">
        {isActuallyGenerating ? (
          <div className="sidebar-spinner" title="Generating..." />
        ) : isSelected ? (
          // Solid open folder when active/selected (inside this project)
          <svg
            className="project-folder-svg"
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
          >
            <path d="M4.5 4h5.086a1 1 0 0 1 .707.293L11.707 5.707A1 1 0 0 0 12.414 6H19.5a2.5 2.5 0 0 1 2.5 2.5V10H2V6.5A2.5 2.5 0 0 1 4.5 4z" fill="currentColor" opacity="0.65" />
            <path d="M2.5 10h19a1 1 0 0 1 .97 1.24l-2.25 8.5A1.5 1.5 0 0 1 18.76 21H5.24a1.5 1.5 0 0 1-1.46-1.26L1.53 11.24A1 1 0 0 1 2.5 10z" fill="currentColor" />
          </svg>
        ) : (
          // Solid closed folder when unselected
          <svg
            className="project-folder-svg"
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="currentColor"
          >
            <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
          </svg>
        )}
      </div>

      <div className="project-card-content">
        <div className="project-card-header">
          <span className="project-title" title={project.prompt || project.slug}>
            {promptPreview}
          </span>
          {!isActuallyGenerating && (
            <ProjectMenu
              project={project}
              onRename={onRenameProject}
              onDelete={onDeleteProject}
            />
          )}
        </div>

        <div className="project-card-meta">
          {relTime && <span className="project-meta-time">{relTime}</span>}
          {relTime && (isActuallyGenerating || project.status === 'failed' || project.status === 'error' || project.status === 'interrupted' || project.has_blend || project.has_glb || project.has_scene) && (
            <span className="project-meta-sep">•</span>
          )}

          {isActuallyGenerating ? (
            <span className="project-meta-status generating">Generating…</span>
          ) : project.status === 'error' || project.status === 'failed' ? (
            <span className="project-meta-status failed">Failed</span>
          ) : project.status === 'interrupted' ? (
            <span className="project-meta-status interrupted">Interrupted</span>
          ) : (project.has_blend || project.has_glb || project.has_scene) ? (
            <span className="project-meta-badge project-badge">3D</span>
          ) : null}
        </div>
      </div>
    </div>
  )
})

export default function Sidebar({
  projects,
  selectedSlug,
  generatingSlug,
  isGenerating,
  isCollapsed = false,
  onToggleCollapse,
  backendReady = true,
  onNewProject,
  onSelectProject,
  onRenameProject,
  onDeleteProject,
}) {
  const [showSearch, setShowSearch] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')

  const sortedProjects = useMemo(() => {
    return [...projects].sort((a, b) => {
      // 1. Pinned active generating project check
      const aIsGenerating = Boolean(isGenerating && (a.slug === generatingSlug || (!generatingSlug && a.status === 'generating')))
      const bIsGenerating = Boolean(isGenerating && (b.slug === generatingSlug || (!generatingSlug && b.status === 'generating')))
      if (aIsGenerating !== bIsGenerating) return bIsGenerating ? 1 : -1

      // 2. Otherwise newest created to oldest
      const aTime = Number(a.created || 0)
      const bTime = Number(b.created || 0)
      return bTime - aTime
    })
  }, [projects, isGenerating, generatingSlug])

  const filteredProjects = useMemo(() => {
    if (!showSearch || !searchQuery.trim()) return sortedProjects
    const q = searchQuery.toLowerCase().trim()
    return sortedProjects.filter((p) => {
      const promptMatch = p.prompt && p.prompt.toLowerCase().includes(q)
      const slugMatch = p.slug && p.slug.toLowerCase().includes(q)
      return promptMatch || slugMatch
    })
  }, [sortedProjects, searchQuery, showSearch])

  // ── 1. Collapsed State: Sleek 56px Icon Rail ────────────────────────
  if (isCollapsed) {
    return (
      <aside className="sidebar is-collapsed" aria-label="Collapsed Navigation">
        <div className="sidebar-rail-top">
          <button
            type="button"
            className="sidebar-rail-btn"
            onClick={onToggleCollapse}
            title="Expand Sidebar (Ctrl+B)"
            aria-label="Expand sidebar"
          >
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <path d="M9 3v18" />
            </svg>
          </button>

          <div className="sidebar-rail-divider" />

          {/* Prominent Circular Quick New Project */}
          <button
            type="button"
            className="sidebar-rail-btn new-project-circle"
            onClick={onNewProject}
            title="New Project"
            aria-label="Create new project"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="4.5" x2="12" y2="19.5" />
              <line x1="4.5" y1="12" x2="19.5" y2="12" />
            </svg>
          </button>

          {/* Projects View */}
          <button
            type="button"
            className="sidebar-rail-btn"
            onClick={onToggleCollapse}
            title={selectedSlug ? "Projects (active project open)" : "Projects"}
            aria-label="Open projects list"
          >
            {selectedSlug ? (
              // Solid open folder when inside an active project (like macOS)
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none">
                <path d="M4.5 4h5.086a1 1 0 0 1 .707.293L11.707 5.707A1 1 0 0 0 12.414 6H19.5a2.5 2.5 0 0 1 2.5 2.5V10H2V6.5A2.5 2.5 0 0 1 4.5 4z" fill="currentColor" opacity="0.65" />
                <path d="M2.5 10h19a1 1 0 0 1 .97 1.24l-2.25 8.5A1.5 1.5 0 0 1 18.76 21H5.24a1.5 1.5 0 0 1-1.46-1.26L1.53 11.24A1 1 0 0 1 2.5 10z" fill="currentColor" />
              </svg>
            ) : (
              // Solid closed folder when unselected
              <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor">
                <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
              </svg>
            )}
          </button>
        </div>
      </aside>
    )
  }

  // ── 2. Expanded State: Full, Comfortable Workspace Sidebar ──────────
  return (
    <aside className="sidebar is-expanded">
      {/* ── Header ────────────────────────────────────────────── */}
      <div className="sidebar-header">
        <div className="sidebar-brand-row">
          <div className="sidebar-brand">
            <span className="sidebar-app-name">o5 Shape</span>
          </div>

          <div className="sidebar-header-actions">
            <button
              type="button"
              className={`sidebar-icon-btn${showSearch ? ' active' : ''}`}
              onClick={() => {
                setShowSearch((prev) => {
                  if (prev) setSearchQuery('')
                  return !prev
                })
              }}
              title={showSearch ? 'Close search' : 'Search projects'}
              aria-label="Search projects"
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
            </button>

            <button
              type="button"
              className="sidebar-icon-btn"
              onClick={onToggleCollapse}
              title="Collapse Sidebar (Ctrl+B)"
              aria-label="Collapse sidebar"
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="3" width="18" height="18" rx="2" />
                <path d="M9 3v18" />
              </svg>
            </button>
          </div>
        </div>

        {/* ── Comfy Curvy New Project Pill ────────────────────────── */}
        <button
          type="button"
          className="sidebar-new-btn"
          onClick={onNewProject}
          title="Create new project"
        >
          <svg
            className="sidebar-new-btn-icon"
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <line x1="12" y1="4.5" x2="12" y2="19.5" />
            <line x1="4.5" y1="12" x2="19.5" y2="12" />
          </svg>
          <span className="sidebar-new-btn-title">New project</span>
        </button>

        {/* ── Toggleable Search / Filter Bar (Only open when requested) ── */}
        {showSearch && (
          <div className="sidebar-search-wrap">
            <svg className="sidebar-search-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="11" cy="11" r="8" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
            <input
              type="text"
              className="sidebar-search-input"
              placeholder="Search projects..."
              value={searchQuery}
              autoFocus
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  setSearchQuery('')
                  setShowSearch(false)
                }
              }}
            />
            <button
              type="button"
              className="sidebar-search-clear"
              onClick={() => {
                if (searchQuery) {
                  setSearchQuery('')
                } else {
                  setShowSearch(false)
                }
              }}
              title="Close search"
              aria-label="Close search"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
        )}
      </div>

      {/* ── Section Title ─────────────────────────────────────── */}
      <div className="sidebar-section-header">
        <span className="sidebar-section-label">
          {showSearch && searchQuery ? 'Search Results' : 'Recent'}
        </span>
      </div>

      {/* ── Projects List ─────────────────────────────────────── */}
      <div className="sidebar-projects">
        {filteredProjects.length === 0 ? (
          <div className="sidebar-empty">
            <div className="sidebar-empty-icon-wrap">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" opacity="0.8">
                <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
              </svg>
            </div>
            <div className="sidebar-empty-title">
              {searchQuery ? 'No matching projects' : 'No projects yet'}
            </div>
            <div className="sidebar-empty-sub">
              {searchQuery ? 'Try a different keyword' : 'Create your first 3D world'}
            </div>
          </div>
        ) : (
          filteredProjects.map((p) => {
            const isSelected = selectedSlug === p.slug
            const isActuallyGenerating = Boolean(isGenerating && (p.slug === generatingSlug || (!generatingSlug && p.status === 'generating')))

            return (
              <ProjectCardItem
                key={p.slug}
                project={p}
                isSelected={isSelected}
                isActuallyGenerating={isActuallyGenerating}
                onSelectProject={onSelectProject}
                onRenameProject={onRenameProject}
                onDeleteProject={onDeleteProject}
              />
            )
          })
        )}
      </div>
    </aside>
  )
}
