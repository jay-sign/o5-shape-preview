from __future__ import annotations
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

    lower = (prompt or '').lower()
    if ' or ' in lower:
        parts = [p.strip().rstrip('?.,') for p in prompt.split(' or ')]
        if len(parts) == 2 and len(parts[0].split()) <= 6 and len(parts[1].split()) <= 6:
            opt1 = parts[0].split()[-1].capitalize() if parts[0].split() else parts[0].capitalize()
            opt2 = parts[1].split()[0].capitalize() if parts[1].split() else parts[1].capitalize()
            return [
                {'t': opt1, 'd': 'Recommended test condition.', 'tag': 'default'},
                {'t': opt2, 'd': 'Alternative configuration.'}
            ]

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
            model="gemini-3.8-flash-high",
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
            self._user_answer = message
            self._answer_event.set()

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
        self._answer_event.wait(timeout=180)

        if self._cancelled:
            return "Cancelled by user."

        answer = self._user_answer if self._user_answer else q_data["default"]

        if self.reporter:
            if hasattr(self.reporter, "question_answered"):
                self.reporter.question_answered(q_id, answer)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._emit('question_answered', {'id': q_id, 'answer': answer})

        self._pending_question = None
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

    @classmethod
    def is_experiment_prompt(cls, prompt: str) -> bool:
        """Determines whether a user prompt is asking for a simulation experiment or a pure 3D world."""
        import re
        p = (prompt or '').lower().strip()
        sim_keywords = [
            'experiment', 'simulate', 'simulation', 'test', 'drop', 'egg', 'fall',
            'earthquake', 'seismic', 'shake', 'flood', 'domino', 'evolve',
            'cheapest way', 'best design', 'which design', 'which tower',
            'survive', 'survival', 'optimize', 'optimization', 'telemetry',
            'rl', 'reinforcement learning', 'agentic', 'outbreak', 'infection',
            'collision', 'impact', 'aerodynamic', 'drag', 'physics', 'load',
            'structural integrity', 'trajectory', 'velocity', 'stress test',
            'eval', 'evaluate', 'evaluation', 'measure', 'analysis', 'analyze',
            'benchmark', 'force', 'energy', 'spring', 'mass', 'weight', 'speed',
            'acceleration', 'friction', 'gravity', 'pressure', 'vibration',
            'oscillation', 'deflection', 'strain', 'stress', 'study', 'investigate',
        ]
        world_keywords = [
            'scene', 'environment', 'world', 'landscape', 'cabin', 'castle',
            'room', 'house', 'building', 'terrain', 'city', 'forest', 'tree',
            'mountain', 'island', 'alley', 'garden', 'street', 'village'
        ]

        def has_word(words, text):
            return any(re.search(r'\b' + re.escape(w) + r'\b', text) for w in words)

        if has_word(sim_keywords, p):
            return True
        if any(p.startswith(prefix) for prefix in ('create ', 'make ', 'generate ', 'design ', 'build ')):
            if has_word(world_keywords, p):
                return False
            return True
        if any(w in p for w in ('how ', 'what ', 'why ', 'which ', '?', 'find ', 'compare ')):
            return True
        if not has_word(world_keywords, p):
            return True
        return False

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

    def _derive_world_prompt(self, experiment_prompt: str) -> str:
        """
        Extract a generic, reusable world description from an experiment prompt.

        Example:
            'What\'s the cheapest way to drop an egg from two stories without breaking it?'
            -> 'A two-story concrete building with a flat roof and ground below.'
        """
        try:
            res = self.agent.ask(
                f"Extract a generic physical 3D world/environment description (just 1 or 2 sentences describing the physical terrain, room, or ground without the experiment goal or actors) from this request:\n\n{experiment_prompt}\n\nReturn only the world description."
            )
            desc = res.text.strip()
            if desc:
                return desc
        except Exception:
            pass
        return "A physics simulation environment with a flat ground plane and open space."

    def _resolve_references(self, experiment, references: list[str | Path] | None) -> list[str]:
        """Copy supplied reference files into the experiment that uses them."""
        if not references:
            return []

        copied_references: list[Path] = []
        for reference in references:
            if not reference:
                continue
            source = Path(reference).expanduser().resolve()
            if not source.is_file():
                if self.reporter and hasattr(self.reporter, "log_warning"):
                    self.reporter.log_warning(f"Reference file not found: {source}")
                continue

            destination = experiment.references_dir / source.name
            suffix = 2
            while destination.exists():
                destination = experiment.references_dir / f"{source.stem}-{suffix}{source.suffix}"
                suffix += 1
            shutil.copy2(source, destination)
            copied_references.append(destination)

        return [str(path.relative_to(self.project.dir)) for path in copied_references]

    # -------------------------
    # Internal helpers
    # -------------------------
    def render_stream(self, response: StreamingResponse):
        """Render a stream of chunks to the console and reporter."""
        for chunk in response:
            if self._cancelled:
                raise AgentCancelled("Execution cancelled by user.")

            if chunk.thought_topic:
                print(f"\033[90m[Thinking] {chunk.thought_topic}\033[0m")
                if self.reporter and hasattr(self.reporter, "thought"):
                    self.reporter.thought(chunk.thought_topic)

            if chunk.text:
                print(chunk.text, end="", flush=True)
                if self.reporter and hasattr(self.reporter, "text"):
                    self.reporter.text(chunk.text)

            if chunk.finish_reason and not response.has_tool_calls:
                print()
                if self.reporter and hasattr(self.reporter, "text_done"):
                    self.reporter.text_done()

            if chunk.error:
                print(
                    f"\n\033[91m[Error] {chunk.error}\033[0m",
                    file=sys.stderr,
                )
                if self.reporter and hasattr(self.reporter, "stream_error"):
                    self.reporter.stream_error(str(chunk.error))
                raise RuntimeError(f"Stream error: {chunk.error}")

    def _fmt_arg(self, v, max_len: int = 120) -> str:
        """Stringify a tool arg value, force single-line, truncate if too long."""
        if isinstance(v, str):
            s = " ".join(v.split())  # removes newlines, tabs, extra spaces
        else:
            s = repr(v)

        if len(s) > max_len:
            s = s[:max_len] + "..."

        return s

    def _fmt_result(self, result, val_max: int = 120) -> str:
        """
        Stringify a tool result for display, truncating per-value not the whole string.

        For dicts: all keys are shown, but string values longer than val_max are clipped.
        For plain strings: collapse newlines and clip at val_max*2.
        """
        output = getattr(result, "output", result)

        if isinstance(output, dict):
            parts = []
            for k, v in output.items():
                if isinstance(v, str):
                    v_clean = v.strip().replace("\n", " ")
                    v_repr = f'"{v_clean[:val_max]}..."' if len(v_clean) > val_max else f'"{v_clean}"'
                else:
                    try:
                        v_repr = json.dumps(v, ensure_ascii=False)
                    except Exception:
                        v_repr = repr(v)
                parts.append(f"{k}: {v_repr}")
            return "{" + ",  ".join(parts) + "}"

        elif isinstance(output, str):
            s = output.strip().replace("\n", " ")
            cap = val_max * 2
            return s if len(s) <= cap else s[:cap] + "..."

        else:
            s = repr(output)
            return s if len(s) <= val_max * 2 else s[: val_max * 2] + "..."

    def _run_tools(self, tool_kit, calls):
        """Run tool calls one at a time with per-tool timing + result preview."""
        tool_call_ids = {}
        for tc in calls:
            cid = f"c_{uuid4().hex[:8]}"
            tool_call_ids[id(tc)] = cid
            args_str = ", ".join(f"{k}={self._fmt_arg(v)}" for k, v in tc.args.items())
            print(f"\033[34m[Tool Call]\033[0m \033[1m{tc.name}\033[0m({args_str})")
            if self.reporter and hasattr(self.reporter, "tool_started"):
                self.reporter.tool_started(cid, tc.name, tc.args)

        seen = {}  # dedup_key -> ToolResponse
        results = []

        for tc in calls:
            if self._cancelled:
                raise AgentCancelled("Execution cancelled by user.")

            cid = tool_call_ids.get(id(tc), f"c_{uuid4().hex[:8]}")
            try:
                dedup_key = (tc.name, json.dumps(tc.args, sort_keys=True))
            except Exception:
                dedup_key = (tc.name, repr(tc.args))

            if dedup_key in seen:
                results.append(seen[dedup_key])
                print(f"  \033[33m(deduped) {tc.name}\033[0m")
                if self.reporter and hasattr(self.reporter, "tool_finished"):
                    self.reporter.tool_finished(cid, tc.name, elapsed=0.0, skipped=True)
                continue

            t0 = time.time()
            error = None
            result = None
            try:
                result = tool_kit.run(tc)
            except Exception as exc:
                error = str(exc)
                result = ToolResponse(output={"error": f"Tool execution failed: {exc}"}, files=[])._with_name(tc.name)
            finally:
                elapsed = time.time() - t0
                if result is not None:
                    seen[dedup_key] = result
                    results.append(result)
                    result_preview = self._fmt_result(result)
                    print(f"  \033[32m[OK] {tc.name}  ({elapsed:.2f}s)  ->\033[0m {result_preview}")
                if self.reporter and hasattr(self.reporter, "tool_finished"):
                    self.reporter.tool_finished(cid, tc.name, elapsed=elapsed, result=result, error=error)

        return results

    def _execute_agent_loop(self, agent_instance, prompt: str, files=None):
        """Run an agent turn with streaming, in-flight steering, and tool execution loop."""
        response = agent_instance.ask(prompt, files=files, stream=True)
        self.render_stream(response)

        while True:
            if response.has_tool_calls:
                # 1. Wait for all active tool calls to complete execution
                results = self._run_tools(agent_instance.tools, response.tool_calls)

                # 2. Check for any steer input received during tool calls
                pending = self._drain_pending_guidance()

                # 3. Build tool response parts
                response_parts = []
                for tr in results:
                    response_parts.extend(tr.to_parts(agent_instance))

                # 4. Inject steer directives into the trace alongside tool outputs
                if pending:
                    guidance_lines = [
                        f"[USER STEERING DIRECTIVE DURING RUN]: {g['message']}"
                        for g in pending if g.get('message', '').strip()
                    ]
                    if guidance_lines:
                        response_parts.append({"text": "\n\n".join(guidance_lines)})
                    for g in pending:
                        for fpath in (g.get("files") or []):
                            try:
                                response_parts.append(agent_instance._process_file(fpath))
                            except Exception as exc:
                                print(f"Warning: could not attach steer file {fpath}: {exc}")

                trace = response._trace
                trace.append({"role": "user", "parts": response_parts})
                response = agent_instance.tools._respond_stream(trace, agent_instance)
                self.render_stream(response)

            elif self._has_pending_guidance():
                # No tool calls, but steer input was received right before the turn finished
                pending = self._drain_pending_guidance()
                user_parts = []
                guidance_lines = [
                    f"[USER STEERING DIRECTIVE]: {g['message']}"
                    for g in pending if g.get('message', '').strip()
                ]
                if guidance_lines:
                    user_parts.append({"text": "\n\n".join(guidance_lines)})
                for g in pending:
                    for fpath in (g.get("files") or []):
                        try:
                            user_parts.append(agent_instance._process_file(fpath))
                        except Exception as exc:
                            print(f"Warning: could not attach steer file {fpath}: {exc}")

                trace = response._trace
                trace.append({"role": "user", "parts": user_parts})
                response = agent_instance.tools._respond_stream(trace, agent_instance)
                self.render_stream(response)

            else:
                # No tool calls and no pending steer directives
                break

        return response

    # -------------------------
    # Pipeline Stages
    # -------------------------
    def _run_designer(self, experiment: Experiment, prompt: str, references: list[str] | None = None):
        self._active_experiment = experiment
        design_path = experiment.design_path.relative_to(self.project.dir)

        print("\033[1;36m[DESIGNING] Creating the experiment plan...\033[0m\n")
        if self.reporter and hasattr(self.reporter, "phase_started"):
            self.reporter.phase_started("Designing", "Creating the experiment plan...")
        designer = self.agent(
            "experiment_designer.md",
            experiment_design_path=str(design_path),
        )
        designer.tools.include(
            file_tools,
            edit_tools,
            search_tools,
            vision_tools,
            experiment_design_tools,
        )

        designer.tools.add(self.ask_user)

        response = self._execute_agent_loop(designer, prompt, files=references)
        return response

    def _run_experiment(self, experiment: Experiment, prompt: str, references: list[str] | None = None, is_resumption: bool = False, instruction: str | None = None):
        experiment_design_path = str(experiment.design_path.relative_to(self.project.dir))
        artifacts_rel = str(experiment.artifacts_dir.relative_to(self.project.dir))

        # Worker
        print("\n\033[1;36m[EXPERIMENTING] Executing the experiment plan...\033[0m\n")
        if self.reporter and hasattr(self.reporter, "phase_started"):
            self.reporter.phase_started("Experimenting", "Executing the experiment plan...")
        worker = self.agent(
            "worker.md",
            experiment_design_path=experiment_design_path,
            artifacts_rel=artifacts_rel,
        )
        worker.tools.include(
            file_tools,
            edit_tools,
            search_tools,
            shell_tools,
            execution_tools,
            vision_tools,
            artifact_tools,
        )
        worker.tools.add(self.ask_user)

        # Reviewer with typed Pydantic structured output
        reviewer = self.agent("reviewer.md", experiment_design_path=experiment_design_path)
        reviewer.tools.include(
            search_tools,
            vision_tools,
            qa_tools,
        )
        reviewer.response_format = Review

        # Initial turn: if resuming with existing review findings, feed them directly to the Worker
        if is_resumption and experiment.review_path.is_file():
            review_text = experiment.review_path.read_text(encoding="utf-8")
            print(f"\033[1;33m[RESUMING] Passing existing Reviewer audit findings to Worker for remediation...\033[0m\n")
            worker_feedback = (
                f"The experiment is resumed. The Reviewer previously audited your deliverables and reported the following issues in {experiment.review_path.relative_to(self.project.dir)}:\n\n"
                f"{review_text}\n\n"
            )
            if instruction:
                worker_feedback += f"Additional user instruction for this resumption:\n{instruction}\n\n"
            worker_feedback += f"Please address these issues, update the deliverables in {artifacts_rel}, and confirm when complete."
            _ = self._execute_agent_loop(worker, worker_feedback, files=references)
        else:
            worker_prompt = (
                f"Execute the approved experiment contract at {experiment_design_path}. "
                f"Produce all required deliverables under {artifacts_rel}."
            )
            if instruction:
                worker_prompt += f"\n\nAdditional user instruction:\n{instruction}"
            _ = self._execute_agent_loop(worker, worker_prompt, files=references)

        # Review & Revision Loop
        max_reviews_turns = 2
        for round_num in range(1, max_reviews_turns + 1):
            if self.reporter and hasattr(self.reporter, "phase_started"):
                self.reporter.phase_started(f"Review Round {round_num}", f"Auditing deliverables (Round {round_num})")

            reviewer_prompt = (
                f"Audit the deliverables in {artifacts_rel} against {experiment_design_path}. "
                f"Check correctness gates, plan-versus-delivered, and acceptance criteria. "
                f"Return your structured review decision for Round {round_num}."
            )
            response = self._execute_agent_loop(reviewer, reviewer_prompt, files=references)

            # Hydrate into typed Pydantic Review object
            if response.json:
                review = Review(**response.json)
            else:
                verdict = "PASS" if "verdict: pass" in response.text.lower() else "FAIL"
                review = Review(
                    verdict=verdict,
                    round_number=round_num,
                    summary=response.text,
                )

            # Auto-save clean review.md on disk for the user's records
            experiment.review_path.write_text(review.to_markdown(), encoding="utf-8")
            if self.reporter and hasattr(self.reporter, "review_updated"):
                try:
                    self.reporter.review_updated(review.model_dump())
                except Exception:
                    pass

            if review.is_approved:
                print(f"\n\033[1;32m[APPROVED] Deliverables passed review on round {round_num}!\033[0m")
                print(f"Summary: {review.summary}\n")
                return review
            else:
                print(
                    f"\n\033[1;33m[REVISE] Reviewer requested fixes (Round {round_num}/{max_reviews_turns}). "
                    f"Blockers: {len(review.blockers)}, Majors: {len(review.majors)}\033[0m"
                )

                if round_num < max_reviews_turns:
                    # Provide clean, typed issue feedback to the Worker
                    feedback_items = []
                    for b in review.blockers:
                        feedback_items.append(f"- BLOCKER on [{b.target}]: {b.issue}\n  Action Required: {b.fix}")
                    for m in review.majors:
                        feedback_items.append(f"- MAJOR on [{m.target}]: {m.issue}\n  Action Required: {m.fix}")

                    worker_feedback = (
                        f"The Reviewer audited your deliverables and reported the following issues:\n\n"
                        + "\n".join(feedback_items)
                        + f"\n\nPlease address these issues, update the files in {artifacts_rel}, and confirm when complete."
                    )
                    _ = self._execute_agent_loop(worker, worker_feedback)

        print(
            f"\n\033[1;31m[NOT APPROVED] Review did not pass after "
            f"{max_reviews_turns} rounds. See {experiment.review_path.relative_to(self.project.dir)} "
            f"for the remaining findings.\033[0m\n"
        )
        return review

    # -------------------------
    # Public Entry Point
    # -------------------------
    def experiment(
        self,
        prompt: str,
        references: list[str | Path] | None = None,
        experiment_id: str | None = None,
    ) -> Experiment:
        """Start a new experiment, using experiment_id if provided."""
        if not self.has_world:
            world_prompt = self._derive_world_prompt(prompt)
            self.generate(world_prompt)

        experiment = self.project.experiment(experiment_id)
        self._active_experiment = experiment
        if self.reporter and hasattr(self.reporter, "bind_experiment"):
            self.reporter.bind_experiment(experiment)
        references = self._resolve_references(experiment, references)

        # Bind active experiment context so tools automatically route paths & AppData companions
        tool_scope.set_context(project=self.project, experiment=experiment)

        # -------------------------
        # Stage 1: Experiment Designing
        # -------------------------
        self._run_designer(experiment, prompt, references)

        if not experiment.design_path.is_file():
            raise RuntimeError(
                f"Experiment design contract was not created at "
                f"'{experiment.design_path.relative_to(self.project.dir)}'. "
                f"The Designer stage failed or ended without saving the experiment contract."
            )

        # -------------------------
        # Stage 2: Worker Execution
        # -------------------------
        review = self._run_experiment(experiment, prompt, references)
        # The server turns this explicit outcome into either a completed run or
        # a resumable ``needs_attention`` state.  Keeping it on the Experiment
        # also makes the result available to callers that use World directly.
        experiment.review_approved = bool(review and review.is_approved)
        experiment.review_summary = review.summary if review else ""

        return experiment

    def resume(
        self,
        experiment_id: str | None = None,
        instruction: str | None = None,
        files: list[str | Path] | None = None,
    ) -> Experiment:
        """
        Resume an interrupted or in-progress experiment.

        If experiment_id is omitted, automatically finds and resumes the latest
        experiment in this project. Skips re-designing and jumps directly into
        the Worker & Reviewer remediation loop.

        Args:
            experiment_id: Specific experiment ID to resume (e.g. 'exp_20261028_115055_07a426').
                           If None, resumes the most recent experiment.
            files: Optional reference files to add to the resumed experiment.

        Returns:
            The resumed Experiment instance.
        """
        if experiment_id is not None:
            experiment = self.project.experiment(experiment_id)
        else:
            exps = self.project.experiments
            if not exps:
                raise ValueError(f"No existing experiments found in project '{self.project.dir.name}' to resume.")
            experiment = exps[-1]

        if self.reporter and hasattr(self.reporter, "bind_experiment"):
            self.reporter.bind_experiment(experiment)

        self._active_experiment = experiment
        references = self._resolve_references(experiment, files)
        # Bind active experiment context so tools automatically route paths & AppData companions
        tool_scope.set_context(project=self.project, experiment=experiment)

        title = experiment.title or experiment.id
        if not experiment.design_path.is_file():
            print(f"\n\033[1;36m[RESUMING] Contract '{experiment.design_path.name}' not found. Running Designer first...\033[0m\n")
            self._run_designer(experiment, prompt=title, references=references)
        if not experiment.design_path.is_file():
            raise RuntimeError(
                f"Experiment design contract was not created at "
                f"'{experiment.design_path.relative_to(self.project.dir)}'. "
                f"The Designer stage failed or ended without saving the experiment contract."
            )
        print(f"\n\033[1;36m[RESUMING] Resuming experiment {experiment.id}: {title}...\033[0m\n")

        # Skip Designer, directly run Worker & Reviewer remediation loop
        review = self._run_experiment(
            experiment,
            prompt=title,
            references=references,
            is_resumption=True,
            instruction=instruction,
        )
        experiment.review_approved = bool(review and review.is_approved)
        experiment.review_summary = review.summary if review else ""

        return experiment
