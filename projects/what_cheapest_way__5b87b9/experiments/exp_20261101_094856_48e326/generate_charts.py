"""Generate Pareto Frontier and Force-Time History Charts for Egg Drop Experiment.

Outputs:
1. artifacts/cost_vs_survival_pareto.png: 2D Pareto frontier (BOM Cost log-scale vs Survival Rate)
2. artifacts/impact_dynamics_force_history.png: Dynamic force-time response curve vs 28.0 N threshold
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker

SCRIPT_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SCRIPT_DIR / "artifacts"
ANSWER_JSON_PATH = SCRIPT_DIR / "answer.json"


def generate_pareto_chart(answer_data: dict, output_path: Path) -> None:
    """Generate 2D Pareto scatter plot with log-scale cost, CIs, and frontier."""
    fig, ax = plt.subplots(figsize=(10, 6.5), dpi=300)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FAFAFA")

    # Candidates styling
    # Palette: Green winner, blue/teal runners-up, purple over-budget, red failures
    styles = {
        "c_parachute": {"color": "#059669", "marker": "o", "size": 160, "label": "c_parachute (Winner: $0.08)", "offset": (10, 8)},
        "c_cereal_box_crush": {"color": "#0D9488", "marker": "s", "size": 130, "label": "c_cereal_box_crush ($0.09)", "offset": (12, -14)},
        "c_straw_truss": {"color": "#2563EB", "marker": "^", "size": 130, "label": "c_straw_truss ($0.12)", "offset": (-130, 8)},
        "c_hybrid_chute_cone": {"color": "#0284C7", "marker": "D", "size": 130, "label": "c_hybrid_chute_cone ($0.12)", "offset": (12, 6)},
        "c_rigid_gel_shuttle": {"color": "#7C3AED", "marker": "P", "size": 140, "label": "c_rigid_gel_shuttle ($3.00)", "offset": (-150, -18)},
        "c_bubble_pod": {"color": "#EA580C", "marker": "X", "size": 130, "label": "c_bubble_pod ($0.50)", "offset": (10, 8)},
        "c_sponge_capsule": {"color": "#DC2626", "marker": "v", "size": 130, "label": "c_sponge_capsule ($0.62)", "offset": (10, -14)},
        "c_baseline": {"color": "#991B1B", "marker": "X", "size": 140, "label": "c_baseline ($0.00)", "offset": (10, 8)},
    }

    ranking = answer_data.get("ranking", [])
    pareto_pts = []

    for item in ranking:
        cid = item["candidate_id"]
        cost = max(item["m_bom_cost"], 0.005)  # floor for log scale plotting
        surv = item["m_survival_rate"] * 100.0
        ci = item.get("survival_ci_95", [surv / 100.0, surv / 100.0])
        yerr_low = surv - ci[0] * 100.0
        yerr_high = ci[1] * 100.0 - surv

        st = styles.get(cid, {"color": "#64748B", "marker": "o", "size": 100, "label": cid, "offset": (10, 5)})

        ax.errorbar(
            cost, surv,
            yerr=[[yerr_low], [yerr_high]],
            fmt="none",
            ecolor=st["color"],
            elinewidth=1.5,
            capsize=4,
            capthick=1.5,
            alpha=0.7,
            zorder=3,
        )

        ax.scatter(
            cost, surv,
            c=st["color"],
            marker=st["marker"],
            s=st["size"],
            edgecolor="#1E293B" if cid == "c_parachute" else "none",
            linewidth=1.8 if cid == "c_parachute" else 0,
            zorder=4,
        )

        # Direct annotation
        ox, oy = st["offset"]
        ax.annotate(
            st["label"],
            (cost, surv),
            xytext=(ox, oy),
            textcoords="offset points",
            fontsize=9.5,
            fontweight="bold" if cid == "c_parachute" else "normal",
            color=st["color"] if cid != "c_parachute" else "#047857",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="#FFFFFF", edgecolor=st["color"], alpha=0.85, linewidth=0.8) if cid == "c_parachute" else None,
            zorder=5,
        )

        if item.get("passes_survival_gate", False):
            pareto_pts.append((cost, surv))

    # Connect Pareto frontier
    pareto_pts.sort(key=lambda p: p[0])
    if pareto_pts:
        px = [p[0] for p in pareto_pts]
        py = [p[1] for p in pareto_pts]
        ax.plot(px, py, linestyle="--", color="#059669", linewidth=2.0, alpha=0.6, label="Pareto Frontier (Surviving Designs)", zorder=2)

    # Reference lines
    ax.axhline(95.0, color="#D97706", linestyle=":", linewidth=1.8, alpha=0.85, label="95% Survival Gate Threshold")
    ax.axvline(0.50, color="#64748B", linestyle="-.", linewidth=1.8, alpha=0.85, label="$0.50 Budget Constraint Limit")

    # Shaded budget region
    ax.axvspan(0.003, 0.50, color="#F0FDF4", alpha=0.35, zorder=1)

    # Annotate budget region
    ax.text(0.02, 12, "Feasible Budget Region (<= $0.50)", fontsize=10, color="#15803D", fontweight="semibold", alpha=0.9)
    ax.text(0.80, 12, "Over-Budget Region (> $0.50)", fontsize=10, color="#94A3B8", fontweight="semibold", alpha=0.9)

    ax.set_xscale("log")
    ax.set_xlim(0.003, 5.0)
    ax.set_ylim(-5, 110)

    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda y, _: f"${y:.2f}" if y >= 0.01 else "$0.00"))
    ax.set_xlabel("Bill of Materials (BOM) Unit Cost (USD, Log Scale)", fontsize=11, fontweight="semibold", labelpad=8)
    ax.set_ylabel("Empirical Survival Rate (% on N = 25 Validation Seeds)", fontsize=11, fontweight="semibold", labelpad=8)

    ax.set_title("Pareto Frontier: Bill of Materials Unit Cost vs. Impact Survival Rate", fontsize=13, fontweight="bold", pad=12)
    ax.grid(True, which="major", color="#E2E8F0", linestyle="-", linewidth=0.8)
    ax.grid(True, which="minor", color="#F1F5F9", linestyle=":", linewidth=0.5)

    # Winner badge
    ax.annotate(
        "★ PARETO WINNER: c_parachute\nUnit BOM Cost: $0.08 | 100% Survival",
        xy=(0.08, 100),
        xytext=(0.04, 82),
        arrowprops=dict(arrowstyle="->", color="#059669", lw=1.5),
        fontsize=9.5,
        fontweight="bold",
        color="#065F46",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#ECFDF5", edgecolor="#059669", lw=1.2),
        zorder=6,
    )

    ax.legend(loc="lower right", frameon=True, framealpha=0.9, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9)
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Generated Pareto chart: {output_path}")


def generate_force_history_chart(output_path: Path) -> None:
    """Generate dynamic force-time history curve plot with 28.0 N fracture threshold."""
    from simulation import simulate_rollout

    fig, ax = plt.subplots(figsize=(10, 6), dpi=300)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FAFAFA")

    # Select representative seed
    seed = 205
    cands_to_plot = [
        ("c_baseline", "c_baseline (Bare Egg Control)", "#DC2626", 2.0, "-"),
        ("c_sponge_capsule", "c_sponge_capsule (Dual Sponge Clamshell)", "#EA580C", 1.8, "-."),
        ("c_straw_truss", "c_straw_truss (Buckling Straw Cage)", "#2563EB", 2.0, "--"),
        ("c_cereal_box_crush", "c_cereal_box_crush (Cardboard + Shredded Paper)", "#0D9488", 2.0, ":"),
        ("c_parachute", "c_parachute (Winner: 55cm Parachute)", "#059669", 2.5, "-"),
    ]

    for cid, label, col, lw, ls in cands_to_plot:
        res = simulate_rollout(cid, seed=seed, record_telemetry=True)
        ts = res.get("time_series", [])
        if not ts:
            continue

        # Find touchdown instant
        impact_idx = None
        for i, pt in enumerate(ts):
            if pt.get("force_n", 0) > 1.0:
                impact_idx = i
                break
        if impact_idx is None:
            impact_idx = len(ts) // 2

        t_impact = ts[impact_idx]["t"]
        t_rel = [(pt["t"] - t_impact) * 1000.0 for pt in ts]  # ms relative to impact
        f_vals = [pt["force_n"] for pt in ts]

        # Filter window: -15 ms to +65 ms
        pts_in_win = [(tr, f) for tr, f in zip(t_rel, f_vals) if -15.0 <= tr <= 65.0]
        if pts_in_win:
            win_tr, win_f = zip(*pts_in_win)
            ax.plot(win_tr, win_f, color=col, linewidth=lw, linestyle=ls, label=label, alpha=0.9, zorder=4)

    # 28.0 N Shell Fracture Threshold
    ax.axhline(28.0, color="#D97706", linestyle="--", linewidth=2.0, zorder=5)
    ax.text(
        42.0, 29.5,
        "Transverse Rupture Threshold (28.0 N)",
        fontsize=10,
        fontweight="bold",
        color="#B45309",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="#FEF3C7", edgecolor="#D97706", lw=1.0),
        zorder=6,
    )

    # Shaded Danger Zone
    ax.axhspan(28.0, 140.0, color="#FEE2E2", alpha=0.35, zorder=1)
    ax.text(
        -12.0, 125.0,
        "FATAL FRACTURE ZONE (Contact Force >= 28.0 N)",
        fontsize=9.5,
        fontweight="bold",
        color="#991B1B",
        alpha=0.85,
    )
    ax.text(
        -12.0, 12.0,
        "SAFE DECELERATION ZONE (< 28.0 N)",
        fontsize=9.5,
        fontweight="bold",
        color="#15803D",
        alpha=0.85,
    )

    ax.set_xlim(-15.0, 65.0)
    ax.set_ylim(0.0, 140.0)
    ax.set_xlabel("Time Relative to Pavement Touchdown (ms)", fontsize=11, fontweight="semibold", labelpad=8)
    ax.set_ylabel("Instantaneous Contact Force on Eggshell (N)", fontsize=11, fontweight="semibold", labelpad=8)
    ax.set_title("Ground Impact Dynamic Force-Time Histories vs. Eggshell Fracture Threshold", fontsize=13, fontweight="bold", pad=12)

    ax.grid(True, which="major", color="#E2E8F0", linestyle="-", linewidth=0.8)
    ax.legend(loc="upper right", frameon=True, framealpha=0.9, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9)

    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()
    print(f"Generated Force History chart: {output_path}")


def main() -> None:
    """Generate both deliverable charts."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    if ANSWER_JSON_PATH.exists():
        with open(ANSWER_JSON_PATH, "r", encoding="utf-8") as f:
            answer_data = json.load(f)
    else:
        answer_data = {}

    pareto_out = ARTIFACTS_DIR / "cost_vs_survival_pareto.png"
    force_out = ARTIFACTS_DIR / "impact_dynamics_force_history.png"

    generate_pareto_chart(answer_data, pareto_out)
    generate_force_history_chart(force_out)
    print("All deliverable figures successfully generated.")


if __name__ == "__main__":
    main()
