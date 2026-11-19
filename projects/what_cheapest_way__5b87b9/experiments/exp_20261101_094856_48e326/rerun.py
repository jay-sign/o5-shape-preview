#!/usr/bin/env python3
"""Standalone Reproduction Script for Egg Drop Impact Dynamics & Candidate Ranking.

Accepts CLI flags:
  --candidate <id>       Candidate ID (c_baseline, c_parachute, etc.) or 'all' [default: all]
  --seed <int>           Run single evaluation with specific seed
  --runs <int>           Number of validation seeds to run [default: 25]
  --generate-figures     Regenerate Pareto & force-time history PNG charts
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

# Ensure relative paths
from simulation import simulate_rollout, sample_scenario_parameters, compose_mjcf_model, CANDIDATES_DB

SEARCH_SEEDS = [101, 102, 103, 104, 105]
VALIDATION_SEEDS = list(range(201, 226))


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproduce Egg Drop Simulation Rollouts")
    parser.add_argument("--candidate", type=str, default="all", help="Candidate ID or 'all'")
    parser.add_argument("--seed", type=int, default=None, help="Specific seed to evaluate")
    parser.add_argument("--runs", type=int, default=None, help="Number of validation runs (max 25)")
    parser.add_argument("--generate-figures", action="store_true", help="Regenerate all deliverable figures")
    args = parser.parse_args()

    candidates_to_run = list(CANDIDATES_DB.keys()) if args.candidate == "all" else [args.candidate]
    for cid in candidates_to_run:
        if cid not in CANDIDATES_DB:
            print(f"Error: Unknown candidate '{cid}'. Valid options: {list(CANDIDATES_DB.keys())}")
            sys.exit(1)

    print("================================================================================")
    print("  EGG DROP EXPERIMENT REPRODUCTION: IMPACT DYNAMICS & CANDIDATE RANKING")
    print(f"  Target: 7.50m Drop onto Concrete Pavement | Payload: 57g Large Grade A Egg")
    print("================================================================================\n")

    if args.seed is not None:
        # Single rollout evaluation
        for cid in candidates_to_run:
            res = simulate_rollout(cid, seed=args.seed, record_telemetry=True)
            status_str = "SURVIVED (Intact)" if res["survived"] else "BROKEN (Fractured)"
            print(f"Rollout: {cid:22} | Seed: {args.seed}")
            print(f"  Status:             {status_str}")
            print(f"  BOM Unit Cost:      ${res['m_bom_cost']:.2f}")
            print(f"  Impact Velocity:    {res['m_impact_velocity']:.3f} m/s")
            print(f"  Peak Contact Force: {res['m_peak_contact_force']:.2f} N (Allowable: < 28.0 N)")
            print(f"  Peak Deceleration:  {res['m_peak_deceleration']:.2f} g (Safe limit: < 50.0 g)")
            print(f"  Stopping Distance:  {res['m_stopping_distance']:.2f} cm")
            print(f"  Max Rupture Ratio:  R = {res['max_rupture_ratio']:.3f}\n")
        return

    # Full multi-seed evaluation
    n_val = args.runs if args.runs is not None else len(VALIDATION_SEEDS)
    val_seeds = VALIDATION_SEEDS[:n_val]

    summary_rows = []
    telemetry_records = []

    print(f"Executing {len(candidates_to_run)} candidates across {len(SEARCH_SEEDS)} search + {len(val_seeds)} validation seeds...\n")

    for cid in candidates_to_run:
        # Search seeds
        for s in SEARCH_SEEDS:
            r = simulate_rollout(cid, seed=s)
            telemetry_records.append({"stage": "search", **r})

        # Validation seeds
        val_results = []
        for s in val_seeds:
            r = simulate_rollout(cid, seed=s)
            val_results.append(r)
            telemetry_records.append({"stage": "validation", **r})

        # Aggregation
        survs = [r["m_survival_rate"] for r in val_results]
        forces = [r["m_peak_contact_force"] for r in val_results]
        decels = [r["m_peak_deceleration"] for r in val_results]
        vels = [r["m_impact_velocity"] for r in val_results]
        dists = [r["m_stopping_distance"] for r in val_results]

        surv_rate = float(np.mean(survs))
        p95_force = float(np.percentile(forces, 95))
        p95_decel = float(np.percentile(decels, 95))
        mean_vel = float(np.mean(vels))
        mean_dist = float(np.mean(dists))
        cost = CANDIDATES_DB[cid]["bom_cost"]

        passes_gate = (surv_rate >= 0.95 and p95_force < 28.0)
        summary_rows.append({
            "candidate_id": cid,
            "cost": cost,
            "surv_rate": surv_rate,
            "p95_force": p95_force,
            "p95_decel": p95_decel,
            "mean_vel": mean_vel,
            "mean_dist": mean_dist,
            "passes_gate": passes_gate,
        })

    # Ranking logic
    surviving = [r for r in summary_rows if r["passes_gate"]]
    failing = [r for r in summary_rows if not r["passes_gate"]]
    surviving.sort(key=lambda x: (x["cost"], x["p95_decel"]))
    failing.sort(key=lambda x: (-x["surv_rate"], x["p95_force"]))

    ranked = surviving + failing

    # Terminal summary table
    print(f"{'Rank':4} | {'Candidate ID':22} | {'BOM Cost':9} | {'Gate':6} | {'Surv Rate':10} | {'Pk Force (p95)':15} | {'Pk Decel (p95)':15} | {'V_impact':10} | {'Stop Dist':10}")
    print("-" * 115)
    for i, r in enumerate(ranked, start=1):
        gate_str = "PASS" if r["passes_gate"] else "FAIL"
        print(f"#{i:2d} | {r['candidate_id']:22} | ${r['cost']:7.2f} | {gate_str:6} | {r['surv_rate']*100:8.1f}% | {r['p95_force']:12.2f} N | {r['p95_decel']:12.2f} g | {r['mean_vel']:7.2f} m/s | {r['mean_dist']:7.2f} cm")
    print("-" * 115)

    winner = next((r for r in surviving if r["cost"] <= 0.50), None)
    if winner:
        print(f"\n★ VERIFIED LOWEST-COST WINNER: {winner['candidate_id']} at ${winner['cost']:.2f}")
        print(f"  Survival: {winner['surv_rate']*100:.1f}% | Peak Force: {winner['p95_force']:.2f} N | Deceleration: {winner['p95_decel']:.2f} g\n")
    else:
        print("\nNo candidate met the <= $0.50 budget constraint and survival gate.\n")

    # Export telemetry CSV
    csv_path = SCRIPT_DIR / "artifacts" / "candidate_telemetry.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "candidate_id", "seed", "drop_height_m", "release_tilt_deg", "crosswind_mps",
        "impact_velocity_mps", "peak_force_N", "peak_accel_g", "stopping_distance_cm",
        "survived_bool", "bom_cost_usd"
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in telemetry_records:
            writer.writerow({
                "candidate_id": rec["candidate_id"],
                "seed": rec["seed"],
                "drop_height_m": round(rec["drop_height_m"], 4),
                "release_tilt_deg": round(rec["initial_tilt_deg"], 2),
                "crosswind_mps": round(rec["crosswind_mps"], 3),
                "impact_velocity_mps": round(rec["m_impact_velocity"], 3),
                "peak_force_N": round(rec["m_peak_contact_force"], 3),
                "peak_accel_g": round(rec["m_peak_deceleration"], 2),
                "stopping_distance_cm": round(rec["m_stopping_distance"], 2),
                "survived_bool": rec["survived"],
                "bom_cost_usd": round(rec["m_bom_cost"], 2),
            })
    print(f"Updated telemetry CSV exported to {csv_path}")

    # Regenerate figures if requested
    if args.generate_figures:
        print("\nRegenerating deliverable charts...")
    # Regenerate figures if requested
    if args.generate_figures:
        print("\nRegenerating deliverable charts...")
        from generate_charts import main as gen_charts
        gen_charts()
        print("Charts regenerated successfully.")
if __name__ == "__main__":
    main()
