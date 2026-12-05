"""Seismic & Structural Resonance Fast Workflow (0-shot MuJoCo Physics Solver)."""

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
from shape.parts.shapes import shear_building, ground_shaker, shake
from shape.parts.measure import joint_value, Peak
from tools.tool_scope import tool_scope
from tools.artifacts import chart_tools, table_tools
from .base import BaseWorkflow, WorkflowContext


class SeismicStructuralWorkflow(BaseWorkflow):
    """Executes high-speed seismic shake table and building resonance simulations."""

    routing = 'Earthquake, tower or building survival'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "seismic_structural"

    @property
    def tool_name(self) -> str:
        return "run_seismic_analysis"

    @property
    def title(self) -> str:
        return "Seismic & Structural Resonance Solver"

    @property
    def description(self) -> str:
        return (
            "Simulate multi-story building response to earthquake ground motion (sine waves or near-fault pulses) in 2 seconds. "
            "Evaluates inter-story drift ratios, resonant amplification, and collapse prevention criteria."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(
        self,
        ctx: WorkflowContext,
        floors: int = 5,
        floor_mass_kg: float = 200000.0,
        story_height_m: float = 3.5,
        motion_type: str = "sine",
        freq_hz: float = 1.2,
        amplitude_m: float = 0.08,
        duration_s: float = 4.0,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the fast seismic building shake simulation."""
        project = ctx.project
        reporter = ctx.reporter

        problems = []
        if not 1 <= int(floors) <= 40:
            problems.append("floors must be 1-40")
        if not 0 < duration_s <= 60:
            problems.append("duration_s must be in (0, 60]")
        if not 0 < floor_mass_kg <= 1e8:
            problems.append("floor_mass_kg must be in (0, 100,000,000]")
        if not 0 < story_height_m <= 20:
            problems.append("story_height_m must be in (0, 20]")
        if not 0 < freq_hz <= 50:
            problems.append("freq_hz must be in (0, 50] (earthquake shaking is below about 20 Hz)")
        if not 0 <= amplitude_m <= 5:
            problems.append("amplitude_m must be in [0, 5] metres")
        if problems:
            return {
                "success": False,
                "workflow_id": self.id,
                "summary": "Not run: " + "; ".join(problems) + ".",
                "artifacts": [],
            }

        _wall0 = time.time()

        if ctx.experiment is None:
            ctx.experiment = project.experiment()
        experiment = ctx.experiment

        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)
        tool_scope.set_context(project=project, experiment=experiment)

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Seismic Simulation",
                f"Subjecting {floors}-story building to {motion_type} ground motion at {freq_hz} Hz...",
            )

        spec = mujoco.MjSpec()
        spec.option.timestep = 0.002
        spec.option.gravity = [0, 0, -9.81]

        # Add ground shake platform (velocity servo)
        shaker_body = ground_shaker(spec, [0, 0, 0.15], size=(12.0, 12.0, 0.3), name="shaker")

        # Add multi-story shear building mounted on the shaker
        bld_info = shear_building(
            spec,
            pos=[0, 0, 0.15],
            floors=floors,
            floor_mass=floor_mass_kg,
            story_height=story_height_m,
            fundamental_period_s=1.0 / max(freq_hz, 0.1),
            parent=shaker_body,
            name="bld",
        )

        model = spec.compile()
        data = mujoco.MjData(model)

        max_drifts = [0.0] * floors
        t0 = data.time
        ledger = RunLedger(experiment.runs_path)

        while (data.time - t0) < duration_s:
            if ctx.is_cancelled():
                raise AgentCancelled("Seismic simulation cancelled by user.")

            t_exp = float(data.time - t0)
            # Apply ground motion to the shaker actuator
            shake(model, data, "shaker", t_exp, amplitude=amplitude_m, freq_hz=freq_hz, kind=motion_type)

            mujoco.mj_step(model, data)

            # Observe drift on each story
            for i in range(floors):
                jx = bld_info["joints_x"][i]
                drift_m = abs(joint_value(model, data, jx))
                if drift_m > max_drifts[i]:
                    max_drifts[i] = drift_m

        # Calculate drift ratios: drift / story_height (collapse threshold: 0.04)
        drift_ratios = [round(d / story_height_m, 4) for d in max_drifts]
        max_drift_ratio = max(drift_ratios)
        survived = max_drift_ratio < 0.04

        # Save to runs.jsonl
        t_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        run_rec = RunRecord(
            run_id=f"run_seismic_{int(time.time()*1000)}",
            candidate_id=f"bld_{floors}f_{int(floor_mass_kg/1000)}t",
            scenario_id=f"quake_{motion_type}_{freq_hz}hz",
            candidate={"floors": floors, "floor_mass_kg": floor_mass_kg, "story_height_m": story_height_m},
            scenario={"motion_type": motion_type, "freq_hz": freq_hz, "amplitude_m": amplitude_m},
            seed=101,
            stage="evaluation",
            status=RunStatus.SUCCEEDED,
            started_at=t_iso,
            finished_at=t_iso,
            duration_s=round(duration_s, 2),
            metrics={
                "max_drift_ratio": max_drift_ratio,
                "survived": 1 if survived else 0,
                "period_s": round(bld_info["period_s"], 2),
            },
            error=None,
        )
        ledger.append(run_rec)

        artifacts_created = []

        # Deliverable 1: Drift Profile Bar Chart
        try:
            floor_labels = [f"Floor {i+1}" for i in range(floors)]
            chart_fn = chart_tools.get("make_bar_chart")
            if chart_fn:
                chart_rel = "artifacts/floor_drift_profile.png"
                chart_fn(
                    path=chart_rel,
                    title=f"Inter-Story Drift Ratio ({motion_type.capitalize()} @ {freq_hz} Hz)",
                    categories_json=json.dumps(floor_labels),
                    values_json=json.dumps(drift_ratios),
                    y_label="Drift Ratio (dx / h)",
                )
                artifacts_created.append("floor_drift_profile.png")
        except Exception as exc:
            print(f"Warning: could not generate drift chart: {exc}")

        # Deliverable 2: Summary Table
        try:
            headers = ["Story", "Max Displacement (mm)", "Drift Ratio", "Status (< 0.04 Limit)"]
            rows_tbl = [
                [
                    f"Story {i+1}",
                    f"{round(max_drifts[i]*1000, 1)} mm",
                    f"{drift_ratios[i]:.4f}",
                    "SAFE" if drift_ratios[i] < 0.04 else "COLLAPSE EXCEEDED",
                ]
                for i in range(floors)
            ]
            tbl_fn = table_tools.get("make_markdown_table")
            if tbl_fn:
                tbl_res = tbl_fn(
                    header_json=json.dumps(headers),
                    rows_json=json.dumps(rows_tbl),
                )
                md_text = tbl_res.get("markdown", tbl_res.get("table", ""))
                if md_text:
                    tbl_path = experiment.artifacts_dir / "seismic_report.md"
                    tbl_path.write_text(md_text, encoding="utf-8")
                    artifacts_created.append("seismic_report.md")
        except Exception as exc:
            print(f"Warning: could not generate seismic table: {exc}")

        summary_msg = (
            f"Simulated {floors}-story building under {motion_type} ground excitation ({amplitude_m}m @ {freq_hz} Hz) in {time.time() - _wall0:.1f}s. "
            f"Maximum drift ratio was {max_drift_ratio:.4f} (Status: {'SURVIVED' if survived else 'EXCEEDED COLLAPSE LIMIT'})."
        )

        from ._lab import write_headline
        write_headline(
            experiment.dir,
            title=self.title,
            finding=summary_msg,
            numbers=[
                (f"{max_drift_ratio:.4f}", "Max drift ratio"),
                ("SURVIVED" if survived else "COLLAPSED", "Structural status"),
                (str(floors), "Stories"),
                (f"{amplitude_m:g} m @ {freq_hz:g} Hz", "Ground motion"),
            ],
            workflow=self.id,
        )

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "floors": floors,
            "max_drift_ratio": max_drift_ratio,
            "survived": survived,
            "drift_ratios": drift_ratios,
            "artifacts": artifacts_created,
            "summary": summary_msg,
        }

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_seismic_analysis(
            floors: int = 5,
            floor_mass_kg: float = 200000.0,
            story_height_m: float = 3.5,
            motion_type: str = "sine",
            freq_hz: float = 1.2,
            amplitude_m: float = 0.08,
            duration_s: float = 4.0,
        ) -> str:
            """Simulate multi-story structural response to earthquake ground motion in high-speed MuJoCo physics.

            Evaluates resonant amplification, inter-story drift profiles, and verifies whether the building
            stays below the 0.04 collapse-prevention threshold.

            Args:
                floors: Number of stories in the structure (default: 5).
                floor_mass_kg: Mass of each rigid floor slab in kg (default: 200,000 kg).
                story_height_m: Height of each story in meters (default: 3.5m).
                motion_type: 'sine' (continuous cyclic resonance) or 'pulse' (near-fault fling).
                freq_hz: Frequency of ground motion in Hz (default: 1.2 Hz).
                amplitude_m: Peak ground displacement amplitude in meters (default: 0.08m).
                duration_s: Total excitation duration in seconds (default: 4.0s).
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking SeismicStructuralWorkflow ({floors} floors, {motion_type} @ {freq_hz}Hz)")
            result = wf_self.run(
                ctx,
                floors=floors,
                floor_mass_kg=floor_mass_kg,
                story_height_m=story_height_m,
                motion_type=motion_type,
                freq_hz=freq_hz,
                amplitude_m=amplitude_m,
                duration_s=duration_s,
            )
            return json.dumps(result, indent=2)

        return run_seismic_analysis
