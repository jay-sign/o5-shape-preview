"""Modular experiment resumption and remediation workflow."""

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

from ai import Agent, StreamingResponse, AgentCancelled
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
from .experiment_simulation import ExperimentSimulationWorkflow

_PACKAGE_DIR = Path(__file__).resolve().parent.parent


class ExperimentResumeWorkflow(BaseWorkflow):
    """Resumes an existing experiment by feeding previous findings and instructions into remediation."""

    routing = 'Continue or repair a reviewed custom study'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "experiment_resume"

    @property
    def tool_name(self) -> str:
        return "resume_experiment"

    @property
    def title(self) -> str:
        return "Resume Experiment"

    @property
    def description(self) -> str:
        return (
            "Resume or remediate an existing experiment using previous review findings and new instructions. "
            "Use this when continuing, debugging, or fixing a previously run experiment."
        )

    @property
    def kind(self) -> str:
        return "experiment"

    def run(
        self,
        ctx: WorkflowContext,
        instruction: str | None = None,
        references: list[str] | None = None,
        experiment_id: str | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the resumption remediation loop."""
        project = ctx.project
        reporter = ctx.reporter

        if experiment_id is not None:
            experiment = project.experiment(experiment_id)
        else:
            exps = project.experiments
            if not exps:
                raise ValueError(f"No existing experiments found in project '{project.dir.name}' to resume.")
            experiment = exps[-1]

        ctx.experiment = experiment
        experiment.ensure_world()      # same pinned world as a fresh run (no-op if already pinned)
        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)

        sim_workflow = ExperimentSimulationWorkflow()
        resolved_references = sim_workflow._resolve_references(project, experiment, references, reporter)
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

        # If contract is somehow missing, run Designer stage first
        designer = None
        if not experiment.design_path.is_file():
            print(f"\n\033[1;36m[RESUMING] Contract '{experiment.design_path.name}' not found. Running Designer first...\033[0m\n")
            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started("Designing", "Creating missing experiment plan...")
            designer = base_agent("experiment_designer.md", experiment_design_path=experiment_design_path)
            designer.tools.include(api_tools, agent_file_tools, agent_edit_tools, search_tools, web_tools, vision_tools, experiment_design_tools)
            if ctx.ask_user:
                designer.tools.add(make_ask_user_tool(ctx.ask_user))
            sim_workflow._execute_agent_loop(designer, experiment.title or "Resume experiment", files=resolved_references, ctx=ctx)

        if not experiment.design_path.is_file():
            raise RuntimeError(f"Experiment design contract missing at '{design_path}'.")

        print(f"\n\033[1;36m[RESUMING] Resuming experiment {experiment.id}: {experiment.title}...\033[0m\n")
        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started("Resuming", "Executing remediation with previous review findings...")

        if designer is not None:       # a contract written just now is validated; an older one is taken as it is
            _contract.ensure_valid(
                experiment, lambda text: sim_workflow._execute_agent_loop(designer, text, files=resolved_references, ctx=ctx))
        _contract.freeze(experiment, refresh=True)   # a resume starts from the contract as it is on disk now

        # Worker
        worker = base_agent("worker.md", experiment_design_path=experiment_design_path, artifacts_rel=artifacts_rel)
        worker.tools.include(api_tools, agent_file_tools, agent_edit_tools, search_tools, agent_command_tools, execution_tools, vision_tools, agent_artifact_tools)

        # Build resumption prompt with existing review findings
        if experiment.review_path.is_file():
            review_text = experiment.review_path.read_text(encoding="utf-8")
            worker_feedback = (
                f"The experiment is resumed. The Reviewer's previous audit of your deliverables is in {experiment.review_path.relative_to(project.dir)} (below). "
                f"Address every issue it lists; if it approved the work, there is nothing to repair and the instruction is the task:\n\n"
                f"{review_text}\n\n"
            )
            if instruction:
                worker_feedback += f"Additional user instruction for this resumption:\n{instruction}\n\n"
            worker_feedback += f"Please address these issues, update the deliverables in {artifacts_rel}, and confirm when complete."
        else:
            worker_feedback = (
                f"Resume execution of {experiment_design_path}. Produce deliverables under {artifacts_rel}."
            )
            if instruction:
                worker_feedback += f"\n\nUser instruction:\n{instruction}"

        sim_workflow._execute_agent_loop(worker, worker_feedback, files=resolved_references, ctx=ctx)

        # Reviewer Loop
        approved = sim_workflow._review_and_revise(
            ctx, base_agent, worker, experiment, experiment_design_path, artifacts_rel, resolved_references)
        artifacts_list = _contract.list_artifacts(experiment)

        return {
            "success": True,
            "experiment_id": experiment.id,
            "title": experiment.title,
            "review_approved": approved,
            "review_summary": experiment.review_summary,
            "artifacts": artifacts_list,
            "summary": (
                f"Experiment '{experiment.title or experiment.id}' resumed and finished with verdict: "
                f"{'APPROVED (PASS)' if approved else 'NEEDS_ATTENTION (FAIL)'}."
            ),
        }

    def as_tool(self, ctx: WorkflowContext):
        wf_self = self

        def resume_experiment(instruction: str, references: list[str] | None = None) -> str:
            """Resume or remediate an existing experiment using previous review findings and new user instructions.
            Use this when continuing, debugging, or fixing an experiment based on user instructions.

            Args:
                instruction: Specific directive or fix to apply during resumption.
                references: Optional reference files.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking ExperimentResumeWorkflow with instruction: {instruction}")
            result = wf_self.run(
                ctx,
                instruction=instruction,
                references=references,
                experiment_id=ctx.experiment.id if ctx.experiment else None,
            )
            return json.dumps(result, indent=2)

        return resume_experiment

