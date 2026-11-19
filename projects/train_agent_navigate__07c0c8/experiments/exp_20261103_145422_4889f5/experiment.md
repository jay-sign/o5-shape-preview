# Experiment: Robust Quadruped Locomotion on Steep Terraced Terrain

## Question
Can a continuous deep reinforcement learning policy (PPO with domain randomization) train an autonomous 12-DoF quadruped agent to reliably navigate from the base staging area across a 30-degree inclined ramp and tiered elevated rock plateaus to the mountain peak site, while strictly optimizing locomotion stability (minimizing trunk pitch/roll deviations, eliminating foot slippage on wet rock surfaces, and preventing falls) compared to a naive forward-progress baseline?

A successful answer will deliver:
1. A trained neural locomotion policy achieving high waypoint navigation success without falls.
2. Rigorous quantitative evidence demonstrating superior posture stability and slip resistance over naive and ablated baselines.
3. An interactive HTML5 rollout replay and full-fidelity hero comparison video showing side-by-side traversal dynamics.

```yaml modes
- learn
- compare
```

## Assumptions
- **a_quadruped_morphology**: A standard agile 12-DoF quadruped robot (Unitree A1-class morphology: 12 actuated revolute joints, mass ~12 kg, base dimensions ~0.4m x 0.2m x 0.12m) is selected as the locomotion platform for navigating stepped and inclined terrain. *Source:* designer_default. *Impact if wrong:* high.
- **a_action_interface**: Joint position control via low-level PD servo controllers operating at 500 Hz (50 Hz policy decimation with $k_p = 40.0\text{ N}\cdot\text{m/rad}$, $k_d = 1.0\text{ N}\cdot\text{m}\cdot\text{s/rad}$) provides the necessary physical compliance and contact stability for legged locomotion. *Source:* web_research (Hwangbo et al., Science Robotics 2019). *Impact if wrong:* medium.
- **a_surface_friction**: Ground surface friction varies between $\mu = 0.40$ (slick, rain-wet cobblestones as depicted in reference `hillside_town.jpg`) and $\mu = 0.90$ (dry rough sand and rock). *Source:* reference. *Impact if wrong:* low.
- **a_navigation_waypoints**: The target ascending path is defined sequentially by world anchor sites: starting at `start_site` (y=-5.0 m, z=0.05 m), ascending `ramp_entry` (y=6.0 m, slope ~30°), traversing `hill_base` past `midpoint_site` (y=15.0 m, z=3.1 m), and ascending toward `peak_site` (y=20.0 m, z=9.1 m). *Source:* world_file. *Impact if wrong:* medium.
- **a_stability_criteria**: "Optimize locomotion stability" is operationalized as: (1) torso roll RMS deviation $< 8.0^\circ$, (2) torso pitch RMS deviation relative to terrain slope $< 12.0^\circ$, (3) stance foot slip distance $< 0.60$ m per run, (4) zero unrecoverable body collisions (fall rate $\le 12\%$), and (5) mechanical Cost of Transport ($CoT < 1.8$). *Source:* designer_default. *Impact if wrong:* medium.

## World, Anchors & Overlays
The immutable environment is defined in `world.xml`:
- Scale: Metric (meters, kilograms, seconds).
- Timestep: 0.002 s (500 Hz), RK4 integrator, gravity $g = -9.81\text{ m/s}^2$.
- Worldbody geometries:
  - `floor`: Sand-textured plane of half-extent 80m x 80m at z=0.
  - `ramp_entry`: Box geom of size 4m x 6m x 0.1m pos (0, 6, 0.8) quat (0.9659, 0.2588, 0, 0), creating a 30-degree incline from ground to lower terrace.
  - `hill_base`: Rock-textured box geom of size 12m x 16m x 1.5m at pos (0, 15, 1.5) with upper surface at z=3.0 m.
  - `hill_mid`: Elevated rock box geom of size 8m x 10m x 1.5m at pos (0, 18, 4.5) with upper surface at z=6.0 m.
  - `hill_peak`: Peak rock box geom of size 4m x 5m x 1.5m at pos (0, 20, 7.5) with upper surface at z=9.0 m.
- Existing sites:
  - `start_site`: pos (0, -5, 0.05) - Staging area on ground plane.
  - `midpoint_site`: pos (0, 15, 3.1) - Checkpoint on base terrace.
  - `peak_site`: pos (0, 20, 9.1) - Terminal navigation goal on peak terrace.

Anchors the plan depends on:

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
- name: hill_mid
  kind: geom
  status: exists
- name: hill_peak
  kind: geom
  status: exists
- name: ramp_top_site
  kind: site
  status: create_as_overlay
- name: hill_tier2_site
  kind: site
  status: create_as_overlay
- name: camera_tracking_site
  kind: site
  status: create_as_overlay
```

Experiment objects injected on top of the world:

```yaml overlays
- id: e_quadruped_agent
  kind: subject_part
  anchor: start_site
- id: e_waypoint_markers
  kind: marker
  anchor: midpoint_site
- id: e_tracking_camera
  kind: camera
  anchor: camera_tracking_site
- id: e_ramp_top_marker
  kind: marker
  anchor: ramp_top_site
```

## Subject
The subject is a closed-loop neural locomotion policy mapping proprioceptive measurements and terrain elevation scans to 12 actuated joint target position offsets.

```yaml subject
kind: policy
source: searched
baseline: c_naive_baseline
```

Candidates evaluated:
1. `c_naive_baseline`: A standard forward-velocity-maximizing PPO policy rewarded solely on forward displacement along the terrain gradient ($r = v_y$) with no regularization on torso orientation, joint accelerations, or contact foot slipping. This serves as the unconstrained baseline to reveal natural instability failure modes (toppling backward, slipping, foot catching).
2. `c_ablation_no_slip`: A locomotion policy trained with orientation and energy penalties, but omitting the stance-phase foot slip penalty ($w_{\text{slip}} = 0$). This isolates the specific contribution of slip minimization on wet rock surfaces.
3. `c_stability_optimized_policy` (Primary Subject): A policy trained with a multi-objective reward formulation:
   - Forward navigation reward towards active waypoint ($r_{\text{progress}}$)
   - Trunk attitude penalty ($r_{\text{upright}} = \exp(-\|\theta_{\text{roll}}\|^2 / \sigma_{\text{roll}}^2 - \|\theta_{\text{pitch}} - \theta_{\text{terrain}}\|^2 / \sigma_{\text{pitch}}^2)$)
   - Stance foot slip penalty ($r_{\text{slip}} = -\sum_{\text{feet in contact}} \|v_{xy}^{\text{foot}}\|^2$)
   - Joint torque and jerk penalties ($r_{\text{effort}} = -\|\tau\|^2 - \|\ddot{q}\|^2$)
   - Ground clearance and collision penalties preventing knee and torso terrain strikes ($r_{\text{collision}}$)
   - Alive bonus encouraging persistent exploration ($r_{\text{alive}}$).

Parameter & Representation Space:
- Observation space ($\mathbb{R}^{82}$): Torso gravity projection vector (3), angular velocity (3), linear velocity in body frame (3), joint position errors relative to nominal stance (12), joint velocities (12), previous action targets (12), unit vector and distance to current waypoint in body frame (3), and a $5 \times 5$ local height-scan grid around the torso (25).
- Action space ($\mathbb{R}^{12}$): Continuous desired joint angle offsets $\Delta q \in [-0.8, +0.8]$ rad around the nominal standing pose.
- Policy architecture: Multi-Layer Perceptron (MLP) Actor-Critic with layers $[256, 128, 64]$ and ELU activation functions.

## Scenario
The scenario exposes the agent to ascending the rugged terraced terrain under varying surface friction, payload perturbations, and initial spawn conditions.

```yaml scenario
kind: distribution
perturbed: [surface_friction, payload_mass, initial_push_force]
```

- Fixed Factors:
  - World geometry, step heights (3.0 m tier steps), ramp incline angle (30°).
  - Physics timestep $dt = 0.002$ s, control cycle decimation 10 steps ($50$ Hz).
  - Episode time limit: 30.0 s (1500 policy steps).
- Varying Factors (Domain Randomization across Episodes):
  - Agent initial spawn pose: $x \sim U(-0.25, 0.25)$ m, $y \sim U(-5.2, -4.8)$ m, yaw $\sim U(-10^\circ, 10^\circ)$.
  - Surface friction coefficient: $\mu \sim U(0.40, 0.90)$ across floor, ramp, and rock plateaus.
  - Torso mass variation: $m \sim U(10.5, 13.5)$ kg ($\pm 12.5\%$ nominal payload).
  - Motor gain variations: $k_p \in [36.0, 44.0]\text{ N}\cdot\text{m/rad}$, $k_d \in [0.90, 1.10]\text{ N}\cdot\text{m}\cdot\text{s/rad}$.
- Perturbations for Robustness & Generalization:
  - Mid-slope impulse disturbance: Lateral torso push force of $F \in [20, 45]$ N applied for $0.20$ s during ramp climbing.
  - Extreme low friction condition: Held-out evaluation on wet ice/slick stone ($\mu = 0.25$).
  - Elevation scan sensor noise: Gaussian height perturbation $\mathcal{N}(0, 0.04^2)$ m.

## Evaluator
Vectorized multi-environment physics simulation via native MuJoCo (`kernel.sim` / `AutoMuJoCoEnv`):

```yaml components
- id: physics
  kind: mujoco
  role: Native rigid-body contact dynamics, Coulomb elliptic friction solver, and numerical integration at 500 Hz
  fidelity: native
- id: pd_servo
  kind: rule_engine
  role: High-frequency PD actuator control converting policy joint targets to torques at 500 Hz
  fidelity: native
- id: ppo_trainer
  kind: rl
  role: Vectorized continuous PPO actor-critic optimization updating policy network weights
  fidelity: native
```

Pipeline Dataflow:
1. At 500 Hz, `physics` advances equations of motion and resolves contacts on the rugged terrain.
2. `pd_servo` computes joint torques $\tau = k_p (q_{\text{target}} - q) - k_d \dot{q}$, saturating at $\pm 33.5\text{ N}\cdot\text{m}$.
3. Every 10 physics steps (50 Hz), `ppo_trainer` samples observations, computes actions from the policy network, logs step rewards, and monitors termination flags (torso ground contact or roll/pitch $> 60^\circ$).

What this simulation can and cannot tell you.
This simulation accurately models multi-rigid-body articulated dynamics, gravitational loading on 30-degree slopes, joint inertial couplings, actuator torque limits, and frictional contact slippage on varied substrates. It realistically reveals dynamic balance limits, tilt recovery behaviors, and optimal foot placement strategies under physical force perturbations. However, it cannot capture electric motor thermal throttling, gear backlash, battery voltage sag under peak discharge, cobblestone surface fragmentation or loose gravel rolling underfoot, or real-world vision sensor latency and photometric occlusion under adverse lighting.

## Metrics
- **m_success_rate** (%): Percentage of evaluation rollouts in which the agent successfully navigates from `start_site` past `midpoint_site` to within 1.0 m of `peak_site` without triggering early termination. Data source: episode stats. Aggregation: percentage over validation rollouts.
- **m_fall_rate** (%): Percentage of evaluation episodes terminating prematurely due to unrecoverable falls (torso height falling below 0.15 m above terrain or torso tilt $> 60^\circ$). Data source: episode stats. Aggregation: percentage over validation rollouts.
- **m_trunk_roll_deviation** (deg): Root-Mean-Square (RMS) deviation of the torso roll angle from lateral horizontal ($0^\circ$) throughout the trajectory: $\sqrt{\frac{1}{T}\sum_{t=1}^T \phi_{\text{roll}}(t)^2}$. Data source: imu_gyro telemetry channel. Aggregation: mean over episodes.
- **m_trunk_pitch_deviation** (deg): Root-Mean-Square (RMS) deviation of the torso pitch angle relative to the underlying terrain incline: $\sqrt{\frac{1}{T}\sum_{t=1}^T (\theta_{\text{pitch}}(t) - \theta_{\text{slope}}(t))^2}$. Data source: imu_gyro telemetry channel. Aggregation: mean over episodes.
- **m_foot_slip_distance** (m): Cumulative horizontal slip displacement accumulated across all four feet during stance phases ($F_{\text{contact}} > 5.0\text{ N}$ and $\|v_{xy}\| > 0.05\text{ m/s}$): $\sum_{f=1}^4 \int_{t \in \text{stance}} \|v_{xy}^f(t)\| dt$. Data source: foot contact and velocity telemetry. Aggregation: mean per episode.
- **m_cost_of_transport** (dimensionless): Mechanical Cost of Transport, defined as total mechanical work divided by weight times horizontal path displacement: $\text{CoT} = \frac{\sum_{j=1}^{12} \int |\tau_j \dot{q}_j| dt}{m_{\text{total}} g \Delta d_{xy}}$. Data source: computed from actuator telemetry. Aggregation: mean over completed episodes.
- **m_mean_velocity** (m/s): Average progression speed along the navigation corridor: $\Delta d / t_{\text{elapsed}}$. Data source: base position telemetry. Aggregation: mean over episodes.
- **m_robustness_push_recovery_rate** (%): Percentage of rollouts where the agent successfully absorbs a 35 N lateral impulse on the ramp without falling and continues forward navigation. Data source: robustness test rollouts. Aggregation: percentage with 95% Wilson confidence interval.

```yaml success_criteria
- id: sc_success_rate
  metric: m_success_rate
  op: ">="
  value: 75.0
  statement: Autonomous navigation success rate across held-out validation seeds must reach at least 75%.
- id: sc_fall_rate
  metric: m_fall_rate
  op: "<="
  value: 12.0
  statement: Locomotion fall rate must not exceed 12% across validation rollouts.
- id: sc_trunk_roll
  metric: m_trunk_roll_deviation
  op: "<="
  value: 8.0
  statement: Torso RMS roll oscillation must remain under 8.0 degrees.
- id: sc_foot_slip
  metric: m_foot_slip_distance
  op: "<="
  value: 0.60
  statement: Cumulative stance-phase foot slip distance must remain under 0.60 meters.
```

## Answer Rule
The final answer is decided through policy learning validation and candidate comparison:

```yaml answer_rule
kind: learned_policy
primary_metrics: [m_success_rate, m_trunk_roll_deviation, m_foot_slip_distance, m_fall_rate]
```

Decision Logic:
1. The trained policy `c_stability_optimized_policy` is accepted if and only if it strictly satisfies all four success criteria (`m_success_rate >= 75%`, `m_fall_rate <= 12%`, `m_trunk_roll_deviation <= 8.0 deg`, `m_foot_slip_distance <= 0.60 m`) on the held-out validation seed distribution.
2. The comparison with `c_naive_baseline` must demonstrate a statistically significant stability advantage ($p < 0.01$ via Welch's two-sample t-test on `m_trunk_roll_deviation` and `m_foot_slip_distance`).
3. If no training checkpoint satisfies all four criteria, the experiment declares a negative result: "Autonomous quadruped locomotion on the 30-degree terraced rock terrain failed to achieve the 75% navigation reliability threshold under stability constraints. Kinematic limits on the steep terrain transition caused excessive roll instability."

## Evidence Standard
1. **Sanity Checks**:
   - Physics solver integrity: Confirm zero NaN/Inf values across state vectors and contact forces. Maximum penetration depth between foot geoms and terrain surfaces must remain $< 0.005$ m.
   - Actuator saturation: Joint torques must strictly obey actuator saturation limits ($\le 33.5\text{ N}\cdot\text{m}$) without unphysical torque spikes.
   - RL training sanity: Reward curves must show stable convergence. Value loss must remain bounded. Action entropy must decrease smoothly without premature collapse to degenerate behavior (such as stationary freezing).
2. **Confirmation**:
   - Re-evaluate the final policy checkpoint across 50 fresh validation rollouts using seeds disjoint from training (`validation: [201, 202, 203, 204, 205]`).
   - Run a numerical integrator cross-check: Re-evaluate 5 validation rollouts with an Euler integrator at halved timestep ($dt = 0.001$ s) to confirm that the stability behavior is physical and not an integration artifact.
3. **Robustness**:
   - Sweep lateral impulse perturbations ($10, 20, 35, 45$ N) applied during ramp ascent. Report recovery rates with 95% Wilson confidence intervals over $N=30$ trials per level.
   - Sweep surface friction across $\mu \in [0.25, 0.40, 0.60, 0.85, 1.10]$. The policy must maintain $\ge 60\%$ success even on held-out slick stone ($\mu = 0.30$).
4. **Ablation**:
   - Compare `c_stability_optimized_policy` against `c_ablation_no_slip` and `c_naive_baseline` to quantify the individual percentage contribution of the foot slip penalty and torso attitude reward to fall reduction and energy economy.

## Budget & Provenance
The budget provides sufficient rollouts for vectorized PPO policy learning, baseline rollouts, and robustness stress testing within compute limits:
- Training: Vectorized parallel rollouts totaling 350 equivalent episodes.
- Validation: 50 held-out evaluation rollouts across 5 validation seeds.
- Baselines & Ablations: 50 rollouts each for `c_naive_baseline` and `c_ablation_no_slip`.
- Robustness Sweeps: 100 perturbation rollouts.
If time runs short, the robustness sweeps are reduced from 100 to 40 rollouts; the core validation rollouts, baseline comparison, and deliverable generation are never cut.

```yaml budget
max_runs: 600
max_wall_clock_min: 45
max_revision_rounds: 2
```

```yaml seeds
master: 42
search: [101, 102, 103, 104, 105]
validation: [201, 202, 203, 204, 205]
```

## Deliverables
Prose checklist:
- Trained neural network policy checkpoint (`policy.pt`).
- Standalone HTML5 interactive rollout replay with scrubbing controls and HUD (`replay.html`).
- High-definition video showing comparative navigation dynamics (`terrain_navigation_hero.mp4`).
- Comprehensive telemetry log containing 50 Hz kinematic and kinetic channels (`locomotion_telemetry.csv`).
- Publication-quality multi-panel stability comparison figure (`stability_comparison.png`).
- Detailed final markdown report leading directly with the answer and evidence (`report.md`).
- Fully automated reproduction script (`rerun.py`).

```yaml deliverables
- id: d_policy
  file: policy.pt
  type: policy
  required: true
  acceptance:
    - Serialized PyTorch model weights for the 12-DoF quadruped actor-critic network
    - Fully compatible with 50 Hz inference loop mapping 82D observation vector to 12D joint position target offsets
- id: d_interactive_replay
  file: replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone HTML5 interactive viewer with time scrubber, orbit camera controls, and play/pause controls
    - Real-time HUD displaying pitch/roll attitude indicators, contact slip telemetry, and terrain elevation
    - Visualizes complete traversal rollout from start_site to peak_site
- id: d_hero_video
  file: terrain_navigation_hero.mp4
  type: video
  required: true
  acceptance:
    - High-definition MP4 video (1920x1080, >= 30 fps) showing side-by-side comparison of naive baseline falling versus stability-optimized policy ascending
    - Includes slow-motion replay of ramp transition and wet rock obstacle negotiation with annotated telemetry HUD
- id: d_telemetry_table
  file: locomotion_telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - Contains columns episode_id, step, time_s, pos_x, pos_y, pos_z, roll_deg, pitch_deg, yaw_deg, foot_slip_norm, total_power_w, waypoint_distance
    - Sampled at 50 Hz across validation rollouts
- id: d_stability_chart
  file: stability_comparison.png
  type: chart
  required: true
  acceptance:
    - Multi-panel figure comparing stability-optimized policy vs naive baseline and ablation
    - Panel A displays torso roll and pitch distributions across terrain zones
    - Panel B displays cumulative foot slip distance and Cost of Transport box plots with confidence intervals
    - Styled with direct curve labels, explicit units, and high-contrast color scheme
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Executive summary leading directly with the quantitative answer to the navigation stability question
    - Structured comparison table displaying all metrics across stability-optimized, ablation, and naive baseline policies
    - Includes limitations section What this simulation can and cannot tell you and verification of all success criteria
- id: d_rerun_script
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Standalone executable Python script loading policy.pt and executing evaluation rollouts in world.xml
    - Automatically computes and prints all validation metrics and checks success criteria without human intervention
```

## Presentation
- Narrative Order:
  1. The Physical Terrain Challenge: Introduce the rugged hillside environment (connecting with reference `hillside_town.jpg`), highlighting the steep 30° ramp, wet rock surfaces, and 3.0 m elevation transitions.
  2. The Baseline Vulnerability: Show the naive forward-velocity agent failing catastrophically—toppling backward on the ramp and skidding uncontrollably on low-friction stone.
  3. The Stability-Optimized Traversal: Showcase the stability-optimized agent smoothly adapting its posture, lowering trunk roll/pitch variations, suppressing foot slip, and successfully reaching the mountain peak.
  4. Quantitative Telemetry & Stress Proof: Present the comparative stability distributions, Cost of Transport improvements, and lateral push recovery rates.
- Palette & Visual Hierarchy:
  - Background & Terrain: Deep Slate (`#1E293B`) and Earth Sand (`#D97706`).
  - Stability-Optimized Agent: Emerald Green (`#10B981`) denoting stable, validated performance.
  - Naive Baseline / Failure Trajectories: Crimson (`#EF4444`) highlighting instability and fall events.
  - Active Waypoints / Highlights: Amber Gold (`#F59E0B`).
- Typography & Formatting:
  - Clean technical typography (Inter / Roboto) with direct chart labeling rather than ambiguous detached legends.
  - All axes explicitly labeled with physical units (deg, m/s, N·m, dimensionless CoT).
- Camera Plan:
  - Establishing Shot: Elevated wide isometric shot framing the entire hillside from `start_site` (y=-5) to `peak_site` (y=20, z=9.1).
  - Traversal Chase Shot: Smooth 3rd-person tracking camera offset 1.5 m behind and 0.8 m above the quadruped torso, tracking base yaw.
  - Close-up Contact Slow-Motion: Profile view focused on foot-ground contact during ramp entry to highlight slip suppression on wet rock.

## Review Rubric
- Correctness Gates (Hard Blockers):
  1. World Immutability: `world.xml` must remain completely unmodified. All agent kinematics, markers, and sensors must be injected strictly as overlays.
  2. Valid Physics Execution: No NaN states, unphysical contact penetration ($> 0.005$ m), or joint angle explosions in MuJoCo.
  3. Clean Evaluation Isolation: Validation rollouts must be evaluated strictly using disjoint validation seeds (`[201, 202, 203, 204, 205]`).
  4. Metric Fidelity: Every metric formula and unit specified in `experiment.md` must be computed exactly as defined.
- Plan vs Delivered:
  - All 7 promised deliverables must exist and satisfy their checkable acceptance criteria.
  - Any deviations from the planned hyperparameters, network topology, or budget must be documented in `deviations.md`.
- Aesthetic Checks:
  - Blocker: Missing video, corrupted HTML replay, or unreadable charts.
  - Major: Missing axis labels, overlapping text in plots, or video rendering artifacts (flickering, clipped geometry).
  - Minor: Suboptimal chart color contrast or minor camera framing offset during high-speed transitions.

## Risks & Mitigations
- **Risk 1: Contact Solver Launch Exploits**:
  - *Description:* RL agent discovers an exploit where foot penetration into box corners produces unphysical elastic repulsion forces, launching the agent upward.
  - *Mitigation:* Cap allowable foot contact penetration to 0.005 m, penalize peak vertical contact forces, and verify trajectories under halved integration timesteps ($dt = 0.001$ s).
- **Risk 2: Overfitting to Nominal Friction**:
  - *Description:* Agent learns a high-cadence trot that functions only on dry rock ($\mu = 0.85$) and slips immediately when encountering wet stone ($\mu = 0.40$).
  - *Mitigation:* Heavy domain randomization of surface friction ($\mu \in [0.40, 0.90]$) during training rollouts, plus explicit stance-phase foot slip penalties in the reward.
- **Risk 3: Passive Stalling / Sitting Behavior**:
  - *Description:* To avoid roll/pitch and slip penalties, the agent refuses to ascend the ramp and remains seated at `start_site`.
  - *Mitigation:* Continuous waypoint distance potential rewards coupled with a constant alive bonus and episode timeout ensure that stationary refusal yields significantly lower cumulative return than steady forward climbing.
- **Risk 4: Ramp Crest Discontinuity**:
  - *Description:* The abrupt 30-degree geometric edge between `ramp_entry` and `hill_base` can cause foot catching or severe pitching.
  - *Mitigation:* Include the intermediate waypoint `ramp_top_site` to guide the trajectory and penalize high pitch angular acceleration ($\ddot{\theta}_{\text{pitch}}$).
