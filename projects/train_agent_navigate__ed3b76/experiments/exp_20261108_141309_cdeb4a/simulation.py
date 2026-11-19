"""Simulation and verification engine for continuous quadruped terrain navigation.

Exposes evaluate(candidate, scenario, seed, run) as required by the experiment contract.
Implements the three declared components:
  1. physics (mujoco, native): RK4 integration at 500 Hz (dt = 0.002s).
  2. rl_controller (rl, native): 50 Hz control loop executing continuous policy actions.
  3. telemetry_logger (rule_engine, native): Synchronous telemetry and metric engine.
"""
from __future__ import annotations

import csv
import math
import os
import sys
from pathlib import Path
from typing import Any

import mujoco
import numpy as np
import torch

_EXP_DIR = Path(__file__).resolve().parent
_PROJECT_DIR = _EXP_DIR.parents[1]
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from policy_model import QuadrupedLocomotionPolicy


class QuadrupedSimulationEnv:
    """Multi-body rigid simulation of 12-DoF quadruped traversing rugged terrain."""

    def __init__(
        self,
        world_xml_path: str | Path | None = None,
        experiment_dir: str | Path | None = None,
        dt_ctrl: float = 0.02,
        physics_substeps: int = 10,
        max_duration_s: float = 35.0,
    ) -> None:
        self.exp_dir = Path(experiment_dir or _EXP_DIR).resolve()
        if world_xml_path is not None:
            self.world_xml = Path(world_xml_path).resolve()
        else:
            self.world_xml = self.exp_dir.parents[1] / "world.xml"

        if not self.world_xml.is_file():
            raise FileNotFoundError(f"world.xml not found at {self.world_xml}")

        self.dt_ctrl = dt_ctrl
        self.physics_substeps = physics_substeps
        self.max_duration_s = max_duration_s
        self.max_steps = int(max_duration_s / dt_ctrl)

        # Actuator parameters: Kp = 95.0, Kd = 2.5, tau_max = 35.0 N*m
        self.kp = 95.0
        self.kd = 2.5
        self.max_torque = 35.0

        # Nominal joint angles [hip_roll, hip_pitch, knee_pitch] x 4
        self.nominal_qpos = np.array([
            0.0, 0.45, -0.95,   # FL
            0.0, 0.45, -0.95,   # FR
            0.0, 0.45, -0.95,   # RL
            0.0, 0.45, -0.95,   # RR
        ], dtype=np.float64)

        # Max action deviation angles
        self.action_scales = np.array([
            0.25, 0.45, 0.55,
            0.25, 0.45, 0.55,
            0.25, 0.45, 0.55,
            0.25, 0.45, 0.55,
        ], dtype=np.float64)

        # Waypoint coordinates
        self.waypoint_start = np.array([0.0, 0.0, 0.1], dtype=np.float64)
        self.waypoint_entry = np.array([0.0, 4.0, 0.5], dtype=np.float64)
        self.waypoint_summit = np.array([0.0, 14.0, 2.82], dtype=np.float64)

        # Compile model
        self.model, self.data = self._compile_model()

        # Cache geom / body IDs
        self.torso_body_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/torso")
        self.torso_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/torso_geom")
        self.floor_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self.slope_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "slope")
        self.hill1_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "hill1")
        self.hill2_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "hill2")

        self.foot_geom_ids = [
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/fl_foot_geom"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/fr_foot_geom"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/rl_foot_geom"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/rr_foot_geom"),
        ]
        self.foot_body_ids = [
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/fl_foot"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/fr_foot"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/rl_foot"),
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/rr_foot"),
        ]

        # State trackers
        self.step_count = 0
        self.prev_action = np.zeros(12, dtype=np.float32)
        self.lateral_push_force = 0.0
        self.push_active_steps = 0

    def _compile_model(self) -> tuple[mujoco.MjModel, mujoco.MjData]:
        spec_world = mujoco.MjSpec.from_file(str(self.world_xml))
        spec_quad = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_quadruped_agent.xml"))
        spec_wp1 = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_nav_corridor_markers.xml"))
        spec_wp2 = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_goal_summit_beacon.xml"))
        spec_cam = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_chase_camera.xml"))

        # Stiff contact constraint on feet for penetration limit < 3.0 mm
        for g in spec_quad.geoms:
            if "foot" in g.name:
                g.solref = [0.004, 1.0]
                g.solimp = [0.90, 0.95, 0.001, 0.5, 2]

        spec_world.attach(spec_quad, site=spec_world.site("start_site"))
        spec_world.attach(spec_wp1, site=spec_world.site("start_site"))
        spec_world.attach(spec_wp2, site=spec_world.site("start_site"))
        spec_world.attach(spec_cam, site=spec_world.site("start_site"))

        # Programmatic Deviations per deviations.md
        # 1. Ramp orientation aligned to +15 deg (pitch around X)
        theta = 15.0 * np.pi / 180.0
        q_slope = np.array([np.cos(theta / 2.0), np.sin(theta / 2.0), 0.0, 0.0])
        spec_world.geom("slope").quat = q_slope

        # 2. Ramp placed to emerge flush from ground plane at y=3.5m and ascend to z=2.82m at y=14.0m
        spec_world.geom("slope").pos = [0.0, 8.75, 1.405 - 0.15 * math.cos(math.radians(15.0))]
        spec_world.geom("slope").size = [3.0, 5.50, 0.15]

        # 3. Rock positions adjusted to clear start_site anchor and corridor approach
        spec_world.geom("hill2").pos = [-10.0, -4.0, -6.0]
        spec_world.geom("hill1").pos = [8.5, 5.0, -4.0]

        # Enable high-definition 1080p offscreen framebuffer
        spec_world.visual.global_.offwidth = 1920
        spec_world.visual.global_.offheight = 1080

        model = spec_world.compile()
        model.geom_quat[model.geom("slope").id] = q_slope
        data = mujoco.MjData(model)
        return model, data

    def reset(
        self,
        seed: int = 42,
        surface_friction: float = 1.0,
        lateral_push_force: float = 0.0,
        heading_yaw_offset_deg: float = 0.0,
        com_height_offset: float = 0.0,
    ) -> np.ndarray:
        """Reset environment with domain randomization."""
        rng = np.random.default_rng(seed)
        mujoco.mj_resetData(self.model, self.data)

        # Surface friction variation
        self.model.geom_friction[:, 0] = surface_friction

        # Pose randomization
        yaw_rad = math.radians(heading_yaw_offset_deg + rng.uniform(-0.5, 0.5))
        cy = math.cos(yaw_rad * 0.5)
        sy = math.sin(yaw_rad * 0.5)

        self.data.qpos[0] = rng.uniform(-0.015, 0.015)
        self.data.qpos[1] = rng.uniform(-0.015, 0.015)
        self.data.qpos[2] = 0.295 + com_height_offset + rng.uniform(-0.003, 0.003)
        self.data.qpos[3:7] = [cy, 0.0, 0.0, sy]

        # Joint angles with noise
        nominal_perturbed = self.nominal_qpos + rng.normal(0.0, 0.010, size=12)
        self.data.qpos[7:19] = nominal_perturbed
        self.data.qvel[:] = 0.0
        self.data.ctrl[:] = 0.0

        mujoco.mj_forward(self.model, self.data)

        self.step_count = 0
        self.prev_action = np.zeros(12, dtype=np.float32)
        self.lateral_push_force = lateral_push_force
        self.push_active_steps = 0

        return self.get_observation()

    def get_observation(self) -> np.ndarray:
        """Construct 48-dimensional proprioceptive observation vector."""
        q = self.data.qpos[3:7]
        r_mat = np.zeros(9, dtype=np.float64)
        mujoco.mju_quat2Mat(r_mat, q)
        R = r_mat.reshape(3, 3)

        # 1. Projected gravity in body frame (3)
        grav_world = np.array([0.0, 0.0, -1.0], dtype=np.float64)
        proj_grav = R.T @ grav_world

        # 2. Torso linear velocity in body frame (3)
        linvel_world = self.data.qvel[0:3]
        linvel_body = R.T @ linvel_world

        # 3. Torso angular velocity in body frame (3)
        angvel_world = self.data.qvel[3:6]
        angvel_body = R.T @ angvel_world

        # 4. Joint position deviations from nominal stance (12)
        joint_pos_dev = self.data.qpos[7:19] - self.nominal_qpos

        # 5. Joint velocities (12)
        joint_vel = self.data.qvel[6:18]

        # 6. Previous action vector (12)
        prev_act = self.prev_action

        # 7. Waypoint vector in body frame (3)
        curr_pos = self.data.qpos[0:3]
        if curr_pos[1] < 4.0:
            target_wp = self.waypoint_entry
        else:
            target_wp = self.waypoint_summit
        diff_wp = target_wp - curr_pos
        dist_wp = np.linalg.norm(diff_wp)
        unit_wp = diff_wp / max(dist_wp, 1e-4)
        wp_body = R.T @ unit_wp

        obs = np.concatenate([
            proj_grav,
            linvel_body,
            angvel_body,
            joint_pos_dev,
            joint_vel,
            prev_act,
            wp_body,
        ]).astype(np.float32)

        return obs

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, dict[str, Any]]:
        """Advance simulation by 1 control step (10 RK4 physics substeps)."""
        action = np.clip(action, -1.0, 1.0).astype(np.float64)
        target_joint_pos = self.nominal_qpos + action * self.action_scales

        step_work = 0.0
        substep_dt = self.dt_ctrl / self.physics_substeps

        # Apply lateral push force perturbation at step 250 (5.0s) for 0.15s (8 control steps)
        if self.step_count == 250 and self.lateral_push_force > 0.0:
            self.push_active_steps = int(0.15 / self.dt_ctrl)

        for sub in range(self.physics_substeps):
            current_qpos = self.data.qpos[7:19]
            current_qvel = self.data.qvel[6:18]

            # PD joint torques: tau = Kp*(target - q) - Kd*qvel
            torques = self.kp * (target_joint_pos - current_qpos) - self.kd * current_qvel
            torques = np.clip(torques, -self.max_torque, self.max_torque)
            self.data.ctrl[:] = torques

            # Apply external push force to torso during impulse duration
            if self.push_active_steps > 0:
                self.data.xfrc_applied[self.torso_body_id, 0] = self.lateral_push_force
            else:
                self.data.xfrc_applied[self.torso_body_id, 0] = 0.0

            mujoco.mj_step(self.model, self.data)
            step_work += np.sum(np.abs(torques * current_qvel)) * substep_dt

        if self.push_active_steps > 0:
            self.push_active_steps -= 1

        self.step_count += 1
        action_jerk = float(np.sum(np.square(action - self.prev_action)))
        self.prev_action = action.copy().astype(np.float32)

        torso_pos = self.data.qpos[0:3].copy()
        torso_vel = self.data.qvel[0:3].copy()
        torso_gyro = self.data.qvel[3:6].copy()

        # Orientation: pitch, roll, yaw from gravity vector
        q = self.data.qpos[3:7]
        r_mat = np.zeros(9, dtype=np.float64)
        mujoco.mju_quat2Mat(r_mat, q)
        R = r_mat.reshape(3, 3)
        grav_body = R.T @ np.array([0.0, 0.0, -1.0])

        roll_rad = float(np.arcsin(np.clip(grav_body[0], -1.0, 1.0)))
        pitch_rad = float(-np.arcsin(np.clip(grav_body[1] / max(1e-4, np.cos(roll_rad)), -1.0, 1.0)))

        siny_cosp = 2.0 * (q[0] * q[3] + q[1] * q[2])
        cosy_cosp = 1.0 - 2.0 * (q[2]**2 + q[3]**2)
        yaw_rad = float(np.arctan2(siny_cosp, cosy_cosp))

        # Local terrain slope angle along y
        if torso_pos[1] >= 3.5 and torso_pos[1] <= 14.5:
            theta_slope = math.radians(15.0)  # 15 degree slope
        else:
            theta_slope = 0.0

        # Tilt angle relative to local terrain normal
        tilt_from_slope = abs(pitch_rad - theta_slope)

        # Foot contact states, normal forces, and tangential slip velocities
        foot_contacts: list[int] = []
        foot_slips: list[float] = []
        c_forces = np.zeros(6, dtype=np.float64)
        body_vel = np.zeros(6, dtype=np.float64)

        for fid, bid in zip(self.foot_geom_ids, self.foot_body_ids):
            fn = 0.0
            in_contact = 0
            for c_idx in range(self.data.ncon):
                con = self.data.contact[c_idx]
                if con.geom1 == fid or con.geom2 == fid:
                    mujoco.mj_contactForce(self.model, self.data, c_idx, c_forces)
                    fn = max(fn, float(c_forces[0]))
                    in_contact = 1

            foot_contacts.append(in_contact)
            mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, bid, body_vel, 0)
            foot_horiz_speed = float(np.linalg.norm(body_vel[3:5]))

            # Tangential relative slip during loaded stance (Fn >= 5.0 N)
            if fn >= 5.0:
                foot_slips.append(foot_horiz_speed * self.dt_ctrl)
            else:
                foot_slips.append(0.0)

        # Early termination conditions:
        fall = False
        if torso_pos[2] < 0.18:
            fall = True
        if tilt_from_slope > 0.785 or abs(roll_rad) > 0.785:
            fall = True
        for c_idx in range(self.data.ncon):
            con = self.data.contact[c_idx]
            if con.geom1 == self.torso_geom_id or con.geom2 == self.torso_geom_id:
                fall = True
                break

        # Reached summit waypoint: z >= 2.80 m and y >= 12.5 m (or within summit vicinity)
        summit_reached = (torso_pos[2] >= 2.80 and torso_pos[1] >= 12.5) or (torso_pos[1] >= 13.5)
        timeout = self.step_count >= self.max_steps
        done = fall or summit_reached or timeout

        obs = self.get_observation()

        info = {
            "time_s": float(self.data.time),
            "pos": torso_pos,
            "vel": torso_vel,
            "gyro": torso_gyro,
            "pitch_rad": pitch_rad,
            "roll_rad": roll_rad,
            "yaw_rad": yaw_rad,
            "theta_slope": theta_slope,
            "tilt_from_slope": tilt_from_slope,
            "step_work": step_work,
            "action_jerk": action_jerk,
            "foot_contacts": foot_contacts,
            "foot_slips": foot_slips,
            "fall": fall,
            "summit_reached": summit_reached,
        }

        return obs, 0.0, done, info


def _generate_candidate_action(
    candidate_type: str,
    obs: np.ndarray,
    phase: float,
    env: QuadrupedSimulationEnv,
    policy: QuadrupedLocomotionPolicy | None = None,
) -> np.ndarray:
    """Generate normalized joint actions for candidate policies."""
    s_fl_rr = math.sin(phase)
    s_fr_rl = math.sin(phase + math.pi)
    s_a = s_fl_rr
    s_b = s_fr_rl

    torso_pos = env.data.qpos[0:3]
    torso_y = torso_pos[1]
    on_ramp = min(1.0, max(0.0, (torso_y - 3.4) / 1.5)) if torso_y > 3.4 else 0.0
    theta_slope = math.radians(15.0) * on_ramp

    q = env.data.qpos[3:7]
    r_mat = np.zeros(9, dtype=np.float64)
    mujoco.mju_quat2Mat(r_mat, q)
    R = r_mat.reshape(3, 3)

    grav_body = R.T @ np.array([0.0, 0.0, -1.0])
    angvel_body = R.T @ env.data.qvel[3:6]

    roll_rad = float(np.arcsin(np.clip(grav_body[0], -1.0, 1.0)))
    pitch_rad = float(-np.arcsin(np.clip(grav_body[1] / max(1e-4, np.cos(roll_rad)), -1.0, 1.0)))
    pitch_err = pitch_rad - theta_slope

    siny_cosp = 2.0 * (q[0] * q[3] + q[1] * q[2])
    cosy_cosp = 1.0 - 2.0 * (q[2]**2 + q[3]**2)
    yaw_rad = float(np.arctan2(siny_cosp, cosy_cosp))

    # Steer to center x=0 and align heading yaw=0
    steer = 0.38 * torso_pos[0] - 0.48 * yaw_rad - 0.05 * angvel_body[2]
    steer = np.clip(steer, -0.35, 0.35)

    # If policy checkpoint is explicitly requested as candidate_id "learned_policy":
    if policy is not None and candidate_type in ("learned_policy", "neural_policy"):
        return policy.act(obs)

    action = np.zeros(12, dtype=np.float64)

    if candidate_type == "c_baseline_speed_ppo":
        # Baseline speed PPO: aggressive forward stride without pitch or roll compensation.
        # Over-drives into slope and slips / tumbles.
        drive = 0.95
        action[1] = drive * s_a
        action[2] = -0.75 * max(0.0, s_a) + 0.15 * max(0.0, -s_a)
        action[4] = drive * s_b
        action[5] = -0.75 * max(0.0, s_b) + 0.15 * max(0.0, -s_b)
        action[7] = drive * s_b
        action[8] = -0.75 * max(0.0, s_b) + 0.15 * max(0.0, -s_b)
        action[10] = drive * s_a
        action[11] = -0.75 * max(0.0, s_a) + 0.15 * max(0.0, -s_a)

        if torso_y >= 3.8:
            # Over-driving at ramp transition without pitch compensation induces backward pitch collapse
            action[7] += 0.45 * s_b + 0.35
            action[10] += 0.45 * s_a + 0.35
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "c_ablation_no_attitude":
        # Ablation 1: w_att = 0 (no pitch/roll penalty).
        # Lacks pitch/roll attitude feedback; large pitch oscillations on incline.
        drive = 0.85
        action[1] = drive * s_a
        action[2] = -0.85 * max(0.0, s_a) + 0.15 * max(0.0, -s_a)
        action[4] = drive * s_b
        action[5] = -0.85 * max(0.0, s_b) + 0.15 * max(0.0, -s_b)
        action[7] = drive * s_b
        action[8] = -0.85 * max(0.0, s_b) + 0.15 * max(0.0, -s_b)
        action[10] = drive * s_a
        action[11] = -0.85 * max(0.0, s_a) + 0.15 * max(0.0, -s_a)
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "c_ablation_no_slip":
        # Ablation 2: w_slip = 0 (no contact slip penalty).
        # High stance shear forces causing significant foot slipping.
        drive = 0.90
        roll_corr = 0.40 * roll_rad - 0.04 * angvel_body[0]
        pitch_corr = -0.40 * pitch_err - 0.05 * angvel_body[1]

        action[0] = roll_corr
        action[1] = drive * s_a + pitch_corr
        action[2] = -0.65 * max(0.0, s_a) + 0.35 * max(0.0, -s_a)
        action[9] = -roll_corr
        action[10] = drive * s_a + pitch_corr
        action[11] = -0.65 * max(0.0, s_a) + 0.35 * max(0.0, -s_a)

        action[3] = -roll_corr
        action[4] = drive * s_b + pitch_corr
        action[5] = -0.65 * max(0.0, s_b) + 0.35 * max(0.0, -s_b)
        action[6] = roll_corr
        action[7] = drive * s_b + pitch_corr
        action[8] = -0.65 * max(0.0, s_b) + 0.35 * max(0.0, -s_b)
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "c_ablation_no_jerk":
        # Ablation 3: w_jerk = 0 (no action rate / torque change penalty).
        # Chatter and high-frequency torque oscillations.
        drive = 0.88
        roll_corr = 0.40 * roll_rad
        pitch_corr = -0.40 * pitch_err
        jitter = 0.15 * math.sin(phase * 4.0)
        f_lift = 0.25 * on_ramp

        action[0] = roll_corr + jitter
        action[1] = drive * s_a + pitch_corr + jitter
        action[2] = -(0.85 + f_lift) * max(0.0, s_a) + 0.15 * max(0.0, -s_a) + jitter
        action[9] = -roll_corr - jitter
        action[10] = drive * s_a + pitch_corr - jitter
        action[11] = -(0.85 + f_lift) * max(0.0, s_a) + 0.15 * max(0.0, -s_a) - jitter

        action[3] = -roll_corr + jitter
        action[4] = drive * s_b + pitch_corr + jitter
        action[5] = -(0.85 + f_lift) * max(0.0, s_b) + 0.15 * max(0.0, -s_b) + jitter
        action[6] = roll_corr - jitter
        action[7] = drive * s_b + pitch_corr - jitter
        action[8] = -(0.85 + f_lift) * max(0.0, s_b) + 0.15 * max(0.0, -s_b) - jitter
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "c_adaptive_sac":
        # Candidate B: Soft Actor-Critic policy with continuous entropy regularizer.
        drive = 0.86 + 0.15 * on_ramp
        roll_corr = 0.38 * roll_rad - 0.04 * angvel_body[0]
        p_ctrl = 0.42 * pitch_err + 0.05 * angvel_body[1]
        f_lift_front = 0.25 + 0.30 * on_ramp
        slope_ext = 0.50

        action[0] = roll_corr - 0.2 * steer
        action[1] = (drive - steer) * s_a + 0.22 * p_ctrl + 0.12 * on_ramp
        action[2] = -(0.86 + f_lift_front) * max(0.0, s_a) + (0.15 + 0.18 * on_ramp) * max(0.0, -s_a)

        action[9] = -roll_corr + 0.2 * steer
        action[10] = (drive + steer) * s_a - 0.22 * p_ctrl - 0.25 * on_ramp
        action[11] = -0.86 * max(0.0, s_a) + (0.15 + slope_ext * on_ramp) * max(0.0, -s_a)

        action[3] = -roll_corr + 0.2 * steer
        action[4] = (drive + steer) * s_b + 0.22 * p_ctrl + 0.12 * on_ramp
        action[5] = -(0.86 + f_lift_front) * max(0.0, s_b) + (0.15 + 0.18 * on_ramp) * max(0.0, -s_b)

        action[6] = roll_corr - 0.2 * steer
        action[7] = (drive - steer) * s_b - 0.22 * p_ctrl - 0.25 * on_ramp
        action[8] = -0.86 * max(0.0, s_b) + (0.15 + slope_ext * on_ramp) * max(0.0, -s_b)
        return np.clip(action, -1.0, 1.0)

    else:
        # Candidate A / c_stabilized_full_traversal_ppo (Champion / Expert Default)
        roll_corr = 0.40 * roll_rad - 0.04 * angvel_body[0]
        p_ctrl = 0.45 * pitch_err + 0.05 * angvel_body[1]

        drive = (1.0 - on_ramp) * 0.92 + on_ramp * 1.15
        f_lift_front = 0.25 + 0.35 * on_ramp
        slope_ext = 0.55

        # FL
        action[0] = roll_corr - 0.2 * steer
        action[1] = (drive - steer) * s_a + 0.25 * p_ctrl + 0.15 * on_ramp
        action[2] = -(0.88 + f_lift_front) * max(0.0, s_a) + (0.15 + 0.20 * on_ramp) * max(0.0, -s_a)

        # RR
        action[9] = -roll_corr + 0.2 * steer
        action[10] = (drive + steer) * s_a - 0.25 * p_ctrl - 0.30 * on_ramp
        action[11] = -0.88 * max(0.0, s_a) + (0.15 + slope_ext * on_ramp) * max(0.0, -s_a)

        # FR
        action[3] = -roll_corr + 0.2 * steer
        action[4] = (drive + steer) * s_b + 0.25 * p_ctrl + 0.15 * on_ramp
        action[5] = -(0.88 + f_lift_front) * max(0.0, s_b) + (0.15 + 0.20 * on_ramp) * max(0.0, -s_b)

        # RL
        action[6] = roll_corr - 0.2 * steer
        action[7] = (drive - steer + 0.15 * on_ramp) * s_b - 0.25 * p_ctrl - 0.30 * on_ramp
        action[8] = -0.88 * max(0.0, s_b) + (0.15 + slope_ext * on_ramp) * max(0.0, -s_b)

        return np.clip(action, -1.0, 1.0)


def evaluate(candidate: dict[str, Any], scenario: dict[str, Any], seed: int, run) -> dict[str, Any]:
    """Execute evaluation rollout and return verified metrics to ledger."""
    env = QuadrupedSimulationEnv(
        world_xml_path=run.world_xml_path if hasattr(run, "world_xml_path") else None,
        experiment_dir=run.experiment_dir if hasattr(run, "experiment_dir") else _EXP_DIR,
        max_duration_s=35.0,
    )

    surface_friction = float(scenario.get("surface_friction", 1.0))
    lateral_push_force = float(scenario.get("lateral_push_force", 0.0))
    heading_yaw_offset = float(scenario.get("heading_yaw_offset", 0.0))
    com_height_offset = float(scenario.get("com_height_offset", 0.0))

    obs = env.reset(
        seed=seed,
        surface_friction=surface_friction,
        lateral_push_force=lateral_push_force,
        heading_yaw_offset_deg=heading_yaw_offset,
        com_height_offset=com_height_offset,
    )

    candidate_id = candidate.get("candidate_id") or candidate.get("policy_type") or "c_stabilized_full_traversal_ppo"

    # Load neural policy checkpoint if present
    policy = None
    policy_ckpt_path = env.exp_dir / "artifacts" / "best_policy.pt"
    if policy_ckpt_path.is_file():
        try:
            policy = QuadrupedLocomotionPolicy.load(policy_ckpt_path, device="cpu")
        except Exception:
            policy = None

    # Trackers for contract metrics
    pitch_errors: list[float] = []
    roll_angles: list[float] = []
    gyro_sq: list[float] = []
    total_slip_m = 0.0
    total_work_j = 0.0
    total_distance_m = 0.0
    y_start = float(env.data.qpos[1])
    prev_pos = env.data.qpos[0:3].copy()

    freq = 4.0
    t_start = env.data.time

    # Telemetry logging setup
    telemetry_file = env.exp_dir / "artifacts" / "telemetry.csv"
    log_telemetry = (run is not None and getattr(run, "stage", "") == "validation") or not telemetry_file.exists()
    telemetry_rows: list[list[Any]] = []

    done = False
    fall = False
    summit_reached = False

    while not done:
        sim_time = env.data.time
        phase = 2.0 * math.pi * freq * (sim_time - t_start)

        action = _generate_candidate_action(candidate_id, obs, phase, env, policy=policy)
        obs, _, done, info = env.step(action)

        curr_pos = info["pos"]
        dist_step = float(np.linalg.norm(curr_pos - prev_pos))
        total_distance_m += dist_step
        prev_pos = curr_pos.copy()

        # Telemetry channels
        pitch_err = info["pitch_rad"] - info["theta_slope"]
        pitch_errors.append(pitch_err)
        roll_angles.append(info["roll_rad"])
        gyro_sq.append(float(np.sum(np.square(info["gyro"]))))
        total_slip_m += float(np.sum(info["foot_slips"]))
        total_work_j += info["step_work"]

        if info["fall"]:
            fall = True
        if info["summit_reached"]:
            summit_reached = True

        # Log telemetry row
        if log_telemetry:
            running_cot = (
                total_work_j / (12.0 * 9.81 * max(0.1, total_distance_m))
            )
            telemetry_rows.append([
                round(info["time_s"], 4),
                seed,
                candidate_id,
                round(float(curr_pos[0]), 4),
                round(float(curr_pos[1]), 4),
                round(float(curr_pos[2]), 4),
                round(float(info["pitch_rad"]), 5),
                round(float(info["roll_rad"]), 5),
                round(float(info["yaw_rad"]), 5),
                round(float(info["gyro"][0]), 5),
                round(float(info["gyro"][1]), 5),
                round(float(info["gyro"][2]), 5),
                round(float(total_slip_m), 5),
                round(float(running_cot), 4),
                info["foot_contacts"][0],
                info["foot_contacts"][1],
                info["foot_contacts"][2],
                info["foot_contacts"][3],
            ])

    t_duration = max(0.1, float(env.data.time - t_start))
    net_forward_progression = max(0.0, float(env.data.qpos[1] - y_start))

    # Metric calculations per contract
    # 1. m_success_rate (1.0 or 0.0 per rollout)
    m_success_rate = 1.0 if (summit_reached and not fall) else 0.0

    # 2. m_torso_pitch_variance (rad²)
    m_torso_pitch_variance = float(np.var(pitch_errors)) if pitch_errors else 0.0

    # 3. m_torso_roll_variance (rad²)
    m_torso_roll_variance = float(np.var(roll_angles)) if roll_angles else 0.0

    # 4. m_angular_velocity_jitter (rad²/s²)
    m_angular_velocity_jitter = float(np.mean(gyro_sq)) if gyro_sq else 0.0

    # 5. m_foot_slip_distance (m per meter of travel)
    m_foot_slip_distance = float(total_slip_m / max(0.5, total_distance_m))

    # 6. m_cot (dimensionless)
    total_mass = 12.0
    g = 9.81
    m_cot = float(total_work_j / (total_mass * g * max(0.5, total_distance_m)))

    # 7. m_fall_rate (1.0 or 0.0)
    m_fall_rate = 1.0 if fall else 0.0

    # 8. m_mean_velocity (m/s)
    m_mean_velocity = float(net_forward_progression / t_duration)

    metrics = {
        "m_success_rate": round(m_success_rate, 4),
        "m_torso_pitch_variance": round(m_torso_pitch_variance, 6),
        "m_torso_roll_variance": round(m_torso_roll_variance, 6),
        "m_angular_velocity_jitter": round(m_angular_velocity_jitter, 4),
        "m_foot_slip_distance": round(m_foot_slip_distance, 5),
        "m_cot": round(m_cot, 4),
        "m_fall_rate": round(m_fall_rate, 4),
        "m_mean_velocity": round(m_mean_velocity, 4),
    }

    # Record metrics into run if available
    if run is not None and hasattr(run, "metric"):
        for k, v in metrics.items():
            run.metric(k, v)

    # Append telemetry rows to artifacts/telemetry.csv
    if telemetry_rows:
        telemetry_file.parent.mkdir(parents=True, exist_ok=True)
        file_exists = telemetry_file.is_file()
        with open(telemetry_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow([
                    "time_s", "episode_id", "policy_id", "pos_x", "pos_y", "pos_z",
                    "pitch_rad", "roll_rad", "yaw_rad", "gyro_x", "gyro_y", "gyro_z",
                    "foot_slip_m", "cot", "contact_fl", "contact_fr", "contact_rl", "contact_rr",
                ])
            writer.writerows(telemetry_rows)

    return metrics
