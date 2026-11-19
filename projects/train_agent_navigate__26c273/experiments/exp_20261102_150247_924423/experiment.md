# Experiment: Quadruped Terrain Navigation with Locomotion Stability Optimization

## Question
Can an articulated quadruped agent learn to reliably navigate steep, rugged terraced terrain (ascending a 30° inclined ramp and climbing elevated plateaus up to 9.0 m elevation) while maintaining strict locomotion stability—defined by upright torso posture, zero falls, minimal foot slip, and smooth, energy-efficient gait? What specific reward shaping components are necessary to eliminate incline rollover and slipping compared to naive forward-velocity learning?

A complete answer delivers:
1. A verified, high-stability neural policy (`best_locomotion_policy.pt`) that guides the quadruped from the low-lying start site to elevated plateaus without falling or tumbling.
2. An interactive standalone HTML5 telemetry replay (`interactive_navigation_replay.html`) with scrubbing controls and real-time HUD stability indicators.
3. A side-by-side comparative evaluation and ablation study proving the superiority of stability-regularized locomotion over naive forward-velocity baselines.

```yaml modes
- learn
- compare
- explain
```

## Assumptions
- **a_robot_morphology**: The agent is embodied as a dynamic 12-DoF quadruped robot (mass ~12.0 kg, four 3-joint articulated legs with hip roll, hip pitch, and knee pitch) equipped with foot contact sensors and a torso IMU. *Source:* designer_default. *Impact if wrong:* medium (altering leg count or morphology changes kinematics and control authority, but the stability metrics and evaluation pipeline remain identical).
- **a_terrain_world_geometry**: The rugged terrain is defined by the immutable `world.xml` stage: flat sandy terrain (`floor`), an inclined ramp (`ramp_entry`, tilted ~30°), and tiered rock plateaus (`hill_base` at 3.0 m, `hill_mid` at 6.0 m, `hill_peak` at 9.0 m). *Source:* world_file. *Impact if wrong:* high (any variation in obstacle placement or ramp slope directly impacts traction limits and required gait transitions).
- **a_surface_friction_range**: Reflecting the wet cobblestone and slick stone steps visible in the reference image (`hillside_town.jpg`) alongside the sand/rock terrain in `world.xml`, contact friction varies between $\mu = 0.45$ (slick, damp stone) and $\mu = 0.85$ (dry sand and coarse rock). *Source:* reference. *Impact if wrong:* medium (lower friction increases slip risk; higher friction facilitates climbing).
- **a_navigation_waypoints**: The navigation task is parameterized by progressive waypoints: from `start_site` (0, -5, 0.05) through `ramp_entry` (0, 6, 0.8) to `midpoint_site` (0, 15, 3.1) and toward `peak_site` (0, 20, 9.1). *Source:* world_file. *Impact if wrong:* low (waypoints serve as navigation milestones for progression reward calculation).
- **a_actuator_limits**: The 12 joint actuators possess a maximum torque limit of $35.0\text{ N}\cdot\text{m}$ and a maximum angular velocity of $21.0\text{ rad/s}$, matching standard quadruped robot hardware (e.g., Unitree A1 specifications). *Source:* web_research (Unitree A1 Technical Manual, 2021). *Impact if wrong:* low.
- **a_episode_horizon**: Evaluation episodes run for a maximum horizon of $T = 20.0\text{ s}$ ($1,000$ control steps at $50\text{ Hz}$ / $10,000$ physics steps at $dt = 0.002\text{ s}$), sufficient for a steady walking gait ($0.8 - 1.2\text{ m/s}$) to complete the course. *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
The immutable world (`world.xml`) defines a multi-tiered terrain environment inside a $80 \times 80\text{ m}$ arena:
- Scale: Metric units (meters, kilograms, seconds).
- Gravity: Standard Earth gravity $\mathbf{g} = [0, 0, -9.81]\text{ m/s}^2$.
- Integrator: 4th-order Runge-Kutta (`RK4`), timestep $0.002\text{ s}$ ($500\text{ Hz}$).
- Key structures:
  - `floor`: Sand-textured base plane ($80 \times 80\text{ m}$, $z = 0.0\text{ m}$).
  - `ramp_entry`: Tilted ramp box ($4 \times 6 \times 0.1\text{ m}$, centered at $[0, 6, 0.8]$, quaternion `0.9659 0.2588 0 0` representing a ~30° incline up to `hill_base`).
  - `hill_base`: First plateau box ($12 \times 16 \times 1.5\text{ m}$, top surface at $z = 3.0\text{ m}$).
  - `hill_mid`: Second plateau box ($8 \times 10 \times 1.5\text{ m}$, top surface at $z = 6.0\text{ m}$).
  - `hill_peak`: Summit plateau box ($4 \times 5 \times 1.5\text{ m}$, top surface at $z = 9.0\text{ m}$).

```yaml anchors
- name: start_site
  kind: site
  status: exists
- name: midpoint_site
  kind: site
  status: exists
- name: peak_site
  kind: site
  status: exists
- name: ramp_entry
  kind: geom
  status: exists
- name: hill_base
  kind: geom
  status: exists
```

```yaml overlays
- id: e_quadruped_agent
  kind: subject_part
  anchor: start_site
- id: e_tracking_camera
  kind: camera
  anchor: start_site
- id: e_waypoint_markers
  kind: marker
  anchor: midpoint_site
```

## Subject
The subject is a continuous control policy controlling a 12-DoF quadrupedal robot navigating across the rugged incline terrain.
- **Morphology**: Articulated quadruped robot with base torso ($0.40 \times 0.20 \times 0.12\text{ m}$, mass $6.0\text{ kg}$) and 4 symmetric legs ($1.5\text{ kg}$ per leg, 3 actuated joints: hip abduction/roll $\pm 35^\circ$, hip pitch $[-45^\circ, 60^\circ]$, knee flexion $[-150^\circ, -30^\circ]$), terminating in spherical foot pads ($r = 0.03\text{ m}$) with friction contact geoms.
- **Observation Space (48-dim)**:
  - Torso orientation quaternion $\mathbf{q} \in \mathbb{R}^4$ and projected gravity vector $\mathbf{g}_{body} \in \mathbb{R}^3$.
  - Torso linear velocity $\mathbf{v} \in \mathbb{R}^3$ and angular velocity $\boldsymbol{\omega} \in \mathbb{R}^3$ in body coordinates.
  - Joint angles $(\mathbf{\theta} - \mathbf{\theta}_{nominal}) \in \mathbb{R}^{12}$ and joint velocities $\dot{\mathbf{\theta}} \in \mathbb{R}^{12}$.
  - Previous actions $\mathbf{a}_{t-1} \in \mathbb{R}^{12}$.
  - Foot contact indicators $\mathbf{c}_{feet} \in \{0, 1\}^4$.
  - Relative 3D displacement vector to next target navigation waypoint $\mathbf{d}_{wp} \in \mathbb{R}^3$.
- **Action Space (12-dim)**: Normalized target joint position offsets $\mathbf{a}_t \in [-1, 1]^{12}$, converted to actuator PD torques via $\tau = K_p (\mathbf{\theta}_{target} - \mathbf{\theta}) - K_d \dot{\mathbf{\theta}}$ ($K_p = 55.0\text{ N}\cdot\text{m/rad}$, $K_d = 1.2\text{ N}\cdot\text{m}\cdot\text{s/rad}$).
- **Candidates**:
  - Baseline (`c_baseline`): Naive PPO agent trained solely with forward progress reward $r_t = v_{forward} - 0.001 \|\mathbf{a}\|^2$, lacking posture, slip, or contact stability constraints.
  - Stability-Optimized Policy (`c_stable_ppo`): PPO agent trained with multi-objective stability reward shaping including torso uprightness penalty, foot slip penalty during stance, acceleration jerk penalty, foot clearance incentive, and joint torque efficiency.
  - Robust Invariant Policy (`c_robust_ppo`): Stability policy trained under domain randomization across contact friction ($\mu \in [0.40, 1.05]$), slope inclinations ($\pm 4^\circ$), and mid-course lateral impulse pushes.

```yaml subject
kind: policy
source: searched
baseline: c_baseline
```

## Scenario
The scenario exposes the quadruped agent to the structured rugged ascent course.
- **Fixed Factors**:
  - Terrain layout and geometry defined by `world.xml`.
  - Gravity: $\mathbf{g} = [0, 0, -9.81]\text{ m/s}^2$.
  - Control step: $\Delta t_{ctrl} = 0.02\text{ s}$ ($50\text{ Hz}$, with 10 MuJoCo sub-steps at $dt = 0.002\text{ s}$).
  - Start pose: Position centered at `start_site` $[0, -5, 0.28]\text{ m}$, oriented facing $+y$ (toward `ramp_entry`).
  - Episode termination: Torso contact with ground/ramp (fall), torso height $z < 0.15\text{ m}$, pitch/roll tilt $> 45^\circ$, or timeout at $T = 20.0\text{ s}$.
- **Variable Factors (Nominal distribution)**:
  - Initial heading yaw perturbation $\Delta \psi \sim \mathcal{U}(-8^\circ, +8^\circ)$.
  - Initial joint pose jitter $\Delta \theta_j \sim \mathcal{U}(-0.05, +0.05)\text{ rad}$.
- **Perturbed Factors (Robustness testing)**:
  - Ground contact friction coefficient $\mu \in [0.40, 1.00]$ (simulating slick wet stone to dry rock).
  - External lateral push force impulse $J_{push} \in [5.0, 20.0]\text{ N}\cdot\text{s}$ applied to torso center-of-mass at $t = 5.0\text{ s}$ during ramp ascent.
  - Terrain tilt deviation offset $\pm 3.0^\circ$.

```yaml scenario
kind: distribution
perturbed:
  - surface_friction
  - lateral_push_impulse
  - terrain_tilt_offset
```

## Evaluator
The evaluation pipeline combines high-fidelity physics simulation, reinforcement learning policy training, and automated verification:
1. **MuJoCo Physics Engine (`physics_engine`, native)**: Solves multi-contact rigid body dynamics, frictional impulses at foot contacts, actuator dynamics, and kinematic state propagation at $500\text{ Hz}$ using RK4 integration.
2. **Vectorized RL Training (`rl_trainer`, native)**: Implements continuous Proximal Policy Optimization (PPO) via `agentic_rl` / `AutoMuJoCoEnv` with generalized advantage estimation (GAE $\lambda = 0.95$, discount factor $\gamma = 0.99$, clip ratio $\epsilon = 0.2$). Parallel vectorized rollouts collect trajectory batches of 4,096 transitions per epoch.
3. **Automated Verification Pipeline (`verifier`, native)**: Executes evaluation rollouts across fixed validation seeds, recording per-step kinetic telemetry, computing stability metrics, checking machine-enforced success criteria, and generating replay artifacts.

```yaml components
- id: physics_engine
  kind: mujoco
  role: Simulates continuous 3D multi-contact rigid body dynamics, incline contact friction, and actuator dynamics at 500 Hz.
  fidelity: native
- id: rl_trainer
  kind: rl
  role: Trains continuous actor-critic policy networks with vectorized PPO and stability-regularized reward shaping.
  fidelity: native
- id: verifier
  kind: rule_engine
  role: Executes deterministic validation rollouts, logs high-frequency kinetic telemetry, and evaluates selection criteria.
  fidelity: native
```

### What this simulation can and cannot tell you
This simulation **can** accurately capture rigid multi-body quadruped kinematics, joint torque saturation, contact friction boundaries on 30° inclines, torso pitch and roll dynamics, dynamic gait stability transitions from slope to plateau, mechanical cost of transport, and policy robustness against external push impulses.
This simulation **cannot** model soft-body ground rutting or loose sand displacement (surfaces are treated as rigid friction contacts), fluid hydrodynamic planing across standing water puddles (wet surfaces are abstracted via Coulomb friction reductions), or long-term motor thermal degradation over extended operational duty cycles.

## Metrics
- **m_navigation_completion** (%): Percentage of the total course distance traversed from `start_site` ($y = -5\text{ m}$) through `midpoint_site` ($y = 15\text{ m}$, $z = 3.1\text{ m}$) to `peak_site` ($y = 20\text{ m}$, $z = 9.1\text{ m}$) along the defined waypoint path before episode termination. Data source: telemetry coordinate logging. Aggregated as mean across validation episodes.
- **m_mean_pitch_roll_tilt** (deg): Mean angular deviation $\theta_{tilt} = \arccos(\hat{\mathbf{z}}_{torso} \cdot \hat{\mathbf{z}}_{world})$ between the robot torso local vertical axis and the global vertical axis during active locomotion. Data source: torso orientation quaternion telemetry. Aggregated as trajectory time-average.
- **m_max_pitch_roll_tilt** (deg): Maximum instantaneous tilt angle recorded at any point during an episode. Detects near-tipping events. Data source: torso orientation quaternion telemetry. Aggregated as worst-case max across episodes.
- **m_fall_rate** (%): Percentage of evaluation episodes terminating prematurely due to torso ground contact or tilt exceeding $45^\circ$. Data source: episode termination status.
- **m_mean_foot_slip_speed** (m/s): Mean tangential linear slip velocity of foot contact points during the stance phase (when normal contact force $F_N > 5.0\text{ N}$). Measures foot grip on the incline ramp. Data source: foot contact sensor telemetry.
- **m_root_accel_jerk** (m/s³): Mean root-mean-square norm of the time derivative of torso linear acceleration ($\|\frac{d\mathbf{a}_{torso}}{dt}\|$). Quantifies gait smoothness and structural vibration. Data source: computed from torso IMU acceleration signals.
- **m_cost_of_transport** (dimensionless): Dimensionless Mechanical Cost of Transport defined as $\text{CoT} = \frac{\int \sum_{i=1}^{12} |\tau_i \dot{\theta}_i| dt}{M_{total} \cdot g \cdot d_{progress}}$, where $d_{progress}$ is net forward distance traveled. Measures energetic locomotion efficiency. Data source: actuator torque and joint velocity telemetry.
- **m_course_velocity** (m/s): Average forward progression speed along the navigation heading across non-terminated episode steps. Data source: trajectory position differential.
- **m_stability_score** (dimensionless): Composite stability index normalized in $[0, 1]$, computed as $S = 0.35 \cdot (1 - \min(1, \frac{m\_mean\_pitch\_roll\_tilt}{30^\circ})) + 0.30 \cdot (1 - \min(1, \frac{m\_mean\_foot\_slip\_speed}{0.30})) + 0.20 \cdot (1 - \min(1, \frac{m\_root\_accel\_jerk}{50})) + 0.15 \cdot (1 - \min(1, \frac{m\_cost\_of\_transport}{3.0}))$. Higher is better. Data source: computed from validated metrics.

```yaml success_criteria
- id: sc_nav_completion
  metric: m_navigation_completion
  op: ">="
  value: 90.0
  statement: Navigation completion must reach at least 90.0% of the course to midpoint_site on hill_base.
- id: sc_mean_tilt
  metric: m_mean_pitch_roll_tilt
  op: "<="
  value: 12.0
  statement: Mean torso pitch and roll tilt must not exceed 12.0 degrees during locomotion.
- id: sc_max_tilt
  metric: m_max_pitch_roll_tilt
  op: "<="
  value: 25.0
  statement: Peak instantaneous tilt must remain below 25.0 degrees to prevent rollover.
- id: sc_fall_rate
  metric: m_fall_rate
  op: "=="
  value: 0.0
  statement: Fall rate must be exactly 0.0% across all nominal validation episodes (100% survival).
- id: sc_foot_slip
  metric: m_mean_foot_slip_speed
  op: "<="
  value: 0.15
  statement: Mean foot slip speed during stance phase must not exceed 0.15 m/s on inclined surfaces.
- id: sc_accel_jerk
  metric: m_root_accel_jerk
  op: "<="
  value: 25.0
  statement: Torso acceleration jerk must remain below 25.0 m/s^3 for smooth, non-jerky movement.
- id: sc_cot
  metric: m_cost_of_transport
  op: "<="
  value: 1.8
  statement: Mechanical Cost of Transport must be less than or equal to 1.8.
```

## Answer Rule
The final answer is decided by evaluating the trained candidate policies against the machine-enforced success criteria:
1. **Qualification**: A policy qualifies if and only if it strictly satisfies all seven machine-checked criteria (`sc_nav_completion` through `sc_cot`) across the 10 held-out validation seeds.
2. **Selection**: Among qualified policies, the winning policy is selected via argmax of `m_stability_score`.
3. **Comparison with Baseline**: The winner must demonstrate statistically significant improvements over `c_baseline` in `m_mean_pitch_roll_tilt` ($p < 0.01$ via paired two-sided Wilcoxon signed-rank test across seeds) and a reduction in `m_fall_rate` of at least 80 percentage points.
4. **Negative Result**: If no trained policy satisfies all seven criteria (for example, if incline slip prevents reaching 90% completion or fall rate exceeds 0%), the system outputs the Pareto-optimal checkpoint for diagnostics, accompanied by a failure analysis detailing the limiting constraint (e.g., torque saturation, slip runaway, or rollover) and recommended curriculum refinements.

```yaml answer_rule
kind: learned_policy
primary_metrics:
  - m_navigation_completion
  - m_mean_pitch_roll_tilt
  - m_fall_rate
  - m_stability_score
```

## Evidence Standard
To ensure the answer is fully verified and scientifically sound:
1. **Sanity Checks**:
   - Physics: Zero numerical instability or NaNs in positions, velocities, or contact forces; maximum inter-body penetration depth $< 0.003\text{ m}$; kinetic energy strictly bounded; actuator torque saturation $< 15\%$ of active steps.
   - Learning: Reward curves show monotonic convergence; policy gradient norms remain bounded; no reward hacking (e.g., rapid high-frequency joint oscillation in place, spinning, or skating without foot lift).
   - Agent kinematics: Natural four-beat walk or trot gait phase alternation confirmed via foot contact timing.
2. **Confirmation**:
   - Re-evaluate the selected policy across 10 fresh, unseen validation seeds (`validation: [201, ..., 210]`). All success criteria must hold across the aggregate validation distribution.
3. **Robustness**:
   - Parameter sweeps over surface friction $\mu \in [0.40, 1.00]$ (0.10 increments) and mid-ramp lateral push impulses $J \in [5, 20]\text{ N}\cdot\text{s}$.
   - Results reported as mean survival rates and mean stability scores with 95% bootstrap confidence intervals across 30 repeated trials per condition.
4. **Ablation Study**:
   - Compare four discrete policy configurations across all metrics:
     1. Full Stability Policy (`c_stable_ppo`): Complete reward shaping (upright, slip, jerk, clearance, CoT).
     2. Ablation A (No Posture Regularization): Omits upright orientation penalty.
     3. Ablation B (No Foot Slip Regularization): Omits stance tangential velocity penalty.
     4. Naive Baseline (`c_baseline`): Standard forward-velocity reward only.

## Budget & Provenance
The plan is sized for high sample efficiency using vectorized MuJoCo environments:
- 16 parallel vectorized environments running at $500\text{ Hz}$ physics achieve $> 25,000$ simulation steps per wall-clock second.
- Policy training completes within 250 rollout epochs (~1,000,000 environment steps), requiring ~12 minutes wall-clock time.
- Deterministic evaluation sweeps (10 validation seeds $\times$ 3 candidates $\times$ 20 s episode horizon) take ~2 minutes.
- If wall-clock time exceeds budget, reduce training epochs from 250 to 180 and cut robustness sweep friction increments from 7 points to 4 points. Do not cut validation seeds or core stability criteria.

```yaml budget
max_runs: 450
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
The experiment produces the following deliverables:
- **d_best_policy** (`best_locomotion_policy.pt`): Trained PyTorch actor-critic network weights achieving the highest stability score.
- **d_nav_replay** (`interactive_navigation_replay.html`): Interactive HTML5 video replay with playback scrubber, multi-angle camera view, and real-time HUD telemetry.
- **d_eval_video** (`terrain_navigation_showcase.mp4`): High-definition video showing quadruped navigating the ramp and plateaus, featuring side-by-side comparison with the baseline.
- **d_stability_chart** (`locomotion_stability_analysis.png`): Annotated chart comparing pitch/roll tilt, foot slip, and jerk across candidates and ablations.
- **d_telemetry** (`evaluation_telemetry.csv`): Per-step time-series data across validation runs (position, tilt, joint torques, foot forces, slip velocity).
- **d_report** (`report.md`): Final synthesis report detailing executive findings, quantitative comparison tables, ablation insights, and physical validity limits.
- **d_rerun_script** (`rerun.py`): Standalone Python reproduction script that executes evaluation rollouts with the trained policy and validates success criteria.

```yaml deliverables
- id: d_best_policy
  file: best_locomotion_policy.pt
  type: policy
  required: true
  acceptance:
    - Trained PyTorch neural network checkpoint loadable via standard torch.load.
    - Accepts 48-dimensional observation tensors and outputs 12-dimensional joint position target actions.
    - Satisfies all 7 machine-checked success criteria sc_nav_completion through sc_cot on validation seeds.
- id: d_nav_replay
  file: interactive_navigation_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone HTML5 file viewable directly in browser with no web server requirement.
    - Interactive playback scrubber allowing frame-by-frame inspection of ramp ascent and foot placement.
    - Live HUD overlay displaying instantaneous torso pitch/roll tilt, foot contact status, speed, and CoT.
- id: d_eval_video
  file: terrain_navigation_showcase.mp4
  type: video
  required: true
  acceptance:
    - 1080p MP4 video (H.264, 30fps) showing quadruped traversing start_site, ramp_entry, and hill_base.
    - Includes split-screen or side-by-side visual comparison between c_baseline (tumbling/slipping) and c_stable_ppo (stable ascent).
    - Slow-motion segment (0.5x speed) highlighting foot traction and stability during the 30-degree ramp transition.
- id: d_stability_chart
  file: locomotion_stability_analysis.png
  type: chart
  required: true
  acceptance:
    - Multi-panel publication-grade PNG chart with clearly labeled physical units and threshold indicator lines.
    - Panel A displays torso pitch and roll tilt over time for baseline vs stabilized policies.
    - Panel B displays stance-phase foot tangential slip velocities across the 30-degree incline.
    - Panel C displays ablation comparison bars for stability score, jerk, and CoT with 95% confidence intervals.
- id: d_telemetry
  file: evaluation_telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - Structured CSV file logging per-step kinematic and dynamic signals across 10 validation episodes.
    - Contains columns for time_sec, x, y, z, roll_deg, pitch_deg, yaw_deg, v_forward, slip_speed_fl, slip_speed_fr, slip_speed_rl, slip_speed_rr, torque_norm, cot.
    - Contains no missing values or NaNs.
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Markdown report leading with the executive answer and core findings.
    - Contains structured comparative performance table across all primary and secondary metrics.
    - Includes ablation analysis explaining why stability reward shaping prevents incline failure.
    - Contains the verbatim 'What this simulation can and cannot tell you' limitations section.
- id: d_rerun_script
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Standalone executable Python script that loads best_locomotion_policy.pt and executes validation rollouts.
    - Evaluates policy against world.xml and asserts compliance with all success criteria.
    - Outputs summary metrics table to console upon execution.
```

## Presentation
The deliverables tell a clear visual and empirical story structured in five acts:
1. **The Challenge**: Establishing shot showing the steep 30° ramp and terraced stone heights in `world.xml`, mirroring the dramatic uphill path in the reference image `hillside_town.jpg`.
2. **The Naive Failure**: Side-by-side video demonstrating how the naive baseline policy (`c_baseline`) attempts to dash up the incline, suffers foot slippage, pitches backward, and tumbles off the ramp.
3. **The Stabilized Solution**: Showcase of `c_stable_ppo` executing a rhythmic, balanced trot gait with active pitch compensation, clean foot clearance, and zero slip on the ramp.
4. **Quantitative Proof**: Clean, color-coded telemetry charts and interactive replay highlighting upright posture maintenance ($< 10^\circ$ tilt), stance foot grip, and low energy expenditure.
5. **Ablation Insight**: Bar charts clearly attributing stability gains to specific reward components (posture penalty preventing pitch rollover, slip penalty securing traction).

- **Visual Palette**: Warm earth tones inspired by the Mediterranean stone architecture of `hillside_town.jpg`:
  - Terracotta Red (`#C0392B`) for failure/baseline traces and alert thresholds.
  - Slate Blue (`#2C3E50`) for terrain boundaries and secondary metrics.
  - Olive Green (`#27AE60`) for successful stabilized policy traces and satisfied criteria.
  - Warm Sand (`#F39C12`) for target waypoints and trajectory paths.
- **Camera Plan**:
  - Shot 1 (Tracking Medium): Side-quarter tracking camera locked to torso position, capturing leg extension and foot placement during ramp ascent.
  - Shot 2 (Wide Incline): Fixed side elevation view of `ramp_entry` capturing the 30° transition from ground to plateau.
  - Shot 3 (Top-down Overview): High-angle view highlighting straight-line trajectory tracking toward `midpoint_site`.

## Review Rubric
- **Correctness Gates** (hard blockers):
  - MuJoCo simulation executes with zero NaNs, blowups, or excessive penetrations ($> 3\text{ mm}$).
  - `best_locomotion_policy.pt` loads properly and achieves $100\%$ survival (`m_fall_rate == 0.0%`) on nominal validation seeds.
  - `m_navigation_completion >= 90.0%` verified on held-out seeds.
  - `rerun.py` runs end-to-end without unhandled exceptions.
- **Plan vs Delivered**:
  - Every deliverable file (`d_best_policy` through `d_rerun_script`) present and checked against acceptance criteria.
  - Any deviations from the plan logged and justified in `deviations.md`.
- **Aesthetic Checks**:
  - Video resolution 1080p with smooth 30fps playback and clear side-by-side annotations (Blocker).
  - Charts have legible labels, physical units on all axes, and clear threshold indicators (Major).
  - Interactive replay loads seamlessly in modern web browsers without console errors (Major).

## Risks
1. **Exploitative Gait Behaviors**: The agent could discover degenerate gaits (such as dragging the knees or bouncing on shanks) that technically satisfy forward velocity while violating biological plausibility. *Mitigation:* Explicit contact penalties on all non-foot geoms, joint velocity smoothing regularizers, and immediate episode termination upon torso contact.
2. **Incline Traction Slippage**: Low friction on the 30° ramp could cause uncontrolled backward sliding during stance phase. *Mitigation:* Explicit stance slip velocity penalty ($m\_mean\_foot\_slip\_speed$) and domain randomization over surface friction $\mu \in [0.40, 1.05]$.
3. **Reward Hacking via Stalling**: To avoid tilt penalties or slip, the policy might learn to stand still at `start_site`. *Mitigation:* Waypoint progression reward tied to forward progress toward `midpoint_site`, combined with a minimum course completion threshold of $90.0\%$.
4. **Seed Overfitting**: Policy might perform well on training seeds but fail when initial heading or terrain friction varies. *Mitigation:* Strict validation on 10 disjoint validation seeds (`201` to `210`) with randomized heading perturbations ($\pm 8^\circ$).
