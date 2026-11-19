# Experiment: Terrain-Adaptive Locomotion Stability on Rugged Highland Topography

## Question
Can a continuous-control reinforcement learning agent, trained with multi-objective stability regularizers, navigate an immutable rugged 3D terrain environment (comprising multi-elevation spherical rock rises, plane transitions, and a 15-degree inclined slope) while maintaining torso roll/pitch attitude variance below 0.025 rad² and achieving a traversal success rate of at least 85% with under 5% fall rate, significantly outperforming an unregularized forward-speed baseline?

A complete, convincing answer will provide:
1. A trained neural policy checkpoint (`learned_policy`) exhibiting compliant, dynamically stable quad-pedal locomotion across grade changes.
2. A rigorous paired comparison proving statistically significant ($p < 0.01$) reductions in torso angular jitter, ground contact slip, and energy consumption (Cost of Transport) compared to the naive speed-seeking baseline.
3. An ablation study demonstrating which stability criteria (attitude regularization, contact slip penalty, or joint jerk minimization) govern uphill traversal vs transition stability.
4. An interactive HTML5 replay and broadcast-quality annotated video capturing footfall phase dynamics, attitude HUD telemetry, and slope ascent.

```yaml modes
- learn
- compare
```

## Assumptions
- **a_embodiment**: A 12-degree-of-freedom quadruped robot morphology (4 limbs, 3 actuated revolute joints per limb: hip roll, hip pitch, knee pitch; nominal mass 12.5 kg) provides the multi-point polygon of support required for traversing non-planar multi-elevation rocky terrain. *Source:* designer_default. *Impact if wrong:* high.
- **a_terrain_immutability**: The MuJoCo world stage (`world.xml`) is immutable. Topographical features consist of a base plane `floor` ($50 \times 50 \times 0.1$ m), two convex spherical rock formations (`hill1` radius 8.0 m at `[5, 5, -4]`, `hill2` radius 12.0 m at `[-8, -4, -6]`), and an inclined ramp (`slope`, $6 \times 8 \times 0.5$ m at `[0, 10, 2]` with $15^\circ$ pitch). *Source:* world_file. *Impact if wrong:* high.
- **a_surface_conditions**: In accordance with the visual reference (`references/hillside_town.jpg`), which portrays sloped stone walkways under damp/rain conditions, the contact interface exhibits variable friction with dry rock baseline $\mu = 1.0$ and wet stone patches modeled as $\mu \in [0.4, 0.7]$. *Source:* reference. *Impact if wrong:* medium.
- **a_control_frequency**: Control actions are dispatched at 50 Hz ($dt_{\text{ctrl}} = 0.02$ s), subsampling the underlying MuJoCo RK4 physics integration running at 500 Hz ($dt_{\text{sim}} = 0.002$ s). *Source:* world_file. *Impact if wrong:* low.
- **a_actuator_limits**: Actuators operate under realistic torque saturation limits ($\tau_{\max} = 35.0$ N·m) with velocity limits ($\dot{q}_{\max} = 21.0$ rad/s) based on brushless DC quasi-direct-drive actuators commonly used in modern quadruped platforms (e.g., Unitree A1 / MIT Cheetah). *Source:* web_research (Bledt et al., 2018, "MIT Cheetah 3: Design and Control of a Robust, Dynamic Quadruped Robot"). *Impact if wrong:* medium.
- **a_termination_bounds**: Episodes terminate early upon unrecoverable instability: torso z-elevation falling below $z_{\min} = 0.18$ m, or torso tilt angle relative to local terrain normal exceeding $0.785$ rad ($45^\circ$). Maximum episode length is 1,000 control steps (20.0 s). *Source:* designer_default. *Impact if wrong:* medium.

## World, Anchors & Overlays
The stage is defined entirely by `world.xml`:
- Scale: Metric (meters, kilograms, seconds).
- Gravity: Native MuJoCo vector $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$.
- Integrator: Runge-Kutta 4th order (`RK4`), timestep $0.002$ s.
- Geoms:
  - `floor`: Plane geom ($50 \times 50$ m) at elevation $z = 0$.
  - `hill1`: Sphere geom (radius 8.0 m) at pos `(5, 5, -4)`; apex rises to $z = +4.0$ m at coordinates `(5, 5)`.
  - `hill2`: Sphere geom (radius 12.0 m) at pos `(-8, -4, -6)`; apex rises to $z = +6.0$ m at coordinates `(-8, -4)`.
  - `slope`: Box ramp ($6 \times 8 \times 0.5$ m) at pos `(0, 10, 2)` tilted with `euler="15 0 0"`, forming an ascending ramp from $y \approx 6.0$ m ($z \approx 0.9$ m) to $y \approx 14.0$ m ($z \approx 3.0$ m).
- Existing sites:
  - `start_site`: Located at `(0, 0, 0.1)`, size `(0.3, 0.3, 0.05)`, defining the agent spawn anchor.

Anchors declared for navigation waypoints, goals, and sensory frames:

```yaml anchors
- name: start_site
  kind: site
  status: exists
- name: waypoint_flank_hill1
  kind: site
  status: create_as_overlay
- name: waypoint_slope_entry
  kind: site
  status: create_as_overlay
- name: waypoint_slope_summit
  kind: site
  status: create_as_overlay
```

Overlays injected onto the immutable world:

```yaml overlays
- id: e_quadruped_agent
  kind: subject_part
  anchor: start_site
- id: e_goal_summit_beacon
  kind: marker
  anchor: waypoint_slope_summit
- id: e_nav_corridor_markers
  kind: marker
  anchor: waypoint_slope_entry
- id: e_chase_camera
  kind: camera
  anchor: start_site
```

## Subject
The subject is a learned continuous-control locomotion policy for a 12-DoF quadruped traversing rugged terrain. We compare three distinct candidate policies embodying different optimization principles:

1. `c_baseline_speed_ppo` (Baseline): Standard model-free PPO trained with a conventional forward-progress reward ($r = v_x - 0.001\|\tau\|^2 + r_{\text{alive}}$). This naive policy optimizes for forward speed without attitude stabilization or foot slip penalties, typically resulting in bounding, excessive pitching, foot bouncing, and tumbling on inclined grade transitions.
2. `c_stability_curriculum_ppo` (Candidate A): PPO policy trained using an augmented multi-objective reward structure that explicitly optimizes locomotion stability:
   - Pitch/roll attitude stability penalty: $-w_{\text{att}}(\theta_{\text{pitch}}^2 + \theta_{\text{roll}}^2)$ relative to the terrain gradient.
   - Angular velocity damping: $-w_{\omega}\|\boldsymbol{\omega}_{\text{torso}}\|^2$.
   - Contact slip mitigation: $-w_{\text{slip}}\sum_{i=1}^4 \|\mathbf{v}_{\text{foot}, i}^{xy}\| \cdot \mathbb{I}(F_{N, i} > 5\text{ N})$.
   - Smoothness penalty: $-w_{\text{jerk}}\|\mathbf{a}_t - \mathbf{a}_{t-1}\|^2$.
   - Trained over an automated curriculum progressing from flat ground to sphere flanks and full $15^\circ$ slope ascents.
3. `c_adaptive_sac` (Candidate B): Maximum-entropy Soft Actor-Critic (SAC) agent trained with the same stability-augmented reward formulation. SAC's entropy-regularized exploration and off-policy sample efficiency enable it to discover compliant, energy-efficient joint impedance profiles.

```yaml subject
kind: policy
source: generated
baseline: c_baseline_speed_ppo
```

## Scenario
The agent is placed at `start_site` with heading oriented along the $+y$ axis towards the `slope` obstacle, navigating past the western flank of `hill1`. Each evaluation rollout lasts up to 20.0 s (1,000 control steps) or until termination.

- **Fixed factors:** Gravity vector $(0, 0, -9.81)\text{ m/s}^2$, MuJoCo integration timestep ($0.002$ s), obstacle positions and dimensions, quadruped mass and kinematic dimensions.
- **Varying factors across evaluations:** Initial heading yaw perturbation $\psi_0 \sim \mathcal{U}(-15^\circ, +15^\circ)$, initial center-of-mass height perturbation $\Delta z_0 \sim \mathcal{U}(-0.02, +0.02)$ m, initial joint angle noise $\Delta q_0 \sim \mathcal{N}(0, 0.02\text{ rad})$.
- **Perturbed factors for robustness testing:**
  - Lateral impulsive push perturbations: Torso force perturbation impulses of magnitude $F_{\text{push}} \in [15, 30]$ N applied for duration $\Delta t = 0.15$ s at step $t = 250$ (simulating sudden external wind gusts or rocky surface stumbling).
  - Ground friction coefficient variation: Surface tangential friction swept across $\mu \in [0.4, 1.2]$ to reflect wet cobblestone vs dry coarse rock surfaces.
  - Held-out terrain route: Navigation trajectory redirected along an alternate path crossing the steeper shoulder of `hill1` to verify generalization beyond the primary slope approach.

```yaml scenario
kind: sweep
perturbed:
  - lateral_impulse_force
  - ground_friction_coefficient
  - heading_yaw_offset
```

## Evaluator
The evaluation framework uses MuJoCo RK4 simulation (`kernel.sim` / `AutoMuJoCoEnv`) orchestrated with vectorized rollout workers (`make_vec`):

1. **Physics Engine (`mujoco`, native):** Resolves 3D multi-body contact dynamics, Coulomb friction cones, joint angle limits, and restitution at 500 Hz ($dt = 0.002$ s).
2. **Actor Control Loop (`rl`, native):** Executes at 50 Hz ($dt_{\text{ctrl}} = 0.02$ s, 10 simulation substeps). Observes a 48-dimensional proprioceptive vector:
   - Torso orientation quaternion $\mathbf{q}_{\text{att}} \in \mathbb{R}^4$ and torso linear/angular velocity $\mathbf{v}, \boldsymbol{\omega} \in \mathbb{R}^6$.
   - Joint angles and joint velocities $(\mathbf{q}_{\text{joint}}, \dot{\mathbf{q}}_{\text{joint}}) \in \mathbb{R}^{24}$.
   - Previous action vector $\mathbf{a}_{t-1} \in \mathbb{R}^{12}$.
   - Binary foot contact states $c_i \in \{0, 1\}^4$.
   - Target waypoint heading vector in body frame $\mathbf{d}_{\text{waypoint}} \in \mathbb{R}^2$.
   Outputs 12 normalized continuous PD target joint angle deviations $\mathbf{a}_t \in [-1, 1]^{12}$, converted to actuator torques via:
   $$\tau = K_p (q_{\text{nominal}} + a_t \cdot \Delta q_{\max} - q) - K_d \dot{q}$$
   with stiffness $K_p = 40.0\text{ N}\cdot\text{m/rad}$ and damping $K_d = 2.0\text{ N}\cdot\text{m}\cdot\text{s/rad}$.
3. **Telemetry & Metric Engine (`rule_engine`, native):** Collects synchronous time-series telemetry at 50 Hz: torso pose, linear acceleration, instantaneous mechanical power, normal contact forces, and foot slip velocities.
4. **Learning Engine (`rl`, native):** Implements vectorized continuous PPO and SAC architectures with actor and critic multi-layer perceptrons (2 hidden layers of 256 units, ELU activations, orthogonal weight initialization).

```yaml components
- id: physics
  kind: mujoco
  role: High-fidelity RK4 dynamic integration of 12-DoF quadruped kinematics, contact forces, and terrain collisions
  fidelity: native
- id: rl_controller
  kind: rl
  role: 50 Hz continuous policy inference computing joint impedance targets from sensory telemetry
  fidelity: native
- id: telemetry_logger
  kind: rule_engine
  role: Synchronous logging of attitude variance, contact dynamics, slip velocity, and mechanical work
  fidelity: native
```

### What this simulation can and cannot tell you
This simulation accurately models multi-rigid-body dynamics, foot-terrain collision impulses, torque saturation limits, and dynamic gyroscopic balance on rigid geometric surfaces under Newtonian physics. It cannot capture non-rigid terrain deformation (such as gravel shifting, loose scree displacement, or soil compaction), hydrodynamic lubrication of standing water puddles (which is represented strictly via reduced Coulomb friction coefficients), or motor thermal derating under prolonged high-torque uphill climbs.

## Metrics
- **m_success_rate** (ratio): Fraction of rollouts where the agent successfully reaches the summit waypoint (`waypoint_slope_summit` at elevation $z \ge 2.8$ m) within 20.0 seconds without triggering early termination. Data source: episode stats. Range [0.0, 1.0].
- **m_torso_pitch_variance** (rad²): Variance of the torso pitch angle relative to the local terrain slope gradient over the active trajectory. Computed as $\frac{1}{N}\sum_{t=1}^N (\theta_{\text{pitch}, t} - \bar{\theta}_{\text{slope}})^2$. Data source: telemetry channel (`torso_pitch`). Lower indicates superior stability.
- **m_torso_roll_variance** (rad²): Variance of the torso roll angle relative to the gravity horizontal over the active trajectory. Computed as $\frac{1}{N}\sum_{t=1}^N \theta_{\text{roll}, t}^2$. Data source: telemetry channel (`torso_roll`). Lower indicates superior lateral stability.
- **m_angular_velocity_jitter** (rad²/s²): Mean squared torso rotational velocity $\frac{1}{N}\sum_{t=1}^N \|\boldsymbol{\omega}_t\|^2$. Data source: telemetry channel (`imu_gyro`). Quantifies high-frequency shaking and body jerk.
- **m_foot_slip_distance** (m): Cumulative horizontal displacement of feet while in contact with terrain surfaces under significant loading ($F_N \ge 5.0$ N), normalized by total distance traveled: $\frac{1}{d_{\text{total}}} \sum_{i=1}^4 \int \|\mathbf{v}_{\text{foot}, i}^{xy}\| \mathbb{I}(F_{N,i} \ge 5\text{ N}) dt$. Data source: contact telemetry. Lower indicates superior traction.
- **m_cot** (dimensionless): Mechanical Cost of Transport, computed as $\text{CoT} = \frac{\sum_{t=1}^N \sum_{j=1}^{12} |\tau_{j,t} \dot{q}_{j,t}| \Delta t}{M_{\text{total}} \cdot g \cdot d_{\text{traversed}}}$. Data source: actuator telemetry. Lower indicates higher energetic efficiency.
- **m_fall_rate** (ratio): Fraction of episodes terminating early due to torso ground collision ($z < 0.18$ m) or excessive tilt ($> 45^\circ$). Data source: episode stats. Range [0.0, 1.0].
- **m_mean_velocity** (m/s): Average forward progression speed towards the target summit waypoint along the planned path. Data source: trajectory coordinates.

```yaml success_criteria
- id: sc_success_rate
  metric: m_success_rate
  op: ">="
  value: 0.85
  statement: Traversals must reach the slope summit in at least 85% of evaluation episodes.
- id: sc_pitch_stability
  metric: m_torso_pitch_variance
  op: "<="
  value: 0.025
  statement: Torso pitch variance relative to slope must not exceed 0.025 rad².
- id: sc_roll_stability
  metric: m_torso_roll_variance
  op: "<="
  value: 0.015
  statement: Torso roll variance must remain at or below 0.015 rad².
- id: sc_fall_rate
  metric: m_fall_rate
  op: "<="
  value: 0.05
  statement: Early termination fall rate must not exceed 5% across validation seeds.
- id: sc_foot_slip
  metric: m_foot_slip_distance
  op: "<="
  value: 0.12
  statement: Contact slip distance must be less than 0.12 m per meter of forward travel.
```

## Answer Rule
The experiment operates in `learn` and `compare` modes. The winning policy is selected using the `learned_policy` rule:

```yaml answer_rule
kind: learned_policy
primary_metrics:
  - m_success_rate
  - m_torso_pitch_variance
  - m_torso_roll_variance
  - m_foot_slip_distance
  - m_cot
```

A policy candidate is eligible only if it satisfies all 5 success criteria (`sc_success_rate`, `sc_pitch_stability`, `sc_roll_stability`, `sc_fall_rate`, `sc_foot_slip`). Among qualifying policies, the optimal policy is selected by minimizing the composite instability-energy objective:
$$J = \text{CoT} + 40.0 \cdot (m_{\text{pitch\_var}} + m_{\text{roll\_var}}) + 5.0 \cdot m_{\text{foot\_slip}}$$

Statistical superiority over `c_baseline_speed_ppo` is tested using a two-sided paired Student's t-test ($p < 0.01$) across 30 paired validation runs. If no candidate policy satisfies all success criteria, the report will document the failure boundary (e.g. inability to negotiate the $15^\circ$ slope transition without exceeding the pitch threshold), designate the closest policy as a qualified negative result, and report exact margin-to-threshold deficits.

## Evidence Standard
1. **Sanity checks (Hard Fail Conditions):**
   - Physics simulation sanity: Terminate run immediately if any state variable contains `NaN` or `Inf`, if foot-ground penetration exceeds $3.0$ mm, or if kinetic energy increases instantaneously without actuator work ($\Delta E_{\text{kin}} > \int \tau \dot{q} dt + 5.0\text{ J}$).
   - Policy sanity: Verify non-zero joint motion (reject degenerate standing postures) and verify policy entropy does not collapse to zero before step 100,000.
2. **Confirmation:**
   - The selected policy must be validated across 5 distinct seeds (`validation: [201, 202, 203, 204, 205]`) entirely disjoint from training seeds.
   - Evaluated across 30 total episodes per candidate (6 episodes per validation seed). The winning policy must satisfy all success criteria on the validation seed ensemble.
3. **Robustness:**
   - Perturbation sweep: Evaluate the winning policy under lateral impulse pushes ($15\text{ N}, 20\text{ N}, 25\text{ N}, 30\text{ N}$) and reduced friction ($\mu \in [0.4, 1.2]$). Results must report traversal success rate with 95% Clopper-Pearson binomial confidence intervals.
4. **Ablation Study:**
   - To prove why the stability policy succeeds, evaluate three ablated variants of `c_stability_curriculum_ppo`:
     - Ablation 1 (No attitude penalty): Remove pitch and roll variance penalties ($w_{\text{att}} = 0$).
     - Ablation 2 (No slip penalty): Remove foot contact slip velocity penalty ($w_{\text{slip}} = 0$).
     - Ablation 3 (No jerk penalty): Remove joint acceleration / torque change penalty ($w_{\text{jerk}} = 0$).

## Budget & Provenance
The simulation utilizes vectorized headless MuJoCo environments (`AutoMuJoCoEnv`, 16 parallel workers). Training 1,500,000 environment steps requires approximately 18 minutes of wall-clock time. Validation rollouts across all seeds and ablation sweeps require approximately 7 minutes.

```yaml budget
max_runs: 180
max_wall_clock_min: 35
max_revision_rounds: 2
```

```yaml seeds
master: 42
search:
  - 101
  - 102
  - 103
validation:
  - 201
  - 202
  - 203
  - 204
  - 205
```

## Deliverables
- Deployable PyTorch policy network checkpoint (`artifacts/best_policy.pt`).
- High-definition video showing side-by-side traversal and stability recovery (`artifacts/terrain_navigation.mp4`).
- Standalone interactive HTML5 3D rollout replay with real-time HUD telemetry (`artifacts/replay.html`).
- Comprehensive telemetry log containing per-step kinematic and energetic data (`artifacts/telemetry.csv`).
- High-contrast multi-panel comparative telemetry and stability chart (`artifacts/stability_comparison.png`).
- Formal scientific experiment report leading with executive summary and statistical evidence (`artifacts/report.md`).
- Deterministic reproduction rerun script (`artifacts/rerun.py`).

```yaml deliverables
- id: d_policy_checkpoint
  file: artifacts/best_policy.pt
  type: policy
  required: true
  acceptance:
    - Serialized PyTorch model checkpoint (.pt) loading cleanly with torch.jit or torch.load.
    - Successfully reproduces deterministic actions on test observation inputs with inference latency under 2.0 ms.
- id: d_navigation_video
  file: artifacts/terrain_navigation.mp4
  type: video
  required: true
  acceptance:
    - 1080p MP4 video (H.264, 30 fps) showing the quadruped navigating from start_site across hill flanks and ascending the 15-degree slope.
    - Features side-by-side comparative split screen: naive baseline tumbling vs stabilized policy climbing.
    - Includes telemetry HUD overlay showing real-time pitch, roll, contact switches, and forward velocity.
- id: d_interactive_replay
  file: artifacts/replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Self-contained HTML5/WebGL interactive replay generated via record_rollout_replay.
    - Features timeline playback scrubber, 3D orbit/pan/zoom camera controls, and synchronized attitude graphs.
- id: d_telemetry_table
  file: artifacts/telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - CSV format with complete column headers: time_s, episode_id, policy_id, pos_x, pos_y, pos_z, pitch_rad, roll_rad, yaw_rad, gyro_x, gyro_y, gyro_z, foot_slip_m, cot, contact_fl, contact_fr, contact_rl, contact_rr.
    - Minimum 5,000 logged timesteps covering evaluation runs across all validation seeds.
- id: d_stability_chart
  file: artifacts/stability_comparison.png
  type: chart
  required: true
  acceptance:
    - Multi-panel annotated plot (minimum 300 DPI) displaying (1) Pitch & Roll Variance, (2) Foot Slip Distance, (3) Cost of Transport (CoT), and (4) Robustness under Lateral Push Perturbations.
    - Direct line labels, error bars (95% CI), explicit units on axes, and marked success criteria thresholds.
- id: d_experiment_report
  file: artifacts/report.md
  type: report
  required: true
  acceptance:
    - Executive summary stating whether hypotheses were confirmed and reporting primary metrics.
    - Paired Student's t-test statistical analysis table comparing baseline vs candidates.
    - Ablation breakdown documenting the impact of individual stability reward terms.
    - Limitations and sim-to-real transfer considerations paragraph.
- id: d_rerun_script
  file: artifacts/rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Executable Python script (python artifacts/rerun.py) executing headless rollouts of the saved checkpoint.
    - Evaluates the policy on validation seeds and outputs a verification summary confirming metric reproducibility within 2%.
```

## Presentation
The deliverables present a coherent narrative progression:
1. **The Core Challenge:** An establishing camera fly-through showing the terrain contours—the flat transition zone, the spherical hill shoulders, and the steep $15^\circ$ ramp obstacle.
2. **Failure Analysis of Naive Control:** Side-by-side video and attitude phase-plane charts illustrating how the unregularized baseline `c_baseline_speed_ppo` accumulates severe pitch oscillations at the ramp foot, loses traction, slips on wet stone friction ($\mu = 0.5$), and rolls onto its side.
3. **Stabilized Locomotion Mastery:** Video and telemetry showcasing `c_stability_curriculum_ppo` executing compliant leg retraction, maintaining a level torso attitude aligned with the slope gradient, dampening impact spikes, and successfully reaching the summit beacon.
4. **Data Visualization Aesthetic:**
   - Palette: Deep charcoal base (`#1E222A`), baseline indicator in muted crimson (`#D9534F`), stabilized policy in vibrant seafoam teal (`#2A9D8F`), and SAC candidate in amber gold (`#E9C46A`).
   - Typography: Clean sans-serif formatting with direct curve annotations replacing cluttered legends.
   - Camera plan:
     - Shot 1 (Tracking follow-cam): Third-person tracking at $3.5$ m distance, $25^\circ$ elevation angle, following the quadruped from `start_site` to slope entry.
     - Shot 2 (Orthographic lateral elevation): Lateral profile view locking onto the $15^\circ$ ramp ascent, emphasizing torso attitude leveling relative to the ground incline.
     - Shot 3 (Close-up footfall slow motion): $0.5\times$ slow-motion view of foot placement on the ramp transition showing zero slip and compliant ankle flexion.

## Review Rubric
- **Correctness Gates (Hard Blockers):**
  - MuJoCo simulation executes cleanly without NaN, Inf, or penetration depth exceeding $3.0$ mm.
  - All 5 success criteria (`sc_success_rate`, `sc_pitch_stability`, `sc_roll_stability`, `sc_fall_rate`, `sc_foot_slip`) are evaluated against logged telemetry data from unseen validation seeds.
  - Policy checkpoint (`artifacts/best_policy.pt`) and rerun script (`artifacts/rerun.py`) execute out-of-the-box and verify reported numbers within $2\%$ margin.
- **Plan vs Delivered:**
  - All 7 deliverables present and meeting exact acceptance criteria.
  - Any deviations from the plan documented in `deviations.md`.
- **Aesthetic Checks:**
  - Navigation video (`terrain_navigation.mp4`): Clean 1080p framing, crisp telemetry HUD, smooth camera motion without clipping geometry (severity: major).
  - Telemetry chart (`stability_comparison.png`): Distinct high-contrast palette, legible axis labels with units, direct curve annotations, clear threshold marker lines (severity: major).
  - Report (`report.md`): Structured sections, executive summary leading with answer, paired statistical significance table, truthful limitations paragraph (severity: major).

## Risks & Mitigations
1. **Reward Hacking via Stationary Freezing:**
   *Risk:* The policy could minimize roll/pitch variance and contact slip to zero by simply refusing to move forward from `start_site`.
   *Mitigation:* The primary success criterion strictly mandates an $85\%$ traversal success rate to the summit beacon with a minimum progression velocity constraint ($v_y \ge 0.45\text{ m/s}$), ensuring motionless behaviors fail automatically.
2. **Contact Chatter and Stiff Solver Instability:**
   *Risk:* Stiff contact solver settings on non-planar sphere and slope meshes might induce high-frequency foot bouncing or contact jitter.
   *Mitigation:* Utilize soft contact constraints with MuJoCo's elliptic friction cones, set solver damping parameters (`solref` and `solimp`), and penalize joint jerk ($\|\mathbf{a}_t - \mathbf{a}_{t-1}\|^2$) during RL training.
3. **Overfitting to Specific Obstacle Coordinates:**
   *Risk:* The neural policy could memorize the exact geometrical offsets of `hill1` and `slope` rather than learning general terrain-adaptive locomotion.
   *Mitigation:* Randomize initial spawn positions ($\pm 0.3$ m in $x, y$), inject heading yaw offsets ($\pm 15^\circ$), apply lateral impulse forces, and evaluate generalization on a held-out traversal route across the shoulder of `hill1`.
