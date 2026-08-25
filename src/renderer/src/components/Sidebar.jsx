import { useMemo } from 'react'
import ProjectMenu from './ProjectMenu'

export default function Sidebar({
  projects,
  selectedSlug,
  generatingSlug,
  isGenerating,
  onNewProject,
  onSelectProject,
  onRenameProject,
  onDeleteProject,
}) {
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

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <button
          className="sidebar-new-btn"
          onClick={onNewProject}
        >
          + New Project
        </button>
      </div>

      <div className="sidebar-projects">
        {sortedProjects.length === 0 ? (
          <div className="sidebar-empty">No projects yet</div>
        ) : (
          sortedProjects.map((p) => {
            const isSelected = selectedSlug === p.slug
            const isActuallyGenerating = Boolean(isGenerating && (p.slug === generatingSlug || (!generatingSlug && p.status === 'generating')))
            const promptPreview = p.prompt
              ? p.prompt.length > 50 ? p.prompt.slice(0, 50) + '…' : p.prompt
              : p.slug.split('__')[0].replace(/_/g, ' ')

            return (
              <div
                key={p.slug}
                className={`project-item${isSelected ? ' active' : ''}${isActuallyGenerating ? ' generating' : ''}`}
                onClick={() => onSelectProject(p)}
              >
                <span className="project-title">{promptPreview}</span>
                <div className="project-indicators">
                  {isActuallyGenerating && <div className="sidebar-spinner" title="Generating..." />}
                  {!isActuallyGenerating && (p.status === 'error' || p.status === 'failed') && (
                    <span className="project-status-tag failed">failed</span>
                  )}
                  {!isActuallyGenerating && (p.status === 'interrupted' || p.status === 'generating') && (
                    <span className="project-status-tag interrupted">interrupted</span>
                  )}
                  {(p.has_blend || p.has_glb || p.has_scene) && <span className="project-badge">3D</span>}
                  {!isActuallyGenerating && (
                    <ProjectMenu
                      project={p}
                      onRename={onRenameProject}
                      onDelete={onDeleteProject}
                    />
                  )}
                </div>
              </div>
            )
          })
        )}
      </div>
    </aside>
  )
}
