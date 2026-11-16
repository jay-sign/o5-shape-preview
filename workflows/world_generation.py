"""Modular 3D procedural world-generation workflow using Blender and MuJoCo compilation."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .base import BaseWorkflow, WorkflowContext


class WorldGenerationWorkflow(BaseWorkflow):
    """Generates a simulatable 3D world from a visual environment description."""

    routing = 'Build or replace a 3D environment (only when explicitly asked)'   # one line telling the main agent when to pick this workflow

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

    def run(
        self,
        ctx: WorkflowContext,
        prompt: str | None = None,
        references: list[str] | None = None,
        source_blend: str | Path | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Create or replace the project world (implementation lives in _world_service)."""
        from ._world_service import create_world
        return create_world(ctx, prompt=prompt, references=references, source_blend=source_blend)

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

