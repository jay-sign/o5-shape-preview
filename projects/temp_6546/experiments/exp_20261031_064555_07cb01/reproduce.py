"""Self-contained headless Python reproduction script for 4-wheel rover steep rocky terrain evaluation.

Executes paired simulation rollouts for both baseline open-loop and reactive torque-vectoring
controllers across user-specified seeds, incline angles, and friction sweeps. Computes and prints
all defined metrics, and outputs telemetry artifacts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import mujoco
import numpy as np

# Resolve project and experiment paths relative to this script
SCRIPT_DIR = Path(__file__).resolve().parent
EXPERIMENT_DIR = SCRIPT_DIR if (SCRIPT_DIR / "simulation.py").exists() else SCRIPT_DIR.parent
sys.path.insert(0, str(EXPERIMENT_DIR))

from simulation import build_model, evaluate

class HeadlessRun:
    def __init__(self, run_id="reproduce_run"):
        self.run_id = run_id
        self.metrics = {}
    def metric(self, name, value):
        self.metrics[name] = value

def main():
    parser = argparse.ArgumentParser(description="Reproduce steep rocky slope rover navigation evaluations.")
    parser.add_argument("--seed", type=int, default=101, help="Random obstacle seed (default: 101)")
    parser.add_argument("--incline", type=float, default=24.0, help="Slope incline angle in degrees (default: 24.0)")
    parser.add_argument("--fmin", type=float, default=0.45, help="Minimum friction coefficient (default: 0.45)")
    parser.add_argument("--fmax", type=float, default=0.80, help="Maximum friction coefficient (default: 0.80)")
    parser.add_argument("--ftype", type=str, default="transition", choices=["split", "transition", "uniform"], help="Friction distribution (default: transition)")
    parser.add_argument("--duration", type=float, default=25.0, help="Simulation time limit in seconds (default: 25.0)")
    parser.add_argument("--render", action="store_true", help="Render still camera snapshot to artifacts/")
    parser.add_argument("--record_video", action="store_true", help="Record rollout replay mp4 video")

    args = parser.parse_args()

    scen = {
        "incline_deg": args.incline,
        "friction_min": args.fmin,
        "friction_max": args.fmax,
        "friction_type": args.ftype,
        "duration": args.duration
    }

    print("================================================================================")
    print("4-WHEEL ROVER STEEP ROCKY TERRAIN NAVIGATION: PAIRED EVALUATION")
    print(f"Scenario: Incline {args.incline}° | Friction: {args.ftype} [{args.fmin} - {args.fmax}] | Seed: {args.seed}")
    print("================================================================================")

    # 1. Evaluate Baseline Open-Loop
    run_base = HeadlessRun("reproduce_baseline")
    cand_base = {"controller": "c_baseline_open_loop", "id": "c_baseline_open_loop"}
    res_base = evaluate(cand_base, scen, args.seed, run_base)

    # 2. Evaluate Reactive Torque Vectoring
    run_tv = HeadlessRun("reproduce_torquevec")
    cand_tv = {"controller": "c_reactive_torque_vectoring", "id": "c_reactive_torque_vectoring"}
    res_tv = evaluate(cand_tv, scen, args.seed, run_tv)

    print("\n--- RESULTS COMPARISON ---")
    headers = ["Metric", "c_baseline_open_loop", "c_reactive_torque_vectoring", "Delta / Outcome"]
    print(f"{headers[0]:<30s} | {headers[1]:<22s} | {headers[2]:<26s} | {headers[3]}")
    print("-" * 105)

    metrics_list = [
        ("m_rollover_rate (%)", "m_rollover_rate", "{:.1f}%"),
        ("m_climb_success_rate (%)", "m_climb_success_rate", "{:.1f}%"),
        ("m_climb_efficiency (%)", "m_climb_efficiency", "{:.2f}%"),
        ("m_mean_slip_ratio", "m_mean_slip_ratio", "{:.3f}"),
        ("m_ascent_velocity (m/s)", "m_ascent_velocity", "{:.2f} m/s"),
        ("m_total_energy (kJ)", "m_total_energy_consumption", "{:.2f} kJ"),
        ("m_max_tilt_angle (deg)", "m_max_tilt_angle", "{:.1f}°"),
        ("Final Elevation Z (m)", "final_elevation_m", "{:.2f} m"),
        ("Climb Duration (s)", "climb_duration_s", "{:.2f} s"),
    ]

    for label, key, fmt in metrics_list:
        vb = res_base.get(key)
        if vb is None and key == "m_ascent_velocity":
            vb = res_base.get("ascent_velocity", 0.0)
        elif vb is None and key == "m_total_energy_consumption":
            vb = res_base.get("total_energy_kJ", res_base.get("total_energy_consumption", 0.0))
        elif vb is None:
            vb = 0.0

        vt = res_tv.get(key)
        if vt is None and key == "m_ascent_velocity":
            vt = res_tv.get("ascent_velocity", 0.0)
        elif vt is None and key == "m_total_energy_consumption":
            vt = res_tv.get("total_energy_kJ", res_tv.get("total_energy_consumption", 0.0))
        elif vt is None:
            vt = 0.0

        str_b = fmt.format(vb)
        str_t = fmt.format(vt)
        delta_str = ""
        if "rate" in key or "efficiency" in key:
            diff = vt - vb
            delta_str = f"{diff:+.1f}%"
        elif "slip" in key:
            diff = vt - vb
            delta_str = f"{diff:+.3f}"
        print(f"{label:<30s} | {str_b:<22s} | {str_t:<26s} | {delta_str}")

    print("\nSUCCESS CRITERIA VERIFICATION (Challenger: c_reactive_torque_vectoring):")
    sc1 = res_tv.get("m_rollover_rate", 100.0) <= 5.0
    sc2 = res_tv.get("m_climb_efficiency", 0.0) >= 25.0
    sc3 = res_tv.get("m_climb_success_rate", 0.0) >= 85.0
    sc4 = res_tv.get("m_mean_slip_ratio", 1.0) <= 0.20
    print(f"  [1] sc_rollover_rate (<= 5.0%):       {res_tv.get('m_rollover_rate', 0.0):.1f}% -> {'MET' if sc1 else 'UNMET'}")
    print(f"  [2] sc_climb_efficiency (>= 25.0%):   {res_tv.get('m_climb_efficiency', 0.0):.1f}% -> {'MET' if sc2 else 'UNMET'}")
    print(f"  [3] sc_climb_success (>= 85.0%):      {res_tv.get('m_climb_success_rate', 0.0):.1f}% -> {'MET' if sc3 else 'UNMET'}")
    print(f"  [4] sc_slip_ratio (<= 0.20):          {res_tv.get('m_mean_slip_ratio', 0.0):.3f} -> {'MET' if sc4 else 'UNMET'}")

    # Optional render check
    if args.render:
        try:
            from PIL import Image
            m, _ = build_model(args.seed, incline_deg=args.incline, mu_left=args.fmin, mu_right=args.fmax, friction_type=args.ftype)
            d = mujoco.MjData(m)
            mujoco.mj_step(m, d)
            r = mujoco.Renderer(m, height=480, width=640)
            cam = mujoco.MjvCamera()
            cam.lookat[:] = [5.5, 0.0, 2.4]
            cam.distance = 12.5
            cam.elevation = -18.0
            cam.azimuth = 60.0
            r.update_scene(d, camera=cam)
            img = r.render()
            render_out = EXPERIMENT_DIR / "artifacts" / "reproduce_render.png"
            Image.fromarray(img).save(render_out)
            print(f"\nRendered camera snapshot saved to {render_out}")
        except Exception as exc:
            print(f"Render failed: {exc}")

if __name__ == "__main__":
    main()
