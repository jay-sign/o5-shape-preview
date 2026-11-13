"""Modular 3D procedural world-generation workflow using Blender and MuJoCo compilation."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .base import BaseWorkflow, WorkflowContext


class WorldGenerationWorkflow(BaseWorkflow):
    """Generates a simulatable 3D world from a visual environment description."""

    @property
    def id(self) -> str:
        return "world_generation"

    @property
    def tool_name(self) -> str:
        return "generate_world"

    @property
    def title(self) -> str:
        return "Generate a 3D World"

    @property
    def description(self) -> str:
        return (
            "Create or replace a reusable 3D world from a visual description or supplied references. "
            "Use this ONLY when the user asks to build, create, or replace a 3D scene, world, terrain, or environment. "
            "Do NOT use this for running experiments or physics tests on an existing world."
        )

    @property
    def kind(self) -> str:
        return "world"

    def _create_default_world_xml(self, project) -> None:
        """Create a minimal valid MuJoCo base world if none exists."""
        project.assets_dir.mkdir(parents=True, exist_ok=True)
        xml = (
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
        project.world_xml.write_text(xml, encoding="utf-8")

    def run(
        self,
        ctx: WorkflowContext,
        prompt: str | None = None,
        references: list[str] | None = None,
        source_blend: str | Path | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the world generation pipeline."""
        project = ctx.project
        reporter = ctx.reporter

        # Handle direct .blend import if specified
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

            result = BlendToMuJoCo(
                imported_blend,
                project.dir,
                quality="precise",
                xml_name=project.world_xml.name,
                metadata_dir=project.source_dir / "blend-to-mujoco",
            ).convert()

            return {
                "success": True,
                "world_xml": str(project.world_xml),
                "blend_path": str(imported_blend),
                "summary": f"Imported 3D scene from {blend_path.name} into MuJoCo world.",
            }

        effective_prompt = prompt or "A physics simulation environment with flat ground and open space."

        # Procedural 4-Phase Generation
        from shape.environment import Environment

        used_fallback = False
        try:
            env = Environment(project, reporter=reporter)
            if hasattr(ctx, "extra") and ctx.extra.get("world"):
                ctx.extra["world"]._active_env = env

            result = env.generate(effective_prompt)
            used_fallback = bool(getattr(env, "used_fallback", False))
        except NotImplementedError:
            if not project.world_xml.is_file():
                self._create_default_world_xml(project)
            result = None
        except Exception as exc:
            if reporter and hasattr(reporter, "log_warning"):
                reporter.log_warning(f"Procedural world generation encountered error: {exc}")
            if not project.world_xml.is_file():
                self._create_default_world_xml(project)
                used_fallback = True
            result = None

        blend_path = project.dir / "scene.blend"
        glb_path = project.dir / "scene.glb"

        return {
            "success": project.world_xml.is_file(),
            "world_xml": str(project.world_xml),
            "blend_path": str(blend_path) if blend_path.is_file() else None,
            "glb_path": str(glb_path) if glb_path.is_file() else None,
            "used_fallback": used_fallback,
            "summary": f"3D World generation completed for prompt: '{effective_prompt}'.",
        }

    def as_tool(self, ctx: WorkflowContext):
        import json
        wf_self = self

        def generate_world(prompt: str, references: list[str] | None = None) -> str:
            """Launch the 4-phase 3D procedural Blender world generation workflow.
            Use this ONLY when the user explicitly asks to build, create, or replace a 3D scene, world, or environment.

            Args:
                prompt: The visual description of the 3D physical environment.
                references: Optional list of image/model reference files.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking WorldGenerationWorkflow for prompt: {prompt}")
            result = wf_self.run(ctx, prompt=prompt, references=references)
            return json.dumps(result, indent=2)

        return generate_world

