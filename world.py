from __future__ import annotations

from model_config import DEFAULT_MODEL

from typing import Any
import os
import shutil
from pathlib import Path
from project import Project, Experiment
from review import Review
from shape.environment import Environment
from shape.utils.blend_to_mujoco import BlendToMuJoCo
from ai import Agent, StreamingResponse, AgentCancelled, ToolResponse
from uuid import uuid4
from tools import (
    file_tools,
    edit_tools,
    search_tools,
    shell_tools,
    vision_tools,
    experiment_design_tools,
    execution_tools,
    surrogate_tools,
    artifact_tools,
    qa_tools,
    tool_scope,
)
import json
import time
import sys

_PACKAGE_DIR = Path(__file__).resolve().parent

import threading
import queue

ASK_TIMEOUT_S = 180

def _parse_options_from_prompt(prompt: str, options: list | None = None) -> list[dict]:
    """Ensure options are a list of dicts with 't' (title) and 'd' (description)."""
    if options and isinstance(options, list):
        parsed = []
        for i, opt in enumerate(options):
            if isinstance(opt, dict):
                t = opt.get('t') or opt.get('title') or opt.get('text') or str(opt)
                d = opt.get('d') or opt.get('description') or ''
                tag = opt.get('tag') or ('default' if i == 0 else '')
                parsed.append({'t': t, 'd': d, 'tag': tag})
            elif isinstance(opt, str):
                parsed.append({'t': opt, 'd': '', 'tag': 'default' if i == 0 else ''})
        if parsed:
            return parsed

    return [
        {'t': 'Proceed with default', 'd': 'Use optimal engineering parameters.', 'tag': 'default'},
        {'t': 'Explore alternatives', 'd': 'Test broader configuration range.'}
    ]

# Module-level tool fallback for agent registration
def ask_user(prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
    """Use this method to ask the user a design or preference question with interactive choices.
    Args:
        prompt: The concise question to ask the user.
        options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
        default: Optional fallback answer if user does not answer within the timeout.
    """
    ctx = tool_scope.get_context()
    world = ctx.get('world') if ctx else None
    if world and hasattr(world, 'ask_user'):
        return world.ask_user(prompt, options=options, default=default)
    print("Require user input")
    try:
        return input(prompt + ":")
    except (EOFError, OSError):
        return default or "Proceed with your best engineering judgment and optimal defaults."

class World:
    """
    A simulatable 3D world backed by MJCF (MuJoCo XML).

    Every World is a project. Every project is a World. One world per project.

    Usage:
        # 1. Import an existing world before running an experiment
        world = World("my_project")
        world.from_blend("scene.blend")
        results = world.experiment("What's the cheapest way to drop an egg from two stories?")

        # 2. Explicit: user defines the exact world environment first
        world = World("my_project")
        world.generate("A two-story building with flat concrete roof and ground below")
        results = world.experiment("Drop an egg from the roof")

        # 3. Import: user brings a Blender scene
        world = World("my_project", blend="scene.blend")
        results = world.experiment("Test wind load on the structure")
    """

    def __init__(self, project_dir: str | Path | Project, blend: str | Path | None = None, reporter=None):
        self.project = project_dir if isinstance(project_dir, Project) else Project(project_dir)
        tool_scope.set_context(project=self.project, world=self)
        self.reporter = reporter
        self._cancelled = False
        self.used_fallback = False
        self._pending_question = None
        self._answer_event = threading.Event()
        self._user_answer = None
        self._active_env = None
        self._active_experiment = None
        self._guidance_lock = threading.Lock()
        self._pending_guidance = []
        self._guidance_queue = queue.Queue()

        self.agent = Agent(
            model=DEFAULT_MODEL,
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=os.environ.get("O5_SHAPE_PRIMARY_ACCOUNT") or None
        )

        if blend:
            try:
                if self.reporter and hasattr(self.reporter, "phase_started"):
                    self.reporter.phase_started("World Setup", "Compiling 3D scene into physical simulation assets...")
                self.from_blend(Path(blend).resolve())
                if self.reporter and hasattr(self.reporter, "phase_started"):
                    self.reporter.phase_started("World Ready", "3D physics environment compiled successfully.")
            except Exception as e:
                print(f"Notice: blend conversion failed: {e}")
                if self.reporter and hasattr(self.reporter, "warn"):
                    self.reporter.warn(f"Failed to compile {Path(blend).name} into physical assets: {e}")
        elif (self.project.dir / "scene.blend").exists() and not self.has_world:
            try:
                if self.reporter and hasattr(self.reporter, "phase_started"):
                    self.reporter.phase_started("World Setup", "Compiling 3D scene into physical simulation assets...")
                self.from_blend(self.project.dir / "scene.blend")
                if self.reporter and hasattr(self.reporter, "phase_started"):
                    self.reporter.phase_started("World Ready", "3D physics environment compiled successfully.")
            except Exception as e:
                print(f"Notice: legacy scene.blend found but skipped auto-conversion: {e}")

    def inject_guidance(self, message: str, files: list[str] | None = None):
        """Handle guidance or answers sent by the user from the UI."""
        if self.reporter and hasattr(self.reporter, "user_guidance"):
            try:
                self.reporter.user_guidance(message, files=files)
            except Exception as e:
                print(f"Notice: reporter user_guidance failed: {e}")

        if self._pending_question and not self._answer_event.is_set():
            # This message is the answer to the open question; it must not also be replayed as steering guidance.
            self._user_answer = message
            self._answer_event.set()
            return

        item = {
            "id": f"g_{int(time.time() * 1000)}",
            "message": message,
            "files": files or [],
            "time": time.time(),
        }
        with self._guidance_lock:
            self._pending_guidance.append(item)
        self._guidance_queue.put(item)

    def cancel_guidance(self, message: str):
        """Cancel pending guidance directives matching message text or ID."""
        with self._guidance_lock:
            self._pending_guidance = [
                g for g in self._pending_guidance
                if g.get("message") != message and g.get("id") != message
            ]

    def _has_pending_guidance(self) -> bool:
        """Check if any user guidance messages are waiting to be processed."""
        with self._guidance_lock:
            return len(self._pending_guidance) > 0

    def _drain_pending_guidance(self) -> list[dict]:
        """Drain all pending user guidance messages accumulated in the queue."""
        with self._guidance_lock:
            items = list(self._pending_guidance)
            self._pending_guidance.clear()
        try:
            while not self._guidance_queue.empty():
                self._guidance_queue.get_nowait()
        except Exception:
            pass
        return items

    def ask_user(self, prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
        """Use this method to ask the user a design or preference question with interactive choices.
        Args:
            prompt: The concise question to ask the user.
            options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
            default: Optional fallback answer if user does not answer within the timeout.
        """
        parsed_opts = _parse_options_from_prompt(prompt, options)
        q_id = f"q_{int(time.time() * 1000)}"
        q_data = {
            "id": q_id,
            "type": "ask",
            "question": prompt,
            "prompt": prompt,
            "options": parsed_opts,
            "default": default or (parsed_opts[0]["t"] if parsed_opts else "Proceed with optimal defaults"),
            "status": "waiting_input",
            "time": time.time(),
        }
        self._pending_question = q_data
        self._answer_event.clear()
        self._user_answer = None
        self._active_env = None

        if self.reporter:
            if hasattr(self.reporter, "ask_question"):
                self.reporter.ask_question(q_data)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._add({'type': 'ask', **q_data})
                self.reporter._emit('ask_question', q_data)

        # Wait for user input from UI (or cancel/timeout)
        answered = self._answer_event.wait(timeout=ASK_TIMEOUT_S)

        if self._cancelled:
            return "Cancelled by user."

        answer = self._user_answer if self._user_answer else q_data["default"]
        timed_out = not answered and not self._user_answer

        if self.reporter:
            if hasattr(self.reporter, "question_answered"):
                self.reporter.question_answered(q_id, answer)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._emit('question_answered', {'id': q_id, 'answer': answer})

        self._pending_question = None
        if timed_out:
            return (f"{answer} (the user did not answer within {ASK_TIMEOUT_S // 60} minutes, "
                    "so this default was used; state that assumption in your results)")
        return answer

    def cancel(self):
        """Cancel running agent loops and simulation subprocesses."""
        self._cancelled = True
        if hasattr(self, '_answer_event'):
            self._answer_event.set()
        if getattr(self, '_active_env', None) and hasattr(self._active_env, 'cancel'):
            try:
                self._active_env.cancel()
            except Exception:
                pass
        try:
            from shape_tools.runner import kill_active_processes
            kill_active_processes()
        except Exception:
            pass
        try:
            from tools.shell_tools import kill_all_jobs
            kill_all_jobs()
        except Exception:
            pass
        try:
            from ai import cancel_all_agents
            cancel_all_agents()   # also reaches the designer/worker/reviewer agents that workflows create themselves
        except Exception:
            pass
        if hasattr(self.agent, "cancel"):
            try:
                self.agent.cancel()
            except Exception:
                pass

    @property
    def project_dir(self) -> Path:
        """Visible directory for this world, retained for API compatibility."""
        return self.project.dir

    @property
    def project_slug(self) -> str:
        """Visible slug identifier for this world's project."""
        return self.project.slug if hasattr(self.project, "slug") else self.project.dir.name

    @property
    def slug(self) -> str:
        return self.project_slug

    @property
    def world_xml_path(self) -> Path:
        """Path to this world's MJCF XML file."""
        return self.project.world_xml

    @property
    def has_world(self) -> bool:
        """True if the world XML has been created or imported."""
        return self.world_xml_path.is_file()

    @property
    def active_experiment(self) -> Any | None:
        """Currently active experiment, if one is running or selected."""
        return self._active_experiment

    def _create_default_world_xml(self):
        """Creates a minimal valid MuJoCo base world if none exists."""
        self.project.assets_dir.mkdir(parents=True, exist_ok=True)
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
        self.world_xml_path.write_text(xml, encoding="utf-8")

    def chat(self, prompt: str, files: list[str] | None = None, experiment_id: str | None = None) -> str:
        """Process a conversational turn using the Main Chat Agent."""
        from workflows.main_agent import MainAgent
        if experiment_id:
            self._active_experiment = self.project.experiment(experiment_id)
        agent = MainAgent(
            project=self.project,
            experiment=self._active_experiment,
            reporter=self.reporter,
            cancel_token=lambda: self._cancelled,
            guidance_drainer=self._drain_pending_guidance,
            ask_user=self.ask_user,
        )
        return agent.chat(prompt, files=files)

    def generate(self, world_prompt: str):
        """
        Generate or replace this world from an environment description.

        Note:
            Requires a *world prompt* describing the physical environment
            (e.g. 'A two-story building with flat roof and ground below'),
            NOT an experiment prompt (e.g. 'Drop an egg safely').
        """
        try:
            env = Environment(self.project, reporter=self.reporter)
            self._active_env = env
            result = env.generate(world_prompt)
            self.used_fallback = bool(getattr(env, "used_fallback", False))
            return result
        except NotImplementedError:
            if not self.has_world:
                self._create_default_world_xml()
        finally:
            self._active_env = None

    def from_blend(self, blend_path: Path, quality: str = "fast"):
        """Convert a .blend file into this world's MJCF and base assets.

        Importing replaces the generated base-world assets. The original blend
        file and conversion report stay under ``source/`` for traceability.
        """
        if not blend_path.exists():
            raise FileNotFoundError(f"Blend file not found: {blend_path}")

        self.project.source_dir.mkdir(parents=True, exist_ok=True)
        imported_blend = self.project.source_dir / "world.blend"
        shutil.copy2(blend_path, imported_blend)

        result = BlendToMuJoCo(
            imported_blend,
            self.project.dir,
            quality=quality,  # "fast" (default, 2-4s) | "balanced" | "precise"
            xml_name=self.world_xml_path.name,
            metadata_dir=self.project.source_dir / "blend-to-mujoco",
            reporter=self.reporter,
        ).convert()

        return result

    # -------------------------
    # Public Entry Point
    # -------------------------
    def _workflow_context(self, experiment=None):
        from workflows.base import WorkflowContext
        return WorkflowContext(
            project=self.project,
            experiment=experiment,
            reporter=self.reporter,
            cancel_token=lambda: self._cancelled,
            ask_user=self.ask_user,
            guidance_drainer=self._drain_pending_guidance,
        )

    def experiment(
        self,
        prompt: str,
        references: list[str | Path] | None = None,
        experiment_id: str | None = None,
    ) -> Experiment:
        """Run the Designer -> Worker -> Reviewer pipeline once (the same workflow the chat agent dispatches)."""
        from workflows.experiment_simulation import ExperimentSimulationWorkflow
        ctx = self._workflow_context()
        ExperimentSimulationWorkflow().run(
            ctx, prompt=prompt, references=[str(r) for r in references or []], experiment_id=experiment_id,
        )
        return self._finish_experiment(ctx)

    def resume(
        self,
        experiment_id: str | None = None,
        instruction: str | None = None,
        files: list[str | Path] | None = None,
    ) -> Experiment:
        """Resume an experiment (latest if no id): re-review and fix it, without redesigning."""
        from workflows.experiment_resume import ExperimentResumeWorkflow
        ctx = self._workflow_context()
        ExperimentResumeWorkflow().run(
            ctx, instruction=instruction, references=[str(f) for f in files or []], experiment_id=experiment_id,
        )
        return self._finish_experiment(ctx)

    def _finish_experiment(self, ctx) -> Experiment:
        experiment = ctx.experiment
        self._active_experiment = experiment
        return experiment
