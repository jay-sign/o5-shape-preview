import mujoco
import numpy as np

def run_test():
    theta = np.deg2rad(24.0)
    L = 15.0
    T = 0.2
    cx = (L / 2.0) * np.cos(theta)
    cz = (L / 2.0) * np.sin(theta)

    s_spawn = 1.8
    x_prime = -L/2 + s_spawn
    z_prime = T/2 + 0.230
    x_world = cx + x_prime * np.cos(theta) - z_prime * np.sin(theta)
    y_world = 0.0
    z_world = cz + x_prime * np.sin(theta) + z_prime * np.cos(theta)

    mu_left = 0.35
    mu_right = 0.75

    rng = np.random.default_rng(101)
    rock_xml = ""
    num_rocks = 20
    rock_names = []
    for i in range(num_rocks):
        rx = rng.uniform(-L/2 + 2.5, L/2 - 1.5)
        ry = rng.uniform(-1.5, 1.5)
        r_radius = rng.uniform(0.06, 0.11)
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

    dt = 0.002
    control_step = 10
    r_eff = 0.18

    wheel_qvel_addrs = [model.jnt_dofadr[model.joint(jn).id] for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    susp_qpos_addrs = [model.jnt_qposadr[model.joint(jn).id] for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]

    s_integrals = np.zeros(4)
    tau_cmd_filtered = np.ones(4) * 20.0

    for step in range(3500): # 7.0 seconds
        if step % control_step == 0:
            omegas = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
            vx = max(0.0, np.dot(data.qvel[:3], [np.cos(theta), 0, np.sin(theta)]))
            
            quat = data.qpos[3:7]
            w, x, y, z = quat
            u_y = 2*(x*y + z*w)
            y_pos = data.qpos[1]
            yaw_rate = data.qvel[5]
            
            wheel_speeds = np.maximum(0.0, omegas * r_eff)
            denoms = np.maximum(wheel_speeds, np.maximum(vx, 0.15))
            slips = np.clip((wheel_speeds - vx) / denoms, 0.0, 1.0)
            
            # Normal force allocation
            dzs = np.array([data.qpos[addr] for addr in susp_qpos_addrs])
            fz = np.maximum(15.0, - (3500.0 * dzs) + (52.0 * 9.81 * np.cos(theta) / 4.0))
            fz_norm = fz / np.sum(fz)

            # Target velocity control
            w_target = 6.0
            total_drive = np.clip(10.0 * (w_target - np.mean(omegas)) + 88.0, 60.0, 130.0)
            tau_base = total_drive * fz_norm

            # Smooth PI slip throttling
            s_target = 0.15
            s_err = np.maximum(0.0, slips - s_target)
            s_integrals += s_err * 0.02
            s_integrals = np.clip(s_integrals, 0.0, 1.0)

            tau_cut = np.minimum(tau_base * 0.7, 30.0 * s_err + 12.0 * s_integrals)
            tau_rem = tau_base - tau_cut
            
            # Redistribute cut torque to high-traction wheels
            grip_weights = (1.0 - np.clip(slips / 0.35, 0.0, 1.0)) * fz_norm
            if np.sum(grip_weights) > 1e-4:
                grip_weights /= np.sum(grip_weights)
                tau_redist = tau_rem + np.sum(tau_cut) * grip_weights
            else:
                tau_redist = tau_rem

            # Yaw stabilization:
            steer = 12.0 * u_y + 8.0 * y_pos + 4.0 * yaw_rate
            steer = np.clip(steer, -10.0, 10.0)

            tau_out = tau_redist.copy()
            tau_out[0] += steer
            tau_out[2] += steer
            tau_out[1] -= steer
            tau_out[3] -= steer

            tau_cmd_filtered = 0.7 * tau_cmd_filtered + 0.3 * np.clip(tau_out, 0.0, 45.0)
            data.ctrl[:] = tau_cmd_filtered

        mujoco.mj_step(model, data)
        if step % 500 == 0:
            print(f"t={data.time:.2f}s: x={data.qpos[0]:.2f}, y={data.qpos[1]:.2f}, z={data.qpos[2]:.2f}, vx={vx:.2f}")

    print(f"Final: pos=({data.qpos[0]:.2f}, {data.qpos[1]:.2f}, {data.qpos[2]:.2f})")

if __name__ == "__main__":
    run_test()
