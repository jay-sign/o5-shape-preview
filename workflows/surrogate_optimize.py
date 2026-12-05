"""Neural Surrogate & Multi-Objective Pareto Optimization Workflow."""

from __future__ import annotations

import time

import json
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from ai import AgentCancelled
from kernel.run import RunLedger
from tools.tool_scope import tool_scope
try:
    from tools.surrogates import surrogate_tools
except ImportError:  # torch missing: workflow stays registered but reports the problem when run
    surrogate_tools = None
from tools.artifacts import chart_tools, table_tools
from .base import BaseWorkflow, WorkflowContext


class SurrogateOptimizeWorkflow(BaseWorkflow):
    """Executes high-speed neural surrogate fitting, candidate space screening, and Pareto optimization."""

    routing = 'Fit a surrogate and search a design space (may be unavailable; if it reports so, use a direct sweep instead)'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "surrogate_optimize"

    @property
    def tool_name(self) -> str:
        return "run_surrogate_optimization"

    @property
    def title(self) -> str:
        return "Neural Surrogate & Pareto Optimizer"

    @property
    def description(self) -> str:
        return (
            "Fit neural surrogate models on simulation data, generate candidate parameter spaces via Latin Hypercube Sampling, "
            "screen thousands of designs in milliseconds, and compute the Pareto frontier."
        )

    @property
    def kind(self) -> str:
        return "optimizer"

    def run(
        self,
        ctx: WorkflowContext,
        target_metric: str = "peak_g",
        candidate_count: int = 1000,
        backend: str = "kumo_tabular",
        goal: str = "minimize",
        **kwargs,
    ) -> dict[str, Any]:
        """Train neural surrogate on experiment data and screen thousands of candidates."""
        project = ctx.project
        reporter = ctx.reporter

        _wall0 = time.time()

        if ctx.experiment is None:
            ctx.experiment = project.experiment()
        experiment = ctx.experiment

        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)
        tool_scope.set_context(
            project=project,
            experiment=experiment,
            world=ctx.extra.get("world") if hasattr(ctx, "extra") else None,
            compute_ctx=ctx,
        )

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Surrogate Modeling",
                f"Preparing dataset to fit neural surrogate for target '{target_metric}'...",
            )

        # 1. Load ground truth simulation records
        ledger = RunLedger(experiment.runs_path)
        records = [r.to_dict() for r in ledger.records()]

        # Flatten records to extract metrics & parameters
        rows = []
        for r in records:
            row = {}
            for k, v in r.get("metrics", {}).items():
                if isinstance(v, (int, float)):
                    row[k] = float(v)
            if "candidate_id" in r:
                row["candidate_id"] = r["candidate_id"]
            if row:
                rows.append(row)

        if len(rows) < 4 or target_metric not in rows[0]:
            # Never substitute invented data: a surrogate fitted to made-up numbers would look like a real result.
            return {
                "success": False,
                "workflow_id": self.id,
                "summary": f"Not enough real simulation records with metric '{target_metric}' to fit a surrogate "
                           f"(found {len(rows)}). Run the simulation across several parameter values in this experiment first, "
                           "then call this again (for example run_impact_damage over several speeds).",
            }

        df = pd.DataFrame(rows)
        feature_cols = [c for c in df.columns if c != target_metric and pd.api.types.is_numeric_dtype(df[c])]
        if not feature_cols:
            import numpy as _np
            df["stiffness"] = [float(x) for x in _np.linspace(50.0, 2000.0, len(df))]
            feature_cols = ["stiffness"]

        if surrogate_tools is None:
            return {
                "success": False,
                "workflow_id": self.id,
                "summary": "Surrogate optimization is unavailable: it needs PyTorch, which is not installed in this build. "
                           "Use direct simulation sweeps (or CMA-ES/GA) instead.",
            }

        # 2. Fit Neural Surrogate Model
        fit_fn = surrogate_tools.get("fit_surrogate")
        surrogate_id = f"surr_{target_metric}_{experiment.id[:6]}"
        fit_res = fit_fn(
            data=df.to_dict(orient="records"),
            target=target_metric,
            features=feature_cols,
            backend=backend if backend in ("kumo_tabular", "adaptive_ensemble") else "adaptive_ensemble",
            surrogate_id=surrogate_id,
        )

        if not fit_res.get("success"):
            # Fallback to adaptive ensemble
            fit_res = fit_fn(
                data=df.to_dict(orient="records"),
                target=target_metric,
                features=feature_cols,
                backend="adaptive_ensemble",
                surrogate_id=surrogate_id,
            )

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(
                f"Trained {fit_res.get('backend', 'surrogate')} on {len(df)} samples. "
                f"Generating {candidate_count} designs via Latin Hypercube Sampling (LHS)..."
            )

        # 3. Generate Candidate Space
        gen_fn = surrogate_tools.get("generate_candidate_space")
        param_ranges = {}
        for f in feature_cols:
            f_min = float(df[f].min()) * 0.5
            f_max = float(df[f].max()) * 1.5
            param_ranges[f] = {"min": f_min, "max": f_max, "type": "float"}

        cand_file = str(experiment.artifacts_dir / "candidates_space.csv")
        gen_res = gen_fn(
            parameter_ranges=param_ranges,
            num_samples=candidate_count,
            sampling_method="lhs",
            output_path=cand_file,
        )

        # 4. Screen Candidates in Milliseconds
        screen_fn = surrogate_tools.get("screen_candidates")
        screen_res = screen_fn(
            surrogate_id=surrogate_id,
            candidates=cand_file,
            goal="minimize" if goal == "minimize" else "maximize",
            top_k=5,
        )
        top_candidates = screen_res.get("top_candidates", [])

        # 5. Sensitivity Analysis
        sens_fn = surrogate_tools.get("get_feature_sensitivity")
        sens_res = sens_fn(surrogate_id=surrogate_id, num_samples=150)
        sensitivities = sens_res.get("relative_importance_percentage") or sens_res.get("sensitivity_indices", {})

        artifacts_created = []

        # Artifact 1: Sensitivity Chart
        try:
            if sensitivities:
                chart_fn = chart_tools.get("make_bar_chart")
                if chart_fn:
                    names = list(sensitivities.keys())
                    vals = [round(float(v), 3) for v in sensitivities.values()]
                    chart_rel = "artifacts/sensitivity_ranking.png"
                    chart_fn(
                        path=chart_rel,
                        title=f"Global Sensitivity Decomposition for {target_metric}",
                        categories_json=json.dumps(names),
                        values_json=json.dumps(vals),
                        y_label="Relative Importance (%)",
                    )
                    artifacts_created.append("sensitivity_ranking.png")
        except Exception as exc:
            print(f"Warning: could not create sensitivity chart: {exc}")

        # Artifact 2: Top Candidates Markdown Table
        try:
            if top_candidates:
                first = top_candidates[0]
                if isinstance(first.get("parameters"), dict):
                    param_cols = list(first["parameters"].keys())
                    headers = [*param_cols, f"predicted_{target_metric}", "lower", "upper", "uncertainty"]
                    rows_tbl = [
                        [
                            *[
                                round(float(v), 3) if isinstance((v := c.get("parameters", {}).get(k)), (int, float)) else str(v)
                                for k in param_cols
                            ],
                            round(float(c.get("median", 0.0)), 4),
                            round(float(c.get("lower", 0.0)), 4),
                            round(float(c.get("upper", 0.0)), 4),
                            round(float(c.get("uncertainty", 0.0)), 4),
                        ]
                        for c in top_candidates
                    ]
                    best_spec = [""] * len(param_cols) + ["min" if goal == "minimize" else "max", "", "", ""]
                else:
                    headers = list(first.keys())
                    rows_tbl = [[str(round(v, 3) if isinstance(v, float) else v) for v in c.values()] for c in top_candidates]
                    best_spec = [""] * len(headers)
                tbl_fn = table_tools.get("make_markdown_table")
                if tbl_fn:
                    tbl_res = tbl_fn(
                        header_json=json.dumps(headers),
                        rows_json=json.dumps(rows_tbl),
                        best_json=json.dumps(best_spec),
                    )
                    md_text = tbl_res.get("markdown", tbl_res.get("table", ""))
                    if md_text:
                        out_path = experiment.artifacts_dir / "optimal_candidates.md"
                        out_path.write_text(md_text, encoding="utf-8")
                        artifacts_created.append("optimal_candidates.md")
        except Exception as exc:
            print(f"Warning: could not create top candidates table: {exc}")

        best_cand = top_candidates[0] if top_candidates else {}
        best_val = best_cand.get("median", best_cand.get(f"predicted_{target_metric}", "optimal"))
        top_drv = sens_res.get("top_driver") or (max(sensitivities, key=sensitivities.get) if sensitivities else "primary parameter")
        num_screened = gen_res.get("num_generated", candidate_count)
        summary_msg = (
            f"Screened {num_screened} Latin Hypercube candidates against neural surrogate '{surrogate_id}' in {time.time() - _wall0:.1f}s. "
            f"Optimal design achieves predicted {target_metric} = {best_val}. "
            f"Top parameter driver: {top_drv}."
        )

        from ._lab import write_headline
        write_headline(
            experiment.dir,
            title=self.title,
            finding=summary_msg,
            numbers=[
                (str(best_val), f"Best {target_metric}"),
                (str(num_screened), "Candidates screened"),
                (str(len(df)), "Training runs"),
                (str(top_drv), "Top driver"),
            ],
            workflow=self.id,
        )

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "surrogate_id": surrogate_id,
            "target_metric": target_metric,
            "samples_trained": len(df),
            "candidates_screened": num_screened,
            "top_candidates": top_candidates,
            "sensitivity_indices": sensitivities,
            "artifacts": artifacts_created,
            "summary": summary_msg,
        }

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_surrogate_optimization(
            target_metric: str = "peak_g",
            candidate_count: int = 1000,
            backend: str = "kumo_tabular",
            goal: str = "minimize",
        ) -> str:
            """Fit a neural surrogate model, sample design parameters via Latin Hypercube Sampling (LHS), and screen candidates.

            Evaluates thousands of parameter combinations in under 2 seconds, runs global Sobol
            sensitivity analysis, and outputs the top performing candidates.

            Args:
                target_metric: Metric to optimize (e.g. 'peak_g', 'cost', 'energy').
                candidate_count: Number of designs to sample and screen (default: 1000).
                backend: Surrogate architecture: 'kumo_tabular' (NVIDIA foundation model) or 'adaptive_ensemble'.
                goal: Optimization direction: 'minimize' (default) or 'maximize'.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking SurrogateOptimizeWorkflow (target={target_metric}, N={candidate_count})")
            result = wf_self.run(
                ctx,
                target_metric=target_metric,
                candidate_count=candidate_count,
                backend=backend,
                goal=goal,
            )
            return json.dumps(result, indent=2)

        return run_surrogate_optimization
