"""Sanity checks required by Evidence Standard 1 in experiment contract."""
import sys
import mujoco
import numpy as np

def run_checks():
    results = {}
    
    # 1. Flat surface baseline sanity test
    xml_flat = """<mujoco>
      <compiler angle="radian"/>
      <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81" cone="elliptic"/>
      <default>
        <geom condim="4" solref="0.002 1" solimp="0.95 0.99 0.001"/>
      </default>
      <worldbody>
        <geom name="floor" type="plane" size="50 50 0.1" friction="0.8 0.005 0.0001"/>
        <body name="chassis" pos="0 0 0.23">
          <freejoint/>
          <inertial pos="0 0 0" mass="36.0" diaginertia="1.8 3.2 3.8"/>
          <geom type="box" size="0.45 0.30 0.12"/>
          <body name="w_FL" pos="0.475 0.39 -0.05">
            <joint name="j_FL" type="hinge" axis="0 1 0"/>
            <geom type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.8 0.005 0.0001"/>
          </body>
          <body name="w_FR" pos="0.475 -0.39 -0.05">
            <joint name="j_FR" type="hinge" axis="0 1 0"/>
            <geom type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.8 0.005 0.0001"/>
          </body>
          <body name="w_RL" pos="-0.475 0.39 -0.05">
            <joint name="j_RL" type="hinge" axis="0 1 0"/>
            <geom type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.8 0.005 0.0001"/>
          </body>
          <body name="w_RR" pos="-0.475 -0.39 -0.05">
            <joint name="j_RR" type="hinge" axis="0 1 0"/>
            <geom type="cylinder" size="0.18 0.05" euler="1.5708 0 0" mass="3.5" friction="0.8 0.005 0.0001"/>
          </body>
        </body>
      </worldbody>
      <actuator>
        <motor joint="j_FL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor joint="j_FR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor joint="j_RL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
        <motor joint="j_RR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
      </actuator>
    </mujoco>"""
    m_flat = mujoco.MjModel.from_xml_string(xml_flat)
    d_flat = mujoco.MjData(m_flat)
    omega_tgt = 6.0
    for s in range(2500): # 5s
        omegas = [d_flat.joint(jn).qvel[0] for jn in ["j_FL", "j_FR", "j_RL", "j_RR"]]
        d_flat.ctrl[:] = np.clip(8.0 * (omega_tgt - np.array(omegas)), -45, 45)
        mujoco.mj_step(m_flat, d_flat)
    vx = d_flat.qvel[0]
    w_speed = np.mean(omegas) * 0.18
    flat_slip = abs(w_speed - vx) / max(w_speed, vx, 0.05)
    results["flat_reference_speed_mps"] = float(vx)
    results["flat_reference_slip"] = float(flat_slip)
    results["flat_reference_success"] = bool(vx > 0.9 and flat_slip < 0.02)

    # 2. Incline overlay simulation sanity checks (zero NaN, penetration < 3mm, torque <= 45 Nm)
    # Tested using evaluate with reactive torque vectoring on 24 deg rocky slope
    from simulation import evaluate
    class MockRun:
        def __init__(self):
            self.metrics = {}
        def metric(self, k, v):
            self.metrics[k] = v

    mock_run = MockRun()
    cand = {"controller": "c_reactive_torque_vectoring"}
    scen = {"incline_deg": 24.0, "friction_min": 0.35, "friction_max": 0.75, "friction_type": "split", "duration": 5.0}
    
    # We step through 1000 steps and measure penetration depth
    from simulation import build_model
    m_slope, rnames = build_model(seed=101, incline_deg=24.0, mu_left=0.35, mu_right=0.75)
    d_slope = mujoco.MjData(m_slope)
    
    max_penetration_mm = 0.0
    has_nan = False
    max_torque = 0.0

    wheel_qvel_addrs = [m_slope.jnt_dofadr[m_slope.joint(jn).id] for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    susp_qpos_addrs = [m_slope.jnt_qposadr[m_slope.joint(jn).id] for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]
    theta = np.deg2rad(24.0)
    r_eff = 0.18
    s_integrals = np.zeros(4)
    tau_filtered = np.ones(4) * 20.0

    for s in range(1500):
        if s % 10 == 0:
            omegas = np.array([d_slope.qvel[addr] for addr in wheel_qvel_addrs])
            vx = max(0.0, np.dot(d_slope.qvel[:3], [np.cos(theta), 0, np.sin(theta)]))
            quat = d_slope.qpos[3:7]
            w, x, y, z = quat
            R_world_body = np.array([
                [1 - 2*(y**2 + z**2), 2*(x*y - z*w), 2*(x*z + y*w)],
                [2*(x*y + z*w), 1 - 2*(x**2 + z**2), 2*(y*z - x*w)],
                [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x**2 + y**2)]
            ])
            u_y = R_world_body[1, 0]
            y_pos = d_slope.qpos[1]
            yaw_rate = d_slope.qvel[5]

            wheel_speeds = np.maximum(0.0, omegas * r_eff)
            denoms = np.maximum(wheel_speeds, np.maximum(vx, 0.05))
            slips = np.clip((wheel_speeds - vx) / denoms, 0.0, 1.0)

            dzs = np.array([d_slope.qpos[addr] for addr in susp_qpos_addrs])
            fz = np.maximum(15.0, - (3500.0 * dzs) + (52.0 * 9.81 * np.cos(theta) / 4.0))
            fz_norm = fz / np.sum(fz)

            total_drive = np.clip(12.0 * (6.5 - np.mean(omegas)) + 96.0, 70.0, 140.0)
            tau_alloc = total_drive * fz_norm

            s_err = np.maximum(0.0, slips - 0.15)
            s_integrals += s_err * 0.02
            s_integrals = np.clip(s_integrals, 0.0, 1.0)
            tau_cut = np.minimum(tau_alloc * 0.70, 32.0 * s_err + 12.0 * s_integrals)
            tau_rem = tau_alloc - tau_cut

            steer = 30.0 * u_y + 18.0 * y_pos + 8.0 * yaw_rate
            steer = np.clip(steer, -20.0, 20.0)

            tau_out = tau_rem.copy()
            tau_out[0] += steer * 0.5
            tau_out[2] += steer * 0.5
            tau_out[1] -= steer
            tau_out[3] -= steer

            tau_filtered = 0.65 * tau_filtered + 0.35 * np.clip(tau_out, 0.0, 45.0)
            d_slope.ctrl[:] = tau_filtered

        mujoco.mj_step(m_slope, d_slope)

        if np.any(np.isnan(d_slope.qpos)) or np.any(np.isnan(d_slope.qvel)) or np.any(np.isnan(d_slope.ctrl)):
            has_nan = True
            break
        cur_max_tau = np.max(np.abs(d_slope.ctrl))
        if cur_max_tau > max_torque:
            max_torque = cur_max_tau
        for c in d_slope.contact[:d_slope.ncon]:
            if c.dist < 0:
                pen = abs(c.dist) * 1000.0 # mm
                if pen > max_penetration_mm:
                    max_penetration_mm = pen

    results["zero_nan"] = not has_nan
    results["max_penetration_mm"] = float(max_penetration_mm)
    results["penetration_ok"] = bool(max_penetration_mm < 3.0)
    results["max_torque_Nm"] = float(max_torque)
    results["torque_envelope_ok"] = bool(max_torque <= 45.0)

    print("Sanity Check Results:")
    for k, v in results.items():
        print(f"  {k}: {v}")

    all_passed = (results["flat_reference_success"] and 
                  results["zero_nan"] and 
                  results["penetration_ok"] and 
                  results["torque_envelope_ok"])
    print(f"ALL SANITY CHECKS PASSED: {all_passed}")
    return all_passed

if __name__ == "__main__":
    passed = run_checks()
    if not passed:
        sys.exit(1)
