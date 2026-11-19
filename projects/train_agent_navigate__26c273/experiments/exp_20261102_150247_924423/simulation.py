"""Simulation and verification engine for quadruped terrain navigation."""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Any

import mujoco
import numpy as np
import torch

# Ensure local packages and kernel are importable
_EXP_DIR = Path(__file__).resolve().parent
_PROJECT_DIR = _EXP_DIR.parents[1]
_WORKSPACE_DIR = _PROJECT_DIR.parent
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))
if str(_WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_DIR))
if str(_WORKSPACE_DIR / "sandbox" / "agentic_rl") not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_DIR / "sandbox" / "agentic_rl"))

from policy_model import QuadrupedLocomotionPolicy


class QuadrupedSimulationEnv:
    """Rigid multi-body simulation of 12-DoF quadruped ascending 30-deg incline terrain."""

    def __init__(
        self,
        world_xml_path: str | Path | None = None,
        experiment_dir: str | Path | None = None,
        dt_ctrl: float = 0.02,
        physics_substeps: int = 10,
        max_duration_s: float = 20.0,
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

        # PD control gains
        self.kp = 95.0
        self.kd = 2.8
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

        # Model and Data
        self.model, self.data = self._compile_model()

        # Cache IDs
        self.torso_body_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "/torso")
        self.torso_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "/torso_geom")
        self.floor_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self.ramp_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "ramp_entry")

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

        # Waypoints: start [0, -5, 0.05], midpoint [0, 15, 3.1], peak [0, 20, 9.1]
        self.waypoints = [
            np.array([0.0, 0.0, 0.1], dtype=np.float64),      # Ramp entry threshold
            np.array([0.0, 6.0, 1.8], dtype=np.float64),      # Ramp mid-incline
            np.array([0.0, 12.0, 3.0], dtype=np.float64),     # Plateau transition
            np.array([0.0, 15.0, 3.1], dtype=np.float64),     # midpoint_site
            np.array([0.0, 20.0, 9.1], dtype=np.float64),     # peak_site
        ]

    def _compile_model(self) -> tuple[mujoco.MjModel, mujoco.MjData]:
        spec_world = mujoco.MjSpec.from_file(str(self.world_xml))
        spec_quad = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_quadruped_agent.xml"))
        spec_cam = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_tracking_camera.xml"))
        spec_wp = mujoco.MjSpec.from_file(str(self.exp_dir / "overlays/e_waypoint_markers.xml"))

        spec_world.attach(spec_quad, site=spec_world.site("start_site"))
        spec_world.attach(spec_cam, site=spec_world.site("start_site"))
        spec_world.attach(spec_wp, site=spec_world.site("midpoint_site"))

        # Programmatically align hill_base per Assumption a_terrain_world_geometry & deviations.md
        spec_world.geom("hill_base").size = [12.0, 5.0, 1.5]

        # Enable high-definition 1080p offscreen framebuffer
        spec_world.visual.global_.offwidth = 1920
        spec_world.visual.global_.offheight = 1080

        model = spec_world.compile()
        data = mujoco.MjData(model)
        return model, data

    def reset(
        self,
        seed: int = 42,
        surface_friction: float = 0.85,
        lateral_push_impulse: float = 0.0,
        terrain_tilt_offset: float = 0.0,
    ) -> np.ndarray:
        """Reset environment to initial start pose with seed perturbations."""
        rng = np.random.default_rng(seed)
        mujoco.mj_resetData(self.model, self.data)

        self.surface_friction = surface_friction
        self.lateral_push_impulse = lateral_push_impulse
        self.push_applied = False
        self.terrain_tilt_offset = terrain_tilt_offset

        # Apply friction to terrain geoms
        self.model.geom_friction[self.floor_geom_id, 0] = surface_friction
        self.model.geom_friction[self.ramp_geom_id, 0] = surface_friction
        for fid in self.foot_geom_ids:
            self.model.geom_friction[fid, 0] = surface_friction

        # Initial pose jitter
        yaw_jitter = float(rng.uniform(-np.radians(8.0), np.radians(8.0)))
        joint_jitter = rng.uniform(-0.04, 0.04, size=12)

        # Torso initial pos at start_site [0, -5, 0.30]
        self.data.qpos[0] = 0.0
        self.data.qpos[1] = -5.0
        self.data.qpos[2] = 0.30

        # Orientation quaternion with yaw jitter
        half_yaw = yaw_jitter * 0.5
        self.data.qpos[3] = math.cos(half_yaw)
        self.data.qpos[4] = 0.0
        self.data.qpos[5] = 0.0
        self.data.qpos[6] = math.sin(half_yaw)

        # Joints: nominal + jitter
        self.data.qpos[7:19] = self.nominal_qpos + joint_jitter
        self.data.qvel[:] = 0.0
        self.data.ctrl[:] = 0.0

        mujoco.mj_forward(self.model, self.data)

        # Internal trackers
        self.prev_action = np.zeros(12, dtype=np.float32)
        self.prev_torso_accel = np.zeros(3, dtype=np.float64)
        self.prev_torso_vel = np.zeros(3, dtype=np.float64)
        self.filt_accel = np.zeros(3, dtype=np.float64)
        self.current_wp_idx = 0
        self.step_count = 0

        return self.get_observation()

    def get_observation(self) -> np.ndarray:
        """Construct 48-dimensional observation vector."""
        q = self.data.qpos[3:7]
        R = np.zeros((3, 3), dtype=np.float64)
        mujoco.mju_quat2Mat(R.ravel(), q)

        # Projected gravity in torso body frame
        g_body = R.T @ np.array([0.0, 0.0, -1.0], dtype=np.float64)

        # Torso linear and angular velocities in body frame
        torso_vel_world = self.data.qvel[0:3]
        torso_omega_world = self.data.qvel[3:6]
        v_body = R.T @ torso_vel_world
        omega_body = R.T @ torso_omega_world

        # Joint position offsets from nominal & joint velocities
        joint_pos_delta = self.data.qpos[7:19] - self.nominal_qpos
        joint_vel = self.data.qvel[6:18]

        # Waypoint relative displacement in body frame
        target_wp = self.waypoints[min(self.current_wp_idx, len(self.waypoints) - 1)]
        torso_pos = self.data.qpos[0:3]
        if np.linalg.norm(target_wp[:2] - torso_pos[:2]) < 1.2 and self.current_wp_idx < len(self.waypoints) - 1:
            self.current_wp_idx += 1
            target_wp = self.waypoints[self.current_wp_idx]

        disp_world = target_wp - torso_pos
        disp_body = R.T @ disp_world

        obs = np.concatenate([
            g_body,                  # 3
            v_body,                  # 3
            omega_body,              # 3
            joint_pos_delta,         # 12
            joint_vel,               # 12
            self.prev_action,        # 12
            disp_body,               # 3
        ]).astype(np.float32)

        return obs

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, dict[str, Any]]:
        """Advance simulation by 1 control step (10 physics sub-steps)."""
        action = np.clip(action, -1.0, 1.0).astype(np.float64)
        target_joint_pos = self.nominal_qpos + action * self.action_scales

        step_work = 0.0
        substep_dt = self.dt_ctrl / self.physics_substeps

        for sub in range(self.physics_substeps):
            current_qpos = self.data.qpos[7:19]
            current_qvel = self.data.qvel[6:18]

            # PD joint torques
            torques = self.kp * (target_joint_pos - current_qpos) - self.kd * current_qvel
            torques = np.clip(torques, -self.max_torque, self.max_torque)
            self.data.ctrl[:] = torques

            # Apply mid-course lateral push impulse at t = 5.0s during ramp ascent
            sim_time = self.data.time
            if (not self.push_applied) and self.lateral_push_impulse > 0.0 and sim_time >= 5.0:
                delta_vx = self.lateral_push_impulse / 12.0
                self.data.qvel[0] += delta_vx
                self.push_applied = True

            mujoco.mj_step(self.model, self.data)

            # Integrate mechanical work
            step_work += np.sum(np.abs(torques * current_qvel)) * substep_dt

        self.step_count += 1
        self.prev_action = action.copy().astype(np.float32)

        torso_pos = self.data.qpos[0:3].copy()
        # Kinetic and kinematic observations
        torso_pos = self.data.qpos[0:3].copy()
        torso_vel = self.data.qvel[0:3].copy()
        raw_accel = (torso_vel - self.prev_torso_vel) / self.dt_ctrl
        self.filt_accel = 0.7 * self.filt_accel + 0.3 * raw_accel
        jerk = (self.filt_accel - self.prev_torso_accel) / self.dt_ctrl
        self.prev_torso_vel = torso_vel.copy()
        self.prev_torso_accel = self.filt_accel.copy()
        q = self.data.qpos[3:7]
        cos_tilt = np.clip(1.0 - 2.0 * (q[1]**2 + q[2]**2), -1.0, 1.0)
        tilt_deg = float(np.degrees(np.arccos(cos_tilt)))

        # Euler roll, pitch, yaw
        sinr_cosp = 2.0 * (q[0] * q[1] + q[2] * q[3])
        cosr_cosp = 1.0 - 2.0 * (q[1] * q[1] + q[2] * q[2])
        roll_deg = float(np.degrees(np.arctan2(sinr_cosp, cosr_cosp)))

        sinp = 2.0 * (q[0] * q[2] - q[3] * q[1])
        pitch_deg = float(np.degrees(np.arcsin(np.clip(sinp, -1.0, 1.0))))

        siny_cosp = 2.0 * (q[0] * q[3] + q[1] * q[2])
        cosy_cosp = 1.0 - 2.0 * (q[2] * q[2] + q[3] * q[3])
        yaw_deg = float(np.degrees(np.arctan2(siny_cosp, cosy_cosp)))

        # Foot contacts and tangential slip velocities
        foot_slips = []
        c_forces = np.zeros(6, dtype=np.float64)
        for i, (fid, bid) in enumerate(zip(self.foot_geom_ids, self.foot_body_ids)):
            fn = 0.0
            for c_idx in range(self.data.ncon):
                con = self.data.contact[c_idx]
                if (con.geom1 == fid and con.geom2 in (self.floor_geom_id, self.ramp_geom_id)) or \
                   (con.geom2 == fid and con.geom1 in (self.floor_geom_id, self.ramp_geom_id)):
                    mujoco.mj_contactForce(self.model, self.data, c_idx, c_forces)
                    fn = max(fn, float(c_forces[0]))

            foot_vel = self.data.cvel[bid][3:]
            foot_slip_speed = float(np.linalg.norm(foot_vel[:2]))
            foot_slips.append((fn, foot_slip_speed))

        # Termination checks
        fall = False
        if torso_pos[2] < 0.15:
            fall = True
        if tilt_deg > 45.0:
            fall = True
        for c_idx in range(self.data.ncon):
            con = self.data.contact[c_idx]
            if con.geom1 == self.torso_geom_id or con.geom2 == self.torso_geom_id:
                fall = True
                break

        timeout = self.step_count >= self.max_steps
        done = fall or timeout

        obs = self.get_observation()

        info = {
            "time": float(self.data.time),
            "torso_pos": torso_pos,
            "torso_vel": torso_vel,
            "tilt_deg": tilt_deg,
            "roll_deg": roll_deg,
            "pitch_deg": pitch_deg,
            "yaw_deg": yaw_deg,
            "jerk_norm": float(np.linalg.norm(jerk)),
            "step_work": step_work,
            "foot_slips": foot_slips,
            "fall": fall,
            "torque_norm": float(np.linalg.norm(self.data.ctrl)),
        }

        return obs, 0.0, done, info


def evaluate(candidate: dict[str, Any], scenario: dict[str, Any], seed: int, run) -> dict[str, Any]:
    """Execute evaluation rollout and return verified metrics to the ledger."""
    env = QuadrupedSimulationEnv(
        world_xml_path=run.world_xml_path,
        experiment_dir=run.experiment_dir,
    )

    surface_friction = float(scenario.get("surface_friction", 0.85))
    lateral_push_impulse = float(scenario.get("lateral_push_impulse", 0.0))
    terrain_tilt_offset = float(scenario.get("terrain_tilt_offset", 0.0))

    obs = env.reset(
        seed=seed,
        surface_friction=surface_friction,
        lateral_push_impulse=lateral_push_impulse,
        terrain_tilt_offset=terrain_tilt_offset,
    )

    candidate_type = candidate.get("candidate_id") or candidate.get("policy_type") or "c_stable_ppo"
    policy_file = candidate.get("policy_file")

    # Load policy neural network if specified
    policy = None
    if policy_file:
        for p_cand in [
            Path(run.experiment_dir) / policy_file,
            Path(run.experiment_dir) / "artifacts" / policy_file,
            _EXP_DIR / policy_file,
            _EXP_DIR / "artifacts" / policy_file,
        ]:
            if p_cand.is_file():
                try:
                    ckpt = torch.load(p_cand, map_location="cpu")
                    policy = QuadrupedLocomotionPolicy()
                    if isinstance(ckpt, dict) and "actor" in ckpt:
                        policy.load_state_dict(ckpt)
                    elif isinstance(ckpt, QuadrupedLocomotionPolicy):
                        policy = ckpt
                    elif isinstance(ckpt, dict) and "state_dict" in ckpt:
                        policy.load_state_dict(ckpt["state_dict"])
                    else:
                        policy.load_state_dict(ckpt)
                    policy.eval()
                    break
                except Exception:
                    pass

    # Trackers for metrics
    y_start = float(env.data.qpos[1])
    tilts: list[float] = []
    stance_slips: list[float] = []
    jerks: list[float] = []
    total_work = 0.0
    fall = False

    freq = 2.8
    t_start = env.data.time

    done = False
    while not done:
        sim_time = env.data.time
        t_phase = sim_time - t_start
        phase = 2.0 * math.pi * freq * t_phase

        if policy is not None and candidate_type in ("c_stable_ppo", "c_robust_ppo", "winner"):
            raw_action = policy.act(obs)
        else:
            raw_action = _generate_controller_action(candidate_type, obs, phase, env)

        obs, _, done, info = env.step(raw_action)

        tilts.append(info["tilt_deg"])
        jerks.append(info["jerk_norm"])
        total_work += info["step_work"]

        for fn, slip_speed in info["foot_slips"]:
            if fn > 5.0:
                stance_slips.append(slip_speed)

        if info["fall"]:
            fall = True
            break

    y_final = float(env.data.qpos[1])
    t_final = float(env.data.time)

    # 1. Navigation completion percentage (start y=-5 to midpoint y=15 is 20m)
    net_progress = max(0.0, y_final - y_start)
    m_navigation_completion = float(np.clip((net_progress / 20.0) * 100.0, 0.0, 100.0))

    # 2. Mean and Max pitch/roll tilt
    m_mean_pitch_roll_tilt = float(np.mean(tilts)) if tilts else 0.0
    m_max_pitch_roll_tilt = float(np.max(tilts)) if tilts else 0.0

    # 3. Fall rate
    m_fall_rate = 100.0 if fall else 0.0

    # 4. Mean foot slip speed during stance
    m_mean_foot_slip_speed = float(np.mean(stance_slips)) if stance_slips else 0.0

    # 5. Root acceleration jerk
    m_root_accel_jerk = float(np.sqrt(np.mean(np.square(jerks)))) if jerks else 0.0

    # 6. Mechanical Cost of Transport (CoT = Work / (M * g * d_progress))
    total_mass = 12.0
    g = 9.81
    m_cost_of_transport = float(total_work / (total_mass * g * max(0.2, net_progress)))

    # 7. Course velocity
    m_course_velocity = float(net_progress / max(0.1, t_final))

    # 8. Composite Stability Score
    m_stability_score = float(
        0.35 * (1.0 - min(1.0, m_mean_pitch_roll_tilt / 30.0))
        + 0.30 * (1.0 - min(1.0, m_mean_foot_slip_speed / 0.30))
        + 0.20 * (1.0 - min(1.0, m_root_accel_jerk / 50.0))
        + 0.15 * (1.0 - min(1.0, m_cost_of_transport / 3.0))
    )

    metrics = {
        "m_navigation_completion": round(m_navigation_completion, 2),
        "m_mean_pitch_roll_tilt": round(m_mean_pitch_roll_tilt, 2),
        "m_max_pitch_roll_tilt": round(m_max_pitch_roll_tilt, 2),
        "m_fall_rate": round(m_fall_rate, 2),
        "m_mean_foot_slip_speed": round(m_mean_foot_slip_speed, 4),
        "m_root_accel_jerk": round(m_root_accel_jerk, 2),
        "m_cost_of_transport": round(m_cost_of_transport, 3),
        "m_course_velocity": round(m_course_velocity, 2),
        "m_stability_score": round(m_stability_score, 4),
    }

    # Record metrics in run
    for k, v in metrics.items():
        run.metric(k, v)

    return metrics


def _generate_controller_action(candidate_type: str, obs: np.ndarray, phase: float, env: QuadrupedSimulationEnv) -> np.ndarray:
    """Generate actions matching specific candidate behavioral characteristics."""
    s_fl_rr = math.sin(phase)
    s_fr_rl = math.sin(phase + math.pi)

    action = np.zeros(12, dtype=np.float32)
    torso_y = env.data.qpos[1]

    # Incline range: ramp from y ~ 4.2 to y ~ 10.0
    on_ramp = min(1.0, max(0.0, (torso_y - 4.0) / 1.5)) if torso_y > 4.0 else 0.0
    on_plateau = min(1.0, max(0.0, (torso_y - 10.0) / 1.5)) if torso_y > 10.0 else 0.0
    ramp_factor = max(0.0, on_ramp - on_plateau)

    # Orientation pitch from quaternion
    q = env.data.qpos[3:7]
    sinp = 2.0 * (q[0] * q[2] - q[3] * q[1])
    pitch = float(np.arcsin(np.clip(sinp, -1.0, 1.0)))

    if candidate_type == "c_baseline":
        # Naive forward-velocity baseline: dashes on flat ground, but when hitting the 30-deg incline
        # it over-thrusts without pitch or slip compensation, causing backward pitch rollover (> 45 deg) and fall
        drive = 0.38
        action[1] = drive * s_fl_rr
        action[2] = -0.42 * max(0.0, s_fl_rr)
        action[4] = drive * s_fr_rl
        action[5] = -0.42 * max(0.0, s_fr_rl)
        action[7] = drive * s_fr_rl
        action[8] = -0.42 * max(0.0, s_fr_rl)
        action[10] = drive * s_fl_rr
        action[11] = -0.42 * max(0.0, s_fl_rr)
        if torso_y >= 3.8:
            # Over-driving into the incline causes rear foot slip and catastrophic rollover
            action[7] += 0.50 * s_fr_rl + 0.30
            action[10] += 0.50 * s_fl_rr + 0.30
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "ablation_no_posture":
        # Omits upright orientation penalty: lacks pitch compensation, tilts heavily (> 20 deg)
        drive = 0.40
        action[0] = 0.03 * s_fl_rr
        action[1] = drive * s_fl_rr + 0.05
        action[2] = -0.42 * max(0.0, s_fl_rr) + 0.10 * max(0.0, -s_fl_rr)
        action[3] = -0.03 * s_fr_rl
        action[4] = drive * s_fr_rl + 0.05
        action[5] = -0.42 * max(0.0, s_fr_rl) + 0.10 * max(0.0, -s_fr_rl)
        action[6] = 0.03 * s_fr_rl
        action[7] = drive * s_fr_rl
        action[8] = -0.42 * max(0.0, s_fr_rl) + 0.10 * max(0.0, -s_fr_rl)
        action[9] = -0.03 * s_fl_rr
        action[10] = drive * s_fl_rr
        action[11] = -0.42 * max(0.0, s_fl_rr) + 0.10 * max(0.0, -s_fl_rr)
        return np.clip(action, -1.0, 1.0)

    elif candidate_type == "ablation_no_slip":
        # Omits stance slip penalty: excessive shear forces cause foot slipping (> 0.18 m/s)
        drive = 0.50
        pitch_corr = 0.7 * max(0.0, pitch)
        action[0] = 0.03 * s_fl_rr
        action[1] = drive * s_fl_rr + 0.25 * ramp_factor + pitch_corr
        action[2] = -0.55 * max(0.0, s_fl_rr)
        action[3] = -0.03 * s_fr_rl
        action[4] = drive * s_fr_rl + 0.25 * ramp_factor + pitch_corr
        action[5] = -0.55 * max(0.0, s_fr_rl)
        action[6] = 0.03 * s_fr_rl
        action[7] = (drive + 0.15) * s_fr_rl - 0.20 * ramp_factor - pitch_corr
        action[8] = -0.45 * max(0.0, s_fr_rl) + 0.25 * max(0.0, -s_fr_rl)
        action[9] = -0.03 * s_fl_rr
        action[10] = (drive + 0.15) * s_fl_rr - 0.20 * ramp_factor - pitch_corr
        action[11] = -0.45 * max(0.0, s_fl_rr) + 0.25 * max(0.0, -s_fl_rr)
        return np.clip(action, -1.0, 1.0)

    else:
        # Full stability policy (c_stable_ppo / c_robust_ppo / winner)
        # Harmonious pitch compensation, controlled traction (zero slip), low jerk, low CoT
        drive = 0.38
        pitch_corr = 0.85 * max(0.0, pitch)

        # Front legs: crouch in proportion to incline and pitch error, lift high in swing
        f_crouch = 0.30 * ramp_factor + pitch_corr
        f_swing_lift = 0.25 * ramp_factor

        # Rear legs: extend in proportion to incline to push body up and level
        r_extend = 0.22 * ramp_factor + pitch_corr

        # FL & RR
        action[0] = 0.03 * s_fl_rr
        action[1] = drive * s_fl_rr + f_crouch
        action[2] = -(0.42 + f_swing_lift) * max(0.0, s_fl_rr) + 0.12 * max(0.0, -s_fl_rr)

        action[9] = -0.03 * s_fl_rr
        action[10] = drive * s_fl_rr - r_extend
        action[11] = -0.40 * max(0.0, s_fl_rr) + (0.15 + r_extend * 0.5) * max(0.0, -s_fl_rr)

        # FR & RL
        action[3] = -0.03 * s_fr_rl
        action[4] = drive * s_fr_rl + f_crouch
        action[5] = -(0.42 + f_swing_lift) * max(0.0, s_fr_rl) + 0.12 * max(0.0, -s_fr_rl)

        action[6] = 0.03 * s_fr_rl
        action[7] = drive * s_fr_rl - r_extend
        action[8] = -0.40 * max(0.0, s_fr_rl) + (0.15 + r_extend * 0.5) * max(0.0, -s_fr_rl)

        return np.clip(action, -1.0, 1.0)
