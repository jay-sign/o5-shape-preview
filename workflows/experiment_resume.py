"""Modular experiment resumption and remediation workflow."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai import Agent, StreamingResponse, AgentCancelled
from review import Review
from tools import (
    file_tools,
    edit_tools,
    search_tools,
    shell_tools,
    vision_tools,
    experiment_design_tools,
    execution_tools,
    artifact_tools,
    qa_tools,
    tool_scope,
)
from .base import BaseWorkflow, WorkflowContext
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
        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)

        sim_workflow = ExperimentSimulationWorkflow()
        resolved_references = sim_workflow._resolve_references(project, experiment, references, reporter)
        tool_scope.set_context(project=project, experiment=experiment)

        base_agent = Agent(
            model="gemini-3.8-flash-high",
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account=os.environ.get("O5_SHAPE_PRIMARY_ACCOUNT") or None,
        )

        design_path = experiment.design_path.relative_to(project.dir)
        experiment_design_path = str(design_path)
        artifacts_rel = str(experiment.artifacts_dir.relative_to(project.dir))

        # If contract is somehow missing, run Designer stage first
        if not experiment.design_path.is_file():
            print(f"\n\033[1;36m[RESUMING] Contract '{experiment.design_path.name}' not found. Running Designer first...\033[0m\n")
            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started("Designing", "Creating missing experiment plan...")
            designer = base_agent("experiment_designer.md", experiment_design_path=experiment_design_path)
            designer.tools.include(file_tools, edit_tools, search_tools, vision_tools, experiment_design_tools)
            if ctx.ask_user:
                designer.tools.add(ctx.ask_user)
            sim_workflow._execute_agent_loop(designer, experiment.title or "Resume experiment", files=resolved_references, ctx=ctx)

        if not experiment.design_path.is_file():
            raise RuntimeError(f"Experiment design contract missing at '{design_path}'.")

        print(f"\n\033[1;36m[RESUMING] Resuming experiment {experiment.id}: {experiment.title}...\033[0m\n")
        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started("Resuming", "Executing remediation with previous review findings...")

        # Worker
        worker = base_agent("worker.md", experiment_design_path=experiment_design_path, artifacts_rel=artifacts_rel)
        worker.tools.include(file_tools, edit_tools, search_tools, shell_tools, execution_tools, vision_tools, artifact_tools)
        if ctx.ask_user:
            worker.tools.add(ctx.ask_user)

        # Build resumption prompt with existing review findings
        if experiment.review_path.is_file():
            review_text = experiment.review_path.read_text(encoding="utf-8")
            worker_feedback = (
                f"The experiment is resumed. The Reviewer previously audited your deliverables and reported the following issues in {experiment.review_path.relative_to(project.dir)}:\n\n"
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
        reviewer = base_agent("reviewer.md", experiment_design_path=experiment_design_path)
        reviewer.tools.include(search_tools, vision_tools, qa_tools)
        reviewer.response_format = Review

        max_reviews_turns = 2
        review: Review | None = None
        for round_num in range(1, max_reviews_turns + 1):
            if ctx.is_cancelled():
                raise AgentCancelled("Execution cancelled by user.")

            if reporter and hasattr(reporter, "phase_started"):
                reporter.phase_started(f"Review Round {round_num}", f"Auditing deliverables (Round {round_num})")

            reviewer_prompt = (
                f"Audit the deliverables in {artifacts_rel} against {experiment_design_path}. "
                f"Check correctness gates, plan-versus-delivered, and acceptance criteria. "
                f"Return your structured review decision for Round {round_num}."
            )
            response = sim_workflow._execute_agent_loop(reviewer, reviewer_prompt, files=resolved_references, ctx=ctx)

            if response.json:
                review = Review(**response.json)
            else:
                verdict = "PASS" if "verdict: pass" in response.text.lower() else "FAIL"
                review = Review(verdict=verdict, round_number=round_num, summary=response.text)

            experiment.review_path.write_text(review.to_markdown(), encoding="utf-8")
            if reporter and hasattr(reporter, "review_updated"):
                try:
                    reporter.review_updated(review.model_dump())
                except Exception:
                    pass

            if review.is_approved:
                print(f"\n\033[1;32m[APPROVED] Deliverables passed review on round {round_num}!\033[0m")
                break
            else:
                print(f"\n\033[1;33m[REVISE] Reviewer requested fixes (Round {round_num}/{max_reviews_turns}).\033[0m")
                if round_num < max_reviews_turns:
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
                    sim_workflow._execute_agent_loop(worker, worker_feedback, ctx=ctx)

        approved = bool(review and review.is_approved)
        experiment.review_approved = approved
        experiment.review_summary = review.summary if review else ""
        artifacts_list = [f.name for f in experiment.artifacts_dir.glob("*") if f.is_file()]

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

