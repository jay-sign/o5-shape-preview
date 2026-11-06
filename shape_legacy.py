"""
o5 Shape — the generation workflow.

This is the file to edit when you want to change how an environment gets built.
It contains three things and nothing else:

    1. BuildConfig    — every knob (model, prompts, limits, filenames)
    2. The prompts     — the text driving each phase, as module constants
    3. Environment     — build() and one method per phase

Read build() first; it is the whole workflow in three lines.

Each phase runs as its own agent with its own system prompt, and each _converse()
is a fresh conversation — so phases remember nothing and hand off through files on
disk. design.md exists because the thinking has to be written down to survive the
handoff between the designer and the coder.

The standing instructions live in prompts/{designer,coder,reviewer}.txt and are
deliberately left exactly as authored; the constants below are only the turn that
kicks each phase off.

Where the other pieces live:
    shape_naming.py     folder naming, working_dir()
    shape_reporting.py  where progress output goes (console vs. JSON events)
    server.py           the Electron bridge — builds an Environment with a JsonReporter
    shape_tools/        procedural generators, materials, lighting, scene management
    reasoning_tools/    cognitive workspace for the designer
"""

import json
import queue
import time
from dataclasses import dataclass, field
from pathlib import Path

from ai import Agent, StreamingResponse, AgentCancelled, ToolResponse
from ai.tools import edit_tools, search_tools, web_tools, shell_tools
from ai.tools.vision_tools import view_image
from ai.tools.shell_tools import set_sandbox as set_shell_sandbox

from shape_naming import project_slug, working_dir
from shape_reporting import Reporter, ConsoleReporter

# New tool imports from the preview pipeline
from shape_tools import agent_tools
from shape_tools import registry, surfaces, lighting
from reasoning_tools.cognitive_workspace import reasoning_tools, bind as bind_reasoning


# ═══════════════════════════════════════════════════════════════════════════
# Configuration — every knob in one place
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class BuildConfig:
    """Tunables for a build. Pass a modified copy to Environment(config=...)."""

    # -- Model --
    model: str = "gemini-3.8-flash-high"
    client_type: str = "ANTIGRAVITY"

    # -- Where the system prompts live, relative to root_dir --
    prompts_dir: str = "prompts"

    # -- Per-phase system prompts, relative to prompts_dir --
    designer_prompt: str = "designer.txt"
    system_prompt: str = "coder.txt"
    reviewer_prompt: str = "reviewer.txt"

    # -- Expected output filenames --
    scene_file: str = "scene.blend"
    design_file: str = "design.md"

    # -- Sub-agent iterations --
    design_iterations: int = 5      # how many iterations each design_* sub-agent gets

    # -- Guard rails (0 = unlimited / disabled) --
    max_tool_iterations: int = 0    # 0 = unlimited tool iterations (stopped by natural convergence/finish)
    max_build_seconds: int = 0      # 0 = unlimited wall-clock budget


# ═══════════════════════════════════════════════════════════════════════════
# Phase prompts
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

The design for this scene is already written. `{design_file}` is attached and is in this \
directory — it is your source of truth. Reference images/videos are also attached. \
Build what it describes faithfully and export `{scene_file}`.\
"""


# ═══════════════════════════════════════════════════════════════════════════
# Result
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class BuildResult:
    """What a build produced. Returned by Environment.build()."""
    slug: str
    project_dir: Path
    scene_path: Path | None
    warnings: list[str] = field(default_factory=list)
    phases_run: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.scene_path is not None


# ═══════════════════════════════════════════════════════════════════════════
# The workflow
# ═══════════════════════════════════════════════════════════════════════════

class Environment:
    """
    One 3D environment build: one prompt in, one scene.blend out.

    Three phases. A designer deliberates and elevates the user's brief into
    design.md; a coder commissions assets via sub-agent design tools and
    assembles the scene; a reviewer renders, critiques and fixes.
    """

    def __init__(
        self,
        prompt: str,
        *,
        files: list[str | Path] | None = None,
        projects_dir: str | Path | None = None,
        root_dir: str | Path | None = None,
        model: str | None = None,
        reporter: Reporter | None = None,
        config: BuildConfig | None = None,
        resume: bool = False,
        instruction: str | None = None,
        project_slug_override: str | None = None,
        agent: Agent | None = None,
        project_dir: str | Path | None = None,
        chat_id: str | None = None,
        parent_slug: str | None = None,
    ):
        self.config = config or BuildConfig()
        self.prompt = prompt
        self.resume = resume
        self.instruction = instruction or ""
        self.files = [Path(f) for f in (files or [])]
        self.reporter = reporter or ConsoleReporter()
        self.guidance_queue: queue.Queue[tuple[str, list[str]]] = queue.Queue()

        self.root_dir = Path(root_dir).resolve() if root_dir else Path(__file__).parent.resolve()
        base = Path(projects_dir) if projects_dir else self.root_dir / "projects"

        if project_dir is not None:
            self.project_dir = Path(project_dir).resolve()
            self.project_slug = project_slug_override or self.project_dir.name
        else:
            self.project_slug = project_slug_override or project_slug(prompt)
            self.project_dir = base / self.project_slug

        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.chat_id = chat_id
        self.parent_slug = parent_slug or (
            self.project_dir.parent.parent.name
            if self.project_dir.parent.name == "chats"
            else self.project_slug
        )

        # Copy reference attachments into project_dir / "references" for permanence
        copied_files = []
        if self.files:
            ref_dir = self.project_dir / "references"
            ref_dir.mkdir(parents=True, exist_ok=True)
            import shutil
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

        if agent is not None:
            self.agent = agent
        else:
            try:
                self.agent = Agent(
                    model=model or self.config.model,
                    client_type=self.config.client_type,
                )
            except Exception as e:
                self.agent = None
                self.warnings.append(f"Agent initialization deferred: {e}")

        self.active: Agent | None = None
        self._agents: list[Agent] = []

        self.warnings: list[str] = []
        self.phases_run: list[str] = []
        self._cancelled = False
        self._started_at: float | None = None
        self._call_seq = 0

        self.reporter.bind(self)

    def inject_guidance(self, message: str, files: list[str | Path] | None = None):
        """Inject a real-time human directive into the active build loop."""
        if message and message.strip():
            clean_files = [str(f) for f in (files or [])]
            self.guidance_queue.put((message.strip(), clean_files))

    # ─────────────────────────────────────────────────────────────────────
    # The workflow
    # ─────────────────────────────────────────────────────────────────────

    def build(self) -> BuildResult:
        """
        Run the full generation workflow.
        In normal mode: Design → Build → Review.
        In resume/continuation mode: Continue → Review.
        """
        self._started_at = time.time()
        try:
            from shape_tools.runner import reset_cancelled
            reset_cancelled()
        except Exception:
            pass
        self._prepare()

        with working_dir(self.project_dir):
            if self.resume:
                self._phase_continue()
            else:
                self._phase_design()
                self._phase_generate()
                self._phase_review()

        return self._result()

    def _phase_continue(self):
        """
        Continuation Phase — loads existing scene.blend and applies user refinements/additions.
        """
        self._enter_phase("Continue")
        agent_tools.reset_review_state()

        # If this is a new chat continuing a world, copy existing scene.blend from prior chat/parent
        scene_file = self.project_dir / self.config.scene_file
        if not scene_file.exists():
            parent_dir = self.project_dir.parent.parent if self.project_dir.parent.name == "chats" else self.project_dir
            candidate = None
            if parent_dir != self.project_dir:
                chats_dir = parent_dir / "chats"
                if chats_dir.is_dir():
                    for c_dir in sorted(chats_dir.iterdir(), key=lambda d: d.name, reverse=True):
                        if c_dir != self.project_dir and (c_dir / self.config.scene_file).exists():
                            candidate = c_dir / self.config.scene_file
                            break
                if not candidate and (parent_dir / self.config.scene_file).exists():
                    candidate = parent_dir / self.config.scene_file
            if candidate and candidate.exists():
                import shutil
                try:
                    shutil.copy2(candidate, scene_file)
                except Exception:
                    pass

        design = self._artifact(self.config.design_file)
        if not design and self.project_dir.parent.name == "chats":
            # Check if design.md exists in prior chats or parent
            parent_dir = self.project_dir.parent.parent
            chats_dir = parent_dir / "chats"
            if chats_dir.is_dir():
                for c_dir in sorted(chats_dir.iterdir(), key=lambda d: d.name, reverse=True):
                    if c_dir != self.project_dir and (c_dir / self.config.design_file).exists():
                        design = c_dir / self.config.design_file
                        break

        coder = self._spawn(self.config.system_prompt,
                            search_tools, edit_tools, web_tools, shell_tools,
                            extra=(view_image,))

        agent_tools.bind(coder, project_dir=self.project_dir,
                         iterations=self.config.design_iterations,
                         on_attempt=self.reporter.design_step)
        coder.tools.include(agent_tools.shape_tools)

        instruction_text = self.instruction.strip() if self.instruction else "Review and continue building the scene to completion."
        duration = getattr(self, '_base_duration', None)
        self.reporter.continuation_started(instruction_text, duration=duration)

        prompt = (
            f"You are continuing development on an existing 3D environment scene: '{self.project_slug}'.\n"
            f"The existing scene file `{self.config.scene_file}` is present in the working directory.\n\n"
            f"USER CONTINUATION INSTRUCTION:\n{instruction_text}\n\n"
            f"Do NOT delete or reset existing collections or objects unless specifically asked. "
            f"Call `inspect_scene()` or render a `view_image()` / `preview()` to understand what is currently in the scene, "
            f"then commission any new assets needed with `design_*` tools, apply the requested changes in Blender, "
            f"and save the updated `{self.config.scene_file}`."
        )

        build_files = ([design] if design else []) + (self.files or [])
        self._converse(coder, prompt, phase="Continue",
                       files=build_files if build_files else None)

        if self.scene_path():
            self._phase_review()

    def _phase_design(self):
        """
        Phase 1 — deliberate on the brief and write design.md.

        The designer agent uses cognitive reasoning tools to run a multi-step
        deliberation pipeline before writing design.md. It also receives context
        about all available generators, surfaces, and lighting presets.
        """
        self._enter_phase("Design")
        designer = self._spawn(self.config.designer_prompt,
                                search_tools, edit_tools, web_tools, shell_tools)

        # Bind reasoning tools with experience memory
        bind_reasoning(
            designer,
            memory_path=str(self.project_dir / ".agent" / "experiences.jsonl"),
        )
        designer.tools.include(reasoning_tools)

        # Build tools context for the deliberation
        tools_context = (
            "## Available Generators\n" + registry.catalogue() + "\n\n"
            "## Available Surfaces/Materials\n" + surfaces.describe_surfaces() + "\n\n"
            "## Available Lighting\n" + lighting.describe_lighting()
        )

        self._converse(
            designer,
            DESIGN_PROMPT.format(
                user_prompt=self.prompt,
                attachment_note=self._attachment_note(),
                tools_context=tools_context,
            ),
            phase="Design",
            files=self.files,
        )

        if not self._artifact(self.config.design_file):
            self.warn(f"{self.config.design_file} was not written — the build "
                      f"phase will work from the prompt alone.")

    def _phase_generate(self):
        """
        Phase 2 — commission assets via sub-agent design tools and build the scene.

        The coder agent has access to design_rock(), design_tree(), design_building()
        etc. which each spawn a specialist sub-agent that iterates on renders in
        isolated Blender subprocesses. The coder assembles the returned snippets
        into a scene script and exports scene.glb.
        """
        self._enter_phase("Build")
        agent_tools.reset_review_state()
        design = self._artifact(self.config.design_file)

        coder = self._spawn(self.config.system_prompt,
                            search_tools, edit_tools, web_tools, shell_tools,
                            extra=(view_image,))

        # Bind the shape tools (design_rock, design_tree, etc.) with live trial reporting
        agent_tools.bind(coder, project_dir=self.project_dir,
                         iterations=self.config.design_iterations,
                         on_attempt=self.reporter.design_step)
        coder.tools.include(agent_tools.shape_tools)

        prompt = self.prompt
        if design:
            prompt = GENERATE_PROMPT.format(
                attachment_note=self._attachment_note(),
                user_prompt=self.prompt,
                design_file=self.config.design_file,
                scene_file=self.config.scene_file,
            )
        else:
            prompt = f"{self._attachment_note()}{self.prompt}"

        build_files = ([design] if design else []) + (self.files or [])
        self._converse(coder, prompt, phase="Build",
                       files=build_files if build_files else None)

    def _phase_review(self):
        """
        Phase 3 — render, critique and fix the generated scene.

        The reviewer has the same tool set as the coder (including sub-agent
        design tools) so it can re-commission assets or fix materials.
        """
        if not self.scene_path():
            return

        self._enter_phase("Review")
        agent_tools.reset_review_state()

        reviewer = self._spawn(self.config.reviewer_prompt,
                               search_tools, edit_tools, web_tools, shell_tools,
                               extra=(view_image,))

        # Give the reviewer the same shape tools as the coder with trial reporting,
        # but remove review_scene so the reviewer uses view_image directly
        agent_tools.bind(reviewer, project_dir=self.project_dir,
                         iterations=self.config.design_iterations,
                         on_attempt=self.reporter.design_step)
        reviewer.tools.include(agent_tools.shape_tools)
        reviewer.tools.remove("review_scene")

        design = self._artifact(self.config.design_file)
        review_prompt = f"{self._attachment_note()}{self.prompt}\n\nCritique the scene against the user prompt and reference attachments. Render views, inspect materials and geometry, and make any required fixes."
        review_files = ([design] if design else []) + (self.files or [])
        self._converse(
            reviewer,
            review_prompt,
            phase="Review",
            files=review_files if review_files else None,
        )

    # ─────────────────────────────────────────────────────────────────────
    # The primitive every phase is built from
    # ─────────────────────────────────────────────────────────────────────

    def _converse(self, agent: Agent, prompt: str, *, phase: str,
                  files: list[Path] | None = None) -> StreamingResponse:
        """
        Ask one agent one thing, then run tools until it stops asking.
        """
        self.active = agent
        response = agent.ask(prompt, files=files, stream=True)
        self._consume(response)
        return self._drain_tools(agent, response, phase)

    def _consume(self, response: StreamingResponse):
        """Pull a stream to completion, forwarding each chunk to the reporter."""
        from shape_tools.runner import is_cancelled
        for chunk in response:
            if self._cancelled or is_cancelled():
                raise AgentCancelled("Build was stopped by user")
            if chunk.thought_topic:
                self.reporter.thought(chunk.thought_topic)
            if chunk.text:
                self.reporter.text(chunk.text)
            if chunk.finish_reason and not response.has_tool_calls:
                self.reporter.text_done()
            if chunk.error:
                self.reporter.stream_error(str(chunk.error))

    def _drain_tools(self, agent: Agent, response: StreamingResponse,
                     phase: str) -> StreamingResponse:
        """
        Run tools and feed the results back until the model asks for no more.
        """
        from shape_tools.runner import is_cancelled
        iteration = 0

        while response.has_tool_calls:
            if self._cancelled or is_cancelled():
                raise AgentCancelled("Build was stopped by user")

            if self.config.max_tool_iterations and self.config.max_tool_iterations > 0:
                if iteration >= self.config.max_tool_iterations:
                    self.warn(f"{phase}: stopped after {iteration} tool iterations "
                              f"(limit {self.config.max_tool_iterations}). "
                              f"Keeping whatever was produced.")
                    break

            if over_budget := self._over_budget():
                self.warn(f"{phase}: {over_budget}. Keeping whatever was produced.")
                break

            iteration += 1
            results = self._run_tools(agent.tools, response.tool_calls)

            # Check for live human-in-the-loop steering directives
            guidance_items = []
            while not self.guidance_queue.empty():
                try:
                    guidance_items.append(self.guidance_queue.get_nowait())
                except Exception:
                    break

            if guidance_items:
                for g_text, g_files in guidance_items:
                    self.reporter.user_guidance(g_text)
                    results.append(ToolResponse(
                        output={
                            "LIVE_USER_DIRECTIVE": (
                                f"The user watching your build has sent this instruction: '{g_text}'. "
                                f"You must immediately prioritize and incorporate this instruction into your next actions."
                            )
                        },
                        files=g_files
                    ))

            response = agent.tools.respond(results, context=response)
            self._consume(response)

        return response

    def _run_tools(self, tool_kit, calls) -> list:
        """
        Execute one round of tool calls in order, timing each.

        Identical calls within a round run once and share the result.
        """
        from shape_tools.runner import is_cancelled
        call_ids = [self._next_call_id() for _ in calls]
        for call, call_id in zip(calls, call_ids):
            self.reporter.tool_started(call_id, call.name, call.args)

        seen: dict[tuple, object] = {}
        results = []

        for call, call_id in zip(calls, call_ids):
            if self._cancelled or is_cancelled():
                self.reporter.flush(force=True)
                raise AgentCancelled("Build was stopped by user")

            key = (call.name, json.dumps(call.args, sort_keys=True, default=str))
            if key in seen:
                results.append(seen[key])
                self.reporter.tool_finished(call_id, call.name, elapsed=0.0, skipped=True)
                continue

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
                                        error=tool_error(result))

        return results

    # ─────────────────────────────────────────────────────────────────────
    # Cancellation
    # ─────────────────────────────────────────────────────────────────────

    def cancel(self):
        """Request cancellation. Safe to call from another thread."""
        self._cancelled = True

        # Immediately kill any running Blender/bpy subprocesses and set global cancel flag
        try:
            from shape_tools.runner import kill_active_processes, set_cancelled
            set_cancelled()
            kill_active_processes()
        except Exception:
            pass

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
        return self._cancelled

    # ─────────────────────────────────────────────────────────────────────
    # Artifacts on disk
    # ─────────────────────────────────────────────────────────────────────

    def scene_path(self) -> Path | None:
        """The exported scene, or None. Any .blend (or .glb) counts."""
        expected = self.project_dir / self.config.scene_file
        if expected.exists():
            return expected
        blends = sorted(self.project_dir.glob("*.blend"))
        if blends:
            return blends[0]
        glbs = sorted(self.project_dir.glob("*.glb"))
        return glbs[0] if glbs else None

    def scene_scripts(self) -> list[str]:
        """Python scripts the model wrote in this project, newest first."""
        scripts = sorted(
            self.project_dir.glob("*.py"),
            key=lambda p: p.stat().st_mtime, reverse=True,
        )
        return [p.name for p in scripts]

    def _artifact(self, name: str) -> Path | None:
        """A file a phase was expected to write, or None if it is absent or empty."""
        path = self.project_dir / name
        return path if path.exists() and path.stat().st_size > 0 else None

    # ─────────────────────────────────────────────────────────────────────
    # Internals
    # ─────────────────────────────────────────────────────────────────────

    def _prepare(self):
        """Once-per-build global setup, before any clone exists."""
        self.agent.prompts_dir = self.root_dir / self.config.prompts_dir
        set_shell_sandbox(self.project_dir)

    def _spawn(self, prompt_file: str, *tool_collections, extra=()) -> Agent:
        """Create a phase specialist."""
        clone = self.agent(prompt_file)
        clone.tools.include(*tool_collections)
        for tool in extra:
            clone.tools.add(tool)
        self._agents.append(clone)
        return clone

    def _attachment_note(self) -> str:
        """Tell the design phase its attachments are a spec, not a mood board."""
        if not self.files:
            return ""
        return (f"{len(self.files)} reference attachment(s) come with this message. They "
                f"are the target, not loose inspiration — extract the palette, "
                f"silhouette, materials and density from each one.\n\n")

    def _enter_phase(self, phase: str, note: str = ""):
        self.phases_run.append(phase)
        self.reporter.phase_started(phase, note)

    def _next_call_id(self) -> str:
        self._call_seq += 1
        return f"c{self._call_seq}"

    def _over_budget(self) -> str | None:
        if self._started_at is None:
            return None
        if not self.config.max_build_seconds or self.config.max_build_seconds <= 0:
            return None
        elapsed = time.time() - self._started_at
        if elapsed <= self.config.max_build_seconds:
            return None
        return (f"exceeded the {self.config.max_build_seconds}s wall-clock budget "
                f"({elapsed:.0f}s elapsed)")

    def warn(self, message: str):
        self.warnings.append(message)
        self.reporter.warning(message)

    def _result(self) -> BuildResult:
        return BuildResult(
            slug=self.project_slug,
            project_dir=self.project_dir,
            scene_path=self.scene_path(),
            warnings=list(self.warnings),
            phases_run=list(self.phases_run),
        )


def tool_error(result) -> str | None:
    """Pull a failure message out of a tool result, if it failed."""
    output = getattr(result, "output", result)

    if isinstance(output, dict):
        error = output.get("error")
        return str(error)[:300] if error else None

    if isinstance(output, str) and output.strip()[:6].lower().startswith("error"):
        return " ".join(output.split())[:300]

    return None


if __name__ == "__main__":
    env = Environment(
        "Can you please create a european town with long grass everywhere, "
        "very cartoony anime aesthetics, highly detailed"
    )
    print(f"[Env] {env.project_dir}")
    result = env.build()

    print(f"\nScene:  {result.scene_path or 'not produced'}")
    print(f"Phases: {' -> '.join(result.phases_run)}")
    if design := env._artifact(env.config.design_file):
        print(f"Design: {design.name} ({design.stat().st_size / 1024:.1f} KB)")
    for warning in result.warnings:
        print(f"Warn:   {warning}")

    env.agent.show_usage()
