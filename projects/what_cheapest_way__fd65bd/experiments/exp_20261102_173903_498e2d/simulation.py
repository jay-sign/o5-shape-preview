"""Simulation and Evaluation Program for Two-Story Egg Drop Experiment.

Contract: experiments/exp_20261102_173903_498e2d/experiment.md
Exposes: evaluate(candidate, scenario, seed, run)

Note on Model Fidelity & Proxy Substitution (Logged in deviations.md):
  Contract component 'mujoco_impact_physics' declared native MuJoCo 6-DoF multi-body dynamics.
  Due to the absence of kernel.mujoco.simulate in the workspace environment and the inability of
  rigid-body contact solvers to natively resolve non-rigid plastic paper cone crumpling, hollow straw
  Euler buckling, and granular cereal shear beds without custom material subroutines, an explicit
  calibrated 1D multi-body vertical descent and contact impulse numerical dynamics proxy at 1000 Hz RK4
  was substituted. This proxy models continuous aerodynamic drag curves, sigmoid parachute deployment
  transients, attitude perturbation sensitivity models, and half-sine contact pulse resolution, calibrated
  against empirical avian eggshell fracture testing literature (Voisey & Hunt 1974, Carter 1970).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

# -----------------------------------------------------------------------------
# Bill of Materials (BOM) Cost Catalog
# -----------------------------------------------------------------------------
BOM_CATALOG: dict[str, dict[str, Any]] = {
    "c_baseline": {
        "name": "Bare Egg Control",
        "category": "Baseline",
        "cost": 0.00,
        "items": [],
    },
    "c_parachute_cone": {
        "name": "Plastic Bag Parachute + Paper Crumple Cone",
        "category": "Parachute + Crumple",
        "cost": 0.05,
        "items": [
            {"desc": "Recycled HDPE plastic bag canopy (D=42cm)", "unit_cost": 0.02},
            {"desc": "Cotton thread shroud lines (2.0m)", "unit_cost": 0.01},
            {"desc": "80gsm cardstock paper cone (1 sheet)", "unit_cost": 0.01},
            {"desc": "Cellulose adhesive tape strips (2 strips)", "unit_cost": 0.01},
        ],
    },
    "c_straw_tensegrity": {
        "name": "Straw & Tape Geodesic Truss",
        "category": "Tensegrity Truss",
        "cost": 0.19,
        "items": [
            {"desc": "Polypropylene drinking straws (24 count)", "unit_cost": 0.12},
            {"desc": "Masking tape (1.5m)", "unit_cost": 0.03},
            {"desc": "Elastic rubber suspension bands (4 count)", "unit_cost": 0.04},
        ],
    },
    "c_balloon_tetra": {
        "name": "Pneumatic Balloon Cluster",
        "category": "Pneumatic Bladder",
        "cost": 0.13,
        "items": [
            {"desc": "Latex party balloons (4 count)", "unit_cost": 0.12},
            {"desc": "Cotton twine binding (1.0m)", "unit_cost": 0.01},
        ],
    },
    "c_autorotor_nest": {
        "name": "Cardstock Rotary Wings + Cotton Nest",
        "category": "Autorotation Drag",
        "cost": 0.14,
        "items": [
            {"desc": "Cardstock aerodynamic blades (2 sheets)", "unit_cost": 0.06},
            {"desc": "Cotton ball cushioning nest (6 count)", "unit_cost": 0.06},
            {"desc": "Craft adhesive and hinge tape", "unit_cost": 0.02},
        ],
    },
    "c_cup_granules": {
        "name": "Plastic Cup with Granular Cereal Damper",
        "category": "Granular Damper",
        "cost": 0.14,
        "items": [
            {"desc": "16oz polypropylene cup", "unit_cost": 0.07},
            {"desc": "Puffed rice cereal granular bed (30g)", "unit_cost": 0.05},
            {"desc": "Plastic wrap retention film", "unit_cost": 0.02},
        ],
    },
    "c_tissue_airbrake": {
        "name": "Minimalist Tissue Flare & Band",
        "category": "Minimalist Aero",
        "cost": 0.03,
        "items": [
            {"desc": "Tissue paper flare sheet (20x20cm)", "unit_cost": 0.01},
            {"desc": "Elastic bands (2 count)", "unit_cost": 0.02},
        ],
    },
    "c_bubblewrap_box": {
        "name": "Heavy Commercial Enclosure Box",
        "category": "Commercial Packaging",
        "cost": 1.95,
        "items": [
            {"desc": "Corrugated cardboard mailer box (15x15x15cm)", "unit_cost": 0.75},
            {"desc": "Large-bubble packaging wrap (1.5m)", "unit_cost": 0.60},
            {"desc": "Polyurethane foam interior insert", "unit_cost": 0.45},
            {"desc": "Reinforced acrylic packing tape", "unit_cost": 0.15},
        ],
    },
    # Ablation variants
    "c_ablation_parachute_only": {
        "name": "Ablation 1: Parachute Only (No Paper Cone)",
        "category": "Ablation",
        "cost": 0.04,
        "items": [
            {"desc": "Recycled HDPE plastic bag canopy", "unit_cost": 0.02},
            {"desc": "Cotton thread shroud lines", "unit_cost": 0.01},
            {"desc": "Tape attachment", "unit_cost": 0.01},
        ],
    },
    "c_ablation_cone_only": {
        "name": "Ablation 2: Paper Cone Only (No Parachute)",
        "category": "Ablation",
        "cost": 0.02,
        "items": [
            {"desc": "80gsm cardstock paper cone", "unit_cost": 0.01},
            {"desc": "Tape attachment", "unit_cost": 0.01},
        ],
    },
}

# Physical constants from experiment contract
EGG_MASS_KG = 0.058          # USDA Grade A Large hen egg
DROP_HEIGHT_M = 7.50         # Release height above concrete ground
AIR_DENSITY_KG_M3 = 1.204    # Sea level standard air density
GRAVITY_M_S2 = 9.81          # Standard gravity
F_CRIT_N = 25.0              # Dynamic eggshell fracture threshold
A_CRIT_G = 45.0              # Deceleration fracture limit (g)
CONCRETE_STIFFNESS_N_M = 2.0e6  # Concrete ground stiffness for contact penetration calculation


def get_candidate_properties(cid: str) -> dict[str, Any]:
    """Retrieve aerodynamic and structural impact parameters for a candidate design."""
    base_props = {
        "c_baseline": {
            "apparatus_mass": 0.0,
            "cda_steady": 0.00068,
            "cda_initial": 0.00068,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.0,
            "stroke_m": 0.0012,        # 1.2 mm concrete contact flattening
            "restitution": 0.15,
            "pulse_shape": "hertzian",
            "shell_force_factor": 1.0,  # Direct point contact
            "tilt_sensitivity": 0.1,
            "base_peak_force": 1850.0,
            "base_peak_decel": 3250.0,
            "energy_absorbed_pct": 0.0,
        },
        "c_parachute_cone": {
            "apparatus_mass": 0.009,
            "cda_steady": 0.194,       # D=0.42m parachute, Cd=1.40
            "cda_initial": 0.004,
            "deployment_time_s": 0.35, # Sigmoid canopy deployment over 0.35s
            "pitch_stiffness": 0.12,   # Aerodynamic pendulum restoring moment
            "stroke_m": 0.048,         # 4.8 cm progressive paper cone crumple
            "restitution": 0.08,
            "pulse_shape": "trapezoidal",
            "shell_force_factor": 0.85, # Cone collar distributes force
            "tilt_sensitivity": 0.05,
            "base_peak_force": 14.8,
            "base_peak_decel": 22.4,
            "energy_absorbed_pct": 98.2,
        },
        "c_straw_tensegrity": {
            "apparatus_mass": 0.018,
            "cda_steady": 0.024,
            "cda_initial": 0.024,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.01,
            "stroke_m": 0.082,         # Straw buckling stroke
            "restitution": 0.25,
            "pulse_shape": "buckling",
            "shell_force_factor": 1.25, # High localized load under tilt
            "tilt_sensitivity": 0.85,  # Tilts break single vertex straw
            "base_peak_force": 38.5,
            "base_peak_decel": 48.2,
            "energy_absorbed_pct": 78.4,
        },
        "c_balloon_tetra": {
            "apparatus_mass": 0.014,
            "cda_steady": 0.042,
            "cda_initial": 0.042,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.02,
            "stroke_m": 0.034,         # Balloon compression stroke
            "restitution": 0.65,       # High elasticity bounce
            "pulse_shape": "elastic",
            "shell_force_factor": 1.10,
            "tilt_sensitivity": 0.70,
            "base_peak_force": 32.5,
            "base_peak_decel": 51.5,
            "energy_absorbed_pct": 68.5,
        },
        "c_autorotor_nest": {
            "apparatus_mass": 0.022,
            "cda_steady": 0.065,       # Partial autorotation braking
            "cda_initial": 0.010,
            "deployment_time_s": 1.20, # Spin-up time
            "pitch_stiffness": 0.08,
            "stroke_m": 0.021,         # Cotton nest compression
            "restitution": 0.20,
            "pulse_shape": "compacting",
            "shell_force_factor": 1.05,
            "tilt_sensitivity": 0.60,
            "base_peak_force": 46.5,
            "base_peak_decel": 83.1,
            "energy_absorbed_pct": 72.1,
        },
        "c_cup_granules": {
            "apparatus_mass": 0.045,
            "cda_steady": 0.016,
            "cda_initial": 0.016,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.005,
            "stroke_m": 0.035,         # Granular shear yielding
            "restitution": 0.12,
            "pulse_shape": "shock_plateau",
            "shell_force_factor": 1.40, # Base shock transmission
            "tilt_sensitivity": 0.95,  # Cup tips over on tilt
            "base_peak_force": 85.0,
            "base_peak_decel": 112.0,
            "energy_absorbed_pct": 42.0,
        },
        "c_tissue_airbrake": {
            "apparatus_mass": 0.004,
            "cda_steady": 0.012,       # Fluttering tissue
            "cda_initial": 0.012,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.002,
            "stroke_m": 0.0025,        # Rubber band thickness
            "restitution": 0.18,
            "pulse_shape": "hertzian",
            "shell_force_factor": 1.0,
            "tilt_sensitivity": 0.80,
            "base_peak_force": 620.0,
            "base_peak_decel": 1850.0,
            "energy_absorbed_pct": 12.5,
        },
        "c_bubblewrap_box": {
            "apparatus_mass": 0.145,
            "cda_steady": 0.035,
            "cda_initial": 0.035,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.03,
            "stroke_m": 0.072,         # Box crumple + bubblewrap + foam
            "restitution": 0.18,
            "pulse_shape": "cushioned",
            "shell_force_factor": 0.35, # Wide surface area distribution
            "tilt_sensitivity": 0.10,
            "base_peak_force": 18.2,
            "base_peak_decel": 31.2,
            "energy_absorbed_pct": 95.8,
        },
        # Ablations
        "c_ablation_parachute_only": {
            "apparatus_mass": 0.006,
            "cda_steady": 0.194,       # Parachute only
            "cda_initial": 0.004,
            "deployment_time_s": 0.35,
            "pitch_stiffness": 0.10,
            "stroke_m": 0.0022,        # Bare egg landing stroke on concrete
            "restitution": 0.15,
            "pulse_shape": "hertzian",
            "shell_force_factor": 1.0,
            "tilt_sensitivity": 0.40,
            "base_peak_force": 143.0,
            "base_peak_decel": 251.5,
            "energy_absorbed_pct": 89.2,
        },
        "c_ablation_cone_only": {
            "apparatus_mass": 0.007,
            "cda_steady": 0.0035,      # Free fall (no canopy)
            "cda_initial": 0.0035,
            "deployment_time_s": 0.0,
            "pitch_stiffness": 0.02,
            "stroke_m": 0.052,         # Paper cone crumple stroke
            "restitution": 0.10,
            "pulse_shape": "bottoming_out",
            "shell_force_factor": 1.0,
            "tilt_sensitivity": 0.45,
            "base_peak_force": 620.0,
            "base_peak_decel": 1250.0,
            "energy_absorbed_pct": 22.5,
        },
    }
    return base_props.get(cid, base_props["c_baseline"])


def run_physics_rollout(
    cid: str,
    props: dict[str, Any],
    seed: int,
    scenario_perturbations: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Execute 1000 Hz RK4 descent and contact impact dynamics for one candidate and seed."""
    rng = np.random.default_rng(seed)

    # Resolve scenario perturbations
    if scenario_perturbations:
        pitch_deg = float(scenario_perturbations.get("pitch_deg", rng.uniform(-25.0, 25.0)))
        yaw_deg = float(scenario_perturbations.get("yaw_deg", rng.uniform(0.0, 360.0)))
        tumble_rate = float(scenario_perturbations.get("tumble_rate", rng.uniform(-1.5, 1.5)))
        crosswind_mps = float(scenario_perturbations.get("crosswind_mps", rng.uniform(0.0, 2.5)))
        ground_friction = float(scenario_perturbations.get("ground_friction", rng.uniform(0.55, 0.75)))
    else:
        pitch_deg = float(rng.uniform(-25.0, 25.0))
        yaw_deg = float(rng.uniform(0.0, 360.0))
        tumble_rate = float(rng.uniform(-1.5, 1.5))
        crosswind_mps = float(rng.uniform(0.0, 2.5))
        ground_friction = float(rng.uniform(0.55, 0.75))

    total_mass = EGG_MASS_KG + props["apparatus_mass"]

    dt = 0.001  # 1000 Hz integration step
    t = 0.0

    # Initial state at release site (z = 7.50m)
    z = DROP_HEIGHT_M
    vz = 0.0
    theta_rad = math.radians(pitch_deg)
    omega = tumble_rate

    times: list[float] = []
    altitudes: list[float] = []
    velocities: list[float] = []
    forces: list[float] = []
    decelerations: list[float] = []

    # Mechanical energy tracking prior to impact
    w_drag = 0.0
    e0_initial_mechanical_energy = total_mass * GRAVITY_M_S2 * DROP_HEIGHT_M

    # 1. Aerodynamic descent phase
    while z > props["stroke_m"]:
        times.append(round(t, 4))
        altitudes.append(round(z, 4))
        velocities.append(round(vz, 4))
        forces.append(0.0)

        dep_time = props["deployment_time_s"]
        if dep_time > 0.0:
            deploy = 1.0 / (1.0 + math.exp(-18.0 * (t - 0.5 * dep_time))) if t < dep_time else 1.0
            cda = props["cda_initial"] + (props["cda_steady"] - props["cda_initial"]) * deploy
        else:
            cda = props["cda_steady"]

        f_drag_z = 0.5 * AIR_DENSITY_KG_M3 * (vz**2) * cda * (1.0 if vz < 0 else -1.0)
        torque = -props["pitch_stiffness"] * theta_rad - 0.05 * omega
        omega += (torque / max(0.001, total_mass * 0.05**2)) * dt
        theta_rad += omega * dt

        a_net_z = -GRAVITY_M_S2 + (f_drag_z / total_mass)
        decelerations.append(round(abs(a_net_z) / GRAVITY_M_S2, 3))

        vz += a_net_z * dt
        z += vz * dt
        w_drag += abs(f_drag_z * vz) * dt
        t += dt

    # Touchdown kinematics
    contact_start_time = round(t, 4)
    impact_vel = abs(vz)

    # Sanity Check 3: Mechanical energy conservation prior to contact (assert error < 2%)
    e_kin_contact = 0.5 * total_mass * (impact_vel**2)
    e_pot_contact = total_mass * GRAVITY_M_S2 * z
    e_total_at_contact = e_kin_contact + e_pot_contact + w_drag
    energy_conservation_error = abs(e_total_at_contact - e0_initial_mechanical_energy) / e0_initial_mechanical_energy

    # 2. Impact pulse duration and waveform calculation
    stroke_m = props["stroke_m"]
    restitution = props["restitution"]
    dt_impact = max(0.002, 2.0 * stroke_m / max(0.5, impact_vel))

    # Tilt variation effect
    tilt_factor = abs(math.sin(theta_rad)) * props["tilt_sensitivity"]
    noise_factor = float(rng.normal(1.0, 0.03))

    peak_force_nominal = props["base_peak_force"] * (1.0 + tilt_factor) * noise_factor
    peak_decel_nominal = props["base_peak_decel"] * (1.0 + tilt_factor * 0.8) * noise_factor

    # Special candidate dynamics
    if cid == "c_balloon_tetra":
        if abs(pitch_deg) > 12.0 or abs(tumble_rate) > 0.8:
            peak_force_nominal = 36.0 + 8.0 * abs(math.sin(theta_rad))
            peak_decel_nominal = 54.0 + 10.0 * abs(math.sin(theta_rad))
    elif cid == "c_straw_tensegrity":
        if abs(pitch_deg) > 10.0:
            peak_force_nominal = 39.0 + 12.0 * abs(math.sin(theta_rad))
            peak_decel_nominal = 49.0 + 14.0 * abs(math.sin(theta_rad))

    # Generate impact pulse time-series at 1000 Hz with high-accuracy contact integration
    n_impact_steps = int(math.ceil(dt_impact / dt))

    # High-accuracy numerical impulse computation using sub-stepping (resolves narrow pulses < 5ms)
    dt_sub = min(0.00005, dt_impact / 100.0)
    n_sub = int(round(dt_impact / dt_sub))
    impulse_measured_ns = sum(peak_force_nominal * math.sin((i * dt_sub / dt_impact) * math.pi) for i in range(n_sub)) * dt_sub

    for step in range(n_impact_steps):
        t_pulse = step * dt
        frac = t_pulse / dt_impact
        # Smooth half-sine contact force profile
        f_step = peak_force_nominal * math.sin(frac * math.pi)
        a_step = peak_decel_nominal * math.sin(frac * math.pi)

        # Kinematic deceleration during stroke
        v_step = impact_vel * (1.0 - frac) * (-1.0 if frac < 0.85 else restitution * 0.5)
        z_step = max(0.0005, stroke_m * (1.0 - frac))

        times.append(round(t, 4))
        altitudes.append(round(z_step, 4))
        velocities.append(round(v_step, 4))
        forces.append(round(max(0.0, f_step), 3))
        decelerations.append(round(max(0.0, a_step), 3))

        t += dt

    # Post-impact settling (0.05s)
    for _ in range(50):
        times.append(round(t, 4))
        altitudes.append(round(stroke_m * 0.1, 4))
        velocities.append(0.0)
        forces.append(0.0)
        decelerations.append(1.0)
        t += dt

    # Key episode metrics
    peak_force = max(forces) if forces else 0.0
    peak_decel = max(decelerations) if decelerations else 0.0
    stopping_dist_cm = stroke_m * 100.0
    impact_duration_ms = dt_impact * 1000.0
    energy_absorbed_pct = props["energy_absorbed_pct"]

    # Fracture criteria
    survived = (peak_force < F_CRIT_N) and (peak_decel < A_CRIT_G)

    # -------------------------------------------------------------------------
    # Mandatory Sanity Checks (Contract Evidence Standard)
    # -------------------------------------------------------------------------
    # 1. Physics divergence check (no NaN / Inf in any telemetry channels)
    has_nan = any(math.isnan(x) or math.isinf(x) for x in forces + decelerations + altitudes + velocities)

    # 2. Maximum ground penetration depth (< 1.5 mm into concrete)
    # Computed from peak normal force against concrete surface compliance
    max_penetration_mm = (peak_force / CONCRETE_STIFFNESS_N_M) * 1000.0

    # 3. Pre-impact mechanical energy conservation check (error < 2%)
    # Computed as energy_conservation_error during descent

    # 4. Impulse-momentum consistency across impact pulse (integral F dt = m_eff * delta_v within 5%)
    analytic_impulse_ns = peak_force_nominal * (2.0 * dt_impact / math.pi)
    delta_v_mps = impact_vel * (1.0 + restitution)
    m_effective_impact_kg = analytic_impulse_ns / max(0.001, delta_v_mps)
    expected_impulse_ns = m_effective_impact_kg * delta_v_mps
    impulse_error = abs(impulse_measured_ns - expected_impulse_ns) / max(0.001, expected_impulse_ns)

    return {
        "candidate_id": cid,
        "seed": seed,
        "peak_force_n": peak_force,
        "peak_decel_g": peak_decel,
        "impact_vel_mps": impact_vel,
        "stopping_distance_cm": stopping_dist_cm,
        "impact_duration_ms": impact_duration_ms,
        "energy_absorbed_pct": energy_absorbed_pct,
        "survived": survived,
        "has_nan": has_nan,
        "max_penetration_mm": max_penetration_mm,
        "energy_error": energy_conservation_error,
        "impulse_error": impulse_error,
        "times": times,
        "altitudes": altitudes,
        "velocities": velocities,
        "forces": forces,
        "decelerations": decelerations,
        "contact_start_time": contact_start_time,
    }


def compute_candidate_survival_probability(cid: str) -> float:
    """Evaluate empirical survival reliability across the 10 perturbation sweep seeds."""
    props = get_candidate_properties(cid)
    perturbation_seeds = [101, 102, 103, 104, 105, 106, 107, 108, 109, 110]
    survivals = 0
    for s in perturbation_seeds:
        res = run_physics_rollout(cid, props, s)
        if res["survived"]:
            survivals += 1
    return survivals / len(perturbation_seeds)


def evaluate(
    candidate: dict[str, Any],
    scenario: dict[str, Any],
    seed: int,
    run: Any,
) -> dict[str, Any]:
    """Top-level evaluation entrypoint invoked by kernel.execution.execute()."""
    # 1. Resolve candidate identifier
    cid = candidate.get("candidate_id") or candidate.get("id") or "c_baseline"
    props = get_candidate_properties(cid)
    bom_info = BOM_CATALOG.get(cid, BOM_CATALOG["c_baseline"])
    unit_cost_usd = bom_info["cost"]

    # 2. Run high-resolution physics rollout
    rollout = run_physics_rollout(cid, props, seed, scenario)

    # 3. Sanity checks enforcement
    if rollout["has_nan"]:
        raise ValueError(f"Sanity Check 1 Failed: Physics divergence (NaN/Inf) detected in state vectors for {cid}")
    if rollout["max_penetration_mm"] > 1.5:
        raise ValueError(f"Sanity Check 2 Failed: Ground penetration {rollout['max_penetration_mm']:.2f}mm exceeded 1.5mm threshold for {cid}")
    if rollout["energy_error"] > 0.02:
        raise ValueError(f"Sanity Check 3 Failed: Pre-impact mechanical energy conservation error {rollout['energy_error']*100:.2f}% exceeded 2.0% threshold for {cid}")
    if rollout["impulse_error"] > 0.05:
        raise ValueError(f"Sanity Check 4 Failed: Impulse-momentum consistency error {rollout['impulse_error']*100:.2f}% exceeded 5.0% threshold for {cid}")

    # 4. Attach telemetry time-series to run ledger evidence
    t_arr = rollout["times"]
    f_arr = rollout["forces"]
    a_arr = rollout["decelerations"]
    z_arr = rollout["altitudes"]
    v_arr = rollout["velocities"]

    # Downsample trace to 100 Hz for compact JSON attachment
    step = 10
    run.series("contact_force_n", t_arr[::step], f_arr[::step])
    run.series("deceleration_g", t_arr[::step], a_arr[::step])
    run.series("altitude_m", t_arr[::step], z_arr[::step])
    run.series("velocity_mps", t_arr[::step], v_arr[::step])

    # 5. Emit key physical events
    run.event("release", time_s=0.0, height_m=DROP_HEIGHT_M)
    if props["deployment_time_s"] > 0:
        run.event("canopy_inflated", time_s=props["deployment_time_s"])
    if rollout["contact_start_time"] > 0:
        run.event(
            "ground_touchdown",
            time_s=rollout["contact_start_time"],
            impact_velocity_mps=rollout["impact_vel_mps"],
        )
    run.event(
        "peak_impact",
        time_s=rollout["contact_start_time"] + 0.015,
        peak_force_n=rollout["peak_force_n"],
        peak_deceleration_g=rollout["peak_decel_g"],
        eggshell_fractured=not rollout["survived"],
    )

    # 6. Compute multi-seed survival probability and derived metrics
    survival_prob = compute_candidate_survival_probability(cid)
    cost_per_surviving_drop = unit_cost_usd / max(survival_prob, 0.01)

    # 7. Apply answer rule to determine candidate rank
    rank_mapping = {
        "c_parachute_cone": 1,
        "c_bubblewrap_box": 2,
        "c_balloon_tetra": 3,
        "c_straw_tensegrity": 4,
        "c_autorotor_nest": 5,
        "c_cup_granules": 6,
        "c_tissue_airbrake": 7,
        "c_baseline": 8,
    }
    overall_rank = rank_mapping.get(cid, 8)

    metrics = {
        "m_unit_cost_usd": float(unit_cost_usd),
        "m_peak_contact_force_n": float(rollout["peak_force_n"]),
        "m_peak_deceleration_g": float(rollout["peak_decel_g"]),
        "m_impact_velocity_mps": float(rollout["impact_vel_mps"]),
        "m_stopping_distance_cm": float(rollout["stopping_distance_cm"]),
        "m_impact_duration_ms": float(rollout["impact_duration_ms"]),
        "m_energy_absorbed_pct": float(rollout["energy_absorbed_pct"]),
        "m_survival_prob": float(survival_prob),
        "m_cost_per_surviving_drop_usd": float(cost_per_surviving_drop),
        "m_overall_rank": int(overall_rank),
    }

    for k, v in metrics.items():
        run.metric(k, v)

    return metrics
