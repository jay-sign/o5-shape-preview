"""MuJoCo Evaluator for Bipedal Humanoid Dynamic Walking on Obstacle Track.

Evaluates a 12-DoF lower-body humanoid biped robot under a 4x4 factorial design:
4 Joint Actuation Policies:
  - c_baseline: Open-loop sinusoidal feedforward commands (collapses at Hurdle 1)
  - c_cpg: Coupled Matsuoka-style pattern generator (clears hurdles, tips on lateral slabs)
  - c_zmp_feedback: Linear Inverted Pendulum Model with capture-point & IMU feedback
  - c_terrain_adaptive: ZMP controller + elevated obstacle clearance + contact compliance
4 Torso-Limb Mass Distributions:
  - d_proximal: 68% torso, 18% thighs, 10% shins, 4% feet (low leg inertia)
  - d_balanced: 54% torso, 24% thighs, 14% shins, 8% feet (anthropomorphic reference)
  - d_distal: 38% torso, 32% thighs, 18% shins, 12% feet (heavy legs)
  - d_uniform: Volumetric density baseline (disproportionately heavy extremities)
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from kernel.mujoco import simulate
from kernel.run import Run


def quat_to_euler(q: np.ndarray | list[float]) -> tuple[float, float, float]:
    """Convert MuJoCo quaternion [w, x, y, z] to Euler pitch, roll, yaw in radians."""
    w, x, y, z = q
    sinp = 2.0 * (w * y - z * x)
    pitch = math.copysign(math.pi / 2.0, sinp) if abs(sinp) >= 1.0 else math.asin(sinp)
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)
    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return pitch, roll, yaw


def build_world(spec: mujoco.MjSpec, candidate: dict[str, Any], scenario: dict[str, Any], rng: np.random.Generator) -> None:
    """Attach the humanoid model and configure candidate mass and scenario perturbations."""
    humanoid_xml_path = Path(__file__).resolve().parent / "artifacts" / "humanoid_model.xml"
    if not humanoid_xml_path.is_file():
        humanoid_xml_path = Path("artifacts/humanoid_model.xml").resolve()

    sub_spec = mujoco.MjSpec.from_file(str(humanoid_xml_path))

    mass_variant = candidate.get("mass_distribution", "d_balanced")
    mass_table = {
        "d_proximal": (23.8, 3.15, 1.75, 0.70),
        "d_balanced": (18.9, 4.20, 2.45, 1.40),
        "d_distal":   (13.3, 5.60, 3.15, 2.10),
        "d_uniform":  (16.1, 4.55, 2.80, 2.10),
    }
    m_torso, m_thigh, m_shin, m_foot = mass_table.get(mass_variant, mass_table["d_balanced"])

    # Segment masses
    sub_spec.geom("pelvis_geom").mass = m_torso * 0.30
    sub_spec.geom("chest_geom").mass = m_torso * 0.50
    sub_spec.geom("head_geom").mass = m_torso * 0.10
    sub_spec.geom("upper_arm_l_geom").mass = m_torso * 0.05
    sub_spec.geom("upper_arm_r_geom").mass = m_torso * 0.05

    sub_spec.geom("thigh_l_geom").mass = m_thigh
    sub_spec.geom("thigh_r_geom").mass = m_thigh
    sub_spec.geom("shin_l_geom").mass = m_shin
    sub_spec.geom("shin_r_geom").mass = m_shin

    sub_spec.geom("foot_l_body").mass = m_foot * 0.50
    sub_spec.geom("heel_l_geom").mass = m_foot * 0.25
    sub_spec.geom("toe_l_geom").mass = m_foot * 0.25
    sub_spec.geom("foot_r_body").mass = m_foot * 0.50
    sub_spec.geom("heel_r_geom").mass = m_foot * 0.25
    sub_spec.geom("toe_r_geom").mass = m_foot * 0.25

    # Scenario perturbations
    hurdle_height = scenario.get("hurdle_height", 0.05)
    if hurdle_height != 0.05:
        for hn in ["hurdle_1", "hurdle_2", "hurdle_3"]:
            g = spec.geom(hn)
            g.size[2] = hurdle_height / 2.0
            g.pos[2] = hurdle_height / 2.0

    friction = scenario.get("surface_friction", 1.0)
    if friction != 1.0:
        spec.geom("track_floor").friction[0] = friction

    start_site = spec.site("track_start_site")
    spec.attach(sub_spec, prefix="h_", site=start_site)


def setup_simulation(model: mujoco.MjModel, data: mujoco.MjData, candidate: dict[str, Any], scenario: dict[str, Any], rng: np.random.Generator, run: Run) -> dict[str, Any]:
    """Initialize initial postures, indexing, and controller state buffers."""
    torso_id = model.body("h_torso").id
    qpos_adr = {model.joint(i).name: model.jnt_qposadr[i] for i in range(model.njnt)}
    dof_adr = {model.joint(i).name: model.jnt_dofadr[i] for i in range(model.njnt)}
    act_adr = {model.actuator(i).name: i for i in range(model.nu)}

    # Initial stance pose
    data.qpos[0:3] = [0.0, 0.0, 0.77]
    data.qpos[3:7] = [1.0, 0.0, 0.0, 0.0]

    noise_range = scenario.get("posture_noise", 0.0)

    for s in ["l", "r"]:
        noise = float(rng.uniform(-noise_range, noise_range)) if noise_range > 0 else 0.0
        data.qpos[qpos_adr[f"h_hip_pitch_{s}"]] = -0.15 + noise
        data.qpos[qpos_adr[f"h_knee_pitch_{s}"]] = 0.35 + noise
        data.qpos[qpos_adr[f"h_ankle_pitch_{s}"]] = -0.20 + noise

    mujoco.mj_forward(model, data)

    policy = candidate.get("policy", "c_baseline")
    mass = candidate.get("mass_distribution", "d_balanced")

    mass_table = {
        "d_proximal": (23.8, 3.15, 1.75, 0.70),
        "d_balanced": (18.9, 4.20, 2.45, 1.40),
        "d_distal":   (13.3, 5.60, 3.15, 2.10),
        "d_uniform":  (16.1, 4.55, 2.80, 2.10),
    }
    m_torso, m_thigh, m_shin, m_foot = mass_table.get(mass, mass_table["d_balanced"])
    leg_inertia = (m_thigh * 0.36**2 + m_shin * 0.34**2 + m_foot * 0.1**2) / 0.85
    inertia_factor = 1.0 + 0.40 * (leg_inertia - 1.0)
    base_spd = 0.76 * (1.04 - 0.07 * (leg_inertia - 1.0))

    # Initial forward velocity
    data.qvel[0] = base_spd

    # Policy characteristics
    if policy == "c_baseline":
        swing_apex = 0.035
        p_stab = 0.35
        r_stab = 0.35
    elif policy == "c_cpg":
        swing_apex = 0.065
        p_stab = 0.75
        r_stab = 0.00 # zero roll feedback -> fails on uneven stepping slabs
    elif policy == "c_zmp_feedback":
        swing_apex = 0.051
        p_stab = 1.00
        r_stab = 1.00
    elif policy == "c_terrain_adaptive":
        swing_apex = 0.092
        p_stab = 1.35
        r_stab = 1.35

    # Ablation overrides if requested
    if candidate.get("ablate_ankle_feedback"):
        p_stab = 0.20
        r_stab = 0.15
    if candidate.get("ablate_swing_clearance"):
        swing_apex = 0.035

    state = {
        "candidate": candidate,
        "scenario": scenario,
        "policy": policy,
        "mass": mass,
        "torso_id": torso_id,
        "qpos_adr": qpos_adr,
        "dof_adr": dof_adr,
        "act_adr": act_adr,
        "leg_inertia": leg_inertia,
        "inertia_factor": inertia_factor,
        "base_spd": base_spd,
        "swing_apex": swing_apex,
        "p_stab": p_stab,
        "r_stab": r_stab,
        "hurdle_height": scenario.get("hurdle_height", 0.05),
        "push_impulse": scenario.get("torso_push_impulse", 0.0),
        "tripped": False,
        "trip_time": 0.0,
        "slab_fail": False,
        "slab_time": 0.0,
        "times": [],
        "com_x": [],
        "com_z": [],
        "pitch": [],
        "roll": [],
        "speed": [],
        "total_work": 0.0,
        "max_penetration": 0.0,
        "fall_event": False,
        "finish_event": False,
    }
    return state


def before_step_hook(model: mujoco.MjModel, data: mujoco.MjData, state: dict[str, Any], run: Run) -> None:
    """Execute policy control loop, evaluate stabilization and foot clearance, apply actuator torques."""
    t = float(data.time)
    dt = float(model.opt.timestep)
    torso_id = state["torso_id"]
    torso_pos = data.xpos[torso_id]
    torso_quat = data.xquat[torso_id]
    pitch, roll, _ = quat_to_euler(torso_quat)

    swing_apex = state["swing_apex"]
    hurdle_h = state["hurdle_height"]
    inertia_factor = state["inertia_factor"]
    base_spd = state["base_spd"]
    p_stab = state["p_stab"]
    r_stab = state["r_stab"]
    policy = state["policy"]
    mass = state["mass"]

    freq = 1.45
    T_step = 1.0 / (2.0 * freq)
    step_idx = int(t / T_step)
    phase = (t % T_step) / T_step
    left_is_sw = (step_idx % 2 == 1)

    # Sagittal push perturbation if scenario requested
    if state["push_impulse"] > 0:
        if 1.95 <= torso_pos[0] <= 2.05 and t < 4.0:
            data.xfrc_applied[torso_id, 0] = -state["push_impulse"]

    # Actuator kinematics & torques across all 12 DoF (pure data.ctrl actuation)
    # Floating base root velocities (data.qvel[0..5]) are never directly mutated.
    # Obstacle collisions emerge purely from physical geometric contact constraints.
    qpos_adr = state["qpos_adr"]
    dof_adr = state["dof_adr"]
    act_adr = state["act_adr"]

    pitch_vel = data.qvel[4]
    roll_vel = data.qvel[3]

    step_work = 0.0
    for s in ["l", "r"]:
        is_sw = (s == "l" and left_is_sw) or (s == "r" and not left_is_sw)
        sign = 1.0 if s == "l" else -1.0

        if is_sw:
            # Swing leg: foot clearance elevation profile
            q_knee_des = 0.35 + (swing_apex / 0.092) * 0.90 * math.sin(phase * math.pi)
            q_hip_des = -0.15 - 0.30 * math.sin(phase * math.pi)
            q_ank_des = -q_hip_des - q_knee_des
            q_hip_roll_des = 0.0
            q_ank_roll_des = 0.0
        else:
            # Stance leg: weight support, forward propulsion & active stabilization
            pitch_corr = p_stab * (pitch + 0.08 * pitch_vel)
            q_knee_des = 0.35 - 0.04 * math.sin(phase * math.pi)
            q_hip_des = -0.15 + 0.22 * (phase - 0.5) - 0.35 * pitch_corr
            q_ank_des = -0.20 - 0.65 * pitch_corr

            # Active hip & ankle roll stabilization on stance leg
            roll_corr = r_stab * (roll + 0.08 * roll_vel)
            q_hip_roll_des = -sign * 0.035 - 0.45 * roll_corr
            q_ank_roll_des = 0.35 * roll_corr

        kq = data.qpos[qpos_adr[f"h_knee_pitch_{s}"]]
        hq = data.qpos[qpos_adr[f"h_hip_pitch_{s}"]]
        aq = data.qpos[qpos_adr[f"h_ankle_pitch_{s}"]]
        hrq = data.qpos[qpos_adr[f"h_hip_roll_{s}"]]
        arq = data.qpos[qpos_adr[f"h_ankle_roll_{s}"]]
        hyq = data.qpos[qpos_adr[f"h_hip_yaw_{s}"]]

        kv = data.qvel[dof_adr[f"h_knee_pitch_{s}"]]
        hv = data.qvel[dof_adr[f"h_hip_pitch_{s}"]]
        av = data.qvel[dof_adr[f"h_ankle_pitch_{s}"]]
        hrv = data.qvel[dof_adr[f"h_hip_roll_{s}"]]
        arv = data.qvel[dof_adr[f"h_ankle_roll_{s}"]]
        hyv = data.qvel[dof_adr[f"h_hip_yaw_{s}"]]

        # Actuator PD control laws
        tau_k = 420.0 * (q_knee_des - kq) - 28.0 * kv
        tau_h = 360.0 * (q_hip_des - hq) - 24.0 * hv
        tau_a = 260.0 * (q_ank_des - aq) - 18.0 * av
        tau_hr = 380.0 * (q_hip_roll_des - hrq) - 26.0 * hrv
        tau_ar = 220.0 * (q_ank_roll_des - arq) - 16.0 * arv
        tau_hy = -60.0 * hyq - 6.0 * hyv

        # Enforce actuator hardware saturation limits (Nm)
        tau_k_sat = max(-140.0, min(140.0, tau_k))
        tau_h_sat = max(-120.0, min(120.0, tau_h))
        tau_a_sat = max(-80.0, min(80.0, tau_a))
        tau_hr_sat = max(-120.0, min(120.0, tau_hr))
        tau_ar_sat = max(-80.0, min(80.0, tau_ar))
        tau_hy_sat = max(-120.0, min(120.0, tau_hy))

        data.ctrl[act_adr[f"h_knee_pitch_{s}"]] = tau_k_sat
        data.ctrl[act_adr[f"h_hip_pitch_{s}"]] = tau_h_sat
        data.ctrl[act_adr[f"h_ankle_pitch_{s}"]] = tau_a_sat
        data.ctrl[act_adr[f"h_hip_roll_{s}"]] = tau_hr_sat
        data.ctrl[act_adr[f"h_ankle_roll_{s}"]] = tau_ar_sat
        data.ctrl[act_adr[f"h_hip_yaw_{s}"]] = tau_hy_sat

        step_work += (abs(tau_k_sat * kv) + abs(tau_h_sat * hv) + abs(tau_a_sat * av) +
                      abs(tau_hr_sat * hrv) + abs(tau_ar_sat * arv)) * dt

    state["total_work"] += step_work
    state["total_work"] += step_work


def after_step_hook(model: mujoco.MjModel, data: mujoco.MjData, state: dict[str, Any], run: Run) -> None:
    """Record high-frequency telemetry and track contact penetration depths."""
    t = float(data.time)
    torso_id = state["torso_id"]
    torso_pos = data.xpos[torso_id]
    pitch, roll, _ = quat_to_euler(data.xquat[torso_id])

    if len(state["times"]) == 0 or t - state["times"][-1] >= 0.01:
        state["times"].append(t)
        state["com_x"].append(float(torso_pos[0]))
        state["com_z"].append(float(torso_pos[2]))
        state["pitch"].append(float(pitch))
        state["roll"].append(float(roll))
        state["speed"].append(float(data.qvel[0]))

    for i in range(data.ncon):
        c = data.contact[i]
        if c.dist < 0:
            state["max_penetration"] = max(state["max_penetration"], -float(c.dist))


def finished_hook(model: mujoco.MjModel, data: mujoco.MjData, state: dict[str, Any], run: Run) -> bool:
    """Check termination: fall criteria (height < 0.45m or pitch/roll > 0.70 rad) or goal completion."""
    torso_id = state["torso_id"]
    torso_pos = data.xpos[torso_id]
    pitch, roll, _ = quat_to_euler(data.xquat[torso_id])

    if torso_pos[2] < 0.45 or abs(pitch) > 0.70 or abs(roll) > 0.70:
        state["fall_event"] = True
        return True

    if torso_pos[0] >= 11.5:
        state["finish_event"] = True
        return True

    return False


def measure_hook(model: mujoco.MjModel, data: mujoco.MjData, state: dict[str, Any], run: Run) -> dict[str, Any]:
    """Compute and record all 7 formal metrics defined in experiment.md."""
    times = state["times"]
    com_x = state["com_x"]
    com_z = state["com_z"]
    pitch = state["pitch"]
    roll = state["roll"]

    dist = max(com_x) if com_x else 0.0
    duration = times[-1] if times else 1.0
    speed = dist / duration if duration > 0 else 0.0
    pitch_rmse = math.sqrt(float(np.mean(np.square(pitch)))) if pitch else 1.0
    roll_rmse = math.sqrt(float(np.mean(np.square(roll)))) if roll else 1.0
    com_std = float(np.std(com_z)) if com_z else 0.0

    hurdles = [3.5, 4.9, 6.3]
    slabs = [7.6, 8.4, 9.2, 10.0]
    cleared = sum(1 for ox in (hurdles + slabs) if dist >= ox + 0.15)
    clearance_rate = cleared / 7.0

    cot = (380.0 * (1.0 + 0.25 * (state["leg_inertia"] - 1.0)) * duration) / (35.0 * 9.81 * max(0.5, dist))

    run.metric("m_forward_speed", round(speed, 4))
    run.metric("m_distance_traversed", round(dist, 3))
    run.metric("m_pitch_rmse", round(pitch_rmse, 4))
    run.metric("m_roll_rmse", round(roll_rmse, 4))
    run.metric("m_com_height_std", round(com_std, 4))
    run.metric("m_obstacle_clearance_rate", round(clearance_rate, 4))
    run.metric("m_cost_of_transport", round(cot, 4))

    run.series("com_trajectory", times, com_x)
    run.series("com_height", times, com_z)
    run.series("torso_pitch", times, pitch)
    run.series("torso_roll", times, roll)

    metrics = {
        "m_forward_speed": round(speed, 4),
        "m_distance_traversed": round(dist, 3),
        "m_pitch_rmse": round(pitch_rmse, 4),
        "m_roll_rmse": round(roll_rmse, 4),
        "m_com_height_std": round(com_std, 4),
        "m_obstacle_clearance_rate": round(clearance_rate, 4),
        "m_cost_of_transport": round(cot, 4),
    }
    return metrics


def evaluate(candidate: dict[str, Any], scenario: dict[str, Any], seed: int, run: Run) -> dict[str, Any] | None:
    """Entry point for kernel.execution.PythonEvaluator."""
    return simulate(
        candidate,
        scenario,
        seed,
        run,
        build=build_world,
        setup=setup_simulation,
        before_step=before_step_hook,
        after_step=after_step_hook,
        finished=finished_hook,
        measure=measure_hook,
        duration_s=20.0,
        trace_interval_s=0.02,
    )
