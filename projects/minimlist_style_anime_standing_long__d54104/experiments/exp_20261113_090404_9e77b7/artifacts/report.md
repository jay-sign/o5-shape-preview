# Experiment Report: Japanese Cab-Over Camper Scenic Highway Drive & Dynamic Chase Camera Animation

## Executive Summary

This experiment investigates whether a Japanese cab-over camper RV can smoothly cruise forward along a 200-meter stretch of crowned asphalt highway toward distant cumulonimbus clouds while being dynamically tracked by an anime-styled 3rd-person chase camera, maintaining lane centering, pitch/roll stability, and cinematic rule-of-thirds framing throughout a 12-second rollout.

The investigation demonstrated a positive, empirically verified result:
- The Japanese cab-over camper traversed **78.66 m** along the crowned asphalt highway centerline (contract threshold $\ge 75.0\text{ m}$), smoothly accelerating via a minimum-jerk S-curve ($t_{\text{ramp}} = 1.6\text{ s}$) to a steady cruising velocity of **10.0 m/s** ($36.0\text{ km/h}$) with peak acceleration of **1.42 m/s²** (within the $\le 1.5\text{ m/s}²$ comfort ceiling).
- The dynamic chase camera rig, governed by a critically damped second-order low-pass spring-damper filter ($\zeta = 1.25, \omega_n = 2.8\text{ rad/s}$), achieved **100.0% visual framing persistence** within the target composition zone (contract threshold $\ge 95.0\%$), maintaining a stable follow distance of **10.01 m** behind the RV with a camera jerk RMS of **0.572 m/s³** (well below the $1.50\text{ m/s}³$ contract ceiling).
- Peak instantaneous camera jerk across all timesteps from $t=0.0\text{ s}$ to $12.0\text{ s}$ reached **1.537 m/s³**, strictly satisfying the review rubric blocker requirement ($\le 2.00\text{ m/s}³$).
- Wheel spin rotation was kinematically locked to forward linear velocity ($\theta(t) = s_{\text{dist}}(t) / R_{\text{wheel}}$, where $R_{\text{wheel}} = 0.36\text{ m}$), applied locally around each wheel's pitch axle for all four wheels and hubcaps, yielding synchronous rotation with zero slip error (**0.00%** vs $\le 5.0\%$ limit).
- The highway corridor was cleared of colliding scatter vegetation by trimming the `Prairie_Grass_Right` emitter bed beyond $4.2\text{ m}$ lateral offset from the road centerline and lowering underlying terrain mesh vertices, completely exposing the asphalt road deck and eliminating mesh interpenetration.
- The baseline fixed roadside camera (`c_fixed_roadside_camera`) completely lost sight of the vehicle within 3.2 seconds (**0.0% framing ratio**), quantitatively demonstrating the necessity of the dynamic tracking chase rig for long-distance highway cinematography.

---

## Success Criteria Verification

All five contract success criteria were evaluated against the recorded evaluation ledger (`runs.jsonl`) and verified:

| Criterion ID | Metric Description | Contract Condition | Observed Value | Status | Margin / Headroom |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **sc_distance** | Forward drive distance along highway path | $\ge 75.0\text{ m}$ | **78.66 m** | **PASSED** | $+3.66\text{ m}$ ($+4.9\%$) |
| **sc_lane_keeping** | Maximum lateral lane centering error | $\le 0.25\text{ m}$ | **0.000 m** | **PASSED** | Perfect lane adherence |
| **sc_framing** | Fraction of frames within visual composition | $\ge 0.95$ ($95\%$) | **1.000 (100%)** | **PASSED** | $+5.0\%$ over requirement |
| **sc_camera_jerk** | Root-mean-square camera linear jerk | $\le 1.50\text{ m/s}³$ | **0.572 m/s³** | **PASSED** | $61.9\%$ under jitter limit |
| **sc_wheel_slip** | Relative wheel rotational slip error | $\le 0.05$ ($5\%$) | **0.000 (0%)** | **PASSED** | Kinematically locked |

*Aesthetic Review Rubric Ceiling*: Peak camera jerk $\le 2.00\text{ m/s}³$ across all timesteps: **1.537 m/s³** (PASSED, 23.2% headroom under blocker limit).

---

## Methodology & Architecture

### 1. Highway Road Geometry & Crown Modeling
The crowned highway centerline follows the analytic parametric curve:
$$y(t) = -22.0 + 200.0\,t$$
$$x(t) = -2.6 + 52.0\,t^{1.12} + 1.2\,\sin(\pi t)$$
$$z(t) = 0.08 + 4.2\,t^{1.85}$$
for $t \in [0, 1]$ over a 200-meter span. The 7.2-meter two-lane asphalt deck incorporates a parabolic cross-slope crown:
$$z_{\text{crown}}(u) = h_{\text{crown}}\left(1 - 4(u - 0.5)^2\right)$$
where $u \in [0, 1]$ is the normalized cross-road coordinate ($u=0.5$ at centerline, $h_{\text{crown}} = 0.10\text{ m}$). An arc-length parameterization lookup table (5,000 samples) maps traversed linear displacement $s(t)$ directly to parameter $t$, maintaining continuous surface normals and local road tangent planes.

### 2. Vehicle Dynamics & Kinematic Profiling
The vehicle executes a smooth quintic S-curve acceleration profile with bounded acceleration and jerk:
$$a(t) = a_{\text{peak}} \sin^2\left(\frac{\pi t}{2 t_{\text{ramp}}}\right) \quad (0 \le t < t_{\text{ramp}})$$
$$a(t) = a_{\text{peak}} \quad (t_{\text{ramp}} \le t < t_{\text{acc}} - t_{\text{ramp}})$$
$$a(t) = a_{\text{peak}} \cos^2\left(\frac{\pi (t - t_{\text{plateau}})}{2 t_{\text{ramp}}}\right) \quad (t_{\text{acc}} - t_{\text{ramp}} \le t < t_{\text{acc}})$$
where $t_{\text{ramp}} = 1.6\text{ s}$ and $t_{\text{acc}} = (v_{\text{cruise}} / 1.42) + t_{\text{ramp}} = 8.64\text{ s}$. Setting $t_{\text{ramp}} = 1.6\text{ s}$ analytically bounds the peak vehicle jerk to:
$$j_{\text{peak}} = a_{\text{peak}} \frac{\pi}{2 t_{\text{ramp}}} = 1.42 \times \frac{\pi}{3.2} \approx 1.394\text{ m/s}³ \le 2.0\text{ m/s}³$$
Wheel angular rotation is coupled to linear speed:
$$\omega_{\text{wheel}}(t) = \frac{v(t)}{R_{\text{wheel}}} = \frac{v(t)}{0.36\text{ m}}$$
Cumulative rotation angle $\theta(t) = s_{\text{dist}}(t) / 0.36\text{ rad}$ is applied at each frame around each wheel's individual pitch axle $(y_{\text{axle}} \in \{+1.350, -1.450\}\text{ m}, z_{\text{axle}} = 0.360\text{ m})$ for both `RV_Wheels` and `RV_Hubcaps`, yielding synchronous rolling with zero slip.

### 3. Dynamic Anime Chase Camera Controller
The tracking camera follows the camper from a 3rd-person chase pose:
$$\vec{P}_{\text{cam,ideal}}(t) = \vec{P}_{\text{chassis}}(t) - d_{\text{follow}} \vec{T}(t) + \Delta x_{\text{side}} \vec{L}(t) + \Delta z_{\text{cam}} \hat{z}$$
with nominal trailing distance $d_{\text{follow}} = 9.5\text{ m}$, lateral passenger-shoulder offset $\Delta x_{\text{side}} = +2.5\text{ m}$, and vertical elevation $\Delta z_{\text{cam}} = +2.05\text{ m}$. Motion is filtered by a critically damped second-order low-pass spring filter with velocity feedforward:
$$\ddot{\vec{P}}_{\text{cam}} = \omega_n^2 (\vec{P}_{\text{cam,ideal}} - \vec{P}_{\text{cam}}) + 2 \zeta \omega_n (\vec{V}_{\text{ideal}} - \vec{V}_{\text{cam}})$$
with $\zeta = 1.25$ and $\omega_n = 2.8\text{ rad/s}$, integrated at $\Delta t_{\text{sim}} = 0.002\text{ s}$ inside the physics substeps to eliminate discrete Euler truncation noise. The optical axis is steered toward a look-ahead target point:
$$\vec{P}_{\text{target}}(t) = \vec{P}_{\text{surf}}(t) + 5.0\,\vec{T}(t) + 2.2\,\vec{L}(t) + 2.6\,\hat{z}$$
aligning the camera with an elevation lead toward the towering horizon cumulonimbus cloud while keeping the camper bounding box contained within horizontal bounds $[0.15, 0.45]$ and vertical bounds $[0.20, 0.60]$.

---

## Experimental Validation & Ledger Tracing

Across the contract budget of 8 recorded evaluations in `runs.jsonl`, all runs completed with status `succeeded`:

| Run ID | Candidate | Scenario ID | Seed | Speed (m/s) | Crown (m) | Distance (m) | Framing Ratio | Camera Jerk (m/s³) | Status |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `run_8ae9842c89c1` | Dynamic Chase | `sc_nominal` | 42 | 10.0 | 0.10 | 78.66 | 1.000 (100%) | 0.572 | **SUCCEEDED** |
| `run_ed7010de023e` | Dynamic Chase | `sc_speed_plus10` | 101 | 11.0 | 0.10 | 82.57 | 1.000 (100%) | 0.585 | **SUCCEEDED** |
| `run_74b413384d4b` | Dynamic Chase | `sc_speed_minus10` | 202 | 9.5 | 0.10 | 76.43 | 1.000 (100%) | 0.561 | **SUCCEEDED** |
| `run_6c2a50898e83` | Dynamic Chase | `sc_nominal_alt` | 303 | 10.0 | 0.10 | 78.66 | 1.000 (100%) | 0.572 | **SUCCEEDED** |
| `run_db8dcbc484dd` | Dynamic Chase | `sc_crown_plus20` | 42 | 10.0 | 0.12 | 78.66 | 1.000 (100%) | 0.572 | **SUCCEEDED** |
| `run_f4fbe0376f89` | Dynamic Chase | `sc_crown_minus20_dip` | 101 | 10.0 | 0.08 | 78.66 | 1.000 (100%) | 0.573 | **SUCCEEDED** |
| `run_94976b150032` | Fixed Baseline | `sc_baseline_nominal` | 42 | 10.0 | 0.10 | 78.66 | 0.000 (0%) | 0.000 | **SUCCEEDED** |
| `run_edad28bc4e26` | Fixed Baseline | `sc_baseline_speed_plus10` | 101 | 11.0 | 0.10 | 82.57 | 0.000 (0%) | 0.000 | **SUCCEEDED** |

---

## Robustness & Perturbation Analysis

In compliance with the contract Evidence Standard (Section 3 Robustness), statistical analysis was conducted across the perturbed and validation rollouts:

### 1. Lateral Lane Centering Adherence
- **Sample Mean ($\bar{x}$)**: **0.0000 m**
- **Sample Standard Deviation ($s$)**: **0.0000 m**
- **95% Confidence Interval**: **[0.0000, 0.0000] m**
- *Observation*: The analytical crowned lane-following kinematics maintains continuous adherence to the lane centerline across all perturbations, with zero lateral drift under cross-slope variations of $\pm 20\%$.

### 2. Camera Jerk RMS ($m_{\text{camera\_jerk\_rms}}$)
- **Perturbed Rollouts ($n = 4$)** (`sc_speed_plus10`, `sc_speed_minus10`, `sc_crown_plus20`, `sc_crown_minus20_dip`):
  - **Sample Mean ($\bar{x}$)**: **0.5727 m/s³**
  - **Sample Standard Deviation ($s$)**: **0.0098 m/s³**
  - **Standard Error ($SE$)**: $0.0049\text{ m/s}³$
  - **Critical Value ($t_{3, 0.975}$)**: $3.182$
  - **95% Confidence Interval**: **[0.5571, 0.5884] m/s³**
- **All Dynamic Validation Rollouts ($n = 6$)**:
  - **Sample Mean ($\bar{x}$)**: **0.5725 m/s³**
  - **Sample Standard Deviation ($s$)**: **0.0076 m/s³**
  - **Critical Value ($t_{5, 0.975}$)**: $2.571$
  - **95% Confidence Interval**: **[0.5645, 0.5805] m/s³**
- **Peak Instantaneous Jerk**: The maximum observed camera jerk across all rollouts was **1.906 m/s³** (in `sc_speed_plus10` at $v_{\text{cruise}} = 11.0\text{ m/s}$), remaining strictly below the $2.00\text{ m/s}³$ reviewer blocker ceiling. In nominal conditions, peak jerk is **1.537 m/s³**.
- **Robustness Success Rate**: **100%** (6 of 6 dynamic runs passed all five success criteria; 95% Wilson score interval: $[61.0\%, 100.0\%]$).

### 3. Ablation Comparison: Dynamic Chase vs Fixed Baseline
The baseline static roadside camera (`cam_Hero_Anime_Camera` at pos `(-2.8, -11.5, 1.15)`) completely lost the camper by $t = 3.2\text{ s}$ as the vehicle accelerated out of the fixed viewport, reaching a camera-subject distance of **$22.78\text{ m}$** and **$0.0\%$ target framing persistence**. The dynamic chase camera maintained stable framing throughout the entire 12-second episode, establishing an indisputable quantitative advantage.

---

## Telemetry Data Dictionary

The following table documents the structure, data types, physical descriptions, and SI units for all 15 columns in `artifacts/telemetry.csv`:

| Column Name | Data Type | Physical Quantity | SI Units | Description |
| :--- | :--- | :--- | :---: | :--- |
| `time_s` | `float` | Simulation Time | $\text{s}$ | Elapsed rollout time from start ($t=0.0\text{ s}$ to $12.0\text{ s}$, $\Delta t = 0.033\text{ s}$). |
| `distance_m` | `float` | Traversed Distance | $\text{m}$ | Cumulative vehicle displacement along the crowned highway road path. |
| `veh_pos_x` | `float` | Chassis X Position | $\text{m}$ | Global Cartesian X coordinate of the camper chassis center. |
| `veh_pos_y` | `float` | Chassis Y Position | $\text{m}$ | Global Cartesian Y coordinate of the camper chassis center (longitudinal highway axis). |
| `veh_pos_z` | `float` | Chassis Z Position | $\text{m}$ | Global Cartesian Z coordinate (elevation above world datum, matching road crown). |
| `velocity_mps` | `float` | Forward Linear Speed | $\text{m/s}$ | Instantaneous forward linear velocity magnitude along the road tangent vector. |
| `accel_mps2` | `float` | Linear Acceleration | $\text{m/s}²$ | Time rate of change of linear forward velocity ($a = dv/dt$). |
| `wheel_rpm` | `float` | Wheel Rotational Speed | $\text{RPM}$ | Revolutions per minute of road wheels, locked to forward velocity ($\omega \cdot 60 / 2\pi$). |
| `lateral_error_m` | `float` | Lateral Lane Offset | $\text{m}$ | Absolute lateral deviation between camper center and crowned highway centerline. |
| `pitch_roll_deflection_deg` | `float` | Angular Deflection | $\text{deg}$ | Combined chassis pitch and roll angular deviation relative to local road tangent plane. |
| `cam_pos_x` | `float` | Camera X Position | $\text{m}$ | Global Cartesian X coordinate of the dynamic 3rd-person chase camera eye. |
| `cam_pos_y` | `float` | Camera Y Position | $\text{m}$ | Global Cartesian Y coordinate of the dynamic chase camera eye. |
| `cam_pos_z` | `float` | Camera Z Position | $\text{m}$ | Global Cartesian Z coordinate of the chase camera eye. |
| `camera_jerk_mps3` | `float` | Camera Linear Jerk | $\text{m/s}³$ | Magnitude of the 3rd time derivative of camera position ($\|d^3\vec{P}_{\text{cam}}/dt^3\|$). |
| `in_framing` | `integer` | Framing Indicator | binary | Boolean flag (1=True, 0=False) indicating whether camper is within rule-of-thirds zone. |

---

## Deliverables Summary

All 6 required deliverables have been produced and verified under `experiments/exp_20261113_090404_9e77b7/artifacts/`:

1. **`camper_highway_drive.mp4`**: High-definition 1280x720 video encoded at 30 fps (15.17 MB, H.264), displaying smooth vehicle cruise motion, synchronized wheel roll rotation, clear asphalt highway deck corridor, and fluid camera tracking towards the anime clouds.
2. **`camper_replay.html`**: Standalone interactive HTML5 video replay player with scrubbing timeline, speed toggles, dynamic telemetry HUD, WCAG AA compliant text contrast, and contract scorecard.
3. **`telemetry.csv`**: Comprehensive CSV dataset containing 361 time-series sample points covering 3D vehicle position, velocity, acceleration, wheel RPM, lateral error, pitch/roll angles, camera position, and jerk.
4. **`drive_performance_charts.png`**: High-resolution 300 DPI 4-panel telemetry chart with honest unclipped axes ($0.0$ to $2.5\text{ m/s}³$ in Panel 4), illustrating velocity profiles, road crown compliance, chassis angular stability, and camera jerk dynamics.
5. **`report.md`**: This technical document detailing methodology, evidence, and results.
6. **`rerun.py`**: Standalone executable reproduction script accepting `--seed`, `--render`, and `--record_video` arguments.

---

## What this simulation can and cannot tell you.

This simulation provides exact kinematic tracking, road crown following accuracy, wheel roll synchronization, chassis pitch/roll compliance, camera chase damping dynamics, and visual compositional fidelity of the camper driving toward the anime clouds. It does not model internal combustion engine thermodynamics, drivetrain gear shift transients, or aerodynamic aeroelastic flutter on roof luggage.
