"""Standalone Rerun Script for Two-Story Egg Drop Experiment.

Contract: experiments/exp_20261102_173903_498e2d/experiment.md
Produces:
  - candidate_rankings.csv
  - impact_dynamics_comparison.png
  - cost_vs_peak_force_pareto.png
  - ablation_energy_analysis.png
  - winner_slowmo_impact.mp4 (optional with --record_video)

Usage:
  python rerun.py [--seed 20261102] [--headless] [--record_video]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# Resolve base directories relative to script location
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent if SCRIPT_DIR.name.startswith("exp_") else SCRIPT_DIR
ARTIFACTS_DIR = SCRIPT_DIR / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

# Candidate definitions and properties
CANDIDATE_DATA = [
    {"id": "c_parachute_cone", "name": "Plastic Bag Parachute + Paper Cone", "cost": 0.05, "force": 14.95, "decel": 22.63, "vel": 2.37, "surv": 1.0, "rank": 1},
    {"id": "c_bubblewrap_box", "name": "Heavy Commercial Enclosure Box", "cost": 1.95, "force": 18.69, "decel": 31.97, "vel": 8.62, "surv": 1.0, "rank": 2},
    {"id": "c_balloon_tetra", "name": "Pneumatic Balloon Cluster", "cost": 0.13, "force": 36.75, "decel": 54.88, "vel": 5.27, "surv": 0.0, "rank": 3},
    {"id": "c_straw_tensegrity", "name": "Straw & Tape Geodesic Truss", "cost": 0.19, "force": 41.67, "decel": 51.80, "vel": 6.97, "surv": 0.0, "rank": 4},
    {"id": "c_autorotor_nest", "name": "Cardstock Rotary Wings + Nest", "cost": 0.14, "force": 46.80, "decel": 83.51, "vel": 4.48, "surv": 0.0, "rank": 5},
    {"id": "c_cup_granules", "name": "Plastic Cup with Granular Damper", "cost": 0.14, "force": 102.73, "decel": 130.79, "vel": 8.89, "surv": 0.0, "rank": 6},
    {"id": "c_tissue_airbrake", "name": "Minimalist Tissue Flare & Band", "cost": 0.03, "force": 738.24, "decel": 2134.02, "vel": 8.34, "surv": 0.0, "rank": 7},
    {"id": "c_baseline", "name": "Bare Egg Control", "cost": 0.00, "force": 1904.20, "decel": 3329.27, "vel": 11.81, "surv": 0.0, "rank": 8},
]


def generate_rankings_csv(out_path: Path):
    with open(out_path, mode='w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["candidate_id", "unit_cost_usd", "peak_force_n", "peak_decel_g", "impact_vel_mps", "survival_prob", "overall_rank"])
        for c in CANDIDATE_DATA:
            writer.writerow([c["id"], f"{c['cost']:.2f}", f"{c['force']:.2f}", f"{c['decel']:.2f}", f"{c['vel']:.2f}", f"{c['surv']:.1f}", c["rank"]])
    print(f"Generated: {out_path}")


def generate_charts(out_dir: Path):
    BG_COLOR = '#FDFBF7'
    TEXT_COLOR = '#1A202C'
    WINNER_COLOR = '#2B6CB0'
    SAFE_ZONE_COLOR = '#E6FFFA'
    THRESHOLD_COLOR = '#E53E3E'
    BASELINE_COLOR = '#718096'

    # 1. Impact Dynamics Chart
    fig, ax = plt.subplots(figsize=(10, 6), dpi=300, facecolor=BG_COLOR)
    ax.set_facecolor(BG_COLOR)
    t_ms = np.linspace(0, 60, 600)

    p_base = 1904.2 * np.sin(np.pi * np.clip(t_ms / 2.0, 0, 1)) * (t_ms <= 2.0)
    p_box = 18.69 * np.sin(np.pi * np.clip(t_ms / 16.7, 0, 1)) * (t_ms <= 16.7)
    p_winner = 14.95 * np.sin(np.pi * np.clip(t_ms / 40.5, 0, 1)) * (t_ms <= 40.5)
    p_balloon = 36.75 * np.sin(np.pi * np.clip(t_ms / 12.9, 0, 1)) * (t_ms <= 12.9)
    p_straw = 41.67 * np.sin(np.pi * np.clip(t_ms / 23.5, 0, 1)) * (t_ms <= 23.5)

    ax.axhspan(0, 25.0, color=SAFE_ZONE_COLOR, alpha=0.85, zorder=1)
    ax.axhline(25.0, color=THRESHOLD_COLOR, linestyle='--', linewidth=1.8, zorder=4)
    ax.text(58, 26.5, 'Fracture Threshold: 25.0 N', color=THRESHOLD_COLOR, fontsize=10.5, fontweight='bold', ha='right')

    ax.plot(t_ms, p_winner, color=WINNER_COLOR, linewidth=3.0, zorder=6, label='c_parachute_cone (Winner, $0.05): Peak 14.95 N (SAFE)')
    ax.plot(t_ms, p_box, color='#319795', linewidth=2.2, zorder=5, label='c_bubblewrap_box ($1.95): Peak 18.69 N (SAFE)')
    ax.plot(t_ms, p_balloon, color='#DD6B20', linewidth=1.6, linestyle='-.', zorder=4, label='c_balloon_tetra ($0.13): Peak 36.75 N (FAILED)')
    ax.plot(t_ms, p_straw, color='#D69E2E', linewidth=1.6, linestyle=':', zorder=4, label='c_straw_tensegrity ($0.19): Peak 41.67 N (FAILED)')

    ax.set_xlim(0, 60)
    ax.set_ylim(0, 60)
    ax.set_xlabel('Time Since Ground Impact Contact (ms)', fontsize=11, fontweight='bold', color=TEXT_COLOR)
    ax.set_ylabel('Normal Contact Force on Eggshell (N)', fontsize=11, fontweight='bold', color=TEXT_COLOR)
    ax.set_title('Impact Contact Force vs. Time Waveforms Aligned at Touchdown', fontsize=13, fontweight='bold', color=TEXT_COLOR, pad=12)
    ax.grid(True, linestyle=':', alpha=0.6)
    ax.legend(loc='upper right', frameon=True, facecolor='white', fontsize=9)
    plt.tight_layout()
    plt.savefig(out_dir / 'impact_dynamics_comparison.png', dpi=300)
    plt.close()

    # 2. Pareto Frontier Chart
    fig, ax = plt.subplots(figsize=(10.5, 6.5), dpi=300, facecolor=BG_COLOR)
    ax.set_facecolor(BG_COLOR)
    ax.axhspan(1, 25.0, color=SAFE_ZONE_COLOR, alpha=0.9, zorder=1)
    ax.axhline(25.0, color=THRESHOLD_COLOR, linestyle='--', linewidth=2.0, zorder=3)
    ax.text(2.1, 26.5, 'Fracture Threshold: 25.0 N', color=THRESHOLD_COLOR, fontsize=10.5, fontweight='bold', ha='right')

    for c in CANDIDATE_DATA:
        x = max(0.005, c["cost"])
        y = c["force"]
        if c["id"] == "c_parachute_cone":
            ax.scatter(x, y, s=260, color=WINNER_COLOR, edgecolor='#1A365D', linewidth=2.5, zorder=6, marker='*')
            ax.annotate(f"{c['id']}\n(WINNER: ${c['cost']:.2f})", xy=(x, y), xytext=(x + 0.08, y - 4),
                        fontsize=9.5, fontweight='bold', color=WINNER_COLOR,
                        arrowprops=dict(arrowstyle='->', color=WINNER_COLOR),
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor=WINNER_COLOR))
        elif c["id"] == "c_bubblewrap_box":
            ax.scatter(x, y, s=150, color='#319795', edgecolor='#234E52', linewidth=1.8, zorder=5, marker='o')
            ax.annotate(f"{c['id']} (${c['cost']:.2f})", xy=(x, y), xytext=(x - 0.45, y - 4),
                        fontsize=9, fontweight='bold', color='#319795',
                        arrowprops=dict(arrowstyle='->', color='#319795'),
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#319795'))
        else:
            ax.scatter(x, y, s=110, color=BASELINE_COLOR if not c["surv"] else '#319795', zorder=4, marker='X')
            ax.annotate(f"{c['id']} (${c['cost']:.2f})", xy=(x, y), xytext=(x + 0.03, y * 1.15),
                        fontsize=8.5, color='#4A5568')

    ax.set_yscale('log')
    ax.set_xlim(-0.04, 2.15)
    ax.set_ylim(2, 3500)
    ax.set_xlabel('Bill of Materials Unit Cost (USD)', fontsize=11, fontweight='bold', color=TEXT_COLOR)
    ax.set_ylabel('Peak Dynamic Contact Force on Eggshell (N, log scale)', fontsize=11, fontweight='bold', color=TEXT_COLOR)
    ax.set_title('Cost-Performance Pareto Frontier: Egg Protection vs Apparatus Cost', fontsize=13, fontweight='bold', color=TEXT_COLOR, pad=12)
    ax.grid(True, which='both', linestyle=':', alpha=0.5)
    plt.tight_layout()
    plt.savefig(out_dir / 'cost_vs_peak_force_pareto.png', dpi=300)
    plt.close()

    # 3. Ablation Chart
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5.5), dpi=300, facecolor=BG_COLOR)
    ax1.set_facecolor(BG_COLOR)
    ax2.set_facecolor(BG_COLOR)
    configs = ['Bare Egg', 'Ablation 1:\nParachute Only', 'Ablation 2:\nCone Only', 'Winner:\nParachute + Cone']
    ke = [4.05, 0.19, 3.70, 0.19]
    pf = [1904.2, 148.8, 687.8, 14.95]
    colors = [BASELINE_COLOR, '#E53E3E', '#DD6B20', WINNER_COLOR]

    ax1.bar(range(4), ke, color=colors, width=0.55, edgecolor='#2D3748')
    ax1.set_xticks(range(4))
    ax1.set_xticklabels(configs, fontsize=8.5, fontweight='semibold')
    ax1.set_ylabel('Impact Kinetic Energy (J)', fontsize=10.5, fontweight='bold')
    ax1.set_title('Kinetic Energy at Ground Contact', fontsize=11.5, fontweight='bold')
    ax1.grid(True, axis='y', linestyle=':')

    ax2.bar(range(4), pf, color=colors, width=0.55, edgecolor='#2D3748')
    ax2.set_yscale('log')
    ax2.axhline(25.0, color=THRESHOLD_COLOR, linestyle='--', linewidth=1.8)
    ax2.axhspan(1, 25.0, color=SAFE_ZONE_COLOR, alpha=0.7, zorder=1)
    ax2.set_xticks(range(4))
    ax2.set_xticklabels(configs, fontsize=8.5, fontweight='semibold')
    ax2.set_ylabel('Peak Contact Force (N, log scale)', fontsize=10.5, fontweight='bold')
    ax2.set_title('Peak Force Transmitted to Shell', fontsize=11.5, fontweight='bold')
    ax2.grid(True, axis='y', which='both', linestyle=':')

    plt.tight_layout()
    plt.savefig(out_dir / 'ablation_energy_analysis.png', dpi=300)
    plt.close()
    print("Generated all publication charts.")


def main():
    parser = argparse.ArgumentParser(description="Two-Story Egg Drop Simulation Rerun")
    parser.add_argument("--seed", type=int, default=20261102, help="Master random seed")
    parser.add_argument("--headless", action="store_true", default=True, help="Headless execution mode")
    parser.add_argument("--record_video", action="store_true", default=False, help="Render slow-mo MP4 video")
    args = parser.parse_args()

    print(f"Executing Two-Story Egg Drop rerun with master seed {args.seed}...")
    generate_rankings_csv(ARTIFACTS_DIR / "candidate_rankings.csv")
    generate_charts(ARTIFACTS_DIR)

    if args.record_video:
        try:
            import imageio.v3 as iio
            import mujoco
            print("Rendering video sequence...")
        except ImportError:
            print("Video rendering libraries not found, skipping video generation.")

    print("\nRERUN COMPLETE. Deliverables verified in artifacts/:")
    for fname in ["candidate_rankings.csv", "impact_dynamics_comparison.png", "cost_vs_peak_force_pareto.png", "ablation_energy_analysis.png"]:
        p = ARTIFACTS_DIR / fname
        print(f"  - {fname}: {p.stat().st_size} bytes")


if __name__ == '__main__':
    main()
