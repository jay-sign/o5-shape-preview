import { useState, useEffect, useMemo, memo } from 'react'
import ProjectMenu from './ProjectMenu'
import AccountAvatar from './o5/AccountAvatar'
import { getSidebarAccountSummary } from '../utils/aiConfig'
import './o5/settings-view.css'

const SETTINGS_ITEMS = [
  { id: 'general', label: 'General' },
  { id: 'models', label: 'Models' },
  { id: 'accounts', label: 'Accounts' },
  { id: 'compute', label: 'Compute' },
]

function SettingsNavIcon({ id }) {
  if (id === 'general') {
    return (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </svg>
    )
  }
  if (id === 'models') {
    return (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="5" y="5" width="14" height="14" rx="2" />
        <rect x="9.5" y="9.5" width="5" height="5" rx="0.75" />
        <path d="M9 2.5v2.5M15 2.5v2.5M9 19v2.5M15 19v2.5M2.5 9H5M2.5 15H5M19 9h2.5M19 15h2.5" />
      </svg>
    )
  }
  if (id === 'accounts') {
    return (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
        <circle cx="12" cy="7" r="4" />
      </svg>
    )
  }
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z" />
    </svg>
  )
}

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

// ── Experiment row inside an expanded project ─────────────────────────

const ExperimentItem = memo(function ExperimentItem({
  experiment,
  projectSlug,
  isSelected,
  isActuallyGenerating,
  isLoadingThisExperiment,
  onSelectExperiment,
  onDeleteExperiment,
}) {
  const expId = experiment.experiment_id || experiment.chat_id || experiment.id
  const isWorld = Boolean(experiment.is_world || expId === 'world_setup')
  const promptLabel = experiment.prompt
    ? (experiment.prompt.length > 45 ? experiment.prompt.slice(0, 45) + '…' : experiment.prompt)
    : ''
  const title = experiment.title || promptLabel || (isWorld ? 'World Setup' : (expId || 'Untitled'))
  const relTime = formatRelativeTime(experiment.created)

  return (
    <div
      className={`chat-row${isSelected ? ' active' : ''}${isActuallyGenerating ? ' generating' : ''}${isLoadingThisExperiment ? ' loading' : ''}${isWorld ? ' is-world' : ''}`}
      onClick={() => {
        const enrichedExp = {
          ...experiment,
          experiment_id: expId,
          chat_id: expId,
          is_world: isWorld,
          project_slug: projectSlug || experiment.project_slug || experiment.slug,
          slug: projectSlug || experiment.project_slug || experiment.slug,
        }
        onSelectExperiment(enrichedExp, projectSlug)
      }}
    >
      {isActuallyGenerating ? (
        <div className="sidebar-spinner" title="Generating..." />
      ) : isLoadingThisExperiment ? (
        <div className="sidebar-spinner" title="Loading..." />
      ) : isWorld ? (
        <svg className="chat-row-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" title="World Setup">
          <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
          <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
          <line x1="12" y1="22.08" x2="12" y2="12" />
        </svg>
      ) : (
        <svg className="chat-row-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M10 2v7.31L4.15 19.34A2 2 0 0 0 5.86 22h12.28a2 2 0 0 0 1.71-2.66L14 9.32V2" />
          <path d="M8.5 2h7" />
          <path d="M7 16h10" />
        </svg>
      )}
      <span className="chat-row-title" title={experiment.prompt || title}>{title}</span>
      {relTime && <span className="chat-row-time">{relTime}</span>}
      {onDeleteExperiment && !isActuallyGenerating && !isWorld && (
        <button
          type="button"
          className="chat-row-delete"
          onClick={(e) => {
            e.stopPropagation()
            onDeleteExperiment(projectSlug || experiment.project_slug || experiment.slug, expId)
          }}
          title="Delete experiment"
        >
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      )}
    </div>
  )
})

// ── Expandable project group ──────────────────────────────────────────

const ProjectGroup = memo(function ProjectGroup({
  project,
  isActiveProject,
  isExpanded,
  onToggleExpand,
  generatingSlug,
  generatingChatId,
  isGenerating,
  activeChatId,
  loadingChatId,
  onSelectProject,
  onSelectChat,
  onSelectExperiment,
  onRenameProject,
  onDeleteProject,
  onNewChat,
  onDeleteChat,
  onDeleteExperiment,
}) {
  const name = project.name || project.slug || 'Untitled'
  const displayName = name.length > 40 ? name.slice(0, 40) + '…' : name
  const experiments = project.experiments || project.chats || []
  const hasGeneratingChat = isGenerating && generatingSlug === project.slug
  const newItemLabel = 'New experiment'

  return (
    <div className={`project-group${isActiveProject ? ' active' : ''}`}>
      {/* Project header row */}
      <div
        className={`project-group-header${isActiveProject ? ' active' : ''}`}
        onClick={() => {
          onToggleExpand(project.slug)
          // Clicking the open project's header only folds/unfolds it; it doesn't reload the project view
          if (!isActiveProject) onSelectProject(project)
        }}
      >
        <button
          type="button"
          className="project-group-chevron"
          onClick={(e) => {
            e.stopPropagation()
            onToggleExpand(project.slug)
          }}
          aria-label={isExpanded ? 'Collapse' : 'Expand'}
        >
          <svg
            width="10" height="10" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
            style={{ transform: isExpanded ? 'rotate(90deg)' : 'rotate(0deg)', transition: 'transform 120ms ease' }}
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
        </button>

        {/* The spinner marks a closed project that has a run going; once it is open the chat row shows it */}
        {hasGeneratingChat && !isExpanded ? (
          <div className="sidebar-spinner" title="Generating..." />
        ) : isActiveProject ? (
          <svg className="project-folder-svg" width="14" height="14" viewBox="0 0 24 24" fill="none">
            <path d="M4.5 4h5.086a1 1 0 0 1 .707.293L11.707 5.707A1 1 0 0 0 12.414 6H19.5a2.5 2.5 0 0 1 2.5 2.5V10H2V6.5A2.5 2.5 0 0 1 4.5 4z" fill="currentColor" opacity="0.65" />
            <path d="M2.5 10h19a1 1 0 0 1 .97 1.24l-2.25 8.5A1.5 1.5 0 0 1 18.76 21H5.24a1.5 1.5 0 0 1-1.46-1.26L1.53 11.24A1 1 0 0 1 2.5 10z" fill="currentColor" />
          </svg>
        ) : (
          <svg className="project-folder-svg" width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
            <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
          </svg>
        )}

        <span className="project-group-name" title={name}>{displayName}</span>

        <ProjectMenu
          project={project}
          onRename={onRenameProject}
          onDelete={hasGeneratingChat ? undefined : onDeleteProject}
          disableDelete={hasGeneratingChat}
        />
      </div>

      {/* Expanded experiment list */}
      {isExpanded && (
        <div className="project-group-chats">
          {experiments.map((exp, expIdx) => {
            const expId = exp.experiment_id || exp.chat_id || exp.id
            const isSelectedExp = isActiveProject && (activeChatId === expId || activeChatId === exp.chat_id)
            const isExpGenerating = isGenerating && generatingSlug === project.slug && (generatingChatId === expId || generatingChatId === exp.chat_id)
            const isExpLoading = Boolean(loadingChatId && (loadingChatId === expId || loadingChatId === exp.chat_id))
            return (
              <ExperimentItem
                key={`${project.slug}-${expId}-${expIdx}`}
                experiment={exp}
                projectSlug={project.slug}
                isSelected={isSelectedExp}
                isActuallyGenerating={isExpGenerating}
                isLoadingThisExperiment={isExpLoading}
                onSelectExperiment={(c, pSlug) => (onSelectChat || onSelectExperiment)?.(c, pSlug || project.slug)}
                onDeleteExperiment={onDeleteChat || onDeleteExperiment}
              />
            )
          })}
          <button
            type="button"
            className="new-chat-btn"
            onClick={(e) => {
              e.stopPropagation()
              onNewChat(project.slug)
            }}
            title="New experiment in this project"
          >
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            <span>New experiment</span>
          </button>
        </div>
      )}
    </div>
  )
})


export default function Sidebar({
  projects,
  projectsLoaded = false,
  targetProjectSlug,
  activeProjectSlug, // fallback
  activeChatId,
  loadingChatId,
  generatingSlug,
  generatingChatId,
  isGenerating,
  isCollapsed = false,
  onToggleCollapse,
  backendReady = true,
  onStartNewProject,
  onNewProject, // fallback
  onOpenProject,
  onSelectProject, // fallback
  onOpenChat,
  onSelectChat, // fallback
  onStartNewChat,
  onNewChat, // fallback
  onRenameProject,
  onDeleteProject,
  onDeleteChat,
  aiConfig = null,
  isSettingsOpen = false,
  settingsSection = 'models',
  onOpenSettings,
  onCloseSettings,
  onSelectSettingsSection,
}) {
  const accountSummary = useMemo(() => getSidebarAccountSummary(aiConfig), [aiConfig])
  const currentTargetSlug = targetProjectSlug || activeProjectSlug || null
  const hasProjects = Array.isArray(projects) && projects.length > 0
  const isLoading = !projectsLoaded && !hasProjects
  const handleStartNew = onStartNewProject || onNewProject
  const handleOpenProj = onOpenProject || onSelectProject
  const handleOpenCh = onOpenChat || onSelectChat
  const handleStartChat = onStartNewChat || onNewChat
  const [showSearch, setShowSearch] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [expandedSlugs, setExpandedSlugs] = useState(new Set())

  // Open a project when it becomes the current one, but only then (a project that is generating in the background stays as the user left it, so its spinner shows): after that the
  // person's own expand/collapse wins, so any project can be folded.
  useEffect(() => {
    if (!currentTargetSlug) return
    setExpandedSlugs((prev) => (prev.has(currentTargetSlug) ? prev : new Set(prev).add(currentTargetSlug)))
  }, [currentTargetSlug])
  const effectiveExpanded = expandedSlugs

  const toggleExpand = (slug) => {
    setExpandedSlugs((prev) => {
      const next = new Set(prev)
      if (next.has(slug)) next.delete(slug)
      else next.add(slug)
      return next
    })
  }

  const sortedProjects = useMemo(() => {
    if (!Array.isArray(projects)) return []
    return [...projects].sort((a, b) => {
      const aTime = Number(a.latest_chat_time || a.created || 0)
      const bTime = Number(b.latest_chat_time || b.created || 0)
      return bTime - aTime
    })
  }, [projects])

  const filteredProjects = useMemo(() => {
    if (!showSearch || !searchQuery.trim()) return sortedProjects
    const q = searchQuery.toLowerCase().trim()
    return sortedProjects.filter((p) => {
      const nameMatch = (p.name || p.prompt || '').toLowerCase().includes(q)
      const slugMatch = p.slug && p.slug.toLowerCase().includes(q)
      const exps = p.experiments || p.chats || []
      const expMatch = exps.some((c) => c.prompt && c.prompt.toLowerCase().includes(q))
      return nameMatch || slugMatch || expMatch
    })
  }, [sortedProjects, searchQuery, showSearch])

  const [collapsedGroups, setCollapsedGroups] = useState(() => new Set())
  const toggleGroupCollapse = (groupName) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev)
      if (next.has(groupName)) next.delete(groupName)
      else next.add(groupName)
      return next
    })
  }

  const groupedSections = useMemo(() => {
    const order = ['Projects', 'External', 'Demos', 'Legacy Projects']
    const map = new Map()
    filteredProjects.forEach((p) => {
      const g = p.group || (p.is_demo ? 'Demos' : 'Projects')
      if (!map.has(g)) map.set(g, [])
      map.get(g).push(p)
    })
    return Array.from(map.entries())
      .sort(([a], [b]) => {
        const ia = order.indexOf(a)
        const ib = order.indexOf(b)
        if (ia !== -1 || ib !== -1) return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib)
        return a.localeCompare(b)
      })
      .map(([groupName, items]) => ({ groupName, items }))
  }, [filteredProjects])
  const showGroupHeaders = !(showSearch && searchQuery.trim()) && groupedSections.length > 1

  // ── Settings Left Navigation Mode ───────────────────────────────────
  if (isSettingsOpen) {
    return (
      <aside className="sidebar is-expanded" aria-label="Settings Navigation">
        <div className="sidebar-header">
          <button
            type="button"
            className="sidebar-settings-back"
            onClick={() => onCloseSettings?.()}
            title="Return to workspace (Esc)"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="15 18 9 12 15 6" />
            </svg>
            <span>Back to app</span>
          </button>
        </div>

        <nav className="sidebar-settings-nav" aria-label="Settings sections">
          {SETTINGS_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`sidebar-settings-item${settingsSection === item.id ? ' active' : ''}`}
              aria-current={settingsSection === item.id ? 'page' : undefined}
              onClick={() => onSelectSettingsSection?.(item.id)}
            >
              <SettingsNavIcon id={item.id} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
      </aside>
    )
  }

  // ── Collapsed Rail ──────────────────────────────────────────────────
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

          <button
            type="button"
            className="sidebar-rail-btn new-project-circle"
            onClick={handleStartNew}
            title="New Project"
            aria-label="Create new project"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="4.5" x2="12" y2="19.5" />
              <line x1="4.5" y1="12" x2="19.5" y2="12" />
            </svg>
          </button>

          <button
            type="button"
            className="sidebar-rail-btn"
            onClick={onToggleCollapse}
            title={isLoading ? 'Loading projects...' : 'Projects'}
            aria-label="Open projects list"
          >
            {isLoading ? (
              <div className="sidebar-rail-spinner" />
            ) : activeProjectSlug ? (
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none">
                <path d="M4.5 4h5.086a1 1 0 0 1 .707.293L11.707 5.707A1 1 0 0 0 12.414 6H19.5a2.5 2.5 0 0 1 2.5 2.5V10H2V6.5A2.5 2.5 0 0 1 4.5 4z" fill="currentColor" opacity="0.65" />
                <path d="M2.5 10h19a1 1 0 0 1 .97 1.24l-2.25 8.5A1.5 1.5 0 0 1 18.76 21H5.24a1.5 1.5 0 0 1-1.46-1.26L1.53 11.24A1 1 0 0 1 2.5 10z" fill="currentColor" />
              </svg>
            ) : (
              <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor">
                <path d="M19.5 21a2.5 2.5 0 0 0 2.5-2.5V8.5A2.5 2.5 0 0 0 19.5 6h-7.086a1 1 0 0 1-.707-.293L10.293 4.293A1 1 0 0 0 9.586 4H4.5A2.5 2.5 0 0 0 2 6.5v12A2.5 2.5 0 0 0 4.5 21h15z" />
              </svg>
            )}
          </button>
        </div>

        <div className="sidebar-rail-bottom">
          <div className="sidebar-rail-divider" />
          <button
            type="button"
            className="sidebar-rail-btn sidebar-rail-account-btn"
            onClick={() => onOpenSettings?.('accounts')}
            title={accountSummary.tooltip}
            aria-label={accountSummary.signedIn ? `Account: ${accountSummary.title}` : 'Sign in'}
          >
            <AccountAvatar
              src={accountSummary.avatarUrl}
              email={accountSummary.title}
              name={accountSummary.name}
              signedIn={accountSummary.signedIn}
              size={22}
              className="sidebar-rail-avatar"
            />
          </button>
          <button
            type="button"
            className="sidebar-rail-btn"
            onClick={() => onOpenSettings?.('models')}
            title="Settings (Ctrl+,)"
            aria-label="Open settings"
          >
            <SettingsNavIcon id="general" />
          </button>
        </div>
      </aside>
    )
  }

  // ── Expanded Sidebar ────────────────────────────────────────────────
  return (
    <aside className="sidebar is-expanded">
      {/* Header */}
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

        {/* New Project button */}
        <button
          type="button"
          className="sidebar-new-btn"
          onClick={handleStartNew}
          title="Create new project"
        >
          <svg
            className="sidebar-new-btn-icon"
            width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"
          >
            <line x1="12" y1="4.5" x2="12" y2="19.5" />
            <line x1="4.5" y1="12" x2="19.5" y2="12" />
          </svg>
          <span className="sidebar-new-btn-title">New project</span>
        </button>

        {/* Search */}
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
                if (searchQuery) setSearchQuery('')
                else setShowSearch(false)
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

      {/* Section label (shown as single header when searching or only one group exists) */}
      {(!showGroupHeaders || isLoading || filteredProjects.length === 0) && (
        <div className="sidebar-section-header">
          <span className="sidebar-section-label">
            {showSearch && searchQuery ? 'Search Results' : 'Projects'}
          </span>
        </div>
      )}

      {/* Projects list */}
      <div className="sidebar-projects">
        {isLoading ? (
          <div className="sidebar-loading-centered" aria-busy="true" aria-label="Loading projects">
            <div className="sidebar-loading-spinner" />
            <span className="sidebar-loading-label">Loading projects…</span>
          </div>
        ) : filteredProjects.length === 0 ? (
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
              {searchQuery ? 'Try a different keyword' : 'Create your first project'}
            </div>
          </div>
        ) : showGroupHeaders ? (
          groupedSections.map(({ groupName, items }) => {
            const isGroupCollapsed = collapsedGroups.has(groupName)
            return (
              <div key={groupName} className="sidebar-group-block">
                <button
                  type="button"
                  className="sidebar-section-header"
                  onClick={() => toggleGroupCollapse(groupName)}
                  style={{ width: '100%', background: 'none', border: 'none', cursor: 'pointer', paddingLeft: 6, paddingRight: 6 }}
                  aria-expanded={!isGroupCollapsed}
                >
                  <span className="sidebar-section-label">{groupName} ({items.length})</span>
                  <svg
                    width="11" height="11" viewBox="0 0 24 24" fill="none"
                    stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"
                    style={{ opacity: 0.55, transform: isGroupCollapsed ? 'rotate(-90deg)' : 'rotate(0deg)', transition: 'transform 120ms ease' }}
                  >
                    <polyline points="6 9 12 15 18 9" />
                  </svg>
                </button>
                {!isGroupCollapsed && items.map((p, pIdx) => (
                  <ProjectGroup
                    key={`${p.slug || 'proj'}-${pIdx}`}
                    project={p}
                    isActiveProject={currentTargetSlug === p.slug}
                    isExpanded={effectiveExpanded.has(p.slug)}
                    onToggleExpand={toggleExpand}
                    generatingSlug={generatingSlug}
                    generatingChatId={generatingChatId}
                    isGenerating={isGenerating}
                    activeChatId={activeChatId}
                    loadingChatId={loadingChatId}
                    onSelectProject={handleOpenProj}
                    onSelectChat={handleOpenCh}
                    onRenameProject={onRenameProject}
                    onDeleteProject={onDeleteProject}
                    onNewChat={handleStartChat}
                    onDeleteChat={onDeleteChat}
                  />
                ))}
              </div>
            )
          })
        ) : (
          filteredProjects.map((p, pIdx) => (
            <ProjectGroup
              key={`${p.slug || 'proj'}-${pIdx}`}
              project={p}
              isActiveProject={currentTargetSlug === p.slug}
              isExpanded={effectiveExpanded.has(p.slug)}
              onToggleExpand={toggleExpand}
              generatingSlug={generatingSlug}
              generatingChatId={generatingChatId}
              isGenerating={isGenerating}
              activeChatId={activeChatId}
              loadingChatId={loadingChatId}
              onSelectProject={handleOpenProj}
              onSelectChat={handleOpenCh}
              onRenameProject={onRenameProject}
              onDeleteProject={onDeleteProject}
              onNewChat={handleStartChat}
              onDeleteChat={onDeleteChat}
            />
          ))
        )}
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-account-bar">
          <button
            type="button"
            className="sidebar-account-btn"
            onClick={() => onOpenSettings?.('accounts')}
            title={accountSummary.tooltip}
            aria-label={accountSummary.signedIn ? `Manage account ${accountSummary.title}` : 'Sign in'}
          >
            <AccountAvatar
              src={accountSummary.avatarUrl}
              email={accountSummary.title}
              name={accountSummary.name}
              signedIn={accountSummary.signedIn}
              size={28}
              className="sidebar-account-avatar"
            />
            <span className="sidebar-account-copy">
              <span className="sidebar-account-title">{accountSummary.title}</span>
              <span className="sidebar-account-sub">{accountSummary.subtitle}</span>
            </span>
          </button>

          <button
            type="button"
            className="sidebar-gear-btn"
            onClick={() => onOpenSettings?.('models')}
            title="Settings (Ctrl+,)"
            aria-label="Open settings"
          >
            <SettingsNavIcon id="general" />
          </button>
        </div>
      </div>
    </aside>
  )
}
