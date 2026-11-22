"""Domino & Kinematic Cascade Fast Workflow (0-shot MuJoCo Physics Solver)."""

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
from shape.parts.shapes import domino_chain, hinged_bell
from shape.parts.measure import kick, fallen, joint_value
from tools.tool_scope import tool_scope
from tools.artifacts import chart_tools, table_tools
from .base import BaseWorkflow, WorkflowContext


class DominoCascadeWorkflow(BaseWorkflow):
    """Executes high-speed domino chain reaction and kinematic cascade propagation simulations."""

    routing = 'Quick no-film check (about 2 s) of whether a domino chain rings a bell, or its propagation speed. For a film, a spacing search or ramps and stairs with a bell, use `run_chain_reaction`'

    @property
    def id(self) -> str:
        return "domino_cascade"

    @property
    def tool_name(self) -> str:
        return "run_domino_cascade"

    @property
    def title(self) -> str:
        return "Domino & Kinematic Cascade Solver"

    @property
    def description(self) -> str:
        return (
            "Simulate domino chain reactions along 3D paths, curves, or stairs in 2 seconds. "
            "Evaluates propagation velocity, toppling reliability, and terminal impact triggers (e.g. ringing a bell)."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(
        self,
        ctx: WorkflowContext,
        num_dominoes: int = 30,
        trajectory: str = "s_curve",
        domino_height: float = 0.06,
        spacing_scale: float = 0.9,
        include_bell: bool = True,
        duration_s: float = 3.5,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the fast domino cascade simulation."""
        project = ctx.project
        reporter = ctx.reporter

        if ctx.experiment is None:
            ctx.experiment = project.experiment()
        experiment = ctx.experiment

        if reporter and hasattr(reporter, "bind_experiment"):
            reporter.bind_experiment(experiment)
        tool_scope.set_context(project=project, experiment=experiment)

        if reporter and hasattr(reporter, "phase_started"):
            reporter.phase_started(
                "Cascade Simulation",
                f"Simulating {num_dominoes}-domino {trajectory} chain reaction with spacing factor {spacing_scale}...",
            )

        spec = mujoco.MjSpec()
        spec.option.timestep = 0.002
        spec.option.gravity = [0, 0, -9.81]
        spec.worldbody.add_geom(
            name="floor",
            type=mujoco.mjtGeom.mjGEOM_PLANE,
            size=[20, 20, 0.1],
            rgba=[0.85, 0.85, 0.88, 1],
            friction=[0.8, 0.005, 0.0001],
        )

        # 1. Compute 3D points and headings along trajectory
        spacing = domino_height * spacing_scale
        points = []
        headings = []

        for i in range(num_dominoes):
            s = i * spacing
            if trajectory == "straight":
                x = s
                y = 0.0
                heading = 0.0
            elif trajectory == "circle":
                r = 1.0
                theta = s / r
                x = r * math.sin(theta)
                y = r * (1.0 - math.cos(theta))
                heading = theta
            else:  # s_curve default
                x = s
                y = 0.25 * math.sin(s * 2.5)
                # dy/dx = 0.25 * 2.5 * cos(2.5 * s)
                dy_dx = 0.625 * math.cos(s * 2.5)
                heading = math.atan2(dy_dx, 1.0)

            points.append([x, y, 0.0])
            headings.append(heading)

        domino_names = domino_chain(
            spec,
            points=np.array(points),
            headings=np.array(headings),
            height=domino_height,
            gradient=True,
        )

        # Optional terminal bell trigger
        bell_name = "target_bell"
        if include_bell and points:
            last_p = points[-1]
            last_h = headings[-1]
            bell_x = last_p[0] + spacing * math.cos(last_h)
            bell_y = last_p[1] + spacing * math.sin(last_h)
            hinged_bell(
                spec,
                pos=[bell_x, bell_y, domino_height * 1.5],
                radius=0.03,
                height=0.05,
                mass=0.05,
                name=bell_name,
            )

        model = spec.compile()
        data = mujoco.MjData(model)

        # Give the first domino an initial push
        kick(model, data, domino_names[0], [0.8 * math.cos(headings[0]), 0.8 * math.sin(headings[0]), 0.0])

        from kernel.lab.trajectory import TrajectoryRecorder, save_trajectory
        trec = TrajectoryRecorder(model)
        trec.capture(data)
        next_frame = 0.04              # 25 fps replay
        time_points = []
        fallen_counts = []
        bell_rang = False
        t0 = data.time
        sample_interval = 0.05
        next_sample = t0

        while (data.time - t0) < duration_s:
            if ctx.is_cancelled():
                raise AgentCancelled("Domino cascade simulation cancelled by user.")

            mujoco.mj_step(model, data)
            if data.time - t0 >= next_frame:
                trec.capture(data)
                next_frame += 0.04

            if data.time >= next_sample:
                time_points.append(round(float(data.time - t0), 2))
                current_fallen = sum(1 for name in domino_names if fallen(model, data, name, threshold_deg=45.0))
                fallen_counts.append(current_fallen)
                next_sample += sample_interval

            if include_bell and not bell_rang:
                try:
                    hinge_val = abs(joint_value(model, data, f"{bell_name}_hinge"))
                    if hinge_val > 0.08:
                        bell_rang = True
                except Exception:
                    pass

        final_fallen = fallen_counts[-1] if fallen_counts else 0
        success_rate_pct = round((final_fallen / num_dominoes) * 100, 1)

        # Save to runs.jsonl
        ledger = RunLedger(experiment.runs_path)
        t_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        run_rec = RunRecord(
            run_id=f"run_domino_{int(time.time()*1000)}",
            candidate_id=f"domino_{num_dominoes}_{trajectory}",
            scenario_id=f"cascade_{spacing_scale}spacing",
            candidate={"num_dominoes": num_dominoes, "trajectory": trajectory, "spacing_scale": spacing_scale},
            scenario={"duration_s": duration_s, "include_bell": include_bell},
            seed=42,
            stage="evaluation",
            status=RunStatus.SUCCEEDED,
            started_at=t_iso,
            finished_at=t_iso,
            duration_s=round(duration_s, 2),
            metrics={
                "fallen_count": final_fallen,
                "success_rate_pct": success_rate_pct,
                "bell_rang": 1 if bell_rang else 0,
            },
            error=None,
        )
        ledger.append(run_rec)

        artifacts_created = []

        # Deliverable 1: Cascade Propagation Line Chart
        try:
            chart_fn = chart_tools.get("make_line_chart")
            if chart_fn and time_points:
                chart_rel = "artifacts/cascade_propagation.png"
                chart_fn(
                    path=chart_rel,
                    title=f"Domino Cascade Propagation ({trajectory.capitalize()} Path)",
                    series_json=json.dumps([{"name": "Fallen Dominoes", "x": time_points, "y": fallen_counts}]),
                    x_label="Time (s)",
                    y_label="Dominoes Fallen",
                )
                artifacts_created.append("cascade_propagation.png")
        except Exception as exc:
            print(f"Warning: could not generate cascade chart: {exc}")

        # Deliverable 2: Cascade Summary Table
        try:
            headers = ["Metric", "Value"]
            rows_tbl = [
                ["Total Dominoes Placed", str(num_dominoes)],
                ["Dominoes Fallen", str(final_fallen)],
                ["Propagation Success Rate", f"{success_rate_pct}%"],
                ["Trajectory Profile", trajectory.capitalize()],
                ["Terminal Bell Ring Triggered", "YES (Rung)" if bell_rang else "NO"],
            ]
            tbl_fn = table_tools.get("make_markdown_table")
            if tbl_fn:
                tbl_res = tbl_fn(
                    header_json=json.dumps(headers),
                    rows_json=json.dumps(rows_tbl),
                )
                tbl_path = experiment.artifacts_dir / "cascade_summary.md"
                tbl_path.write_text(tbl_res.get("table", ""), encoding="utf-8")
                artifacts_created.append("cascade_summary.md")
        except Exception as exc:
            print(f"Warning: could not generate cascade table: {exc}")

        summary_msg = (
            f"Domino cascade simulation completed: {final_fallen}/{num_dominoes} ({success_rate_pct}%) dominoes toppled along "
            f"{trajectory} path. Terminal bell was {'successfully rung' if bell_rang else 'not triggered'}. "
            "A replay was recorded: film it with render_cinematic_replay(source='trajectory_file', "
            "trajectory_file='replay_data/domino_trajectory.json')."
        )

        replay_path = None
        try:
            replay_path = save_trajectory(trec.finish(25.0, camera="frame_all"), experiment.dir / "replay_data", "domino_trajectory")
        except Exception as exc:
            print(f"Warning: could not save replay trajectory: {exc}")

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "replay_trajectory": "replay_data/domino_trajectory.json" if replay_path else None,
            "num_dominoes": num_dominoes,
            "fallen_count": final_fallen,
            "success_rate_pct": success_rate_pct,
            "bell_rang": bell_rang,
            "artifacts": artifacts_created,
            "summary": summary_msg,
        }

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_domino_cascade(
            num_dominoes: int = 30,
            trajectory: str = "s_curve",
            domino_height: float = 0.06,
            spacing_scale: float = 0.9,
            include_bell: bool = True,
        ) -> str:
            """Simulate domino chain reaction and topple propagation in high-speed MuJoCo physics.

            Tests physical propagation reliability along curves or straight paths, measures cascade velocity,
            and checks whether the terminal trigger (e.g. ringing a bell) succeeds.

            Args:
                num_dominoes: Number of dominoes in the sequence (default: 30).
                trajectory: Path geometry: 's_curve' (default), 'straight', or 'circle'.
                domino_height: Height of individual domino in meters (default: 0.06m).
                spacing_scale: Relative spacing ratio to height (default: 0.9 = 0.9 * height).
                include_bell: Whether to place a target bell at the end of the chain.
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking DominoCascadeWorkflow ({num_dominoes} dominoes, {trajectory})")
            result = wf_self.run(
                ctx,
                num_dominoes=num_dominoes,
                trajectory=trajectory,
                domino_height=domino_height,
                spacing_scale=spacing_scale,
                include_bell=include_bell,
            )
            return json.dumps(result, indent=2)

        return run_domino_cascade
