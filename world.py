from __future__ import annotations

from model_config import DEFAULT_CLIENT_TYPE, DEFAULT_MODEL, resolve_runtime_ai_choice

from typing import Any
import os
import shutil
from pathlib import Path
from project import Project, Experiment
from review import Review
from shape.environment import Environment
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

    def __init__(
        self,
        project_dir: str | Path | Project,
        blend: str | Path | None = None,
        reporter=None,
        compute_policy: str | None = None,
        compute_config_dir: str | Path | None = None,
        model: str | None = None,
        client_type: str | None = None,
    ):
        self.project = project_dir if isinstance(project_dir, Project) else Project(project_dir)
        tool_scope.set_context(project=self.project, world=self)
        self.reporter = reporter
        self.compute_policy = compute_policy
        self.compute_config_dir = Path(compute_config_dir).resolve() if compute_config_dir else None
        ai_choice = resolve_runtime_ai_choice(
            model_override=model,
            client_type_override=client_type,
            base_dir=self.compute_config_dir,
        )
        self.model = ai_choice["model"]
        self.client_type = ai_choice["client_type"]
        self.codex_reasoning_effort = ai_choice["codex_reasoning_effort"]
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
            model=self.model,
            client_type=self.client_type,
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=ai_choice["primary_account"],
            codex_reasoning_effort=self.codex_reasoning_effort,
            fallback_to_web=ai_choice["fallback_to_web"],
        )
        if reporter and hasattr(reporter, "warning"):
            self.agent.on_warning = reporter.warning

        if blend:
            outcome = self.from_blend(Path(blend).resolve())
            if not outcome.get("success"):
                print(f"Notice: blend conversion failed: {outcome.get('error')}")
        elif (self.project.dir / "scene.blend").exists() and not self.has_world:
            from workflows._world_service import previous_conversion_failure
            legacy = self.project.dir / "scene.blend"
            if previous_conversion_failure(self.project, legacy) is None:
                outcome = self.from_blend(legacy)
                if not outcome.get("success"):
                    print(f"Notice: scene.blend could not be compiled: {outcome.get('error')}")
            else:
                print("Notice: scene.blend failed to compile earlier and has not changed; not retrying "
                      "(see source/blend-to-mujoco/conversion_failed.json).")

    def inject_guidance(self, message: str, files: list[str] | None = None):
        """Queue steering guidance (emitted when consumed by the active agent) or answer an open ask_user prompt."""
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
        def _matches(g: dict) -> bool:
            return g.get("message") == message or g.get("id") == message

        with self._guidance_lock:
            self._pending_guidance = [
                g for g in self._pending_guidance
                if not _matches(g)
            ]
            kept = []
            while True:
                try:
                    item = self._guidance_queue.get_nowait()
                except queue.Empty:
                    break
                if not _matches(item):
                    kept.append(item)
            for item in kept:
                self._guidance_queue.put(item)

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

    def ask_user(
        self,
        prompt: str,
        options: list[str] | list[dict] | None = None,
        default: str | None = None,
        *,
        is_heavy: bool = False,
        remember: bool = False,
        msg_type: str = "ask",
    ) -> str:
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
            "type": msg_type,
            "isHeavy": bool(is_heavy),
            "remember": bool(remember),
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

        try:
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
        finally:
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
            from tools.script_runner import kill_active_scripts
            kill_active_scripts()
        except Exception:
            pass
        active_ma = getattr(self, "_active_main_agent", None)
        if active_ma is not None and hasattr(getattr(active_ma, "agent", None), "cancel"):
            try:
                active_ma.agent.cancel()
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
    def form(self) -> str:
        """mujoco, blender, gltf, 2d or mixed (from world.json; mujoco by default)."""
        return self.project.world_form()["form"]

    @property
    def has_world(self) -> bool:
        """True if the world exists in any form: world.xml, or the primary file named by world.json."""
        from kernel.world_bundle import has_world_in_any_form
        return has_world_in_any_form(self.project.dir)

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

    def chat(
        self,
        prompt: str,
        files: list[str] | None = None,
        experiment_id: str | None = None,
        model: str | None = None,
    ) -> str:
        """Process a conversational turn using the Main Chat Agent."""
        if experiment_id:
            self._active_experiment = self.project.experiment(experiment_id)
        if self._cancelled:
            from ai import AgentCancelled
            if self.reporter and hasattr(self.reporter, "user_turn") and str(prompt or "").strip():
                self.reporter.user_turn(str(prompt).strip(), files=files)
            try:
                conv_dir = Path(self._active_experiment.dir) if self._active_experiment else Path(self.project.dir)
                conv_file = conv_dir / "conversation.json"
                if conv_file.is_file():
                    data = json.loads(conv_file.read_text(encoding="utf-8"))
                else:
                    data = {
                        "project_slug": getattr(self.project, "slug", self.project.dir.name),
                        "experiment_id": getattr(self._active_experiment, "id", None),
                        "messages": [],
                    }
                msgs = data.get("messages") if isinstance(data, dict) else None
                if isinstance(msgs, list) and str(prompt or "").strip():
                    clean_p = str(prompt).strip()
                    last_u = next((m for m in reversed(msgs) if isinstance(m, dict) and m.get("role") == "user"), None)
                    if not last_u or str(last_u.get("content") or "").strip() != clean_p:
                        msgs.append({"role": "user", "content": clean_p, "created": time.time()})
                        conv_dir.mkdir(parents=True, exist_ok=True)
                        tmp_c = conv_file.with_name("conversation.json.tmp")
                        tmp_c.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                        tmp_c.replace(conv_file)
            except Exception:
                pass
            raise AgentCancelled("Execution cancelled by user.")
        from shape_tools.runner import reset_cancelled
        reset_cancelled()
        from workflows.main_agent import MainAgent
        started_at_project_root = (self._active_experiment is None)
        root_conv_path = self.project.dir / "conversation.json"
        prev_root_msgs = 0
        if started_at_project_root and root_conv_path.is_file():
            try:
                prev_data = json.loads(root_conv_path.read_text(encoding="utf-8"))
                if isinstance(prev_data, dict) and isinstance(prev_data.get("messages"), list):
                    prev_root_msgs = len(prev_data["messages"])
            except Exception:
                prev_root_msgs = 0

        def _migrate_to_experiment(exp) -> None:
            """Move Turn-1 root conversation entries into a newly promoted experiment immediately."""
            if exp is None or not started_at_project_root:
                return
            self._active_experiment = exp
            if not root_conv_path.is_file():
                return
            exp_conv_path = Path(exp.dir) / "conversation.json"
            if exp_conv_path.is_file():
                return
            try:
                root_conv = json.loads(root_conv_path.read_text(encoding="utf-8"))
                if not isinstance(root_conv, dict) or not isinstance(root_conv.get("messages"), list):
                    return
                new_msgs = root_conv["messages"][prev_root_msgs:] or root_conv["messages"]
                payload = {
                    "project_slug": getattr(self.project, "slug", self.project.dir.name),
                    "experiment_id": getattr(exp, "id", None),
                    "messages": new_msgs,
                    "memory": root_conv.get("memory", ""),
                    "history_truncated": bool(root_conv.get("history_truncated")),
                }
                exp_conv_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_conv = exp_conv_path.with_name("conversation.json.tmp")
                tmp_conv.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                tmp_conv.replace(exp_conv_path)
                if prev_root_msgs == 0:
                    root_conv_path.unlink(missing_ok=True)
                elif len(root_conv["messages"]) > prev_root_msgs:
                    trimmed = dict(root_conv)
                    trimmed["messages"] = root_conv["messages"][:prev_root_msgs]
                    tmp_root = root_conv_path.with_name("conversation.json.tmp")
                    tmp_root.write_text(json.dumps(trimmed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                    tmp_root.replace(root_conv_path)
            except Exception:
                pass

        self._on_experiment_bound = _migrate_to_experiment
        agent = MainAgent(
            project=self.project,
            experiment=self._active_experiment,
            reporter=self.reporter,
            cancel_token=lambda: self._cancelled,
            guidance_drainer=self._drain_pending_guidance,
            guidance_peek=self._has_pending_guidance,
            ask_user=self.ask_user,
            compute_policy=self.compute_policy,
            compute_config_dir=self.compute_config_dir,
            model=model or getattr(self, "model", None),
            client_type=getattr(self, "client_type", None),
            on_experiment_bound=_migrate_to_experiment,
            ctx_extra={"world": self},
        )
        self._active_main_agent = agent
        try:
            return agent.chat(prompt, files=files)
        finally:
            if getattr(agent, "experiment", None) is not None:
                _migrate_to_experiment(agent.experiment)
            self._on_experiment_bound = None
            self._active_main_agent = None

    def generate(self, world_prompt: str):
        """
        Generate or replace this world from an environment description.

        Note:
            Requires a *world prompt* describing the physical environment
            (e.g. 'A two-story building with flat roof and ground below'),
            NOT an experiment prompt (e.g. 'Drop an egg safely').
        """
        try:
            if self._cancelled:
                from ai import AgentCancelled
                raise AgentCancelled("Execution cancelled by user.")
            from shape_tools.runner import reset_cancelled
            reset_cancelled()
            env = Environment(
                self.project,
                reporter=self.reporter,
                model=self.model,
                client_type=self.client_type,
                ai_config_dir=self.compute_config_dir,
                codex_reasoning_effort=self.codex_reasoning_effort,
                guidance_drainer=self._drain_pending_guidance,
                guidance_peek=self._has_pending_guidance,
            )
            self._active_env = env
            result = env.generate(world_prompt)
            self.used_fallback = bool(getattr(env, "used_fallback", False))
            return result
        except NotImplementedError:
            if not self.has_world:
                self._create_default_world_xml()
        finally:
            self._active_env = None

    def from_blend(self, blend_path: Path, quality: str | None = None) -> dict:
        """Convert a .blend file into this world's MJCF and base assets.

        Importing replaces the generated base-world assets. The original blend file and conversion report
        stay under ``source/``. Returns the import result (``success`` is False when the conversion failed;
        the previous world is then restored and the failure is reported to the UI).
        """
        from workflows._world_service import import_blend
        return import_blend(self.project, self.reporter, blend_path, quality=quality)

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
            guidance_peek=self._has_pending_guidance,
            compute_policy=self.compute_policy,
            compute_config_dir=self.compute_config_dir,
            model=self.model,
            client_type=self.client_type,
            codex_reasoning_effort=self.codex_reasoning_effort,
            ai_config_dir=self.compute_config_dir,
            extra={"world": self},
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
