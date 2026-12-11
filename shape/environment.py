from __future__ import annotations

from model_config import DEFAULT_CLIENT_TYPE, DEFAULT_MODEL, client_type_for_model

import json
import os
import queue
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from project import Project
from shape_reporting import Reporter, ConsoleReporter

from ai import Agent, StreamingResponse, AgentCancelled, ToolResponse
from tools import edit_tools, search_tools, web_tools, shell_tools, file_tools
from tools.vision_tools import view_image
from tools.tool_scope import tool_scope

from shape_tools import agent_tools, registry, surfaces, lighting
from shape_tools.runner import kill_active_processes, is_cancelled, reset_cancelled, set_cancelled
from reasoning_tools.cognitive_workspace import reasoning_tools, bind as bind_reasoning
from shape.utils.blend_to_mujoco import BlendToMuJoCo, DEFAULT_QUALITY


# ═══════════════════════════════════════════════════════════════════════════
# Configuration & Tunables
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class BuildConfig:
    """Tunables for a 3D world environment build."""

    # -- Model --
    model: str = DEFAULT_MODEL
    client_type: str = DEFAULT_CLIENT_TYPE

    # -- Prompts --
    prompts_dir: str = "prompts"
    designer_prompt: str = "designer.txt"
    system_prompt: str = "coder.txt"
    reviewer_prompt: str = "reviewer.txt"

    # -- Output filenames --
    scene_file: str = "scene.blend"
    glb_file: str = "scene.glb"
    design_file: str = "design.md"
    world_xml_file: str = "world.xml"

    # -- Sub-agent iterations --
    design_iterations: int = 5      # iterations per design_* sub-agent
    max_tool_iterations: int = 300  # per phase; 0 = unlimited. A stuck sub-agent must not run forever
    max_build_seconds: int = 5400   # wall-clock budget for the whole build; 0 = unlimited


# ═══════════════════════════════════════════════════════════════════════════
# Prompts
# ═══════════════════════════════════════════════════════════════════════════

DESIGN_PROMPT = """\
{attachment_note}{user_prompt}

---

## Available Tools & Capabilities

Use the following as `tools_context` when calling `deliberate()`:

{tools_context}\
"""

GENERATE_PROMPT = """\
{attachment_note}{user_prompt}

The design for this 3D scene is already written. `{design_file}` is attached and is in this \
directory — it is your source of truth. Reference images/videos are also attached. \
Build what it describes faithfully and export `{scene_file}`.\
"""

REVIEW_PROMPT = """\
{attachment_note}{user_prompt}

Critique the scene against the user prompt and reference attachments. \
Render views, inspect materials and geometry, and make any required fixes.\
"""


# ═══════════════════════════════════════════════════════════════════════════
# Result
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class BuildResult:
    """What a 3D environment build produced."""
    slug: str
    project_dir: Path
    scene_path: Path | None
    glb_path: Path | None
    world_xml_path: Path | None
    warnings: list[str] = field(default_factory=list)
    phases_run: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.scene_path is not None or self.world_xml_path is not None


# ═══════════════════════════════════════════════════════════════════════════
# 3D World Environment Generation Engine
# ═══════════════════════════════════════════════════════════════════════════

class Environment:
    """
    3D World Environment Generation engine.

    Powers the procedural generation of explorable 3D Blender worlds (scene.blend, scene.glb)
    and their automatic compilation into high-fidelity MuJoCo physics stages (world.xml).
    """

    def __init__(
        self,
        project: Project | str | Path,
        *,
        reporter: Reporter | None = None,
        config: BuildConfig | None = None,
        files: list[str | Path] | None = None,
        model: str | None = None,
        client_type: str | None = None,
        ai_config_dir: str | Path | None = None,
        codex_reasoning_effort: str | None = None,
        agent: Agent | None = None,
        prompts_dir: str | Path | None = None,
        guidance_drainer: Callable | None = None,
        guidance_peek: Callable | None = None,
    ):
        if isinstance(project, (str, Path)):
            self.project = Project(project)
        else:
            self.project = project

        self.project_dir = self.project.dir
        self.project_slug = self.project_dir.name
        self.config = config or BuildConfig()
        self.reporter = reporter or ConsoleReporter()
        self.files = [Path(f) for f in (files or [])]

        root_candidate = Path(__file__).resolve().parent.parent
        self.prompts_dir = Path(prompts_dir).resolve() if prompts_dir else root_candidate / self.config.prompts_dir

        # Ensure project directories exist
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.project.assets_dir.mkdir(parents=True, exist_ok=True)

        # Copy reference attachments into project_dir / "references" for permanence
        copied_files = []
        if self.files:
            ref_dir = self.project_dir / "references"
            ref_dir.mkdir(parents=True, exist_ok=True)
            for src_file in self.files:
                try:
                    if src_file.is_file():
                        dst_file = ref_dir / src_file.name
                        if not dst_file.exists() or dst_file.resolve() != src_file.resolve():
                            shutil.copy2(src_file, dst_file)
                        copied_files.append(dst_file)
                    else:
                        copied_files.append(src_file)
                except Exception:
                    copied_files.append(src_file)
            self.files = copied_files

        self.warnings: list[str] = []
        if agent is not None:
            self.agent = agent
        else:
            try:
                from model_config import resolve_runtime_ai_choice

                ai_choice = resolve_runtime_ai_choice(
                    model_override=model,
                    client_type_override=client_type,
                    base_dir=ai_config_dir,
                )
                self.agent = Agent(
                    model=ai_choice["model"],
                    client_type=ai_choice["client_type"],
                    prompts_dir=self.prompts_dir,
                    primary_account=ai_choice["primary_account"],
                    codex_reasoning_effort=codex_reasoning_effort or ai_choice["codex_reasoning_effort"],
                    fallback_to_web=ai_choice["fallback_to_web"],
                )
                if self.reporter and hasattr(self.reporter, "warning"):
                    self.agent.on_warning = self.reporter.warning
            except Exception as exc:
                self.agent = None
                self.warnings.append(f"Agent initialization deferred: {exc}")

        self.active: Agent | None = None
        self._agents: list[Agent] = []
        self.guidance_queue: queue.Queue[tuple[str, list[str]]] = queue.Queue()
        self._external_guidance_drainer = guidance_drainer
        self._external_guidance_peek = guidance_peek
        self.phases_run: list[str] = []
        self._cancelled = False
        self.used_fallback = False
        self._salvage_tried = False
        self._started_at: float | None = None
        self._call_seq = 0

        self.reporter.bind(self)

    # ─────────────────────────────────────────────────────────────────────
    # Public Generation API
    # ─────────────────────────────────────────────────────────────────────

    def generate(self, prompt: str, *, fallback_on_error: bool = True) -> Path:
        """
        Generate or replace this 3D world environment from a world prompt.

        1. Deliberates and writes architectural design contract (`design.md`).
        2. Procedurally commissions 3D assets in Blender, creating `scene.blend` and `scene.glb`.
        3. Critiques renders and applies visual/lighting fixes.
        4. Compiles `scene.blend` into MuJoCo physics stage (`world.xml`).

        Returns:
            Path to self.project.world_xml.
        """
        self.prompt = prompt.strip() if prompt else "A 3D simulation environment"
        self._started_at = time.time()
        self.phases_run = []
        self._salvage_tried = False
        reset_cancelled()

        try:
            self._prepare()
            self._phase_design(self.prompt)
            self._phase_generate(self.prompt)
            try:
                self._phase_review(self.prompt)
            except AgentCancelled:
                raise
            except Exception as exc:
                # A failed critique must never throw away the scene that was just built: warn and compile it as is.
                self.warn(f"Review stopped early ({type(exc).__name__}: {exc}); compiling the scene as it is.")
            self._compile_mujoco_world(self.prompt)
        except AgentCancelled:
            raise
        except Exception as exc:
            self.warn(f"3D procedural generation encountered an issue: {exc}")
            salvaged = False
            scene = self.scene_path()
            if scene and scene.suffix.lower() == ".blend" and not self._salvage_tried:
                # The scene exists (possibly an hour of work): try to compile it before falling back to a flat stage.
                self._salvage_tried = True
                try:
                    self._compile_mujoco_world(self.prompt)
                    salvaged = self.project.world_xml.is_file() and not self.used_fallback
                except AgentCancelled:
                    raise
                except Exception as exc2:
                    self.warn(f"Could not compile the existing scene either: {exc2}")
            if salvaged:
                pass
            elif fallback_on_error and not self.project.world_xml.is_file():
                self.warn("Synthesizing procedural MuJoCo fallback world stage.")
                self.used_fallback = True
                self._generate_procedural_fallback_world(self.prompt)
            elif not fallback_on_error:
                raise

        return self.project.world_xml

    def build(self, prompt: str | None = None) -> BuildResult:
        """Compatibility wrapper returning BuildResult."""
        target_prompt = prompt or getattr(self, "prompt", "A 3D simulation environment")
        self.generate(target_prompt)
        return self._result()

    def inject_guidance(self, message: str, files: list[str | Path] | None = None):
        """Inject a real-time human directive into the active generation loop."""
        if message and message.strip():
            clean_files = [str(f) for f in (files or [])]
            self.guidance_queue.put((message.strip(), clean_files))

    def _has_pending_guidance(self) -> bool:
        if not self.guidance_queue.empty():
            return True
        if callable(self._external_guidance_peek):
            try:
                return bool(self._external_guidance_peek())
            except Exception:
                return False
        return False

    def _drain_guidance_items(self) -> list[tuple[str, list[str]]]:
        items: list[tuple[str, list[str]]] = []
        while not self.guidance_queue.empty():
            try:
                items.append(self.guidance_queue.get_nowait())
            except Exception:
                break
        if callable(self._external_guidance_drainer):
            try:
                for g in (self._external_guidance_drainer() or []):
                    if isinstance(g, dict):
                        msg_text = str(g.get("message") or "").strip()
                        g_files = [str(f) for f in (g.get("files") or []) if f]
                        if msg_text or g_files:
                            items.append((msg_text or "Use the attached files as additional references for the current build.", g_files))
            except Exception:
                pass
        return items

    def cancel(self):
        """Request cancellation. Safe to call from another thread."""
        self._cancelled = True
        set_cancelled()
        kill_active_processes()

        targets: list[Agent] = []
        for agent in (self.active, *self._agents):
            if agent is not None and not any(agent is seen for seen in targets):
                targets.append(agent)

        for agent in targets:
            try:
                agent.cancel()
            except Exception:
                pass

    @property
    def cancelled(self) -> bool:
        return self._cancelled or is_cancelled()

    # ─────────────────────────────────────────────────────────────────────
    # Phases
    # ─────────────────────────────────────────────────────────────────────

    def _phase_design(self, prompt: str):
        """Phase 1 — deliberate on the world brief and write design.md."""
        self._enter_phase("Design")
        designer = self._spawn(
            self.config.designer_prompt,
            search_tools, edit_tools, web_tools, shell_tools
        )

        # Bind reasoning tools with experience memory
        bind_reasoning(
            designer,
            memory_path=str(self.project_dir / ".agent" / "experiences.jsonl"),
        )
        designer.tools.include(reasoning_tools)

        tools_context = (
            "## Available Generators\n" + registry.catalogue() + "\n\n"
            "## Available Surfaces/Materials\n" + surfaces.describe_surfaces() + "\n\n"
            "## Available Lighting\n" + lighting.describe_lighting()
        )

        self._converse(
            designer,
            DESIGN_PROMPT.format(
                user_prompt=prompt,
                attachment_note=self._attachment_note(),
                tools_context=tools_context,
            ),
            phase="Design",
            files=self.files if self.files else None,
        )

        if not self._artifact(self.config.design_file):
            self.warn(f"{self.config.design_file} was not written — using prompt directly.")

    def _phase_generate(self, prompt: str):
        """Phase 2 — commission assets via sub-agent design tools and build scene.blend / scene.glb."""
        self._enter_phase("Build")
        agent_tools.reset_review_state()
        design = self._artifact(self.config.design_file)

        coder = self._spawn(
            self.config.system_prompt,
            search_tools, edit_tools, web_tools, shell_tools,
            extra=(view_image,)
        )

        # Bind shape tools (design_rock, design_tree, design_building, etc.)
        agent_tools.bind(
            coder,
            project_dir=self.project_dir,
            iterations=self.config.design_iterations,
            on_attempt=getattr(self.reporter, "design_step", None),
            has_guidance=self._has_pending_guidance,
        )
        coder.tools.include(agent_tools.shape_tools)

        if design:
            gen_prompt = GENERATE_PROMPT.format(
                attachment_note=self._attachment_note(),
                user_prompt=prompt,
                design_file=self.config.design_file,
                scene_file=self.config.scene_file,
            )
        else:
            gen_prompt = f"{self._attachment_note()}{prompt}\n\nExport `{self.config.scene_file}` and `{self.config.glb_file}`."

        build_files = ([design] if design else []) + (self.files or [])
        self._converse(coder, gen_prompt, phase="Build", files=build_files if build_files else None)

    def _phase_review(self, prompt: str):
        """Phase 3 — render, critique and fix the generated scene."""
        scene = self.scene_path()
        if not scene:
            return

        self._enter_phase("Review")
        agent_tools.reset_review_state()

        reviewer = self._spawn(
            self.config.reviewer_prompt,
            search_tools, edit_tools, web_tools, shell_tools,
            extra=(view_image,)
        )

        agent_tools.bind(
            reviewer,
            project_dir=self.project_dir,
            iterations=self.config.design_iterations,
            on_attempt=getattr(self.reporter, "design_step", None),
            has_guidance=self._has_pending_guidance,
        )
        reviewer.tools.include(agent_tools.shape_tools)
        reviewer.tools.remove("review_scene")   # ToolKit.remove() is a no-op returning False when absent

        design = self._artifact(self.config.design_file)
        review_text = REVIEW_PROMPT.format(
            attachment_note=self._attachment_note(),
            user_prompt=prompt,
        )
        review_files = ([design] if design else []) + (self.files or [])
        self._converse(reviewer, review_text, phase="Review", files=review_files if review_files else None)

    def _compile_mujoco_world(self, prompt: str):
        """Phase 4 — Compile Blender scene into high-fidelity MuJoCo world.xml."""
        scene = self.scene_path()
        if scene and scene.suffix.lower() == ".blend":
            self._enter_phase("Compile Physics")
            try:
                converter = BlendToMuJoCo(
                    blend_path=scene,
                    out_dir=self.project_dir,
                    quality=DEFAULT_QUALITY,
                    validate=False,  # Skip slow drop tests during automatic pipeline
                    cache=True,
                    verbose=False,
                    xml_name=self.config.world_xml_file,
                    metadata_dir=self.project.source_dir / "blend-to-mujoco",
                    reporter=self.reporter,
                    progress_phase="Compile Physics",
                )
                result = converter.convert()
                for w in list((getattr(result, "report", None) or {}).get("warnings", []))[:10]:
                    self.warn(f"Physics compile: {w}")
                return
            except Exception as exc:
                reason = getattr(exc, "summary", None) or f"{type(exc).__name__}: {exc}"
                if isinstance(exc, AgentCancelled):
                    raise
                if "cancelled" in str(exc).lower():
                    raise AgentCancelled(str(exc))
                if self.project.world_xml.is_file():
                    self.warn(f"The scene could not be compiled into physics ({reason}). The existing world.xml was kept "
                              "and may not match the new scene.blend; regenerate the world or simplify the scene.")
                else:
                    self.warn(f"The scene could not be compiled into physics ({reason}); "
                              "building a plain procedural stage instead.")

        if not self.project.world_xml.is_file():
            self.used_fallback = True
            self._generate_procedural_fallback_world(prompt)

    # ─────────────────────────────────────────────────────────────────────
    # Execution Primitive
    # ─────────────────────────────────────────────────────────────────────

    def _converse(self, agent: Agent, prompt: str, *, phase: str,
                  files: list[Path] | None = None) -> StreamingResponse:
        self.active = agent
        response = agent.ask(prompt, files=files, stream=True)
        self._consume(response)
        return self._drain_tools(agent, response, phase)

    def _consume(self, response: StreamingResponse):
        for chunk in response:
            if self.cancelled:
                raise AgentCancelled("World generation was stopped by user")
            if chunk.thought_topic:
                self.reporter.thought(chunk.thought_topic)
            if chunk.text:
                self.reporter.text(chunk.text)
            if chunk.finish_reason and not response.has_tool_calls:
                self.reporter.text_done()
            if chunk.error:
                self.reporter.stream_error(str(chunk.error))

    def _drain_tools(self, agent: Agent, response: StreamingResponse, phase: str) -> StreamingResponse:
        iteration = 0
        while True:
            if response.has_tool_calls:
                if self.cancelled:
                    raise AgentCancelled("World generation was stopped by user")

                if self.config.max_tool_iterations and self.config.max_tool_iterations > 0:
                    if iteration >= self.config.max_tool_iterations:
                        self.warn(f"{phase}: reached tool iteration limit ({self.config.max_tool_iterations}).")
                        break

                if over_budget := self._over_budget():
                    self.warn(f"{phase}: {over_budget}.")
                    break

                iteration += 1
                results = self._run_tools(agent.tools, response.tool_calls)

                guidance_items = self._drain_guidance_items()
                g_lines: list[str] = []
                g_files: list[str] = []
                for g_text, item_files in guidance_items:
                    self.reporter.user_guidance(g_text, files=item_files)
                    g_lines.append(
                        f"[USER STEERING DIRECTIVE]: The user watching your build sent this instruction: '{g_text}'. "
                        "Incorporate this instruction into your next actions."
                    )
                    g_files.extend(str(f) for f in (item_files or []) if f)
                extra_text = "\n\n".join(g_lines) if g_lines else None

                response = agent.tools.respond(
                    results,
                    context=response,
                    extra_text=extra_text,
                    extra_files=g_files or None,
                )
                self._consume(response)
            elif guidance_items := self._drain_guidance_items():
                g_lines = []
                g_files = []
                for g_text, item_files in guidance_items:
                    self.reporter.user_guidance(g_text, files=item_files)
                    g_lines.append(
                        f"[USER STEERING DIRECTIVE]: The user watching your build sent this instruction: '{g_text}'. "
                        "Incorporate this instruction into your next actions."
                    )
                    g_files.extend(str(f) for f in (item_files or []) if f)
                extra_text = "\n\n".join(g_lines) if g_lines else None
                if not extra_text and not g_files:
                    break
                response = agent.tools.respond(
                    [],
                    context=response,
                    extra_text=extra_text,
                    extra_files=g_files or None,
                )
                self._consume(response)
            else:
                break

        return response

    def _run_tools(self, tool_kit, calls) -> list:
        call_ids = [self._next_call_id() for _ in calls]
        for call, call_id in zip(calls, call_ids):
            self.reporter.tool_started(call_id, call.name, call.args)

        seen: dict[tuple, object] = {}
        results = []

        for idx, (call, call_id) in enumerate(zip(calls, call_ids)):
            if self.cancelled:
                self.reporter.flush(force=True)
                raise AgentCancelled("World generation was stopped by user")

            key = (call.name, json.dumps(call.args, sort_keys=True, default=str))
            if key in seen:
                results.append(seen[key])
                self.reporter.tool_finished(call_id, call.name, elapsed=0.0, skipped=True)
            else:
                started = time.time()
                try:
                    result = tool_kit.run(call)
                except Exception as exc:
                    self.reporter.tool_finished(call_id, call.name,
                                                elapsed=time.time() - started,
                                                error=str(exc)[:300])
                    self.reporter.flush(force=True)
                    raise
                elapsed = time.time() - started

                seen[key] = result
                results.append(result)
                self.reporter.tool_finished(call_id, call.name, elapsed=elapsed,
                                            result=result,
                                            error=self._tool_error(result))

            if idx + 1 < len(calls) and self._has_pending_guidance():
                for rem_call, rem_id in zip(calls[idx + 1:], call_ids[idx + 1:]):
                    results.append(ToolResponse(
                        output={"skipped": True, "reason": "Skipped so the user's live steering instruction can take effect immediately."},
                        files=[],
                    )._with_name(rem_call.name))
                    self.reporter.tool_finished(rem_id, rem_call.name, elapsed=0.0, skipped=True)
                break

        return results

    # ─────────────────────────────────────────────────────────────────────
    # Procedural Fallbacks (Guaranteed Valid MuJoCo Stages)
    # ─────────────────────────────────────────────────────────────────────

    def _generate_procedural_fallback_world(self, prompt: str) -> Path:
        """Synthesize a clean procedural MuJoCo stage matching key environment characteristics."""
        prompt_lower = (prompt or "").lower()
        self.project.assets_dir.mkdir(parents=True, exist_ok=True)

        def has(pattern: str) -> bool:
            return re.search(pattern, prompt_lower) is not None

        if has(r"\b(building|two[- ]stor(y|ies)|stor(y|ies)|roof|drop\w*|egg\w*)\b"):
            xml = self._generate_building_world(prompt)
        elif has(r"\b(earthquake\w*|seismic|shak\w*|tremor\w*)\b"):
            xml = self._generate_seismic_world(prompt)
        elif has(r"\b(terrain|hill\w*|mountain\w*|slope\w*|rugged|valley\w*)\b"):
            xml = self._generate_terrain_world(prompt)
        elif has(r"\b(city|cities|urban|traffic|streets?|roads?)\b"):
            xml = self._generate_urban_world(prompt)
        else:
            xml = self._generate_default_world(prompt)

        self.project.world_xml.write_text(xml, encoding="utf-8")
        return self.project.world_xml

    def _generate_building_world(self, prompt: str) -> str:
        return (
            '<mujoco model="two_story_building">\n'
            '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
            '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
            '  <visual>\n'
            '    <headlight ambient="0.45 0.45 0.45" diffuse="0.8 0.8 0.8" specular="0.1 0.1 0.1"/>\n'
            '    <rgba fog="0.12 0.14 0.18 1"/>\n'
            '  </visual>\n'
            '  <asset>\n'
            '    <texture type="skybox" builtin="gradient" rgb1="0.35 0.55 0.75" rgb2="0.05 0.08 0.12" width="512" height="512"/>\n'
            '    <texture name="ground_tex" type="2d" builtin="checker" rgb1="0.22 0.22 0.25" rgb2="0.16 0.16 0.19" width="512" height="512" mark="cross" markrgb="0.7 0.7 0.7"/>\n'
            '    <material name="ground_mat" texture="ground_tex" texrepeat="20 20" reflectance="0.08"/>\n'
            '    <material name="concrete" rgba="0.65 0.67 0.70 1" specular="0.2" roughness="0.7"/>\n'
            '    <material name="roof_slab" rgba="0.45 0.48 0.52 1" specular="0.15" roughness="0.8"/>\n'
            '    <material name="pillar" rgba="0.55 0.58 0.62 1" specular="0.2"/>\n'
            '  </asset>\n'
            '  <worldbody>\n'
            '    <light pos="0 0 16" dir="0 0 -1" directional="true" diffuse="0.9 0.9 0.9"/>\n'
            '    <light pos="8 10 12" dir="-0.5 -0.6 -0.8" directional="false" diffuse="0.4 0.4 0.5"/>\n'
            '    <geom name="ground" type="plane" size="60 60 0.1" material="ground_mat"/>\n'
            '    <site name="ground_target" pos="0 0 0.01" size="0.6 0.01 0.01" rgba="0.9 0.3 0.2 0.8"/>\n'
            '    <body name="building" pos="0 0 0">\n'
            '      <geom name="foundation" type="box" size="5.0 5.0 0.2" pos="0 0 0.2" material="concrete"/>\n'
            '      <geom name="col1_nw" type="cylinder" size="0.25 1.6" pos="-4.2 4.2 1.8" material="pillar"/>\n'
            '      <geom name="col1_ne" type="cylinder" size="0.25 1.6" pos="4.2 4.2 1.8" material="pillar"/>\n'
            '      <geom name="col1_sw" type="cylinder" size="0.25 1.6" pos="-4.2 -4.2 1.8" material="pillar"/>\n'
            '      <geom name="col1_se" type="cylinder" size="0.25 1.6" pos="4.2 -4.2 1.8" material="pillar"/>\n'
            '      <geom name="floor1_slab" type="box" size="5.0 5.0 0.18" pos="0 0 3.5" material="concrete"/>\n'
            '      <geom name="col2_nw" type="cylinder" size="0.25 1.6" pos="-4.2 4.2 5.2" material="pillar"/>\n'
            '      <geom name="col2_ne" type="cylinder" size="0.25 1.6" pos="4.2 4.2 5.2" material="pillar"/>\n'
            '      <geom name="col2_sw" type="cylinder" size="0.25 1.6" pos="-4.2 -4.2 5.2" material="pillar"/>\n'
            '      <geom name="col2_se" type="cylinder" size="0.25 1.6" pos="4.2 -4.2 5.2" material="pillar"/>\n'
            '      <geom name="roof_slab_geom" type="box" size="5.2 5.2 0.2" pos="0 0 7.0" material="roof_slab"/>\n'
            '      <geom name="parapet_n" type="box" size="5.2 0.1 0.25" pos="0 5.1 7.35" material="concrete"/>\n'
            '      <geom name="parapet_s" type="box" size="5.2 0.1 0.25" pos="0 -5.1 7.35" material="concrete"/>\n'
            '      <geom name="parapet_w" type="box" size="0.1 5.0 0.25" pos="-5.1 0 7.35" material="concrete"/>\n'
            '      <geom name="parapet_e" type="box" size="0.1 5.0 0.25" pos="5.1 0 7.35" material="concrete"/>\n'
            '      <site name="roof_site" pos="0 0 7.2" size="0.3 0.3 0.05" rgba="0.2 0.8 0.3 0.9"/>\n'
            '      <site name="roof_edge_site" pos="0 4.8 7.2" size="0.2 0.2 0.05" rgba="0.9 0.8 0.2 0.9"/>\n'
            '      <site name="second_floor_site" pos="0 0 3.7" size="0.2 0.2 0.05" rgba="0.3 0.5 0.9 0.7"/>\n'
            '    </body>\n'
            '  </worldbody>\n'
            '</mujoco>\n'
        )

    def _generate_seismic_world(self, prompt: str) -> str:
        return (
            '<mujoco model="seismic_test_bed">\n'
            '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
            '  <option integrator="RK4" timestep="0.001" gravity="0 0 -9.81"/>\n'
            '  <asset>\n'
            '    <material name="shaker_mat" rgba="0.3 0.35 0.4 1" specular="0.3"/>\n'
            '    <material name="ground_mat" rgba="0.2 0.22 0.25 1"/>\n'
            '  </asset>\n'
            '  <worldbody>\n'
            '    <light pos="0 0 10" dir="0 0 -1" directional="true"/>\n'
            '    <geom name="bed" type="plane" size="30 30 0.1" material="ground_mat"/>\n'
            '    <body name="shake_table" pos="0 0 0.1">\n'
            '      <joint name="shaker_x" type="slide" axis="1 0 0" damping="10.0"/>\n'
            '      <geom name="table_plate" type="box" size="4.0 4.0 0.1" material="shaker_mat"/>\n'
            '      <site name="anchor_center" pos="0 0 0.1" size="0.2 0.2 0.02" rgba="0.1 0.8 0.3 0.8"/>\n'
            '    </body>\n'
            '  </worldbody>\n'
            '  <actuator>\n'
            '    <motor joint="shaker_x" name="ground_accel" gear="5000"/>\n'
            '  </actuator>\n'
            '</mujoco>\n'
        )

    def _generate_terrain_world(self, prompt: str) -> str:
        return (
            '<mujoco model="rugged_terrain">\n'
            '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
            '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
            '  <asset>\n'
            '    <material name="rock_mat" rgba="0.45 0.42 0.38 1" roughness="0.8"/>\n'
            '  </asset>\n'
            '  <worldbody>\n'
            '    <light pos="10 10 20" dir="-0.5 -0.5 -1" directional="true"/>\n'
            '    <geom name="floor" type="plane" size="50 50 0.1" rgba="0.3 0.35 0.25 1"/>\n'
            '    <geom name="hill1" type="sphere" size="8.0" pos="5 5 -4" material="rock_mat"/>\n'
            '    <geom name="hill2" type="sphere" size="12.0" pos="-8 -4 -6" material="rock_mat"/>\n'
            '    <geom name="slope" type="box" size="6 8 0.5" pos="0 10 2" euler="15 0 0" material="rock_mat"/>\n'
            '    <site name="start_site" pos="0 0 0.1" size="0.3 0.3 0.05" rgba="0.2 0.7 0.9 0.8"/>\n'
            '  </worldbody>\n'
            '</mujoco>\n'
        )

    def _generate_urban_world(self, prompt: str) -> str:
        return (
            '<mujoco model="urban_intersection">\n'
            '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
            '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
            '  <asset>\n'
            '    <material name="asphalt" rgba="0.2 0.2 0.22 1" roughness="0.9"/>\n'
            '    <material name="sidewalk" rgba="0.6 0.6 0.6 1"/>\n'
            '  </asset>\n'
            '  <worldbody>\n'
            '    <light pos="0 0 25" dir="0 0 -1" directional="true"/>\n'
            '    <geom name="road" type="plane" size="40 40 0.1" material="asphalt"/>\n'
            '    <geom name="block_nw" type="box" size="10 10 0.15" pos="-14 14 0.15" material="sidewalk"/>\n'
            '    <geom name="block_ne" type="box" size="10 10 0.15" pos="14 14 0.15" material="sidewalk"/>\n'
            '    <geom name="block_sw" type="box" size="10 10 0.15" pos="-14 -14 0.15" material="sidewalk"/>\n'
            '    <geom name="block_se" type="box" size="10 10 0.15" pos="14 -14 0.15" material="sidewalk"/>\n'
            '    <site name="lane_n" pos="0 15 0.05" size="0.5 0.5 0.02" rgba="0.9 0.8 0.1 0.8"/>\n'
            '    <site name="lane_s" pos="0 -15 0.05" size="0.5 0.5 0.02" rgba="0.9 0.8 0.1 0.8"/>\n'
            '  </worldbody>\n'
            '</mujoco>\n'
        )

    def _generate_default_world(self, prompt: str) -> str:
        return (
            '<mujoco model="open_world">\n'
            '  <compiler angle="radian" coordinate="local" autolimits="true"/>\n'
            '  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81"/>\n'
            '  <visual>\n'
            '    <headlight ambient="0.45 0.45 0.45" diffuse="0.8 0.8 0.8"/>\n'
            '  </visual>\n'
            '  <asset>\n'
            '    <texture type="skybox" builtin="gradient" rgb1="0.3 0.5 0.7" rgb2="0.05 0.05 0.1" width="512" height="512"/>\n'
            '    <texture name="grid_tex" type="2d" builtin="checker" rgb1="0.25 0.25 0.28" rgb2="0.15 0.15 0.18" width="512" height="512" mark="cross" markrgb="0.8 0.8 0.8"/>\n'
            '    <material name="grid_mat" texture="grid_tex" texrepeat="20 20" reflectance="0.1"/>\n'
            '  </asset>\n'
            '  <worldbody>\n'
            '    <light pos="0 0 15" dir="0 0 -1" directional="true"/>\n'
            '    <geom name="ground" type="plane" size="50 50 0.1" material="grid_mat"/>\n'
            '    <site name="origin_site" pos="0 0 0.01" size="0.2 0.2 0.01" rgba="0.2 0.8 0.2 0.8"/>\n'
            '  </worldbody>\n'
            '</mujoco>\n'
        )

    # ─────────────────────────────────────────────────────────────────────
    # Internal Helpers
    # ─────────────────────────────────────────────────────────────────────

    def scene_path(self) -> Path | None:
        expected = self.project_dir / self.config.scene_file
        if expected.exists():
            return expected
        blends = sorted(self.project_dir.glob("*.blend"))
        if blends:
            return blends[0]
        glbs = sorted(self.project_dir.glob("*.glb"))
        return glbs[0] if glbs else None

    def _artifact(self, name: str) -> Path | None:
        p = self.project_dir / name
        return p if p.is_file() and p.stat().st_size > 0 else None

    def _prepare(self):
        tool_scope.set_context(project=self.project)

    def _spawn(self, prompt_file: str, *tool_collections, extra=()) -> Agent:
        clone = self.agent(prompt_file)
        clone.tools.include(*tool_collections)
        for tool in extra:
            clone.tools.add(tool)
        self._agents.append(clone)
        return clone

    def _attachment_note(self) -> str:
        if not self.files:
            return ""
        lines = ["## Reference Attachments",
                 "The user attached the following reference files:"]
        for f in self.files:
            lines.append(f"- `{f.name}`")
        lines.append("")
        return "\n".join(lines) + "\n"

    def _enter_phase(self, name: str):
        self.phases_run.append(name)
        self.reporter.phase_started(name, f"World Generation Phase: {name}")

    def _next_call_id(self) -> str:
        self._call_seq += 1
        return f"w_{self._call_seq:04d}"

    def _over_budget(self) -> str | None:
        if not self.config.max_build_seconds or self.config.max_build_seconds <= 0:
            return None
        if self._started_at is None:
            return None
        elapsed = time.time() - self._started_at
        if elapsed >= self.config.max_build_seconds:
            return f"wall-clock budget of {self.config.max_build_seconds}s exceeded"
        return None

    def warn(self, message: str):
        self.warnings.append(message)
        self.reporter.warning(message)

    def _result(self) -> BuildResult:
        scene = self.scene_path()
        glb = self.project_dir / self.config.glb_file
        glb_path = glb if glb.is_file() else None
        xml_path = self.project.world_xml if self.project.world_xml.is_file() else None
        return BuildResult(
            slug=self.project_slug,
            project_dir=self.project_dir,
            scene_path=scene,
            glb_path=glb_path,
            world_xml_path=xml_path,
            warnings=list(self.warnings),
            phases_run=list(self.phases_run),
        )

    @staticmethod
    def _tool_error(result) -> str | None:
        output = getattr(result, "output", result)
        if isinstance(output, dict):
            error = output.get("error")
            return str(error)[:300] if error else None
        if isinstance(output, str) and output.strip()[:6].lower().startswith("error"):
            return " ".join(output.split())[:300]
        return None
