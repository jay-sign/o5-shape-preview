# Experiment: Robust Quadruped Locomotion and Stability Optimization on Wet Rugged Hillside Terrain

## Question
Can a continuous quadrupedal locomotion policy trained via reinforcement learning successfully navigate the steep multi-tiered rock and stepped terrain of `world.xml` (from `start_site` across the 30-degree `ramp_entry`, past `midpoint_site` on `hill_base`, and ascending to `peak_site` on `hill_peak`) while optimizing torso stability and minimizing stance-phase foot slippage under wet, low-friction conditions inspired by the hillside town reference?

A good answer identifies the Pareto-optimal locomotion policy from candidate reward and curriculum formulations, demonstrating superior torso attitude stability (pitch/roll variance), reduced foot slip velocity, and reliable mission completion across held-out validation seeds and environmental friction sweeps.

```yaml modes
- learn
- find_best
```

## Assumptions
- **a_robot_morphology**: The locomotion agent is an agile 12-DoF quadruped robot (total mass ~12.5 kg, nominal standing height 0.38 m, four symmetrical 3-joint legs with hip roll, hip pitch, and knee pitch actuators). *Source:* designer_default. *Impact if wrong:* high. A quadruped is the canonical embodiment for rough-terrain slope navigation; changing to a biped would alter contact stability limits and reward balancing.
- **a_surface_friction**: Ground friction varies between $\mu = 0.35$ (simulating wet, rain-slicked cobblestones and water puddles as depicted in `hillside_town.jpg`) and $\mu = 0.90$ (dry rock and sand surfaces present in `world.xml`). *Source:* reference. *Impact if wrong:* medium. If real friction is significantly lower ($\mu < 0.25$), passive footwear modifications or micro-spines would be required.
- **a_navigation_objective**: Mission success prioritizes steady, slip-resistant ascent over sprinting speed; acceptable forward velocity during slope climbing is between 0.35 m/s and 0.75 m/s. *Source:* designer_default. *Impact if wrong:* low.
- **a_staircase_transitions**: The vertical 3.0 m elevation jumps between `hill_base` (z=3.0 m), `hill_mid` (z=6.0 m), and `hill_peak` (z=9.0 m) represent coarse macro-terrain that requires stepped terrace stairways (0.18 m riser steps) added as overlays to be physically traversable by a 12 kg quadruped. *Source:* reference. *Impact if wrong:* high. Without stepped transitions, vertical wall cliffs exceeding 1.5 m cannot be scaled by walking gaits.
- **a_control_frequency**: The simulation executes at MuJoCo timestep $\Delta t = 0.002$ s with an RL policy control decimation of 5 steps, yielding a 100 Hz action update frequency. *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
Analysis of `world.xml`:
- Scale: Metric (distances in meters, masses in kilograms).
- Gravity: Native standard Earth gravity $\vec{g} = [0, 0, -9.81]\text{ m/s}^2$.
- Numerical Options: RK4 integrator with a base timestep of 0.002 s.
- Existing Geometries & Bodies:
  - `floor`: Plane of size $80 \times 80 \times 0.1$ m with `sand_mat` surface.
  - `ramp_entry`: Box geom of size $4 \times 6 \times 0.1$ m at pos `[0, 6, 0.8]` with quaternion `[0.9659, 0.2588, 0, 0]`, creating a 30-degree upward incline bridging the ground floor to the base plateau.
  - `hill_base`: Box geom of size $12 \times 16 \times 1.5$ m at pos `[0, 15, 1.5]`, creating an elevated terrace at $z = 3.0$ m.
  - `hill_mid`: Box geom of size $8 \times 10 \times 1.5$ m at pos `[0, 18, 4.5]`, elevating to $z = 6.0$ m.
  - `hill_peak`: Box geom of size $4 \times 5 \times 1.5$ m at pos `[0, 20, 7.5]`, elevating to the summit terrace at $z = 9.0$ m.
- Named Sites in `world.xml`:
  - `start_site`: Located at `[0, -5, 0.05]` m (starting staging point on ground floor).
  - `midpoint_site`: Located at `[0, 15, 3.1]` m (navigational checkpoint on `hill_base`).
  - `peak_site`: Located at `[0, 20, 9.1]` m (final summit destination on `hill_peak`).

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
- name: ramp_entry_site
  kind: site
  status: create_as_overlay
- name: stair_base_to_mid_site
  kind: site
  status: create_as_overlay
- name: stair_mid_to_peak_site
  kind: site
  status: create_as_overlay
- name: wet_cobble_zone_site
  kind: region
  status: create_as_overlay
- name: camera_overview_site
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_quadruped_agent
  kind: subject_part
  anchor: start_site
- id: e_stair_terrace_1
  kind: other
  anchor: stair_base_to_mid_site
- id: e_stair_terrace_2
  kind: other
  anchor: stair_mid_to_peak_site
- id: e_wet_cobblestones
  kind: test_object
  anchor: wet_cobble_zone_site
- id: e_tracking_cam
  kind: camera
  anchor: camera_overview_site
- id: e_waypoint_markers
  kind: marker
  anchor: midpoint_site
```

## Subject
The subject is a continuous neural network locomotion policy $\pi_\theta(a|s)$ mapping proprioceptive sensory observations $s_t \in \mathbb{R}^{48}$ (joint positions, joint velocities, base IMU angular velocity, projected gravity vector, previous actions, and waypoint heading vector) to target joint PD position setpoints $a_t \in \mathbb{R}^{12}$.

### Seed Candidates and Search Space
We train and evaluate four distinct policy formulations representing different strategy regimes:
1. **`c_naive_locomotion` (Baseline):** Standard reward maximizing linear forward velocity $v_y$ towards the summit and penalizing large joint torques ($\mathcal{R} = v_{\text{target}} - 0.005 \|\tau\|^2$). Lacks torso orientation or foot slip penalties.
2. **`c_tilt_regularized`:** Extends the baseline by adding an exponential torso orientation penalty $\exp(-12.0 \|\theta_{\text{tilt}}\|^2)$ and base angular velocity damping, stabilizing torso pitch and roll.
3. **`c_slip_regularized`:** Incorporates contact-phase foot slip velocity penalties $\sum_{i \in \text{feet}} c_i \|v_{i,\text{tangential}}\|^2$ and impact jerk minimization, designed specifically for low-friction surfaces.
4. **`c_full_stability` (Candidate Best):** Joint multi-objective formulation combining progress, torso attitude preservation, foot slip suppression, contact force smoothness, and energy efficiency, trained with an adaptive terrain curriculum.

```yaml subject
kind: policy
source: searched
baseline: c_naive_locomotion
```

## Scenario
The agent must navigate from rest at `start_site` ($y = -5$ m, $z = 0.05$ m), ascend the 30-degree entrance ramp (`ramp_entry`), traverse the `hill_base` plateau through `midpoint_site` ($y = 15$ m, $z = 3.1$ m), negotiate the stepped cobblestone terraces, and reach `peak_site` ($y = 20$ m, $z = 9.1$ m) within an episode timeout of 60 seconds (6,000 physics steps).

### Environmental Variations and Perturbations
- **Ground Friction ($\mu$):** Evaluated over a continuous distribution $\mu \in [0.35, 0.95]$. The wet cobblestone zone (`wet_cobble_zone_site`) introduces localized low-friction patches ($\mu = 0.40$).
- **Payload Disturbance:** Robot torso mass is perturbed by $\pm 15\%$ ($12.5 \pm 1.8$ kg) to verify payload robustness.
- **External Force Impulses:** Random lateral force pulses (magnitude 20 N to 35 N, duration 0.2 s) applied to the torso during slope ascent to test dynamic balance recovery.
- **Held-Out Scenarios:** Policies are evaluated on wet surface friction ($\mu = 0.38$) with randomized step height unevenness ($\pm 0.03$ m) that was never seen during unperturbed flat training.

```yaml scenario
kind: distribution
perturbed:
  - ground_friction
  - payload_mass
  - lateral_impulse
```

## Evaluator
The evaluation pipeline couples native MuJoCo physics simulation with a vectorized reinforcement learning execution environment and a high-resolution telemetry analyzer.

```yaml components
- id: physics
  kind: mujoco
  role: Simulates 3D rigid-body multibody dynamics, contact forces, friction cone transitions, and joint actuator limits
  fidelity: native
- id: rl_engine
  kind: rl
  role: Executes vectorized continuous policy rollouts (AutoMuJoCoEnv / RLTask) with observation normalization and action filtering
  fidelity: native
- id: stability_evaluator
  kind: rule_engine
  role: Ingests 100 Hz simulation telemetry to compute torso orientation variance, stance slip velocities, mechanical work, and mission milestones
  fidelity: native
```

### Component Data Exchange
1. At each decision step ($100$ Hz), `physics` passes state telemetry (joint angles $q$, velocities $\dot{q}$, torso IMU orientation, contact force vectors $F_c$) to `rl_engine`.
2. `rl_engine` computes policy action $a_t \in \mathbb{R}^{12}$, converted via low-level PD controller into actuator torques $\tau = K_p (q_{\text{des}} - q) - K_d \dot{q}$, delivered to `physics` at $500$ Hz.
3. `stability_evaluator` aggregates time-series logs from every episode to calculate summary metrics, check termination conditions (fall detection: torso height $< 0.18$ m or tilt $> 45^\circ$), and record milestone crossings.

### What this simulation can and cannot tell you.
The simulation provides accurate multi-body rigid dynamics, contact normals, Coulomb friction transitions, and actuator torque limits for quadrupedal locomotion on multi-tier terrain. It can reliably identify differences in torso tilt stability, foot slippage on slick surfaces, and energy consumption across policy designs. It cannot model hydraulic fluid splashing from puddles, loose gravel dislodgement underfoot, or structural stone degradation, as MuJoCo treats all geom contacts as non-deformable rigid bodies with parameterized friction coefficients.

## Metrics
- **m_success_rate** (%): Percentage of evaluation episodes in which the quadruped successfully reaches within $0.5$ m of `peak_site` without falling or exceeding the 60-second time limit. Data source: episode stats. Computed as $100 \times \frac{N_{\text{success}}}{N_{\text{total}}}$.
- **m_torso_instability** (rad): Root-mean-square angular deviation of the torso normal vector from the world gravity vector during locomotion, averaged across the episode duration. Data source: computed from base IMU telemetry. Lower is more stable.
- **m_angular_jerk** (rad/s^2): Mean rate of change of torso angular acceleration, quantifying high-frequency trembling or sudden violent tilt corrections. Data source: computed from IMU gyroscope second derivative.
- **m_foot_slip_velocity** (m/s): Mean tangential slip velocity of the foot contact points relative to the ground during active stance phases ($F_{\text{normal}} > 10$ N). Data source: contact telemetry. Lower indicates firmer traction.
- **m_cost_of_transport** (dimensionless): Specific mechanical Cost of Transport (CoT), defined as $CoT = \frac{\int \sum_{i=1}^{12} |\tau_i \dot{q}_i| dt}{m_{\text{robot}} \cdot g \cdot d_{\text{traveled}}}$. Data source: computed from actuator work telemetry.
- **m_summit_ascent_time** (s): Time elapsed from episode start until the robot center of mass enters the `peak_site` radius ($r \le 0.5$ m). Data source: episode stats.
- **m_fall_rate** (%): Percentage of rollouts terminating prematurely due to fatal falls (torso height dropping below $0.18$ m or pitch/roll exceeding $0.785$ rad). Data source: episode stats.

```yaml success_criteria
- id: sc_success_rate
  metric: m_success_rate
  op: ">="
  value: 85.0
  statement: Policy achieves at least 85.0% summit navigation success rate across held-out validation seeds.
- id: sc_torso_instability
  metric: m_torso_instability
  op: "<="
  value: 0.12
  statement: Torso angular instability remains at or below 0.12 rad during rugged terrain traversal.
- id: sc_foot_slip
  metric: m_foot_slip_velocity
  op: "<="
  value: 0.15
  statement: Stance-phase foot slip velocity does not exceed 0.15 m/s even on low-friction wet cobblestone surfaces.
- id: sc_cost_of_transport
  metric: m_cost_of_transport
  op: "<="
  value: 2.50
  statement: Locomotion energy efficiency achieves a Cost of Transport of 2.50 or lower.
```

## Answer Rule
The optimal policy is selected via multi-objective Pareto optimization (`pareto_pick`) over primary metrics:
1. High mission success rate (`m_success_rate`).
2. Low torso instability (`m_torso_instability`).
3. Low foot slip velocity (`m_foot_slip_velocity`).
4. Low cost of transport (`m_cost_of_transport`).

### Selection Protocol
1. **Hard Gate:** Any policy candidate failing to achieve $\ge 85\%$ success rate or exhibiting a fall rate $> 10\%$ is disqualified.
2. **Pareto Dominance:** Among candidates meeting the hard gate, the winning policy must Pareto-dominate the baseline `c_naive_locomotion` by at least a $30\%$ reduction in `m_torso_instability` and a $25\%$ reduction in `m_foot_slip_velocity`.
3. **Negative Result Fallback:** If no policy satisfies the hard success gate ($m\_success\_rate \ge 85\%$), the report will declare the rugged ascent infeasible under the current actuator torque constraints and stepped terrace geometries, report the maximum elevation attained, and specify required morphology adjustments (e.g., foot friction material or higher knee torque limits).

```yaml answer_rule
kind: pareto_pick
primary_metrics:
  - m_success_rate
  - m_torso_instability
  - m_foot_slip_velocity
  - m_cost_of_transport
```

## Evidence Standard
1. **Sanity Checks:**
   - Multibody solver penetration depth must remain $< 5$ mm across all geom contacts throughout all rollouts.
   - Total mechanical energy and joint accelerations must not exhibit NaN, Inf, or exponential numerical divergence.
   - Actuator torque saturation limit ($33.5$ N$\cdot$m) must not exceed $95\%$ continuous utilization to prevent simulated motor burn-out.
2. **Confirmation:**
   - The selected optimal policy is evaluated across 5 strictly independent, held-out validation seeds ($[201, 202, 203, 204, 205]$) with randomized initial yaw heading ($\pm 15^\circ$) and initial standing posture offsets.
   - The primary metrics must satisfy all success criteria across the validation set.
3. **Robustness Testing:**
   - Ground friction sweep across 7 discrete levels: $\mu \in [0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95]$.
   - Report success rate, stability, and slip velocity with $95\%$ Wilson score confidence intervals over at least 50 test episodes per level.
4. **Ablation Analysis:**
   - Systematic ablation isolating the contribution of each reward component:
     - Baseline (progress only) vs.
     - Progress + Torso Orientation Penalty vs.
     - Progress + Foot Slip Regularization vs.
     - Full Stability Formulation.

## Budget & Provenance
The experiment requires 600 total simulation episodes across training checkpoint evaluation, validation confirmation, and friction robustness sweeps. Vectorized rollouts running at 100 Hz simulation rate ensure execution completes within 45 minutes on modern multi-core workstations.

If time constraints are encountered, the Worker must reduce the friction sweep granularity from 7 levels to 4 levels ($\mu \in [0.35, 0.55, 0.75, 0.95]$) while preserving all validation seeds and sanity checks.

```yaml budget
max_runs: 600
max_wall_clock_min: 45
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
validation:
  - 201
  - 202
  - 203
  - 204
  - 205
```

## Deliverables
The experiment outputs a comprehensive suite of deliverables documenting locomotion performance, stability analytics, interactive visual inspection, and reproducible execution:

```yaml deliverables
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Contains executive summary stating whether the stability-optimized policy meets all success criteria
    - Includes a structured comparison table contrasting candidate policies against baseline across all 7 defined metrics
    - Includes detailed friction robustness sweep and ablation analysis sections
    - Contains the mandatory limitations paragraph describing simulation fidelity boundaries
- id: d_rerun
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Executes deterministic rollout of the optimal policy from start_site to peak_site using validation seed 201
    - Computes and prints m_success_rate, m_torso_instability, and m_foot_slip_velocity to standard output
    - Requires no external parameters or interactive prompts
- id: d_replay_hud
  file: interactive_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone interactive HTML5 video replay viewer with timeline scrubbing and speed controls
    - Displays synchronized HUD telemetry overlays showing real-time torso pitch/roll, foot slip speed, and contact state
    - Highlights critical terrain transitions including ramp entry and terrace ascent
- id: d_video_tracking
  file: summit_ascent_tracking.mp4
  type: video
  required: true
  acceptance:
    - Full 1080p 60fps tracking camera video showing quadruped navigating from start_site to peak_site
    - Contains slow-motion replay (0.5x speed) during 30-degree ramp climb and wet cobblestone traversal
    - Includes visual HUD indicators for checkpoint acquisition and stability status
- id: d_chart_stability
  file: stability_vs_friction.png
  type: chart
  required: true
  acceptance:
    - Compares m_torso_instability and m_foot_slip_velocity across friction levels from 0.35 to 0.95
    - Displays error bands representing 95% confidence intervals across evaluation seeds
    - Features labeled SI units (rad, m/s) and explicit threshold line at m_torso_instability = 0.12 rad
- id: d_chart_pareto
  file: pareto_tradeoff.png
  type: chart
  required: true
  acceptance:
    - 2D scatter plot showing candidate policies on Success Rate (%) vs Torso Instability (rad) axes
    - Highlights the Pareto frontier and clearly marks the selected optimal policy
- id: d_telemetry_table
  file: locomotion_telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - Contains 50 Hz time-series data for a full summit ascent rollout
    - Includes columns time_s, pos_x, pos_y, pos_z, pitch_deg, roll_deg, slip_vel_m_s, power_w, contact_fl, contact_fr, contact_rl, contact_rr
- id: d_policy_weights
  file: optimal_policy.pt
  type: policy
  required: true
  acceptance:
    - PyTorch serialized neural network actor weights
    - Evaluatable with standard observation input dimension 48 and action output dimension 12
```

## Presentation
The deliverables tell a cohesive narrative tracing the quadruped's progression from baseline instability to robust, graceful mountain navigation:
1. **Context & Motivation:** Visual juxtaposition of the picturesque wet cobblestone streets of `hillside_town.jpg` with the simulated stepped terrain of `world.xml`, establishing why locomotion stability and slip resistance are critical.
2. **Baseline Breakdown:** Video footage demonstrating the failure modes of the naive baseline (`c_naive_locomotion`)—high-frequency foot slipping on slick surfaces, excessive torso pitching on the 30-degree ramp, and eventual backward roll tipping.
3. **Optimized Policy Performance:** Side-by-side video and HUD telemetry illustrating how the stability-regularized policy maintains a level torso orientation, adapts foot placement cadence to low friction, and securely reaches the summit.
4. **Visual Aesthetics & Palette:**
   - Dominant colors inspired by `hillside_town.jpg`: Slate Blue (`#2B4C7E`), Warm Terracotta (`#C2593F`), Wet Cobblestone Charcoal (`#2E3440`), Alpine Pine (`#3B5F43`), and Warning Amber (`#D08770`).
   - Clean, publication-grade typography with direct curve labels instead of crowded legends.
   - Smooth camera tracking offset `[-2.5, -3.5, 1.8]` relative to the robot root, providing an unobstructed view of foot-ground contact.

## Review Rubric
- **Correctness Gates (Hard Blockers):**
  - Physics validity: No NaN, Inf, or unphysical joint accelerations in telemetry; maximum contact penetration $< 5$ mm.
  - Realistic gait mechanics: Policy does not exploit simulation bugs (e.g., ground-skating, flight-phase shuffling, or continuous foot dragging); swing-phase foot clearance $> 2.5$ cm.
  - Reproducibility: `rerun.py` executes cleanly and reproduces documented validation metrics within $\pm 2\%$.
- **Plan vs Delivered:**
  - All 8 deliverables produced and validated against acceptance criteria.
  - Success criteria evaluated strictly on held-out validation seeds ($[201, 202, 203, 204, 205]$).
  - Any deviations from the plan documented in `deviations.md`.
- **Aesthetic Quality:**
  - Video and HTML5 interactive replay render without clipping or camera shaking (major).
  - Charts include clear SI units, descriptive titles, direct threshold markers, and readable fonts (major).
  - Telemetry CSV contains cleanly formatted numeric values with standard headers (blocker).

## Risks
1. *Risk:* Ground-skating / Shuffle Exploit—The RL agent discovers that vibrating feet at high frequency minimizes fall risk while exploiting MuJoCo's soft contact compliance.
   *Mitigation:* Implement strict stance-phase slip velocity penalty ($m\_foot\_slip\_velocity \le 0.15$ m/s), foot clearance reward during swing phase, and joint acceleration regularization.
2. *Risk:* Friction Overfitting—Policy learns to ascend steep slopes assuming high friction ($\mu = 0.9$), failing catastrophically when encountering wet cobblestones ($\mu = 0.4$).
   *Mitigation:* Train with continuous domain randomization across $\mu \in [0.35, 1.0]$ and hold out fixed low-friction ($\mu = 0.40$) environments for validation testing.
3. *Risk:* Backward Pitch Rollover on Ramp—The 30-degree incline of `ramp_entry` shifts the robot's center of mass rearward, inducing wheelie-like backward flips.
   *Mitigation:* Include projected gravity vector in observation space and apply exponential penalty on pitch angle deviation relative to terrain surface normal.
4. *Risk:* Stepped Terrace Collision—Foot toes catching on the vertical riser edges of the stepped terraces.
   *Mitigation:* Reward clearance height during forward leg swing and penalize horizontal contact forces on non-sole leg geoms.
