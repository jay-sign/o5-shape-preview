"""Project-level world creation: the one audited place where a project's world is written.

Workflows never import each other. The ``generate_world`` workflow and the experiment pipeline
(which creates a world when the project has none) both call this library instead.
Creating a world never touches existing experiments: each keeps its own pinned copy (kernel/world_bundle.py).
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .base import WorkflowContext

DEFAULT_WORLD_XML = (
    '<mujoco model="world">\n'
    '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
    '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
    '  <visual>\n'
    '    <headlight ambient="0.4 0.4 0.4" diffuse="0.8 0.8 0.8" specular="0.1 0.1 0.1"/>\n'
    '    <rgba fog="0.1 0.1 0.2 1"/>\n'
    '  </visual>\n'
    '  <asset>\n'
    '    <texture type="skybox" builtin="gradient" rgb1="0.3 0.5 0.7" rgb2="0 0 0" width="512" height="512"/>\n'
    '    <texture name="grid_tex" type="2d" builtin="checker" rgb1="0.25 0.25 0.28" rgb2="0.15 0.15 0.18" width="512" height="512" mark="cross" markrgb="0.8 0.8 0.8"/>\n'
    '    <material name="grid_mat" texture="grid_tex" texrepeat="10 10" reflectance="0.1"/>\n'
    '  </asset>\n'
    '  <worldbody>\n'
    '    <light pos="0 0 10" dir="0 0 -1" directional="true"/>\n'
    '    <geom name="floor" type="plane" size="50 50 0.1" material="grid_mat"/>\n'
    '  </worldbody>\n'
    '</mujoco>\n'
)


def create_default_world_xml(project) -> None:
    project.assets_dir.mkdir(parents=True, exist_ok=True)
    project.world_xml.write_text(DEFAULT_WORLD_XML, encoding="utf-8")


def create_world(ctx: WorkflowContext, prompt: str | None = None, references: list[str] | None = None,
                 source_blend: str | Path | None = None) -> dict[str, Any]:
    """Create or replace the project's world from a .blend import or a visual description."""
    project, reporter = ctx.project, ctx.reporter

    if source_blend:
        blend_path = Path(source_blend).resolve()
        if not blend_path.exists():
            raise FileNotFoundError(f"Blend file not found: {blend_path}")
        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started("Importing Blend", f"Converting {blend_path.name} to MuJoCo XML...")
        from shape.utils.blend_to_mujoco import BlendToMuJoCo
        project.source_dir.mkdir(parents=True, exist_ok=True)
        imported_blend = project.source_dir / "world.blend"
        shutil.copy2(blend_path, imported_blend)
        BlendToMuJoCo(imported_blend, project.dir, quality="fast", xml_name=project.world_xml.name,
                      metadata_dir=project.source_dir / "blend-to-mujoco").convert()
        _refresh_manifest(project)
        return {"success": True, "world_xml": str(project.world_xml), "blend_path": str(imported_blend),
                "summary": f"Imported 3D scene from {blend_path.name} into MuJoCo world."}

    effective_prompt = prompt or "A physics simulation environment with flat ground and open space."
    from shape.environment import Environment

    used_fallback = False
    try:
        env = Environment(project, reporter=reporter)
        if hasattr(ctx, "extra") and ctx.extra.get("world"):
            ctx.extra["world"]._active_env = env
        env.generate(effective_prompt)
        used_fallback = bool(getattr(env, "used_fallback", False))
    except NotImplementedError:
        if not project.world_xml.is_file():
            create_default_world_xml(project)
    except Exception as exc:
        if reporter and hasattr(reporter, "log_warning"):
            reporter.log_warning(f"Procedural world generation encountered error: {exc}")
        if not project.world_xml.is_file():
            create_default_world_xml(project)
            used_fallback = True

    blend_path, glb_path = project.dir / "scene.blend", project.dir / "scene.glb"
    _refresh_manifest(project)
    return {
        "success": project.world_xml.is_file(),
        "world_xml": str(project.world_xml),
        "blend_path": str(blend_path) if blend_path.is_file() else None,
        "glb_path": str(glb_path) if glb_path.is_file() else None,
        "used_fallback": used_fallback,
        "summary": f"3D World generation completed for prompt: '{effective_prompt}'.",
    }


def _refresh_manifest(project) -> None:
    """Keep world.json in step with the world that was just (re)created."""
    try:
        from kernel.world_manifest import derive_from_mjcf, write_manifest, ensure_manifest
        if project.world_xml.is_file():
            write_manifest(derive_from_mjcf(project.world_xml), project.dir)
        else:
            ensure_manifest(project.dir)
    except Exception:
        pass


def ensure_project_world(ctx: WorkflowContext, prompt: str) -> bool:
    """Create a world only if the project has none (never replaces one). Returns True if one was created."""
    if ctx.project.world_xml.is_file():
        return False
    create_world(ctx, prompt=f"Environment for experiment: {prompt}")
    return True
