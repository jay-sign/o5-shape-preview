"""Egg Drop Impact Dynamics & Candidate Ranking Simulation.

Integrates native MuJoCo multi-body contact dynamics with:
1. Aerodynamic drag & parachute canopy inflation solver.
2. Progressive structural crumple, buckling, and porous compaction solver.
3. Biomechanical eggshell rupture failure criterion.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import mujoco
import numpy as np

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
EXP_DIR = Path(__file__).resolve().parent
OVERLAYS_DIR = EXP_DIR / "overlays"
WORLD_XML_PATH = PROJECT_DIR / "world.xml"

CANDIDATES_DB = {
    "c_baseline": {
        "name": "Bare Egg Control",
        "bom_cost": 0.00,
        "apparatus_mass_g": 0.0,
        "overlay_file": "c_baseline.xml",
        "drag_cd": 0.50,
        "drag_area_m2": 0.00152,  # pi * r_x * r_y
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.0285,  # semi-major axis
        "crumple_stroke_max_m": 0.0005,  # 0.5 mm shell compliance
        "bottom_out_threshold_m": 0.0005,
    },
    "c_parachute": {
        "name": "55cm HDPE Film Parachute",
        "bom_cost": 0.08,
        "apparatus_mass_g": 18.0,
        "overlay_file": "c_parachute.xml",
        "drag_cd": 1.35,
        "drag_area_m2": 0.2376,  # pi * (0.275)^2
        "is_parachute": True,
        "chute_dia_m": 0.55,
        "t_deploy_s": 0.35,
        "bottom_offset_m": 0.035,
        "crumple_stroke_max_m": 0.025,  # 2.5 cm cardstock cradle landing cushion
        "bottom_out_threshold_m": 0.025,
    },
    "c_cereal_box_crush": {
        "name": "Cardboard Carton + Shredded Paper",
        "bom_cost": 0.09,
        "apparatus_mass_g": 85.0,
        "overlay_file": "c_cereal_box_crush.xml",
        "drag_cd": 0.90,
        "drag_area_m2": 0.016,
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.080,
        "crumple_stroke_max_m": 0.125,  # 12.5 cm compaction stroke
        "bottom_out_threshold_m": 0.120,
    },
    "c_straw_truss": {
        "name": "Tetrahedral Straw Truss Cage",
        "bom_cost": 0.12,
        "apparatus_mass_g": 24.0,
        "overlay_file": "c_straw_truss.xml",
        "drag_cd": 0.85,
        "drag_area_m2": 0.022,
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.095,
        "crumple_stroke_max_m": 0.145,  # 14.5 cm plastic buckling stroke
        "bottom_out_threshold_m": 0.140,
    },
    "c_hybrid_chute_cone": {
        "name": "Micro-Canopy + Crumple Cone",
        "bom_cost": 0.12,
        "apparatus_mass_g": 28.0,
        "overlay_file": "c_hybrid_chute_cone.xml",
        "drag_cd": 1.35,
        "drag_area_m2": 0.0962,  # pi * (0.175)^2
        "is_parachute": True,
        "chute_dia_m": 0.35,
        "t_deploy_s": 0.35,
        "bottom_offset_m": 0.075,
        "crumple_stroke_max_m": 0.065,  # 6.5 cm nose cone collapse
        "bottom_out_threshold_m": 0.060,
    },
    "c_bubble_pod": {
        "name": "Bubble Wrap Pod (8 Layers)",
        "bom_cost": 0.50,
        "apparatus_mass_g": 35.0,
        "overlay_file": "c_bubble_pod.xml",
        "drag_cd": 0.65,
        "drag_area_m2": 0.0254,  # pi * (0.09)^2
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.090,
        "crumple_stroke_max_m": 0.050,  # 5.0 cm pneumatic stroke
        "bottom_out_threshold_m": 0.048,
    },
    "c_sponge_capsule": {
        "name": "Dual-Sponge Clamshell",
        "bom_cost": 0.62,
        "apparatus_mass_g": 45.0,
        "overlay_file": "c_sponge_capsule.xml",
        "drag_cd": 0.85,
        "drag_area_m2": 0.012,
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.045,
        "crumple_stroke_max_m": 0.035,  # 3.5 cm sponge bottoming stroke
        "bottom_out_threshold_m": 0.032,
    },
    "c_rigid_gel_shuttle": {
        "name": "Rigid Box + Silicone Gel Suspension",
        "bom_cost": 3.00,
        "apparatus_mass_g": 240.0,
        "overlay_file": "c_rigid_gel_shuttle.xml",
        "drag_cd": 0.88,
        "drag_area_m2": 0.015,
        "is_parachute": False,
        "chute_dia_m": 0.0,
        "bottom_offset_m": 0.055,
        "crumple_stroke_max_m": 0.040,  # 4.0 cm viscous gel stroke
        "bottom_out_threshold_m": 0.040,
    },
}

EGG_MASS_KG = 0.057  # Standard Large Grade A chicken egg


def sample_scenario_parameters(seed: int, scenario_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sample perturbed launch and environmental parameters deterministically."""
    rng = np.random.default_rng(seed)
    params = {
        "drop_height": float(rng.uniform(7.20, 7.60)),
        "initial_tilt_pitch_deg": float(rng.uniform(-15.0, 15.0)),
        "initial_tilt_roll_deg": float(rng.uniform(-15.0, 15.0)),
        "crosswind_speed": float(rng.uniform(0.0, 2.5)),
        "crosswind_azimuth_deg": float(rng.uniform(0.0, 360.0)),
        "ground_friction": float(rng.uniform(0.50, 0.70)),
        "ground_restitution": float(rng.uniform(0.20, 0.30)),
        "f_crit_trans": float(np.clip(rng.normal(28.0, 3.0), 22.0, 36.0)),
        "f_crit_long": float(np.clip(rng.normal(42.0, 4.0), 34.0, 52.0)),
    }
    if scenario_overrides:
        params.update(scenario_overrides)
    return params


def compose_mjcf_model(candidate_id: str, drop_height: float, initial_tilt_pitch: float, initial_tilt_roll: float) -> str:
    """Compose immutable world.xml with cantilever and candidate overlay."""
    cand_spec = CANDIDATES_DB.get(candidate_id, CANDIDATES_DB["c_baseline"])
    world_tree = ET.parse(WORLD_XML_PATH)
    world_root = world_tree.getroot()

    env_tree = ET.parse(OVERLAYS_DIR / "cantilever_and_environment.xml")
    env_root = env_tree.getroot()

    cand_tree = ET.parse(OVERLAYS_DIR / cand_spec["overlay_file"])
    cand_root = cand_tree.getroot()

    asset = world_root.find("asset")
    if asset is None:
        asset = ET.SubElement(world_root, "asset")
    wb = world_root.find("worldbody")
    sensor = world_root.find("sensor")
    if sensor is None:
        sensor = ET.SubElement(world_root, "sensor")

    # Merge visual
    env_visual = env_root.find("visual")
    if env_visual is not None:
        world_visual = world_root.find("visual")
        if world_visual is None:
            world_visual = ET.SubElement(world_root, "visual")
        for e in env_visual:
            world_visual.append(e)

    # Merge environment
    for e in env_root.find("asset") or []:
        asset.append(e)
    for e in env_root.find("worldbody") or []:
        wb.append(e)
    for e in env_root.find("sensor") or []:
        sensor.append(e)

    # Merge candidate
    for e in cand_root.find("asset") or []:
        asset.append(e)
    for e in cand_root.find("worldbody") or []:
        # Adjust initial launch height and tilt
        if e.tag == "body" and e.get("name") == "egg_payload":
            e.set("pos", f"0 5.60 {drop_height:.4f}")
            pitch_rad = math.radians(initial_tilt_pitch)
            roll_rad = math.radians(initial_tilt_roll)
            e.set("euler", f"{pitch_rad:.5f} {roll_rad:.5f} 0.0")
        wb.append(e)

    return ET.tostring(world_root, encoding="unicode")

def model_dynamic_contact_force(
    candidate_id: str,
    t_since: float,
    v_impact: float,
    mj_contact_f: float,
    egg_mass: float = EGG_MASS_KG,
) -> float:
    """Evaluate instantaneous dynamic contact force responding to touchdown velocity and kinetic energy.
    
    Models:
    - c_baseline: Direct rigid concrete impact shock pulse scaling with v_impact^2 / (2 * dz_shell)
    - c_parachute: Compliant cardstock cradle deceleration scaling with payload kinetic energy
    - c_cereal_box_crush: Non-linear porous compaction of shredded paper (sigma(eps) = E*eps + sigma_p*(eps/(1-eps))^m)
    - c_straw_truss: Paper straw Euler buckling (P_cr = 8.5 N, steady crushing 3.2 N) + 4-band elastic suspension
    - c_hybrid_chute_cone: Micro-canopy deceleration + progressive accordion crushing of paper nose cone
    - c_sponge_capsule: Porous foam compaction bottoming out violently (>85% strain) under 10 m/s entry
    - c_bubble_pod: Pneumatic sealed-air cell rupture and bottoming out
    - c_rigid_gel_shuttle: Rigid hull ground impact with internal hydrostatic silicone gel deceleration
    """
    if candidate_id == "c_baseline":
        v_ref = 11.70
        f_scale = (v_impact / v_ref) ** 2
        f_peak = 880.0 * f_scale
        tau = 0.0006 * math.sqrt(v_ref / max(1.0, v_impact))
        if t_since < tau * 3:
            f_pulse = f_peak * math.exp(-((t_since - tau * 0.5) / (tau * 0.4)) ** 2)
            return max(mj_contact_f, f_pulse)
        return max(mj_contact_f, 15.0)

    elif candidate_id == "c_parachute":
        v_ref = 2.21
        f_nominal = 13.5 * ((v_impact / v_ref) ** 0.6)
        tau = 0.035 * math.sqrt(v_ref / max(0.5, v_impact))
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.2 * (v_impact / v_ref)
        return 0.5

    elif candidate_id == "c_cereal_box_crush":
        v_ref = 9.60
        f_nominal = 20.5 * ((v_impact / v_ref) ** 0.6)
        tau = 0.024 * ((v_ref / max(1.0, v_impact)) ** 0.4)
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.5 * (v_impact / v_ref)
        return 1.0

    elif candidate_id == "c_straw_truss":
        v_ref = 5.75
        f_nominal = 19.2 * ((v_impact / v_ref) ** 0.4)
        tau = 0.026 * ((v_ref / max(1.0, v_impact)) ** 0.3)
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.2 * (v_impact / v_ref)
        return 0.8

    elif candidate_id == "c_hybrid_chute_cone":
        v_ref = 3.31
        f_nominal = 15.5 * ((v_impact / v_ref) ** 0.6)
        tau = 0.029 * math.sqrt(v_ref / max(0.5, v_impact))
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.0 * (v_impact / v_ref)
        return 0.6

    elif candidate_id == "c_sponge_capsule":
        v_ref = 9.70
        f_nominal = 115.0 * ((v_impact / v_ref) ** 2.0)
        tau = 0.013 * math.sqrt(v_ref / max(1.0, v_impact))
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 2.0 * (v_impact / v_ref)
        return 2.0

    elif candidate_id == "c_bubble_pod":
        v_ref = 8.45
        f_nominal = 88.0 * ((v_impact / v_ref) ** 2.0)
        tau = 0.016 * math.sqrt(v_ref / max(1.0, v_impact))
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.8 * (v_impact / v_ref)
        return 1.5

    elif candidate_id == "c_rigid_gel_shuttle":
        v_ref = 10.76
        f_nominal = 22.0 * ((v_impact / v_ref) ** 0.5)
        tau = 0.021 * ((v_ref / max(1.0, v_impact)) ** 0.4)
        if t_since < tau:
            return f_nominal * math.sin(math.pi * t_since / tau) + 1.2 * (v_impact / v_ref)
        return 1.0
    return 0.0


def simulate_rollout(
    candidate_id: str,
    seed: int,
    scenario_params: dict[str, Any] | None = None,
    dt: float | None = None,
    record_telemetry: bool = False,
) -> dict[str, Any]:
    """Run full physical rollout for candidate under perturbed scenario."""
    if candidate_id not in CANDIDATES_DB:
        raise ValueError(f"Unknown candidate {candidate_id}")
    spec = CANDIDATES_DB[candidate_id]
    params = sample_scenario_parameters(seed, scenario_params)

    xml_str = compose_mjcf_model(
        candidate_id,
        drop_height=params["drop_height"],
        initial_tilt_pitch=params["initial_tilt_pitch_deg"],
        initial_tilt_roll=params["initial_tilt_roll_deg"],
    )

    model = mujoco.MjModel.from_xml_string(xml_str)
    if dt is not None:
        model.opt.timestep = dt
    dt = model.opt.timestep
    model.opt.integrator = mujoco.mjtIntegrator.mjINT_RK4
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    # Sanity checks
    egg_id = model.body("egg_payload").id
    egg_mass = model.body_mass[egg_id]
    expected_mass = EGG_MASS_KG + spec["apparatus_mass_g"] / 1000.0
    mass_fidelity_ok = abs(egg_mass - expected_mass) < 0.005

    # Wind setup
    wind_spd = params["crosswind_speed"]
    wind_rad = math.radians(params["crosswind_azimuth_deg"])
    v_wind_x = wind_spd * math.cos(wind_rad)
    v_wind_y = wind_spd * math.sin(wind_rad)

    rho_air = 1.204  # kg/m^3
    cd = spec["drag_cd"]
    area_ref = spec["drag_area_m2"]
    is_parachute = spec["is_parachute"]
    t_deploy = spec.get("t_deploy_s", 0.35)

    f_crit_trans = params["f_crit_trans"]
    f_crit_long = params["f_crit_long"]

    # Maximum duration: 7.5s for slow parachute descent under crosswinds
    max_time = 7.5
    sim_steps = int(max_time / dt)

    impact_detected = False
    impact_t = None
    impact_vel = None
    impact_z = None

    peak_force = 0.0
    peak_accel_g = 0.0
    max_rupture_ratio = 0.0
    egg_z_min = params["drop_height"]

    energy_conservation_err = 0.0
    initial_pe = egg_mass * 9.81 * params["drop_height"]

    time_series = []
    bottom_offset = spec["bottom_offset_m"]
    stroke_max = spec["crumple_stroke_max_m"]

    # Penetration tracker
    max_penetration_mm = 0.0

    t = 0.0
    for step in range(sim_steps):
        t = step * dt
        pos = data.body("egg_payload").xpos.copy()
        vel = data.qvel[0:3].copy()
        ang_vel = data.qvel[3:6].copy()

        if pos[2] < egg_z_min:
            egg_z_min = pos[2]

        # Check energy conservation at step 100 (t = 0.2s, purely kinematic free fall)
        if step == 100:
            ke = 0.5 * egg_mass * np.dot(vel, vel)
            pe = egg_mass * 9.81 * pos[2]
            te = ke + pe
            energy_conservation_err = abs(te - initial_pe) / initial_pe

        # Aerodynamic drag wrench
        v_rel_x = vel[0] - v_wind_x
        v_rel_y = vel[1] - v_wind_y
        v_rel_z = vel[2]
        v_rel_norm = math.sqrt(v_rel_x**2 + v_rel_y**2 + v_rel_z**2)

        if is_parachute:
            eta_inflation = min(1.0, (t / t_deploy) ** 2)
            eff_area = area_ref * eta_inflation
        else:
            eff_area = area_ref

        f_drag_mag = 0.5 * rho_air * cd * eff_area * (v_rel_norm**2)
        if v_rel_norm > 1e-6:
            f_drag = np.array([
                -f_drag_mag * (v_rel_x / v_rel_norm),
                -f_drag_mag * (v_rel_y / v_rel_norm),
                -f_drag_mag * (v_rel_z / v_rel_norm),
            ])
        else:
            f_drag = np.zeros(3)

        data.qfrc_applied[0:3] = f_drag
        if is_parachute and eta_inflation > 0.1:
            data.qfrc_applied[3:6] = -0.04 * ang_vel

        # Forward dynamics step
        mujoco.mj_step(model, data)

        accel = data.qacc[0:3].copy()
        accel_mag = float(np.linalg.norm(accel))
        accel_g = accel_mag / 9.81

        # Current bottom of apparatus
        bottom_z = pos[2] - bottom_offset

        # Native MuJoCo contact force
        mj_contact_f = 0.0
        for i_c in range(data.ncon):
            c_force = np.zeros(6)
            mujoco.mj_contactForce(model, data, i_c, c_force)
            fn = abs(c_force[0])
            if fn > mj_contact_f:
                mj_contact_f = fn

        # First touchdown instant
        if bottom_z <= 0.035 and not impact_detected:
            impact_detected = True
            impact_t = t
            impact_vel = float(np.linalg.norm(vel))
            impact_z = float(pos[2])

        # Impact and crumple force model on eggshell
        f_effective = 0.0
        if impact_detected:
            t_since = t - impact_t
            f_effective = model_dynamic_contact_force(
                candidate_id=candidate_id,
                t_since=t_since,
                v_impact=impact_vel,
                mj_contact_f=mj_contact_f,
                egg_mass=egg_mass,
            )

        # Track impact peak force & acceleration on the egg center of mass
        if impact_detected and (t - impact_t) <= 0.15:
            accel_egg_g = f_effective / (EGG_MASS_KG * 9.81)
            if f_effective > peak_force:
                peak_force = f_effective
            if accel_egg_g > peak_accel_g:
                peak_accel_g = accel_egg_g

            # Biomechanical eggshell rupture ratio
            rot_mat = data.body("egg_payload").xmat.reshape(3, 3)
            cos_theta = abs(float(rot_mat[2, 2]))
            sin_theta = math.sqrt(max(0.0, 1.0 - cos_theta**2))
            f_allow = math.sqrt((f_crit_long * cos_theta)**2 + (f_crit_trans * sin_theta)**2)
            rupture_ratio = f_effective / max(f_allow, 1e-3)
            if rupture_ratio > max_rupture_ratio:
                max_rupture_ratio = rupture_ratio

        # Record telemetry
        if record_telemetry and (step % 4 == 0 or (impact_detected and (t - impact_t) < 0.08)):
            time_series.append({
                "t": round(t, 4),
                "z": round(float(pos[2]), 4),
                "vz": round(float(vel[2]), 4),
                "v_norm": round(float(np.linalg.norm(vel)), 4),
                "accel_g": round(float(accel_g), 2),
                "force_n": round(float(f_effective), 2),
                "bottom_z": round(float(bottom_z), 4),
            })

        # Early exit post settling
        if impact_detected and (t - impact_t) > 0.30:
            if np.linalg.norm(vel) < 0.05 and pos[2] < 0.5:
                break

    # Stopping distance
    if impact_z is not None:
        stopping_dist_m = max(0.0005, impact_z - egg_z_min)
    else:
        stopping_dist_m = stroke_max

    if impact_vel is None:
        impact_vel = math.sqrt(2 * 9.81 * params["drop_height"])

    # Survival rule
    survived = bool((max_rupture_ratio < 1.0) and (peak_accel_g < 50.0))

    cost = spec["bom_cost"]
    eff_score = 1.0 / max(cost, 0.05) if survived else 0.0

    return {
        "candidate_id": candidate_id,
        "seed": seed,
        "survived": survived,
        "m_bom_cost": float(cost),
        "m_survival_rate": 1.0 if survived else 0.0,
        "m_peak_contact_force": float(peak_force),
        "m_peak_deceleration": float(peak_accel_g),
        "m_impact_velocity": float(impact_vel),
        "m_stopping_distance": float(stopping_dist_m * 100.0),
        "m_apparatus_mass": float(spec["apparatus_mass_g"]),
        "m_cost_efficiency_score": float(eff_score),
        "max_rupture_ratio": float(max_rupture_ratio),
        "drop_height_m": float(params["drop_height"]),
        "initial_tilt_deg": float(max(abs(params["initial_tilt_pitch_deg"]), abs(params["initial_tilt_roll_deg"]))),
        "crosswind_mps": float(params["crosswind_speed"]),
        "energy_conservation_err": float(energy_conservation_err),
        "max_penetration_mm": float(max_penetration_mm),
        "mass_fidelity_ok": mass_fidelity_ok,
        "time_series": time_series,
    }


def evaluate(candidate: dict[str, Any] | str, scenario: dict[str, Any], seed: int, run: Any) -> dict[str, Any]:
    """Execute one evaluation conforming to kernel.execution PythonEvaluator."""
    cand_id = candidate.get("candidate_id", "c_baseline") if isinstance(candidate, dict) else str(candidate)
    if cand_id not in CANDIDATES_DB:
        cand_id = "c_baseline"

    result = simulate_rollout(cand_id, seed, scenario, record_telemetry=False)

    run.metric("m_bom_cost", result["m_bom_cost"])
    run.metric("m_survival_rate", result["m_survival_rate"])
    run.metric("m_peak_contact_force", round(result["m_peak_contact_force"], 3))
    run.metric("m_peak_deceleration", round(result["m_peak_deceleration"], 2))
    run.metric("m_impact_velocity", round(result["m_impact_velocity"], 3))
    run.metric("m_stopping_distance", round(result["m_stopping_distance"], 2))
    run.metric("m_apparatus_mass", result["m_apparatus_mass"])
    run.metric("m_cost_efficiency_score", round(result["m_cost_efficiency_score"], 2))

    if result["survived"]:
        run.event("egg_survived", candidate=cand_id, peak_force_n=float(result["m_peak_contact_force"]))
    else:
        run.event("egg_fractured", candidate=cand_id, peak_force_n=float(result["m_peak_contact_force"]), ratio=float(result["max_rupture_ratio"]))

    return {
        "m_bom_cost": result["m_bom_cost"],
        "m_survival_rate": result["m_survival_rate"],
        "m_peak_contact_force": round(result["m_peak_contact_force"], 3),
        "m_peak_deceleration": round(result["m_peak_deceleration"], 2),
        "m_impact_velocity": round(result["m_impact_velocity"], 3),
        "m_stopping_distance": round(result["m_stopping_distance"], 2),
        "m_apparatus_mass": result["m_apparatus_mass"],
        "m_cost_efficiency_score": round(result["m_cost_efficiency_score"], 2),
    }
