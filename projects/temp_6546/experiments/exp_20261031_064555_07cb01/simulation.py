"""Simulation and evaluation pipeline for 4-wheel rover steep rocky slope navigation.

Compares Baseline Open-Loop Control vs Reactive Torque-Vectoring Policy.
Conforms to Experiment Contract exp_20261031_064555_07cb01.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

def build_model(
    seed: int,
    incline_deg: float = 24.0,
    mu_left: float = 0.35,
    mu_right: float = 0.75,
    s_spawn: float = 1.5,
    lat_offset: float = 0.0,
    friction_type: str = "split",
    dt: float = 0.002,
) -> tuple[mujoco.MjModel, list[str]]:
    """Construct MuJoCo model for steep rocky incline and 4-wheel rover."""
    theta = np.deg2rad(incline_deg)
    L = 15.0
    T = 0.2
    cx = (L / 2.0) * np.cos(theta)
    cz = (L / 2.0) * np.sin(theta)

    x_prime = -L/2 + s_spawn
    z_prime = T/2 + 0.260
    x_world = cx + x_prime * np.cos(theta) - z_prime * np.sin(theta)
    y_world = lat_offset
    z_world = cz + x_prime * np.sin(theta) + z_prime * np.cos(theta)

    rng = np.random.default_rng(seed)
    num_rocks = 20
    rock_names = []
    rock_xml = ""

    # Surface friction patches
    if friction_type == "split":
        ramp_geoms = f"""
          <geom name="ramp_left" type="box" size="{L/2} 1.125 {T/2}" pos="0 1.125 0" friction="{mu_left:.2f} 0.005 0.0001" rgba="0.45 0.35 0.35 1"/>
          <geom name="ramp_right" type="box" size="{L/2} 1.125 {T/2}" pos="0 -1.125 0" friction="{mu_right:.2f} 0.005 0.0001" rgba="0.35 0.45 0.35 1"/>
        """
    elif friction_type == "transition":
        # Abrupt step from 0.80 lower to 0.45 upper
        ramp_geoms = f"""
          <geom name="ramp_lower" type="box" size="{L/4} 2.25 {T/2}" pos="{-L/4} 0 0" friction="{mu_right:.2f} 0.005 0.0001" rgba="0.35 0.45 0.35 1"/>
          <geom name="ramp_upper" type="box" size="{L/4} 2.25 {T/2}" pos="{L/4} 0 0" friction="{mu_left:.2f} 0.005 0.0001" rgba="0.45 0.35 0.35 1"/>
        """
    else:  # uniform
        mu_val = (mu_left + mu_right) / 2.0
        ramp_geoms = f"""
          <geom name="ramp_geom" type="box" size="{L/2} 2.25 {T/2}" pos="0 0 0" friction="{mu_val:.2f} 0.005 0.0001" rgba="0.40 0.40 0.40 1"/>
        """

    for i in range(num_rocks):
        rx = rng.uniform(-L/2 + 2.5, L/2 - 1.5)
        ry = rng.uniform(-1.5, 1.5)
        r_radius = rng.uniform(0.065, 0.105)
        rz = T/2 - r_radius * 0.40
        if friction_type == "split":
            mu_rock = mu_left if ry > 0 else mu_right
        elif friction_type == "transition":
            mu_rock = mu_right if rx < 0 else mu_left
        else:
            mu_rock = (mu_left + mu_right) / 2.0
        rname = f"rock_{i}"
        rock_names.append(rname)
        rock_xml += f'<geom name="{rname}" type="sphere" size="{r_radius:.3f}" pos="{rx:.3f} {ry:.3f} {rz:.3f}" rgba="0.55 0.45 0.38 1" friction="{mu_rock:.2f} 0.005 0.0001"/>\n'

    xml = f"""<mujoco model="rover_terrain">
      <compiler angle="radian" coordinate="local" autolimits="true"/>
      <option integrator="RK4" timestep="{dt:.4f}" gravity="0 0 -9.81" cone="elliptic" iterations="50"/>
      <default>
        <geom condim="4" solref="0.004 1" solimp="0.95 0.99 0.001"/>
      </default>
      <worldbody>
        <geom name="floor" type="plane" size="50 50 0.1" friction="0.8 0.005 0.0001" rgba="0.2 0.2 0.25 1"/>
        
        <body name="slope_ramp" pos="{cx} 0 {cz}" euler="0 {-theta} 0">
          <site name="slope_base_site" pos="{-L/2} 0 {T/2}"/>
          <geom name="ramp_curb_left" type="box" size="{L/2} 0.05 0.15" pos="0 2.25 0.15" rgba="0.5 0.3 0.3 1" friction="0.8 0.005 0.0001"/>
          <geom name="ramp_curb_right" type="box" size="{L/2} 0.05 0.15" pos="0 -2.25 0.15" rgba="0.3 0.5 0.3 1" friction="0.8 0.005 0.0001"/>
          {ramp_geoms}
          {rock_xml}
          <site name="slope_summit_site" pos="{L/2} 0 {T/2}"/>
          <site name="finish_gate" pos="{L/2} 0 {T/2 + 0.5}" type="box" size="0.1 2.25 0.4" rgba="0 0.9 0.4 0.2"/>
        </body>

        <body name="summit_platform" pos="{L*np.cos(theta) + 2.0} 0 {L*np.sin(theta)}" euler="0 0 0">
          <geom name="summit_geom" type="box" size="2.5 2.25 {T/2}" rgba="0.38 0.42 0.38 1" friction="0.8 0.005 0.0001"/>
        </body>

        <!-- 4-Wheel Rover Body -->
        <body name="rover_chassis" pos="{x_world} {y_world} {z_world}" euler="0 {-theta} 0">
          <freejoint name="rover_freejoint"/>
          <site name="rover_spawn_site" pos="0 0 0"/>
          <site name="camera_tracking_site" pos="-1.8 0 0.85" euler="0 0.35 0"/>
          
          <inertial pos="0 0 0" mass="36.0" diaginertia="1.8 3.2 3.8"/>
          <geom name="chassis_body" type="box" size="0.45 0.30 0.09" rgba="0.22 0.32 0.48 1"/>
          <geom name="chassis_mast" type="box" size="0.05 0.05 0.18" pos="0.25 0 0.21" rgba="0.3 0.3 0.35 1"/>
          <geom name="sensor_head" type="box" size="0.08 0.12 0.05" pos="0.25 0 0.32" rgba="0.15 0.85 0.95 1"/>

          <!-- Compliant Suspension (stiffness 1200 N/m, damping 80 Ns/m) -->
          <body name="susp_FL" pos="0.475 0.39 -0.08">
            <joint name="j_susp_FL" type="slide" axis="0 0 1" range="-0.10 0.10" stiffness="1200" damping="80"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_FL" pos="0 0 0">
              <joint name="j_wheel_FL" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_FL" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_FR" pos="0.475 -0.39 -0.08">
            <joint name="j_susp_FR" type="slide" axis="0 0 1" range="-0.10 0.10" stiffness="1200" damping="80"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_FR" pos="0 0 0">
              <joint name="j_wheel_FR" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_FR" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_RL" pos="-0.475 0.39 -0.08">
            <joint name="j_susp_RL" type="slide" axis="0 0 1" range="-0.10 0.10" stiffness="1200" damping="80"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_RL" pos="0 0 0">
              <joint name="j_wheel_RL" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_RL" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_RR" pos="-0.475 -0.39 -0.08">
            <joint name="j_susp_RR" type="slide" axis="0 0 1" range="-0.10 0.10" stiffness="1200" damping="80"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_RR" pos="0 0 0">
              <joint name="j_wheel_RR" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_RR" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>
          <camera name="cam_chase" pos="-2.2 0 1.1" euler="0 0.38 0" mode="trackcom"/>
        </body>
        <camera name="cam_slope_profile" pos="7.5 -7.0 4.5" euler="1.05 0 1.5708"/>
      </worldbody>
      <actuator>
        <motor name="motor_FL" joint="j_wheel_FL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_FR" joint="j_wheel_FR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_RL" joint="j_wheel_RL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_RR" joint="j_wheel_RR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
      </actuator>
    </mujoco>"""
    return mujoco.MjModel.from_xml_string(xml), rock_names

def evaluate(candidate: dict[str, Any], scenario: dict[str, Any], seed: int, run: Any) -> dict[str, Any]:
    """Execute evaluation and log metrics into run ledger."""
    controller_type = candidate.get("controller", candidate.get("id", "c_reactive_torque_vectoring"))
    incline_deg = float(scenario.get("incline_deg", 24.0))
    mu_left = float(scenario.get("mu_left", scenario.get("friction_min", 0.35)))
    mu_right = float(scenario.get("mu_right", scenario.get("friction_max", 0.75)))
    friction_type = scenario.get("friction_type", "split")
    duration = float(scenario.get("duration", 30.0))
    lat_offset = float(scenario.get("lat_offset", 0.0))
    sim_dt = float(scenario.get("dt", 0.002))

    theta = np.deg2rad(incline_deg)
    L = 15.0
    r_eff = 0.18
    mass_rover = 52.0
    g = 9.81
    summit_x = L * np.cos(theta)
    summit_z = L * np.sin(theta)

    model, rock_names = build_model(
        seed=seed,
        incline_deg=incline_deg,
        mu_left=mu_left,
        mu_right=mu_right,
        lat_offset=lat_offset,
        friction_type=friction_type,
        dt=sim_dt,
    )
    data = mujoco.MjData(model)

    control_step = int(0.02 / sim_dt)
    max_steps = int(duration / sim_dt)

    chassis_body_id = model.geom("chassis_body").id
    chassis_mast_id = model.geom("chassis_mast").id

    terrain_geom_ids = set()
    for name in ["ramp_left", "ramp_right", "ramp_lower", "ramp_upper", "ramp_geom", "ramp_curb_left", "ramp_curb_right"]:
        try:
            terrain_geom_ids.add(model.geom(name).id)
        except Exception:
            pass
    for rn in rock_names:
        terrain_geom_ids.add(model.geom(rn).id)

    wheel_jids = [model.joint(jn).id for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    wheel_qvel_addrs = [model.jnt_dofadr[jid] for jid in wheel_jids]
    susp_jids = [model.joint(jn).id for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]
    susp_qpos_addrs = [model.jnt_qposadr[jid] for jid in susp_jids]

    z_start = data.qpos[2]
    total_energy_joules = 0.0
    sum_slip = 0.0
    slip_samples = 0
    max_tilt_deg = 0.0
    wheel_var_sum = 0.0
    rolled_over = False
    reached_summit = False

    w_target = 6.2
    Kp_open = 8.0

    for step in range(max_steps):
        t = data.time

        if step % control_step == 0:
            omegas = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
            chassis_vel = data.qvel[:3]
            slope_fwd = np.array([np.cos(theta), 0, np.sin(theta)])
            vx = max(0.0, np.dot(chassis_vel, slope_fwd))
            y_pos = data.qpos[1]
            yaw_rate = data.qvel[5]
            roll_rate = data.qvel[3]

            quat = data.qpos[3:7]
            w, x, y, z = quat
            R_world_body = np.array([
                [1 - 2*(y**2 + z**2), 2*(x*y - z*w), 2*(x*z + y*w)],
                [2*(x*y + z*w), 1 - 2*(x**2 + z**2), 2*(y*z - x*w)],
                [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x**2 + y**2)]
            ])
            z_body = R_world_body[:, 2]
            cos_tilt = np.clip(z_body[2], -1.0, 1.0)
            tilt_deg = np.rad2deg(np.arccos(cos_tilt))
            if tilt_deg > max_tilt_deg:
                max_tilt_deg = tilt_deg

            # Heading error
            u_y = R_world_body[1, 0]

            wheel_speeds = np.maximum(0.0, omegas * r_eff)
            denoms = np.maximum(wheel_speeds, np.maximum(vx, 0.05))
            slips = np.clip((wheel_speeds - vx) / denoms, 0.0, 1.0)

            dzs = np.array([data.qpos[addr] for addr in susp_qpos_addrs])
            # Physics-based normal force: static gravity load shift + dynamic spring deflection
            fz_static_front = max(15.0, (mass_rover * g * np.cos(theta) * 0.5 - mass_rover * g * np.sin(theta) * 0.12) / 2.0)
            fz_static_rear = (mass_rover * g * np.cos(theta) - 2.0 * fz_static_front) / 2.0
            fz = np.maximum(5.0, - (1200.0 * dzs) + np.array([fz_static_front, fz_static_front, fz_static_rear, fz_static_rear]))

            mean_fz = np.mean(fz)
            wheel_var_sum += np.mean((fz - mean_fz)**2)
            sum_slip += np.mean(slips)
            slip_samples += 1

            if controller_type in ["c_baseline_open_loop", "baseline"]:
                # Open-loop uniform speed/torque controller
                tau_cmd = np.clip(Kp_open * (w_target - omegas) + 18.0, 0.0, 45.0)

            elif controller_type in ["c_reactive_torque_vectoring", "torque_vectoring"]:
                # Reactive Torque-Vectoring Controller:
                # 1. Normal-load proportional allocation
                tau_grav = (mass_rover * g * np.sin(theta) * r_eff) / 0.82
                total_drive = np.clip(tau_grav + 32.0 * (1.15 - vx), tau_grav, 130.0)
                fz_norm = fz / np.sum(fz)
                tau_alloc = total_drive * fz_norm

                # 2. Traction Control (Slip Regulation)
                s_target = 0.15
                s_err = np.maximum(0.0, slips - s_target)
                tau_cut = np.minimum(tau_alloc * 0.65, 25.0 * s_err)
                tau_rem = tau_alloc - tau_cut
                # Channel cut torque to rear wheels
                tau_rem[2] += tau_cut[0] * 0.75
                tau_rem[3] += tau_cut[1] * 0.75

                # 3. Dynamic Anti-Rollover Damping & Steering Vectoring
                steer = 14.0 * u_y + 8.0 * y_pos + 4.0 * yaw_rate
                steer = np.clip(steer, -8.0, 8.0)

                tau_out = tau_rem.copy()
                tau_out[0] += steer * 0.5
                tau_out[2] += steer * 0.5
                tau_out[1] -= steer
                tau_out[3] -= steer

                if abs(roll_rate) > 0.30:
                    tau_out -= 8.0 * abs(roll_rate)

                tau_cmd = np.clip(tau_out, 0.0, 45.0)

            elif controller_type in ["c_slip_only", "slip_only"]:
                # Ablation 2: Slip regulation only (uniform base, no normal load redistribution)
                tau_base = 24.0 * np.ones(4)
                s_target = 0.15
                s_err = np.maximum(0.0, slips - s_target)
                tau_cut = np.minimum(tau_base * 0.70, 25.0 * s_err)
                tau_cmd = np.clip(tau_base - tau_cut, 0.0, 45.0)

            elif controller_type in ["c_load_only", "load_only"]:
                # Ablation 3: Load allocation only (no slip throttling or roll damping)
                tau_grav = (mass_rover * g * np.sin(theta) * r_eff) / 0.82
                total_drive = np.clip(tau_grav + 32.0 * (1.15 - vx), tau_grav, 130.0)
                fz_norm = fz / np.sum(fz)
                tau_cmd = np.clip(total_drive * fz_norm, 0.0, 45.0)
            else:
                tau_cmd = 22.0 * np.ones(4)

            data.ctrl[:] = tau_cmd

        mujoco.mj_step(model, data)

        omegas_curr = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
        torques_curr = data.ctrl[:]
        mech_power = np.sum(np.maximum(0.0, torques_curr * omegas_curr))
        total_energy_joules += mech_power * sim_dt

        # Rollover check
        if max_tilt_deg > 60.0:
            rolled_over = True
            break

        for c in data.contact[:data.ncon]:
            g1, g2 = c.geom1, c.geom2
            if (g1 in [chassis_body_id, chassis_mast_id] and g2 in terrain_geom_ids) or \
               (g2 in [chassis_body_id, chassis_mast_id] and g1 in terrain_geom_ids):
                rolled_over = True
                break
        if rolled_over:
            break

        # Summit check
        chassis_x = data.qpos[0]
        chassis_z = data.qpos[2]
        if chassis_x >= summit_x - 0.5 and chassis_z >= summit_z - 0.35:
            reached_summit = True
            break

    z_final = data.qpos[2]
    delta_pe = mass_rover * g * max(0.0, z_final - z_start)
    climb_efficiency = (delta_pe / max(1.0, total_energy_joules)) * 100.0
    mean_slip = sum_slip / max(1, slip_samples)
    mean_load_var = wheel_var_sum / max(1, slip_samples)
    total_time = data.time
    ascent_velocity = max(0.0, (z_final - z_start) / (np.sin(theta) * max(0.1, total_time)))

    metrics = {
        "m_rollover_rate": 100.0 if rolled_over else 0.0,
        "m_climb_efficiency": float(climb_efficiency),
        "m_climb_success_rate": 100.0 if (reached_summit and not rolled_over) else 0.0,
        "m_mean_slip_ratio": float(mean_slip),
        "m_ascent_velocity": float(ascent_velocity),
        "ascent_velocity": float(ascent_velocity),
        "m_total_energy_consumption": float(total_energy_joules / 1000.0),
        "total_energy_kJ": float(total_energy_joules / 1000.0),
        "m_max_tilt_angle": float(max_tilt_deg),
        "m_wheel_load_variance": float(mean_load_var),
        "climb_duration_s": float(total_time),
        "final_elevation_m": float(z_final),
    }

    for k, v in metrics.items():
        run.metric(k, v)

    return metrics
