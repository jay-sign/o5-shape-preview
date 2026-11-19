"""Generate 50 Hz high-frequency telemetry dataset for representative paired evaluation runs."""
import sys
from pathlib import Path
import mujoco
import numpy as np
import pandas as pd

# Add experiment path
sys.path.insert(0, "experiments/exp_20261031_064555_07cb01")
from simulation import build_model

def record_telemetry(controller_type: str, seed: int = 101, incline_deg: float = 24.0) -> pd.DataFrame:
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
        mu_left=0.45,
        mu_right=0.80,
        friction_type="transition",
        dt=0.002
    )
    data = mujoco.MjData(model)

    wheel_jids = [model.joint(jn).id for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    wheel_qvel_addrs = [model.jnt_dofadr[jid] for jid in wheel_jids]
    susp_jids = [model.joint(jn).id for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]
    susp_qpos_addrs = [model.jnt_qposadr[jid] for jid in susp_jids]

    chassis_body_id = model.geom("chassis_body").id
    chassis_mast_id = model.geom("chassis_mast").id
    terrain_geom_ids = set([model.geom(rn).id for rn in rock_names] + [model.geom("ramp_lower").id, model.geom("ramp_upper").id])

    dt = model.opt.timestep
    control_step = 10 # 50 Hz
    max_steps = int(25.0 / dt)

    records = []
    w_target = 6.2
    Kp_open = 8.0

    for step in range(max_steps):
        t = data.time

        # Update controller at 50 Hz and log
        if step % control_step == 0:
            omegas = np.array([data.qvel[addr] for addr in wheel_qvel_addrs])
            pos = data.qpos[:3].copy()
            vel = data.qvel[:3].copy()
            slope_fwd = np.array([np.cos(theta), 0, np.sin(theta)])
            vx = max(0.0, np.dot(vel, slope_fwd))
            y_pos = pos[1]
            yaw_rate = data.qvel[5]
            roll_rate = data.qvel[3]

            quat = data.qpos[3:7]
            w, x, y, z = quat
            R = np.array([
                [1 - 2*(y**2 + z**2), 2*(x*y - z*w), 2*(x*z + y*w)],
                [2*(x*y + z*w), 1 - 2*(x**2 + z**2), 2*(y*z - x*w)],
                [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x**2 + y**2)]
            ])
            z_body = R[:, 2]
            cos_tilt = np.clip(z_body[2], -1.0, 1.0)
            tilt_deg = np.rad2deg(np.arccos(cos_tilt))

            # Euler angles: roll, pitch, yaw (rad and deg)
            roll = np.arctan2(R[2, 1], R[2, 2])
            pitch = -np.arcsin(np.clip(R[2, 0], -1.0, 1.0))
            yaw = np.arctan2(R[1, 0], R[0, 0])

            u_y = R[1, 0]

            wheel_speeds = np.maximum(0.0, omegas * r_eff)
            denoms = np.maximum(wheel_speeds, np.maximum(vx, 0.05))
            slips = np.clip((wheel_speeds - vx) / denoms, 0.0, 1.0)

            dzs = np.array([data.qpos[addr] for addr in susp_qpos_addrs])
            fz_static_front = max(15.0, (mass_rover * g * np.cos(theta) * 0.5 - mass_rover * g * np.sin(theta) * 0.12) / 2.0)
            fz_static_rear = (mass_rover * g * np.cos(theta) - 2.0 * fz_static_front) / 2.0
            fz = np.maximum(5.0, - (1200.0 * dzs) + np.array([fz_static_front, fz_static_front, fz_static_rear, fz_static_rear]))

            if controller_type in ["c_baseline_open_loop", "baseline"]:
                tau_cmd = np.clip(Kp_open * (w_target - omegas) + 18.0, 0.0, 45.0)
            else:
                tau_grav = (mass_rover * g * np.sin(theta) * r_eff) / 0.82
                total_drive = np.clip(tau_grav + 32.0 * (1.15 - vx), tau_grav, 130.0)
                fz_norm = fz / np.sum(fz)
                tau_alloc = total_drive * fz_norm

                s_target = 0.15
                s_err = np.maximum(0.0, slips - s_target)
                tau_cut = np.minimum(tau_alloc * 0.65, 25.0 * s_err)
                tau_rem = tau_alloc - tau_cut
                tau_rem[2] += tau_cut[0] * 0.75
                tau_rem[3] += tau_cut[1] * 0.75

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

            data.ctrl[:] = tau_cmd

            # Record 50 Hz synchronous state
            records.append({
                "timestamp_s": round(float(t), 4),
                "controller": controller_type,
                "seed": seed,
                "pos_x_m": round(float(pos[0]), 4),
                "pos_y_m": round(float(pos[1]), 4),
                "pos_z_m": round(float(pos[2]), 4),
                "vel_x_mps": round(float(vel[0]), 4),
                "vel_y_mps": round(float(vel[1]), 4),
                "vel_z_mps": round(float(vel[2]), 4),
                "v_forward_mps": round(float(vx), 4),
                "roll_rad": round(float(roll), 4),
                "pitch_rad": round(float(pitch), 4),
                "yaw_rad": round(float(yaw), 4),
                "roll_deg": round(float(np.rad2deg(roll)), 2),
                "pitch_deg": round(float(np.rad2deg(pitch)), 2),
                "yaw_deg": round(float(np.rad2deg(yaw)), 2),
                "tilt_deg": round(float(tilt_deg), 2),
                "w_FL_radps": round(float(omegas[0]), 3),
                "w_FR_radps": round(float(omegas[1]), 3),
                "w_RL_radps": round(float(omegas[2]), 3),
                "w_RR_radps": round(float(omegas[3]), 3),
                "tau_FL_Nm": round(float(tau_cmd[0]), 3),
                "tau_FR_Nm": round(float(tau_cmd[1]), 3),
                "tau_RL_Nm": round(float(tau_cmd[2]), 3),
                "tau_RR_Nm": round(float(tau_cmd[3]), 3),
                "s_FL": round(float(slips[0]), 4),
                "s_FR": round(float(slips[1]), 4),
                "s_RL": round(float(slips[2]), 4),
                "s_RR": round(float(slips[3]), 4),
                "Fz_FL_N": round(float(fz[0]), 2),
                "Fz_FR_N": round(float(fz[1]), 2),
                "Fz_RL_N": round(float(fz[2]), 2),
                "Fz_RR_N": round(float(fz[3]), 2),
                "mech_power_W": round(float(np.sum(np.maximum(0.0, tau_cmd * omegas))), 2)
            })

        mujoco.mj_step(model, data)

        # Check termination
        chassis_x = data.qpos[0]
        chassis_z = data.qpos[2]
        if chassis_x >= summit_x - 0.5 and chassis_z >= summit_z - 0.35:
            break

        if tilt_deg > 60.0:
            break

        has_rollover = False
        for c in data.contact[:data.ncon]:
            g1, g2 = c.geom1, c.geom2
            if (g1 in [chassis_body_id, chassis_mast_id] and g2 in terrain_geom_ids) or \
               (g2 in [chassis_body_id, chassis_mast_id] and g1 in terrain_geom_ids):
                has_rollover = True
                break
        if has_rollover:
            break

    return pd.DataFrame(records)

def main():
    print("Generating representative 50 Hz timeseries...")
    df_base = record_telemetry("c_baseline_open_loop", seed=101)
    df_tv = record_telemetry("c_reactive_torque_vectoring", seed=101)
    
    df_all = pd.concat([df_base, df_tv], ignore_index=True)
    out_dir = Path("experiments/exp_20261031_064555_07cb01/artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    parquet_path = out_dir / "telemetry_timeseries.parquet"
    csv_path = out_dir / "telemetry_timeseries.csv"
    
    df_all.to_parquet(parquet_path, engine="fastparquet")
    df_all.to_csv(csv_path, index=False)
    
    print(f"Exported {len(df_all)} telemetry rows to {parquet_path} and {csv_path}")

if __name__ == "__main__":
    main()
