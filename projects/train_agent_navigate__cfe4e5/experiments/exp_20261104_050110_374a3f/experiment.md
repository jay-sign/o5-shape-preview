# Experiment: Rugged Terrain Locomotion Stability Optimization

## Question
Can a continuous reinforcement learning policy train a quadrupedal agent to navigate rugged tiered hillside terrain—ascending a 30-degree ramp from base level to an elevated summit at 9.1 m altitude—while maximizing locomotion stability (minimizing pitch/roll oscillations, acceleration jitter, and foot slippage)?

A complete answer will:
1. Deliver a trained, verified continuous policy checkpoint (`quadruped_terrain_policy.pt`).
2. Demonstrate an ascent success rate $\ge 80.0\%$ from `start_site` across `midpoint_site` to `peak_site`.
3. Provide comparative empirical evidence against an unregularized velocity-maximizing baseline, quantifying stability gains via multi-axis telemetry.
4. Validate robustness under friction drops (simulating wet cobblestone / sand conditions) and lateral push perturbations.
5. Provide video recordings, an interactive HTML5 rollout replay with telemetry HUD, and an executive report detailing policy convergence and limitations.

```yaml modes
- learn
- find_best
```

## Assumptions
- **a_quadruped_morphology**: The navigating subject is a 12-DOF quadruped robot (scaled to 12 kg, 0.5 m torso length, four 3-joint legs with hip abduction/adduction, hip flexion, and knee flexion) suited for rugged step and ramp traversal. *Source:* designer_default. *Impact if wrong:* high. A biped or wheeled robot would require distinct joint ranges and gait dynamics.
- **a_terrain_geometry_fidelity**: The geometric box obstacles in `world.xml` (`ramp_entry` inclined at ~30 deg, `hill_base` at 3.0 m, `hill_mid` at 6.0 m, and `hill_peak` at 9.0 m elevation) accurately capture the tiered hillside landscape shown in the hillside town reference image. *Source:* world_file. *Impact if wrong:* low.
- **a_surface_friction**: The nominal sand and rock materials have a contact friction coefficient of $\mu = 0.8$, with wet/slippery perturbation tests dropping to $\mu = 0.4$ based on wet stone traction data. *Source:* web_research (standard robotics benchmark constants for dry rock vs. wet cobblestone). *Impact if wrong:* medium.
- **a_control_frequency**: The simulation integrates at 500 Hz (timestep $dt = 0.002$ s, RK4) and the RL policy acts at 50 Hz (decimation of 10 simulation steps per control action). *Source:* designer_default. *Impact if wrong:* low.
- **a_navigation_target**: Navigation success is defined as arriving within a 1.5 m Euclidean radius of `peak_site` (pos="0 20 9.1") with an upright torso within an episode timeout of 30.0 seconds (1500 control steps). *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
The immutable environment is defined in `world.xml`. It models a rugged, ascending hillside setting:
- Global settings: RK4 integrator, timestep $dt = 0.002$ s, gravity vector `[0, 0, -9.81]` m/s$^2$.
- Ground surface: Plane `floor` spanning 80 m $\times$ 80 m with `sand_mat` material.
- Incline ramp: `ramp_entry` (size 4 m $\times$ 6 m $\times$ 0.1 m, pos `[0, 6, 0.8]`, quat `[0.9659, 0.2588, 0, 0]`) providing a 30-degree ramp transition from the ground plane to the first terrace plateau.
- Terraced structures:
  - `hill_base`: pos `[0, 15, 1.5]`, size `[12, 16, 1.5]`, upper surface at $z = 3.0$ m.
  - `hill_mid`: pos `[0, 18, 4.5]`, size `[8, 10, 1.5]`, upper surface at $z = 6.0$ m.
  - `hill_peak`: pos `[0, 20, 7.5]`, size `[4, 5, 1.5]`, upper surface at $z = 9.0$ m.
- Named anchor sites:
  - `start_site`: pos `[0, -5, 0.05]` (initial agent deployment site on sand ground).
  - `midpoint_site`: pos `[0, 15, 3.1]` (intermediate waypoint atop `hill_base`).
  - `peak_site`: pos `[0, 20, 9.1]` (final destination waypoint atop `hill_peak`).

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
- name: hill_peak
  kind: geom
  status: exists
- name: agent_spawn_anchor
  kind: site
  status: create_as_overlay
- name: tracking_camera_anchor
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: o_quadruped_agent
  kind: subject_part
  anchor: agent_spawn_anchor
- id: o_chase_camera
  kind: camera
  anchor: tracking_camera_anchor
- id: o_overhead_camera
  kind: camera
  anchor: midpoint_site
- id: o_navigation_beacon
  kind: sensor
  anchor: peak_site
- id: o_contact_sensors
  kind: sensor
  anchor: agent_spawn_anchor
```

## Subject
The subject is a closed-loop continuous locomotion policy $\pi_\theta(a|s)$ controlling a 12-DOF quadruped robot across rugged inclines and elevation steps.

- **Morphology:** Quadruped robot body (mass: 12.4 kg, torso dimensions: $0.46 \times 0.22 \times 0.14$ m) with four identical 3-joint legs (hip roll, hip pitch, knee pitch). Total 12 actuated revolute joints with PD position targets and torque limits of $\pm 24$ N$\cdot$m.
- **Observation Space ($s \in \mathbb{R}^{48}$):** Torso orientation quaternion (4), torso linear velocity (3), torso angular velocity (3), joint positions relative to nominal stance (12), joint velocities (12), binary foot ground-contact sensors (4), previous action buffer (12), and normalized 3D relative vector to the active waypoint (`midpoint_site` then `peak_site`).
- **Action Space ($a \in \mathbb{R}^{12}$):** Continuous target joint angle offsets $\Delta q \in [-0.5, 0.5]$ rad added to the nominal standing posture and executed via low-level joint PD controllers ($K_p = 45.0, K_d = 2.5$).
- **Baseline Candidate (`c_baseline_unregularized`):** A standard PPO policy trained solely on forward progress velocity along $+Y$ and survival bonus, without pitch/roll penalties, acceleration damping, or contact slip regularization. This models a naive speed-seeking controller.
- **Candidate 1 (`c_stabilized_ppo`):** A PPO policy trained with multi-term locomotion stability reward shaping (penalizing torso pitch/roll deviation, body angular velocity, vertical acceleration jitter, torque jerk, and foot slip during stance phase).
- **Candidate 2 (`c_curriculum_stabilized_ppo`):** A PPO policy combining the multi-term stability reward shaping with a progressive terrain curriculum (starting on flat terrain, advancing to 30-degree ramp ascent, and finishing on multi-level step climbing).

```yaml subject
kind: policy
source: searched
baseline: c_baseline_unregularized
```

## Scenario
The agent is deployed at `start_site` facing $+Y$ (heading directly toward `ramp_entry`). The agent must negotiate the terrain transitions: flat sand $\rightarrow$ 30-degree ramp $\rightarrow$ first plateau (`hill_base`) $\rightarrow$ middle terrace (`hill_mid`) $\rightarrow$ summit plateau (`hill_peak`).

- **Fixed factors:** World gravity ($-9.81$ m/s$^2$), geom geometries, obstacle dimensions, simulation timestep ($dt = 0.002$ s), policy control decimation (10 steps = 0.02 s action cycle), episode length limit (30.0 s / 1500 steps).
- **Varying factors across training rollouts:** Initial spawn position jitter ($\pm 0.25$ m in $X, Y$), initial torso yaw heading ($\pm 0.15$ rad), initial joint angles ($\pm 0.05$ rad).
- **Perturbed factors for robustness evaluation:**
  - Surface friction coefficient $\mu$: swept from nominal $0.8$ down to $0.4$ (wet stone / loose sand traction drop).
  - Torso payload mass: nominal 12.4 kg perturbed by $\pm 15\%$ (10.5 kg to 14.3 kg).
  - External lateral impulse: 50 N force impulse (duration 0.1 s) applied to the torso center-of-mass while ascending `ramp_entry` at $t = 3.5$ s.

```yaml scenario
kind: distribution
perturbed:
  - surface_friction
  - torso_payload_mass
  - lateral_impulse_disturbance
```

## Evaluator
The evaluation and training pipeline is built on native MuJoCo physics and vectorized reinforcement learning:

1. **Simulation Engine (`kernel.sim` / `AutoMuJoCoEnv`):** Native MuJoCo 3.x rigid-body physics simulating forward dynamics, multi-point convex contact friction between spherical rubber foot geoms and terrain surfaces, and joint limit constraints.
2. **Policy Architecture & RL Trainer (`agentic_rl`):** Vectorized Proximal Policy Optimization (PPO) executing 32 parallel simulation environments (`make_vec`). The policy is a Multi-Layer Perceptron (MLP) with orthogonal initialization, LayerNorm, hidden layers `[256, 256, 128]`, and tanh activations. The value network shares the same hidden topology.
3. **Reward Signal Formulation:**
   $$R_t = R_{\text{nav}} + R_{\text{stability}} - R_{\text{effort}}$$
   - Navigation component: $R_{\text{nav}} = 2.0 \cdot v_y + 10.0 \cdot \mathbb{I}(\text{midpoint}) + 50.0 \cdot \mathbb{I}(\text{peak}) + 0.1 \cdot (\text{alive})$.
   - Stability component:
     $$R_{\text{stability}} = - 1.5 \cdot (\text{roll}^2 + \text{pitch}^2) - 0.2 \cdot \|\boldsymbol{\omega}\|^2 - 0.1 \cdot |a_z - g| - 0.8 \cdot v_{\text{slip}}$$
   - Effort component: $R_{\text{effort}} = 0.005 \cdot \|\boldsymbol{\tau}\|^2 + 0.01 \cdot \|\Delta \boldsymbol{a}\|^2$.
4. **Termination Conditions:**
   - Success: Euclidean distance to `peak_site` $< 1.5$ m.
   - Failure / Fall: Torso height $< 0.18$ m, or torso roll/pitch $> 65^{\circ}$ ($1.13$ rad), or agent falls off the edge of `hill_base` ($|x| > 12.5$ m or $z < 0$).
   - Timeout: $t \ge 30.0$ s.

```yaml components
- id: physics
  kind: mujoco
  role: Native rigid-body physics, RK4 integration, contact friction dynamics, and actuator dynamics
  fidelity: native
- id: rl_trainer
  kind: rl
  role: Vectorized continuous PPO with Generalized Advantage Estimation (GAE) and stability reward shaping
  fidelity: native
- id: evaluator_eval
  kind: rule_engine
  role: Automated telemetry recording, stability scoring, termination checking, and waypoint logging
  fidelity: native
```

### What this simulation can and cannot tell you
**What it can tell you:**
- The feasibility, convergence rate, and dynamic stability limits of closed-loop continuous quadrupedal locomotion on steep 30-degree inclines and stepped terraces.
- The quantitative trade-off between forward progression speed and orientation stability (roll/pitch damping, foot contact slip reduction).
- The comparative resilience of stabilized vs unregularized policies under simulated friction drops and lateral force disturbances.

**What it cannot tell you:**
- True stochastic deformability of loose sand, gravel displacement, or micro-scale cobblestone edge catching (MuJoCo treats geoms as rigid bodies with Coulomb friction cones).
- Thermal throttling, battery voltage sag, or motor gearbox backlash present in physical quadruped hardware.

## Metrics
- **m_ascent_success_rate** (%): Percentage of evaluation episodes in which the agent successfully reaches within 1.5 m of `peak_site` within 30.0 seconds without falling. Data source: episode termination status. Aggregation: percentage over all evaluation rollouts.
- **m_midpoint_reach_rate** (%): Percentage of evaluation episodes reaching within 1.5 m of `midpoint_site` atop `hill_base`. Data source: spatial distance telemetry. Aggregation: percentage.
- **m_fall_rate** (%): Percentage of episodes terminating prematurely due to torso floor collision or excessive tilt angle ($> 65^\circ$). Data source: episode termination flags. Aggregation: percentage.
- **m_locomotion_stability_score** (points): Composite stability index scaled [0, 100] calculated as:
  $$S = 100 \cdot \exp\left( - \left[ 1.5 \cdot \text{RMS}(\text{roll}) + 1.2 \cdot \text{RMS}(\text{pitch} - \theta_{\text{slope}}) + 0.3 \cdot \text{RMS}(\|\boldsymbol{\omega}\|) + 0.1 \cdot \sigma(a_z) + 0.8 \cdot \bar{v}_{\text{slip}} \right] \right)$$
  Data source: 50 Hz IMU and contact telemetry. Higher indicates superior poise and ground adherence.
- **m_torso_pitch_rms** (deg): Root mean square of torso pitch angle relative to the instantaneous terrain slope angle. Data source: IMU quaternion telemetry. Aggregation: mean over episode duration.
- **m_torso_roll_rms** (deg): Root mean square of torso roll angle relative to horizontal. Data source: IMU quaternion telemetry. Aggregation: mean over episode duration.
- **m_vertical_accel_std** (m/s$^2$): Standard deviation of torso vertical acceleration $a_z$, measuring mechanical chassis vibration and bounce. Data source: accelerometer telemetry.
- **m_foot_slip_velocity** (m/s): Mean tangential slip velocity of feet during ground contact phases. Data source: contact geom velocity sensors.
- **m_mean_ascent_speed** (m/s): Average progression speed along the ascent trajectory ($Y$ and $Z$ axes) from `start_site` to `peak_site`. Data source: COM position trajectory.
- **m_cost_of_transport** (dimensionless): Mechanical Cost of Transport (CoT) defined as $\frac{\int \sum |\tau_i \dot{q}_i| dt}{m \cdot g \cdot d_{\text{traveled}}}$. Data source: actuator torque and joint velocity telemetry.
- **m_friction_robustness_margin** (%): Retention of ascent success rate when surface friction is reduced from nominal $\mu = 0.8$ to $\mu = 0.4$ (wet surface stress test). Computed as $\frac{\text{Success Rate}_{\mu=0.4}}{\text{Success Rate}_{\mu=0.8}} \times 100$.

```yaml success_criteria
- id: sc_ascent_rate
  metric: m_ascent_success_rate
  op: ">="
  value: 80.0
  statement: The trained agent must achieve an ascent success rate to peak_site of at least 80.0% across validation seeds.
- id: sc_midpoint_rate
  metric: m_midpoint_reach_rate
  op: ">="
  value: 90.0
  statement: The agent must reliably negotiate the 30-degree entry ramp, reaching midpoint_site at least 90.0% of the time.
- id: sc_fall_rate
  metric: m_fall_rate
  op: "<="
  value: 12.0
  statement: Premature fall and tipping terminations must remain below 12.0%.
- id: sc_stability_score
  metric: m_locomotion_stability_score
  op: ">="
  value: 75.0
  statement: The composite locomotion stability score must reach or exceed 75.0 points out of 100.
```

## Answer Rule
The experiment answers the question by evaluating candidate policies trained under different stability constraints against the baseline controller:

```yaml answer_rule
kind: learned_policy
primary_metrics:
  - m_locomotion_stability_score
  - m_ascent_success_rate
```

- **Selection Rule:** Among all policy variants meeting the hard success gates ($m\_ascent\_success\_rate \ge 80.0\%$ and $m\_fall\_rate \le 12.0\%$), select the policy that maximizes $m\_locomotion\_stability\_score$.
- **Tie-Breaking:** If two candidates have stability scores within 2.0 points, select the candidate with the lower Cost of Transport ($m\_cost\_of\_transport$) and higher wet friction retention ($m\_friction\_robustness\_margin$).
- **Negative Result Declaration:** If no trained policy achieves $m\_ascent\_success\_rate \ge 60.0\%$ or if all policies suffer $m\_fall\_rate > 25.0\%$, the report will conclude that the single-stage 12-DOF morphology without specialized visual elevation planning cannot stably negotiate this slope and terrain step distribution under pure proprioceptive PPO control.

## Evidence Standard
1. **Sanity Checks:**
   - *Physics Integrity:* Check for `NaN`, `Inf`, or divergence in position and velocity arrays. Collision penetration depth between feet and terrain must remain $< 8$ mm at all times. Actuator torques must never exceed physical clamp limits ($\pm 24$ N$\cdot$m).
   - *RL Sanity & Exploit Prevention:* Verify that the policy does not exploit simulator shortcuts (e.g., body sliding/skating with locked joints, high-frequency vibrational torque churning, or launching from unrealistic contact bounce). Foot contact duty cycles must exhibit cyclical swing/stance phases ($35\% \le \text{duty cycle} \le 75\%$).
2. **Confirmation:**
   - Execute 50 complete evaluation rollouts across each disjoint validation seed (`[201, 202, 203]`).
   - The selected policy must maintain $m\_ascent\_success\_rate \ge 80.0\%$ and $m\_locomotion\_stability\_score \ge 75.0$ independently across every validation seed, verifying absence of search seed overfitting.
3. **Robustness:**
   - Evaluate over a 5-point friction sweep $\mu \in [0.4, 0.55, 0.7, 0.8, 1.0]$.
   - Evaluate over torso mass perturbations $\Delta m \in \{-15\%, 0\%, +15\%\}$.
   - Evaluate against 50 N lateral push impulses applied during ramp traversal.
   - All robustness metrics must be reported as mean $\pm 95\%$ bootstrap confidence intervals across 100 perturbed trials.
4. **Ablation Study:**
   - Compare the winning policy against three controlled variants:
     1. Unregularized baseline (velocity progress only).
     2. Stability without orientation penalty (angular velocity & slip damping only).
     3. Stability without contact slip penalty.
   - Quantify the exact contribution of each reward term to pitch stability, slip reduction, and fall prevention.

## Budget & Provenance
- Vectorized rollouts: 32 parallel environments over 1500 training epochs = $1.5 \times 10^6$ total environmental steps (~1000 equivalent full episodes).
- Validation and robustness evaluation: 150 validation rollouts + 50 perturbation runs = 200 runs.
- Total episode equivalent budget: 1200 runs.
- Estimated wall-clock execution: 28 minutes on standard workstation GPU/CPU vectorization.
- Cut priority if budget tightens: Reduce friction sweep density from 5 points to 3 points ($\mu \in [0.4, 0.8, 1.0]$); do not drop confirmation seeds or the ablation study.

```yaml budget
max_runs: 1200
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
validation:
  - 201
  - 202
  - 203
```

## Deliverables
- Checkable deliverables promised:
  - `quadruped_terrain_policy.pt`: Trained neural network policy checkpoint.
  - `rugged_terrain_traversal.mp4`: High-resolution video showing the full navigation ascent with HUD telemetry.
  - `interactive_replay.html`: Standalone HTML5 interactive rollout player with multi-camera views and telemetry playback.
  - `stability_metrics_table.csv`: Comprehensive episode-level metrics logging roll/pitch RMS, acceleration variance, and success flags.
  - `stability_and_reward_curves.png`: Multi-panel visualization of training curves, stability distributions, and friction stress curves.
  - `report.md`: Formal technical report detailing findings, comparative tables, ablation results, and limitations.
  - `rerun.py`: Standalone script reproducing evaluation rollouts and deliverables.

```yaml deliverables
- id: d_policy
  file: quadruped_terrain_policy.pt
  type: policy
  required: true
  acceptance:
    - File exists and loads cleanly via PyTorch / standard tensor loader without errors.
    - Achieves m_ascent_success_rate >= 80.0% and m_locomotion_stability_score >= 75.0 on validation seeds.
- id: d_rollout_video
  file: rugged_terrain_traversal.mp4
  type: video
  required: true
  acceptance:
    - 1080p MP4 video at 30+ fps showing continuous traversal from start_site to peak_site.
    - Contains visible on-screen HUD with real-time pitch, roll, speed, and contact state telemetry.
    - Features a 0.5x slow-motion highlight during ramp_entry transition and summit arrival.
- id: d_interactive_replay
  file: interactive_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone HTML5 file executable without external web server dependencies.
    - Provides interactive playback scrubber, play/pause controls, and synchronized sensor graphs.
- id: d_telemetry_table
  file: stability_metrics_table.csv
  type: telemetry_table
  required: true
  acceptance:
    - Contains all evaluation episodes across baseline and candidate policies.
    - Columns include episode_id, policy_id, seed, success, midpoint_reached, pitch_rms_deg, roll_rms_deg, vertical_accel_std, foot_slip_vel, cot, and stability_score.
- id: d_stability_chart
  file: stability_and_reward_curves.png
  type: chart
  required: true
  acceptance:
    - High-resolution (minimum 300 DPI) multi-panel chart.
    - Panel A: Training reward and stability score convergence over training steps.
    - Panel B: Box plots comparing pitch RMS and roll RMS between baseline and stabilized policies.
    - Panel C: Ascent success rate vs surface friction coefficient (0.4 to 1.0) with 95% CI bands.
    - Uses designated project palette and explicit physical units on all axes.
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Leads directly with the executive answer and summary of primary metrics.
    - Contains structured comparative performance tables between baseline and stabilized agents.
    - Includes the required 'What this simulation can and cannot tell you' section verbatim.
- id: d_rerun_script
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Executable standalone Python script that loads world.xml, instantiates overlays, loads quadruped_terrain_policy.pt, executes 10 test rollouts, and verifies metric thresholds.
```

## Presentation
- **Narrative Structure:**
  1. *Executive Summary:* Direct declaration of the winning policy, top-line ascent success rate, and quantified stability gains over the baseline.
  2. *Terrain Challenge:* Description of the rugged hillside environment (sand flats, 30-degree rock ramp, tiered rock plateaus reaching 9.1 m).
  3. *Controller & Stability Formulation:* Mathematical formulation of the multi-term stability shaping and network architecture.
  4. *Comparative Dynamics:* Direct head-to-head comparison between the stabilized policy and the naive velocity baseline.
  5. *Stress & Friction Perturbation:* Performance under wet cobblestone friction drops ($\mu = 0.4$) and lateral disturbances.
  6. *Ablation & Component Analysis:* Breakdown of which reward components prevent tipping vs. slipping.
  7. *Honest Limitations:* Explicit discussion of rigid-body contact assumptions and simulation-to-reality considerations.
- **Visual Styling & Color Palette:**
  - Base Dark: `#2B303A` (Slate Charcoal for primary text and structural lines)
  - Success / Stabilized: `#2E7D32` (Alpine Forest Green for stabilized policy traces)
  - Alert / Baseline: `#C0392B` (Terracotta Brick for naive baseline and fall events)
  - Secondary Accent: `#D4AC0D` (Warm Amber for waypoint markers and energy curves)
  - Background: `#F8F6F0` (Alabaster Sand for clean figure contrast)
- **Chart Guidelines:** Direct line callouts and inline legend badges; shaded 95% bootstrap confidence bands; horizontal dashed reference lines indicating required success thresholds.
- **Camera Strategy:**
  - *Tracking Cam (`o_chase_camera`):* Smooth 3rd-person chase camera positioned 2.8 m behind and 1.4 m above the quadruped torso, tracking the heading angle.
  - *Elevation Profile Cam:* Static isometric framing capturing the complete ramp incline and tiered hill elevation profile.

## Review Rubric
- **Correctness Gates (Hard Blockers):**
  - Quadruped agent and camera sensors are defined strictly as overlays; `world.xml` remains completely unmodified.
  - Policy file loads and runs in MuJoCo without NaN, Inf, or unhandled exceptions.
  - Zero collision penetrations $> 10$ mm or joint limit clipping under RK4 integration.
  - Validation seeds (`[201, 202, 203]`) are strictly disjoint from search seeds (`[101, 102, 103, 104]`).
  - All 7 defined deliverables exist in their target file paths with non-zero byte size.
- **Plan vs. Delivered:**
  - All primary metrics ($m\_ascent\_success\_rate$, $m\_locomotion\_stability\_score$, $m\_fall\_rate$) evaluated and reported in `stability_metrics_table.csv` and `report.md`.
  - All success criteria ($sc\_ascent\_rate$, $sc\_midpoint\_rate$, $sc\_fall\_rate$, $sc\_stability\_score$) explicitly tested and scored.
  - Any deviations from the plan documented in `deviations.md`.
- **Aesthetic & Quality Checks:**
  - Video render: 1080p, smooth 30+ fps, anti-aliased, no clipping artifacts, readable telemetry HUD.
  - Charts: 300+ DPI, legible typography, explicit axis labels with units, consistent color-coding between baseline and candidates.
  - Report: Free of raw unformatted logs; clear Markdown tables and formatted equations.

## Risks & Mitigations
- **Simulation Exploit (Skating / Churning):**
  - *Risk:* The agent discovers high-frequency foot vibration or skates on contact points without true cyclical leg swing phases.
  - *Mitigation:* Explicit contact slip penalty ($v_{\text{slip}}$), joint acceleration regularization ($\|\Delta a\|^2$), and sanity checks enforcing foot duty cycles between 35% and 75%.
- **Backward Tipping on 30-Degree Incline:**
  - *Risk:* Gravitational torque during ramp ascent induces pitch-back flip, terminating the rollout.
  - *Mitigation:* Heavy pitch orientation penalty ($R_{\text{pitch}} = -1.2 \cdot (\theta - \theta_{\text{slope}})^2$) encouraging a crouched forward stance, paired with curriculum training starting on lower inclines.
- **Friction Generalization Failure:**
  - *Risk:* The policy overfits to nominal $\mu = 0.8$ and spins out or slips on wet stone ($\mu = 0.4$).
  - *Mitigation:* Domain randomization varying friction by $\pm 25\%$ during training rollouts and strict validation across the low-friction test distribution.
- **Stuck in Local Minima at Step Edges:**
  - *Risk:* Agent reaches the base of `hill_mid` or `hill_peak` and fails to step upward, timing out.
  - *Mitigation:* Waypoint navigation vector in observation space ($s_{\text{waypoint}}$) and step-climbing curriculum stages.
