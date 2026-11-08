import os

# 1. Update ProjectView.jsx
pv_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ProjectView.jsx'
with open(pv_path, 'r', encoding='utf-8') as f:
    pv = f.read()

# Update activeExpProject in running state
target_running = '''    const currentProjectName = currentTarget?.name || activeProject?.name || currentTargetSlug?.split('__')[0].replace(/_/g, ' ') || 'Project'
    const activeExpProject = isResumedRun ? currentChat : {
      slug: currentTargetSlug,
      project_slug: currentTargetSlug,
      name: currentProjectName,
      world_name: currentTarget?.world_name || currentTarget?.name || currentProjectName,
      has_world: Boolean(currentTarget?.has_scene || currentTarget?.has_blend || currentTarget?.scene_path || currentTarget?.blend_path || liveBlendPath),
      has_scene: Boolean(currentTarget?.has_scene || currentTarget?.scene_path),
      scene_path: currentTarget?.scene_path || null,
      has_blend: Boolean(liveBlendPath || currentTarget?.has_blend || currentTarget?.blend_path),
      blend_path: liveBlendPath || currentTarget?.blend_path || null,
      has_glb: Boolean(liveGlbPath || currentTarget?.has_glb || currentTarget?.glb_path),
      glb_path: liveGlbPath || currentTarget?.glb_path || null,
      path: liveProjectPath || currentTarget?.path || null,
    }'''

replacement_running = '''    const currentProjectName = currentTarget?.name || activeProject?.name || currentTargetSlug?.split('__')[0].replace(/_/g, ' ') || 'Project'
    const activeExpProject = {
      ...(isResumedRun ? currentChat : {}),
      slug: currentTargetSlug,
      project_slug: currentTargetSlug,
      name: currentChat?.name || currentProjectName,
      world_name: currentChat?.world_name || currentTarget?.world_name || currentTarget?.name || currentProjectName,
      has_world: Boolean(
        currentChat?.has_world ||
        currentTarget?.has_world ||
        currentChat?.has_scene ||
        currentTarget?.has_scene ||
        currentChat?.has_blend ||
        currentTarget?.has_blend ||
        currentChat?.scene_path ||
        currentTarget?.scene_path ||
        currentChat?.blend_path ||
        currentTarget?.blend_path ||
        liveBlendPath
      ),
      has_scene: Boolean(currentChat?.has_scene || currentTarget?.has_scene || currentChat?.scene_path || currentTarget?.scene_path),
      scene_path: currentChat?.scene_path || currentTarget?.scene_path || null,
      has_blend: Boolean(liveBlendPath || currentChat?.has_blend || currentTarget?.has_blend || currentChat?.blend_path || currentTarget?.blend_path),
      blend_path: liveBlendPath || currentChat?.blend_path || currentTarget?.blend_path || null,
      has_glb: Boolean(liveGlbPath || currentChat?.has_glb || currentTarget?.has_glb || currentChat?.glb_path || currentTarget?.glb_path),
      glb_path: liveGlbPath || currentChat?.glb_path || currentTarget?.glb_path || null,
      path: liveProjectPath || currentChat?.path || currentTarget?.path || null,
    }'''

if target_running in pv:
    pv = pv.replace(target_running, replacement_running)
    print("Patched running activeExpProject in ProjectView.jsx")
else:
    print("target_running not found verbatim in ProjectView.jsx")

# Update completed state in ProjectView.jsx
target_completed = '''  const project = currentChat
  const prompt = project?.prompt || ''
  const log = savedLog
  const status = project?.status || 'unknown'
  const errorMessage = project?.error || ''

  const isLiveSelected = currentTargetSlug === generatingSlug
  const hasBlend = Boolean(project?.has_blend || currentTarget?.has_blend || (isLiveSelected && liveBlendPath))
  const blendPath = (hasBlend && (project?.blend_path || currentTarget?.blend_path)) || (isLiveSelected ? liveBlendPath : null)
  const hasGlb = Boolean(project?.has_glb || currentTarget?.has_glb || (isLiveSelected && liveGlbPath))
  const glbPath = (hasGlb && (project?.glb_path || currentTarget?.glb_path)) || (isLiveSelected ? liveGlbPath : null)

  const resolvedStatus = (!isGenerating && status === 'generating') ? 'interrupted' : status

  // Calculate duration
  const durationSec = extractProjectDuration(project)
  const duration = durationSec > 0 ? formatDuration(durationSec) : ''

  return (
    <>
      <ExperimentPage
        mode="completed"
        project={project}'''

replacement_completed = '''  const project = currentChat
  const prompt = project?.prompt || ''
  const log = savedLog
  const status = project?.status || 'unknown'
  const errorMessage = project?.error || ''

  const isLiveSelected = currentTargetSlug === generatingSlug
  const hasBlend = Boolean(project?.has_blend || currentTarget?.has_blend || project?.has_scene || currentTarget?.has_scene || (isLiveSelected && liveBlendPath))
  const blendPath = (hasBlend && (project?.blend_path || currentTarget?.blend_path || project?.scene_path || currentTarget?.scene_path)) || (isLiveSelected ? liveBlendPath : null)
  const hasGlb = Boolean(project?.has_glb || currentTarget?.has_glb || (isLiveSelected && liveGlbPath))
  const glbPath = (hasGlb && (project?.glb_path || currentTarget?.glb_path)) || (isLiveSelected ? liveGlbPath : null)

  const resolvedStatus = (!isGenerating && status === 'generating') ? 'interrupted' : status

  // Calculate duration
  const durationSec = extractProjectDuration(project)
  const duration = durationSec > 0 ? formatDuration(durationSec) : ''

  const currentProjectName = currentTarget?.name || activeProject?.name || project?.name || currentTargetSlug?.split('__')[0].replace(/_/g, ' ') || 'Project'
  const mergedProject = {
    ...currentTarget,
    ...project,
    name: project?.name || currentProjectName,
    world_name: project?.world_name || currentTarget?.world_name || currentTarget?.name || currentProjectName,
    has_world: Boolean(
      project?.has_world ||
      currentTarget?.has_world ||
      project?.has_scene ||
      currentTarget?.has_scene ||
      project?.world_name ||
      currentTarget?.world_name ||
      hasBlend ||
      hasGlb ||
      (project?.artifacts_list || []).some((a) => a.name === 'world.xml' || a.name?.endsWith('.blend') || a.name?.endsWith('.glb'))
    )
  }

  return (
    <>
      <ExperimentPage
        mode="completed"
        project={mergedProject}'''

if target_completed in pv:
    pv = pv.replace(target_completed, replacement_completed)
    print("Patched completed state mergedProject in ProjectView.jsx")
else:
    print("target_completed not found verbatim in ProjectView.jsx")

with open(pv_path, 'w', encoding='utf-8') as f:
    f.write(pv)
print("Updated ProjectView.jsx successfully")
