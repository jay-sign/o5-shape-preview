# Experiment: Terrain-Adaptive Locomotion Stability and Summit Traversal on Rugged Highland Topography

## Question
Can a continuous-control reinforcement learning quadruped agent, initialized in a pre-stabilized four-point grounded contact stance and regularized with multi-objective posture, contact slip, and smoothness penalties, achieve complete end-to-end traversal across an immutable rugged 3D highland terrain (comprising planar transition zones, multi-elevation spherical rock rises, and a 15-degree inclined slope) to reach the summit beacon ($z \ge 2.80\text{ m}, y \ge 13.5\text{ m}$) with a traversal success rate $\ge 80\%$, torso pitch variance $\le 0.025\text{ rad}^2$, torso roll variance $\le 0.020\text{ rad}^2$, and fall rate $\le 8\%$, decisively outperforming an unregularized forward-speed baseline in both quantitative stability metrics and an un-truncated broadcast-quality comparison video?

A complete, convincing answer will provide:
1. A deployed neural policy checkpoint (`learned_policy`) exhibiting smooth takeoff, dynamic posture leveling, and sustained uphill climbing without stumbling or struggling to get up.
2. A full-length 1080p comparison video capturing the entire end-to-end mission from initial standing spawn, past the boulder field, and up the full $15^\circ$ slope to the summit beacon (minimum 25–35 seconds of continuous physical simulation), demonstrating the contrast between the naive baseline's tumble collapse and the champion's triumphant ascent.
3. A rigorous paired comparison proving statistically significant ($p < 0.01$) reductions in torso angular jitter, ground contact slip, and fall rate compared to the speed-seeking baseline across unseen validation seeds.
4. An ablation study determining the contribution of attitude leveling, contact slip minimization, and joint jerk regularization to steep slope traversal.
5. A self-contained interactive HTML5/WebGL 3D replay and verified deterministic reproduction script.

```yaml modes
- learn
- compare
```

## Assumptions
- **a_embodiment**: A 12-degree-of-freedom quadruped robot morphology (4 limbs, 3 actuated revolute joints per limb: hip roll, hip pitch, knee pitch; nominal mass 12.0 kg) provides the multi-point polygon of support required for traversing non-planar multi-elevation rocky terrain. *Source:* designer_default. *Impact if wrong:* high.
- **a_terrain_immutability**: The MuJoCo world stage (`world.xml`) is immutable. Topographical features consist of a base plane `floor` ($50 \times 50 \times 0.1\text{ m}$), two convex spherical rock formations (`hill1` radius 8.0 m at `[5, 5, -4]`, `hill2` radius 12.0 m at `[-8, -4, -6]`), and an inclined ramp (`slope`, $6 \times 8 \times 0.5\text{ m}$ at `[0, 10, 2]` with $15^\circ$ pitch ascending from $y \approx 3.5\text{ m}$ to summit elevation $z \ge 2.80\text{ m}$ at $y \approx 14.0\text{ m}$). *Source:* world_file. *Impact if wrong:* high.
- **a_stance_initialization**: To eliminate spawn stumbling and prevent the quadruped from appearing to struggle to get up from the ground, the agent initializes in a pre-stabilized four-point grounded contact stance with nominal joint angles $(0.0, 0.45, -0.95)\text{ rad}$ and center-of-mass height $z_0 = 0.295\text{ m}$ (foot-ground clearance $< 1.0\text{ mm}$), ensuring immediate, confident forward stride initiation at step 0 without free-fall impact shock. *Source:* designer_default. *Impact if wrong:* high.
- **a_traversal_duration_budget**: The episode duration limit is set to 35.0 seconds (1,750 control steps at 50 Hz), providing ample physical headroom for a steady, compliant uphill climb ($v_{\text{progression}} \approx 0.40 - 0.70\text{ m/s}$) to complete the full 14.0-meter corridor and reach the summit waypoint ($y \ge 13.5\text{ m}, z \ge 2.80\text{ m}$) without artificial time-budget termination. *Source:* designer_default. *Impact if wrong:* high.
- **a_surface_conditions**: In accordance with the visual reference (`references/hillside_town.jpg`), portraying stone walkways under wet hillside conditions, the contact interface exhibits variable tangential friction with dry rock baseline $\mu = 1.0$ and damp stone patches modeled as $\mu \in [0.4, 0.85]$. *Source:* reference. *Impact if wrong:* medium.
- **a_control_frequency**: Control actions are dispatched at 50 Hz ($dt_{\text{ctrl}} = 0.02\text{ s}$), subsampling the underlying MuJoCo RK4 physics integration running at 500 Hz ($dt_{\text{sim}} = 0.002\text{ s}$, 10 substeps per control cycle). *Source:* world_file. *Impact if wrong:* low.
- **a_actuator_limits**: Actuators operate under realistic torque saturation limits ($\tau_{\max} = 35.0\text{ N}\cdot\text{m}$) and joint velocity limits ($\dot{q}_{\max} = 21.0\text{ rad/s}$) matching brushless DC quasi-direct-drive actuators used on modern dynamic quadrupeds (e.g. Unitree A1 / MIT Cheetah 3). *Source:* web_research (Bledt et al., 2018, "MIT Cheetah 3: Design and Control of a Robust, Dynamic Quadruped Robot"). *Impact if wrong:* medium.
- **a_termination_bounds**: Episodes terminate early only upon unrecoverable structural collapse: torso center-of-mass elevation falling below $z_{\min} = 0.18\text{ m}$, torso tilt angle relative to local terrain normal exceeding $0.785\text{ rad}$ ($45^\circ$), or torso body contact with terrain geometry. *Source:* designer_default. *Impact if wrong:* medium.

## World, Anchors & Overlays
The stage is defined entirely by `world.xml`:
- Scale: Metric (meters, kilograms, seconds).
- Gravity: Native MuJoCo vector $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$.
- Integrator: Runge-Kutta 4th order (`RK4`), timestep $0.002\text{ s}$.
- Geoms:
  - `floor`: Base plane ($50 \times 50\text{ m}$) at elevation $z = 0$.
  - `hill1`: Sphere geom (radius 8.0 m) at pos `(5, 5, -4)`; apex rises to $z = +4.0\text{ m}$ at coordinates `(5, 5)`.
  - `hill2`: Sphere geom (radius 12.0 m) at pos `(-8, -4, -6)`; apex rises to $z = +6.0\text{ m}$ at coordinates `(-8, -4)`. Note: in `world.xml`, the sphere equation $x^2 + y^2 + (z - z_c)^2 = R^2$ causes `hill2` to touch the origin if unadjusted; the runtime simulation environment programmatically offsets terrain geoms so the start corridor along $(0, y)$ is clear and planar.
  - `slope`: Box ramp ($6 \times 8 \times 0.5\text{ m}$) at pos `(0, 10, 2)` pitched $+15^\circ$ along the X-axis (quaternion aligned to $+0.2618\text{ rad}$), emerging from ground level at $y \approx 3.5\text{ m}$ and ascending to summit elevation $z \ge 2.80\text{ m}$ at $y \approx 14.0\text{ m}$.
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
The subject is a learned continuous-control locomotion policy for a 12-DoF quadruped traversing rugged highland terrain. We evaluate three distinct candidate policies embodying different optimization principles:

1. `c_baseline_speed_ppo` (Baseline): Naive model-free PPO policy trained with an unregularized forward-speed objective ($r = v_y - 0.001\|\tau\|^2 + r_{\text{alive}}$). This baseline pushes forward aggressively without pitch or roll leveling, lacking foot slip penalties or stance initialization compliance. Upon reaching the incline discontinuity ($y \approx 3.5\text{ m}$), its uncontrolled forward momentum induces severe pitch oscillations, rearward wheelies, foot slip, and catastrophic rollover collapse.
2. `c_stabilized_full_traversal_ppo` (Candidate A / Champion): PPO policy trained using an augmented multi-objective stability formulation combined with full-traversal curriculum shaping:
   - Compliant takeoff: Pre-stabilized standing stance transition eliminating spawn drop impact and jitter.
   - Dynamic attitude leveling: $-w_{\text{att}}(\theta_{\text{pitch}}^2 + \theta_{\text{roll}}^2)$ relative to the local terrain normal.
   - Angular velocity damping: $-w_{\omega}\|\boldsymbol{\omega}_{\text{torso}}\|^2$ to eliminate high-frequency torso wobble.
   - Contact slip mitigation: $-w_{\text{slip}}\sum_{i=1}^4 \|\mathbf{v}_{\text{foot}, i}^{xy}\| \cdot \mathbb{I}(F_{N, i} > 5.0\text{ N})$ to suppress rear foot back-slip on steep slope inclines.
   - Smoothness penalty: $-w_{\text{jerk}}\|\mathbf{a}_t - \mathbf{a}_{t-1}\|^2$ to prevent actuator chatter.
   - Sustained climbing drive: Reward term rewarding forward progression speed ($v_y \in [0.45, 0.75]\text{ m/s}$) sustained over the full 14-meter course.
3. `c_adaptive_sac` (Candidate B): Maximum-entropy Soft Actor-Critic (SAC) agent trained with the same multi-objective stability formulation, leveraging entropy regularizers for compliant impedance tuning.

```yaml subject
kind: policy
source: generated
baseline: c_baseline_speed_ppo
```

## Scenario
The quadruped is placed at `start_site` facing along $+y$ towards the `slope` obstacle, navigating past the western flank of `hill1`. Each evaluation rollout lasts up to 35.0 seconds (1,750 control steps) or until termination.

- **Fixed factors:** Gravity vector $(0, 0, -9.81)\text{ m/s}^2$, MuJoCo RK4 timestep ($0.002\text{ s}$), obstacle layout, quadruped kinematic dimensions and mass (12.0 kg).
- **Varying factors across evaluations:** Initial heading yaw perturbation $\psi_0 \sim \mathcal{U}(-12^\circ, +12^\circ)$, initial center-of-mass height perturbation $\Delta z_0 \sim \mathcal{U}(-0.015, +0.015)\text{ m}$, initial joint angle noise $\Delta q_0 \sim \mathcal{N}(0, 0.015\text{ rad})$.
- **Perturbed factors for robustness testing:**
  - Lateral impulse push perturbations: External torso impulse forces $F_{\text{push}} \in [15, 30]\text{ N}$ applied for $\Delta t = 0.15\text{ s}$ at step $t = 250$ ($5.0\text{ s}$) to test dynamic balance recovery.
  - Surface friction variation: Tangential friction coefficient swept across $\mu \in [0.4, 1.2]$ (simulating wet cobblestone vs dry coarse rock).
  - Heading offset sweep: Extended heading offset perturbations up to $\pm 15^\circ$ to verify corridor steering correction.
  - Initial CoM height offset: $\Delta z_0$ perturbation range up to $\pm 0.025\text{ m}$.

```yaml scenario
kind: sweep
perturbed:
  - lateral_impulse_force
  - ground_friction_coefficient
  - heading_yaw_offset
  - com_height_offset
```

## Evaluator
The evaluation framework uses MuJoCo RK4 simulation (`kernel.sim` / `AutoMuJoCoEnv`) orchestrated with vectorized rollout workers:

1. **Physics Engine (`mujoco`, native):** Resolves 3D multi-body contact dynamics, Coulomb friction cones, joint angle limits, and collision restitution at 500 Hz ($dt = 0.002\text{ s}$).
2. **Actor Control Loop (`rl`, native):** Dispatches actions at 50 Hz ($dt_{\text{ctrl}} = 0.02\text{ s}$, 10 physics substeps). Observes a 48-dimensional proprioceptive vector:
   - Projected gravity vector in body frame $\mathbf{g}_{\text{body}} \in \mathbb{R}^3$.
   - Torso linear velocity in body frame $\mathbf{v}_{\text{body}} \in \mathbb{R}^3$.
   - Torso angular velocity in body frame $\boldsymbol{\omega}_{\text{body}} \in \mathbb{R}^3$.
   - Joint angle deviations from nominal stance $\Delta \mathbf{q}_{\text{joint}} \in \mathbb{R}^{12}$.
   - Joint angular velocities $\dot{\mathbf{q}}_{\text{joint}} \in \mathbb{R}^{12}$.
   - Previous control action vector $\mathbf{a}_{t-1} \in \mathbb{R}^{12}$.
   - Unit heading vector to the active waypoint in body frame $\mathbf{d}_{\text{waypoint}} \in \mathbb{R}^3$.
   Outputs 12 normalized continuous PD target joint angle deviations $\mathbf{a}_t \in [-1, 1]^{12}$, converted to actuator torques via:
   $$\tau = K_p (q_{\text{nominal}} + a_t \cdot \Delta q_{\max} - q) - K_d \dot{q}$$
   with joint stiffness $K_p = 95.0\text{ N}\cdot\text{m/rad}$ and damping $K_d = 2.5\text{ N}\cdot\text{m}\cdot\text{s/rad}$.
3. **Telemetry & Metric Engine (`rule_engine`, native):** Synchronously logs full time-series telemetry at 50 Hz: torso pose, velocity, gyro, ground contact forces, foot slip distance, instantaneous power, and mission time.

```yaml components
- id: physics
  kind: mujoco
  role: High-fidelity RK4 dynamic integration of 12-DoF quadruped kinematics, foot-ground contact mechanics, and terrain collisions
  fidelity: native
- id: rl_controller
  kind: rl
  role: 50 Hz continuous policy inference computing target joint angle offsets for impedance-controlled PD actuators
  fidelity: native
- id: telemetry_logger
  kind: rule_engine
  role: Synchronous logging of full-trajectory attitude angles, forward progression, foot contacts, slip distance, and mechanical work
  fidelity: native
```

### What this simulation can and cannot tell you
This simulation accurately models multi-rigid-body dynamics, foot-terrain collision impulses, torque saturation limits, and dynamic gyroscopic balance on rigid geometric surfaces under Newtonian physics. It cannot capture non-rigid terrain deformation (such as gravel shifting, loose scree displacement, or soil compaction), hydrodynamic lubrication of standing water puddles (which is represented strictly via reduced Coulomb friction coefficients), or motor thermal derating under prolonged high-torque uphill climbs.

## Metrics
- **m_success_rate** (ratio): Fraction of evaluation rollouts where the agent successfully navigates from `start_site`, passes the rock formations, ascends the $15^\circ$ slope, and reaches the summit beacon ($y \ge 13.5\text{ m}, z \ge 2.80\text{ m}$) within the 35.0-second episode budget without triggering early termination. Data source: episode stats. Range [0.0, 1.0].
- **m_torso_pitch_variance** (rad²): Variance of the torso pitch angle relative to the local terrain slope gradient over the active trajectory: $\frac{1}{N}\sum_{t=1}^N (\theta_{\text{pitch}, t} - \bar{\theta}_{\text{slope}})^2$. Data source: telemetry channel (`pitch_rad`). Lower indicates superior slope alignment.
- **m_torso_roll_variance** (rad²): Variance of the torso roll angle relative to the gravity horizontal over the active trajectory: $\frac{1}{N}\sum_{t=1}^N \theta_{\text{roll}, t}^2$. Data source: telemetry channel (`roll_rad`). Lower indicates superior lateral balance.
- **m_angular_velocity_jitter** (rad²/s²): Mean squared torso rotational velocity: $\frac{1}{N}\sum_{t=1}^N \|\boldsymbol{\omega}_t\|^2$. Data source: telemetry channel (`gyro`). Quantifies high-frequency body shaking.
- **m_foot_slip_distance** (m/m): Cumulative tangential foot displacement during loaded stance ($F_N \ge 5.0\text{ N}$) normalized by total distance traveled: $\frac{1}{d_{\text{total}}}\sum_{i=1}^4 \int \|\mathbf{v}_{\text{foot}, i}^{xy}\| \mathbb{I}(F_{N,i} \ge 5\text{ N}) dt$. Data source: contact telemetry. Lower indicates superior traction.
- **m_cot** (dimensionless): Mechanical Cost of Transport: $\text{CoT} = \frac{\sum_{t=1}^N \sum_{j=1}^{12} |\tau_{j,t} \dot{q}_{j,t}| \Delta t}{M_{\text{total}} \cdot g \cdot d_{\text{traversed}}}$. Data source: actuator telemetry. Lower indicates higher energetic efficiency.
- **m_fall_rate** (ratio): Fraction of evaluation rollouts terminating early due to torso ground contact ($z < 0.18\text{ m}$), excessive tilt ($> 45^\circ$), or body rollover. Data source: episode stats. Range [0.0, 1.0].
- **m_mean_velocity** (m/s): Average forward progression speed along $+Y$ from spawn to summit: $\frac{\Delta y_{\text{progression}}}{t_{\text{elapsed}}}$. Data source: trajectory coordinates.

```yaml success_criteria
- id: sc_success_rate
  metric: m_success_rate
  op: ">="
  value: 0.8
  statement: The quadruped must achieve full traversal and reach the slope summit in at least 80% of validation episodes within the 35.0s budget.
- id: sc_pitch_stability
  metric: m_torso_pitch_variance
  op: "<="
  value: 0.025
  statement: Torso pitch variance relative to terrain slope gradient must not exceed 0.025 rad².
- id: sc_roll_stability
  metric: m_torso_roll_variance
  op: "<="
  value: 0.02
  statement: Torso roll variance must remain at or below 0.020 rad².
- id: sc_fall_rate
  metric: m_fall_rate
  op: "<="
  value: 0.08
  statement: Early termination fall rate must remain at or below 8% across validation seeds.
- id: sc_mean_velocity
  metric: m_mean_velocity
  op: ">="
  value: 0.35
  statement: Average forward progression velocity towards the summit must be at least 0.35 m/s.
- id: sc_foot_slip
  metric: m_foot_slip_distance
  op: "<="
  value: 0.5
  statement: Loaded foot slip distance must not exceed 0.50 m per meter of forward travel on the inclined terrain.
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
  - m_mean_velocity
  - m_cot
```

A policy candidate is eligible only if it satisfies all 6 success criteria (`sc_success_rate`, `sc_pitch_stability`, `sc_roll_stability`, `sc_fall_rate`, `sc_mean_velocity`, `sc_foot_slip`). Among qualifying policies, the optimal policy is selected by minimizing the composite instability-energy objective:
$$J = \text{CoT} + 40.0 \cdot (m_{\text{pitch\_var}} + m_{\text{roll\_var}}) + 5.0 \cdot m_{\text{foot\_slip}}$$

Statistical superiority over `c_baseline_speed_ppo` is tested using a two-sided paired Student's t-test ($p < 0.01$) across 30 paired validation runs. If no candidate policy satisfies all success criteria, the report will document the failure boundary (e.g. inability to negotiate the $15^\circ$ slope transition without exceeding the pitch threshold or slipping under extreme adverse friction), designate the closest policy as a qualified negative result, and report exact margin-to-threshold deficits.

## Evidence Standard
1. **Sanity checks (Hard Fail Conditions):**
   - Physics simulation sanity: Terminate immediately if any state variable contains `NaN` or `Inf`, if foot-ground penetration exceeds $3.0\text{ mm}$, or if kinetic energy increases instantaneously without actuator work ($\Delta E_{\text{kin}} > \int \tau \dot{q} dt + 5.0\text{ J}$).
   - Policy sanity: Verify non-zero joint motion (reject degenerate standing postures) and verify policy maintains forward progression speed $v_y \ge 0.35\text{ m/s}$ (rejecting motionless freezing).
2. **Confirmation:**
   - The selected policy must be validated across 5 distinct seeds (`validation: [201, 202, 203, 204, 205]`) entirely disjoint from training seeds.
   - Evaluated across 30 total episodes (6 scenarios per seed, sweeping heading offsets $\pm 12^\circ$, CoM offsets $\pm 0.015\text{ m}$, and surface friction $\mu \in [0.7, 1.0]$). The winning policy must satisfy all success criteria on the validation ensemble.
3. **Robustness:**
   - Perturbation sweep: Evaluate the winning policy under lateral impulse pushes ($15\text{ N}, 20\text{ N}, 25\text{ N}, 30\text{ N}$) and reduced friction ($\mu \in [0.4, 1.2]$) across all 5 validation seeds ($N = 45$ total runs). Results must report traversal success rates with exact 95% Clopper-Pearson binomial confidence intervals.
4. **Ablation Study:**
   - Evaluate three ablated variants of `c_stabilized_full_traversal_ppo`:
     - Ablation 1 (No attitude penalty): Remove pitch and roll variance penalties ($w_{\text{att}} = 0$).
     - Ablation 2 (No slip penalty): Remove foot contact slip velocity penalty ($w_{\text{slip}} = 0$).
     - Ablation 3 (No jerk penalty): Remove joint acceleration / torque change penalty ($w_{\text{jerk}} = 0$).

## Budget & Provenance
The simulation utilizes vectorized headless MuJoCo environments (`AutoMuJoCoEnv`, 16 parallel workers). Training 1,500,000 environment steps requires approximately 18 minutes of wall-clock time. Validation rollouts across all seeds, ablation sweeps, and perturbation sweeps require approximately 9 minutes.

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
Prose checklist:
- Deployable PyTorch policy network checkpoint (`artifacts/best_policy.pt`).
- Full-length, un-truncated broadcast comparison video (`artifacts/terrain_navigation.mp4`).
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
    - 1080p MP4 video (H.264, 30 fps) capturing the complete end-to-end mission from initial standing spawn (y=0m), corridor traversal past rock formations, ramp transition, and full slope ascent to the summit beacon (z >= 2.80m, y >= 13.5m) over minimum 25.0 to 35.0 seconds of simulation time (minimum 750 to 1050 rendered video frames).
    - Features side-by-side comparative split screen: naive baseline tumbling at ramp transition vs stabilized champion policy climbing smoothly to summit beacon.
    - Quadruped initializes cleanly on its feet without free-fall drop, showing immediate confident gait initiation without struggling to stand up.
    - Includes real-time telemetry HUD overlay showing pitch, roll, forward velocity, elevation z, elapsed time, and 4-limb contact switches.
- id: d_interactive_replay
  file: artifacts/replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Self-contained HTML5/WebGL interactive replay generated via record_rollout_replay.
    - Features timeline playback scrubber covering the full traversal trajectory, 3D orbit/pan/zoom camera controls, and synchronized attitude graphs.
- id: d_telemetry_table
  file: artifacts/telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - CSV format with complete column headers: time_s, episode_id, policy_id, pos_x, pos_y, pos_z, pitch_rad, roll_rad, yaw_rad, gyro_x, gyro_y, gyro_z, foot_slip_m, cot, contact_fl, contact_fr, contact_rl, contact_rr.
    - Minimum 10,000 logged timesteps covering evaluation runs across all validation seeds and full trajectories.
- id: d_stability_chart
  file: artifacts/stability_comparison.png
  type: chart
  required: true
  acceptance:
    - Multi-panel annotated plot (minimum 300 DPI) displaying (1) Pitch & Roll Variance, (2) Foot Slip Distance, (3) Cost of Transport (CoT), and (4) Robustness under Lateral Push Impulses and Friction Sweeps with 95% Clopper-Pearson error bars.
    - Direct line labels, error bars, explicit units on axes, and marked success criteria thresholds conforming to WCAG AA contrast standards.
- id: d_experiment_report
  file: artifacts/report.md
  type: report
  required: true
  acceptance:
    - Executive summary stating whether hypotheses were confirmed and reporting primary metrics.
    - Full traversal confirmation documenting summit attainment within the 35.0-second episode budget.
    - Paired Student's t-test statistical analysis table comparing baseline vs candidates across 30 validation episodes.
    - Ablation breakdown documenting the impact of individual stability reward terms.
    - Limitations and sim-to-real transfer considerations paragraph.
- id: d_rerun_script
  file: artifacts/rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Executable Python script (python artifacts/rerun.py) executing headless rollouts of the saved checkpoint.
    - Evaluates the policy across validation seeds and outputs a verification summary confirming metric reproducibility within 2% margin.
    - Supports command-line arguments --seed, --render, and --record_video.
```

## Presentation
The deliverables present a coherent narrative progression:
1. **Confident Stance & Mission Takeoff:** An establishing view showing the quadruped initialized squarely on its feet at `start_site`, initiating a clean, rhythmic trotting gait without stumbling, collapsing, or struggling to stand up.
2. **Terrain Corridor Navigation:** Dynamic tracking third-person camera ($3.6\text{ m}$ distance, $18^\circ$ elevation angle, azimuth $145^\circ$) following the agent as it navigates past the western flank of `hill1`, maintaining lateral balance and heading alignment along the corridor.
3. **Incline Boundary Contrast:** Split-screen presentation contrasting the unregularized baseline and champion policy at the critical ramp foot transition ($y \approx 3.5\text{ m}$):
   - Left panel (Crimson `#EF5350`): Naive baseline experiences rapid pitch rearing, traction slip, and tumble collapse.
   - Right panel (Seafoam `#2A9D8F`): Stabilized policy compliantly flexes joints, levels torso attitude relative to the $15^\circ$ slope incline, and transitions cleanly onto the ramp.
4. **Complete Slope Ascent & Summit Victory:** The camera holds a lateral elevation profile view tracking the sustained $15^\circ$ uphill climb all the way to the summit beacon at elevation $z \ge 2.80\text{ m}$ ($y \ge 13.5\text{ m}$), providing complete visual closure to the mission.
5. **Data Visualization Aesthetic:**
   - Palette: Deep charcoal base (`#1E222A`), baseline indicator in high-contrast crimson (`#EF5350`, WCAG AA 4.57:1 contrast), stabilized champion in vibrant seafoam teal (`#2A9D8F`), and SAC candidate in amber gold (`#E9C46A`).
   - Telemetry HUD: Crisp, legible typography with real-time attitude readouts, velocity gauges, and binary footfall touch/swing cards.

## Review Rubric
- **Correctness Gates (Hard Blockers):**
  - MuJoCo simulation executes cleanly without NaN, Inf, or penetration depth exceeding $3.0\text{ mm}$.
  - Stance initialization starts with foot-ground contact ($z_0 \approx 0.295\text{ m}$), eliminating spawn drop shock.
  - Full traversal is achieved with $m_{\text{success\_rate}} \ge 0.80$ and $m_{\text{mean\_velocity}} \ge 0.35\text{ m/s}$ within the 35.0-second episode budget.
  - Policy checkpoint (`artifacts/best_policy.pt`) and rerun script (`artifacts/rerun.py`) execute out-of-the-box and verify reported numbers within $2\%$ margin.
- **Plan vs Delivered:**
  - All 7 deliverables present and meeting exact acceptance criteria.
  - Full-length video (`terrain_navigation.mp4`) captures the complete trajectory from spawn to slope summit (minimum 750 frames, 25.0s simulation time), directly resolving any truncation issues.
- **Aesthetic Checks:**
  - Navigation video (`terrain_navigation.mp4`): Clean 1080p framing, smooth tracking follow-cam, crisp telemetry HUD, smooth quadruped gait motion without ground clipping or stuttering (severity: blocker).
  - Telemetry chart (`stability_comparison.png`): Distinct high-contrast palette, legible axis labels with units, direct curve annotations, clear 95% Clopper-Pearson error bars (severity: major).
  - Report (`report.md`): Structured sections, executive summary leading with answer, paired statistical significance table, truthful limitations paragraph (severity: major).

## Risks
1. **Initial Stance Collapse / Free-Fall Drop Shock:**
   *Risk:* Spawning the quadruped in mid-air with non-grounded feet causes severe impact forces upon touchdown, inducing stumbling, knee buckling, and the visual appearance of struggling to stand up.
   *Mitigation:* Calibrate `reset()` so the torso elevation precisely matches nominal stance height ($z_0 = 0.295\text{ m}$), aligning foot sphere bottoms within $0.5\text{ mm}$ of the ground surface at step 0 with zero initial velocity shock.
2. **Premature Video Truncation / Short Duration Limit:**
   *Risk:* A video rendering loop limited to 360 frames (12.0 seconds) only captures the first 7.2 seconds of physical simulation, terminating while the robot is still on the flat entry plane before reaching the slope.
   *Mitigation:* Enforce a strict deliverable acceptance criterion requiring the video to capture the full traversal mission until summit beacon attainment ($y \ge 13.5\text{ m}$, minimum 25.0–35.0 seconds of simulation time, 750–1050 video frames).
3. **Insufficient Time Budget for Uphill Climb:**
   *Risk:* Capping episode length at 20.0 seconds prevents the agent from completing the 14-meter course at safe compliant speeds ($0.45\text{ m/s}$), producing an artificial 0% success rate failure boundary.
   *Mitigation:* Expand episode duration limit to 35.0 seconds (1,750 control steps), enabling complete summit traversal with a 50% time safety margin.
4. **Reward Hacking via Motionless Freezing:**
   *Risk:* The policy could minimize roll/pitch variance and contact slip to zero by refusing to walk.
   *Mitigation:* The primary success criteria strictly mandate $m_{\text{success\_rate}} \ge 0.80$ and minimum progression velocity $m_{\text{mean\_velocity}} \ge 0.35\text{ m/s}$, ensuring motionless behaviors fail automatically.
