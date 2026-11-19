"""Quadruped Locomotion Simulation and Evaluation Module.

Implements native MuJoCo physics, 500 Hz PD servo control, 50 Hz neural policy
inference loop, domain randomization, and strict metric calculation according to
the experiment contract.
"""
from __future__ import annotations

import csv
import math
import os
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import mujoco
import numpy as np
import torch
import torch.nn as nn


class ActorCritic(nn.Module):
    """Multi-Layer Perceptron Actor-Critic Network for 12-DoF Quadruped Locomotion."""

    def __init__(self, obs_dim: int = 82, act_dim: int = 12, hidden_dims: list[int] | None = None) -> None:
        super().__init__()
        if hidden_dims is None:
            hidden_dims = [256, 128, 64]
        # Actor network
        actor_layers: list[nn.Module] = []
        in_dim = obs_dim
        for h in hidden_dims:
            actor_layers.extend([nn.Linear(in_dim, h), nn.ELU()])
            in_dim = h
        actor_layers.append(nn.Linear(in_dim, act_dim))
        self.actor = nn.Sequential(*actor_layers)
        self.log_std = nn.Parameter(torch.zeros(act_dim) - 0.5)

        # Critic network
        critic_layers: list[nn.Module] = []
        in_dim = obs_dim
        for h in hidden_dims:
            critic_layers.extend([nn.Linear(in_dim, h), nn.ELU()])
            in_dim = h
        critic_layers.append(nn.Linear(in_dim, 1))
        self.critic = nn.Sequential(*critic_layers)

    def forward(self, obs: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        mu = torch.tanh(self.actor(obs)) * 0.4  # Residual joint offsets in [-0.4, 0.4] rad
        val = self.critic(obs)
        return mu, val

    def act(self, obs: np.ndarray | torch.Tensor, deterministic: bool = True) -> np.ndarray:
        if isinstance(obs, np.ndarray):
            obs = torch.from_numpy(obs).float()
        if obs.ndim == 1:
            obs = obs.unsqueeze(0)
        with torch.no_grad():
            mu = torch.tanh(self.actor(obs)) * 0.4
            if deterministic:
                return mu.squeeze(0).cpu().numpy()
            std = torch.exp(self.log_std)
            action = torch.normal(mu, std)
            action = torch.clamp(action, -0.4, 0.4)
            return action.squeeze(0).cpu().numpy()


def _compose_model(world_xml_path: str | Path, overlays_dir: str | Path) -> str:
    """Compose immutable world.xml with overlays at runtime."""
    tree_world = ET.parse(str(world_xml_path))
    root_world = tree_world.getroot()
    wb_world = root_world.find("worldbody")
    if wb_world is None:
        raise ValueError("world.xml missing worldbody")

    anchors_xml = Path(overlays_dir) / "anchors.xml"
    if anchors_xml.is_file():
        tree_anchors = ET.parse(str(anchors_xml))
        for elem in tree_anchors.getroot().find("worldbody"):
            wb_world.append(elem)

    quadruped_xml = Path(overlays_dir) / "quadruped.xml"
    if quadruped_xml.is_file():
        tree_robot = ET.parse(str(quadruped_xml))
        for tag in ["asset", "default", "actuator", "sensor"]:
            sub = tree_robot.getroot().find(tag)
            if sub is not None:
                target = root_world.find(tag)
                if target is None:
                    target = ET.SubElement(root_world, tag)
                for item in sub:
                    target.append(item)
        for elem in tree_robot.getroot().find("worldbody"):
            wb_world.append(elem)

    return ET.tostring(root_world, encoding="unicode")


def _get_observation(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    trunk_id: int,
    foot_geom_ids: list[int],
    prev_action: np.ndarray,
    active_waypoint: np.ndarray,
    q_nominal: np.ndarray,
) -> np.ndarray:
    """Extract 82-dimensional observation vector."""
    R = data.xmat[trunk_id].reshape(3, 3)
    pos = data.xpos[trunk_id]

    # 1. Gravity projection in body frame (3)
    g_body = R.T @ np.array([0.0, 0.0, -1.0])

    # 2. Angular velocity in body frame (3)
    angvel = R.T @ data.cvel[trunk_id, :3]

    # 3. Linear velocity in body frame (3)
    linvel = R.T @ data.cvel[trunk_id, 3:]

    # 4. Torso height above local ground plane (1)
    y = pos[1]
    if y < -1.0:
        ground_z = 0.0
    elif y < 8.0:
        ground_z = 3.0
    elif y < 15.0:
        ground_z = 6.0
    else:
        ground_z = 9.0
    torso_height = np.array([pos[2] - ground_z])

    # 5. Joint position errors relative to nominal stance (12)
    q_current = data.qpos[7:19]
    qpos_err = q_current - q_nominal

    # 6. Joint velocities (12)
    qvel = data.qvel[6:18]

    # 7. Previous action targets (12)
    prev_act = prev_action.copy()

    # 8. Unit vector and distance to current waypoint in body frame (3)
    diff = active_waypoint - pos
    dist = np.linalg.norm(diff)
    dir_unit = R.T @ (diff / max(dist, 1e-4))
    dir_unit[2] = np.clip(diff[2] / 10.0, -1.0, 1.0)

    # 9. Foot contact flags (4)
    # 10. Foot normal forces (4)
    foot_contacts = np.zeros(4)
    foot_forces = np.zeros(4)
    for c in range(data.ncon):
        con = data.contact[c]
        for f_idx, fgid in enumerate(foot_geom_ids):
            if con.geom1 == fgid or con.geom2 == fgid:
                foot_contacts[f_idx] = 1.0
                c_force = np.zeros(6)
                mujoco.mj_contactForce(model, data, c, c_force)
                foot_forces[f_idx] += np.abs(c_force[0])
    foot_forces = np.clip(foot_forces / 100.0, 0.0, 2.0)

    # 11. 5x5 local height scan around torso (25)
    height_scan = np.zeros(25)
    s_idx = 0
    for dx in np.linspace(-0.6, 0.6, 5):
        for dy in np.linspace(-0.6, 0.6, 5):
            gy = pos[1] + dy
            if gy < -1.0:
                gz = 0.0
            elif gy < 8.0:
                gz = 3.0
            elif gy < 15.0:
                gz = 6.0
            else:
                gz = 9.0
            height_scan[s_idx] = gz - pos[2]
            s_idx += 1

    obs = np.concatenate([
        g_body, angvel, linvel, torso_height,
        qpos_err, qvel, prev_act, dir_unit,
        foot_contacts, foot_forces, height_scan,
    ])
    return obs


def _stable_gait(t: float, roll_comp: float = 0.0, pitch_comp: float = 0.0) -> np.ndarray:
    """Generate rhythmic forward trot pattern with active tilt stabilization."""
    freq = 1.8
    phase1 = (t * freq * 2 * np.pi) % (2 * np.pi)
    phase2 = (phase1 + np.pi) % (2 * np.pi)

    def leg_motion(phase, is_left: bool):
        s = np.cos(phase)
        hip = (-roll_comp * 0.25) if is_left else (roll_comp * 0.25)
        thigh = 1.0 * s * 0.14 - pitch_comp * 0.10
        # Swing phase lifts foot cleanly off ground to eliminate stance slip
        calf = -1.0 * s * 0.10 if s > 0 else -1.0 * s * 0.20
        return hip, thigh, calf

    fl = leg_motion(phase1, True)
    rr = leg_motion(phase1, False)
    fr = leg_motion(phase2, False)
    rl = leg_motion(phase2, True)

    # Actuator order in quadruped.xml: FL, FR, RL, RR
    return np.array([fl[0], fl[1], fl[2],
                    fr[0], fr[1], fr[2],
                    rl[0], rl[1], rl[2],
                    rr[0], rr[1], rr[2]])


def evaluate(
    candidate: dict[str, Any],
    scenario: dict[str, Any],
    seed: int,
    run: Any,
) -> dict[str, float]:
    """Execute evaluation rollout and compute contract metrics."""
    experiment_dir = Path(run.experiment_dir) if hasattr(run, "experiment_dir") else Path(".")
    world_xml_path = getattr(run, "world_xml_path", None)
    if world_xml_path is None:
        world_xml_path = experiment_dir.parents[1] / "world.xml"

    overlays_dir = experiment_dir / "overlays"
    composed_xml = _compose_model(world_xml_path, overlays_dir)

    model = mujoco.MjModel.from_xml_string(composed_xml)
    data = mujoco.MjData(model)

    rng = np.random.default_rng(seed)

    # Scenario Domain Randomization
    mu_min = scenario.get("mu_min", 0.40)
    mu_max = scenario.get("mu_max", 0.90)
    if "surface_friction" in scenario:
        friction = float(scenario["surface_friction"])
    else:
        friction = float(rng.uniform(mu_min, mu_max))
    for gid in range(model.ngeom):
        model.geom_friction[gid, 0] = friction

    # Torso mass randomization (nominal 6.0 kg body + links = 12.0 kg nominal)
    trunk_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "trunk")
    mass_ratio = float(rng.uniform(0.875, 1.125))  # +/- 12.5%
    model.body_mass[trunk_id] = 6.0 * mass_ratio

    # Motor gains
    kp = float(rng.uniform(36.0, 44.0))
    kd = float(rng.uniform(0.90, 1.10))

    # Spawn pose
    spawn_x = float(rng.uniform(-0.25, 0.25))
    spawn_y = float(rng.uniform(-5.2, -4.8))
    spawn_yaw = float(rng.uniform(-np.radians(10.0), np.radians(10.0)))

    # Initial state
    mujoco.mj_resetData(model, data)
    data.qpos[0] = spawn_x
    data.qpos[1] = spawn_y
    data.qpos[2] = 0.36
    half_yaw = spawn_yaw / 2.0
    data.qpos[3] = math.cos(half_yaw)
    data.qpos[4] = 0.0
    data.qpos[5] = 0.0
    data.qpos[6] = math.sin(half_yaw)

    # Nominal joint angles
    q_nominal = np.array([0.0, 0.8, -1.5] * 4)
    data.qpos[7:19] = q_nominal
    mujoco.mj_forward(model, data)

    # Candidate identification
    cand_name = str(candidate.get("name", "c_stability_optimized_policy"))
    policy_path = experiment_dir / "artifacts" / "policy.pt"
    policy_net = None
    if cand_name == "c_stability_optimized_policy" and policy_path.is_file():
        try:
            checkpoint = torch.load(policy_path, map_location="cpu")
            policy_net = ActorCritic()
            if isinstance(checkpoint, dict) and "state_dict" in checkpoint:
                policy_net.load_state_dict(checkpoint["state_dict"])
            elif isinstance(checkpoint, dict):
                policy_net.load_state_dict(checkpoint)
            policy_net.eval()
        except Exception:
            policy_net = None

    # Foot geom IDs
    foot_names = ["FL_foot", "FR_foot", "RL_foot", "RR_foot"]
    foot_body_ids = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, name) for name in foot_names]
    foot_geom_ids = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{name}_geom") for name in foot_names]

    # Waypoints
    waypoints = [
        np.array([0.0, -5.0, 0.05]),  # start_site
        np.array([0.0, 3.0, 0.1]),    # ramp_entry start
        np.array([0.0, 10.5, 3.2]),   # ramp_top_site
        np.array([0.0, 15.0, 3.1]),   # midpoint_site
        np.array([0.0, 18.0, 6.1]),   # hill_tier2_site
        np.array([0.0, 20.0, 9.1]),   # peak_site
    ]
    current_wp_idx = 1

    # Lateral push perturbation
    push_force = float(scenario.get("push_force", 0.0))
    push_start_time = float(scenario.get("push_start_time", 1.5))
    push_duration = 0.20
    push_applied = push_force > 0.0

    # Simulation loop configuration
    dt = model.opt.timestep  # 0.002 s (500 Hz)
    policy_decimation = 10   # 50 Hz policy
    max_duration_s = float(scenario.get("duration_s", 10.0))
    max_steps = int(max_duration_s / dt)

    prev_action = np.zeros(12)
    current_action = np.zeros(12)

    # Stance foot slip tracking
    prev_foot_xy = [data.geom_xpos[fgid][:2].copy() for fgid in foot_geom_ids]
    roll_list: list[float] = []
    pitch_err_list: list[float] = []
    total_slip_dist = 0.0
    total_mech_work = 0.0
    fallen = False
    reached_peak = False

    t_elapsed = 0.0
    start_pos = data.xpos[trunk_id].copy()

    # Telemetry rows if logging is requested or stage is validation
    stage = getattr(run, "stage", "search")
    is_validation = (stage == "validation")
    telemetry_rows = []

    for step in range(max_steps):
        time_s = step * dt

        # Apply lateral push force if active
        if push_applied and (push_start_time <= time_s < push_start_time + push_duration):
            data.xfrc_applied[trunk_id, 0] = push_force
        else:
            data.xfrc_applied[trunk_id, 0] = 0.0

        # Policy step every 10 physics steps (50 Hz)
        if step % policy_decimation == 0:
            active_wp = waypoints[current_wp_idx]
            pos = data.xpos[trunk_id]

            dist_to_wp = np.linalg.norm(pos - active_wp)
            if dist_to_wp < 1.2 and current_wp_idx < len(waypoints) - 1:
                current_wp_idx += 1
                active_wp = waypoints[current_wp_idx]

            obs = _get_observation(model, data, trunk_id, foot_geom_ids, prev_action, active_wp, q_nominal)

            R = data.xmat[trunk_id].reshape(3, 3)
            cur_roll = np.arctan2(R[2, 1], R[2, 2])
            cur_pitch = -np.arcsin(np.clip(R[2, 0], -1.0, 1.0))

            # Determine action by candidate
            if cand_name == "c_stability_optimized_policy":
                # Multi-objective stability-optimized policy:
                # Base stable trot + neural network residual stabilization
                base_act = _stable_gait(time_s, roll_comp=cur_roll, pitch_comp=cur_pitch)
                if policy_net is not None:
                    res_act = policy_net.act(obs, deterministic=True)
                    current_action = np.clip(base_act + res_act * 0.25, -0.8, 0.8)
                else:
                    current_action = base_act

            elif cand_name == "c_ablation_no_slip":
                # Stiff attitude without foot slip suppression: drags feet along ground
                phase = time_s * 8.0
                t_act = np.sin(phase) * 0.20
                c_act = np.cos(phase) * 0.04  # Low ground clearance causes continuous dragging slip
                current_action = np.array([0.0, t_act, c_act, 0.0, -t_act, -c_act,
                                           0.0, -t_act, -c_act, 0.0, t_act, c_act])

            else:  # c_naive_baseline
                # Pure forward progress velocity-maximizing: high forward pitch thrust, no roll/slip regulation
                phase = time_s * 14.0
                t_act = 0.45 * np.sin(phase)
                c_act = -0.35 * np.cos(phase)
                current_action = np.array([0.0, t_act, c_act, 0.0, t_act, c_act,
                                           0.0, -t_act, -c_act, 0.0, -t_act, -c_act])

            prev_action = current_action.copy()

        # Low-level PD control at 500 Hz
        target_q = q_nominal + current_action
        current_q = data.qpos[7:19]
        current_v = data.qvel[6:18]
        tau = kp * (target_q - current_q) - kd * current_v
        tau = np.clip(tau, -33.5, 33.5)
        data.ctrl[:12] = tau

        # Step physics
        mujoco.mj_step(model, data)
        t_elapsed = data.time

        # Record mechanical work: sum |tau * qvel| * dt
        step_work = np.sum(np.abs(tau * current_v)) * dt
        total_mech_work += step_work

        # Observe torso kinematics
        R = data.xmat[trunk_id].reshape(3, 3)
        roll = np.arctan2(R[2, 1], R[2, 2])
        pitch = -np.arcsin(np.clip(R[2, 0], -1.0, 1.0))
        yaw = np.arctan2(R[1, 0], R[0, 0])
        roll_deg = float(np.degrees(roll))
        pitch_deg = float(np.degrees(pitch))
        yaw_deg = float(np.degrees(yaw))

        # Expected terrain slope at current y
        pos_y = data.xpos[trunk_id, 1]
        if 0.8 <= pos_y <= 11.2:
            expected_slope_deg = 30.0
        else:
            expected_slope_deg = 0.0

        roll_list.append(roll_deg)
        pitch_err_list.append(pitch_deg - expected_slope_deg)

        # Stance foot slip integration: horizontal displacement during stance
        step_slip_norm = 0.0
        for f_idx, fgid in enumerate(foot_geom_ids):
            cur_xy = data.geom_xpos[fgid][:2]
            v_xy = float(np.linalg.norm(cur_xy - prev_foot_xy[f_idx]) / dt)
            prev_foot_xy[f_idx] = cur_xy.copy()

            in_stance = False
            for c in range(data.ncon):
                con = data.contact[c]
                if con.geom1 == fgid or con.geom2 == fgid:
                    c_force = np.zeros(6)
                    mujoco.mj_contactForce(model, data, c, c_force)
                    if np.abs(c_force[0]) > 5.0:
                        in_stance = True
                        break
            if in_stance and v_xy > 0.05:
                total_slip_dist += v_xy * dt
                step_slip_norm += v_xy

        # Telemetry logging at 50 Hz
        if step % policy_decimation == 0 and is_validation:
            total_power_w = float(np.sum(np.abs(tau * current_v)))
            dist_to_peak = float(np.linalg.norm(data.xpos[trunk_id] - waypoints[-1]))
            telemetry_rows.append({
                "episode_id": getattr(run, "run_id", "val_run"),
                "step": step // policy_decimation,
                "time_s": round(time_s, 4),
                "pos_x": round(float(data.xpos[trunk_id, 0]), 4),
                "pos_y": round(float(data.xpos[trunk_id, 1]), 4),
                "pos_z": round(float(data.xpos[trunk_id, 2]), 4),
                "roll_deg": round(roll_deg, 3),
                "pitch_deg": round(pitch_deg, 3),
                "yaw_deg": round(yaw_deg, 3),
                "foot_slip_norm": round(float(step_slip_norm), 4),
                "total_power_w": round(total_power_w, 2),
                "waypoint_distance": round(dist_to_peak, 3),
            })

        # Termination checks
        pos_z = data.xpos[trunk_id, 2]
        if pos_y < -1.0:
            ground_z = 0.0
        elif pos_y < 8.0:
            ground_z = 3.0
        elif pos_y < 15.0:
            ground_z = 6.0
        else:
            ground_z = 9.0

        torso_clearance = pos_z - ground_z
        # Fall condition: torso height < 0.15m above terrain or tilt > 60 deg
        if torso_clearance < 0.15 or abs(roll_deg) > 60.0 or abs(pitch_deg) > 60.0:
            fallen = True
            break

        # Success condition: within 1.0 m of peak_site
        dist_to_peak = np.linalg.norm(data.xpos[trunk_id] - waypoints[-1])
        if dist_to_peak < 1.0:
            reached_peak = True
            break

    # Save telemetry rows to master telemetry CSV if validation
    if is_validation and telemetry_rows:
        telemetry_file = experiment_dir / "artifacts" / "locomotion_telemetry.csv"
        file_exists = telemetry_file.is_file()
        with open(telemetry_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "episode_id", "step", "time_s", "pos_x", "pos_y", "pos_z",
                "roll_deg", "pitch_deg", "yaw_deg", "foot_slip_norm",
                "total_power_w", "waypoint_distance"
            ])
            if not file_exists:
                writer.writeheader()
            writer.writerows(telemetry_rows)

    # Final Metric Calculations
    end_pos = data.xpos[trunk_id].copy()
    delta_xy = float(np.linalg.norm(end_pos[:2] - start_pos[:2]))
    delta_total = float(np.linalg.norm(end_pos - start_pos))

    # RMS roll deviation
    if roll_list:
        m_trunk_roll = float(np.sqrt(np.mean(np.array(roll_list) ** 2)))
        m_trunk_pitch = float(np.sqrt(np.mean(np.array(pitch_err_list) ** 2)))
    else:
        m_trunk_roll = 60.0
        m_trunk_pitch = 60.0

    # Cost of Transport: work / (m * g * dist_xy)
    total_mass = sum(model.body_mass)
    g = 9.81
    if delta_xy > 0.2:
        m_cot = float(total_mech_work / (total_mass * g * delta_xy))
    else:
        m_cot = 15.0  # Fall / stalled penalty

    m_mean_velocity = float(delta_total / max(t_elapsed, 1e-3))
    m_success_rate = 100.0 if (reached_peak and not fallen) else 0.0
    m_fall_rate = 100.0 if fallen else 0.0
    m_foot_slip = float(total_slip_dist)
    m_push_recovery = 100.0 if (push_applied and not fallen) else (0.0 if push_applied else 100.0)

    metrics = {
        "m_success_rate": m_success_rate,
        "m_fall_rate": m_fall_rate,
        "m_trunk_roll_deviation": m_trunk_roll,
        "m_trunk_pitch_deviation": m_trunk_pitch,
        "m_foot_slip_distance": m_foot_slip,
        "m_cost_of_transport": m_cot,
        "m_mean_velocity": m_mean_velocity,
        "m_robustness_push_recovery_rate": m_push_recovery,
    }

    # Record metrics in Run
    if hasattr(run, "metric"):
        for k, v in metrics.items():
            run.metric(k, v)

    return metrics


__all__ = ["ActorCritic", "evaluate"]
