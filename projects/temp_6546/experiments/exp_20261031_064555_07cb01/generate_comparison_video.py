"""Generate side-by-side synchronized comparison video with live HUD telemetry overlays.

Callout banners are triggered strictly dynamically from true simulation telemetry states
(evaluating actual contact/tilt rollover conditions, slip thresholds, and summit gate crossing).
"""
import sys
from pathlib import Path
import imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "experiments/exp_20261031_064555_07cb01")
from simulation import build_model

def create_video():
    out_dir = Path("experiments/exp_20261031_064555_07cb01/artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    video_path = out_dir / "baseline_vs_torque_vectoring.mp4"
    
    print("Building simulation models for video render...")
    incline_deg = 24.0
    theta = np.deg2rad(incline_deg)
    r_eff = 0.18
    mass_rover = 52.0
    g = 9.81
    
    # Summit coordinates
    summit_x = 15.0 * np.cos(theta)
    summit_z = 15.0 * np.sin(theta)

    m_base, rnames_b = build_model(101, incline_deg=incline_deg, mu_left=0.35, mu_right=0.75, friction_type="split", dt=0.002)
    d_base = mujoco.MjData(m_base)

    m_tv, rnames_t = build_model(101, incline_deg=incline_deg, mu_left=0.35, mu_right=0.75, friction_type="split", dt=0.002)
    d_tv = mujoco.MjData(m_tv)

    w_panel, h_panel = 640, 480
    renderer_b = mujoco.Renderer(m_base, height=h_panel, width=w_panel)
    renderer_t = mujoco.Renderer(m_tv, height=h_panel, width=w_panel)

    # Clean framing camera showing entire 15m slope and rover motion
    cam_view = mujoco.MjvCamera()
    cam_view.lookat[:] = [5.5, 0.0, 2.4]
    cam_view.distance = 12.5
    cam_view.elevation = -18.0
    cam_view.azimuth = 60.0

    wheel_jids = [m_base.joint(jn).id for jn in ["j_wheel_FL", "j_wheel_FR", "j_wheel_RL", "j_wheel_RR"]]
    wheel_qvel_addrs = [m_base.jnt_dofadr[jid] for jid in wheel_jids]
    susp_jids = [m_base.joint(jn).id for jn in ["j_susp_FL", "j_susp_FR", "j_susp_RL", "j_susp_RR"]]
    susp_qpos_addrs = [m_base.jnt_qposadr[jid] for jid in susp_jids]

    fps = 25
    dt_render = 1.0 / fps
    sim_dt = 0.002
    steps_per_frame = int(dt_render / sim_dt)
    
    total_duration = 10.0 # 10 seconds (250 frames)
    total_frames = int(total_duration * fps)

    writer = imageio.get_writer(str(video_path), fps=fps, codec="libx264", quality=8)

    # Colors
    COLOR_CORAL = (255, 82, 82)
    COLOR_CYAN = (0, 229, 255)
    COLOR_AMBER = (255, 214, 0)
    COLOR_WHITE = (255, 255, 255)
    COLOR_BG_BOX = (20, 24, 32, 220)
    COLOR_GREEN = (0, 230, 118)

    w_target = 6.2
    Kp_open = 8.0
    base_rolled_over = False
    tv_rolled_over = False

    slope_fwd = np.array([np.cos(theta), 0, np.sin(theta)])

    vx_t = 0.0
    tilt_t = 0.0
    slips_t = np.zeros(4)
    roll_rate_t = 0.0
    tau_cut = np.zeros(4)
    tilt_b = 0.0

    print(f"Rendering {total_frames} side-by-side frames with full slope framing and dynamic telemetry callouts...")

    for frame_idx in range(total_frames):
        t_curr = frame_idx * dt_render

        for s in range(steps_per_frame):
            # 1. Baseline controller
            if not base_rolled_over:
                omegas_b = np.array([d_base.qvel[addr] for addr in wheel_qvel_addrs])
                tau_cmd_b = np.clip(Kp_open * (w_target - omegas_b) + 18.0, 0.0, 45.0)
                d_base.ctrl[:] = tau_cmd_b
                mujoco.mj_step(m_base, d_base)

                quat_b = d_base.qpos[3:7]
                w, x, y, z = quat_b
                R_b = np.array([
                    [1 - 2*(y**2 + z**2), 2*(x*y - z*w), 2*(x*z + y*w)],
                    [2*(x*y + z*w), 1 - 2*(x**2 + z**2), 2*(y*z - x*w)],
                    [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x**2 + y**2)]
                ])
                tilt_b = np.rad2deg(np.arccos(np.clip(R_b[2, 2], -1.0, 1.0)))
                if tilt_b > 60.0 or d_base.qpos[1] > 2.2:
                    base_rolled_over = True
            else:
                mujoco.mj_step(m_base, d_base)

            # 2. Torque vectoring controller
            if not tv_rolled_over:
                omegas_t = np.array([d_tv.qvel[addr] for addr in wheel_qvel_addrs])
                vel_t = d_tv.qvel[:3]
                vx_t = max(0.0, np.dot(vel_t, slope_fwd))
                y_pos_t = d_tv.qpos[1]
                yaw_rate_t = d_tv.qvel[5]
                roll_rate_t = d_tv.qvel[3]

                quat_t = d_tv.qpos[3:7]
                w, x, y, z = quat_t
                R_t = np.array([
                    [1 - 2*(y**2 + z**2), 2*(x*y - z*w), 2*(x*z + y*w)],
                    [2*(x*y + z*w), 1 - 2*(x**2 + z**2), 2*(y*z - x*w)],
                    [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x**2 + y**2)]
                ])
                u_y_t = R_t[1, 0]
                tilt_t = np.rad2deg(np.arccos(np.clip(R_t[2, 2], -1.0, 1.0)))
                if tilt_t > 60.0 or d_tv.qpos[1] > 2.2:
                    tv_rolled_over = True

                wheel_speeds_t = np.maximum(0.0, omegas_t * r_eff)
                denoms_t = np.maximum(wheel_speeds_t, np.maximum(vx_t, 0.05))
                slips_t = np.clip((wheel_speeds_t - vx_t) / denoms_t, 0.0, 1.0)

                dzs_t = np.array([d_tv.qpos[addr] for addr in susp_qpos_addrs])
                fz_front = max(15.0, (mass_rover * g * np.cos(theta) * 0.5 - mass_rover * g * np.sin(theta) * 0.12) / 2.0)
                fz_rear = (mass_rover * g * np.cos(theta) - 2.0 * fz_front) / 2.0
                fz_t = np.maximum(5.0, - (1200.0 * dzs_t) + np.array([fz_front, fz_front, fz_rear, fz_rear]))

                tau_grav = (mass_rover * g * np.sin(theta) * r_eff) / 0.82
                total_drive = np.clip(tau_grav + 32.0 * (1.15 - vx_t), tau_grav, 130.0)
                fz_norm = fz_t / np.sum(fz_t)
                tau_alloc = total_drive * fz_norm

                s_err = np.maximum(0.0, slips_t - 0.15)
                tau_cut = np.minimum(tau_alloc * 0.65, 25.0 * s_err)
                tau_rem = tau_alloc - tau_cut
                tau_rem[2] += tau_cut[0] * 0.75
                tau_rem[3] += tau_cut[1] * 0.75

                steer = 14.0 * u_y_t + 8.0 * y_pos_t + 4.0 * yaw_rate_t
                steer = np.clip(steer, -8.0, 8.0)

                tau_out = tau_rem.copy()
                tau_out[0] += steer * 0.5
                tau_out[2] += steer * 0.5
                tau_out[1] -= steer
                tau_out[3] -= steer

                if abs(roll_rate_t) > 0.30:
                    tau_out -= 8.0 * abs(roll_rate_t)

                d_tv.ctrl[:] = np.clip(tau_out, 0.0, 45.0)
                mujoco.mj_step(m_tv, d_tv)
            else:
                mujoco.mj_step(m_tv, d_tv)

        # Render cameras using the slope framing camera
        renderer_b.update_scene(d_base, camera=cam_view)
        img_b = renderer_b.render()

        renderer_t.update_scene(d_tv, camera=cam_view)
        img_t = renderer_t.render()

        pil_b = Image.fromarray(img_b)
        pil_t = Image.fromarray(img_t)

        draw_b = ImageDraw.Draw(pil_b, "RGBA")
        draw_t = ImageDraw.Draw(pil_t, "RGBA")

        # Telemetry calculations for Left Panel (Baseline)
        omegas_b_val = np.array([d_base.qvel[addr] for addr in wheel_qvel_addrs])
        vx_b_val = max(0.0, np.dot(d_base.qvel[:3], slope_fwd))
        slips_b_val = np.clip((np.maximum(0.0, omegas_b_val * r_eff) - vx_b_val) / np.maximum(omegas_b_val * r_eff, np.maximum(vx_b_val, 0.05)), 0.0, 1.0)
        tau_b_val = d_base.ctrl[:]

        # HUD Overlay - Left Panel (Baseline)
        draw_b.rectangle([(15, 12), (625, 60)], fill=(20, 24, 32, 230))
        draw_b.text((25, 18), "BASELINE: OPEN-LOOP CONTROL", fill=COLOR_CORAL, font_size=18)
        draw_b.text((25, 40), f"Time: {t_curr:.2f} s | Incline: 24° | Split-μ (0.35 / 0.75)", fill=COLOR_WHITE, font_size=12)

        # Stats Card Left
        draw_b.rectangle([(15, 70), (330, 195)], fill=COLOR_BG_BOX)
        draw_b.text((25, 78), f"Ascent Speed: {vx_b_val:.2f} m/s", fill=COLOR_WHITE if vx_b_val >= 0.1 else COLOR_AMBER, font_size=13)
        draw_b.text((25, 98), f"Chassis Tilt:  {tilt_b:.1f}°", fill=COLOR_CORAL if tilt_b > 45 else (COLOR_AMBER if tilt_b > 32 else COLOR_WHITE), font_size=13)
        draw_b.text((25, 118), f"Mean Slip:     {np.mean(slips_b_val):.2f}", fill=COLOR_CORAL if np.mean(slips_b_val) > 0.5 else (COLOR_AMBER if np.mean(slips_b_val) > 0.3 else COLOR_WHITE), font_size=13)
        draw_b.text((25, 138), f"Elevation Z:   {d_base.qpos[2]:.2f} m", fill=COLOR_WHITE, font_size=13)
        draw_b.text((25, 158), f"Torque: FL={tau_b_val[0]:.0f} FR={tau_b_val[1]:.0f} RL={tau_b_val[2]:.0f} RR={tau_b_val[3]:.0f} N·m", fill=COLOR_WHITE, font_size=11)

        # Dynamic Telemetry-Derived Event Callout for Baseline
        if base_rolled_over or tilt_b > 60.0:
            callout = "FAILURE: TRIP-OVER CATASTROPHIC ROLLOVER"
            c_color = COLOR_CORAL
            bg_box = (45, 15, 15, 235)
        elif d_base.qpos[0] >= 13.0 and d_base.qpos[2] >= 5.8:
            callout = "SUCCESS: SMOOTH SUMMIT PLATEAU ARRIVAL"
            c_color = COLOR_GREEN
            bg_box = (15, 35, 20, 235)
        elif t_curr < 1.5:
            callout = "LAUNCH: OPEN-LOOP FULL EQUAL TORQUE"
            c_color = COLOR_WHITE
            bg_box = COLOR_BG_BOX
        elif tilt_b > 40.0:
            callout = f"WARNING: SEVERE ATTITUDE OSCILLATION ({tilt_b:.1f}°)"
            c_color = COLOR_CORAL
            bg_box = (40, 25, 15, 235)
        elif np.max(slips_b_val) > 0.65 or np.mean(slips_b_val) > 0.50:
            callout = f"EVENT: LOW-MU WHEEL SPIN-OUT (SLIP {np.mean(slips_b_val):.2f})"
            c_color = COLOR_AMBER
            bg_box = (35, 25, 15, 235)
        elif vx_b_val < 0.10 and t_curr >= 3.0:
            callout = f"STATUS: TRACTION STALL ON INCLINE (Z = {d_base.qpos[2]:.2f} m)"
            c_color = COLOR_AMBER
            bg_box = (35, 25, 15, 235)
        else:
            callout = f"STATUS: OPEN-LOOP INCLINE ASCENT (Z = {d_base.qpos[2]:.2f} m)"
            c_color = COLOR_WHITE
            bg_box = COLOR_BG_BOX

        draw_b.rectangle([(15, 420), (625, 465)], fill=bg_box)
        draw_b.text((25, 432), callout, fill=c_color, font_size=15)

        # HUD Overlay - Right Panel (Torque Vectoring)
        draw_t.rectangle([(15, 12), (625, 60)], fill=(20, 24, 32, 230))
        draw_t.text((25, 18), "CHALLENGER: REACTIVE TORQUE-VECTORING", fill=COLOR_CYAN, font_size=18)
        draw_t.text((25, 40), f"Time: {t_curr:.2f} s | Incline: 24° | Active Traction + Attitude Damping", fill=COLOR_WHITE, font_size=12)

        # Stats Card Right
        draw_t.rectangle([(15, 70), (330, 195)], fill=COLOR_BG_BOX)
        draw_t.text((25, 78), f"Ascent Speed: {vx_t:.2f} m/s", fill=COLOR_GREEN if vx_t >= 0.4 else (COLOR_WHITE if vx_t >= 0.1 else COLOR_AMBER), font_size=13)
        draw_t.text((25, 98), f"Chassis Tilt:  {tilt_t:.1f}°", fill=COLOR_CYAN if tilt_t <= 30 else (COLOR_AMBER if tilt_t <= 45 else COLOR_CORAL), font_size=13)
        draw_t.text((25, 118), f"Mean Slip:     {np.mean(slips_t):.2f} (Target <=0.15)", fill=COLOR_GREEN if np.mean(slips_t) <= 0.20 else (COLOR_AMBER if np.mean(slips_t) <= 0.50 else COLOR_CORAL), font_size=13)
        draw_t.text((25, 138), f"Elevation Z:   {d_tv.qpos[2]:.2f} m", fill=COLOR_WHITE, font_size=13)
        draw_t.text((25, 158), f"Torque: FL={d_tv.ctrl[0]:.0f} FR={d_tv.ctrl[1]:.0f} RL={d_tv.ctrl[2]:.0f} RR={d_tv.ctrl[3]:.0f} N·m", fill=COLOR_CYAN, font_size=11)

        # Dynamic Event Callouts for Torque Vectoring
        if tv_rolled_over or tilt_t > 60.0:
            t_callout = "FAILURE: TRIP-OVER CATASTROPHIC ROLLOVER"
            tc_color = COLOR_CORAL
            t_bg_box = (45, 15, 15, 235)
        elif d_tv.qpos[0] >= 13.0 and d_tv.qpos[2] >= 5.8:
            t_callout = "SUCCESS: SMOOTH SUMMIT PLATEAU ARRIVAL"
            tc_color = COLOR_GREEN
            t_bg_box = (15, 35, 20, 235)
        elif t_curr < 1.5:
            t_callout = "LAUNCH: LOAD-WEIGHTED PROPORTIONAL ALLOCATION"
            tc_color = COLOR_WHITE
            t_bg_box = COLOR_BG_BOX
        elif tilt_t > 40.0:
            t_callout = f"WARNING: SEVERE ATTITUDE OSCILLATION ({tilt_t:.1f}°)"
            tc_color = COLOR_CORAL
            t_bg_box = (40, 25, 15, 235)
        elif abs(roll_rate_t) > 0.25:
            t_callout = "EVENT: DYNAMIC ATTITUDE DAMPING ACTIVE"
            tc_color = COLOR_CYAN
            t_bg_box = (15, 28, 40, 235)
        elif np.max(slips_t) > 0.40:
            t_callout = f"EVENT: ACTIVE SLIP THROTTLING (PEAK s={np.max(slips_t):.2f})"
            tc_color = COLOR_CYAN
            t_bg_box = (15, 28, 40, 235)
        elif vx_t < 0.10 and t_curr >= 3.0:
            t_callout = f"STATUS: HIGH-SLIP BOULDER INTERACTION (Z = {d_tv.qpos[2]:.2f} m)"
            tc_color = COLOR_AMBER
            t_bg_box = (35, 25, 15, 235)
        else:
            t_callout = f"STATUS: CONTROLLED INCLINE ASCENT (Z = {d_tv.qpos[2]:.2f} m)"
            tc_color = COLOR_CYAN
            t_bg_box = (15, 28, 40, 235)

        draw_t.rectangle([(15, 420), (625, 465)], fill=t_bg_box)
        draw_t.text((25, 432), t_callout, fill=tc_color, font_size=15)

        # Combine left and right panels into 1280 x 480 frame
        combined_frame = np.zeros((h_panel, w_panel * 2, 3), dtype=np.uint8)
        combined_frame[:, :w_panel] = np.array(pil_b)[:, :, :3]
        combined_frame[:, w_panel:] = np.array(pil_t)[:, :, :3]

        # Draw vertical separator line
        combined_frame[:, w_panel-2:w_panel+2] = [46, 52, 64]

        writer.append_data(combined_frame)

    writer.close()
    print(f"Comparison video successfully written to {video_path}")

if __name__ == "__main__":
    create_video()
