import ProjectMenu from './ProjectMenu'

export default function Sidebar({
  projects,
  activeSlug,
  isGenerating,
  onNewProject,
  onSelectProject,
  onRenameProject,
  onDeleteProject,
}) {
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
        {projects.length === 0 ? (
          <div className="sidebar-empty">No projects yet</div>
        ) : (
          projects.map((p) => {
            const isActive = activeSlug === p.slug
            const promptPreview = p.prompt
              ? p.prompt.length > 50 ? p.prompt.slice(0, 50) + '…' : p.prompt
              : p.slug.split('__')[0].replace(/_/g, ' ')

            return (
              <div
                key={p.slug}
                className={`project-item${isActive ? ' active' : ''}${p.status === 'generating' ? ' generating' : ''}`}
                onClick={() => onSelectProject(p)}
              >
                <span className="project-title">{promptPreview}</span>
                <div className="project-indicators">
                  {p.status === 'generating' && <div className="sidebar-spinner" title="Generating..." />}
                  {(p.status === 'error' || p.status === 'failed') && (
                    <span className="project-status-tag failed">failed</span>
                  )}
                  {(p.has_blend || p.has_glb || p.has_scene) && <span className="project-badge">3D</span>}
                  {p.status !== 'generating' && (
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
