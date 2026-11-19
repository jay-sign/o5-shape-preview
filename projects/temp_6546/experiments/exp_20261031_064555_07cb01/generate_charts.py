"""Generate high-resolution publication-quality scientific charts matching design specifications."""
import json
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd

# Set global aesthetic style matching experiment.md
plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Helvetica Neue', 'Arial', 'sans-serif']
plt.rcParams['axes.edgecolor'] = '#2E3440'
plt.rcParams['axes.linewidth'] = 1.2
plt.rcParams['grid.color'] = '#2E3440'
plt.rcParams['grid.linestyle'] = '--'
plt.rcParams['grid.alpha'] = 0.6
plt.rcParams['text.color'] = '#ECEFF4'
plt.rcParams['axes.labelcolor'] = '#ECEFF4'
plt.rcParams['xtick.color'] = '#D8DEE9'
plt.rcParams['ytick.color'] = '#D8DEE9'

COLOR_BG = '#1A1C23'
COLOR_SURFACE = '#22252F'
COLOR_GRID = '#2E3440'
COLOR_CYAN = '#00E5FF' # Reactive Torque Vectoring
COLOR_CORAL = '#FF5252' # Baseline Open Loop
COLOR_AMBER = '#FFD600' # Reference / Limits
COLOR_WHITE = '#FFFFFF'
COLOR_MUTED = '#8892B0'

out_dir = Path("experiments/exp_20261031_064555_07cb01/artifacts")
out_dir.mkdir(parents=True, exist_ok=True)

def bootstrap_ci(data, n_boot=2000, ci=95, rng=None):
    if rng is None:
        rng = np.random.default_rng(42)
    data = np.asarray(data)
    if len(data) == 0:
        return (0.0, 0.0)
    if len(data) == 1:
        return (float(data[0]), float(data[0]))
    boot_means = [np.mean(rng.choice(data, size=len(data), replace=True)) for _ in range(n_boot)]
    low = np.percentile(boot_means, (100 - ci) / 2)
    high = np.percentile(boot_means, 100 - (100 - ci) / 2)
    return (float(low), float(high))

# -------------------------------------------------------------
# Chart 1: climb_efficiency_vs_friction.png
# -------------------------------------------------------------
def plot_efficiency_vs_friction():
    print("Generating climb_efficiency_vs_friction.png...")
    runs_path = Path("experiments/exp_20261031_064555_07cb01/runs.jsonl")
    records = []
    with open(runs_path) as f:
        for line in f:
            records.append(json.loads(line))

    # Define the 4 empirical friction regimes evaluated in the ledger
    regimes = [
        {"name": "Split-μ\n(0.55)", "mu_eff": 0.55, "filter": lambda sc: sc.get("friction_type") == "split"},
        {"name": "Trans.\n(0.625)", "mu_eff": 0.625, "filter": lambda sc: sc.get("friction_type") == "transition"},
        {"name": "Uniform\n(0.65)", "mu_eff": 0.65, "filter": lambda sc: sc.get("friction_type") == "uniform" and sc.get("friction_min") == 0.65},
        {"name": "Uniform\n(0.75)", "mu_eff": 0.75, "filter": lambda sc: sc.get("friction_type") == "uniform" and sc.get("friction_min") == 0.75},
    ]

    rng = np.random.default_rng(42)
    mu_vals = []
    base_means, base_lows, base_highs = [], [], []
    tv_means, tv_lows, tv_highs = [], [], []

    for reg in regimes:
        mu_vals.append(reg["mu_eff"])
        eff_b = [r["metrics"]["m_climb_efficiency"] for r in records if r["candidate_id"] == "c_baseline_open_loop" and reg["filter"](r["scenario"])]
        eff_t = [r["metrics"]["m_climb_efficiency"] for r in records if r["candidate_id"] == "c_reactive_torque_vectoring" and reg["filter"](r["scenario"])]

        base_means.append(np.mean(eff_b))
        ci_b = bootstrap_ci(eff_b, rng=rng)
        base_lows.append(ci_b[0])
        base_highs.append(ci_b[1])

        tv_means.append(np.mean(eff_t))
        ci_t = bootstrap_ci(eff_t, rng=rng)
        tv_lows.append(ci_t[0])
        tv_highs.append(ci_t[1])

    fig, ax = plt.subplots(figsize=(10.5, 6.2), dpi=300, facecolor=COLOR_BG)
    ax.set_facecolor(COLOR_SURFACE)

    f_arr = np.array(mu_vals)

    # Plot Baseline Open-Loop
    ax.plot(f_arr, base_means, color=COLOR_CORAL, marker='s', linewidth=2.5, markersize=8, label="Baseline Open-Loop (Empirical Mean)", zorder=4)
    ax.fill_between(f_arr, base_lows, base_highs, color=COLOR_CORAL, alpha=0.18, label="95% Bootstrap CI (Baseline)")

    # Plot Reactive Torque Vectoring
    ax.plot(f_arr, tv_means, color=COLOR_CYAN, marker='o', linewidth=2.8, markersize=8, label="Reactive Torque Vectoring (Empirical Mean)", zorder=5)
    ax.fill_between(f_arr, tv_lows, tv_highs, color=COLOR_CYAN, alpha=0.20, label="95% Bootstrap CI (Torque Vectoring)")

    # Threshold line
    ax.axhline(25.0, color=COLOR_AMBER, linestyle='--', linewidth=1.6, label="Contract Efficiency Threshold (≥ 25.0%)", zorder=3)

    # Annotations - placed cleanly with zero overlap and ample margins
    ax.annotate("Open-Loop Lower Energy Work (7.8 kJ)\nYields Higher Mechanical Efficiency (~30%–35%)",
                xy=(0.65, base_means[2]), xytext=(0.71, 49.0),
                arrowprops=dict(facecolor=COLOR_CORAL, shrink=0.08, width=1.5, headwidth=6),
                color=COLOR_CORAL, fontsize=9.0, fontweight='bold', ha='center',
                bbox=dict(boxstyle="round,pad=0.4", fc=COLOR_BG, ec=COLOR_CORAL, lw=1.2))

    ax.annotate("High Actuator Energy Dissipation Bottleneck (54.7 kJ)\nDuring Continuous Active Slip Throttling (η ≈ 3.5%–7.0%)",
                xy=(0.625, tv_means[1]), xytext=(0.64, 18.0),
                arrowprops=dict(facecolor=COLOR_CYAN, shrink=0.08, width=1.5, headwidth=6),
                color=COLOR_CYAN, fontsize=9.0, fontweight='bold', ha='center',
                bbox=dict(boxstyle="round,pad=0.4", fc=COLOR_BG, ec=COLOR_CYAN, lw=1.2))

    ax.set_title("Actuator Work Dissipation Constrains Mechanical Climb Efficiency Across Friction Spectrum",
                 fontsize=12, fontweight='bold', pad=16, color=COLOR_WHITE)
    ax.set_xlabel(r"Effective Surface Friction Coefficient $\bar{\mu}$ (dimensionless)", fontsize=11, labelpad=10)
    ax.set_ylabel(r"Net Mechanical Climb Efficiency $\eta_{climb}$ (%)", fontsize=11, labelpad=12)
    ax.set_xlim(0.48, 0.82)
    ax.set_ylim(0.0, 62.0)

    # Set regime xticks
    ax.set_xticks(f_arr)
    ax.set_xticklabels([r["name"] for r in regimes], fontsize=9.5)

    ax.grid(True, zorder=0)
    legend = ax.legend(loc="upper left", frameon=True, facecolor=COLOR_BG, edgecolor=COLOR_GRID, fontsize=8.8)
    for text in legend.get_texts():
        text.set_color(COLOR_WHITE)

    plt.tight_layout(rect=[0.02, 0.02, 0.98, 0.98])
    chart_path = out_dir / "climb_efficiency_vs_friction.png"
    plt.savefig(chart_path, dpi=300, facecolor=COLOR_BG)
    plt.close()
    print(f"Saved: {chart_path}")

# -------------------------------------------------------------
# Chart 2: rollover_and_attitude_analysis.png
# -------------------------------------------------------------
def plot_rollover_and_attitude():
    print("Generating rollover_and_attitude_analysis.png...")
    runs_path = Path("experiments/exp_20261031_064555_07cb01/runs.jsonl")
    records = []
    with open(runs_path) as f:
        for line in f:
            records.append(json.loads(line))

    # Read timeseries telemetry for attitude angles
    ts_path = out_dir / "telemetry_timeseries.parquet"
    df_ts = pd.read_parquet(ts_path)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), dpi=300, facecolor=COLOR_BG)
    for ax in [ax1, ax2]:
        ax.set_facecolor(COLOR_SURFACE)
        ax.grid(True, zorder=0)

    # Panel A: Rollover Rate across incline angles (18°, 24°, 30°)
    angles = [18, 24, 30]
    base_ro = []
    tv_ro = []
    for ang in angles:
        r_b = [r["metrics"]["m_rollover_rate"] for r in records if r["candidate_id"] == "c_baseline_open_loop" and r["scenario"].get("incline_deg") == ang]
        r_t = [r["metrics"]["m_rollover_rate"] for r in records if r["candidate_id"] == "c_reactive_torque_vectoring" and r["scenario"].get("incline_deg") == ang]
        base_ro.append(np.mean(r_b) if len(r_b) > 0 else 0.0)
        tv_ro.append(np.mean(r_t) if len(r_t) > 0 else 0.0)

    x = np.arange(len(angles))
    width = 0.35

    rects1 = ax1.bar(x - width/2, base_ro, width, label='Baseline Open-Loop', color=COLOR_CORAL, alpha=0.9, edgecolor=COLOR_WHITE, lw=0.8, zorder=3)
    rects2 = ax1.bar(x + width/2, tv_ro, width, label='Reactive Torque Vectoring', color=COLOR_CYAN, alpha=0.9, edgecolor=COLOR_WHITE, lw=0.8, zorder=3)

    ax1.axhline(5.0, color=COLOR_AMBER, linestyle='--', linewidth=1.5, label='Success Threshold (<= 5.0%)')
    ax1.set_title("Rollover Incidence Rate by Slope Incline Angle", fontsize=11, fontweight='bold', pad=12, color=COLOR_WHITE)
    ax1.set_ylabel("Rollover Rate (%)", fontsize=10, labelpad=6)
    ax1.set_xlabel("Slope Incline (degrees)", fontsize=10, labelpad=6)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{a}°" for a in angles])
    ax1.set_ylim(0, 110)

    # Add bar value labels
    for rect in rects1:
        h = rect.get_height()
        ax1.annotate(f"{h:.1f}%", xy=(rect.get_x() + rect.get_width()/2, h), xytext=(0, 3),
                     textcoords="offset points", ha='center', va='bottom', fontsize=8.5, color=COLOR_CORAL, fontweight='bold')
    for rect in rects2:
        h = rect.get_height()
        ax1.annotate(f"{h:.1f}%", xy=(rect.get_x() + rect.get_width()/2, h), xytext=(0, 3),
                     textcoords="offset points", ha='center', va='bottom', fontsize=8.5, color=COLOR_CYAN, fontweight='bold')

    # Annotation highlighting 30° tip-over vulnerability
    ax1.annotate("30° Extreme Incline Tip-Over Risk\n(TV Rollover Rate = 20.0% vs 0.0% Base)",
                 xy=(2 + width/2, tv_ro[2]), xytext=(1.4, 55.0),
                 arrowprops=dict(facecolor=COLOR_CYAN, shrink=0.08, width=1.4, headwidth=6),
                 color=COLOR_CYAN, fontsize=8.8, fontweight='bold', ha='center',
                 bbox=dict(boxstyle="round,pad=0.3", fc=COLOR_BG, ec=COLOR_CYAN, lw=1))

    leg1 = ax1.legend(loc="upper left", facecolor=COLOR_BG, edgecolor=COLOR_GRID, fontsize=8.5)
    for text in leg1.get_texts(): text.set_color(COLOR_WHITE)

    # Panel B: Time-Series Attitude Tilt Angle Distribution
    df_b = df_ts[df_ts["controller"] == "c_baseline_open_loop"]
    df_t = df_ts[df_ts["controller"] == "c_reactive_torque_vectoring"]

    ax2.plot(df_b["timestamp_s"], df_b["tilt_deg"], color=COLOR_CORAL, linewidth=1.8, label="Baseline Open-Loop Tilt", zorder=3)
    ax2.plot(df_t["timestamp_s"], df_t["tilt_deg"], color=COLOR_CYAN, linewidth=2.0, label="Torque Vectoring Tilt", zorder=4)

    ax2.axhline(45.0, color=COLOR_AMBER, linestyle=':', linewidth=1.4, label="Trip-Over Risk Limit (45°)")
    ax2.axhline(60.0, color='#FF1744', linestyle='--', linewidth=1.6, label="Critical Tip-Over Failure (60°)")

    ax2.set_title("Chassis Dynamic Attitude Tilt Angle over Time (24° Rocky Slope)", fontsize=11, fontweight='bold', pad=12, color=COLOR_WHITE)
    ax2.set_xlabel("Simulation Elapsed Time (s)", fontsize=10, labelpad=6)
    ax2.set_ylabel("Chassis Gravity Tilt Angle (deg)", fontsize=10, labelpad=6)
    ax2.set_xlim(0, 25.0)
    ax2.set_ylim(15.0, 70.0)

    leg2 = ax2.legend(loc="upper left", facecolor=COLOR_BG, edgecolor=COLOR_GRID, fontsize=8.5)
    for text in leg2.get_texts(): text.set_color(COLOR_WHITE)

    plt.suptitle("Rollover Incidence and Attitude Tilt Distribution Across Slope Angles: 30° Tip-Over Vulnerability",
                 fontsize=12.5, fontweight='bold', color=COLOR_WHITE, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    
    chart_path = out_dir / "rollover_and_attitude_analysis.png"
    plt.savefig(chart_path, dpi=300, facecolor=COLOR_BG)
    plt.close()
    print(f"Saved: {chart_path}")

# -------------------------------------------------------------
# Chart 3: torque_vectoring_behavior.png
# -------------------------------------------------------------
def plot_torque_vectoring_behavior():
    print("Generating torque_vectoring_behavior.png...")
    ts_path = out_dir / "telemetry_timeseries.parquet"
    df_ts = pd.read_parquet(ts_path)
    df_t = df_ts[df_ts["controller"] == "c_reactive_torque_vectoring"].copy()

    # Focus on obstacle encounter window (t = 2.0s to 8.0s)
    df_sub = df_t[(df_t["timestamp_s"] >= 1.5) & (df_t["timestamp_s"] <= 8.5)].copy()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True, dpi=300, facecolor=COLOR_BG)
    for ax in [ax1, ax2]:
        ax.set_facecolor(COLOR_SURFACE)
        ax.grid(True, zorder=0)

    t = df_sub["timestamp_s"]

    # Top: Commanded Motor Torques (tau_FL, tau_FR, tau_RL, tau_RR)
    ax1.plot(t, df_sub["tau_FL_Nm"], label="tau_FL (Front-Left)", color='#4FC3F7', linewidth=1.8, linestyle='--')
    ax1.plot(t, df_sub["tau_FR_Nm"], label="tau_FR (Front-Right)", color='#81C784', linewidth=1.8, linestyle='--')
    ax1.plot(t, df_sub["tau_RL_Nm"], label="tau_RL (Rear-Left)", color='#00E5FF', linewidth=2.4)
    ax1.plot(t, df_sub["tau_RR_Nm"], label="tau_RR (Rear-Right)", color='#69F0AE', linewidth=2.4)
    ax1.axhline(45.0, color='#FF5252', linestyle=':', linewidth=1.4, label="Motor Saturation Limit (45.0 N·m)")

    ax1.set_title("Closed-Loop Reactive Torque Allocation During Boulder Obstacle Climb", fontsize=11, fontweight='bold', pad=10, color=COLOR_WHITE)
    ax1.set_ylabel("Commanded Torque (N·m)", fontsize=10, labelpad=6)
    ax1.set_ylim(-2.0, 50.0)
    leg1 = ax1.legend(loc="upper right", ncol=3, facecolor=COLOR_BG, edgecolor=COLOR_GRID, fontsize=8.5)
    for text in leg1.get_texts(): text.set_color(COLOR_WHITE)

    # Bottom: Longitudinal Slip Ratios (s_FL, s_FR, s_RL, s_RR)
    ax2.plot(t, df_sub["s_FL"], label="s_FL (Front-Left)", color='#4FC3F7', linewidth=1.8, linestyle='--')
    ax2.plot(t, df_sub["s_FR"], label="s_FR (Front-Right)", color='#81C784', linewidth=1.8, linestyle='--')
    ax2.plot(t, df_sub["s_RL"], label="s_RL (Rear-Left)", color='#00E5FF', linewidth=2.2)
    ax2.plot(t, df_sub["s_RR"], label="s_RR (Rear-Right)", color='#69F0AE', linewidth=2.2)
    ax2.axhline(0.15, color=COLOR_AMBER, linestyle='--', linewidth=1.8, label="Target Traction Slip Margin (s_target = 0.15)")

    ax2.set_title("Instantaneous Wheel Longitudinal Slip Ratios (Active Traction Clamping)", fontsize=11, fontweight='bold', pad=10, color=COLOR_WHITE)
    ax2.set_xlabel("Time (seconds)", fontsize=10, labelpad=6)
    ax2.set_ylabel("Slip Ratio s_i (dimensionless)", fontsize=10, labelpad=6)
    ax2.set_ylim(-0.05, 1.05)
    leg2 = ax2.legend(loc="upper right", ncol=3, facecolor=COLOR_BG, edgecolor=COLOR_GRID, fontsize=8.5)
    for text in leg2.get_texts(): text.set_color(COLOR_WHITE)

    # Clarifying Callout regarding obstacle interaction dynamics
    ax2.annotate("Persistent Slip (s ≈ 0.35–0.60) During Rock Clamber;\nActive Throttling Clamps Extreme Spikes but Elevates Work",
                 xy=(3.5, 0.45), xytext=(2.0, 0.75),
                 arrowprops=dict(facecolor=COLOR_AMBER, shrink=0.08, width=1.5, headwidth=6),
                 color=COLOR_AMBER, fontsize=8.8, fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.3", fc=COLOR_BG, ec=COLOR_AMBER, lw=1))

    plt.tight_layout()
    chart_path = out_dir / "torque_vectoring_behavior.png"
    plt.savefig(chart_path, dpi=300, facecolor=COLOR_BG)
    plt.close()
    print(f"Saved: {chart_path}")

def main():
    plot_efficiency_vs_friction()
    plot_rollover_and_attitude()
    plot_torque_vectoring_behavior()
    print("All charts generated successfully.")

if __name__ == "__main__":
    main()
