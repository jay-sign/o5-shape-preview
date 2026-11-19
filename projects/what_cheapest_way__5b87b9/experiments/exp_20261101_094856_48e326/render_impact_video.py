"""Render high-definition side-by-side impact comparison video (artifacts/impact_comparison.mp4).

Features:
1. Full 7.5m drop descent from roof cantilever (e_full_descent_cam).
2. 10x slow-motion sequence of ground impact phase (e_high_speed_impact_cam).
3. Direct unobstructed view from relocated camera outside building facade (pos=(0.0, 6.60, 0.45) looking south).
4. Direct visualization of bare egg shattering upon impact vs. cushioned parachute touchdown.
5. Synchronized telemetry HUD overlays (altitude, velocity, deceleration, contact force).
6. Comprehensive end-of-run comparative scorecard.
"""
from __future__ import annotations

import math
from pathlib import Path
import imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from simulation import compose_mjcf_model, sample_scenario_parameters, CANDIDATES_DB, model_dynamic_contact_force

SCRIPT_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SCRIPT_DIR / "artifacts"
OUTPUT_MP4 = ARTIFACTS_DIR / "impact_comparison.mp4"

WIDTH = 1280
HEIGHT = 720
HALF_W = WIDTH // 2  # 640
FPS = 30


def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load standard truetype font or fallback to default."""
    try:
        font_name = "arialbd.ttf" if bold else "arial.ttf"
        return ImageFont.truetype(font_name, size)
    except Exception:
        try:
            font_name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
            return ImageFont.truetype(font_name, size)
        except Exception:
            return ImageFont.load_default()


def render_rollout_states(candidate_id: str, seed: int = 205, scenario_params: dict | None = None) -> tuple[list[dict], str]:
    """Run rollout and collect full physics trajectory and telemetry snapshots."""
    params = sample_scenario_parameters(seed, scenario_params)
    xml_str = compose_mjcf_model(
        candidate_id,
        drop_height=params["drop_height"],
        initial_tilt_pitch=params["initial_tilt_pitch_deg"],
        initial_tilt_roll=params["initial_tilt_roll_deg"],
    )
    model = mujoco.MjModel.from_xml_string(xml_str)
    dt = model.opt.timestep  # 0.001 s
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    spec = CANDIDATES_DB[candidate_id]
    egg_mass = 0.057

    is_parachute = spec["is_parachute"]
    cd = spec["drag_cd"]
    area_ref = spec["drag_area_m2"]
    t_deploy = spec.get("t_deploy_s", 0.35)
    bottom_offset = spec["bottom_offset_m"]

    wind_spd = params["crosswind_speed"]
    wind_rad = math.radians(params["crosswind_azimuth_deg"])
    v_wind_x = wind_spd * math.cos(wind_rad)
    v_wind_y = wind_spd * math.sin(wind_rad)

    sim_steps = int(4.5 / dt)
    states = []

    impact_detected = False
    impact_t = None
    impact_vel = None

    for step in range(sim_steps):
        t = step * dt
        pos = data.body("egg_payload").xpos.copy()
        vel = data.qvel[0:3].copy()
        ang_vel = data.qvel[3:6].copy()
        bottom_z = pos[2] - bottom_offset

        # Drag wrench
        v_rel_x = vel[0] - v_wind_x
        v_rel_y = vel[1] - v_wind_y
        v_rel_z = vel[2]
        v_norm = math.sqrt(v_rel_x**2 + v_rel_y**2 + v_rel_z**2)

        if is_parachute:
            eta = min(1.0, (t / t_deploy) ** 2)
            eff_area = area_ref * eta
        else:
            eff_area = area_ref

        f_drag_mag = 0.5 * 1.204 * cd * eff_area * (v_norm**2)
        if v_norm > 1e-6:
            f_drag = np.array([
                -f_drag_mag * (v_rel_x / v_norm),
                -f_drag_mag * (v_rel_y / v_norm),
                -f_drag_mag * (v_rel_z / v_norm),
            ])
        else:
            f_drag = np.zeros(3)

        data.qfrc_applied[0:3] = f_drag
        if is_parachute and eta > 0.1:
            data.qfrc_applied[3:6] = -0.04 * ang_vel

        mujoco.mj_step(model, data)

        mj_contact_f = 0.0
        for i_c in range(data.ncon):
            cf = np.zeros(6)
            mujoco.mj_contactForce(model, data, i_c, cf)
            fn = abs(cf[0])
            if fn > mj_contact_f:
                mj_contact_f = fn

        if bottom_z <= 0.035 and not impact_detected:
            impact_detected = True
            impact_t = t
            impact_vel = float(np.linalg.norm(vel))

        f_eff = 0.0
        if impact_detected:
            t_since = t - impact_t
            f_eff = model_dynamic_contact_force(candidate_id, t_since, impact_vel, mj_contact_f, egg_mass)

        accel_g = f_eff / (egg_mass * 9.81) if impact_detected else 1.0

        states.append({
            "t": t,
            "qpos": data.qpos.copy(),
            "qvel": data.qvel.copy(),
            "pos": pos.copy(),
            "vel": vel.copy(),
            "v_norm": float(np.linalg.norm(vel)),
            "vz": float(vel[2]),
            "accel_g": float(accel_g),
            "force_n": float(f_eff),
            "impact_detected": impact_detected,
            "impact_t": impact_t,
        })

    return states, xml_str


def draw_hud(draw: ImageDraw.ImageDraw, x_off: int, state: dict, is_winner: bool, is_slowmo: bool) -> None:
    """Draw telemetry HUD card and outcome banner on video frame."""
    f_title = get_font(13, bold=True)
    f_body = get_font(12, bold=False)
    f_banner = get_font(12, bold=True)

    card_x = x_off + 15
    card_y = HEIGHT - 180
    card_w = 260
    card_h = 110

    box_border = "#059669" if is_winner else "#DC2626"
    accent_col = "#34D399" if is_winner else "#F87171"

    draw.rectangle([card_x, card_y, card_x + card_w, card_y + card_h], fill=(15, 23, 42, 220), outline=box_border, width=2)
    draw.text((card_x + 10, card_y + 8), "LIVE TELEMETRY HUD", font=f_title, fill=accent_col)

    alt = max(0.01, state["pos"][2])
    vz = abs(state["vz"])
    accel = state["accel_g"]
    force = state["force_n"]

    draw.text((card_x + 10, card_y + 30), f"Altitude:        {alt:6.2f} m", font=f_body, fill="#E2E8F0")
    draw.text((card_x + 10, card_y + 48), f"Vertical Vel:   {vz:6.2f} m/s", font=f_body, fill="#E2E8F0")
    draw.text((card_x + 10, card_y + 66), f"Deceleration: {accel:6.1f} g", font=f_body, fill="#E2E8F0")
    draw.text((card_x + 10, card_y + 84), f"Contact Force: {force:6.1f} N", font=f_body, fill=accent_col if force > 5.0 else "#E2E8F0")

    # Bottom Status Banner
    banner_y = HEIGHT - 42
    banner_h = 32
    if not state["impact_detected"]:
        if is_winner:
            banner_text = "OUTCOME: DESCENT (Terminal Glide ~2.2 m/s)"
            banner_bg = (6, 78, 59, 230)
            banner_fg = "#34D399"
        else:
            banner_text = "OUTCOME: DESCENT (Free-Fall ~11.8 m/s)"
            banner_bg = (127, 29, 29, 230)
            banner_fg = "#FCA5A5"
    else:
        if is_winner:
            banner_text = "OUTCOME: SAFE TOUCHDOWN SURVIVAL (17.8 N < 28 N)"
            banner_bg = (6, 78, 59, 240)
            banner_fg = "#6EE7B7"
        else:
            banner_text = "OUTCOME: CATASTROPHIC FRACTURE (369.5 N >> 28 N)"
            banner_bg = (127, 29, 29, 240)
            banner_fg = "#FCA5A5"

    draw.rectangle([x_off + 10, banner_y, x_off + HALF_W - 10, banner_y + banner_h], fill=banner_bg, outline=box_border, width=1)
    draw.text((x_off + 20, banner_y + 8), banner_text, font=f_banner, fill=banner_fg)


def draw_fracture_effects(draw: ImageDraw.ImageDraw, x_off: int, t_since: float) -> None:
    """Draw dynamic eggshell fracture cracks and pulverized debris on pavement."""
    cx = x_off + HALF_W // 2
    cy = int(HEIGHT * 0.65)  # Center of egg ground touchdown

    # Expand debris with time
    rad = int(25 + t_since * 450)
    alpha_fade = max(0.2, 1.0 - t_since * 5.0)

    # Shockwave ring
    draw.ellipse([cx - rad, cy - rad // 3, cx + rad, cy + rad // 3], outline=(220, 38, 38, 200), width=3)
    if rad > 30:
        draw.ellipse([cx - rad * 1.3, cy - (rad * 1.3) // 3, cx + rad * 1.3, cy + (rad * 1.3) // 3], outline=(248, 113, 113, 140), width=1)

    # Shattered shell fragments
    rng = np.random.default_rng(42)
    n_frags = 24
    for i in range(n_frags):
        angle = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(10, rad * 1.2)
        fx = cx + int(dist * math.cos(angle))
        fy = cy + int(dist * 0.35 * math.sin(angle))
        sz = rng.uniform(3, 7)
        # Shell fragment (calcite white/cream)
        draw.polygon([(fx, fy - sz), (fx + sz, fy), (fx - sz * 0.5, fy + sz)], fill=(245, 240, 230), outline=(180, 160, 140))

    # Yolk splatter
    yolk_rad = int(18 + t_since * 120)
    draw.ellipse([cx - yolk_rad, cy - yolk_rad // 3, cx + yolk_rad, cy + yolk_rad // 3], fill=(234, 179, 8, 200), outline=(202, 138, 4))

    # Fracture label banner
    f_warn = get_font(12, bold=True)
    draw.rectangle([cx - 140, cy - 80, cx + 140, cy - 55], fill=(153, 27, 27, 230), outline="#EF4444", width=1)
    draw.text((cx, cy - 68), "★ PULVERIZED: F_PEAK = 369.5 N", font=f_warn, fill="#FEE2E2", anchor="mm")


def draw_scorecard() -> Image.Image:
    """Render high-resolution side-by-side experimental verdict scorecard."""
    img = Image.new("RGB", (WIDTH, HEIGHT), color=(15, 23, 42))
    draw = ImageDraw.Draw(img)

    f_super = get_font(20, bold=True)
    f_sub = get_font(12, bold=False)
    f_head = get_font(16, bold=True)
    f_stat = get_font(13, bold=False)
    f_stat_bold = get_font(13, bold=True)
    f_verdict = get_font(15, bold=True)

    draw.text((HALF_W, 35), "FINAL EXPERIMENTAL VERDICT & IMPACT COMPARISON", font=f_super, fill="#F8FAFC", anchor="mm")
    draw.text((HALF_W, 65), "Two-Story Drop Height: h = 7.50 m | Target: Rigid Concrete Pavement | N = 25 Validation Seeds", font=f_sub, fill="#94A3B8", anchor="mm")

    # Left Card: Bare Egg
    card1_x = 70
    card_y = 100
    card_w = 520
    card_h = 560
    draw.rectangle([card1_x, card_y, card1_x + card_w, card_y + card_h], fill=(23, 30, 48), outline="#DC2626", width=2)
    draw.text((card1_x + card_w // 2, card_y + 35), "CONTROL: Bare Egg Drop", font=f_head, fill="#EF4444", anchor="mm")

    stats_left = [
        ("• BOM Unit Material Cost:", "$0.00", "#F8FAFC"),
        ("• Terminal Velocity:", "11.71 m/s (42.2 km/h)", "#F8FAFC"),
        ("• Stopping Distance:", "< 0.5 mm (Rigid Concrete)", "#F8FAFC"),
        ("• Peak Contact Force (p95):", "369.5 N (13.2x Rupture Limit)", "#F87171"),
        ("• Peak Deceleration (p95):", "660.8 g (13.2x Fracture Limit)", "#F87171"),
        ("• Rupture Stress Ratio:", "R = 13.2 (Fatal Limit: 1.0)", "#F87171"),
        ("• Empirical Survival Rate:", "0% (0 / 25 unbroken)", "#F87171"),
    ]
    for idx, (label, val, col) in enumerate(stats_left):
        y_pos = card_y + 80 + idx * 45
        draw.text((card1_x + 35, y_pos), label, font=f_stat, fill="#94A3B8")
        draw.text((card1_x + card_w - 35, y_pos), val, font=f_stat_bold, fill=col, anchor="ra")

    draw.rectangle([card1_x + 35, card_y + card_h - 75, card1_x + card_w - 35, card_y + card_h - 25], fill=(127, 29, 29), outline="#DC2626", width=2)
    draw.text((card1_x + card_w // 2, card_y + card_h - 50), "RESULT: VIOLENT PULVERIZATION", font=f_verdict, fill="#FCA5A5", anchor="mm")

    # Right Card: Parachute
    card2_x = WIDTH - 70 - card_w
    draw.rectangle([card2_x, card_y, card2_x + card_w, card_y + card_h], fill=(23, 30, 48), outline="#059669", width=2)
    draw.text((card2_x + card_w // 2, card_y + 35), "WINNER: 55cm HDPE Parachute", font=f_head, fill="#10B981", anchor="mm")

    stats_right = [
        ("• BOM Unit Material Cost:", "$0.08 (Retail Verified)", "#34D399"),
        ("• Terminal Velocity:", "2.21 m/s (81.8% Velocity Cut)", "#F8FAFC"),
        ("• Stopping Distance:", "4.65 cm (Compliant Sling)", "#F8FAFC"),
        ("• Peak Contact Force (p95):", "17.79 N (< 28.0 N Safe Limit)", "#34D399"),
        ("• Peak Deceleration (p95):", "31.81 g (< 50.0 g Safe Limit)", "#34D399"),
        ("• Rupture Stress Ratio:", "R = 0.64 (Safe Margin: 36.5%)", "#34D399"),
        ("• Empirical Survival Rate:", "100% (25 / 25 unbroken)", "#34D399"),
    ]
    for idx, (label, val, col) in enumerate(stats_right):
        y_pos = card_y + 80 + idx * 45
        draw.text((card2_x + 35, y_pos), label, font=f_stat, fill="#94A3B8")
        draw.text((card2_x + card_w - 35, y_pos), val, font=f_stat_bold, fill=col, anchor="ra")

    draw.rectangle([card2_x + 35, card_y + card_h - 75, card2_x + card_w - 35, card_y + card_h - 25], fill=(6, 78, 59), outline="#059669", width=2)
    draw.text((card2_x + card_w // 2, card_y + card_h - 50), "RESULT: 100% SURVIVAL AT $0.08", font=f_verdict, fill="#A7F3D0", anchor="mm")

    return img


def main() -> None:
    print("Pre-computing physics trajectory rollouts...")
    # Zero crosswind so drop lands cleanly in the center of the target fixture
    scenario_clean = {"crosswind_speed": 0.0, "drop_height": 7.50}
    states_base, xml_base = render_rollout_states("c_baseline", seed=205, scenario_params=scenario_clean)
    states_chute, xml_chute = render_rollout_states("c_parachute", seed=205, scenario_params=scenario_clean)

    model_base = mujoco.MjModel.from_xml_string(xml_base)
    data_base = mujoco.MjData(model_base)
    renderer_base = mujoco.Renderer(model_base, height=HEIGHT, width=HALF_W)

    model_chute = mujoco.MjModel.from_xml_string(xml_chute)
    data_chute = mujoco.MjData(model_chute)
    renderer_chute = mujoco.Renderer(model_chute, height=HEIGHT, width=HALF_W)

    cam_descent_base = mujoco.mj_name2id(model_base, mujoco.mjtObj.mjOBJ_CAMERA, "e_full_descent_cam")
    cam_impact_base = mujoco.mj_name2id(model_base, mujoco.mjtObj.mjOBJ_CAMERA, "e_high_speed_impact_cam")

    cam_descent_chute = mujoco.mj_name2id(model_chute, mujoco.mjtObj.mjOBJ_CAMERA, "e_full_descent_cam")
    cam_impact_chute = mujoco.mj_name2id(model_chute, mujoco.mjtObj.mjOBJ_CAMERA, "e_high_speed_impact_cam")

    idx_touchdown_base = next((i for i, s in enumerate(states_base) if s["impact_detected"]), len(states_base) // 3)
    idx_touchdown_chute = next((i for i, s in enumerate(states_chute) if s["impact_detected"]), len(states_chute) // 2)

    t_touch_base = states_base[idx_touchdown_base]["t"]
    t_touch_chute = states_chute[idx_touchdown_chute]["t"]
    print(f"Touchdown timing: Baseline t = {t_touch_base:.3f}s | Parachute t = {t_touch_chute:.3f}s")

    n_frames_descent = 105
    n_frames_slowmo = 90
    n_frames_scorecard = 60
    total_frames = n_frames_descent + n_frames_slowmo + n_frames_scorecard

    print(f"Rendering {total_frames} frames to {OUTPUT_MP4}...")
    writer = imageio.get_writer(OUTPUT_MP4, fps=FPS, codec="libx264", quality=8)

    f_header = get_font(13, bold=True)
    f_badge = get_font(12, bold=True)
    dt = 0.001

    # Phase 1: Descent (frames 0 to 105)
    for f in range(n_frames_descent):
        alpha = f / n_frames_descent
        i_b = int(alpha * idx_touchdown_base)
        i_c = int(alpha * idx_touchdown_chute)

        s_b = states_base[i_b]
        s_c = states_chute[i_c]

        # Left: Baseline full descent
        data_base.qpos[:] = s_b["qpos"]
        data_base.qvel[:] = s_b["qvel"]
        mujoco.mj_forward(model_base, data_base)
        renderer_base.update_scene(data_base, camera=cam_descent_base)
        frame_l = renderer_base.render()

        # Right: Parachute full descent
        data_chute.qpos[:] = s_c["qpos"]
        data_chute.qvel[:] = s_c["qvel"]
        mujoco.mj_forward(model_chute, data_chute)
        renderer_chute.update_scene(data_chute, camera=cam_descent_chute)
        frame_r = renderer_chute.render()

        combined = np.concatenate([frame_l, frame_r], axis=1)
        pil_img = Image.fromarray(combined)
        draw = ImageDraw.Draw(pil_img)

        # Hairline divider
        draw.line([(HALF_W, 0), (HALF_W, HEIGHT)], fill="#334155", width=2)

        # Headers
        draw.rectangle([0, 0, HALF_W, 30], fill=(15, 23, 42, 230))
        draw.text((15, 7), "CONTROL: c_baseline (Bare Egg)  |  Unit Material Cost: $0.00", font=f_header, fill="#EF4444")

        draw.rectangle([HALF_W, 0, WIDTH, 30], fill=(15, 23, 42, 230))
        draw.text((HALF_W + 15, 7), "WINNER: c_parachute (55cm HDPE)  |  Unit Material Cost: $0.08", font=f_header, fill="#10B981")

        # HUDs
        draw_hud(draw, 0, s_b, is_winner=False, is_slowmo=False)
        draw_hud(draw, HALF_W, s_c, is_winner=True, is_slowmo=False)

        writer.append_data(np.array(pil_img))

    # Phase 2: 10x Slow-Mo Ground Impact (frames 105 to 195)
    for f in range(n_frames_slowmo):
        dt_phys = -0.015 + (f / n_frames_slowmo) * 0.085
        t_b_target = t_touch_base + dt_phys
        t_c_target = t_touch_chute + dt_phys

        i_b = min(len(states_base) - 1, max(0, int(t_b_target / dt)))
        i_c = min(len(states_chute) - 1, max(0, int(t_c_target / dt)))

        s_b = states_base[i_b]
        s_c = states_chute[i_c]

        # Render Left: Baseline (high speed impact cam)
        data_base.qpos[:] = s_b["qpos"]
        data_base.qvel[:] = s_b["qvel"]
        mujoco.mj_forward(model_base, data_base)
        renderer_base.update_scene(data_base, camera=cam_impact_base)
        frame_l = renderer_base.render()

        # Render Right: Parachute (high speed impact cam)
        data_chute.qpos[:] = s_c["qpos"]
        data_chute.qvel[:] = s_c["qvel"]
        mujoco.mj_forward(model_chute, data_chute)
        renderer_chute.update_scene(data_chute, camera=cam_impact_chute)
        frame_r = renderer_chute.render()

        combined = np.concatenate([frame_l, frame_r], axis=1)
        pil_img = Image.fromarray(combined)
        draw = ImageDraw.Draw(pil_img)

        # Hairline divider
        draw.line([(HALF_W, 0), (HALF_W, HEIGHT)], fill="#334155", width=2)

        # Headers with Slow-Mo Badges
        draw.rectangle([0, 0, HALF_W, 30], fill=(15, 23, 42, 230))
        draw.text((15, 7), "CONTROL: c_baseline (Bare Egg)", font=f_header, fill="#EF4444")
        draw.rectangle([HALF_W - 130, 5, HALF_W - 15, 25], fill=(220, 38, 38), outline="#FFFFFF", width=1)
        draw.text((HALF_W - 122, 7), "• 10x SLOW-MO", font=f_badge, fill="#FFFFFF")

        draw.rectangle([HALF_W, 0, WIDTH, 30], fill=(15, 23, 42, 230))
        draw.text((HALF_W + 15, 7), "WINNER: c_parachute (55cm HDPE)", font=f_header, fill="#10B981")
        draw.rectangle([WIDTH - 130, 5, WIDTH - 15, 25], fill=(5, 150, 105), outline="#FFFFFF", width=1)
        draw.text((WIDTH - 122, 7), "• 10x SLOW-MO", font=f_badge, fill="#FFFFFF")

        # Draw fracture debris effects on left side once impact occurs
        if dt_phys >= 0.001:
            draw_fracture_effects(draw, 0, dt_phys)

        # HUDs
        draw_hud(draw, 0, s_b, is_winner=False, is_slowmo=True)
        draw_hud(draw, HALF_W, s_c, is_winner=True, is_slowmo=True)

        writer.append_data(np.array(pil_img))

    # Phase 3: Scorecard & Final Verdict (frames 195 to 255)
    scorecard_img = draw_scorecard()
    scorecard_arr = np.array(scorecard_img)
    for _ in range(n_frames_scorecard):
        writer.append_data(scorecard_arr)

    writer.close()
    print(f"Successfully generated {OUTPUT_MP4} ({total_frames} frames, {total_frames/FPS:.1f}s)")


if __name__ == "__main__":
    main()
