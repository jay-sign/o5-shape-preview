import mujoco
import numpy as np

def run_rollout(controller_type, seed, incline_deg=24.0, mu_left=0.35, mu_right=0.75, duration=30.0, s_spawn=1.5):
    theta = np.deg2rad(incline_deg)
    L = 15.0
    T = 0.2
    cx = (L / 2.0) * np.cos(theta)
    cz = (L / 2.0) * np.sin(theta)

    x_prime = -L/2 + s_spawn
    z_prime = T/2 + 0.230
    x_world = cx + x_prime * np.cos(theta) - z_prime * np.sin(theta)
    y_world = 0.0
    z_world = cz + x_prime * np.sin(theta) + z_prime * np.cos(theta)

    rng = np.random.default_rng(seed)
    rock_xml = ""
    num_rocks = 24
    rock_names = []
    for i in range(num_rocks):
        rx = rng.uniform(-L/2 + 2.0, L/2 - 1.0)
        ry = rng.uniform(-1.6, 1.6)
        r_radius = rng.uniform(0.06, 0.12)
        rz = T/2 + r_radius * 0.45
        mu_rock = mu_left if ry > 0 else mu_right
        rname = f"rock_{i}"
        rock_names.append(rname)
        rock_xml += f'<geom name="{rname}" type="sphere" size="{r_radius:.3f}" pos="{rx:.3f} {ry:.3f} {rz:.3f}" rgba="0.55 0.45 0.38 1" friction="{mu_rock:.2f} 0.005 0.0001"/>\n'

    xml = f"""<mujoco model="rover_terrain">
      <compiler angle="radian" coordinate="local" autolimits="true"/>
      <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81" cone="elliptic" iterations="50"/>
      <default>
        <geom condim="4" solref="0.004 1" solimp="0.95 0.99 0.001"/>
      </default>
      <worldbody>
        <geom name="floor" type="plane" size="50 50 0.1" friction="0.8 0.005 0.0001" rgba="0.2 0.2 0.25 1"/>
        
        <body name="slope_ramp" pos="{cx} 0 {cz}" euler="0 {-theta} 0">
          <site name="slope_base_site" pos="{-L/2} 0 {T/2}"/>
          <geom name="ramp_left" type="box" size="{L/2} 1.125 {T/2}" pos="0 1.125 0" friction="{mu_left:.2f} 0.005 0.0001" rgba="0.45 0.35 0.35 1"/>
          <geom name="ramp_right" type="box" size="{L/2} 1.125 {T/2}" pos="0 -1.125 0" friction="{mu_right:.2f} 0.005 0.0001" rgba="0.35 0.45 0.35 1"/>
          {rock_xml}
          <site name="slope_summit_site" pos="{L/2} 0 {T/2}"/>
        </body>

        <body name="summit_platform" pos="{L*np.cos(theta) + 2.0} 0 {L*np.sin(theta)}" euler="0 0 0">
          <geom name="summit_geom" type="box" size="2.0 2.25 {T/2}" rgba="0.38 0.42 0.38 1" friction="0.8 0.005 0.0001"/>
        </body>

        <body name="rover_chassis" pos="{x_world} {y_world} {z_world}" euler="0 {-theta} 0">
          <freejoint name="rover_freejoint"/>
          <site name="rover_spawn_site" pos="0 0 0"/>
          <site name="camera_tracking_site" pos="-1.8 0 0.8" euler="0 0.35 0"/>
          <inertial pos="0 0 0" mass="36.0" diaginertia="1.8 3.2 3.8"/>
          <geom name="chassis_body" type="box" size="0.45 0.30 0.12" rgba="0.22 0.32 0.48 1"/>
          <geom name="chassis_mast" type="box" size="0.05 0.05 0.18" pos="0.25 0 0.21" rgba="0.3 0.3 0.35 1"/>

          <body name="susp_FL" pos="0.475 0.39 -0.05">
            <joint name="j_susp_FL" type="slide" axis="0 0 1" range="-0.08 0.08" stiffness="3500" damping="180"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_FL" pos="0 0 0">
              <joint name="j_wheel_FL" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_FL" type="cylinder" size="0.18 0.05" euler="{np.pi/2} 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_FR" pos="0.475 -0.39 -0.05">
            <joint name="j_susp_FR" type="slide" axis="0 0 1" range="-0.08 0.08" stiffness="3500" damping="180"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_FR" pos="0 0 0">
              <joint name="j_wheel_FR" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_FR" type="cylinder" size="0.18 0.05" euler="{np.pi/2} 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_RL" pos="-0.475 0.39 -0.05">
            <joint name="j_susp_RL" type="slide" axis="0 0 1" range="-0.08 0.08" stiffness="3500" damping="180"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_RL" pos="0 0 0">
              <joint name="j_wheel_RL" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_RL" type="cylinder" size="0.18 0.05" euler="{np.pi/2} 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>

          <body name="susp_RR" pos="-0.475 -0.39 -0.05">
            <joint name="j_susp_RR" type="slide" axis="0 0 1" range="-0.08 0.08" stiffness="3500" damping="180"/>
            <geom type="cylinder" size="0.02 0.03" rgba="0.3 0.3 0.3 1" mass="0.5"/>
            <body name="wheel_RR" pos="0 0 0">
              <joint name="j_wheel_RR" type="hinge" axis="0 1 0" damping="0.05"/>
              <geom name="geom_wheel_RR" type="cylinder" size="0.18 0.05" euler="{np.pi/2} 0 0" mass="3.5" friction="0.1 0.005 0.0001" rgba="0.12 0.12 0.14 1"/>
            </body>
          </body>
        </body>
      </worldbody>
      <actuator>
        <motor name="motor_FL" joint="j_wheel_FL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_FR" joint="j_wheel_FR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_RL" joint="j_wheel_RL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor name="motor_RR" joint="j_wheel_RR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
      </actuator>
    </mujoco>"""

    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)

    dt = model.opt.timestep
    control_step = 10
    r_eff = 0.18
    mass_rover = 52.0
    g = 9.81
    z_start = data.qpos[2]

    chassis_body_id = model.geom("chassis_body").id
    chassis_mast_id = model.geom("chassis_mast").id
    terrain_geom_ids = set([model.geom("ramp_left").id, model.geom("ramp_right").id] + [model.geom(rn).id for rn in rock_names])

    wheel_jids = [model.joint(jn).id for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    wheel_qvel_addrs = [model.jnt_dofadr[jid] for jid in wheel_jids]
    susp_jids = [model.joint(jn).id for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]
    susp_qpos_addrs = [model.jnt_qposadr[jid] for jid in susp_jids]

    total_energy_joules = 0.0
    sum_slip = 0.0
    slip_samples = 0
    max_tilt_deg = 0.0
    wheel_var_sum = 0.0
    rolled_over = False
    reached_summit = False

    summit_x = L * np.cos(theta)
    summit_z = L * np.sin(theta)

    max_steps = int(duration / dt)

    # Controller target speed
    omega_target = 6.5 # rad/s (~1.17 m/s)
    Kp_speed = 7.0

    for step in range(max_steps):
        t = data.time

        if step % control_step == 0:
            omegas = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
            chassis_vel = data.qvel[:3]
            slope_fwd = np.array([np.cos(theta), 0, np.sin(theta)])
            vx = max(0.0, np.dot(chassis_vel, slope_fwd))
            vy = data.qvel[1]
            y_pos = data.qpos[1]
            yaw_rate = data.qvel[5]
            roll_rate = data.qvel[3]

            # Orientation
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

            # Heading error: lateral component of body forward vector
            u_y = R_world_body[1, 0]

            # Slips
            wheel_speeds = np.maximum(0.0, omegas * r_eff)
            denoms = np.maximum(wheel_speeds, np.maximum(vx, 0.05))
            slips = np.clip((wheel_speeds - vx) / denoms, 0.0, 1.0)

            # Normal load estimation
            dzs = np.array([data.qpos[addr] for addr in susp_qpos_addrs])
            # Compression is negative dz
            fz_est = np.maximum(15.0, - (3500.0 * dzs) + (mass_rover * g * np.cos(theta) / 4.0))

            mean_fz = np.mean(fz_est)
            fz_var = np.mean((fz_est - mean_fz)**2)
            wheel_var_sum += fz_var
            sum_slip += np.mean(slips)
            slip_samples += 1

            if controller_type == "baseline":
                # Open-loop uniform speed/torque command
                tau_cmd = np.clip(Kp_speed * (omega_target - omegas) + 18.0, 0.0, 45.0)

            elif controller_type == "torque_vectoring":
                # Reactive Torque-Vectoring Controller:
                # 1. Normal-load proportional allocation
                # Base required climbing torque
                total_base = 4.0 * (18.0 + max(0.0, 15.0 * (1.0 - vx)))
                total_base = np.clip(total_base, 60.0, 120.0)
                fz_norm = fz_est / np.sum(fz_est)
                tau_alloc = total_base * fz_norm

                # 2. Traction Control (Slip Regulation)
                s_target = 0.15
                excess_slip = np.maximum(0.0, slips - s_target)
                tau_cut = np.minimum(tau_alloc * 0.8, 45.0 * excess_slip)
                tau_rem = tau_alloc - tau_cut
                total_cut = np.sum(tau_cut)

                # Redistribute cut torque to high-traction, low-slip wheels
                grip_mask = (slips < 0.20).astype(float) * fz_norm
                if np.sum(grip_mask) > 1e-4:
                    grip_mask /= np.sum(grip_mask)
                    tau_redist = tau_rem + total_cut * grip_mask
                else:
                    tau_redist = tau_rem

                # 3. Dynamic Roll & Yaw Stability Torque Vectoring
                # Clockwise moment needed if u_y > 0 (pointing left) or y_pos > 0:
                # Clockwise moment = reduce right torque, add left torque
                delta_steer = 18.0 * u_y + 10.0 * y_pos + 6.0 * yaw_rate
                delta_steer = np.clip(delta_steer, -16.0, 16.0)

                # Dynamic roll damping: if rolling right (roll_rate > 0.35 rad/s)
                delta_roll = 8.0 * roll_rate
                delta_roll = np.clip(delta_roll, -10.0, 10.0)

                tau_vec = tau_redist.copy()
                # Left side: 0 (FL), 2 (RL)
                tau_vec[0] += delta_steer - delta_roll
                tau_vec[2] += delta_steer - delta_roll
                # Right side: 1 (FR), 3 (RR)
                tau_vec[1] -= delta_steer + delta_roll
                tau_vec[3] -= delta_steer + delta_roll

                tau_cmd = np.clip(tau_vec, 0.0, 45.0)

            elif controller_type == "slip_only":
                # Ablation 2: Slip regulation only
                tau_uniform = (18.0 + max(0.0, 15.0 * (1.0 - vx))) * np.ones(4)
                s_target = 0.15
                excess_slip = np.maximum(0.0, slips - s_target)
                tau_cut = np.minimum(tau_uniform * 0.8, 45.0 * excess_slip)
                tau_cmd = np.clip(tau_uniform - tau_cut, 0.0, 45.0)

            elif controller_type == "load_only":
                # Ablation 3: Load allocation only
                total_base = 4.0 * (18.0 + max(0.0, 15.0 * (1.0 - vx)))
                total_base = np.clip(total_base, 60.0, 120.0)
                fz_norm = fz_est / np.sum(fz_est)
                tau_cmd = np.clip(total_base * fz_norm, 0.0, 45.0)

            data.ctrl[:] = tau_cmd

        mujoco.mj_step(model, data)

        omegas_curr = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
        torques_curr = data.ctrl[:]
        mech_power = np.sum(np.maximum(0.0, torques_curr * omegas_curr))
        total_energy_joules += mech_power * dt

        if step % 500 == 0:
            print(f"t={t:.2f}s: x={data.qpos[0]:.2f}, y={data.qpos[1]:.2f}, z={data.qpos[2]:.2f}, vx={vx:.2f}, ctrl={np.round(data.ctrl, 1)}")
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

        chassis_x = data.qpos[0]
        chassis_z = data.qpos[2]
        if chassis_x >= summit_x and chassis_z >= summit_z - 0.25:
            reached_summit = True
            break

    z_final = data.qpos[2]
    delta_pe = mass_rover * g * max(0.0, z_final - z_start)
    climb_efficiency = (delta_pe / max(1.0, total_energy_joules)) * 100.0
    mean_slip = sum_slip / max(1, slip_samples)
    mean_load_var = wheel_var_sum / max(1, slip_samples)
    total_time = data.time
    ascent_velocity = max(0.0, (z_final - z_start) / (np.sin(theta) * max(0.1, total_time)))

    return {
        "controller": controller_type,
        "seed": seed,
        "climb_success": reached_summit and not rolled_over,
        "rolled_over": rolled_over,
        "climb_efficiency_pct": climb_efficiency,
        "mean_slip_ratio": mean_slip,
        "ascent_velocity_mps": ascent_velocity,
        "total_energy_kJ": total_energy_joules / 1000.0,
        "max_tilt_deg": max_tilt_deg,
        "mean_wheel_load_var": mean_load_var,
        "time_s": total_time,
        "z_final": z_final
    }

if __name__ == "__main__":
    for s in [101, 102, 103]:
        print(f"=== Seed {s} ===")
        b_res = run_rollout("baseline", seed=s)
        t_res = run_rollout("torque_vectoring", seed=s)
        print(f"  Baseline: success={b_res['climb_success']}, rollover={b_res['rolled_over']}, eff={b_res['climb_efficiency_pct']:.1f}%, slip={b_res['mean_slip_ratio']:.3f}, time={b_res['time_s']:.2f}s")
        print(f"  TorqueVec: success={t_res['climb_success']}, rollover={t_res['rolled_over']}, eff={t_res['climb_efficiency_pct']:.1f}%, slip={t_res['mean_slip_ratio']:.3f}, time={t_res['time_s']:.2f}s")
