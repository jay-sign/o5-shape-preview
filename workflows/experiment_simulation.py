"""Modular 3-stage physics simulation and design optimization workflow (Designer → Worker → Reviewer)."""

from __future__ import annotations

from model_config import DEFAULT_CLIENT_TYPE, DEFAULT_MODEL, client_type_for_model, resolve_runtime_ai_choice

import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai import Agent, StreamingResponse, AgentCancelled, ToolResponse
from tools.worker_toolset import reviewer_extra_tools, agent_artifact_tools, agent_command_tools, agent_edit_tools, agent_file_tools
from . import _contract
from review import Review, parse_review, worker_feedback as build_worker_feedback
from tools import (
    api_tools,
    file_tools,
    edit_tools,
    search_tools,
    web_tools,
    worker_command_tools,
    vision_tools,
    experiment_design_tools,
    execution_tools,
    artifact_tools,
    qa_tools,
    tool_scope,
)
from .base import BaseWorkflow, WorkflowContext, make_ask_user_tool

_PACKAGE_DIR = Path(__file__).resolve().parent.parent

MAX_TOOL_ROUNDS = 300   # tool-call rounds per agent stage (designer, worker, reviewer) before it is stopped


class ExperimentSimulationWorkflow(BaseWorkflow):
    """Executes the full 3-stage experiment simulation pipeline."""

    routing = 'Anything else that needs a reviewed, custom study'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "experiment_simulation"

    @property
    def tool_name(self) -> str:
        return "run_experiment"

    @property
    def title(self) -> str:
        return "Run Physics Experiment"

    @property
    def description(self) -> str:
        return (
            "Design and execute a formal scientific experiment, multi-candidate comparison, structural stress test, "
            "parametric optimization, or evolutionary policy search (Design → Worker → Reviewer pipeline). "
            "Produces experiment.md, simulation rollouts, telemetry, and evidence reports. "
            "Use this for engineering evaluations, evolutionary search, or hypothesis testing. "
            "Do NOT use this for simple 3D animations or video requests (use run_visual_physics for those)."
        )

    @property
    def kind(self) -> str:
        return "experiment"

    # ─────────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _fmt_arg(self, v: Any, max_len: int = 120) -> str:
        s = " ".join(v.split()) if isinstance(v, str) else repr(v)
        return s[:max_len] + "..." if len(s) > max_len else s

    def _fmt_result(self, result: Any, val_max: int = 120) -> str:
        output = getattr(result, "output", result)
        if isinstance(output, dict):
            parts = []
            for k, v in output.items():
                if isinstance(v, str):
                    clean = v.strip().replace("\n", " ")
                    v_repr = f'"{clean[:val_max]}..."' if len(clean) > val_max else f'"{clean}"'
                else:
                    try:
                        v_repr = json.dumps(v, ensure_ascii=False)
                    except Exception:
                        v_repr = repr(v)
                parts.append(f"{k}: {v_repr}")
            return "{" + ",  ".join(parts) + "}"
        elif isinstance(output, str):
            clean = output.strip().replace("\n", " ")
            cap = val_max * 2
            return clean if len(clean) <= cap else clean[:cap] + "..."
        else:
            s = repr(output)
            return s if len(s) <= val_max * 2 else s[: val_max * 2] + "..."

    def _render_stream(self, response: StreamingResponse, ctx: WorkflowContext) -> None:
        reporter = ctx.reporter
        for chunk in response:
            if ctx.is_cancelled():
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

    def _run_tools(self, tool_kit, calls, ctx: WorkflowContext) -> list[Any]:
        reporter = ctx.reporter
        tool_call_ids = {}
        for tc in calls:
            cid = f"c_{uuid4().hex[:8]}"
            tool_call_ids[id(tc)] = cid
            args_str = ", ".join(f"{k}={self._fmt_arg(v)}" for k, v in tc.args.items())
            print(f"\033[34m[Tool Call]\033[0m \033[1m{tc.name}\033[0m({args_str})")
            if reporter and hasattr(reporter, "tool_started"):
                reporter.tool_started(cid, tc.name, tc.args)

        seen = {}
        results = []

        for idx, tc in enumerate(calls):
            if ctx.is_cancelled():
                raise AgentCancelled("Execution cancelled by user.")

            cid = tool_call_ids.get(id(tc), f"c_{uuid4().hex[:8]}")
            try:
                dedup_key = (tc.name, json.dumps(tc.args, sort_keys=True))
            except Exception:
                dedup_key = (tc.name, repr(tc.args))

            if dedup_key in seen:
                results.append(seen[dedup_key])
                print(f"  \033[33m(deduped) {tc.name}\033[0m")
                if reporter and hasattr(reporter, "tool_finished"):
                    reporter.tool_finished(cid, tc.name, elapsed=0.0, skipped=True)
                if idx + 1 < len(calls) and ctx.has_guidance():
                    for rem_tc in calls[idx + 1:]:
                        rem_cid = tool_call_ids.get(id(rem_tc), f"c_{uuid4().hex[:8]}")
                        results.append(ToolResponse(
                            output={"skipped": True, "reason": "Skipped so the user's live steering instruction can take effect immediately."},
                            files=[],
                        )._with_name(rem_tc.name))
                        if reporter and hasattr(reporter, "tool_finished"):
                            reporter.tool_finished(rem_cid, rem_tc.name, elapsed=0.0, skipped=True)
                    break
                continue

            t0 = time.time()
            error = None
            result = None
            try:
                from tools.tool_scope import tool_scope
                with tool_scope.bind_call(cid):
                    result = tool_kit.run(tc)
            except AgentCancelled:
                raise                  # a nested cancel must stop the stage, not become a tool error the agent reads and retries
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
                if reporter and hasattr(reporter, "tool_finished"):
                    reporter.tool_finished(cid, tc.name, elapsed=elapsed, result=result, error=error)

            if idx + 1 < len(calls) and ctx.has_guidance():
                for rem_tc in calls[idx + 1:]:
                    rem_cid = tool_call_ids.get(id(rem_tc), f"c_{uuid4().hex[:8]}")
                    results.append(ToolResponse(
                        output={"skipped": True, "reason": "Skipped so the user's live steering instruction can take effect immediately."},
                        files=[],
                    )._with_name(rem_tc.name))
                    if reporter and hasattr(reporter, "tool_finished"):
                        reporter.tool_finished(rem_cid, rem_tc.name, elapsed=0.0, skipped=True)
                break

        return results

    def _execute_agent_loop(self, agent_instance, prompt: str, files=None, ctx: WorkflowContext | None = None):
        response = agent_instance.ask(prompt, files=files, stream=True)
        if ctx:
            self._render_stream(response, ctx)

        def _collect_guidance(pending, prefix: str) -> tuple[str | None, list[str]]:
            rep = getattr(ctx, "reporter", None) if ctx else None
            guidance_lines = []
            guidance_files: list[str] = []
            for g in pending:
                msg_text = str(g.get("message") or "").strip()
                g_files = [str(fpath) for fpath in (g.get("files") or []) if fpath]
                if msg_text:
                    guidance_lines.append(f"{prefix}: {msg_text}")
                if msg_text or g_files:
                    if rep and hasattr(rep, "user_guidance"):
                        rep.user_guidance(msg_text or "Attachment", files=g_files)
                guidance_files.extend(g_files)
            return ("\n\n".join(guidance_lines) if guidance_lines else None), guidance_files

        rounds = 0
        while True:
            if response.has_tool_calls:
                rounds += 1
                if rounds > MAX_TOOL_ROUNDS:
                    raise RuntimeError(f"Agent stopped after {MAX_TOOL_ROUNDS} tool rounds without finishing.")
                results = self._run_tools(agent_instance.tools, response.tool_calls, ctx) if ctx else []
                pending = ctx.drain_guidance() if ctx else []

                g_text, g_files = (
                    _collect_guidance(pending, "[USER STEERING DIRECTIVE DURING RUN]")
                    if pending else (None, [])
                )
                response = agent_instance.tools.respond(
                    results,
                    context=response,
                    extra_text=g_text,
                    extra_files=g_files or None,
                )
                if ctx:
                    self._render_stream(response, ctx)

            elif ctx and (pending := ctx.drain_guidance()):
                g_text, g_files = _collect_guidance(pending, "[USER STEERING DIRECTIVE]")
                if not g_text and not g_files:
                    break
                response = agent_instance.tools.respond(
                    [],
                    context=response,
                    extra_text=g_text,
                    extra_files=g_files or None,
                )
                self._render_stream(response, ctx)

            else:
                break

        return response

    def _review_and_revise(self, ctx: WorkflowContext, base_agent, worker, experiment, experiment_design_path: str,
                           artifacts_rel: str, references: list[str]) -> bool:
        """The Reviewer audits the deliverables; on a rejection the Worker fixes and the Reviewer looks again,
        for as many rounds as the contract allows. Used by both the first run and a resume. Returns True when approved."""
        reporter = ctx.reporter
        reviewer = base_agent("reviewer.md", experiment_design_path=experiment_design_path)
        reviewer.tools.include(search_tools, vision_tools, qa_tools, reviewer_extra_tools)
        reviewer.response_format = Review

        max_rounds = _contract.review_rounds(experiment)
        review: Review | None = None
        for round_num in range(1, max_rounds + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Execution cancelled by user.")

            _contract.restore_if_changed(experiment, getattr(reporter, "warning", None))
            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started(f"Review Round {round_num}", f"Auditing deliverables (Round {round_num})")

            reviewer_prompt = (
                f"Audit the deliverables in {artifacts_rel} against {experiment_design_path}. "
                f"Check correctness gates, plan-versus-delivered, and acceptance criteria. "
                f"Return your structured review decision for Round {round_num}."
            )
            response = self._execute_agent_loop(reviewer, reviewer_prompt, files=references, ctx=ctx)

            review = parse_review(response, round_num)

            experiment.review_path.write_text(review.to_markdown(), encoding="utf-8")
            if reporter and hasattr(reporter, "review_updated"):
                try:
                    reporter.review_updated(review.model_dump())
                except Exception:
                    pass

            if review.is_approved:
                print(f"\n\033[1;32m[APPROVED] Deliverables passed review on round {round_num}!\033[0m")
                break
            print(
                f"\n\033[1;33m[REVISE] Reviewer requested fixes (Round {round_num}/{max_rounds}). "
                f"Blockers: {len(review.blockers)}, Majors: {len(review.majors)}\033[0m"
            )
            if round_num < max_rounds:
                self._execute_agent_loop(worker, build_worker_feedback(review, artifacts_rel), ctx=ctx)

        approved = bool(review and review.is_approved)
        experiment.review_approved = approved
        experiment.review_summary = review.summary if review else ""
        return approved

    def _resolve_references(self, project, experiment, references: list[str | Path] | None, reporter) -> list[str]:
        if not references:
            return []
        copied_references: list[Path] = []
        for ref in references:
            if not ref:
                continue
            source = Path(ref).expanduser().resolve()
            if not source.is_file():
                if reporter and hasattr(reporter, "warning"):
                    reporter.warning(f"Reference file not found: {source}")
                continue
            destination = experiment.references_dir / source.name
            suffix = 2
            while destination.exists():
                destination = experiment.references_dir / f"{source.stem}-{suffix}{source.suffix}"
                suffix += 1
            shutil.copy2(source, destination)
            copied_references.append(destination)
        return [str(path.relative_to(project.dir)) for path in copied_references]

    # ─────────────────────────────────────────────────────────────────────────
    # Workflow Execution Entry Point
    # ─────────────────────────────────────────────────────────────────────────

    def run(
        self,
        ctx: WorkflowContext,
        prompt: str | None = None,
        references: list[str] | None = None,
        experiment_id: str | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Run the full Designer → Worker → Reviewer experiment workflow."""
        project = ctx.project
        reporter = ctx.reporter

        if not prompt:
            raise ValueError("An experiment goal/prompt is required.")

        # Ensure a base world exists before running the experiment
        from ._world_service import ensure_project_world
        if ensure_project_world(ctx, prompt):
            print("\033[1;33m[WORLD REQUIRED] No world found; created a procedural environment first.\033[0m")

        experiment = project.experiment(experiment_id)
        ctx.experiment = experiment
        experiment.ensure_world()      # pin the project world into this experiment; the project file is never edited from here
        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)

        resolved_references = self._resolve_references(project, experiment, references, reporter)
        tool_scope.set_context(
            project=project,
            experiment=experiment,
            world=ctx.extra.get("world") if hasattr(ctx, "extra") else None,
            compute_ctx=ctx,
        )

        cfg_dir = getattr(ctx, "ai_config_dir", None) or getattr(ctx, "compute_config_dir", None)
        ai_choice = resolve_runtime_ai_choice(
            model_override=getattr(ctx, "model", None),
            client_type_override=getattr(ctx, "client_type", None),
            base_dir=cfg_dir,
        )
        base_agent = Agent(
            model=ai_choice["model"],
            client_type=ai_choice["client_type"],
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=ai_choice["primary_account"],
            codex_reasoning_effort=getattr(ctx, "codex_reasoning_effort", None) or ai_choice["codex_reasoning_effort"],
            fallback_to_web=ai_choice["fallback_to_web"],
        )
        if reporter and hasattr(reporter, "warning"):
            base_agent.on_warning = reporter.warning

        design_path = experiment.design_path.relative_to(project.dir)
        experiment_design_path = str(design_path)
        artifacts_rel = str(experiment.artifacts_dir.relative_to(project.dir))

        # ── Stage 1: Designer ────────────────────────────────────────────────
        wf_ok = False
        try:
            print("\033[1;36m[DESIGNING] Creating the experiment plan...\033[0m\n")
            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started("Designing", "Creating the experiment plan...")

            designer = base_agent(
                "experiment_designer.md",
                experiment_design_path=experiment_design_path,
            )
            designer.tools.include(
                api_tools,
                agent_file_tools,
                agent_edit_tools,
                search_tools,
                web_tools,
                vision_tools,
                experiment_design_tools,
            )
            if ctx.ask_user:
                designer.tools.add(make_ask_user_tool(ctx.ask_user))

            designer_resp = self._execute_agent_loop(designer, prompt, files=resolved_references, ctx=ctx)

            if not experiment.design_path.is_file():
                # Lighter/fallback models occasionally emit the contract in chat instead of saving it.
                has_draft = bool(getattr(designer_resp, "text", "") and len(designer_resp.text.strip()) > 40)
                if has_draft or designer_resp is not None:
                    recovery_prompt = (
                        f"You did not save the experiment contract to `{experiment.design_path.name}` yet. "
                        f"Do NOT repeat prose in chat — call `write_file` right now to write `{experiment.design_path.name}` "
                        f"(under the experiment folder), then call `validate_experiment_design` until it returns valid=true, and stop."
                    )
                    self._execute_agent_loop(designer, recovery_prompt, files=resolved_references, ctx=ctx)

            if not experiment.design_path.is_file():
                raise RuntimeError(
                    f"Experiment design contract was not created at '{design_path}'. "
                    f"The Designer stage ended without saving the experiment contract."
                )

            # The Worker never runs on an invalid plan, and the plan is frozen from here on.
            _contract.ensure_valid(
                experiment, lambda text: self._execute_agent_loop(designer, text, files=resolved_references, ctx=ctx))
            _contract.freeze(experiment)

            # ── Stage 2: Worker ──────────────────────────────────────────────────
            print("\n\033[1;36m[EXPERIMENTING] Executing the experiment plan...\033[0m\n")
            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started("Experimenting", "Executing the experiment plan...")

            worker = base_agent(
                "worker.md",
                experiment_design_path=experiment_design_path,
                artifacts_rel=artifacts_rel,
            )
            worker.tools.include(
                api_tools,
                agent_file_tools,
                agent_edit_tools,
                search_tools,
                agent_command_tools,
                execution_tools,
                vision_tools,
                agent_artifact_tools,
            )

            worker_prompt = (
                f"Execute the approved experiment contract at {experiment_design_path}. "
                f"Produce all required deliverables under {artifacts_rel}."
            )
            self._execute_agent_loop(worker, worker_prompt, files=resolved_references, ctx=ctx)

            # ── Stage 3: Reviewer ────────────────────────────────────────────────
            approved = self._review_and_revise(
                ctx, base_agent, worker, experiment, experiment_design_path, artifacts_rel, resolved_references)

            artifacts_list = _contract.list_artifacts(experiment)
            wf_ok = True

            return {
                "success": True,
                "experiment_id": experiment.id,
                "title": experiment.title,
                "review_approved": approved,
                "review_summary": getattr(experiment, "review_summary", ""),
                "artifacts": artifacts_list,
                "summary": (
                    f"Experiment '{experiment.title or experiment.id}' finished with verdict: "
                    f"{'APPROVED (PASS)' if approved else 'NEEDS_ATTENTION (FAIL)'}. "
                    f"Produced {len(artifacts_list)} deliverables in artifacts/."
                ),
            }
        finally:
            if reporter and hasattr(reporter, "phase_ended"):
                reporter.phase_ended(ok=wf_ok)

    def as_tool(self, ctx: WorkflowContext):
        wf_self = self

        def run_experiment(goal: str, references: list[str] | None = None) -> str:
            """Launch the 3-stage physics simulation and design optimization workflow (Designer → Worker → Reviewer).
            Use this when the user asks to design, test, compare, optimize, or evaluate physical phenomena, candidate designs, or evolutionary policies in simulation.
            Do NOT use this for direct 3D animation, vehicle driving, or video generation (use run_visual_physics instead).

            Args:
                goal: The scientific simulation goal, optimization target, or experiment question.
                references: Optional list of reference files or attachments.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking ExperimentSimulationWorkflow for goal: {goal}")
            result = wf_self.run(
                ctx,
                prompt=goal,
                references=references,
                experiment_id=ctx.experiment.id if ctx.experiment else None,
            )
            return json.dumps(result, indent=2)

        return run_experiment

