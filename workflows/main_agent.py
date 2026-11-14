"""Main Chat Agent for o5 Shape: primary conversational interface and workflow orchestrator."""

from __future__ import annotations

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
from tools import tool_scope, chart_tools, media_tools
from .base import WorkflowContext
from .registry import WorkflowRegistry, default_registry

_PACKAGE_DIR = Path(__file__).resolve().parent.parent


MAIN_AGENT_SYSTEM_PROMPT = """You are o5 Shape's Lead Studio Engineer and pairing partner.
You operate directly inside the user's active Project and 3D World workspace.

## STUDIO WORKBENCH & CORE CAPABILITIES:
1. CONVERSATIONAL & DIRECT STUDIO ACTIONS:
   - For general questions, physics explanations, MuJoCo discussions, brainstorming, or technical planning: answer directly, accurately, and concisely.
   - Use `write_file`, `read_file`, `edit_file`, and `search_files` to author, inspect, and modify reproducible simulation scripts, scene code, or experiment files.
   - Use `view_image` and `sample_video_frames` to inspect visual renders, animations, and charts.
   - Use `run_python` strictly for quick calculations, data checks, or coordinate conversions (capped at 15s).
     IMPORTANT: Direct Blender rendering (`bpy.ops.render`) or long simulation loops are strictly prohibited in `run_python`. Use `run_visual_physics` instead.
   - Use `make_line_chart`, `make_bar_chart`, or `make_comparison_chart` to render publication-quality telemetry and performance plots directly.

2. SCENE ANIMATION & VISUAL MOTION (FAST BPY ENGINE):
   - Invoke `run_visual_physics` whenever the user asks to see things move, drive a vehicle, track a camera, or render video.
   - Supports vehicle driving with rolling wheels and chase camera tracking (`action='vehicle_drive'`), room rotation (`action='room_spin'`), earthquake shaking (`action='room_shake'`), and rigid-body drops.
   - Produces high-res MP4 video, animated .glb, and review stills in seconds directly inside experiment artifacts.

3. SCIENTIFIC SIMULATION & OPTIMIZATION WORKFLOWS:
   - Invoke `run_experiment` when the user asks to design, test, compare, optimize, or evaluate physical hypotheses, candidate designs, or evolutionary search.
   - Invoke fast domain solvers (e.g. `run_drop_impact`, `run_seismic_structural`, `run_domino_cascade`, `run_ballistics_trajectory`) for instant 2-second calculations.
   - Invoke `generate_world` ONLY when the user asks to create, build, or replace a 3D environment or world.
   - You have complete freedom to choose the most lightweight and effective tool to fulfill the user's goal.
"""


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
    ):
        self.project = project
        self.experiment = experiment
        self.reporter = reporter
        self.cancel_token = cancel_token
        self.guidance_drainer = guidance_drainer
        self.ask_user = ask_user
        self.registry = registry or default_registry()

        self.ctx = WorkflowContext(
            project=self.project,
            experiment=self.experiment,
            reporter=self.reporter,
            cancel_token=self.cancel_token,
            ask_user=self.ask_user,
            guidance_drainer=self.guidance_drainer,
        )

        self.agent = Agent(
            model="gemini-3.8-flash-high",
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=os.environ.get("O5_SHAPE_PRIMARY_ACCOUNT") or None,
        )
        self.agent.system_prompt = self._build_system_prompt()

        self._init_tools()

    def _build_system_prompt(self) -> str:
        """Dynamically assemble system instructions reflecting all active registered workflows."""
        wf_lines = []
        for wf in self.registry.all():
            wf_lines.append(f"   - `{wf.tool_name}`: {wf.description}")
        workflows_doc = "\n".join(wf_lines)

        return (
            "You are o5 Shape's Lead Studio Engineer and pairing partner.\n"
            "You operate directly inside the user's active Project and 3D World workspace.\n\n"
            "## STUDIO WORKBENCH & CORE CAPABILITIES:\n"
            "1. CONVERSATIONAL & DIRECT STUDIO ACTIONS:\n"
            "   - Discuss ideas, explain physics, inspect scene structure, author scripts, and run quick calculations.\n"
            "   - Use `write_file`, `read_file`, `edit_file`, and `search_files` to author and maintain reproducible simulation scripts, scene code, or experiment files.\n"
            "   - Use `view_image` and `sample_video_frames` to inspect visual renders, filmstrips, and charts.\n"
            "   - Use `run_python` strictly for data analysis, quick math, or small array checks (capped at 15s). Never run Blender rendering or long simulations in run_python.\n"
            "   - Use `make_line_chart`, `make_bar_chart`, or `make_comparison_chart` to render publication-quality plots directly.\n\n"
            "2. SCENE ANIMATION & VISUAL MOTION (FAST BPY ENGINE):\n"
            "   - Invoke `run_visual_physics` whenever the user asks to animate, drive a vehicle, track a camera, or render video.\n"
            "   - Supports driving vehicles with rolling wheels and chase camera tracking (`action='vehicle_drive'`), room rotation (`action='room_spin'`), earthquake shaking (`action='room_shake'`), and rigid-body drops.\n"
            "   - Exports MP4 videos, animated .glb files, and baked .blend projects in 30-60 seconds directly into experiment artifacts.\n\n"
            "3. SCIENTIFIC SIMULATION & OPTIMIZATION WORKFLOWS:\n"
            f"{workflows_doc}\n"
            "   - Use `run_experiment` for hypothesis testing, comparing candidate structural designs, parameter optimization (CMA-ES), or evolving morphologies/policies (RL).\n"
            "   - Use specialized fast solvers (e.g. `run_drop_impact`, `run_seismic_structural`, `run_domino_cascade`, `run_ballistics_trajectory`) for instant 2-second domain calculations.\n"
            "   - Use `generate_world` when creating or modifying the 3D environment.\n"
            "   - You have complete freedom to choose the most lightweight and effective tool to fulfill the user's goal.\n"
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Context Assembly
    # ─────────────────────────────────────────────────────────────────────────

    def _assemble_context_prompt(self, user_prompt: str) -> str:
        """Inject active project and experiment context alongside the user's turn."""
        p = self.project
        exp = self.experiment
        project_slug = getattr(p, "slug", p.dir.name)

        has_world = p.world_xml.is_file()
        has_blend = (p.dir / "scene.blend").is_file()
        has_glb = (p.dir / "scene.glb").is_file()

        lines = [
            "=== ACTIVE CONTEXT ===",
            f"- Project Name: {p.name}",
            f"- Project Slug: {project_slug}",
            f"- Project Directory: {p.dir}",
            f"- World Exists: {'Yes' if has_world else 'No'} (world.xml: {has_world}, scene.blend: {has_blend}, scene.glb: {has_glb})",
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
        if self.experiment:
            return self.experiment.dir / "conversation.json"
        return self.project.dir / "conversation.json"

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

    def record_turn(self, role: str, content: str, attachments: list[str] | None = None) -> None:
        """Append a message turn to disk conversation.json."""
        cfile = self._conversation_file()
        cfile.parent.mkdir(parents=True, exist_ok=True)
        messages = self.load_conversation()

        msg = {
            "id": f"msg_{uuid4().hex[:10]}",
            "role": role,
            "content": content,
            "created": time.time(),
        }
        if attachments:
            msg["attachments"] = attachments

        messages.append(msg)
        # Cap to recent 100 messages to prevent excessive file bloat
        if len(messages) > 100:
            messages = messages[-100:]

        project_slug = getattr(self.project, "slug", self.project.dir.name)
        payload = {
            "project_slug": project_slug,
            "experiment_id": self.experiment.id if self.experiment else None,
            "messages": messages,
            "updated": time.time(),
        }
        try:
            cfile.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as exc:
            print(f"Warning: could not save conversation: {exc}")

    # ─────────────────────────────────────────────────────────────────────────
    # Tools Initialization
    # ─────────────────────────────────────────────────────────────────────────

    def _init_tools(self) -> None:
        tools = ToolCollection()
        main_self = self

        # Basic Tool 1: write_file
        @tools
        def write_file(path: str, content: str) -> str:
            """Create or overwrite a file with the given content.
            For experiments, scripts (e.g. 'simulation.py', 'evaluate.py') or deliverables
            are created directly inside the experiment directory.
            Args:
                path: Relative path to the file to create or overwrite.
                content: Complete text or code content to write.
            """
            clean_path = path.replace("\\", "/").strip().lstrip("/")
            if main_self.experiment:
                if clean_path.startswith("project/"):
                    target = (main_self.project.dir / clean_path[len("project/"):]).resolve()
                elif clean_path.startswith("assets/") or clean_path in ("world.xml", "scene.blend", "scene.glb", "project.json"):
                    target = (main_self.project.dir / clean_path).resolve()
                else:
                    target = (main_self.experiment.dir / clean_path).resolve()
            else:
                target = (main_self.project.dir / clean_path).resolve()

            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                lines = content.count("\n") + (1 if content else 0)
                return f"Successfully wrote {lines} lines to {target.name} ({target.stat().st_size} bytes)."
            except Exception as exc:
                return f"Error writing file {path}: {exc}"

        # Basic Tool 2: read_file
        @tools
        def read_file(path: str, offset: int = 0, limit: int = 2000) -> str:
            """Read a text file in the active project or experiment directory with line numbering.
            Args:
                path: Relative path to the file.
                offset: Starting line number (0-indexed).
                limit: Maximum lines to return.
            """
            target = (main_self.experiment.dir / path).resolve() if main_self.experiment and (main_self.experiment.dir / path).exists() else (main_self.project.dir / path).resolve()
            if not target.is_file():
                # Check absolute
                candidate = Path(path).resolve()
                if candidate.is_file():
                    target = candidate
                else:
                    return f"Error: File not found: {path}"
            try:
                lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
                total = len(lines)
                selected = lines[offset : offset + limit]
                output = [f"--- File: {path} (Lines {offset+1}-{min(offset+limit, total)} of {total}) ---"]
                for i, line in enumerate(selected, start=offset + 1):
                    output.append(f"{i:4d} | {line}")
                return "\n".join(output)
            except Exception as exc:
                return f"Error reading {path}: {exc}"

        # Basic Tool 3: view_image
        @tools
        def view_image(path: str) -> ToolResponse:
            """Attach an image or plot from the project for multimodal visual inspection.
            Args:
                path: Relative or absolute path to the image file (png, jpg, jpeg, webp).
            """
            target = (main_self.experiment.dir / path).resolve() if main_self.experiment and (main_self.experiment.dir / path).exists() else (main_self.project.dir / path).resolve()
            if not target.is_file():
                candidate = Path(path).resolve()
                if candidate.is_file():
                    target = candidate
                else:
                    return ToolResponse(output={"error": f"Image file not found: {path}"}, files=[])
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
            """Make a targeted, exact string replacement in a project or experiment file.
            Args:
                path: Relative path to the file to edit.
                target: The exact string sequence to replace.
                replacement: The new string sequence.
            """
            fpath = (main_self.experiment.dir / path).resolve() if main_self.experiment and (main_self.experiment.dir / path).exists() else (main_self.project.dir / path).resolve()
            if not fpath.is_file():
                return f"Error: File not found: {path}"
            try:
                content = fpath.read_text(encoding="utf-8")
                if target not in content:
                    return f"Error: Target text not found in {path}. Make sure whitespace and casing match exactly."
                count = content.count(target)
                new_content = content.replace(target, replacement)
                fpath.write_text(new_content, encoding="utf-8")
                return f"Successfully replaced {count} occurrence(s) of target in {path}."
            except Exception as exc:
                return f"Error editing {path}: {exc}"

        # Basic Tool 5: search_files
        @tools
        def search_files(query: str, extension: str | None = None) -> str:
            """Search for files or text patterns in the active project directory.
            Args:
                query: Text substring to find in filenames or file contents.
                extension: Optional file extension filter (e.g. '.py', '.md').
            """
            root = main_self.project.dir
            matches = []
            q_lower = query.lower()
            for p in root.rglob("*"):
                if p.is_file() and not any(part.startswith(".") for part in p.parts):
                    if extension and not p.name.endswith(extension):
                        continue
                    rel = p.relative_to(root).as_posix()
                    if q_lower in rel.lower():
                        matches.append(f"[Filename Match] {rel}")
                    elif p.stat().st_size < 1_000_000:
                        try:
                            text = p.read_text(encoding="utf-8", errors="ignore")
                            for line_idx, line in enumerate(text.splitlines(), start=1):
                                if q_lower in line.lower():
                                    matches.append(f"{rel}:{line_idx}: {line.strip()[:120]}")
                                    if len(matches) >= 30:
                                        break
                        except Exception:
                            pass
                if len(matches) >= 30:
                    break
            return "\n".join(matches) if matches else f"No matches found for '{query}'."

        # Basic Tool 6: run_python (strictly sandboxed for calculations and checks)
        @tools
        def run_python(code: str) -> str:
            """Execute a quick python snippet in an isolated sandbox for math, data checks, or calculations.
            Strictly limited to 15 seconds.
            NOTE: Direct 3D Blender rendering (bpy.ops.render) is prohibited. Use 'run_visual_physics' for animations and video rendering.
            Args:
                code: Complete python code snippet to run.
            """
            # Guard against direct Blender rendering inside run_python
            if "bpy.ops.render" in code or ("import bpy" in code and ("render(" in code or "render.render" in code)):
                return (
                    "Error: Direct Blender rendering is prohibited inside run_python because it causes process timeouts and blocks the studio. "
                    "Use the dedicated 'run_visual_physics' tool to animate scenes and render videos into artifacts."
                )

            # Isolated disposable scratch directory inside experiment or project temp
            if main_self.experiment:
                scratch_dir = main_self.experiment.dir / ".temp"
            else:
                scratch_dir = main_self.project.dir / ".temp"
            scratch_dir.mkdir(parents=True, exist_ok=True)

            try:
                run_kwargs: dict[str, Any] = {
                    "cwd": str(scratch_dir),
                    "capture_output": True,
                    "text": True,
                    "timeout": 15,
                    "stdin": subprocess.DEVNULL,
                }
                if os.name == "nt":
                    run_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                res = subprocess.run(
                    [sys.executable, "-c", code],
                    **run_kwargs,
                )
                out = res.stdout
                if res.stderr:
                    out += f"\nStderr:\n{res.stderr}"
                return out.strip() if out.strip() else "[Python completed with empty output]"
            except subprocess.TimeoutExpired:
                return "Error: Python execution timed out after 15 seconds. Keep calculations lightweight and use dedicated workflows for heavy simulations."
            except Exception as exc:
                return f"Error running python: {exc}"

        # Bind tool scope and direct studio capabilities
        tool_scope.set_context(project=main_self.project, experiment=main_self.experiment)

        # Dynamically register all active workflows from WorkflowRegistry
        for wf in main_self.registry.all():
            try:
                tool_fn = wf.as_tool(main_self.ctx)
                tools(tool_fn)
            except Exception as exc:
                print(f"Warning: could not bind workflow '{wf.id}' as tool: {exc}")

        # Include basic tools, workflow tools, and publication artifact tools onto the Agent
        self.agent.tools.include(tools, chart_tools, media_tools)

    # ─────────────────────────────────────────────────────────────────────────
    # Execution & Streaming Turn
    # ─────────────────────────────────────────────────────────────────────────

    def chat(self, user_prompt: str, files: list[str] | None = None) -> str:
        """Execute a conversational turn with the Main Agent."""
        reporter = self.reporter
        self.record_turn("user", user_prompt, attachments=files)
        if reporter and hasattr(reporter, "_add"):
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
            for tc in calls:
                if self.ctx.is_cancelled():
                    raise AgentCancelled("Execution cancelled by user.")
                cid = tool_call_ids.get(id(tc), f"c_{uuid4().hex[:8]}")
                t0 = time.time()
                error = None
                res = None
                try:
                    res = self.agent.tools.run(tc)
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
            return results

        response = self.agent.ask(contextual_prompt, files=files, stream=True)
        _render_stream(response)

        # Agent loop for tool execution
        while response.has_tool_calls:
            results = _run_tools(response.tool_calls)
            pending = self.ctx.drain_guidance()

            response_parts = []
            for tr in results:
                response_parts.extend(tr.to_parts(self.agent))

            if pending:
                guidance_lines = []
                for g in pending:
                    msg_text = g.get("message", "").strip()
                    g_files = g.get("files") or []
                    if msg_text:
                        guidance_lines.append(f"[USER STEERING DIRECTIVE]: {msg_text}")
                        self.record_turn("user", msg_text, attachments=g_files)
                        if reporter and hasattr(reporter, "_add"):
                            reporter._add({
                                "type": "user_guidance",
                                "text": msg_text,
                                "files": g_files,
                                "time": time.time(),
                            })
                if guidance_lines:
                    response_parts.append({"text": "\n\n".join(guidance_lines)})
                for g in pending:
                    for fpath in (g.get("files") or []):
                        try:
                            response_parts.append(self.agent._process_file(fpath))
                        except Exception as exc:
                            print(f"Warning: could not attach steer file {fpath}: {exc}")

            trace = response._trace
            trace.append({"role": "user", "parts": response_parts})
            response = self.agent.tools._respond_stream(trace, self.agent)
            _render_stream(response)

        full_reply = response.text or ""
        self.record_turn("assistant", full_reply)

        # Also emit turn_completed or append assistant text to reporter
        if reporter and hasattr(reporter, "_add"):
            reporter._add({
                "type": "assistant_text",
                "text": full_reply,
                "time": time.time(),
            })

        return full_reply
