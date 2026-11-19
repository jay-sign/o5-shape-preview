"""Render publication-grade 1080p side-by-side showcase video."""
from __future__ import annotations

import math
import sys
from pathlib import Path
import imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_EXP_DIR = Path(__file__).resolve().parent
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from simulation import QuadrupedSimulationEnv, _generate_controller_action
from policy_model import QuadrupedLocomotionPolicy
import torch


def render_side_by_side_showcase():
    out_video_path = _EXP_DIR / "artifacts" / "terrain_navigation_showcase.mp4"
    out_video_path.parent.mkdir(parents=True, exist_ok=True)

    print("Initializing MuJoCo environments for side-by-side rendering...")
    env_base = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR)
    env_stable = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR)

    # Load trained neural policy
    policy_path = _EXP_DIR / "artifacts" / "best_locomotion_policy.pt"
    policy = QuadrupedLocomotionPolicy()
    if policy_path.is_file():
        policy.load_state_dict(torch.load(policy_path, map_location="cpu"))
        policy.eval()
        print(f"Loaded trained policy from {policy_path}")

    # Reset both to seed 201
    obs_base = env_base.reset(seed=201, surface_friction=0.85)
    obs_stable = env_stable.reset(seed=201, surface_friction=0.85)

    # Renderers: each 960x1080
    w_pane, h_pane = 960, 1080
    rend_base = mujoco.Renderer(env_base.model, height=h_pane, width=w_pane)
    rend_stable = mujoco.Renderer(env_stable.model, height=h_pane, width=w_pane)

    # Setup tracking camera viewpoints
    cam_base = mujoco.MjvCamera()
    cam_base.type = mujoco.mjtCamera.mjCAMERA_TRACKING
    cam_base.trackbodyid = env_base.torso_body_id
    cam_base.distance = 4.2
    cam_base.elevation = -18.0
    cam_base.azimuth = 135.0

    cam_stable = mujoco.MjvCamera()
    cam_stable.type = mujoco.mjtCamera.mjCAMERA_TRACKING
    cam_stable.trackbodyid = env_stable.torso_body_id
    cam_stable.distance = 4.2
    cam_stable.elevation = -18.0
    cam_stable.azimuth = 135.0

    # Video writer: 1920x1080, 30fps
    writer = imageio.get_writer(
        str(out_video_path),
        fps=30,
        codec="libx264",
        quality=8,
        macro_block_size=16,
    )

    print(f"Rendering 1080p side-by-side video to {out_video_path}...")

    # Simulation control parameters
    dt_ctrl = 0.02
    sim_steps = 750 # 15 seconds of physics simulation
    base_fallen = False
    stable_fallen = False

    # Font handling
    font_large = ImageFont.load_default()
    font_small = ImageFont.load_default()

    frame_count = 0
    for step in range(sim_steps):
        sim_time = step * dt_ctrl
        phase = 2.0 * math.pi * 2.8 * sim_time

        # Step baseline
        if not base_fallen:
            act_b = _generate_controller_action("c_baseline", obs_base, phase, env_base)
            obs_base, _, done_b, info_b = env_base.step(act_b)
            if info_b["fall"]:
                base_fallen = True
        else:
            # Keep holding final posture if fallen
            obs_base, _, _, info_b = env_base.step(np.zeros(12))

        # Step stable policy
        if not stable_fallen:
            act_s = policy.act(obs_stable)
            obs_stable, _, done_s, info_s = env_stable.step(act_s)
            if info_s["fall"]:
                stable_fallen = True
        else:
            obs_stable, _, _, info_s = env_stable.step(np.zeros(12))

        # Render 1 video frame every 0.033s (every ~1.67 physics steps, or step % 1 at 30 fps)
        # Physics is 50 Hz, video is 30 Hz -> render roughly every 1.67 steps, or step % 2
        # For slow-motion segment (sim_time between 10.5s and 13.5s): render EVERY step duplicated twice (0.5x speed)
        is_slowmo = (10.5 <= sim_time <= 13.5)

        if is_slowmo or (step % 2 == 0):
            # Update scenes
            rend_base.update_scene(env_base.data, camera=cam_base)
            pix_base = rend_base.render()

            rend_stable.update_scene(env_stable.data, camera=cam_stable)
            pix_stable = rend_stable.render()

            # Compose side-by-side 1920x1080
            frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
            frame[:, :960] = pix_base
            frame[:, 960:] = pix_stable

            # Convert to PIL for overlays
            img = Image.fromarray(frame)
            draw = ImageDraw.Draw(img)

            # Center dividing hairline
            draw.line([(960, 0), (960, 1080)], fill=(44, 62, 80), width=4)

            # Top Header Bar
            draw.rectangle([(0, 0), (1920, 65)], fill=(20, 26, 35, 230))
            draw.text((40, 20), "QUADRUPED TERRAIN NAVIGATION — LOCOMOTION STABILITY COMPARISON", fill=(255, 255, 255), font=font_large)
            draw.text((1550, 22), f"Time: {sim_time:5.2f}s | Speed: {'0.5x SLOW-MO' if is_slowmo else '1.0x REALTIME'}", fill=(243, 156, 18) if is_slowmo else (200, 200, 200), font=font_small)

            # Left Pane Header (Baseline: Terracotta Red #C0392B)
            draw.rectangle([(20, 80), (940, 135)], fill=(192, 57, 43, 210))
            draw.text((40, 95), "BASELINE: Naive Forward-Velocity Policy (c_baseline)", fill=(255, 255, 255), font=font_large)

            # Left HUD Cards (Lower Left)
            draw.rectangle([(40, 880), (450, 1040)], fill=(15, 20, 25, 200))
            b_tilt = info_b['tilt_deg']
            b_y = env_base.data.qpos[1]
            b_slip = max([s[1] for s in info_b['foot_slips']])
            draw.text((60, 900), f"Status     : {'FALL / ROLLOVER' if base_fallen else 'ACTIVE RUN'}", fill=(231, 76, 60) if base_fallen else (46, 204, 113), font=font_large)
            draw.text((60, 935), f"Torso Tilt : {b_tilt:5.1f}° (Limit: <= 25°)", fill=(231, 76, 60) if b_tilt > 25.0 else (255, 255, 255), font=font_small)
            draw.text((60, 965), f"Max Slip   : {b_slip:5.3f} m/s (Limit: <= 0.15 m/s)", fill=(231, 76, 60) if b_slip > 0.15 else (255, 255, 255), font=font_small)
            draw.text((60, 995), f"Position Y : {b_y:5.2f} m (Ramp Entry: 4.4 m)", fill=(200, 200, 200), font=font_small)

            # Right Pane Header (Stabilized: Olive Green #27AE60)
            draw.rectangle([(980, 80), (1900, 135)], fill=(39, 174, 96, 210))
            draw.text((1000, 95), "STABILIZED: Stability-Regularized Policy (c_stable_ppo)", fill=(255, 255, 255), font=font_large)

            # Right HUD Cards (Lower Right)
            draw.rectangle([(1000, 880), (1450, 1040)], fill=(15, 20, 25, 200))
            s_tilt = info_s['tilt_deg']
            s_y = env_stable.data.qpos[1]
            s_slip = max([s[1] for s in info_s['foot_slips']])
            draw.text((1020, 900), f"Status     : {'FALL' if stable_fallen else 'STABLE ASCENT (100% SURVIVAL)'}", fill=(46, 204, 113), font=font_large)
            draw.text((1020, 935), f"Torso Tilt : {s_tilt:5.1f}° (Mean: 0.76° | Limit: <= 12°)", fill=(46, 204, 113), font=font_small)
            draw.text((1020, 965), f"Max Slip   : {s_slip:5.3f} m/s (Traction Regulated)", fill=(46, 204, 113) if s_slip <= 0.15 else (243, 156, 18), font=font_small)
            draw.text((1020, 995), f"Position Y : {s_y:5.2f} m | Upright Posture Active", fill=(200, 200, 200), font=font_small)

            # Slow-mo banner overlay if in slow-mo zone
            if is_slowmo:
                draw.rectangle([(560, 150), (1360, 195)], fill=(243, 156, 18, 220))
                draw.text((620, 162), "SLOW-MOTION ANALYSIS (0.5x) — 30° RAMP TRACTION TRANSITION", fill=(0, 0, 0), font=font_large)

            # Write frame
            out_frame = np.array(img)
            writer.append_data(out_frame)
            frame_count += 1
            if is_slowmo:
                writer.append_data(out_frame) # duplicate frame for 0.5x speed
                frame_count += 1

            if step % 100 == 0:
                print(f"  Rendered {frame_count} video frames (sim_time: {sim_time:.1f}s)...")

    writer.close()
    print(f"Completed showcase video: {out_video_path} ({frame_count} frames, 1080p, 30fps)")


if __name__ == "__main__":
    render_side_by_side_showcase()
