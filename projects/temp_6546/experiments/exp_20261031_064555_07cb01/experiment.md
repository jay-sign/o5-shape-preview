# Experiment: 4-Wheel Rover Steep Rocky Terrain Navigation: Baseline vs Reactive Torque-Vectoring

## Question
How significantly does a closed-loop reactive torque-vectoring policy reduce rollover rates and enhance climb efficiency compared to an open-loop feedforward controller when a 4-wheel rover navigates steep rocky slopes (18° to 30°) under variable surface friction coefficients ($\mu \in [0.3, 0.8]$)?

A definitive answer requires:
1. A rigorous paired comparison across identical rock topologies and friction distributions measuring statistical significance ($p < 0.01$).
2. Empirical quantification of rollover probability and mechanical climb efficiency (net potential energy gained per Joule of actuator work).
3. A mechanistic explanation of failure modes (spin-out, yaw instability, trip-over) under open-loop control versus active slip regulation under torque vectoring.
4. Comprehensive 50 Hz time-series telemetry logging per-wheel torques, normal forces, slip ratios, and attitude dynamics.

```yaml modes
- compare
- explain
```

## Assumptions
- **a_rover_scale_mass**: Rover total mass is approximately 52.0 kg (chassis 36.0 kg, four wheel-hub assemblies 3.5 kg each, suspension rockers 2.0 kg), with a 0.95 m wheelbase, 0.78 m track width, and 0.18 m wheel radius, typical of rugged medium-scale planetary/field exploration rovers. *Source:* designer_default. *Impact if wrong:* low; relative control dynamics scale consistently with mass.
- **a_actuator_limits**: Each wheel is driven by an independent electric motor capable of delivering continuous torque up to 45.0 N·m and peak rotational velocity of 25.0 rad/s (approx. 4.5 m/s unconstrained linear speed). *Source:* designer_default. *Impact if wrong:* medium; overly weak actuators induce stall, overly powerful actuators mask traction loss.
- **a_terrain_incline_distribution**: Terrain slopes range between 18° (~32% grade) and 30° (~58% grade), representing the critical operational envelope where vehicle tip-over and traction starvation become dominant. *Source:* user (steep rocky terrain). *Impact if wrong:* high; slopes below 15° do not challenge open-loop control, slopes above 35° exceed static friction limit $\arctan(0.6) \approx 31^\circ$ for low-friction zones.
- **a_variable_friction_zones**: Surface Coulomb friction varies between $\mu = 0.30$ (representing loose regolith or icy dust patches) and $\mu = 0.80$ (dry bedrock), distributed in alternating transverse and split-$\mu$ lateral zones. *Source:* user prompt. *Impact if wrong:* high; core scenario requirement.
- **a_rock_obstacles**: Rocky terrain consists of scattered half-ellipsoid and procedural boulder geoms with diameters ranging from 0.08 m to 0.25 m (up to 1.4× wheel radius), requiring suspension compliance and active traction redistribution. *Source:* designer_default. *Impact if wrong:* medium.
- **a_control_frequency**: Physics runs at 500 Hz ($dt = 0.002$ s), while onboard vehicle controllers and telemetry logging execute at 50 Hz ($dt = 0.02$ s), reflecting realistic onboard embedded compute loop rates. *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
Inspection of `world.xml` reveals:
- Timestep is 0.002 s with RK4 integrator and standard Earth gravity ($g = [0, 0, -9.81]\,\text{m/s}^2$).
- The stage features a flat plane (`geom name="floor"` size 50m × 50m) with `grid_mat` material.
- No terrain incline, rocks, rover bodies, or sites exist in `world.xml`.
- The world stage is strictly immutable. All experiment-specific entities—including the 15-meter ramp inclined at variable angles, rock boulders, variable-friction surface geoms, 4-wheel rover chassis, suspension linkages, wheel actuators, and observation cameras—are introduced purely through MuJoCo overlays.

```yaml anchors
- name: floor
  kind: geom
  status: exists
- name: slope_base_site
  kind: site
  status: create_as_overlay
- name: rover_spawn_site
  kind: site
  status: create_as_overlay
- name: slope_summit_site
  kind: site
  status: create_as_overlay
- name: camera_tracking_site
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_rocky_slope_terrain
  kind: test_object
  anchor: slope_base_site
- id: e_variable_friction_patches
  kind: test_object
  anchor: slope_base_site
- id: e_four_wheel_rover
  kind: subject_part
  anchor: rover_spawn_site
- id: e_rover_sensors
  kind: sensor
  anchor: rover_spawn_site
- id: e_summit_finish_gate
  kind: marker
  anchor: slope_summit_site
- id: e_tracking_camera
  kind: camera
  anchor: camera_tracking_site
```

## Subject
The subjects under comparison are two distinct drive control policies for an identical 4-wheel independent-drive all-terrain rover:

1. **Baseline Controller (`c_baseline_open_loop`)**:
   - An open-loop feedforward velocity/torque controller that commands a uniform rotational speed / torque target to all four wheel actuators:
     $$\tau_{cmd, i} = K_p (\omega_{target} - \omega_{i}), \quad \forall i \in \{\text{FL}, \text{FR}, \text{RL}, \text{RR}\}$$
   - Lacks wheel slip sensing, normal force estimation, or chassis tilt feedback.
   - When encountering a low-friction patch ($\mu = 0.3$) or airborne wheel unweighting over a rock, the unloaded wheel spins up uncontrollably, wasting electrical energy and inducing yaw destabilization without increasing climbing thrust.

2. **Challenger Policy (`c_reactive_torque_vectoring`)**:
   - A reactive closed-loop torque-vectoring controller executing three coordinated control actions:
     - **Slip-Ratio Regulation (Traction Control)**: Estimates longitudinal slip $s_i = \frac{\omega_i r - v_x}{\max(\omega_i r, v_x, \epsilon)}$ using chassis longitudinal velocity from IMU and wheel encoders. If $s_i > s_{target} \approx 0.15$, torque is rapidly throttled via proportional-integral feedback to maintain peak friction force.
     - **Normal-Load Proportional Allocation**: Estimates normal load $F_{z, i}$ on each wheel via suspension deflection and IMU gravity projection. Total tractive effort is distributed proportional to instantaneous normal load, channeling dominant torque to the uphill / loaded wheels:
       $$\tau_i = \tau_{total} \cdot \frac{F_{z, i}}{\sum_{j=1}^4 F_{z, j}}$$
     - **Dynamic Anti-Rollover Damping**: When chassis roll rate $|\dot{\phi}|$ or pitch rate $|\dot{\theta}|$ exceeds conservative thresholds ($\dot{\phi} > 0.35\,\text{rad/s}$ or $|\phi| > 25^\circ$), torque is differentially modulated across lateral wheel pairs (vectoring left vs. right) to generate a restorative yaw/roll moment, actively suppressing trip-over dynamics.

```yaml subject
kind: policy
source: given
baseline: c_baseline_open_loop
```

## Scenario
The test scenario evaluates the rover navigating a 15-meter-long, 4.5-meter-wide steep rocky incline. The ramp starts at the floor plane ($z = 0$) and ascends to an elevated summit plateau.

- **Fixed Factors**:
  - Rover physical dimensions, chassis mass, suspension stiffness/damping, motor torque limits ($45\,\text{N}\cdot\text{m}$), maximum run duration ($T = 30.0$ s), control loop frequency ($50\,\text{Hz}$).
- **Varied across evaluations (Sweep)**:
  - Surface friction range: $\mu \in [0.30, 0.80]$ arranged in split-$\mu$ bands (e.g., left track $\mu=0.35$, right track $\mu=0.75$) and transition steps (abrupt drop from $\mu=0.80$ to $\mu=0.30$ mid-climb).
  - Slope inclination angles: $18^\circ$ (moderate steep), $24^\circ$ (severe steep), $30^\circ$ (extreme steep, near friction limit).
  - Procedural rock obstacle seeds: generating randomized boulder sizes ($0.08\,\text{m} - 0.25\,\text{m}$) and placement coordinates.
- **Perturbations for Robustness**:
  - Initial spawn lateral offset ($\Delta y \in [-0.3\,\text{m}, +0.3\,\text{m}]$).
  - Heading misalignment at spawn ($\Delta \psi \in [-5^\circ, +5^\circ]$).
  - Payload mass perturbation ($\pm 15\%$ added to chassis center of mass).

```yaml scenario
kind: sweep
perturbed:
  - friction_coefficient
  - incline_angle
  - rock_obstacle_seed
  - lateral_spawn_offset
```

## Evaluator
The evaluation pipeline runs in native MuJoCo physics coupled to controller evaluation loops:
1. **MuJoCo Multibody Dynamics (`physics`)**: Simulates 3D rigid chassis, 4 suspension rocker linkages with spring-damper joints, 4 continuous revolving wheel geoms, non-smooth unilateral contact dynamics with elliptic Coulomb friction cones (`cone="elliptic"`), contact slip, and rock impacts.
2. **Controller Loop (`controller_baseline` / `controller_torque_vectoring`)**: Evaluates control laws at 50 Hz, receiving state feedback (wheel angular velocities $\omega_i$, linear acceleration, angular velocity, and estimated attitude from IMU) and outputting commanded motor torques $\tau_{cmd, i}$.
3. **Telemetry Acquisition (`telemetry_logger`)**: Captures synchronous 50 Hz records of state vectors, per-wheel slip ratios, contact normal forces $F_{z,i}$, motor mechanical power $P_{i} = \tau_i \cdot \omega_i$, chassis position $(x,y,z)$, and attitude angles (roll $\phi$, pitch $\theta$, yaw $\psi$).

```yaml components
- id: physics
  kind: mujoco
  role: High-fidelity multibody simulation of 4-wheel rover kinematics, suspension dynamics, non-smooth unilateral contacts, Coulomb friction cones, and rock obstacle impacts.
  fidelity: native
- id: controller_baseline
  kind: rule_engine
  role: Open-loop feedforward velocity and torque controller distributing uniform drive commands equally across all 4 wheels without feedback.
  fidelity: native
- id: controller_torque_vectoring
  kind: rule_engine
  role: Reactive closed-loop torque-vectoring controller dynamically adjusting per-wheel motor torque using real-time slip ratio estimation and IMU roll/pitch tilt feedback.
  fidelity: native
- id: telemetry_logger
  kind: rule_engine
  role: High-frequency telemetry acquisition logging wheel slip, motor torques, mechanical power, chassis attitude, trajectory coordinates, and contact normal forces.
  fidelity: native
```

### What this simulation can and cannot tell you.
This simulation provides exact rigid-body multibody dynamics, contact forces, geometric rock interactions, and Coulomb friction limits under defined coefficient regimes. It can rigorously prove whether reactive torque redistribution prevents wheel spin-up, preserves yaw heading on split-$\mu$ transitions, and reduces dynamic rollover caused by unweighted wheels tripping over rocky obstacles. However, it models the ground as rigid terrain geoms with Coulomb contact friction rather than deformable, granular, or compressible soil (Bekker terramechanics). It cannot predict wheel sinkage in deep loose dust, compaction resistance, or tire tread lug shearing at the grain scale.

## Metrics
- **m_rollover_rate** (%): Percentage of evaluation episodes in which the rover experiences a dynamic rollover, defined as chassis tilt exceeding $60^\circ$ relative to the gravity vertical ($|\phi| > 60^\circ$ or $|\theta| > 60^\circ$) or non-wheel rover bodies (chassis, solar deck, mast) making contact with the terrain before reaching the summit.
- **m_climb_efficiency** (%): Net gravitational potential energy gained divided by total electrical/mechanical energy consumed by all 4 wheel drive motors over the episode:
  $$\eta_{climb} = \frac{m_{rover} \cdot g \cdot \max(0, z_{final} - z_{start})}{\int_0^T \sum_{i=1}^4 \max(0, \tau_i(t) \cdot \omega_i(t)) \, dt} \times 100\%$$
- **m_climb_success_rate** (%): Percentage of evaluation runs where the rover successfully traverses the full steep rocky incline and crosses the summit finish gate within the 30.0-second time limit without rolling over or high-centering.
- **m_mean_slip_ratio** (dimensionless): Time-averaged mean longitudinal wheel slip ratio across all four wheels:
  $$\bar{s} = \frac{1}{4 T} \int_0^T \sum_{i=1}^4 \left|\frac{\omega_i(t) r_{eff} - v_x(t)}{\max(\omega_i(t) r_{eff}, v_x(t), 0.05)}\right| dt$$
- **m_ascent_velocity** (m/s): Average longitudinal climb velocity along the slope plane from spawn to summit or failure point: $v_{ascent} = \frac{\Delta s_{plane}}{T_{climb}}$.
- **m_total_energy_consumption** (kJ): Cumulative mechanical work expended by all four drive actuators during the run:
  $$E_{total} = \frac{1}{1000} \int_0^T \sum_{i=1}^4 \max(0, \tau_i(t) \cdot \omega_i(t)) \, dt$$
- **m_max_tilt_angle** (deg): Maximum instantaneous chassis attitude tilt angle relative to the gravity vertical recorded throughout the climb: $\theta_{max} = \max_{t \in [0, T]} \arccos(\mathbf{z}_{body}(t) \cdot \mathbf{z}_{world})$.
- **m_wheel_load_variance** (N^2): Time-averaged variance of vertical normal forces across the active wheels, measuring the uniformity of wheel-ground contact and avoidance of wheel unweighting:
  $$\sigma_{Fz}^2 = \frac{1}{T} \int_0^T \left( \frac{1}{4} \sum_{i=1}^4 (F_{z, i}(t) - \bar{F}_z(t))^2 \right) dt$$

```yaml success_criteria
- id: sc_rollover_rate
  metric: m_rollover_rate
  op: "<="
  value: 5.0
  statement: Reactive torque vectoring must maintain an overall rollover rate at or below 5.0% across all steep rocky terrain evaluations.
- id: sc_climb_efficiency
  metric: m_climb_efficiency
  op: ">="
  value: 25.0
  statement: Reactive torque vectoring must achieve a mean climb mechanical efficiency of at least 25.0% across the variable friction spectrum (0.3 to 0.8).
- id: sc_climb_success
  metric: m_climb_success_rate
  op: ">="
  value: 85.0
  statement: Reactive torque vectoring must attain at least 85.0% summit arrival success rate across steep rocky slopes.
- id: sc_slip_ratio
  metric: m_mean_slip_ratio
  op: "<="
  value: 0.20
  statement: Mean wheel longitudinal slip ratio must remain below 0.20 under reactive torque vectoring, suppressing severe spin-out.
```

## Answer Rule
The experiment operates in `compare` mode to contrast `c_reactive_torque_vectoring` against `c_baseline_open_loop`.

```yaml answer_rule
kind: comparison
primary_metrics:
  - m_rollover_rate
  - m_climb_efficiency
statistic: "Paired two-tailed Wilcoxon signed-rank test and paired Student's t-test evaluated across matched terrain seeds and friction sweeps with significance threshold alpha = 0.01; declaring reactive torque vectoring superior if it achieves statistically significant reduction in m_rollover_rate (relative reduction >= 60% and absolute rate <= 5%) and statistically significant increase in m_climb_efficiency (relative improvement >= 30% and absolute efficiency >= 25%) without degradation in climb success rate."
```

If neither controller satisfies the success criteria, or if reactive torque vectoring fails to demonstrate statistically significant superiority ($p \ge 0.01$), the report will declare the hypothesis unsupported, document the failure modes in detail, and analyze whether suspension geometry or motor torque saturation limits were the constraining bottlenecks.

## Evidence Standard
1. **Sanity Checks**:
   - Zero NaN, infinite values, or solver divergence in generalized coordinates ($q_{pos}$), velocities ($q_{vel}$), or actuator torques.
   - Contact penetration depths between wheel geoms and terrain/rock geoms must remain below 3.0 mm; any run exceeding 8.0 mm penetration indicates numerical contact breakdown and is flagged invalid.
   - Actuator torques must respect the physical motor saturation envelope ($|\tau_i| \le 45.0\,\text{N}\cdot\text{m}$).
   - On a flat reference surface with uniform friction $\mu = 0.8$, baseline open-loop must achieve 100% climb success and near-zero slip, confirming that the vehicle model and baseline tuning are non-defective.
2. **Confirmation**:
   - Validation must execute on 10 fresh, disjoint seeds (`validation: [201...210]`) that were never evaluated during preliminary tuning.
   - Solver tolerance verification: top performing configurations must be re-simulated with a tighter timestep ($dt = 0.001$ s) and RK4 integrator to verify that outcomes do not depend on numerical step artifacts.
3. **Robustness**:
   - Evaluated across a full parametric matrix: 3 slope angles ($18^\circ, 24^\circ, 30^\circ$) × 4 friction regimes ($\mu \in \{0.30, 0.45, 0.65, 0.80\}$ plus split-$\mu$) × 10 terrain obstacle seeds.
   - All primary metrics reported with sample mean, standard deviation, and 95% bootstrap confidence intervals, never isolated single-run values.
4. **Ablation Analysis**:
   - To isolate why torque vectoring prevents rollovers, evaluate three intermediate controller variants:
     1. Baseline open-loop (equal torque).
     2. Slip-only traction control (throttles spinning wheels, but without normal-force redistribution or attitude damping).
     3. Load-proportional distribution without slip throttling.
     4. Full reactive torque vectoring (slip regulation + load allocation + roll/pitch damping).

## Budget & Provenance
The budget accommodates paired rollouts for both controllers across 10 search seeds and 10 validation seeds across multiple friction/slope conditions:
- Search phase: 2 controllers × 10 seeds × 3 slope angles = 60 runs.
- Validation confirmation: 2 controllers × 10 validation seeds × 2 friction profiles = 40 runs.
- Ablation runs: 2 variants × 10 seeds = 20 runs.
- Total simulation runs: 120 runs. At ~3-5 seconds per headless rollout in MuJoCo, total simulation time is under 12 minutes wall-clock.

```yaml budget
max_runs: 120
max_wall_clock_min: 25
max_revision_rounds: 2
```

```yaml seeds
master: 42
search:
  - 101
  - 102
  - 103
  - 104
  - 105
  - 106
  - 107
  - 108
  - 109
  - 110
validation:
  - 201
  - 202
  - 203
  - 204
  - 205
  - 206
  - 207
  - 208
  - 209
  - 210
```

## Deliverables
Prose checklist:
- [x] Comprehensive executive scientific report (`report.md`) with statistical significance results, metric tables, and limitations.
- [x] Complete headless Python reproduction script (`reproduce.py`) executing paired evaluations and computing metrics.
- [x] Interactive standalone HTML5 rollout replay (`interactive_replay.html`) with dual-camera view, scrubbing timeline, and live telemetry HUD.
- [x] Side-by-side comparison video (`baseline_vs_torque_vectoring.mp4`) highlighting split-$\mu$ rock obstacle navigation.
- [x] Summary CSV metrics table (`telemetry_summary.csv`) containing episode-level scores across all runs.
- [x] High-frequency 50 Hz telemetry dataset (`telemetry_timeseries.parquet` or CSV) recording per-wheel states and forces.
- [x] Climb efficiency vs. friction coefficient chart (`climb_efficiency_vs_friction.png`).
- [x] Rollover incidence rate and attitude distribution chart (`rollover_and_attitude_analysis.png`).
- [x] High-resolution torque allocation and slip response trace (`torque_vectoring_behavior.png`).
- [x] MuJoCo 3D MJCF model overlay (`rover_terrain_overlay.xml`) defining the 4-wheel rover and steep rocky slope.

```yaml deliverables
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Executive summary directly answering whether reactive torque vectoring outperforms open-loop control on steep rocky terrain.
    - Comprehensive performance comparison table detailing m_rollover_rate, m_climb_efficiency, m_climb_success_rate, and m_mean_slip_ratio across friction coefficients (0.3 to 0.8).
    - Statistical hypothesis testing section detailing paired t-test / Wilcoxon p-values and 95% confidence intervals.
    - Physical explanation of failure modes (spin-out, lateral trip-over, high-centering) under baseline open-loop control.
    - Explicit discussion of simulation limitations, contact modeling assumptions, and reality transfer considerations.
- id: d_rerun_script
  file: reproduce.py
  type: rerun_script
  required: true
  acceptance:
    - Self-contained headless Python execution script requiring no interactive GUI.
    - Runs paired simulation episodes for both baseline open-loop and reactive torque-vectoring controllers across specified seeds and friction regimes.
    - Computes and prints all defined metrics (m_rollover_rate, m_climb_efficiency, etc.) and generates final telemetry artifacts.
- id: d_interactive_replay
  file: interactive_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone HTML5 interactive rollout viewer using record_rollout_replay with zero external server dependencies.
    - Playback controls with timeline scrubbing, pause, slow-motion (0.25x), and real-time playback.
    - Synchronized telemetry HUD displaying rover pitch/roll attitude, vehicle speed, per-wheel slip ratios, and wheel torque gauges.
    - Dual camera perspective options (third-person tracking chase view and static side-profile slope camera).
- id: d_side_by_side_video
  file: baseline_vs_torque_vectoring.mp4
  type: video
  required: true
  acceptance:
    - Side-by-side synchronized comparison video comparing baseline open-loop (left panel) vs reactive torque-vectoring policy (right panel) navigating a 25-degree rocky slope with split friction (0.3 vs 0.8).
    - On-screen telemetry overlays showing instantaneous wheel torques, slip warnings, and vehicle tilt angles.
    - Clear visual event callouts marking wheel slip onset, rollover trip-over point for baseline, and smooth obstacle negotiation for torque vectoring.
- id: d_telemetry_summary
  file: telemetry_summary.csv
  type: telemetry_table
  required: true
  acceptance:
    - CSV table recording aggregate metrics for every evaluation run: episode_id, controller_type, seed, friction_min, friction_max, slope_incline_deg, rollover_flag, climb_efficiency, climb_success_flag, mean_slip, total_energy_joules, max_tilt_deg.
    - Standardized column headers with physical units declared.
- id: d_high_freq_telemetry
  file: telemetry_timeseries.parquet
  type: telemetry_table
  required: true
  acceptance:
    - 50 Hz time-series telemetry dataset for representative evaluation runs across both controllers.
    - Columns include timestamp, position (x, y, z), linear velocity, Euler angles (roll, pitch, yaw), wheel angular velocities (w_FL, w_FR, w_RL, w_RR), commanded torques (tau_FL, tau_FR, tau_RL, tau_RR), wheel slip ratios (s_FL, s_FR, s_RL, s_RR), and wheel normal forces (Fz_FL, Fz_FR, Fz_RL, Fz_RR).
- id: d_efficiency_vs_friction_chart
  file: climb_efficiency_vs_friction.png
  type: chart
  required: true
  acceptance:
    - High-resolution plot showing climb efficiency (m_climb_efficiency) as a function of terrain friction coefficient (ranging from 0.3 to 0.8) for both baseline and reactive torque vectoring.
    - Error bands representing 95% bootstrap confidence intervals across rock seeds.
    - Annotations marking low-friction slip boundary and open-loop stalling/rollover regime.
- id: d_rollover_attitude_chart
  file: rollover_and_attitude_analysis.png
  type: chart
  required: true
  acceptance:
    - Multi-panel figure displaying rollover incidence rates across incline angles (18°, 24°, 30°) and time-series distribution of chassis roll/pitch tilt angles.
    - Critical stability threshold lines (tip-over threshold at 45° and 60°) highlighted with dashed indicator lines.
- id: d_torque_allocation_trace
  file: torque_vectoring_behavior.png
  type: chart
  required: true
  acceptance:
    - Detailed time-series chart showing reactive controller dynamics during a rock obstacle encounter: showing how wheel slip spike triggers immediate torque reduction and torque re-distribution to high-traction wheels.
    - Direct line labeling and engineering units on all axes.
- id: d_terrain_rover_model
  file: rover_terrain_overlay.xml
  type: model_3d
  required: true
  acceptance:
    - Valid MuJoCo MJCF XML overlay cleanly referencing world.xml without modifying the immutable world.
    - Defines 4-wheel rover with realistic physical mass properties, rocker-bogie or independent suspension joints, rubber tire geoms, and calibrated transmission actuators.
    - Procedural or mesh-based steep rocky incline geometry with variable-friction surface zones ranging from 0.3 to 0.8.
```

## Presentation
1. **Narrative Arc**:
   - *The Challenge*: Show the rover encountering the steep 24° rocky incline with split-friction ($\mu=0.3$ on one flank, $\mu=0.8$ on bedrock).
   - *The Baseline Failure*: Video and telemetry traces illustrate how baseline open-loop control delivers equal torque, causing the low-friction wheels to spin out wildly ($s > 0.8$), yawing the vehicle sideways into a rock and tripping over into a catastrophic rollover.
   - *The Solution in Action*: Interactive replay and telemetry charts demonstrate the reactive torque-vectoring controller throttling the spinning wheel within 40 milliseconds, shifting drive torque to loaded uphill wheels, damping roll rate, and smoothly scaling the rocky incline.
   - *The Statistical Proof*: Multi-seed curves show a persistent efficiency gain across all friction regimes and a dramatic reduction in rollover incidents.
2. **Visual Palette & Typography**:
   - Dark theme dashboard aesthetic: Slate/charcoal background (`#1A1C23`), grid accents (`#2E3440`).
   - High-contrast telemetry signals: Reactive Torque Vectoring in Vivid Cyan (`#00E5FF`), Baseline Open-Loop in Warning Coral (`#FF5252`), Reference thresholds in Amber (`#FFD600`), and Bedrock/Ground data in Crisp White (`#FFFFFF`).
   - Typography: Clean sans-serif (Inter / Helvetica Neue) for figures, monospace (JetBrains Mono) for telemetry code and metric tables.
3. **Camera Plan**:
   - `cam_chase`: Third-person tracking camera mounted 2.5 m behind and 1.2 m above the rover chassis center of mass, maintaining look-at lock to highlight pitch and roll oscillations.
   - `cam_slope_profile`: Orthographic side-view camera framing the entire 15-meter slope, illustrating global climbing progress, trajectory smoothness, and summit arrival.
   - `cam_wheel_contact`: Close-up tracking camera framing the front-right suspension and tire-rock interface to showcase rock clambering and contact deformation.

## Review Rubric
- **Correctness Gates (Hard Blockers)**:
  - Simulation must execute with zero NaNs, infinities, or penetration blow-ups ($>8.0$ mm).
  - The immutable `world.xml` file must remain completely untouched; all assets reside in `rover_terrain_overlay.xml`.
  - Both controllers must be evaluated on strictly identical paired terrain seeds and friction maps.
  - Variable friction range strictly spans $0.30$ to $0.80$ as requested by the user.
  - Rerun script `reproduce.py` must run autonomously and reproduce summary metrics within 5% tolerance.
- **Plan vs. Delivered**:
  - All 10 deliverables must be present with required file types and acceptance criteria met.
  - Any deviations from the plan must be explicitly documented in `deviations.md`.
- **Aesthetic Checks**:
  - Side-by-side video must include clear side-by-side labels, synchronized clock, and readable HUD telemetry (Severity: Major).
  - All charts must feature physical units on both axes, explicit line labels or direct callouts, and minimum 300 DPI resolution (Severity: Minor).
  - Interactive HTML5 replay must scrub cleanly with responsive attitude and torque gauges (Severity: Major).

## Risks
1. **Unrealistic Wheel Grip via Contact Friction Spikes**:
   - *Risk*: MuJoCo pyramidal friction cone approximations can produce unphysical lateral grip or sticky contact artifacts on sharp rock vertices.
   - *Mitigation*: Enforce elliptic Coulomb friction cones (`cone="elliptic"`), set smooth contact solver parameters (`impratio="5"`, `iterations="50"`), and round rock collision geometries.
2. **Actuator Torque Cheating**:
   - *Risk*: The torque-vectoring controller could theoretically prevent rollovers by commanding immense, unphysical torque pulses that overpower gravity.
   - *Mitigation*: Hard physical clamping of actuator torques to continuous rated motor limits ($|\tau| \le 45.0\,\text{N}\cdot\text{m}$) and mechanical power limits in the simulation XML and controller code.
3. **Strawman Baseline Bias**:
   - *Risk*: The baseline open-loop controller might be deliberately tuned with an unviable, excessive speed command to artificially induce rollovers.
   - *Mitigation*: Tune the baseline open-loop controller to the optimal climbing velocity determined on a smooth, uniform-friction incline of the same angle, giving baseline the best possible open-loop chance.
4. **Seed Overfitting**:
   - *Risk*: Torque-vectoring gains could be tuned to fit a specific rock obstacle layout.
   - *Mitigation*: Enforce 10 completely disjoint validation seeds (`seeds.validation: [201...210]`) with randomized lateral spawn offsets and obstacle placements.
