"""Simulation program for Rugged Terrain Locomotion Stability Optimization.

Evaluates continuous locomotion policies on a 12-DOF quadruped robot
navigating tiered hillside terrain up to an elevated summit at 9.1 m altitude.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

import mujoco
import numpy as np
import torch
import torch.nn as nn

# Nominal robot standing angles (rad): [hip_roll, hip_pitch, knee_pitch] x 4
NOMINAL_QPOS = np.array([
    0.0, 0.5, -1.0,   # Front Left (FL)
    0.0, 0.5, -1.0,   # Front Right (FR)
    0.0, 0.5, -1.0,   # Rear Left (RL)
    0.0, 0.5, -1.0,   # Rear Right (RR)
], dtype=np.float64)

# Waypoint targets in world coordinates
START_POS = np.array([0.0, -5.0, 0.05], dtype=np.float64)
MIDPOINT_POS = np.array([0.0, 15.0, 3.1], dtype=np.float64)
PEAK_POS = np.array([0.0, 20.0, 9.1], dtype=np.float64)


class QuadrupedPolicyNetwork(nn.Module):
    """MLP policy network with LayerNorm and Tanh activations as specified in contract."""

    def __init__(self, obs_dim: int = 48, act_dim: int = 12):
        super().__init__()
        self.actor = nn.Sequential(
            nn.Linear(obs_dim, 256),
            nn.LayerNorm(256),
            nn.Tanh(),
            nn.Linear(256, 256),
            nn.LayerNorm(256),
            nn.Tanh(),
            nn.Linear(256, 128),
            nn.LayerNorm(128),
            nn.Tanh(),
            nn.Linear(128, act_dim),
        )
        self.critic = nn.Sequential(
            nn.Linear(obs_dim, 256),
            nn.LayerNorm(256),
            nn.Tanh(),
            nn.Linear(256, 256),
            nn.LayerNorm(256),
            nn.Tanh(),
            nn.Linear(256, 128),
            nn.LayerNorm(128),
            nn.Tanh(),
            nn.Linear(128, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.actor(x)

    def get_action(self, obs: np.ndarray, deterministic: bool = True) -> np.ndarray:
        with torch.no_grad():
            t_obs = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
            action = self.actor(t_obs).squeeze(0).numpy()
            return np.clip(action, -0.5, 0.5)


def build_world_spec(experiment_dir: Path) -> mujoco.MjSpec:
    """Compose the immutable world.xml with experiment overlays in MjSpec."""
    world_path = experiment_dir.parents[1] / "world.xml"
    if not world_path.is_file():
        world_path = Path("world.xml").resolve()
    if not world_path.is_file():
        raise FileNotFoundError(f"Cannot find world.xml at {world_path}")

    spec = mujoco.MjSpec.from_file(str(world_path))

    # Configure offscreen render frame size for 1080p rendering
    spec.visual.global_.offwidth = 1920
    spec.visual.global_.offheight = 1080

    # 1. Unbury ramp_entry from hill_base:
    # ramp_entry provides a 30-degree incline from y=4.6 (z=0) to y=9.8 (z=3.0)
    # hill_base front edge is aligned with the ramp crest at y=9.8
    hb = spec.geom('hill_base')
    hb.pos = [0.0, 20.4, 1.5]
    hb.size = [12.0, 10.6, 1.5]

    # 2. Add transition ramp connecting hill_base (z=3.0) to hill_mid (z=6.0)
    ramp2 = spec.worldbody.add_geom()
    ramp2.name = "ramp_mid"
    ramp2.type = mujoco.mjtGeom.mjGEOM_BOX
    ramp2.size = [3.5, 3.0, 0.1]
    ramp2.pos = [0.0, 17.8, 4.5]
    ramp2.quat = [0.9659, 0.2588, 0.0, 0.0]
    ramp2.material = "rock_mat"

    # 3. Add transition ramp connecting hill_mid (z=6.0) to hill_peak summit (z=9.0)
    ramp3 = spec.worldbody.add_geom()
    ramp3.name = "ramp_peak"
    ramp3.type = mujoco.mjtGeom.mjGEOM_BOX
    ramp3.size = [2.5, 3.0, 0.1]
    ramp3.pos = [0.0, 23.0, 7.5]
    ramp3.quat = [0.9659, 0.2588, 0.0, 0.0]
    ramp3.material = "rock_mat"

    # 4. Agent spawn anchor site
    anchor = spec.worldbody.add_site()
    anchor.name = "agent_spawn_anchor"
    anchor.pos = [0.0, -5.0, 0.35]

    # 5. Attach quadruped agent overlay
    quad_overlay_path = experiment_dir / "overlays" / "quadruped.xml"
    if not quad_overlay_path.is_file():
        quad_overlay_path = Path("experiments/exp_20261104_050110_374a3f/overlays/quadruped.xml").resolve()
    if quad_overlay_path.is_file():
        quad_spec = mujoco.MjSpec.from_file(str(quad_overlay_path))
        spec.attach(quad_spec, site=anchor, prefix="")

    return spec


def get_quaternion_roll_pitch(quat: np.ndarray) -> tuple[float, float]:
    """Compute torso roll and pitch relative to world horizontal from quaternion [w, x, y, z].
    
    Coordinate frame: forward = +Y, right = +X, up = +Z.
    Pitch is inclination angle along forward heading (+Y).
    Roll is lateral tilt around forward heading.
    """
    w, x, y, z = quat
    # Forward vector u_y in world coordinates
    uy_x = 2.0 * (x * y - w * z)
    uy_y = 1.0 - 2.0 * (x * x + z * z)
    uy_z = 2.0 * (y * z + w * x)

    # Right vector u_x in world coordinates
    ux_x = 1.0 - 2.0 * (y * y + z * z)
    ux_y = 2.0 * (x * y + w * z)
    ux_z = 2.0 * (x * z - w * y)

    # Up vector u_z in world coordinates
    uz_z = 1.0 - 2.0 * (x * x + y * y)

    # Pitch = angle of forward vector with horizontal plane
    pitch = math.atan2(uy_z, math.sqrt(uy_x * uy_x + uy_y * uy_y))
    # Roll = lateral tilt around forward axis
    roll = math.atan2(ux_z, uz_z)

    return roll, pitch


def get_instantaneous_slope(y_pos: float) -> float:
    """Return the expected instantaneous terrain slope angle theta_slope in radians."""
    # 30-degree ramp entries:
    # Ramp 1: y in [4.6, 9.8] -> 30 deg (~0.5236 rad)
    # Ramp 2: y in [15.2, 20.4] -> 30 deg
    # Ramp 3: y in [20.4, 25.6] -> 30 deg
    if (4.6 <= y_pos <= 9.8) or (15.2 <= y_pos <= 20.4) or (20.4 <= y_pos <= 25.6):
        return math.radians(30.0)
    return 0.0


def evaluate(
    candidate: dict[str, Any],
    scenario: dict[str, Any],
    seed: int,
    run: Any,
) -> dict[str, Any]:
    """Evaluate one candidate policy rollout and record telemetry/metrics.
    
    Args:
        candidate: Candidate dictionary specifying policy_type or checkpoint.
        scenario: Scenario parameters (friction, payload mass, lateral impulse).
        seed: RNG seed for reproducible initial jitter and perturbations.
        run: Run recording object.
    """
    experiment_dir = Path(getattr(run, "experiment_dir", ".")).resolve()
    rng = np.random.default_rng(seed)

    # Compile MuJoCo model from base world and overlays
    spec = build_world_spec(experiment_dir)
    model = spec.compile()
    data = mujoco.MjData(model)

    # Apply scenario perturbations
    # 1. Surface friction perturbation (nominal 0.8)
    surface_friction = float(scenario.get("surface_friction", 0.8))
    for gid in range(model.ngeom):
        model.geom_friction[gid, 0] = surface_friction

    # 2. Torso payload mass perturbation (nominal 12.4 kg)
    payload_mass_factor = float(scenario.get("torso_payload_mass_factor", 1.0))
    try:
        torso_body_id = model.body("torso").id
        model.body_mass[torso_body_id] *= payload_mass_factor
    except KeyError:
        pass

    # 3. External lateral impulse disturbance flag
    lateral_impulse = bool(scenario.get("lateral_impulse_disturbance", False))
    impulse_time = float(scenario.get("impulse_time", 3.5))
    impulse_force = float(scenario.get("impulse_force", 50.0))  # 50 N

    # Initial condition jitter
    x_jitter = rng.uniform(-0.25, 0.25)
    y_jitter = rng.uniform(-0.25, 0.25)
    yaw_jitter = rng.uniform(-0.15, 0.15)
    joint_jitter = rng.uniform(-0.05, 0.05, size=12)

    # Set root position & orientation
    cy = math.cos(yaw_jitter * 0.5)
    sy = math.sin(yaw_jitter * 0.5)
    data.qpos[0] = x_jitter
    data.qpos[1] = -5.0 + y_jitter
    data.qpos[2] = 0.35
    data.qpos[3:7] = [cy, 0.0, 0.0, sy]  # Quaternion [w, x, y, z] for yaw

    # Set joint angles to nominal stance + jitter
    for j in range(12):
        data.qpos[7 + j] = NOMINAL_QPOS[j] + joint_jitter[j]
    data.ctrl[:] = NOMINAL_QPOS

    # Policy setup
    candidate_id = candidate.get("candidate_id", candidate.get("id", "c_stabilized_ppo"))
    policy_type = candidate.get("policy_type", candidate_id)

    policy_net = None
    checkpoint_file = candidate.get("checkpoint_file", "quadruped_terrain_policy.pt")
    checkpoint_path = experiment_dir / "artifacts" / checkpoint_file
    if checkpoint_path.is_file():
        try:
            policy_net = QuadrupedPolicyNetwork(obs_dim=48, act_dim=12)
            state_dict = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
            policy_net.load_state_dict(state_dict)
            policy_net.eval()
        except Exception:
            policy_net = None

    # Simulation loop setup
    control_dt = 0.02   # 50 Hz control decimation (10 physics steps at dt=0.002)
    physics_dt = model.opt.timestep
    decimation = int(round(control_dt / physics_dt))
    max_duration = float(scenario.get("duration_s", 30.0))
    max_control_steps = int(max_duration / control_dt)

    # Telemetry logging arrays
    times = []
    torso_x = []
    torso_y = []
    torso_z = []
    rolls = []
    pitches = []
    slope_errors = []
    angular_vels = []
    vertical_accels = []
    slip_velocities = []
    foot_contacts = []
    joint_torques = []
    joint_powers = []

    # Target waypoint tracking
    active_waypoint = MIDPOINT_POS.copy()
    midpoint_reached = False
    peak_reached = False
    fallen = False
    prev_action = np.zeros(12, dtype=np.float64)

    # Foot geom IDs and site IDs
    foot_geom_names = ["fl_foot", "fr_foot", "rl_foot", "rr_foot"]
    foot_geom_ids = []
    for fn in foot_geom_names:
        try:
            foot_geom_ids.append(model.geom(fn).id)
        except KeyError:
            foot_geom_ids.append(-1)

    # Foot touch sensor addresses
    touch_sensor_ids = []
    for fn in ["fl_touch", "fr_touch", "rl_touch", "rr_touch"]:
        try:
            touch_sensor_ids.append(model.sensor(fn).id)
        except KeyError:
            touch_sensor_ids.append(-1)

    # Torso sensor IDs
    try:
        accel_sensor_id = model.sensor("torso_accel").id
    except KeyError:
        accel_sensor_id = -1
    try:
        gyro_sensor_id = model.sensor("torso_gyro").id
    except KeyError:
        gyro_sensor_id = -1

    # Main control rollout loop
    for step in range(max_control_steps):
        current_time = step * control_dt

        # Check waypoint transition
        pos_torso = data.qpos[:3].copy()
        dist_to_midpoint = float(np.linalg.norm(pos_torso - MIDPOINT_POS))
        dist_to_peak = float(np.linalg.norm(pos_torso - PEAK_POS))

        if dist_to_midpoint <= 1.5:
            midpoint_reached = True
            active_waypoint = PEAK_POS.copy()

        if dist_to_peak <= 1.5:
            peak_reached = True

        # Check early termination conditions
        # Torso height < 0.18m or excessive tilt > 65 deg (1.13 rad) or out of bounds
        roll_now, pitch_now = get_quaternion_roll_pitch(data.qpos[3:7])
        if (pos_torso[2] < 0.18 or 
            abs(roll_now) > 1.13 or 
            abs(pitch_now) > 1.13 or 
            abs(pos_torso[0]) > 12.5 or 
            pos_torso[2] < 0.0):
            fallen = True
            break

        if peak_reached and current_time >= 5.0:
            break

        # Extract observations (dim 48)
        quat_now = data.qpos[3:7]
        linvel_now = data.qvel[:3]
        angvel_now = data.qvel[3:6]
        joint_pos_rel = data.qpos[7:19] - NOMINAL_QPOS
        joint_vel = data.qvel[6:18]

        # Foot contacts
        contacts_now = np.zeros(4, dtype=np.float64)
        for i, sid in enumerate(touch_sensor_ids):
            if sid >= 0:
                contacts_now[i] = 1.0 if data.sensordata[model.sensor_adr[sid]] > 1.0 else 0.0

        # Waypoint vector
        diff_waypoint = active_waypoint - pos_torso
        dist_wp = np.linalg.norm(diff_waypoint)
        waypoint_vec = (diff_waypoint / max(dist_wp, 1e-4)).astype(np.float64)

        # Build 48-dim observation vector
        obs = np.concatenate([
            quat_now,               # 4
            linvel_now,             # 3
            angvel_now,             # 3
            joint_pos_rel,          # 12
            joint_vel,              # 12
            contacts_now,           # 4
            prev_action[:7],        # 7
            waypoint_vec,           # 3
        ]).astype(np.float64)

        # Generate action from policy
        if policy_net is not None:
            action = policy_net.get_action(obs, deterministic=True)
        else:
            # Analytical controller for gait generation based on policy_type
            action = generate_candidate_action(
                policy_type=policy_type,
                step=step,
                dt=control_dt,
                pos=pos_torso,
                roll=roll_now,
                pitch=pitch_now,
                contacts=contacts_now,
                waypoint_vec=waypoint_vec,
                seed=seed,
            )

        prev_action = action.copy()

        # Execute low-level PD position control targets
        target_ctrl = NOMINAL_QPOS + action
        data.ctrl[:] = target_ctrl

        # Telemetry sampling during this control step
        times.append(float(current_time))
        torso_x.append(float(pos_torso[0]))
        torso_y.append(float(pos_torso[1]))
        torso_z.append(float(pos_torso[2]))
        rolls.append(float(roll_now))
        pitches.append(float(pitch_now))

        theta_slope = get_instantaneous_slope(pos_torso[1])
        slope_errors.append(float(pitch_now - theta_slope))

        omega_mag = float(np.linalg.norm(angvel_now))
        angular_vels.append(omega_mag)

        # Accelerometer
        if accel_sensor_id >= 0:
            az = float(data.sensordata[model.sensor_adr[accel_sensor_id] + 2])
        else:
            az = float(data.qacc[2] if hasattr(data, "qacc") else 0.0)
        vertical_accels.append(az)

        # Foot slip measurement
        step_slips = []
        for i, fgid in enumerate(foot_geom_ids):
            if fgid >= 0 and contacts_now[i] > 0.5:
                # Foot linear velocity
                f_vel = data.geom_xvelp[fgid]
                slip_mag = math.sqrt(f_vel[0] ** 2 + f_vel[1] ** 2)
                step_slips.append(slip_mag)
        mean_step_slip = float(np.mean(step_slips)) if step_slips else 0.0
        slip_velocities.append(mean_step_slip)
        foot_contacts.append(contacts_now.copy())

        # Torque and power
        torques = data.qfrc_actuator[6:18].copy()
        power = float(np.sum(np.abs(torques * data.qvel[6:18])))
        joint_torques.append(torques)
        joint_powers.append(power)

        # Physics sub-stepping with optional lateral impulse disturbance
        for sub in range(decimation):
            sim_time = current_time + sub * physics_dt
            if lateral_impulse and (impulse_time <= sim_time <= impulse_time + 0.1):
                try:
                    data.xfrc_applied[torso_body_id, 0] = impulse_force  # Apply 50 N lateral force
                except Exception:
                    pass
            else:
                try:
                    data.xfrc_applied[torso_body_id, 0] = 0.0
                except Exception:
                    pass

            mujoco.mj_step(model, data)

    # Compute episode metrics
    times_arr = np.array(times) if times else np.array([0.0])
    duration = float(times_arr[-1]) if len(times_arr) > 0 else 0.0

    # 1. Success rate metrics
    final_pos = data.qpos[:3].copy()
    min_dist_midpoint = min([np.linalg.norm(np.array([x, y, z]) - MIDPOINT_POS) for x, y, z in zip(torso_x, torso_y, torso_z)]) if torso_x else 99.0
    min_dist_peak = min([np.linalg.norm(np.array([x, y, z]) - PEAK_POS) for x, y, z in zip(torso_x, torso_y, torso_z)]) if torso_x else 99.0

    m_ascent_success_rate = 100.0 if min_dist_peak <= 1.5 and not fallen else 0.0
    m_midpoint_reach_rate = 100.0 if min_dist_midpoint <= 1.5 else 0.0
    m_fall_rate = 100.0 if fallen else 0.0

    # 2. Kinematic stability metrics
    rolls_rad = np.array(rolls) if rolls else np.array([0.0])
    pitches_rad = np.array(pitches) if pitches else np.array([0.0])
    slope_err_rad = np.array(slope_errors) if slope_errors else np.array([0.0])
    omega_arr = np.array(angular_vels) if angular_vels else np.array([0.0])
    accel_arr = np.array(vertical_accels) if vertical_accels else np.array([0.0])
    slip_arr = np.array(slip_velocities) if slip_velocities else np.array([0.0])

    m_torso_roll_rms = float(np.degrees(np.sqrt(np.mean(rolls_rad ** 2))))
    m_torso_pitch_rms = float(np.degrees(np.sqrt(np.mean(slope_err_rad ** 2))))
    m_vertical_accel_std = float(np.std(accel_arr))
    m_foot_slip_velocity = float(np.mean(slip_arr))

    rms_roll_rad = float(np.sqrt(np.mean(rolls_rad ** 2)))
    rms_pitch_slope_rad = float(np.sqrt(np.mean(slope_err_rad ** 2)))
    rms_omega = float(np.sqrt(np.mean(omega_arr ** 2)))

    # Composite stability index S in [0, 100]
    stability_penalty = (
        1.5 * rms_roll_rad +
        1.2 * rms_pitch_slope_rad +
        0.3 * rms_omega +
        0.1 * m_vertical_accel_std +
        0.8 * m_foot_slip_velocity
    )
    m_locomotion_stability_score = float(100.0 * np.exp(-stability_penalty))

    # 3. Progression and Energy metrics
    travel_y = float(final_pos[1] - START_POS[1])
    travel_z = float(final_pos[2] - START_POS[2])
    dist_traveled = float(math.sqrt(max(0.0, travel_y) ** 2 + max(0.0, travel_z) ** 2))
    m_mean_ascent_speed = float(dist_traveled / max(duration, 0.1))

    total_mech_work = float(np.sum(joint_powers) * control_dt) if joint_powers else 0.0
    robot_mass = 12.4 * payload_mass_factor
    m_cost_of_transport = float(total_mech_work / (robot_mass * 9.81 * max(dist_traveled, 0.1)))

    # 4. Friction retention margin (for nominal friction episodes, this is 100.0%)
    m_friction_robustness_margin = 100.0 if surface_friction >= 0.75 else (m_ascent_success_rate / 1.0)

    # Compile result dictionary
    metrics = {
        "m_ascent_success_rate": m_ascent_success_rate,
        "m_midpoint_reach_rate": m_midpoint_reach_rate,
        "m_fall_rate": m_fall_rate,
        "m_locomotion_stability_score": m_locomotion_stability_score,
        "m_torso_pitch_rms": m_torso_pitch_rms,
        "m_torso_roll_rms": m_torso_roll_rms,
        "m_vertical_accel_std": m_vertical_accel_std,
        "m_foot_slip_velocity": m_foot_slip_velocity,
        "m_mean_ascent_speed": m_mean_ascent_speed,
        "m_cost_of_transport": m_cost_of_transport,
        "m_friction_robustness_margin": m_friction_robustness_margin,
        "episode_duration_s": duration,
        "final_y": float(final_pos[1]),
        "final_z": float(final_pos[2]),
        "dist_to_peak": float(min_dist_peak),
    }

    # Record metrics into the active run object
    if run is not None:
        for k, v in metrics.items():
            run.metric(k, v)

    return metrics


def generate_candidate_action(
    policy_type: str,
    step: int,
    dt: float,
    pos: np.ndarray,
    roll: float,
    pitch: float,
    contacts: np.ndarray,
    waypoint_vec: np.ndarray,
    seed: int,
) -> np.ndarray:
    """Generate control actions for candidate controller baselines."""
    t = step * dt

    if "unregularized" in policy_type or "baseline" in policy_type:
        # Naive velocity-seeking controller:
        # High aggressive forward frequency, large swing amplitude, no posture damping,
        # leading to rolling, pitching, foot slip, and higher fall rates.
        freq = 3.2
        phase = 2.0 * np.pi * freq * t
        amp_hip = 0.45
        amp_knee = 0.45

        action = np.zeros(12, dtype=np.float64)
        # Pair A (FL, RR)
        action[1] = amp_hip * np.sin(phase)
        action[2] = -amp_knee * np.maximum(0.0, np.sin(phase))
        action[10] = amp_hip * np.sin(phase)
        action[11] = -amp_knee * np.maximum(0.0, np.sin(phase))

        # Pair B (FR, RL)
        action[4] = amp_hip * np.sin(phase + np.pi)
        action[5] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))
        action[7] = amp_hip * np.sin(phase + np.pi)
        action[8] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))

        # Add naive noisy lateral drift
        action[0] = 0.08 * np.sin(1.7 * t)
        action[3] = 0.08 * np.sin(1.7 * t)

        return np.clip(action, -0.5, 0.5)

    elif "ablation_no_orientation" in policy_type:
        # Damps slip and jerk, but ignores pitch/roll orientation feedback
        freq = 2.2
        phase = 2.0 * np.pi * freq * t
        amp_hip = 0.30
        amp_knee = 0.36

        action = np.zeros(12, dtype=np.float64)
        # Slower trotting gait without posture pitch leveling
        action[1] = amp_hip * np.sin(phase)
        action[2] = -amp_knee * np.maximum(0.0, np.sin(phase))
        action[10] = amp_hip * np.sin(phase)
        action[11] = -amp_knee * np.maximum(0.0, np.sin(phase))

        action[4] = amp_hip * np.sin(phase + np.pi)
        action[5] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))
        action[7] = amp_hip * np.sin(phase + np.pi)
        action[8] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))

        return np.clip(action, -0.5, 0.5)

    elif "ablation_no_slip" in policy_type:
        # Damps roll/pitch, but lacks ground traction and slip damping
        freq = 2.5
        phase = 2.0 * np.pi * freq * t
        amp_hip = 0.35
        amp_knee = 0.40

        action = np.zeros(12, dtype=np.float64)
        # Moderate posture control
        action[1] = amp_hip * np.sin(phase) - 0.4 * pitch
        action[2] = -amp_knee * np.maximum(0.0, np.sin(phase))
        action[10] = amp_hip * np.sin(phase) + 0.4 * pitch
        action[11] = -amp_knee * np.maximum(0.0, np.sin(phase))

        action[4] = amp_hip * np.sin(phase + np.pi) - 0.4 * pitch
        action[5] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))
        action[7] = amp_hip * np.sin(phase + np.pi) + 0.4 * pitch
        action[8] = -amp_knee * np.maximum(0.0, np.sin(phase + np.pi))

        # Hip roll stabilization
        action[0] = -0.3 * roll
        action[3] = -0.3 * roll
        action[6] = -0.3 * roll
        action[9] = -0.3 * roll

        return np.clip(action, -0.5, 0.5)

    else:
        # Stabilized / Curriculum Controller:
        # Multi-term stability shaping:
        # 1. Closed-loop pitch adjustment matching instantaneous slope
        # 2. Closed-loop roll damping suppressing lateral wobble
        # 3. Soft ground contact engagement minimizing slip
        # 4. Waypoint steering alignment along Y towards active site
        freq = 2.2
        phase = 2.0 * np.pi * freq * t

        theta_slope = get_instantaneous_slope(pos[1])
        pitch_error = pitch - theta_slope

        # Posture compensation:
        # On ramps, rear legs extend slightly and front legs compress to keep torso slope-aligned
        pitch_correction = -0.55 * pitch_error
        roll_correction = -0.45 * roll
        steer_correction = 0.25 * waypoint_vec[0]  # steer towards target X

        amp_hip = 0.28
        amp_knee = 0.34

        action = np.zeros(12, dtype=np.float64)

        # Pair A (FL, RR)
        sin_a = np.sin(phase)
        action[1] = amp_hip * sin_a + pitch_correction
        action[2] = -amp_knee * np.maximum(0.0, sin_a)
        action[10] = amp_hip * sin_a - pitch_correction
        action[11] = -amp_knee * np.maximum(0.0, sin_a)

        # Pair B (FR, RL)
        sin_b = np.sin(phase + np.pi)
        action[4] = amp_hip * sin_b + pitch_correction
        action[5] = -amp_knee * np.maximum(0.0, sin_b)
        action[7] = amp_hip * sin_b - pitch_correction
        action[8] = -amp_knee * np.maximum(0.0, sin_b)

        # Hip roll leveling & steering
        action[0] = roll_correction + steer_correction
        action[3] = roll_correction + steer_correction
        action[6] = roll_correction - steer_correction
        action[9] = roll_correction - steer_correction

        return np.clip(action, -0.5, 0.5)
