"""Main Chat Agent for o5 Shape: primary conversational interface and workflow orchestrator."""

from __future__ import annotations

from model_config import DEFAULT_CLIENT_TYPE, DEFAULT_MODEL, client_type_for_model, resolve_runtime_ai_choice

import fnmatch
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from ai import Agent, StreamingResponse, AgentCancelled, ToolCollection, ToolResponse
from tools import tool_scope, api_tools, chart_tools, media_tools, visuals_tools, table_tools
from tools.fs_policy import FsPolicy, write_text as fs_write_text, edit_text as fs_edit_text, read_text as fs_read_text
from tools.calc import calculate
from tools.script_runner import run_script as fs_run_script
from .base import WorkflowContext
from .registry import WorkflowRegistry, default_registry

_PACKAGE_DIR = Path(__file__).resolve().parent.parent

MEMORY_MESSAGES = 40          # recent conversation messages replayed to the model each turn
MEMORY_MESSAGE_CHARS = 6000   # per replayed message
MEMORY_TOTAL_CHARS = 80_000   # cap replayed seed history so Turn 1 leaves room for tools & tool outputs
MAX_TOOL_ROUNDS = 90          # tool-call rounds per user turn before the turn is wrapped up
SOFT_TOOL_ROUNDS = 35         # at this point the model is reminded to converge or report what is left


_FALLBACK_PROMPT = (
    "You are o5 Shape's lead studio engineer. Answer directly when you can, use the lightest suitable workflow tool "
    "otherwise, and report what the tool output says.\n\n"
    "Available workflows:\n{workflows}\n"
)


def _load_prompt_template() -> str:
    """The main agent prompt lives in prompts/main_agent.md (single source of truth)."""
    try:
        return (_PACKAGE_DIR / "prompts" / "main_agent.md").read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_PROMPT


class MainAgent:
    """The central conversational agent that serves as the front door for o5 Shape."""

    def __init__(
        self,
        project: Any,
        experiment: Any | None = None,
        reporter: Any | None = None,
        cancel_token: Any | None = None,
        guidance_drainer: Callable | None = None,
        ask_user: Callable | None = None,
        registry: WorkflowRegistry | None = None,
        compute_policy: str | None = None,
        compute_config_dir: Path | None = None,
        model: str | None = None,
        client_type: str | None = None,
        guidance_peek: Callable | None = None,
        on_experiment_bound: Callable | None = None,
        ctx_extra: dict[str, Any] | None = None,
    ):
        self.project = project
        self._experiment = experiment
        self._conv_dir = Path(experiment.dir if experiment else project.dir)     # a turn's messages stay in one conversation file
        self.reporter = reporter
        self.cancel_token = cancel_token
        self.guidance_drainer = guidance_drainer
        self.guidance_peek = guidance_peek
        self._on_experiment_bound = on_experiment_bound
        self.ask_user = ask_user
        self.registry = registry or default_registry()
        ai_choice = resolve_runtime_ai_choice(
            model_override=model,
            client_type_override=client_type,
            base_dir=compute_config_dir,
        )
        self.model = ai_choice["model"]
        self.client_type = ai_choice["client_type"]

        self.ctx = WorkflowContext(
            project=self.project,
            experiment=self.experiment,
            reporter=self.reporter,
            cancel_token=self.cancel_token,
            ask_user=self.ask_user,
            guidance_drainer=self.guidance_drainer,
            guidance_peek=self.guidance_peek,
            compute_policy=compute_policy,
            compute_config_dir=compute_config_dir,
            model=self.model,
            client_type=self.client_type,
            codex_reasoning_effort=ai_choice["codex_reasoning_effort"],
            ai_config_dir=compute_config_dir,
            extra=dict(ctx_extra or {}),
        )

        self.agent = Agent(
            model=self.model,
            client_type=self.client_type,
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=ai_choice["primary_account"],
            codex_reasoning_effort=ai_choice["codex_reasoning_effort"],
            fallback_to_web=ai_choice["fallback_to_web"],
        )
        if reporter and hasattr(reporter, "warning"):
            self.agent.on_warning = reporter.warning
        self.agent.system_prompt = self._build_system_prompt()

        self._init_tools()

    @property
    def experiment(self):
        """The experiment the file tools act in. A workflow that starts one during the turn (from a project-level chat)
        makes it the active experiment, so the agent can look at what it made."""
        ctx = getattr(self, "ctx", None)
        return (ctx.experiment if ctx is not None and ctx.experiment is not None else None) or self._experiment

    @experiment.setter
    def experiment(self, value) -> None:
        self._experiment = value
        ctx = getattr(self, "ctx", None)
        if ctx is not None:
            ctx.experiment = value

    def _build_system_prompt(self) -> str:
        """System prompt = prompts/main_agent.md with the live workflow registry filled in."""
        lines = []
        for wf in self.registry.all():
            lines.append(f"- `{wf.tool_name}` [{wf.kind}]: {wf.description}")
        routing = [f"- {wf.routing} → `{wf.tool_name}`" for wf in self.registry.all() if wf.routing]
        return _load_prompt_template().replace("{workflows}", "\n".join(lines)).replace("{routing}", "\n".join(routing))

    # ─────────────────────────────────────────────────────────────────────────
    # Context Assembly
    # ─────────────────────────────────────────────────────────────────────────

    def _assemble_context_prompt(self, user_prompt: str) -> str:
        """Inject active project and experiment context alongside the user's turn."""
        p = self.project
        exp = self.experiment
        project_slug = getattr(p, "slug", p.dir.name)

        from kernel.world_forms import FORM_LABEL, available
        forms = available(p.dir)
        has_world = bool(forms)

        lines = [
            "=== ACTIVE CONTEXT ===",
            f"- Project Name: {p.name}",
            f"- Project Slug: {project_slug}",
            f"- Project Directory: {p.dir}",
            f"- World Exists: {'Yes' if has_world else 'No'}" + (f" (forms: {', '.join(FORM_LABEL[f] + ' [' + n + ']' for f, n in forms.items())})" if forms else ""),
        ]

        if exp:
            artifacts = [f.name for f in exp.artifacts_dir.glob("*") if f.is_file()]
            lines.extend([
                f"- Active Experiment ID: {exp.id}",
                f"- Experiment Title: {exp.title or 'Untitled'}",
                f"- Contract (experiment.md): {'Created' if exp.design_path.is_file() else 'None'}",
                f"- Review Verdict: {'APPROVED (PASS)' if getattr(exp, 'review_approved', False) else 'NEEDS_ATTENTION / PENDING'}",
                f"- Deliverables in artifacts/: {artifacts if artifacts else 'None'}",
            ])
        else:
            lines.append("- Active Experiment: None (Project-level conversation)")

        lines.append("======================\n")
        lines.append(f"User Request:\n{user_prompt}")
        return "\n".join(lines)

    # ─────────────────────────────────────────────────────────────────────────
    # Conversation Persistence
    # ─────────────────────────────────────────────────────────────────────────

    def _conversation_file(self) -> Path:
        """Determine whether conversation is scoped to the active experiment or project root."""
        conv = getattr(self, "_conv_dir", None)
        if conv is not None:
            return conv / "conversation.json"
        if self.experiment:
            return self.experiment.dir / "conversation.json"
        return self.project.dir / "conversation.json"

    def _read_conversation_payload(self) -> dict[str, Any]:
        """The whole conversation file as a dict (messages plus any memory or truncation marker)."""
        cfile = self._conversation_file()
        try:
            data = json.loads(cfile.read_text(encoding="utf-8")) if cfile.is_file() else {}
        except Exception:
            data = {}
        if isinstance(data, list):
            return {"messages": data}
        return data if isinstance(data, dict) else {}

    def load_conversation(self) -> list[dict[str, Any]]:
        """Load conversation history from disk."""
        cfile = self._conversation_file()
        if not cfile.is_file():
            return []
        try:
            data = json.loads(cfile.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data.get("messages", [])
            elif isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def record_turn(
        self,
        role: str,
        content: str,
        attachments: list[str] | None = None,
        tools: list[str] | None = None,
        steering: list[str] | None = None,
    ) -> None:
        """Append a message turn to disk conversation.json."""
        cfile = self._conversation_file()
        cfile.parent.mkdir(parents=True, exist_ok=True)
        previous = self._read_conversation_payload()
        messages = list(previous.get("messages", []))

        msg = {
            "id": f"msg_{uuid4().hex[:10]}",
            "role": role,
            "content": content,
            "created": time.time(),
        }
        if attachments:
            msg["attachments"] = attachments
        if tools:
            msg["tools"] = tools
        if steering:
            msg["steering"] = list(steering)

        messages.append(msg)
        # Keep the file the UI loads small, but never lose the older turns: they move to an archive next to it
        truncated = bool(previous.get("history_truncated"))
        if len(messages) > 100:
            dropped, messages = messages[:-100], messages[-100:]
            try:
                with (cfile.parent / "conversation_archive.jsonl").open("a", encoding="utf-8") as archive:
                    for old in dropped:
                        archive.write(json.dumps(old, ensure_ascii=False) + "\n")
                truncated = True
            except OSError as exc:
                print(f"Warning: could not archive older messages: {exc}")

        project_slug = getattr(self.project, "slug", self.project.dir.name)
        payload = {
            "project_slug": project_slug,
            "experiment_id": getattr(self.experiment, "id", None),
            "messages": messages,
            "updated": time.time(),
        }
        if previous.get("memory"):
            payload["memory"] = previous["memory"]
        if truncated:
            payload["history_truncated"] = True
        try:
            tmp = cfile.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp, cfile)
        except Exception as exc:
            print(f"Warning: could not save conversation: {exc}")

    def _kept_files(self) -> list[str]:
        """Deliverables already in the active experiment, so a stop can say what was kept."""
        try:
            exp = self.ctx.experiment
            return sorted(p.name for p in exp.artifacts_dir.iterdir() if p.is_file())[:40] if exp is not None else []
        except Exception:
            return []

    def _seed_history(self, before_current_turn: bool = True) -> list[dict[str, Any]]:
        """Rebuild the model's memory from conversation.json (text turns only).

        Tool calls and tool outputs are not replayed (they are large and may hold files);
        each assistant turn carries a one-line note of which tools ran instead. Roles are
        merged so the history strictly alternates user/model and starts with the user.
        """
        messages = self.load_conversation()
        if before_current_turn and messages and messages[-1].get("role") == "user":
            messages = messages[:-1]          # the turn being answered is added by chat()
        messages = messages[-MEMORY_MESSAGES:]
        merged: list[dict[str, Any]] = []
        for m in messages:
            role = "user" if m.get("role") == "user" else "model"
            text = str(m.get("content") or "").strip()
            if role == "model" and m.get("steering"):
                text = (text + "\n" if text else "") + "[mid-turn user instructions followed: " + "; ".join(m["steering"]) + "]"
            if role == "model" and m.get("tools"):
                text = (text + "\n" if text else "") + "[tools used: " + ", ".join(m["tools"]) + "]"
            if not text:
                continue
            if len(text) > MEMORY_MESSAGE_CHARS:
                text = text[:MEMORY_MESSAGE_CHARS] + " …[clipped]"
            if merged and merged[-1]["role"] == role:
                merged[-1]["parts"][0]["text"] += "\n\n" + text
            else:
                merged.append({"role": role, "parts": [{"text": text}]})
        while merged and merged[0]["role"] != "user":
            merged.pop(0)
        if merged and merged[-1]["role"] != "model":
            merged.pop()                       # chat() appends the next user message
        # Drop oldest pairs when total seeded chars exceed MEMORY_TOTAL_CHARS
        total_chars = sum(len(m["parts"][0].get("text", "")) for m in merged)
        while len(merged) >= 2 and total_chars > MEMORY_TOTAL_CHARS:
            for idx in range(2):
                total_chars -= len(merged[0]["parts"][0].get("text", ""))
                merged.pop(0)
        return merged

    # ─────────────────────────────────────────────────────────────────────────
    # Tools Initialization
    # ─────────────────────────────────────────────────────────────────────────

    def _init_tools(self) -> None:
        tools = ToolCollection()
        main_self = self

        def _sync_bound_conversation() -> None:
            exp = main_self.experiment
            if exp is not None and getattr(main_self, "_conv_dir", None) == Path(main_self.project.dir):
                cb = getattr(main_self, "_on_experiment_bound", None)
                if callable(cb):
                    cb(exp)
                    if Path(exp.dir).is_dir():
                        main_self._conv_dir = Path(exp.dir)

        def _ensure_experiment() -> FsPolicy:
            exp = main_self.experiment
            if exp is None:
                exp = main_self.project.experiment(prompt=getattr(main_self, "_current_prompt", ""))
                main_self.ctx.experiment = exp
                if main_self.reporter and hasattr(main_self.reporter, "bind_experiment"):
                    main_self.reporter.bind_experiment(exp)
                tool_scope.set_context(project=main_self.project, experiment=exp, compute_ctx=main_self.ctx)
                _sync_bound_conversation()
            return FsPolicy.for_experiment(exp, main_self.project)

        def _read_policy() -> FsPolicy:
            exp = main_self.experiment
            if exp:
                return FsPolicy.for_experiment(exp, main_self.project)
            return FsPolicy(
                experiment_dir=Path(main_self.project.dir).resolve(),
                temp_dir=Path(main_self.project.app_data.resolve("temp")).resolve(),
                project_dir=Path(main_self.project.dir).resolve(),
            )

        # Basic Tool 1: write_file
        @tools
        def write_file(path: str, content: str) -> str:
            """Create or overwrite a file inside the active experiment (creates one if none is open yet).
            Writes are confined to the experiment folder; use 'temp/...' for disposable scratch files.
            Project-level files (world, assets, project.json) cannot be written from an experiment.
            Args:
                path: Path relative to the experiment folder.
                content: Complete text or code content to write.
            """
            return fs_write_text(_ensure_experiment(), path, content)

        # Basic Tool 2: read_file
        @tools
        def read_file(path: str, offset: int = 0, limit: int = 2000) -> str:
            """Read a text file with line numbers. Works on project/experiment files AND app reference code (workflows/, kits/, libs/, kernel/, docs/, tools/CATALOG.md).
            Args:
                path: Path to the file (experiment first, then project, app reference path, or absolute).
                offset: Starting line number (0-indexed).
                limit: Maximum lines to return.
            """
            return fs_read_text(_read_policy(), path, offset, limit)

        # Basic Tool 3: view_image
        @tools
        def view_image(path: str) -> ToolResponse:
            """Attach an image or plot from the project for multimodal visual inspection.
            Args:
                path: Relative or absolute path to the image file (png, jpg, jpeg, webp).
            """
            target = _read_policy().resolve_read(path)
            if not target.is_file():
                return ToolResponse(output={"error": f"Image file not found: {path}"}, files=[])
            if target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                return ToolResponse(output={"error": f"{target.name} is not a png, jpg or webp image. To look at a video, view one of its still frames."}, files=[])
            if target.stat().st_size > 15_000_000:
                return ToolResponse(output={"error": f"{target.name} is too large to attach ({target.stat().st_size // 1_000_000} MB); view a smaller render."}, files=[])
            mime_type, _ = mimetypes.guess_type(target.name)
            return ToolResponse(
                output={
                    "success": True,
                    "path": str(target),
                    "bytes": target.stat().st_size,
                    "mime_type": mime_type or "image/png",
                },
                files=[str(target)],
            )

        # Basic Tool 4: edit_file
        @tools
        def edit_file(path: str, target: str, replacement: str) -> str:
            """Make a targeted, exact string replacement in a file inside the active experiment.
            Args:
                path: Path relative to the experiment folder.
                target: The exact string sequence to replace.
                replacement: The new string sequence.
            """
            return fs_edit_text(_ensure_experiment(), path, target, replacement)

        # Basic Tool 5: search_files
        @tools
        def search_files(query: str, extension: str | None = None, scope: str = "project") -> str:
            """Search filenames, globs ('*.py', '*maze*'), or text patterns in the active project or open reference code.
            Args:
                query: Substring or glob pattern (use '*' or '' with scope to list files).
                extension: Optional file extension filter (e.g. '.py', '.md').
                scope: 'project' (default), 'reference' (workflows/, kits/, libs/, kernel/, docs/, CATALOG.md), or a subfolder like 'kits/robot', 'libs/evolab', 'kernel'.
            """
            return _search_scope_files(main_self.project.dir, query, extension=extension, scope=scope)

        # Basic Tool 6: calc (pure arithmetic, no I/O)
        @tools
        def calc(expression: str) -> str:
            """Evaluate a pure arithmetic expression (numbers, + - * / ** %, math functions, pi, e).
            For anything else, write a script with write_file and run it with run_script.
            Args:
                expression: e.g. "sqrt(2) * 3.5 ** 2 / 7".
            """
            return calculate(expression)

        # Basic Tool 7: run_script (a .py file inside the experiment; every run is recorded)
        @tools
        def run_script(path: str, args: list[str] | None = None, timeout_s: int = 300) -> str:
            """Run a Python script inside the active experiment (or temp/). Runs are recorded in script_runs.jsonl.
            Runtime environment is pre-configured: cwd is the experiment folder (write outputs to 'artifacts/...'),
            evolab / agentforge / cityflow / o5_studio / kernel / workflows / kits import directly with zero sys.path setup,
            and UTF-8 I/O, headless Matplotlib (Agg), and ffmpeg are pre-wired.
            Args:
                path: Script path relative to the experiment folder (e.g. 'scripts/analyse.py' or 'temp/probe.py').
                args: Optional command-line arguments.
                timeout_s: Timeout in seconds (default 300, max 1800; use 450-900 for heavier training/evolution sweeps).
            """
            return fs_run_script(_ensure_experiment(), path, args, timeout_s)

        # Basic Tool 7b: ask_user (the only way to ask the person a question; shows tappable options in the UI)
        @tools
        def ask_user(question: str, options: list[str], default: str = "") -> str:
            """Ask the user one short question with 2-4 concrete options and wait for the answer.

            Use this instead of asking in plain chat whenever you need a decision that changes what you build or run
            (which approach, which scope, whether to accept a limitation). The user can also type their own answer.

            Args:
                question: One short, specific question.
                options: 2-4 short option labels, best option first.
                default: Option used if the user does not answer in time (defaults to the first option).
            """
            ask = main_self.ask_user
            opts = [str(o).strip() for o in (options or []) if str(o).strip()][:4]
            if ask is None or len(opts) < 2:
                return ("No interactive channel is available (or fewer than 2 options were given). Pick the most reasonable option yourself, "
                        "say which one you chose in your reply, and continue.")
            answer = ask(question, options=opts, default=default or opts[0])
            return f"The user answered: {answer}"

        # Basic Tool 8: promote_world (the only way an experiment changes the project world; user must confirm)
        @tools
        def promote_world() -> str:
            """Make this experiment's pinned world the project's world, for all future experiments.
            Asks the user to confirm first; old experiments keep their own pinned copies and the previous
            project world is kept in history. Use only when the user wants the experiment's world to become the project's world.
            """
            exp = main_self.experiment
            if exp is None:
                return "Error: no active experiment."
            ask = main_self.ask_user
            if ask is None:
                return "Error: promotion needs the user's confirmation and no interactive channel is available. Nothing was changed."
            yes, no = "Yes, make it the project world", "No, keep the project world"
            answer = ask("Replace the project's world with this experiment's world? Existing experiments are unaffected and the old world is kept in history.",
                         options=[yes, no], default=no)
            if str(answer).strip() != yes:
                return "Not promoted: the user did not confirm."
            try:
                result = exp.promote_world(confirmed=True)
            except Exception as exc:
                return f"Error: {exc}"
            return f"Promoted. Changed: {result['changed']}, added: {result['added']}. Previous world kept at {result['previous_world']}."

        # Basic Tool 9a: export_world (a shareable .glb of the project's world)
        @tools
        def export_world() -> str:
            """Make a shareable 3D model (.glb, opens in any viewer) of the project's world, from its Blender scene
            or, when the world is only a physics model, from the physics geometry at its start pose. Returns the file.
            """
            from kernel.world_forms import WorldFormUnavailable, provide
            try:
                p = provide(main_self.project.dir, "gltf", reporter=main_self.reporter)
            except WorldFormUnavailable as exc:
                return f"Error: {exc}"
            return f"Exported the world as {p.name} ({p.stat().st_size // 1024} KB) in the project folder."

        # Basic Tool 9c: generate_world_from_place (a real place from OpenStreetMap, a template or the demo city)
        @tools
        def generate_world_from_place(place: str, radius_m: int = 800) -> str:
            """Make a real place the project's world: its roads, bridges and buildings from OpenStreetMap as a physics
            model (metres), plus the same place as a 2D map image. Also takes a template (grid, radial, roundabout,
            parking_lot, interchange, campus) or 'demo' for the offline demo city. A name that cannot be found is
            reported, never replaced by another place. Asks the user to confirm first when the project already has a world.
            Args:
                place: A place name ('Savona, Italy'), 'lat, lon', a template name or 'demo'.
                radius_m: Metres of map around the place (200-6000).
            """
            from kernel import city_world
            from kernel.world_import import import_world as _import
            from kernel.world_manifest import detect_forms
            from tools.scratch import scratch
            if detect_forms(main_self.project.dir):
                ask = main_self.ask_user
                if ask is None:
                    return "Error: the project already has a world and replacing it needs the user's confirmation; no interactive channel is available. Nothing was changed."
                yes, no = "Yes, replace it", "No, keep the current world"
                if str(ask(f"Replace the project's current world with {place}? The old files are kept in history.", options=[yes, no], default=no)).strip() != yes:
                    return "Not generated: the user did not confirm."
            with scratch("city_") as tmp:
                try:
                    info = city_world.build(place, radius_m, tmp)
                except city_world.CityWorldError as exc:
                    return f"Error: {exc}"
                except Exception as exc:
                    return f"Error: could not build the world for {place}: {type(exc).__name__}: {exc}"
                for f in info["files"]:
                    _import(main_self.project.dir, tmp / f, history_dir=main_self.project.world_history_dir)
            return (f"Made {info['name']} the project's world: {info['roads']} road segments and {info['buildings']} buildings as a physics model "
                    f"(world.xml) and a 2D map (world.png).")

        # Basic Tool 9b: generate_world_2d (a plane for agents: maze, rooms, terrain, streets or electorate)
        @tools
        def generate_world_2d(kind: str = "maze", seed: int = 0, width_m: int = 40, height_m: int = 40) -> str:
            """Make a 2D world (a plane to run agents on) as the project's world: a maze, a floor plan of rooms,
            terrain (water, sand, grass, forest, rock), a street grid with buildings and parks, or a political electorate landscape. 1 cell = 1 m.
            It has a start and a goal (or voting blocs for electorate). Asks the user to confirm first when the project already has a world; the old
            files are kept in history. Use this when the user wants a 2D map or no 3D scene; for a 3D scene use generate_world.
            Args:
                kind: maze, rooms, terrain, streets or electorate.
                seed: Same seed, same world.
                width_m: Width in metres (8-120).
                height_m: Height in metres (8-120).
            """
            from kernel import world_2d
            from kernel.world_import import import_world as _import
            from kernel.world_manifest import detect_forms, write_manifest
            from tools.scratch import scratch
            try:
                plan = world_2d.generate(kind, seed, width_m, height_m)
            except ValueError as exc:
                return f"Error: {exc}"
            if detect_forms(main_self.project.dir):
                ask = main_self.ask_user
                if ask is None:
                    return "Error: the project already has a world and replacing it needs the user's confirmation; no interactive channel is available. Nothing was changed."
                yes, no = "Yes, replace it", "No, keep the current world"
                if str(ask("Replace the project's current world with a new 2D world? The old files are kept in history.", options=[yes, no], default=no)).strip() != yes:
                    return "Not generated: the user did not confirm."
            with scratch("w2d_") as tmp:
                world_2d.write(plan, tmp)
                for f in ("world.svg", "world.png"):
                    _import(main_self.project.dir, tmp / f, history_dir=main_self.project.world_history_dir)
            from kernel.world_2d import manifest
            m = manifest(plan)
            m.forms = detect_forms(main_self.project.dir)
            write_manifest(m, main_self.project.dir)
            return (f"Made a {plan.width} x {plan.height} m {plan.kind} (seed {plan.seed}) as the project's 2D world: world.png and world.svg. "
                    f"Start {plan.start}, goal {plan.goal}.")

        # Basic Tool 9: import_world (bring the user's own world in, in any form)
        @tools
        def import_world(path: str) -> str:
            """Use a world the user already has as the project's world: a MuJoCo .xml, a Blender .blend, a binary .glb,
            or a 2D map/plane as .png/.svg (.jpg is converted). Asks the user to confirm first when the project already
            has a world of that kind; the old file is kept in history. Experiments already started keep their own pinned
            copy; new experiments use the imported world. A physics model is made from a Blender scene when needed.
            Args:
                path: The attached file (bare name, relative or absolute path).
            """
            from kernel.world_import import WorldImportError, form_of, import_world as _import
            from kernel.world_manifest import FORM_FILES, detect_forms
            try:
                from tools.fs_policy import PolicyError, is_secret
                try:
                    src = _read_policy().resolve_read(path)
                except PolicyError:
                    # A file the user attached may sit outside the project; importing copies it in. Secrets stay refused.
                    src = Path(path).expanduser().resolve()
                    if is_secret(src):
                        return f"Error: {path} is not an importable file."
                if not src.is_file():
                    return f"Error: file not found: {path}. Ask the user to attach it."
                form = form_of(src)
                replaces = FORM_FILES[form] in detect_forms(main_self.project.dir).values()
                if replaces:
                    ask = main_self.ask_user
                    if ask is None:
                        return "Error: the project already has this kind of world and replacing it needs the user's confirmation; no interactive channel is available. Nothing was changed."
                    yes, no = "Yes, replace it", "No, keep the current world"
                    if str(ask(f"Replace the project's current {FORM_FILES[form]} with {src.name}? The old file is kept in history.", options=[yes, no], default=no)).strip() != yes:
                        return "Not imported: the user did not confirm."
                res = _import(main_self.project.dir, src, history_dir=main_self.project.world_history_dir)
            except WorldImportError as exc:
                return f"Error: {exc}"
            except Exception as exc:
                return f"Error: could not import {path}: {type(exc).__name__}: {exc}"
            note = f" Retired (rebuilt on demand): {', '.join(res['retired'])}." if res["retired"] else ""
            return f"Imported {src.name} as the project's {res['form']} world ({res['file']}, {res['dimension']}). World now exists as: {', '.join(res['forms'].values())}.{note}"

        # Bind tool scope and direct studio capabilities
        tool_scope.set_context(project=main_self.project, experiment=main_self.experiment, compute_ctx=main_self.ctx)

        # Dynamically register all active workflows from WorkflowRegistry
        for wf in main_self.registry.all():
            try:
                if getattr(wf, "kit", ""):
                    from ._kit_agent import kit_agent_tool
                    tool_fn = kit_agent_tool(wf, main_self.ctx)
                else:
                    from ._args import forgiving
                    tool_fn = forgiving(wf.as_tool(main_self.ctx))
                tools(tool_fn)
            except Exception as exc:
                print(f"Warning: could not bind workflow '{wf.id}' as tool: {exc}")
                if main_self.reporter and hasattr(main_self.reporter, "warning"):
                    main_self.reporter.warning(f"The '{wf.title}' workflow is unavailable this session ({type(exc).__name__}).")

        # Include basic tools, introspection, workflow tools, and publication artifact tools onto the Agent
        self.agent.tools.include(tools, api_tools, chart_tools, media_tools, visuals_tools, table_tools)

    # ─────────────────────────────────────────────────────────────────────────
    # Execution & Streaming Turn
    # ─────────────────────────────────────────────────────────────────────────

    def chat(self, user_prompt: str, files: list[str] | None = None) -> str:
        """Execute a conversational turn with the Main Agent."""
        self._current_prompt = user_prompt
        reporter = self.reporter
        self.record_turn("user", user_prompt, attachments=files)
        if reporter and hasattr(reporter, "user_turn"):
            reporter.user_turn(user_prompt, files=files)
        elif reporter and hasattr(reporter, "_add"):
            reporter._add({
                "type": "user_turn",
                "text": user_prompt,
                "files": files or [],
                "time": time.time(),
            })

        contextual_prompt = self._assemble_context_prompt(user_prompt)

        # Format tool arguments and results cleanly
        def _fmt_arg(v: Any, max_len: int = 120) -> str:
            s = " ".join(v.split()) if isinstance(v, str) else repr(v)
            return s[:max_len] + "..." if len(s) > max_len else s

        def _fmt_res(res: Any, max_len: int = 120) -> str:
            out = getattr(res, "output", res)
            if isinstance(out, (dict, list)):
                try:
                    s = json.dumps(out, ensure_ascii=False)
                except Exception:
                    s = repr(out)
            else:
                s = str(out)
            clean = s.strip().replace("\n", " ")
            return clean[:max_len] + "..." if len(clean) > max_len else clean

        def _render_stream(response: StreamingResponse) -> None:
            for chunk in response:
                if self.ctx.is_cancelled():
                    raise AgentCancelled("Execution cancelled by user.")
                if chunk.thought_topic:
                    print(f"\033[90m[Thinking] {chunk.thought_topic}\033[0m")
                    if reporter and hasattr(reporter, "thought"):
                        reporter.thought(chunk.thought_topic)
                if chunk.text:
                    print(chunk.text, end="", flush=True)
                    if reporter and hasattr(reporter, "text"):
                        reporter.text(chunk.text)
                if chunk.finish_reason and not response.has_tool_calls:
                    print()
                    if reporter and hasattr(reporter, "text_done"):
                        reporter.text_done()
                if chunk.error:
                    print(f"\n\033[91m[Error] {chunk.error}\033[0m", file=sys.stderr)
                    if reporter and hasattr(reporter, "stream_error"):
                        reporter.stream_error(str(chunk.error))
                    raise RuntimeError(f"Stream error: {chunk.error}")

        def _run_tools(calls) -> list[Any]:
            tool_call_ids = {}
            for tc in calls:
                cid = f"c_{uuid4().hex[:8]}"
                tool_call_ids[id(tc)] = cid
                args_str = ", ".join(f"{k}={_fmt_arg(v)}" for k, v in tc.args.items())
                print(f"\033[34m[Tool Call]\033[0m \033[1m{tc.name}\033[0m({args_str})")
                if reporter and hasattr(reporter, "tool_started"):
                    reporter.tool_started(cid, tc.name, tc.args)

            results = []
            for idx, tc in enumerate(calls):
                if self.ctx.is_cancelled():
                    raise AgentCancelled("Execution cancelled by user.")
                cid = tool_call_ids.get(id(tc), f"c_{uuid4().hex[:8]}")
                t0 = time.time()
                error = None
                res = None
                try:
                    with tool_scope.bind_call(cid):
                        res = self.agent.tools.run(tc)
                except AgentCancelled:
                    # The user stopped this tool: nothing already made is lost. Hand the model what was kept, then stop the turn.
                    kept = self._kept_files()
                    res = ToolResponse(output={"stopped": True, "message": "Stopped by the user. Everything made so far was kept.", "kept": kept},
                                       files=[])._with_name(tc.name)
                    error = "stopped"          # the finally block reports it
                    raise
                except Exception as exc:
                    error = str(exc)
                    print(f"  \033[31m[ERROR] {tc.name} ({time.time() - t0:.2f}s) ->\033[0m {exc}")
                    res = ToolResponse(output={"error": f"Tool execution failed: {exc}"}, files=[])._with_name(tc.name)
                finally:
                    elapsed = time.time() - t0
                    results.append(res)
                    print(f"  \033[32m[OK] {tc.name} ({elapsed:.2f}s) ->\033[0m {_fmt_res(res)}")
                    if reporter and hasattr(reporter, "tool_finished"):
                        reporter.tool_finished(cid, tc.name, elapsed=elapsed, result=res, error=error)
                if idx == 0 or self._conv_dir == Path(self.project.dir):
                    exp_now = self.experiment
                    if exp_now is not None and self._conv_dir == Path(self.project.dir):
                        cb = getattr(self, "_on_experiment_bound", None)
                        if callable(cb):
                            cb(exp_now)
                            if Path(exp_now.dir).is_dir():
                                self._conv_dir = Path(exp_now.dir)
                if idx + 1 < len(calls) and self.ctx.has_guidance():
                    for rem_tc in calls[idx + 1:]:
                        rem_cid = tool_call_ids.get(id(rem_tc), f"c_{uuid4().hex[:8]}")
                        skipped_res = ToolResponse(
                            output={"skipped": True, "reason": "Skipped so the user's live steering instruction can take effect immediately."},
                            files=[],
                        )._with_name(rem_tc.name)
                        results.append(skipped_res)
                        if reporter and hasattr(reporter, "tool_finished"):
                            reporter.tool_finished(rem_cid, rem_tc.name, elapsed=0.0, skipped=True)
                    break
            return results

        # Memory: the agent's default session carries the history. Seed it from disk on a fresh
        # agent so a follow-up message knows what was said and done earlier in this experiment.
        if not self.agent.history:
            self.agent.history = self._seed_history()
        tools_used: list[str] = []
        try:
            return self._chat_turn(contextual_prompt, files, _render_stream, _run_tools, tools_used, reporter)
        except Exception as exc:
            self.agent.repair_history()            # a stop or failure mid-round must not leave a tool call unanswered in the kept history
            if not isinstance(exc, AgentCancelled):
                raise
            kept = self._kept_files()
            note = "(The user stopped this turn.)" + (f" Files already made and kept: {', '.join(kept[:15])}." if kept else "")
            self.record_turn("assistant", note, tools=list(dict.fromkeys(tools_used)) or None)
            raise

    def _chat_turn(self, contextual_prompt, files, _render_stream, _run_tools, tools_used, reporter) -> str:
        response = self.agent.chat(contextual_prompt, files=files, stream=True)
        _render_stream(response)
        steering_notes: list[str] = []

        def _collect_guidance(pending: list[dict[str, Any]]) -> tuple[str | None, list[str]]:
            guidance_lines: list[str] = []
            guidance_files: list[str] = []
            for g in pending:
                msg_text = g.get("message", "").strip()
                g_files = [str(fpath) for fpath in (g.get("files") or []) if fpath]
                if msg_text:
                    steering_notes.append(msg_text)
                    guidance_lines.append(f"[USER STEERING DIRECTIVE]: {msg_text}")
                if msg_text or g_files:
                    if reporter and hasattr(reporter, "user_guidance"):
                        reporter.user_guidance(msg_text or "Attachment", files=g_files)
                    elif reporter and hasattr(reporter, "_add"):
                        reporter._add({
                            "type": "user_guidance",
                            "text": msg_text,
                            "files": g_files,
                            "time": time.time(),
                        })
                guidance_files.extend(g_files)
            text_block = "\n\n".join(guidance_lines) if guidance_lines else None
            return text_block, guidance_files

        # Agent loop for tool execution
        rounds = 0
        while True:
            if response.has_tool_calls:
                rounds += 1
                if rounds > MAX_TOOL_ROUNDS:
                    # Never end a long turn silently: ask for a plain-language wrap-up and use that as the reply.
                    if reporter and hasattr(reporter, "warning"):
                        reporter.warning(f"This turn used {MAX_TOOL_ROUNDS} tool rounds, so I'm wrapping up with what is done so far.")
                    wrap_text = (
                        f"[SYSTEM] Tool budget for this turn is used up ({MAX_TOOL_ROUNDS} rounds). Do NOT call more tools. "
                        "Write the final reply now: what is finished (with file names), what is not finished or failed, "
                        "and the single best next step. Be honest about anything that did not work."
                    )
                    skipped = [
                        ToolResponse(output={"error": "Skipped: tool budget for this turn is used up."})._with_name(tc.name)
                        for tc in response.tool_calls  # every pending call still needs a response part
                    ]
                    response = self.agent.tools.respond(skipped, context=response, extra_text=wrap_text)
                    _render_stream(response)
                    break
                tools_used.extend(tc.name for tc in response.tool_calls)
                results = _run_tools(response.tool_calls)
                pending = self.ctx.drain_guidance()

                extra_blocks: list[str] = []
                if rounds == SOFT_TOOL_ROUNDS:
                    extra_blocks.append(
                        f"[SYSTEM] You have used {rounds} tool rounds this turn. Converge: stop exploring, finish the "
                        "deliverable with what you have, and if something cannot be done with the available tools say so "
                        "plainly instead of working around it. Do not create scratch files in the project folder."
                    )
                extra_files: list[str] = []
                if pending:
                    g_text, extra_files = _collect_guidance(pending)
                    if g_text:
                        extra_blocks.append(g_text)

                response = self.agent.tools.respond(
                    results,
                    context=response,
                    extra_text="\n\n".join(extra_blocks) if extra_blocks else None,
                    extra_files=extra_files or None,
                )
                _render_stream(response)
            elif pending := self.ctx.drain_guidance():
                g_text, extra_files = _collect_guidance(pending)
                if not g_text and not extra_files:
                    break
                response = self.agent.tools.respond(
                    [],
                    context=response,
                    extra_text=g_text,
                    extra_files=extra_files or None,
                )
                _render_stream(response)
            else:
                break

        full_reply = response.text or ""
        if not full_reply.strip() and rounds > MAX_TOOL_ROUNDS:
            full_reply = (f"I used the full tool budget for this turn ({MAX_TOOL_ROUNDS} rounds) without a final write-up. "
                          "Everything created so far is saved in the experiment's artifacts; tell me to continue and I will pick up from there.")
        if not full_reply.strip():
            full_reply = ("I finished the step but did not write a reply. Ask me for the result and I will summarize it."
                          if tools_used else "I did not get a reply from the model. Please send your message again.")
        seen: list[str] = []
        for name in tools_used:
            if name not in seen:
                seen.append(name)
        self.record_turn("assistant", full_reply, tools=seen or None, steering=steering_notes or None)

        # Also emit turn_completed or append assistant text to reporter
        if reporter and hasattr(reporter, "flush_text"):
            reporter.flush_text()  # the final message is already saved; this only catches a cut-off one
        elif reporter and hasattr(reporter, "_add"):
            reporter._add({
                "type": "assistant_text",
                "text": full_reply,
                "time": time.time(),
            })

        return full_reply


def _search_scope_files(project_dir: Path, query: str, *, extension: str | None = None, scope: str = "project") -> str:
    """Search filenames or text lines in either the active project or the app's read-only reference directories."""
    from tools.fs_policy import APP_DIR, APP_READ_DIRS, in_app_readable

    q_raw = str(query or "").strip()
    list_all = q_raw in ("", "*")
    is_glob = not list_all and any(ch in q_raw for ch in "*?[")
    q_lower = q_raw.lower()
    scope_clean = str(scope or "project").strip().replace("\\", "/").strip("/")
    is_proj = scope_clean in ("", "project", ".")

    if is_proj:
        roots = [Path(project_dir).resolve()]
        rel_base = roots[0]
        skip_names = {"project.json", "activity.json", "runs.jsonl", "script_runs.jsonl", "conversation.json", "chat.json", "experiment.json"}
        skip_parts = {"__pycache__", "snapshots"}
    else:
        rel_base = APP_DIR.resolve()
        if scope_clean in ("reference", "refs"):
            roots = [d for d in (APP_DIR / name for name in ("workflows", "kits", "libs", "kernel", "docs")) if d.is_dir()]
            cat = APP_DIR / "tools" / "CATALOG.md"
            if cat.is_file():
                roots.append(cat)
        else:
            head = scope_clean.split("/", 1)[0]
            cand = (APP_DIR / scope_clean).resolve()
            if head not in APP_READ_DIRS or not cand.exists():
                return f"Error: invalid reference scope '{scope}'. Choose 'project', 'reference', or a folder under {', '.join(APP_READ_DIRS)}."
            if cand.is_dir() or in_app_readable(cand):
                roots = [cand]
            else:
                return f"Error: scope '{scope}' is not readable."
        skip_names = set()
        skip_parts = {"__pycache__", ".git", "node_modules", ".venv", ".pytest_cache", "outputs", "showcase", "dist", "build"}

    matches: list[str] = []
    limit = 40
    capped = False
    for root in roots:
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for p in files:
            if not p.is_file():
                continue
            rel = p.relative_to(rel_base).as_posix()
            parts = rel.split("/")
            if p.name in skip_names or any((part.startswith(".") and part != ".snapshots") or part in skip_parts for part in parts):
                continue
            if not is_proj and p.suffix.lower() in (".pyc", ".pyo"):
                continue
            if extension and not p.name.endswith(extension):
                continue
            if list_all:
                matches.append(rel)
            elif is_glob:
                if fnmatch.fnmatch(p.name.lower(), q_lower) or fnmatch.fnmatch(rel.lower(), q_lower):
                    matches.append(f"[Filename Match] {rel}")
            elif q_lower in rel.lower():
                matches.append(f"[Filename Match] {rel}")
            elif p.stat().st_size < 1_000_000:
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                    for line_idx, line in enumerate(text.splitlines(), start=1):
                        if q_lower in line.lower():
                            matches.append(f"{rel}:{line_idx}: {line.strip()[:120]}")
                            if len(matches) >= limit:
                                capped = True
                                break
                except Exception:
                    pass
            if len(matches) >= limit:
                capped = True
                break
        if capped:
            break
    if capped:
        matches.append(f"... (capped at {limit} matches; narrow query, extension, or scope)")
    return "\n".join(matches) if matches else f"No matches found for '{query}' in scope '{scope}'."
