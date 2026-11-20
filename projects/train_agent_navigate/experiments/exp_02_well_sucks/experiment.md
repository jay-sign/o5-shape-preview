# Experiment: Bipedal Humanoid Dynamic Walking on Obstacle Track

## Question
Which combination of joint actuation policy (open-loop sinusoidal baseline, phase-coupled CPG trajectory generator, feedback-stabilized ZMP reactive controller, and terrain-adaptive clearance policy) and torso-limb mass distribution (proximal-concentrated, anthropomorphic balanced, limb-heavy, and uniform baseline) achieves the highest forward walking speed across a MuJoCo obstacle track while maintaining dynamic walking stability (constrained torso pitch/roll deviation and stable Center-of-Mass height)?

A conclusive answer provides:
1. Identification of the optimal Pareto candidate balancing forward speed against pitch/roll angular deviation;
2. Quantitative comparative evaluation across all 16 candidate configurations (4 policies x 4 mass distributions);
3. Direct kinematic and visual evidence of obstacle negotiation and clearance dynamics;
4. Explicit ablation establishing the relative contribution of proximal mass concentration versus reactive feedback control.

```yaml modes
- compare
- find_best
```

## Assumptions
- **a_humanoid_scale**: The humanoid model has an anthropomorphic stature of 1.40 m total height and a total mass of 35.0 kg, representative of modern compact bipedal research platforms (e.g., Boston Dynamics Atlas scaled down or Unitree H1 class). *Source:* designer_default. *Impact if wrong:* low.
- **a_biomechanical_reference**: Anthropomorphic segment mass fractions for the balanced design follow classical human biomechanical literature (torso/pelvis ~54%, thighs ~24%, shanks ~14%, feet ~8%). *Source:* web_research (Winter, D. A., "Biomechanics and Motor Control of Human Movement", 4th ed., John Wiley & Sons, 2009; Dempster, W. T., "Space Requirements of the Seated Operator", WADC Technical Report, 1955). *Impact if wrong:* medium.
- **a_ground_contact**: The MuJoCo ground plane provides dry Coulomb friction (mu = 1.0) with standard tangential and torsional compliance parameters (`solref="0.004 1"`, `solimp="0.9 0.95 0.001"`) preventing foot slip during normal stance. *Source:* world_file. *Impact if wrong:* medium.
- **a_obstacle_geometry**: Obstacles consist of low transverse hurdles (height 0.05 m, depth 0.08 m) and raised stepping platforms (height 0.04 m, width 0.4 m, length 0.5 m) spaced along a 12-meter corridor, designed for dynamic stepping clearance without full ladder climbing. *Source:* designer_default. *Impact if wrong:* medium.
- **a_joint_torque_limits**: Actuators are modeled as torque-limited servomotors with bandwidth and torque ceilings matching high-performance brushless actuators (hip pitch/roll/yaw: 120 Nm / 30 rad/s; knee pitch: 140 Nm / 25 rad/s; ankle pitch/roll: 80 Nm / 35 rad/s). *Source:* web_research (Unitree H1 specification sheet, 2023). *Impact if wrong:* low.
- **a_fall_criteria**: An episode terminates in failure if torso CoM height drops below 0.45 m (nominal stance height is ~0.78 m) or if torso absolute pitch or roll exceeds 0.70 rad (~40 degrees). *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
The existing `world.xml` defines an open ground plane of 50 m x 50 m (geom `ground`) with grid texture, RK4 integration at dt = 0.002 s, gravity `[0, 0, -9.81]` m/s^2, directional lighting, and a single site `origin_site` at pos `[0, 0, 0.01]`.

All experiment-specific entities—including the 12-meter straight obstacle corridor, start platform, finish boundary marker, humanoid bipedal body, sensor sites, and tracking cameras—are injected as overlays without modifying `world.xml`.

```yaml anchors
- name: origin_site
  kind: site
  status: exists
- name: track_start_site
  kind: site
  status: create_as_overlay
- name: hurdle_zone_site
  kind: site
  status: create_as_overlay
- name: step_zone_site
  kind: site
  status: create_as_overlay
- name: track_finish_site
  kind: site
  status: create_as_overlay
- name: tracking_cam_site
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_biped_humanoid
  kind: subject_part
  anchor: track_start_site
- id: e_obstacle_track
  kind: test_object
  anchor: origin_site
- id: e_telemetry_sensor
  kind: sensor
  anchor: track_start_site
- id: e_chase_camera
  kind: camera
  anchor: tracking_cam_site
- id: e_side_camera
  kind: camera
  anchor: origin_site
- id: e_finish_marker
  kind: marker
  anchor: track_finish_site
```

## Subject
The subject is a 12-DoF lower-body bipedal humanoid robot model (pelvis/torso base plus two 6-DoF legs with hip yaw/roll/pitch, knee pitch, and ankle roll/pitch, with passive counter-swing arms) evaluated under a factorial design of 4 candidate mass distributions crossed with 4 joint actuation policies.

### Torso-Limb Mass Distributions:
- **d_proximal** (Torso-Heavy / Proximal Concentration): 68% torso/pelvis (23.8 kg), 18% thighs (6.3 kg), 10% shins (3.5 kg), 4% feet (1.4 kg). Minimizes swing-leg moment of inertia to permit rapid foot swing and nimble obstacle stepping.
- **d_balanced** (Anthropomorphic Realistic): 54% torso/pelvis (18.9 kg), 24% thighs (8.4 kg), 14% shins (4.9 kg), 8% feet (2.8 kg). Standard human mass distribution based on Winter (2009) biomechanical data.
- **d_distal** (Limb-Heavy / Low CoM): 38% torso/pelvis (13.3 kg), 32% thighs (11.2 kg), 18% shins (6.3 kg), 12% feet (4.2 kg). Lowers overall center-of-mass height but significantly increases leg rotational inertia.
- **d_uniform** (Naive Baseline): Equal segment volumetric density across all body parts, resulting in an unoptimized, disproportionately heavy distal extremity distribution.

### Joint Actuation Policies:
- **c_baseline** (Open-Loop Sinusoidal): Feedforward periodic joint position commands tuned for steady-state flat ground walking without sensory balance feedback. Naive baseline.
- **c_cpg** (Coupled Central Pattern Generator): Matsuoka-style non-linear coupled oscillator network generating coordinated rhythmic hip-knee-ankle trajectories with phase-dependent foot elevation.
- **c_zmp_feedback** (Inverted Pendulum ZMP Controller): Linear Inverted Pendulum Model (LIPM) walking trajectory with active capture-point foot placement and ankle roll/pitch stabilization feedback based on IMU torso orientation errors.
- **c_terrain_adaptive** (Adaptive Impedance / Clearance Policy): ZMP base controller augmented with obstacle-clearance swing foot trajectory elevation and virtual compliance upon contact detection.

```yaml subject
kind: design
source: mixed
baseline: c_baseline
```

## Scenario
The scenario is a 12-meter long, 2.5-meter wide obstacle track laid out along the +X axis on the ground plane.
The track consists of four sequential terrain sectors:
1. **Sector 1 (Smooth run-up, 0.0 to 2.5 m):** Flat ground for initial gait acceleration and cycle stabilization.
2. **Sector 2 (Low Hurdles, 2.5 to 7.0 m):** Three transverse hurdles (height 0.05 m, depth 0.08 m) spaced at intervals of 1.4 m (at x = 3.5 m, 4.9 m, and 6.3 m).
3. **Sector 3 (Uneven Stepping Slabs, 7.0 to 11.0 m):** Four alternating raised stepping stones (height 0.04 m, width 0.4 m, length 0.5 m) demanding lateral and vertical foot placement stability.
4. **Sector 4 (Finish Platform, 11.0 to 12.0 m):** Flat exit run to the finish site.

Fixed factors:
- MuJoCo RK4 simulation timestep: 0.002 s.
- Gravity: `[0, 0, -9.81]` m/s^2.
- Ground surface friction coefficient: 1.0 (Coulomb friction).
- Episode timeout: 20.0 seconds.

Perturbed factors (for robustness verification):
- Hurdle heights: nominal 0.05 m perturbed uniformly across [0.035 m, 0.065 m].
- Stepping slab surface friction: nominal 1.0 perturbed across [0.75, 1.15].
- Sagittal push disturbance: lateral/sagittal force impulse of 15 N applied to torso center for 0.1 s at x = 2.0 m.

```yaml scenario
kind: set
perturbed:
  - hurdle_height
  - surface_friction
  - torso_push_impulse
```

## Evaluator
The evaluation pipeline combines high-fidelity rigid-body dynamics in MuJoCo with digital control loops running at 500 Hz (controller step dt = 0.002 s synchronized with physics):
1. **MuJoCo Simulation Engine (`physics`):** Resolves full multi-body dynamics, foot-ground contact impulses, non-penetration constraints, joint velocity limits, and actuator torque saturation.
2. **Kinematic & IMU Sensor Pipeline (`telemetry`):** Reads torso center-of-mass position `[x, y, z]`, torso linear velocity `[vx, vy, vz]`, torso orientation quaternion (yielding Euler pitch and roll), joint encoder angles/velocities, and foot contact force switches.
3. **Control Policy Dispatcher (`policy`):** At each control step, computes target joint torques or target angles fed into low-level PD actuators based on the candidate policy.
4. **Termination & Event Detector (`supervisor`):** Monitors fall criteria (torso height z < 0.45 m or absolute pitch/roll > 0.70 rad) and tracks goal completion (reaching x >= 11.0 m).

```yaml components
- id: physics
  kind: mujoco
  role: Simulates rigid body kinematics, foot-ground contact mechanics, and actuator torque limits
  fidelity: native
- id: telemetry
  kind: rule_engine
  role: Samples IMU orientation, CoM coordinates, foot reaction forces, and joint telemetry at 500 Hz
  fidelity: native
- id: policy
  kind: rule_engine
  role: Generates joint actuator commands via CPG, LIPM-ZMP feedback, or adaptive impedance controllers
  fidelity: native
- id: supervisor
  kind: rule_engine
  role: Detects obstacle impacts, track completion, fall events, and records episode metrics
  fidelity: native
```

**What this simulation can and cannot tell you.**
This simulation can evaluate the dynamic coupling between limb mass distributions and walking controllers, quantify CoM height fluctuations, measure torso angular pitch/roll deviations, test foot clearance over rigid obstacles, and identify Pareto tradeoffs between forward speed and stability under rigid contact dynamics.
This simulation cannot capture soft-tissue deformation, foot sole rubber viscoelastic tearing, motor thermal degradation under sustained peak stall torques, or non-rigid structural chassis flexure.

## Metrics
- **m_forward_speed** (m/s): Average sagittal forward velocity along the track corridor, computed as net forward displacement divided by total elapsed walking duration prior to completion or termination. Data source: telemetry CoM x-channel. Aggregation: mean over episode.
- **m_distance_traversed** (m): Total sagittal distance reached along the +X track before fall or timeout (maximum 12.0 m). Data source: telemetry CoM x-position. Aggregation: maximum.
- **m_pitch_rmse** (rad): Root Mean Square Error of torso pitch angle relative to nominal upright trim (0.0 rad) throughout the run. Data source: IMU torso orientation telemetry. Aggregation: root-mean-square.
- **m_roll_rmse** (rad): Root Mean Square Error of torso roll angle relative to upright trim (0.0 rad). Data source: IMU torso orientation telemetry. Aggregation: root-mean-square.
- **m_com_height_std** (m): Standard deviation of vertical CoM height (z-axis) during steady locomotion, measuring vertical bounce and stability. Data source: CoM trajectory telemetry. Aggregation: standard deviation.
- **m_obstacle_clearance_rate** (dimensionless): Fraction of track obstacles (3 hurdles + 4 stepping slabs, total 7) successfully navigated without foot stubbing or falling. Data source: contact sensor and position logs. Aggregation: proportion in [0.0, 1.0].
- **m_cost_of_transport** (dimensionless): Mechanical Cost of Transport, computed as total mechanical work integral sum(|tau_i * omega_i| * dt) divided by (total_mass * g * distance_traversed). Data source: actuator torque and joint velocity telemetry. Aggregation: scalar ratio.

```yaml success_criteria
- id: sc_forward_speed
  metric: m_forward_speed
  op: ">="
  value: 0.65
  statement: Forward walking speed must meet or exceed 0.65 m/s across the obstacle track.
- id: sc_pitch_stability
  metric: m_pitch_rmse
  op: "<="
  value: 0.18
  statement: Torso pitch angle RMSE must remain below 0.18 rad (approx 10.3 degrees).
- id: sc_roll_stability
  metric: m_roll_rmse
  op: "<="
  value: 0.12
  statement: Torso roll angle RMSE must remain below 0.12 rad (approx 6.9 degrees).
- id: sc_distance_traversed
  metric: m_distance_traversed
  op: ">="
  value: 10.0
  statement: Robot must traverse at least 10.0 meters of the 12.0-meter obstacle course without falling.
```

## Answer Rule
The answer is decided via a Pareto optimization ranking followed by an explicit selection rule:
1. **Eligibility Gate:** Only candidate configurations meeting all success criteria (`sc_forward_speed`, `sc_pitch_stability`, `sc_roll_stability`, and `sc_distance_traversed`) are eligible for top recommendation.
2. **Pareto Selection:** From eligible configurations, construct the empirical 2D Pareto frontier trading off Forward Speed (`m_forward_speed`, maximize) against Composite Angular Instability (`m_pitch_rmse + m_roll_rmse`, minimize).
3. **Winner Identification:** The recommended winner is the Pareto candidate that maximizes Forward Speed while maintaining dynamic angular instability below 0.25 rad.
4. **Fallback / Negative Result:** If no candidate passes the 10.0 m distance threshold across the obstacle track, the experiment reports a negative result: "Obstacle track exceeds dynamic clearance capacity of evaluated feedforward and feedback controllers under tested mass distributions", accompanied by a ranking of furthest-progressing configurations and bottleneck failure modes (hurdle tripping vs. lateral slab tip-over).

```yaml answer_rule
kind: pareto_pick
primary_metrics:
  - m_forward_speed
  - m_pitch_rmse
  - m_roll_rmse
  - m_distance_traversed
```

## Evidence Standard
1. **Sanity checks:**
   - Multi-body energy conservation and contact force non-divergence: verify no contact penetration depth exceeding 0.005 m and no kinetic energy spikes (> 5x nominal gait peak).
   - Numerical integrity: zero NaN or Inf values across all joint positions, velocities, sensor channels, and actuator commands.
   - Actuator saturation check: verify torque commands respect hardware limits (|tau| <= tau_max) without unphysical infinite impulse kicks.
2. **Confirmation:**
   - Re-evaluate the top two candidate configurations across 5 fresh random seeds with slight initial posture noise (+/- 0.02 rad at hip/knee) and integrator timesteps (dt = 0.0015 s vs dt = 0.002 s).
   - The winning configuration must maintain distance traversed >= 10.0 m and pitch/roll stability within +/- 15% across all confirmation seeds.
3. **Robustness:**
   - Execute a 10-episode perturbation sweep across randomized hurdle heights ([0.035, 0.065] m) and ground friction coefficients ([0.75, 1.15]).
   - Report the hurdle clearance success rate with an exact binomial 95% confidence interval.
4. **Ablation:**
   - Systematically ablate (1) active ankle feedback stabilization and (2) swing-foot obstacle clearance elevation to prove whether mass distribution alone or policy compensation prevents tripping.

## Budget & Provenance
The matrix of 4 policies x 4 mass distributions = 16 primary trial runs, plus 5 confirmation seeds for top candidates and 10 perturbation robustness evaluations yields a total budget of 31 simulation runs. At 20 simulated seconds per run and faster-than-realtime MuJoCo execution (~150x real-time on CPU), each 20 s rollout takes < 0.2 s wall-clock time. Total compute time is well under 5 minutes.
If execution approaches time limits, reduce perturbation runs from 10 to 4 while preserving the 16 core matrix evaluations.

```yaml budget
max_runs: 40
max_wall_clock_min: 8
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
  - 204
  - 205
```

## Deliverables
Checklist of required deliverable artifacts produced by the experiment:
- [ ] Comparison MP4 video showing baseline vs top-performing candidate negotiating the obstacle track with annotated telemetry overlays.
- [ ] Multi-panel stability dynamics chart showing CoM height, pitch, and roll time-series.
- [ ] Pareto frontier scatter plot showing forward speed vs angular deviation for all 16 configurations.
- [ ] Machine-readable evaluation metrics table in JSON format.
- [ ] Complete self-contained MJCF XML model of the humanoid biped with mass distribution variants.
- [ ] Comprehensive Markdown experiment report detailing findings, performance tables, and failure analyses.
- [ ] Standalone Python rerun script capable of reproducing all simulations and figures from scratch.

```yaml deliverables
- id: d_comparison_video
  file: artifacts/humanoid_obstacle_walk.mp4
  type: video
  required: true
  acceptance:
    - Side-by-side or sequential high-resolution render showing baseline and best candidate.
    - Overlay HUD displaying instantaneous CoM height, pitch angle, roll angle, and forward speed.
    - Clear visual depiction of obstacle clearance across hurdles and stepping slabs.
- id: d_stability_chart
  file: artifacts/walking_stability_comparison.png
  type: chart
  required: true
  acceptance:
    - Multi-panel figure comparing CoM z(t), pitch theta(t), and roll phi(t) across candidate mass distributions.
    - Clear threshold lines indicating pitch/roll stability bounds and obstacle sector boundaries.
    - Publication-ready typography, labeled axes with units (seconds, meters, radians), and distinct palette.
- id: d_pareto_plot
  file: artifacts/pareto_frontier.png
  type: chart
  required: true
  acceptance:
    - Scatter plot of all 16 policy x mass distribution pairs on Forward Speed vs Total Angular RMSE.
    - Highlighted Pareto frontier curve showing non-dominated configurations.
    - Distinct marker styles for mass distributions and colors for policy types with direct annotations.
- id: d_metrics_data
  file: artifacts/evaluation_metrics.json
  type: telemetry_table
  required: true
  acceptance:
    - Structured JSON record of all evaluated configurations and measured metrics.
    - Contains forward speed, distance traversed, pitch RMSE, roll RMSE, CoM height std, and clearance rates.
- id: d_humanoid_model
  file: artifacts/humanoid_model.xml
  type: model_3d
  required: true
  acceptance:
    - Valid MJCF model compiling without errors in MuJoCo.
    - Correct kinematic tree, realistic joint limits, actuators, and contact collision geoms for feet.
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Answers the core question with explicit identification of winning policy and mass distribution.
    - Presents full comparative metrics table across all 16 evaluated combinations.
    - Includes discussion of physical limitations, failure modes, and evidence standard results.
- id: d_rerun_script
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Standalone executable script that runs without external dependencies beyond standard scientific python and mujoco.
    - Re-executes evaluations and regenerates artifacts and report metrics reliably.
```

## Presentation
1. **Executive Video Summary:** A 30-second side-by-side video comparing the unoptimized baseline (collapsing at the first hurdle) against the winning adaptive controller with proximal mass distribution smoothly stepping over hurdles and navigating uneven slabs. Overlaid heads-up display displays real-time CoM z-elevation, tilt vectors, and instantaneous speed.
2. **Comparative Multi-Panel Dynamics:** A clean three-row time-series figure aligning (a) sagittal forward position x(t) and speed, (b) CoM vertical oscillation showing foot-lift clearance, and (c) pitch/roll angular errors against stability envelopes. Obstacle locations are highlighted with shaded background bands.
3. **Design-Space Pareto Map:** Visualizing the 4x4 matrix on a two-dimensional trade-off plot (Forward Speed vs Angular Instability), highlighting the optimal design frontier and clearly separating dynamic walkers from premature fallers.
4. **Color & Styling Standards:** Deep navy `#1E293B` for ground and background elements, vibrant emerald `#10B981` for the winning design, amber `#F59E0B` for secondary candidates, and crimson `#EF4444` for failed baseline runs. Direct on-chart labels replacing cluttering legends.

## Review Rubric
- **Correctness gates:**
  - Zero simulation crashes, NaN forces, or penetrations exceeding 5 mm.
  - Baseline candidate must show genuine unassisted dynamics (not artificially crippled or immobilized).
  - Actuation torque and velocity limits strictly enforced within realistic brushless motor specs.
  - Distance traversed must accurately reflect physical obstacle contact without phantom teleportation.
- **Plan vs delivered:**
  - All 16 policy x mass distribution configurations evaluated and reported in `evaluation_metrics.json`.
  - All 4 success criteria explicitly tested with pass/fail status declared.
  - All 7 deliverables present and meeting their acceptance criteria.
  - Any deviations from the plan documented in `deviations.md`.
- **Aesthetic checks:**
  - Video render has smooth camera tracking, adequate lighting, and legible telemetry text (severity: major).
  - Charts use high DPI (>= 200), clear axis labels with SI units, and non-overlapping annotations (severity: major).
  - Report structure is clean, logical, and begins with the direct answer (severity: blocker).

## Risks
- **Risk 1: Foot snagging and contact solver chatter:**
  - *Manifestation:* Rigid foot soles catch on hurdle sharp corners causing numerical constraint impulse chatter or artificial catapulting.
  - *Mitigation:* Apply rounded collision capsule geoms on the toe and heel of the foot soles and configure MuJoCo `solref` / `solimp` parameters for compliant contact damping.
- **Risk 2: Controller tuning bias favoring specific mass distributions:**
  - *Manifestation:* Fixed PD gains tuned for one mass distribution perform poorly on another solely due to inertia mismatch rather than intrinsic dynamical limitations.
  - *Mitigation:* Normalize PD joint stiffness and damping by limb segment inertia or provide adaptive torque scaling proportional to candidate segment mass.
- **Risk 3: Uninformative baseline failure:**
  - *Manifestation:* Open-loop baseline collapses immediately at step 0 before reaching any obstacle, offering trivial comparison.
  - *Mitigation:* Tune baseline open-loop gait on flat ground so it achieves stable steady-state walking on flat terrain, isolating the obstacle track as the differentiating perturbation.
- **Risk 4: Localized obstacle tripping without testing full track:**
  - *Manifestation:* All candidate controllers trip on the first hurdle, preventing evaluation of stepping slabs or steady-state speed.
  - *Mitigation:* Calibrate hurdle heights (0.05 m nominal) to be strictly lower than normal swing-leg apex height (0.08 m) for a step-over gait, ensuring traversability is physically feasible.
