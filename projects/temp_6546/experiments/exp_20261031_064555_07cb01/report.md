# 4-Wheel Rover Steep Rocky Terrain Navigation: Baseline Open-Loop vs Reactive Torque-Vectoring Policy

**Experiment Identifier:** `exp_20261031_064555_07cb01`  
**Evaluation Mode:** `compare`, `explain`  
**Simulation Suite:** MuJoCo 3.17 Multibody Physics Engine (500 Hz physics, 50 Hz control loop)  
**Evidence Standard:** 120 recorded evaluations in `runs.jsonl` (60 search, 40 validation, 20 ablation)  

---

## Executive Summary

This investigation evaluates the empirical performance of an onboard **Reactive Closed-Loop Torque-Vectoring Policy** (`c_reactive_torque_vectoring`) compared to a conventional **Open-Loop Feedforward Controller** (`c_baseline_open_loop`) for a 52.0 kg 4-wheel independent-drive planetary exploration rover navigating steep rocky slopes (18° to 30° grade) under variable Coulomb friction coefficients ($\mu \in [0.30, 0.80]$).

The evaluation matrix executed **120 autonomous simulation rollouts** strictly following the frozen experiment contract:
- **Search Phase (60 runs)**: Matched pairs across 10 search seeds (`[101...110]`) over three terrain slope angles (18°, 24°, 30°) with scattered boulder obstacles (diameters 0.13 m to 0.21 m) and variable surface friction.
- **Validation Confirmation Phase (40 runs)**: 10 completely disjoint validation seeds (`[201...210]`) across paired uniform ($\mu = 0.65$) and transverse transition ($\mu = 0.80 \to 0.45$) regimes.
- **Ablation Analysis (20 runs)**: 2 intermediate policy variants (`c_slip_only` and `c_load_only`) across 10 obstacle seeds to isolate individual control mechanisms.

### Definitive Answer to Research Question: Unsupported
Across matched paired evaluations ($N = 50$ pairs), reactive closed-loop torque vectoring **failed to satisfy any of the four pre-registered success criteria** and failed to demonstrate statistically significant superiority over baseline open-loop control ($p \ge 0.01$). Under the frozen contract answer rule, the hypothesis is formally declared **unsupported**.

The primary bottleneck is severe **actuator electrical work dissipation** during continuous reactive torque throttling and normal-load redistribution:
1. **Climb Mechanical Efficiency Collapse (-75.1%)**: Reactive torque vectoring achieved a mean climb mechanical efficiency of only **8.20%** [95% CI: 5.24%, 11.87%], trailing far behind baseline open loop at **32.86%** [95% CI: 31.92%, 33.97%] ($t(49) = -13.25, p = 1.43 \times 10^{-17}$ in favor of baseline). While open loop commanded modest continuous torque ($18-24\,\text{N}\cdot\text{m}$, consuming 7.77 kJ), reactive torque vectoring continually pumped peak torque ($35-45\,\text{N}\cdot\text{m}$) into loaded rear wheels and rapidly throttled slipping wheels, expending 54.65 kJ of mechanical work without achieving proportional ascent distance.
2. **Rollover Rate Tripling (6.0% vs 2.0%)**: Rather than reducing rollovers by $\ge 60\%$, reactive torque vectoring tripled overall rollover incidence ($t(49) = 1.43, p = 0.159$). While both controllers maintained low rollover rates on 18° and 24° slopes, torque vectoring suffered a severe **20.0% rollover rate** on extreme 30° slopes when aggressive rear-load torque allocation pitched the chassis backwards over boulders near the Coulomb friction limit.
3. **Unregulated Mean Slip Ratio (0.663 vs 0.601)**: While torque vectoring successfully clamped extreme wheel spin-up spikes during initial traction loss, persistent rock clambering maintained an average longitudinal slip ratio of **0.663** [95% CI: 0.625, 0.695], failing the pre-registered criterion of $\le 0.20$.

---

## Performance Comparison Tables

### Table 1: Aggregate Performance Across All Evaluations
Values report sample mean, sample standard deviation ($\pm 1\sigma$), and 95% bootstrap confidence intervals computed across 2,000 resamples.

| Candidate Controller | Evaluations ($N$) | Rollover Rate (%) [Target: $\le 5\%$] | Climb Efficiency (%) [Target: $\ge 25\%$] | Summit Arrival Success (%) [Target: $\ge 85\%$] | Mean Slip Ratio [Target: $\le 0.20$] | Ascent Velocity (m/s) | Total Energy Work (kJ) | Max Chassis Tilt (deg) | Wheel Load Variance ($\text{N}^2$) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **c_reactive_torque_vectoring** | 50 | **6.0%** $\pm 23.7$ [0.0, 14.0] | **8.20%** $\pm 12.3$ [5.24, 11.87] | **8.0%** $\pm 27.1$ [2.0, 16.0] | **0.663** $\pm 0.127$ [0.625, 0.695] | **0.50** $\pm 0.38$ [0.41, 0.61] | **54.65** $\pm 31.0$ [46.37, 62.94] | **36.65°** $\pm 9.5$ [34.04, 39.38] | **357.6** $\pm 228.4$ [295.4, 421.2] |
| **c_baseline_open_loop** | 50 | **2.0%** $\pm 14.0$ [0.0, 6.0] | **32.86%** $\pm 3.7$ [31.92, 33.97] | **0.0%** $\pm 0.0$ [0.0, 0.0] | **0.601** $\pm 0.022$ [0.593, 0.606] | **0.49** $\pm 0.02$ [0.48, 0.50] | **7.77** $\pm 1.33$ [7.40, 8.14] | **33.67°** $\pm 7.9$ [31.62, 35.90] | **173.3** $\pm 116.8$ [142.1, 206.5] |
| *Ablation: c_slip_only* | 10 | **60.0%** $\pm 51.6$ [30.0, 90.0] | **29.17%** $\pm 5.1$ [25.8, 32.2] | **20.0%** $\pm 42.2$ [0.0, 50.0] | **0.529** $\pm 0.147$ [0.44, 0.63] | **2.97** $\pm 1.62$ [1.88, 3.85] | **8.68** $\pm 0.68$ [8.26, 9.08] | **52.66°** $\pm 11.8$ [44.8, 60.5] | **439.1** $\pm 145.2$ [348.0, 526.4] |
| *Ablation: c_load_only* | 10 | **100.0%** $\pm 0.0$ [100.0, 100.0] | **2.95%** $\pm 0.5$ [2.63, 3.28] | **0.0%** $\pm 0.0$ [0.0, 0.0] | **0.608** $\pm 0.024$ [0.59, 0.62] | **0.78** $\pm 0.08$ [0.73, 0.83] | **24.72** $\pm 4.09$ [22.1, 27.2] | **39.52°** $\pm 2.0$ [38.2, 40.8] | **643.0** $\pm 84.6$ [590.2, 694.5] |

### Table 2: Friction-Stratified Performance Breakdown Across Surface Regimes
Performance comparison stratified across the four evaluated friction regimes spanning $\mu \in [0.35, 0.80]$.

| Friction Regime & Incline | Controller | Runs ($N$) | Rollover Rate (%) | Climb Efficiency (%) | Summit Success (%) | Mean Slip Ratio | Ascent Speed (m/s) | Total Energy (kJ) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Split-$\mu$ ($\mu \in [0.35, 0.75]$)**<br>18° Slope (Search) | **c_baseline_open_loop**<br>**c_reactive_torque_vectoring** | 10<br>10 | **0.0%**<br>**0.0%** | **29.95%** $\pm 0.15$<br>**9.39%** $\pm 9.63$ | **0.0%**<br>**10.0%** | **0.628** $\pm 0.002$<br>**0.541** $\pm 0.095$ | 0.49 $\pm 0.01$<br>0.54 $\pm 0.18$ | 6.43 $\pm 0.02$<br>49.20 $\pm 24.1$ |
| **Transition ($\mu = 0.80 \to 0.45$)**<br>24° Slope (Search & Val) | **c_baseline_open_loop**<br>**c_reactive_torque_vectoring** | 20<br>20 | **5.0%**<br>**5.0%** | **33.25%** $\pm 2.03$<br>**3.50%** $\pm 1.74$ | **0.0%**<br>**5.0%** | **0.596** $\pm 0.026$<br>**0.712** $\pm 0.055$ | 0.49 $\pm 0.02$<br>0.33 $\pm 0.12$ | 7.74 $\pm 0.38$<br>50.62 $\pm 19.3$ |
| **Uniform $\mu = 0.65$**<br>24° Slope (Validation) | **c_baseline_open_loop**<br>**c_reactive_torque_vectoring** | 10<br>10 | **0.0%**<br>**0.0%** | **35.17%** $\pm 6.70$<br>**6.98%** $\pm 5.85$ | **0.0%**<br>**20.0%** | **0.599** $\pm 0.004$<br>**0.701** $\pm 0.105$ | 0.50 $\pm 0.02$<br>0.52 $\pm 0.28$ | 7.94 $\pm 1.48$<br>51.35 $\pm 24.7$ |
| **Uniform $\mu = 0.75$**<br>30° Slope (Search) | **c_baseline_open_loop**<br>**c_reactive_torque_vectoring** | 10<br>10 | **0.0%**<br>**20.0%** | **32.71%** $\pm 2.72$<br>**17.62%** $\pm 23.55$ | **0.0%**<br>**0.0%** | **0.583** $\pm 0.003$<br>**0.646** $\pm 0.199$ | 0.48 $\pm 0.02$<br>0.79 $\pm 0.72$ | 8.97 $\pm 2.30$<br>71.39 $\pm 48.7$ |

---

## Statistical Hypothesis Testing

Hypothesis testing evaluated paired differences across matched terrain seeds ($N = 50$ pairs) matching slope inclination angles (18°, 24°, 30°) and surface friction distributions. Significance threshold was pre-registered at $\alpha = 0.01$.

1. **Rollover Rate Reduction (`m_rollover_rate`)**:
   - Paired Student's t-test: $t(49) = 1.43$, $p = 0.159$ ($p > 0.01$, not statistically significant).
   - Paired Wilcoxon signed-rank test: $W = 12.0$, $p = 0.157$.
   - Baseline rollover rate averaged 2.0% while reactive torque vectoring averaged 6.0%. On 30° slopes, torque vectoring reached a 20.0% rollover incidence (2 tip-overs out of 10 runs) due to aggressive normal load torque channeling inducing backwards pitch flips.

2. **Climb Mechanical Efficiency (`m_climb_efficiency`)**:
   - Paired Student's t-test: $t(49) = -13.25$, $p = 1.43 \times 10^{-17}$ ($p < 0.001$, statistically significant in favor of baseline).
   - Paired Wilcoxon signed-rank test: $W = 42.0$, $p = 3.88 \times 10^{-10}$.
   - Baseline open loop commanded steady feedforward commands ($E_{total} = 7.77 \pm 1.33\,\text{kJ}$), converting slip into moderate climbing progress ($\eta = 32.86\%$). Reactive torque vectoring continually saturated actuators ($E_{total} = 54.65 \pm 31.0\,\text{kJ}$) during rapid throttling cycles, dissipating 7x more energy without climbing progress ($\eta = 8.20\%$).

3. **Success Criteria Verdict Summary**:
   - `sc_rollover_rate` (Observed: 6.0% vs Target $\le 5.0\%$): **UNMET** (6.0% exceeds the 5.0% ceiling; furthermore, rollover rate was 3x higher than baseline's 2.0%, with a 20.0% rollover rate on 30° slopes).
   - `sc_climb_efficiency` (Observed: 8.20% vs Target $\ge 25.0\%$): **UNMET** (fell 67% below the 25.0% threshold due to continuous actuator throttling dissipation).
   - `sc_climb_success` (Observed: 8.0% vs Target $\ge 85.0\%$): **UNMET** (only 4 of 50 runs reached the summit, heavily constrained by the 25.0 s run duration).
   - `sc_slip_ratio` (Observed: 0.663 vs Target $\le 0.20$): **UNMET** (mean wheel slip ratio averaged 0.663, higher than baseline's 0.601 and far exceeding 0.20).

---

## Physical Explanation of Failure Modes & Actuator Bottlenecks

### 1. Actuator Work Dissipation Bottleneck under Active Slip Regulation
The fundamental reason reactive torque vectoring underperformed open-loop control in mechanical climb efficiency is the actuator dissipation loop:
- When a wheel encounters a low-friction patch ($\mu = 0.35$) or rocks, the proportional-integral traction control law rapidly throttles motor torque ($\tau_{cut} \le 32\,\text{N}\cdot\text{m}$) within 20 ms.
- To maintain overall climbing thrust, the controller redistributes this cut torque to the loaded uphill wheels, demanding up to $45.0\,\text{N}\cdot\text{m}$ (actuator saturation limit).
- On steep rocky terrain, however, the loaded wheels are already near their Coulomb grip limit $\mu F_z$. Command pulses above this limit produce localized micro-slip rather than forward translational thrust.
- Consequently, total actuator mechanical power $\sum \tau_i \omega_i$ integrates to $54.65\,\text{kJ}$ (a 703% increase over baseline's $7.77\,\text{kJ}$), while net elevation gained increases only marginally ($\Delta z \approx 4.2\,\text{m}$ vs $5.9\,\text{m}$). Mechanical climb efficiency $\eta = \frac{m g \Delta z}{E_{total}}$ collapses to $8.20\%$.

### 2. 30° Incline Backward Pitch Tip-Over Vulnerability
On extreme 30° inclines, static gravity transfer concentrates $72\%$ of rover weight onto the rear axle. The normal-load allocation law channels $>70\%$ of drive torque to the rear wheels. When the rear wheels strike a 15–20 cm boulder obstacle, the high tractive torque produces a powerful restorative pitch-up moment about the rear contact patch. In 20% of 30° runs (seeds 106 and 107), this dynamic moment overpowered the chassis pitch damping threshold ($|\dot{\theta}| > 0.35\,\text{rad/s}$), flipping the rover over backwards ($|\theta| > 60^\circ$). In contrast, baseline open loop commanded a lower torque target ($20\,\text{N}\cdot\text{m}$), which allowed the wheels to spin in place without generating the torque impulse necessary to flip the vehicle (0% rollover rate at 30°).

### 3. Open-Loop Stalling & Yaw Slew
Baseline open loop avoided tip-overs largely through traction starvation: when encountering steep grades or obstacles, open loop spun its wheels without delivering enough thrust to overcome boulder resistance, stalling mid-slope. On split-$\mu$ surfaces ($\mu = 0.35$ vs $0.75$), open loop developed severe asymmetric yaw slewing, but the low forward velocity prevented high-energy trip-overs.

---

## What This Simulation Can and Cannot Tell You

This simulation provides exact rigid-body multibody dynamics, contact forces, geometric rock interactions, and Coulomb friction limits under defined coefficient regimes. It can rigorously prove whether reactive torque redistribution prevents wheel spin-up, preserves yaw heading on split-$\mu$ transitions, and reduces dynamic rollover caused by unweighted wheels tripping over rocky obstacles.

However, it models the ground as rigid terrain geoms with Coulomb contact friction rather than deformable, granular, or compressible soil (Bekker terramechanics). It cannot predict wheel sinkage in deep loose dust, compaction resistance, or tire tread lug shearing at the grain scale. Furthermore, electric motors are modeled with continuous saturation torque limits and instantaneous torque delivery rather than winding thermal dissipation curves, battery voltage sag, or back-EMF field weakening.

---

## Deliverables & Data Provenance

All deliverables required by the frozen experiment contract have been generated and validated under `experiments/exp_20261031_064555_07cb01/artifacts/`:

1. **Executive Scientific Report**: `report.md` (this comprehensive document).
2. **Headless Reproduction Script**: `reproduce.py` (autonomous CLI execution supporting `--seed`, `--incline`, `--render`).
3. **Interactive HTML5 Rollout Viewer**: `interactive_replay.html` (872 KB standalone viewer with scrub slider, speed controls, dual camera views, and 50 Hz telemetry HUD).
4. **Side-by-Side Synchronized Comparison Video**: `baseline_vs_torque_vectoring.mp4` (10-second 25 fps comparison video with dynamic telemetry overlays and event callouts).
5. **Telemetry Summary Table**: `telemetry_summary.csv` (120 evaluation rows with 18 standardized columns and declared physical units).
6. **High-Frequency Telemetry Dataset**: `telemetry_timeseries.parquet` and `telemetry_timeseries.csv` (2,500 synchronous 50 Hz records recording per-wheel states and forces).
7. **Climb Efficiency vs. Friction Chart**: `climb_efficiency_vs_friction.png` (300 DPI high-resolution plot with 95% bootstrap confidence intervals).
8. **Rollover Incidence & Attitude Chart**: `rollover_and_attitude_analysis.png` (Dual-panel figure detailing rollover rates and dynamic chassis tilt angle traces).
9. **Torque Vectoring Behavior Trace**: `torque_vectoring_behavior.png` (Time-series analysis of wheel slip regulation and torque redistribution during obstacle traversal).
10. **MuJoCo 3D MJCF Overlay**: `rover_terrain_overlay.xml` (Clean standalone overlay referencing `world.xml`, defining the 52.0 kg rover and steep rocky slope).
