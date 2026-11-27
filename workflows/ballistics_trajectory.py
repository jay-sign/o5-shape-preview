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

    routing = 'Ball, ramp, projectile'   # one line telling the main agent when to pick this workflow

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

        if not (0 < ramp_angle_deg < 90 and ramp_length_m > 0 and ramp_height_m >= 0 and ball_mass_kg > 0
                and ball_radius_m > 0 and friction >= 0 and 0 < duration_s <= 60):
            return {
                "success": False,
                "workflow_id": self.id,
                "summary": "ramp_angle_deg must be in (0, 90), duration_s in (0, 60], and lengths and mass positive.",
                "artifacts": [],
            }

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

        # Place the ball ON the ramp surface, a little inward from the high end (it used to start beyond the end and fall off the back).
        high_end = np.array(ramp_info["high_end"])
        direction = np.array(ramp_info["direction"])
        normal = np.array(ramp_info["normal"])
        start = high_end - direction * min(0.12, ramp_length_m * 0.15) + normal * (ball_radius_m + 0.003)
        ball_name = "test_sphere"
        ball(
            spec,
            name=ball_name,
            pos=start.tolist(),
            radius=ball_radius_m,
            mass=ball_mass_kg,
            friction=(friction, 0.005, 0.0001),
        )

        model = spec.compile()
        data = mujoco.MjData(model)

        t0 = data.time
        wall0 = time.time()
        trajectory_x = []
        trajectory_z = []
        ramp_bid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "launch_ramp")
        ball_bid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, ball_name)
        down = -np.array(ramp_info["direction"][:2])          # the ball rolls toward the ramp's low end
        down = down / (np.linalg.norm(down) or 1.0)
        low_xy = np.array(ramp_info["low_end"][:2])

        def on_ramp() -> bool:
            for i in range(data.ncon):
                c = data.contact[i]
                bodies = {int(model.geom_bodyid[c.geom1]), int(model.geom_bodyid[c.geom2])}
                if bodies == {ramp_bid, ball_bid}:
                    return True
            return False

        was_on_ramp = False
        launched = False
        landed = False
        launch_speed = 0.0
        launch_pos = None
        apex = None                                          # highest point reached AFTER leaving the ramp
        landing_x = None
        landing_xy = (0.0, 0.0)

        while (data.time - t0) < duration_s:
            if ctx.is_cancelled():
                raise AgentCancelled("Trajectory simulation cancelled by user.")

            mujoco.mj_step(model, data)

            pos = body_pos(model, data, ball_name)
            v = speed(model, data, ball_name)

            trajectory_x.append(round(float(pos[0]), 3))
            trajectory_z.append(round(float(pos[2]), 3))

            touching = on_ramp()
            past_end = float(np.dot(np.array(pos[:2]) - low_xy, down)) > 0.0
            if not launched:
                was_on_ramp = was_on_ramp or touching
                # Launch = the ball was on the ramp, is now past its low end, and no longer touches it.
                if was_on_ramp and past_end and not touching:
                    launched = True
                    launch_speed = float(v)
                    launch_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
                    apex = float(pos[2])
            elif not landed:
                apex = max(apex, float(pos[2]))
                if pos[2] <= ball_radius_m + 0.005:
                    landed = True
                    landing_x = float(pos[0])
                    landing_xy = (float(pos[0]), float(pos[1]))

        wall_s = time.time() - wall0
        launch_speed = round(launch_speed, 2)
        max_height = round(apex if apex is not None else 0.0, 2)
        landing_x = round(landing_x, 2) if landing_x is not None else None
        # Range is measured along the ramp's downhill direction from the ramp end, not from the world origin.
        range_m = None
        if landed and launch_pos is not None:
            range_m = round(float(np.hypot(landing_xy[0] - launch_pos[0], landing_xy[1] - launch_pos[1])), 2)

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
            duration_s=round(wall_s, 3),
            metrics={k: v for k, v in {
                "launch_speed_m_s": launch_speed if launched else None,
                "landing_x_m": landing_x,
                "range_from_ramp_end_m": range_m,
                "apex_altitude_m": max_height if launched else None,
                "launched": 1.0 if launched else 0.0,
            }.items() if v is not None},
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
                made = chart_fn(
                    path=chart_rel,
                    title=f"2D Flight Trajectory Profile ({ramp_angle_deg}° Incline)",
                    series_json=json.dumps({"Trajectory (Z vs X)": {"x": sample_x, "y": sample_z}}),
                    x_label="Downrange Distance X (m)",
                    y_label="Altitude Z (m)",
                )
                if isinstance(made, dict) and made.get("ok") is False:
                    print(f"Warning: trajectory chart failed: {made.get('message')}")
                else:
                    artifacts_created.append("trajectory_profile.png")
        except Exception as exc:
            print(f"Warning: could not generate trajectory chart: {exc}")

        # Deliverable 2: Summary Table
        try:
            fmt = lambda v, u: "did not leave the ramp" if not launched else ("n/a" if v is None else f"{v} {u}")
            rows_tbl = [
                ("Ramp incline angle", f"{ramp_angle_deg}°"),
                ("Ramp length", f"{ramp_length_m} m"),
                ("Takeoff speed", fmt(launch_speed, "m/s")),
                ("Apex altitude (after takeoff)", fmt(max_height, "m")),
                ("Range from ramp end", fmt(range_m, "m") if landed or not launched else "did not land within the simulated time"),
            ]
            md = "| Metric | Value |\n| --- | --- |\n" + "\n".join(f"| {k} | {v} |" for k, v in rows_tbl) + "\n"
            (experiment.artifacts_dir / "trajectory_summary.md").write_text(md, encoding="utf-8")
            artifacts_created.append("trajectory_summary.md")
        except Exception as exc:
            print(f"Warning: could not generate trajectory table: {exc}")

        if not launched:
            summary_msg = (f"The ball never left the ramp within {duration_s:g} s of simulated time "
                           f"(angle {ramp_angle_deg}°, friction {friction}): it may be stuck, too slow, or the ramp too short. "
                           f"Simulated in {wall_s:.1f} s.")
        elif not landed:
            summary_msg = (f"Launched at {launch_speed} m/s and reached {max_height} m, but did not land within {duration_s:g} s "
                           f"of simulated time; increase duration_s. Simulated in {wall_s:.1f} s.")
        else:
            summary_msg = (f"Launched at {launch_speed} m/s, apex {max_height} m, landed {range_m} m from the ramp end "
                           f"(simulated in {wall_s:.1f} s).")

        from ._lab import write_headline
        nums = [
            (f"{ramp_angle_deg:g}°", "Ramp angle"),
            (f"{launch_speed} m/s" if launched else "No launch", "Takeoff speed"),
            (f"{range_m} m" if landed else ("In air" if launched else "0 m"), "Range"),
        ]
        if launched and max_height is not None:
            nums.append((f"{max_height} m", "Apex altitude"))
        write_headline(experiment.dir, title=self.title, finding=summary_msg, numbers=nums, workflow=self.id)

        return {
            "success": True,
            "workflow_id": self.id,
            "experiment_id": experiment.id,
            "launched": launched,
            "landed": landed,
            "launch_speed_m_s": launch_speed if launched else None,
            "range_from_ramp_end_m": range_m,
            "apex_altitude_m": max_height if launched else None,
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
            duration_s: float = 3.0,
        ) -> str:
            """Simulate object roll-down, takeoff velocity, and airborne projectile flight in high-speed MuJoCo physics.

            Calculates kinetic energy conversion, launch velocity, apex altitude, and ground landing impact distance.

            Args:
                ramp_angle_deg: Ramp angle of inclination in degrees (default: 30.0°).
                ramp_length_m: Total length of the launch ramp in meters (default: 2.0m).
                ramp_height_m: Height of the ramp bottom takeoff lip above ground (default: 1.0m).
                ball_mass_kg: Mass of the sphere in kg (default: 0.15kg).
                friction: Coulomb friction coefficient on the ramp (default: 0.2).
                duration_s: Simulated time in seconds (default: 3.0).
            """
            print(f"\033[1;35m[WORKFLOW DISPATCH]\033[0m Invoking BallisticsTrajectoryWorkflow ({ramp_angle_deg}°, m={ball_mass_kg}kg)")
            result = wf_self.run(
                ctx,
                ramp_angle_deg=ramp_angle_deg,
                ramp_length_m=ramp_length_m,
                ramp_height_m=ramp_height_m,
                ball_mass_kg=ball_mass_kg,
                friction=friction,
                duration_s=duration_s,
            )
            return json.dumps(result, indent=2)

        return run_ballistics_trajectory
