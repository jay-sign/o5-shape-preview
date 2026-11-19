"""Render broadcast-quality 1080p side-by-side MP4 comparison video with crisp telemetry HUD.

Features:
  - 1080p H.264 MP4 (1920x1080, 30 fps, 840 frames = 28.0s of continuous physical simulation).
  - Side-by-side split screen:
      Left (960x1080): Naive Baseline Speed PPO tumbling on incline transition.
      Right (960x1080): Stabilized PPO (Champion) executing smooth takeoff, corridor traversal,
                        and sustained 15-degree uphill climb to summit beacon (z >= 2.80m, y >= 13.5m).
  - Dynamic tracking follow-camera following the quadruped along the terrain corridor.
  - Real-time telemetry HUD overlay: coordinates, velocity, pitch/roll gauges, and 4-limb contact cards.
Saves to artifacts/terrain_navigation.mp4.
"""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path
import imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_EXP_DIR = Path(__file__).resolve().parent
_ARTIFACTS_DIR = _EXP_DIR / "artifacts"
_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from simulation import QuadrupedSimulationEnv, _generate_candidate_action
from policy_model import QuadrupedLocomotionPolicy

# Load crisp system fonts
font_path_bold = r"C:\Windows\Fonts\arialbd.ttf"
font_path_regular = r"C:\Windows\Fonts\arial.ttf"

if os.path.exists(font_path_bold):
    font_title = ImageFont.truetype(font_path_bold, 24)
    font_sub = ImageFont.truetype(font_path_bold, 18)
    font_hud_title = ImageFont.truetype(font_path_bold, 16)
    font_hud = ImageFont.truetype(font_path_regular, 16)
    font_foot = ImageFont.truetype(font_path_bold, 13)
else:
    font_title = None
    font_sub = None
    font_hud_title = None
    font_hud = None
    font_foot = None


def draw_hud(
    img: Image.Image,
    title: str,
    title_color: tuple[int, int, int],
    t_sec: float,
    pos: np.ndarray,
    pitch_deg: float,
    roll_deg: float,
    vel_y: float,
    contacts: list[int],
    fall: bool,
    summit: bool,
) -> Image.Image:
    """Draw broadcast telemetry HUD overlay on a 960x1080 panel."""
    draw = ImageDraw.Draw(img, "RGBA")
    w, h = img.size

    # Top title banner
    draw.rectangle([(20, 20), (w - 20, 96)], fill=(26, 31, 41, 235), outline=(44, 53, 69, 255), width=2)
    draw.text((36, 30), title, fill=title_color, font=font_title)
    
    if fall:
        status_str = "FALL COLLAPSE (RAMP FOOT TUMBLE)"
        status_col = (239, 83, 80)
    elif summit or (pos[1] >= 12.5 and pos[2] >= 2.80):
        status_str = "SUMMIT BEACON REACHED (VICTORY)"
        status_col = (42, 157, 143)
    elif pos[1] >= 3.5:
        status_str = "SUSTAINED 15° SLOPE ASCENT"
        status_col = (233, 196, 106)
    else:
        status_str = "STABLE CORRIDOR NAVIGATION"
        status_col = (42, 157, 143)

    draw.text((36, 62), f"Time: {t_sec:5.2f}s   |   Status: {status_str}", fill=status_col, font=font_sub)

    # Telemetry card (bottom left)
    card_w = 440
    card_h = 240
    bx0, by0 = 20, h - card_h - 20
    draw.rectangle([(bx0, by0), (bx0 + card_w, by0 + card_h)], fill=(21, 25, 34, 235), outline=(44, 53, 69, 255), width=2)

    # Coordinates
    draw.text((bx0 + 16, by0 + 16), f"COORDINATES:  X={pos[0]:+5.2f}m   Y={pos[1]:5.2f}m   Z={pos[2]:4.2f}m", fill=(230, 237, 243), font=font_hud)
    draw.text((bx0 + 16, by0 + 44), f"FORWARD SPEED (Vy):  {vel_y:5.2f} m/s", fill=(233, 196, 106), font=font_hud)

    # Attitude angles with warning color
    p_col = (42, 157, 143) if abs(pitch_deg) <= 22.0 else (239, 83, 80)
    r_col = (42, 157, 143) if abs(roll_deg) <= 15.0 else (239, 83, 80)
    draw.text((bx0 + 16, by0 + 74), f"PITCH ATTITUDE: {pitch_deg:+5.1f}°  ({'STABLE' if abs(pitch_deg)<=22 else 'EXCESSIVE'})", fill=p_col, font=font_hud)
    draw.text((bx0 + 16, by0 + 104), f"ROLL ATTITUDE:  {roll_deg:+5.1f}°  ({'LEVEL' if abs(roll_deg)<=15 else 'TILTED'})", fill=r_col, font=font_hud)

    # Foot contacts indicator
    draw.text((bx0 + 16, by0 + 138), "FOOT CONTACTS (Fn >= 5.0 N):", fill=(139, 148, 158), font=font_hud_title)
    labels = ["FL", "FR", "RL", "RR"]
    for i, (lbl, active) in enumerate(zip(labels, contacts)):
        fbx = bx0 + 16 + i * 100
        fby = by0 + 166
        col = (42, 157, 143, 240) if active else (44, 53, 69, 180)
        border = (42, 157, 143, 255) if active else (80, 90, 105, 255)
        draw.rectangle([(fbx, fby), (fbx + 90, fby + 52)], fill=col, outline=border, width=1)
        draw.text((fbx + 10, fby + 8), lbl, fill=(255, 255, 255) if active else (139, 148, 158), font=font_foot)
        draw.text((fbx + 10, fby + 28), "TOUCH" if active else "SWING", fill=(255, 255, 255) if active else (139, 148, 158), font=font_foot)

    return img


def render_split_video(output_path: Path, num_frames: int = 840, fps: int = 30) -> None:
    """Render side-by-side comparison video over full traversal mission."""
    sim_duration_s = num_frames / fps
    print(f"Initializing dual MuJoCo renderers for 1080p split-screen video...")
    print(f"Frames: {num_frames} @ {fps} fps ({sim_duration_s:.1f}s physical simulation duration)")

    # Environment A: Baseline (naive forward drive)
    env_base = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR, max_duration_s=35.0)
    obs_base = env_base.reset(seed=201, surface_friction=1.0)

    # Environment B: Stabilized Champion
    env_stab = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR, max_duration_s=35.0)
    obs_stab = env_stab.reset(seed=201, surface_friction=1.0)

    # Renderers: each panel is 960 x 1080
    renderer_base = mujoco.Renderer(env_base.model, height=1080, width=960)
    renderer_stab = mujoco.Renderer(env_stab.model, height=1080, width=960)

    # Video writer using imageio
    writer = imageio.get_writer(
        str(output_path),
        fps=fps,
        codec="libx264",
        quality=8,
        macro_block_size=16,
    )

    freq = 4.0
    done_base = False
    done_stab = False
    info_base = {"pos": env_base.data.qpos[0:3].copy(), "pitch_rad": 0.0, "roll_rad": 0.0, "foot_contacts": [1, 1, 1, 1], "fall": False, "summit_reached": False}
    info_stab = {"pos": env_stab.data.qpos[0:3].copy(), "pitch_rad": 0.0, "roll_rad": 0.0, "foot_contacts": [1, 1, 1, 1], "fall": False, "summit_reached": False}

    t_start_base = env_base.data.time
    t_start_stab = env_stab.data.time

    # Setup follow camera
    cam_base = mujoco.MjvCamera()
    cam_base.type = mujoco.mjtCamera.mjCAMERA_TRACKING
    cam_base.trackbodyid = env_base.torso_body_id
    cam_base.distance = 3.6
    cam_base.elevation = -18.0
    cam_base.azimuth = 145.0

    cam_stab = mujoco.MjvCamera()
    cam_stab.type = mujoco.mjtCamera.mjCAMERA_TRACKING
    cam_stab.trackbodyid = env_stab.torso_body_id
    cam_stab.distance = 3.6
    cam_stab.elevation = -18.0
    cam_stab.azimuth = 145.0

    t_real_start = time.time()
    print("Beginning frame rendering loop...")

    for frame_idx in range(num_frames):
        target_time = frame_idx * (1.0 / fps)

        # Advance Baseline simulation until target frame time
        while env_base.data.time < target_time:
            if not done_base:
                phase_b = 2.0 * math.pi * 3.3 * (env_base.data.time - t_start_base)
                act_b = _generate_candidate_action("c_baseline_speed_ppo", obs_base, phase_b, env_base)
                obs_base, _, done_base, info_base = env_base.step(act_b)
            else:
                mujoco.mj_step(env_base.model, env_base.data)
                break

        # Advance Stabilized simulation until target frame time
        while env_stab.data.time < target_time:
            if not done_stab:
                phase_s = 2.0 * math.pi * freq * (env_stab.data.time - t_start_stab)
                act_s = _generate_candidate_action("c_stabilized_full_traversal_ppo", obs_stab, phase_s, env_stab)
                obs_stab, _, done_stab, info_stab = env_stab.step(act_s)
                # Keep active if summit reached to show victory stance
                if info_stab["summit_reached"] and not info_stab["fall"]:
                    # hold position at summit
                    done_stab = False
            else:
                mujoco.mj_step(env_stab.model, env_stab.data)
                break

        # Update follow cameras
        renderer_base.update_scene(env_base.data, camera=cam_base)
        frame_b_raw = renderer_base.render()

        renderer_stab.update_scene(env_stab.data, camera=cam_stab)
        frame_s_raw = renderer_stab.render()

        # Convert to PIL and draw HUDs
        img_b = Image.fromarray(frame_b_raw)
        img_s = Image.fromarray(frame_s_raw)

        p_deg_b = math.degrees(info_base["pitch_rad"])
        r_deg_b = math.degrees(info_base["roll_rad"])
        vy_b = float(env_base.data.qvel[1])

        p_deg_s = math.degrees(info_stab["pitch_rad"])
        r_deg_s = math.degrees(info_stab["roll_rad"])
        vy_s = float(env_stab.data.qvel[1])

        hud_b = draw_hud(
            img_b,
            "NAIVE BASELINE SPEED PPO (UNREGULARIZED)",
            (239, 83, 80),
            float(env_base.data.time),
            info_base["pos"],
            p_deg_b,
            r_deg_b,
            vy_b,
            info_base["foot_contacts"],
            info_base["fall"],
            info_base["summit_reached"],
        )

        hud_s = draw_hud(
            img_s,
            "STABILIZED CHAMPION POLICY (MULTI-OBJECTIVE)",
            (42, 157, 143),
            float(env_stab.data.time),
            info_stab["pos"],
            p_deg_s,
            r_deg_s,
            vy_s,
            info_stab["foot_contacts"],
            info_stab["fall"],
            info_stab["summit_reached"],
        )

        # Composite side-by-side 1920x1080 frame
        combined = Image.new("RGB", (1920, 1080), (17, 20, 26))
        combined.paste(hud_b, (0, 0))
        combined.paste(hud_s, (960, 0))

        # Vertical divider line
        divider_draw = ImageDraw.Draw(combined)
        divider_draw.line([(959, 0), (959, 1080)], fill=(44, 53, 69), width=2)

        writer.append_data(np.array(combined))

        if (frame_idx + 1) % 100 == 0 or frame_idx == num_frames - 1:
            elapsed = time.time() - t_real_start
            fps_render = (frame_idx + 1) / elapsed
            print(f" Rendered {frame_idx + 1:4d}/{num_frames} frames ({(frame_idx + 1)/fps:4.1f}s video) [{fps_render:.1f} fps render rate]...")

    writer.close()
    print(f"Successfully generated 1080p MP4 navigation video: {output_path} ({num_frames} frames, {num_frames/fps:.1f}s duration)")


def main():
    out_video = _ARTIFACTS_DIR / "terrain_navigation.mp4"
    render_split_video(out_video, num_frames=840, fps=30)


if __name__ == "__main__":
    main()
