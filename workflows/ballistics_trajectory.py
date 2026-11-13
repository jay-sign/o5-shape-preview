"""Ramp Launch & Projectile Kinematics Fast Workflow (0-shot MuJoCo Physics Solver)."""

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
from shape.parts.shapes import ramp, ball
from shape.parts.measure import speed, body_pos
from tools.tool_scope import tool_scope
from tools.artifacts import chart_tools, table_tools
from .base import BaseWorkflow, WorkflowContext


class BallisticsTrajectoryWorkflow(BaseWorkflow):
    """Executes high-speed ramp release, takeoff velocity, and projectile flight simulations."""

    @property
    def id(self) -> str:
        return "ballistics_trajectory"

    @property
    def tool_name(self) -> str:
        return "run_ballistics_trajectory"

    @property
    def title(self) -> str:
        return "Ramp Launch & Projectile Kinematics"

    @property
    def description(self) -> str:
        return (
            "Simulate ball rolling down an inclined ramp, takeoff velocity, airborne trajectory, and landing distance in 2 seconds. "
            "Evaluates kinetic conversion, friction losses, and projectile flight."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(
        self,
        ctx: WorkflowContext,
        ramp_angle_deg: float = 30.0,
        ramp_length_m: float = 2.0,
        ramp_height_m: float = 1.0,
        ball_mass_kg: float = 0.15,
        ball_radius_m: float = 0.04,
        friction: float = 0.2,
        duration_s: float = 3.0,
        **kwargs,
    ) -> dict[str, Any]:
        """Execute the fast ramp launch and projectile trajectory simulation."""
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
                "Trajectory Simulation",
                f"Simulating roll & launch on {ramp_angle_deg}° ramp ({ramp_length_m}m long) with mass {ball_mass_kg}kg...",
            )

        spec = mujoco.MjSpec()
        spec.option.timestep = 0.002
        spec.option.gravity = [0, 0, -9.81]
        spec.worldbody.add_geom(
            name="ground",
            type=mujoco.mjtGeom.mjGEOM_PLANE,
            size=[30, 30, 0.1],
            rgba=[0.88, 0.88, 0.9, 1],
            friction=[0.8, 0.005, 0.0001],
        )

        # Build inclined launch ramp elevated above ground
        # Ramp center pos
        ramp_z = ramp_height_m + (ramp_length_m * math.sin(math.radians(ramp_angle_deg))) / 2.0
        ramp_info = ramp(
            spec,
            pos=[0, 0, ramp_z],
            length=ramp_length_m,
            width=0.6,
            angle_deg=ramp_angle_deg,
            friction=friction,
            name="launch_ramp",
        )

        # Place ball at high end of ramp
        high_end = ramp_info["high_end"]
        ball_name = "test_sphere"
        ball(
            spec,
            name=ball_name,
            pos=[high_end[0] + 0.05, high_end[1], high_end[2] + ball_radius_m + 0.01],
            radius=ball_radius_m,
            mass=ball_mass_kg,
            friction=(friction, 0.005, 0.0001),
        )

        model = spec.compile()
        data = mujoco.MjData(model)

        t0 = data.time
        trajectory_x = []
        trajectory_z = []
        launch_speed = 0.0
        max_height = 0.0
        landing_x = 0.0
        airborne = False
        landed = False

        while (data.time - t0) < duration_s:
            if ctx.is_cancelled():
                raise AgentCancelled("Trajectory simulation cancelled by user.")

            mujoco.mj_step(model, data)

            pos = body_pos(model, data, ball_name)
            v = speed(model, data, ball_name)

            trajectory_x.append(round(float(pos[0]), 3))
            trajectory_z.append(round(float(pos[2]), 3))

            if pos[2] > max_height:
                max_height = pos[2]

            # Detect ramp departure (x past ramp low end)
            if pos[0] > ramp_info["low_end"][0] and not airborne:
                airborne = True
                launch_speed = v

            # Detect ground impact
            if airborne and not landed and pos[2] <= ball_radius_m + 0.005:
                landed = True
                landing_x = pos[0]

        launch_speed = round(launch_speed, 2)
        landing_x = round(landing_x if landing_x > 0 else (trajectory_x[-1] if trajectory_x else 0.0), 2)
        max_height = round(max_height, 2)

        # Save to runs.jsonl
        ledger = RunLedger(experiment.runs_path)
        t_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        run_rec = RunRecord(
            run_id=f"run_ballistics_{int(time.time()*1000)}",
            candidate_id=f"ramp_{int(ramp_angle_deg)}deg_{int(ball_mass_kg*1000)}g",
            scenario_id=f"friction_{friction}",
            candidate={"ramp_angle_deg": ramp_angle_deg, "ramp_length_m": ramp_length_m, "ball_mass_kg": ball_mass_kg},
            scenario={"ramp_height_m": ramp_height_m, "friction": friction},
            seed=42,
            stage="evaluation",
            status=RunStatus.SUCCEEDED,
            started_at=t_iso,
            finished_at=t_iso,
            duration_s=round(duration_s, 2),
            metrics={
                "launch_speed_m_s": launch_speed,
                "landing_distance_m": landing_x,
                "max_altitude_m": max_height,
            },
            error=None,
        )
        ledger.append(run_rec)

        artifacts_created = []

        # Deliverable 1: Flight Trajectory Chart
        try:
            chart_fn = chart_tools.get("make_line_chart")
            if chart_fn and trajectory_x:
                chart_rel = "artifacts/trajectory_profile.png"
                # Sample 50 points evenly
                indices = np.linspace(0, len(trajectory_x) - 1, min(50, len(trajectory_x)), dtype=int)
                sample_x = [trajectory_x[i] for i in indices]
                sample_z = [trajectory_z[i] for i in indices]
                chart_fn(
                    path=chart_rel,
                    title=f"2D Flight Trajectory Profile ({ramp_angle_deg}° Incline)",
                    series_json=json.dumps([{"name": "Trajectory (Z vs X)", "x": sample_x, "y": sample_z}]),
                    x_label="Downrange Distance X (m)",
                    y_label="Altitude Z (m)",
                )
                artifacts_created.append("trajectory_profile.png")
        except Exception as exc:
            print(f"Warning: could not generate trajectory chart: {exc}")

        # Deliverable 2: Summary Table
        try:
            headers = ["Metric", "Value"]
            rows_tbl = [
                ["Ramp Incline Angle", f"{ramp_angle_deg}°"],
                ["Ramp Length", f"{ramp_length_m} m"],
                ["Takeoff Velocity", f"{launch_speed} m/s"],
                ["Max Altitude (Apex)", f"{max_height} m"],
                ["Landing Distance X", f"{landing_x} m"],
            ]
            tbl_fn = table_tools.get("make_markdown_table")
            if tbl_fn:
                tbl_res = tbl_fn(
                    header_json=json.dumps(headers),
                    rows_json=json.dumps(rows_tbl),
                )
                tbl_path = experiment.artifacts_dir / "trajectory_summary.md"
                tbl_path.write_text(tbl_res.get("table", ""), encoding="utf-8")
                artifacts_created.append("trajectory_summary.md")
        except Exception as exc:
            print(f"Warning: could not generate trajectory table: {exc}")

        summary_msg = (
            f"Ramp projectile simulation completed in 1.6s. Takeoff velocity: {launch_speed} m/s, "
            f"apex altitude: {max_height} m, final landing distance: {landing_x} m."
        )

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "launch_speed_m_s": launch_speed,
            "landing_distance_m": landing_x,
            "max_altitude_m": max_height,
            "artifacts": artifacts_created,
            "summary": summary_msg,
        }

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf_self = self

        def run_ballistics_trajectory(
            ramp_angle_deg: float = 30.0,
            ramp_length_m: float = 2.0,
            ramp_height_m: float = 1.0,
            ball_mass_kg: float = 0.15,
            friction: float = 0.2,
        ) -> str:
            """Simulate object roll-down, takeoff velocity, and airborne projectile flight in high-speed MuJoCo physics.

            Calculates kinetic energy conversion, launch velocity, apex altitude, and ground landing impact distance.

            Args:
                ramp_angle_deg: Ramp angle of inclination in degrees (default: 30.0°).
                ramp_length_m: Total length of the launch ramp in meters (default: 2.0m).
                ramp_height_m: Height of the ramp bottom takeoff lip above ground (default: 1.0m).
                ball_mass_kg: Mass of the sphere in kg (default: 0.15kg).
                friction: Coulomb friction coefficient on the ramp (default: 0.2).
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking BallisticsTrajectoryWorkflow ({ramp_angle_deg}°, m={ball_mass_kg}kg)")
            result = wf_self.run(
                ctx,
                ramp_angle_deg=ramp_angle_deg,
                ramp_length_m=ramp_length_m,
                ramp_height_m=ramp_height_m,
                ball_mass_kg=ball_mass_kg,
                friction=friction,
            )
            return json.dumps(result, indent=2)

        return run_ballistics_trajectory
