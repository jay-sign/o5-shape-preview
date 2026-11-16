"""Drop & Shock Attenuation Fast Workflow (0-shot MuJoCo Physics Solver)."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
import mujoco

from ai import AgentCancelled
from kernel.run import RunLedger, RunRecord, RunStatus
from shape.parts.shapes import payload_container
from shape.parts.measure import Peak, sensor_value, joint_value
from tools.tool_scope import tool_scope
from tools.artifacts import chart_tools, table_tools
from .base import BaseWorkflow, WorkflowContext


class DropImpactWorkflow(BaseWorkflow):
    """Executes high-speed payload drop, impact attenuation, and shock absorption simulations."""

    routing = 'Egg/payload drop, shock, cushioning'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "drop_impact"

    @property
    def tool_name(self) -> str:
        return "run_drop_impact"

    @property
    def title(self) -> str:
        return "Drop & Shock Impact Solver"

    @property
    def description(self) -> str:
        return (
            "Simulate payload drop tests, shock attenuation, or cushioning stroke in under 2 seconds. "
            "Evaluates peak deceleration (g), stroke limits, and packaging stiffness to find the optimal cushion."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(
        self,
        ctx: WorkflowContext,
        drop_height_m: float = 1.5,
        payload_mass_kg: float = 0.06,
        suspension_stiffness: float | None = None,
        suspension_damping: float = 2.0,
        stroke_limit_m: float = 0.04,
        sweep: bool = True,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the fast drop impact simulation and parameter evaluation."""
        project = ctx.project
        reporter = ctx.reporter

        _wall0 = time.time()

        if ctx.experiment is None:
            ctx.experiment = project.experiment()
        experiment = ctx.experiment

        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)
        tool_scope.set_context(project=project, experiment=experiment)

        # 1. Determine candidate stiffness values to evaluate
        if suspension_stiffness is not None and not sweep:
            stiffnesses = [float(suspension_stiffness)]
        elif suspension_stiffness is not None and sweep:
            base_k = float(suspension_stiffness)
            stiffnesses = [base_k * 0.25, base_k * 0.5, base_k, base_k * 2.0, base_k * 4.0]
        else:
            # Calibrated engineering range for 50g-500g payloads
            stiffnesses = [50.0, 150.0, 300.0, 600.0, 1200.0]

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Drop Simulation",
                f"Simulating {len(stiffnesses)} candidate suspension designs from {drop_height_m}m drop...",
            )

        # Theoretical free-fall time to ground impact: t = sqrt(2h / g)
        t_freefall = math.sqrt(2.0 * max(drop_height_m, 0.05) / 9.81)
        sim_duration = t_freefall + 0.35  # capture initial impact and bounce

        records: list[dict[str, Any]] = []
        ledger = RunLedger(experiment.runs_path)

        for idx, k in enumerate(stiffnesses, start=1):
            if ctx.is_cancelled():
                raise AgentCancelled("Drop impact simulation cancelled by user.")

            cand_id = f"cand_{idx}_k{int(k)}"

            # Build MuJoCo scene
            pinned_world = experiment.world_for_run()      # this experiment's pinned copy plus its overlays, never the project file
            if pinned_world is not None:
                spec = mujoco.MjSpec.from_file(str(pinned_world))
            else:
                spec = mujoco.MjSpec()
                spec.option.timestep = 0.002
                spec.option.gravity = [0, 0, -9.81]
                spec.worldbody.add_geom(
                    name="ground_plane",
                    type=mujoco.mjtGeom.mjGEOM_PLANE,
                    size=[20, 20, 0.1],
                    rgba=[0.88, 0.88, 0.9, 1],
                    friction=[0.8, 0.005, 0.0001],
                )

            # Add protective packaging container with suspended egg/payload
            cont_info = payload_container(
                spec,
                pos=[0, 0, drop_height_m],
                payload_mass=payload_mass_kg,
                suspension_stiffness=k,
                suspension_damping=suspension_damping,
                stroke=stroke_limit_m,
                name=f"cont_{idx}",
            )

            model = spec.compile()
            data = mujoco.MjData(model)

            peak_g_tracker = Peak()
            bottomed_out = False
            max_stroke_used = 0.0

            while data.time < sim_duration:
                mujoco.mj_step(model, data)

                # Read accelerometer sensor on payload
                accel = sensor_value(model, data, cont_info["accel_sensor"])
                accel_g = float(np.linalg.norm(accel) / 9.81)
                peak_g_tracker.update(accel_g, data.time)

                # Check relative suspension travel in Z
                sz = abs(joint_value(model, data, f"cont_{idx}_sz"))
                if sz > max_stroke_used:
                    max_stroke_used = sz
                if sz >= stroke_limit_m * 0.96:
                    bottomed_out = True

            peak_g = round(float(peak_g_tracker.value), 2)
            stroke_pct = round((max_stroke_used / stroke_limit_m) * 100, 1)

            rec_data = {
                "candidate_id": cand_id,
                "stiffness_N_m": k,
                "damping_N_s_m": suspension_damping,
                "peak_deceleration_g": peak_g,
                "max_stroke_used_mm": round(max_stroke_used * 1000, 1),
                "stroke_capacity_used_pct": stroke_pct,
                "bottomed_out": bottomed_out,
            }
            records.append(rec_data)

            # Save to runs.jsonl
            t_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            run_rec = RunRecord(
                run_id=f"run_drop_{idx}_{int(time.time()*1000)}",
                candidate_id=cand_id,
                scenario_id=f"drop_{drop_height_m}m",
                candidate={"stiffness": k, "damping": suspension_damping, "stroke": stroke_limit_m},
                scenario={"drop_height_m": drop_height_m, "duration_s": sim_duration},
                seed=42 + idx,
                stage="evaluation",
                status=RunStatus.SUCCEEDED,
                started_at=t_iso,
                finished_at=t_iso,
                duration_s=round(sim_duration, 3),
                metrics={
                    "peak_g": peak_g,
                    "stroke_pct": stroke_pct,
                    "bottomed_out": 1 if bottomed_out else 0,
                },
                error=None,
            )
            ledger.append(run_rec)

        # 2. Select optimal candidate (lowest peak deceleration without bottoming out)
        valid_candidates = [r for r in records if not r["bottomed_out"]]
        if valid_candidates:
            best = min(valid_candidates, key=lambda x: x["peak_deceleration_g"])
        else:
            best = min(records, key=lambda x: x["peak_deceleration_g"])

        if reporter and hasattr(reporter, "thought"):
            reporter.thought(
                f"Evaluated {len(records)} candidates. Optimal stiffness: {best['stiffness_N_m']} N/m "
                f"achieves {best['peak_deceleration_g']}g peak shock (stroke used: {best['stroke_capacity_used_pct']}%)."
            )

        # 3. Generate Analytical Deliverables
        artifacts_created = []

        # Chart: Candidate Comparison Chart
        try:
            cand_names = [f"k={int(r['stiffness_N_m'])}" for r in records]
            cand_peaks = [r["peak_deceleration_g"] for r in records]
            chart_fn = chart_tools.get("make_bar_chart")
            if chart_fn:
                chart_rel = "artifacts/deceleration_comparison.png"
                chart_fn(
                    path=chart_rel,
                    title=f"Peak Deceleration vs Suspension Stiffness ({drop_height_m}m drop)",
                    categories_json=json.dumps(cand_names),
                    values_json=json.dumps(cand_peaks),
                    y_label="Peak Deceleration (g)",
                )
                artifacts_created.append("deceleration_comparison.png")
        except Exception as exc:
            print(f"Warning: could not generate comparison chart: {exc}")

        # Table: Results Markdown Table
        try:
            headers = ["Stiffness (N/m)", "Peak Decel (g)", "Stroke Used (%)", "Bottomed Out?"]
            rows = [
                [
                    str(r["stiffness_N_m"]),
                    f"{r['peak_deceleration_g']:.1f} g",
                    f"{r['stroke_capacity_used_pct']:.1f}%",
                    "YES (Failed)" if r["bottomed_out"] else "NO (Protected)",
                ]
                for r in records
            ]
            table_fn = table_tools.get("make_markdown_table")
            if table_fn:
                best_idx = records.index(best)
                tbl_res = table_fn(
                    header_json=json.dumps(headers),
                    rows_json=json.dumps(rows),
                    best_json=json.dumps({"row": best_idx}),
                )
                tbl_path = experiment.artifacts_dir / "drop_results_table.md"
                tbl_path.write_text(tbl_res.get("table", ""), encoding="utf-8")
                artifacts_created.append("drop_results_table.md")
        except Exception as exc:
            print(f"Warning: could not generate results table: {exc}")

        summary_msg = (
            f"Drop test simulation from {drop_height_m}m completed across {len(records)} candidates in {time.time() - _wall0:.1f}s. "
            f"Optimal design is k={best['stiffness_N_m']} N/m with peak deceleration of {best['peak_deceleration_g']}g "
            f"(stroke capacity used: {best['stroke_capacity_used_pct']}%)."
        )

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "drop_height_m": drop_height_m,
            "payload_mass_kg": payload_mass_kg,
            "evaluated_count": len(records),
            "optimal_candidate": best,
            "records": records,
            "artifacts": artifacts_created,
            "summary": summary_msg,
        }

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_drop_impact(
            drop_height_m: float = 1.5,
            payload_mass_kg: float = 0.06,
            suspension_stiffness: float | None = None,
            suspension_damping: float = 2.0,
            stroke_limit_m: float = 0.04,
            sweep: bool = True,
        ) -> str:
            """Simulate payload drop test, shock attenuation, and cushioning stroke in high-speed MuJoCo physics.

            Evaluates peak deceleration (g), relative crushing displacement, and finds
            the optimal suspension stiffness to protect the payload without bottoming out.

            Args:
                drop_height_m: Free-fall drop height in meters (default: 1.5m).
                payload_mass_kg: Mass of the protected payload in kg (default: 0.06kg).
                suspension_stiffness: Suspension stiffness in N/m. If None and sweep=True, sweeps candidate stiffnesses.
                suspension_damping: Suspension damping coefficient in N*s/m (default: 2.0).
                stroke_limit_m: Maximum stroke before hitting hard container wall in meters (default: 0.04m).
                sweep: Whether to sweep across candidate stiffnesses to recommend the optimal design.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking DropImpactWorkflow (h={drop_height_m}m, m={payload_mass_kg}kg)")
            result = wf_self.run(
                ctx,
                drop_height_m=drop_height_m,
                payload_mass_kg=payload_mass_kg,
                suspension_stiffness=suspension_stiffness,
                suspension_damping=suspension_damping,
                stroke_limit_m=stroke_limit_m,
                sweep=sweep,
            )
            return json.dumps(result, indent=2)

        return run_drop_impact
