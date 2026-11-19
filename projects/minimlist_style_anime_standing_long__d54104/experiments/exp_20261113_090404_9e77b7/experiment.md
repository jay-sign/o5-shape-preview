# Experiment: Japanese Cab-Over Camper Scenic Highway Drive & Dynamic Chase Camera Animation

## Question
Can the Japanese cab-over camper RV smoothly navigate and drive forward along the crowned asphalt highway toward the horizon clouds while being dynamically tracked from behind and slightly to the side by an anime-styled follow camera, maintaining lane centering, pitch/roll stability, and cinematic framing throughout the rollout?

A good answer provides an empirical demonstration via a rendered high-definition MP4 video and an interactive HTML5 rollout replay, substantiated by quantitative telemetry confirming smooth acceleration, zero physics blowup, strict road crown compliance, synchronized wheel rotation, and smooth camera damping without jitter or subject occlusion.

```yaml modes
- observe
```

## Assumptions
- **a_highway_path**: The crowned highway centerline follows the analytic parametric curve $y(t) = -22.0 + 200.0\,t$, $x(t) = -2.6 + 52.0\,t^{1.12} + 1.2\,\sin(\pi t)$, $z(t) = 0.08 + 4.2\,t^{1.85}$ across parameter $t \in [0, 1]$ over a 200-meter span, with a 7.2-meter asphalt road deck and a 0.10-meter parabolic cross-slope crown ($z_{\text{crown}}(u) = 0.10\,(1 - 4(u - 0.5)^2)$). *Source:* world_file (derived from `world.xml` and `experiments/exp_legacy_001/simulation.py`). *Impact if wrong:* high.
- **a_camper_morphology**: The Japanese cab-over camper RV has a 3.70m coach length, 2.10m coach width, 1.98m coach height, front cab alcove, 1.70m wheel track, and 4 road wheels of radius $R_{\text{wheel}} = 0.36\text{ m}$ (wheelbase $\approx 2.80\text{ m}$). *Source:* world_file (`RV_Coach_Body` geometry). *Impact if wrong:* medium.
- **a_roadside_origin_vs_cruising**: The existing bodies in `world.xml` represent a parked roadside campsite on the turf verge with awning deployed. To animate the RV driving forward on the highway without mutating the immutable `world.xml`, the driving RV is introduced as a dynamic overlay assembly (`e_driving_camper`) starting on the highway lane, with the travel awning stowed in transit configuration. *Source:* designer_default. *Impact if wrong:* low.
- **a_cruising_velocity**: The vehicle executes a smooth S-curve acceleration from standstill to a scenic highway cruising velocity of $v_{\text{cruise}} = 10.0\text{ m/s}$ ($\approx 36\text{ km/h}$ / $22.4\text{ mph}$), with bounded peak acceleration ($a_{\text{max}} \le 1.5\text{ m/s}^2$) and bounded jerk ($j \le 2.0\text{ m/s}^3$) over a 12-second rollout covering $\approx 100\text{ m}$ along the highway towards the clouds. *Source:* designer_default. *Impact if wrong:* low.
- **a_camera_chase_pose**: The dynamic anime camera follows the camper from a third-person chase pose: nominal distance $d_{\text{follow}} = 7.5\text{ m}$ behind the RV along the road tangent, lateral offset $\Delta x_{\text{side}} = +2.2\text{ m}$ to the right/passenger shoulder (framing the camper on the lower-left third of the screen and the towering cumulonimbus cloud on the upper-right two-thirds), elevation $\Delta z_{\text{cam}} = +1.8\text{ m}$ above the road deck, damped by a critically damped spring-lag filter ($\zeta = 1.0, \omega_n = 3.5\text{ rad/s}$) to eliminate rigid lockstep and produce cinematic anime tracking. *Source:* reference. *Impact if wrong:* medium.
- **a_wheel_synchronization**: Wheel roll rotation is kinematically locked to linear forward velocity $\omega_{\text{wheel}}(t) = v(t) / R_{\text{wheel}} = v(t) / 0.36\text{ rad/s}$ so tires roll without visible slip on the asphalt surface. *Source:* designer_default. *Impact if wrong:* low.

## World, Anchors & Overlays
The immutable world (`world.xml`) defines a 200-meter scenic stretch of two-lane crowned asphalt highway (`Highway_Asphalt`, crown height 0.10m, road width 7.2m) bordered by thermoplastic white fog lines (`Highway_FogLine`), silky fescue grasslands (`Verge_Grass_Left`), a wooden utility pole with sagging power lines (`Utility_Pole`), and dramatic distant terrain backdropped by a towering anime cumulonimbus cloud (`Hero_Cumulonimbus_Nyudogumo` at pos `180 580 90`) and an expansive sky dome (`Anime_Sky_Dome`).

```yaml anchors
- name: Highway_Asphalt
  kind: body
  status: exists
- name: Hero_Cumulonimbus_Nyudogumo
  kind: body
  status: exists
- name: Utility_Pole
  kind: body
  status: exists
- name: anchor_highway_start
  kind: site
  status: create_as_overlay
- name: anchor_highway_end
  kind: site
  status: create_as_overlay
- name: anchor_camper_chassis
  kind: site
  status: create_as_overlay
- name: anchor_camera_rig
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_driving_camper
  kind: subject_part
  anchor: anchor_highway_start
- id: e_tracking_camera
  kind: camera
  anchor: anchor_camera_rig
- id: e_chase_anchor_site
  kind: sensor
  anchor: anchor_camper_chassis
- id: e_road_path_marker
  kind: marker
  anchor: anchor_highway_start
```

## Subject
The subject is the dynamic camper vehicle drive system and dynamic tracking camera rig traversing the highway.
The vehicle model leverages the high-fidelity geometry and materials established in the scene (alabaster gelcoat FRP body, blue beltline stripes, tinted glass windows, satin aluminum ladder/rack, rubber wheels with chrome hubcaps) configured for travel mode (awning stowed, chassis elevated to road crown).
The dynamic camera rig uses a second-order spring-damper tracking algorithm targeting the camper chassis anchor with road-tangent orientation and smooth height damping.

```yaml subject
kind: design
source: generated
baseline: c_fixed_roadside_camera
```

Baseline: `c_fixed_roadside_camera` uses the fixed static roadside camera (`cam_Hero_Anime_Camera` in `world.xml`) where the vehicle rapidly drives out of frame and diminishes into the distance, against which the dynamic tracking chase camera is compared to demonstrate framing persistence and cinematographic quality.

## Scenario
The scenario is a smooth forward cruise along the crowned asphalt highway toward the clouds under golden-hour summer weather conditions.

```yaml scenario
kind: fixed
perturbed:
  - road_crown_height
  - camera_damping_ratio
  - cruise_velocity
```

- **Fixed factors**: Road centerline spline geometry, cloud geometry and position, mountain placement, lighting direction (`light_Sun_Key_Golden` and `light_Sky_Fill_Periwinkle`), vehicle dimensions and weight distribution.
- **Perturbed factors for robustness**: Road crown elevation ($\pm 20\%$, testing cross-slope roll stability), camera damping frequency $\omega_n \in [2.5, 4.5]\text{ rad/s}$ (testing lag vs oscillation trade-off), and cruise velocity ($\pm 15\%$, testing high-speed tracking).

## Evaluator
The evaluation pipeline combines forward kinematic & dynamic MuJoCo physics simulation, analytical road geometry matching, critically damped camera tracking, and offscreen high-definition video rendering:

```yaml components
- id: physics
  kind: mujoco
  role: Simulates vehicle forward motion along the crowned road profile, suspension roll/pitch response, and wheel rotation kinematics.
  fidelity: native
- id: camera_controller
  kind: rule_engine
  role: Computes the 3rd-person chase camera pose using a critically damped 2nd-order spring-lag filter with look-ahead targeting.
  fidelity: native
- id: video_renderer
  kind: other
  role: Offscreen frame capture and video encoding producing the MP4 video and interactive HTML5 playback replay.
  fidelity: native
```

Pipeline interaction:
1. `physics` advances simulation state at $dt = 0.002\text{ s}$ (`implicitfast` integrator), computing vehicle chassis position, road crown elevation $z_{\text{road}}(x, y)$, heading angle $\theta(t)$, and wheel spin velocity $\omega(t) = v(t) / R_{\text{wheel}}$.
2. `camera_controller` reads vehicle telemetry at each frame interval ($30\text{ fps}$, $\Delta t = 0.0333\text{ s}$), updates camera eye position with spring-damper lag, and aligns the camera optical axis toward the camper chassis anchor with elevation lead toward the horizon cloud.
3. `video_renderer` captures rendered RGB frames from the camera viewport, overlays telemetry HUD elements, encodes the final MP4 video deliverable, and exports time-series telemetry to CSV.

### What this simulation can and cannot tell you.
This simulation provides exact kinematic tracking, road crown following accuracy, wheel roll synchronization, chassis pitch/roll compliance, camera chase damping dynamics, and visual compositional fidelity of the camper driving toward the anime clouds. It does not model internal combustion engine thermodynamics, drivetrain gear shift transients, or aerodynamic aeroelastic flutter on roof luggage.

## Metrics
- **m_drive_distance** (m): Total forward distance traversed along the highway centerline path from rollout start to finish. Computed by integrating displacement along the road spline. Data source: telemetry channel. Aggregation: max.
- **m_cruise_velocity** (m/s): Mean forward linear velocity during the steady-state cruising phase of the drive. Computed from vehicle velocity norm. Data source: telemetry channel. Aggregation: mean.
- **m_max_acceleration** (m/s^2): Peak magnitude of chassis linear acceleration throughout the drive episode. Data source: telemetry channel. Aggregation: max.
- **m_lateral_lane_error** (m): Maximum absolute lateral deviation between the camper centerline and the crowned lane center path. Data source: telemetry channel. Aggregation: max.
- **m_pitch_roll_stability** (deg): Maximum angular chassis deflection (combined pitch and roll) relative to the local road deck tangent plane. Data source: telemetry channel. Aggregation: max.
- **m_camera_follow_distance** (m): Average Euclidean distance maintained between the tracking camera position and the camper chassis tracking site throughout the rollout. Data source: telemetry channel. Aggregation: mean.
- **m_camera_jerk_rms** (m/s^3): Root-mean-square magnitude of the third time derivative of the camera position vector, measuring camera movement smoothness and absence of jarring vibration. Data source: telemetry channel. Aggregation: rms.
- **m_target_framing_ratio** (ratio): Fraction of episode frames in which the camper RV bounding box is fully contained within the target visual composition zone (horizontal screen bounds $[0.15, 0.45]$, vertical bounds $[0.20, 0.60]$). Data source: telemetry channel. Aggregation: mean.
- **m_wheel_slip_error** (ratio): Mean relative error between wheel rotational displacement and vehicle forward linear displacement ($|\omega \cdot R_{\text{wheel}} - v| / v$). Data source: telemetry channel. Aggregation: mean.

```yaml success_criteria
- id: sc_distance
  metric: m_drive_distance
  op: ">="
  value: 75.0
  statement: Vehicle must complete at least 75 meters of forward drive along the highway.
- id: sc_lane_keeping
  metric: m_lateral_lane_error
  op: "<="
  value: 0.25
  statement: Vehicle must stay within 0.25 meters of the crowned lane centerline.
- id: sc_framing
  metric: m_target_framing_ratio
  op: ">="
  value: 0.95
  statement: Camper RV must remain properly framed in at least 95% of video frames.
- id: sc_camera_jerk
  metric: m_camera_jerk_rms
  op: "<="
  value: 1.5
  statement: Camera linear jerk must not exceed 1.5 m/s^3 to guarantee smooth cinematic tracking.
- id: sc_wheel_slip
  metric: m_wheel_slip_error
  op: "<="
  value: 0.05
  statement: Wheel rotation must remain synchronized with linear forward velocity within 5% error.
```

## Answer Rule
The experiment executes the forward drive rollout, collects telemetry traces, renders the MP4 video and interactive replay, and verifies all success criteria.

```yaml answer_rule
kind: observation
primary_metrics:
  - m_drive_distance
  - m_target_framing_ratio
  - m_camera_jerk_rms
  - m_lateral_lane_error
```

Negative result: If the vehicle trajectory deviates off the asphalt highway deck ($\text{m\_lateral\_lane\_error} > 1.5\text{ m}$), suffers physics instability or penetration, or the tracking camera loses sight of the camper ($\text{m\_target\_framing\_ratio} < 0.70$), the observation is flagged as non-viable, recording the exact timestep and cause of departure in `report.md`.

## Evidence Standard
1. **Sanity checks**:
   - Physics checks: Zero NaN values in `qpos`, `qvel`, `qacc` at every timestep; zero mesh penetration between vehicle wheels and the crowned asphalt road mesh (`Highway_Asphalt`); chassis height above road deck $z_{\text{chassis}} - z_{\text{road}} \ge 0.30\text{ m}$.
   - Numerical checks: Timestep stability confirmed under $\Delta t = 0.002\text{ s}$ with `implicitfast` integrator.
   - Failure protocol: Immediate abort if NaN or penetration $> 0.02\text{ m}$ detected, logging failure state to `deviations.md`.
2. **Confirmation**:
   - Re-run the drive rollout across 4 independent validation seeds with varied initial speeds ($\pm 10\%$) and camera tracking natural frequencies ($\omega_n = 3.0, 3.5, 4.0\text{ rad/s}$). Verify that $\text{m\_target\_framing\_ratio} \ge 0.95$ and $\text{m\_camera\_jerk\_rms} \le 1.5\text{ m/s}^3$ hold consistently.
3. **Robustness**:
   - Perturb road crown elevation by $\pm 20\%$ ($0.08\text{ m}$ to $0.12\text{ m}$) and apply a localized asphalt dip disturbance ($\Delta z = -0.015\text{ m}$). Report mean and 95% confidence intervals for lateral lane error and camera jerk across perturbed rollouts.
4. **Ablation**:
   - Compare the dynamic tracking camera against the baseline fixed roadside camera (`c_fixed_roadside_camera`). Demonstrate quantitatively that the fixed camera loses the subject within 3.5 seconds ($\text{m\_target\_framing\_ratio} < 0.30$), proving the necessity of the dynamic chase rig.

## Budget & Provenance
```yaml budget
max_runs: 8
max_wall_clock_min: 15
max_revision_rounds: 2
```

```yaml seeds
master: 42
search: []
validation:
  - 42
  - 101
  - 202
  - 303
```

## Deliverables
Prose checklist:
- Rendered MP4 video of the run (`camper_highway_drive.mp4`)
- Standalone interactive HTML5 video rollout replay with HUD telemetry (`camper_replay.html`)
- Full time-series telemetry table (`telemetry.csv`)
- Multi-panel drive performance charts (`drive_performance_charts.png`)
- Comprehensive report documenting methodology, metrics, and acceptance results (`report.md`)
- Standalone reproduction rerun script (`rerun.py`)

```yaml deliverables
- id: d_video
  file: camper_highway_drive.mp4
  type: video
  required: true
  acceptance:
    - MP4 video file with resolution at least 1280x720 and framerate >= 30 fps.
    - Demonstrates Japanese cab-over camper driving forward smoothly along the crowned highway toward the cumulonimbus clouds.
    - Camera dynamically follows from behind and slightly to the side with stable framing.
    - No visual stuttering, clipping through road mesh, or sudden camera snapping.
- id: d_replay
  file: camper_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Self-contained HTML5 file playable in modern web browsers without external dependencies.
    - Features interactive playback scrubber, pause/play toggles, and real-time HUD telemetry overlay.
- id: d_telemetry
  file: telemetry.csv
  type: telemetry_table
  required: true
  acceptance:
    - CSV format with header row and at least 300 telemetry sample points.
    - Contains columns for time, 3D vehicle position, velocity, wheel RPM, lateral error, and camera position.
- id: d_chart
  file: drive_performance_charts.png
  type: chart
  required: true
  acceptance:
    - High-resolution multi-panel PNG chart with labeled axes, units, and clear legends.
    - Displays speed profile, road crown tracking error, pitch/roll stability, and camera jerk.
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Documents executive summary, methodology, telemetry metrics, and acceptance results.
    - Contains "What this simulation can and cannot tell you" section.
- id: d_rerun
  file: rerun.py
  type: rerun_script
  required: true
  acceptance:
    - Executable standalone Python script that re-runs the simulation and regenerates deliverables.
```

## Presentation
The deliverables tell the visual story of a tranquil summer road trip through the countryside:
1. **Narrative progression**: The video opens with the Japanese cab-over camper beginning its smooth acceleration along the crowned asphalt highway. The camera settles into a fluid chase position over the right shoulder. As the vehicle glides past the roadside grasslands and utility poles, the towering anime cumulonimbus cloud dominates the sky ahead, illuminated by golden afternoon sunlight.
2. **Color Palette**:
   - Anime sky cobalt & cyan: `#1a4b8c`, `#3a86c8`
   - Cumulonimbus cloud highlights & shadows: `#f8fbff`, `#b8c2d8`
   - Golden-hour sunlight & roadside warmth: `#fcf2d9`, `#e8d8b0`
   - Camper FRP gelcoat alabaster & blue stripes: `#f2efe8`, `#1f528a`, `#4290d6`
   - Silky fescue grass & verge vegetation: `#7fa876`, `#a8c882`
   - Crowned asphalt road surface: `#2b2d30`, white thermoplastic stripe `#f0f2f5`
3. **Camera Plan**:
   - Lens: 28mm-equivalent focal length (approx. 46.4° vertical FOV) matching classic anime cinematic wide perspectives.
   - Framing: Rule-of-thirds composition with the camper positioned in the lower-left third and the road vanishing diagonally toward the massive cumulonimbus cloud in the upper-right.
   - Dynamic motion: Critically damped second-order low-pass spring filter tracking the vehicle's position, softening road surface micro-bumps while closely following macro highway curves.

## Review Rubric
- **Correctness gates**:
  - Physics simulation executes with zero NaN or infinite values in state vectors.
  - Zero interpenetration between vehicle wheels/chassis and `Highway_Asphalt` road mesh.
  - Video deliverable `camper_highway_drive.mp4` renders cleanly at $\ge 1280 \times 720$ and $\ge 30\text{ fps}$ with valid H.264 stream.
  - Replay `camper_replay.html` functions stand-alone with functional scrubbing and HUD.
  - Rerun script `rerun.py` executes without errors and reproduces all artifacts.
- **Plan vs delivered**:
  - All 6 deliverables generated and validated against acceptance criteria.
  - Telemetry metrics computed and matched to thresholds in success criteria.
  - Deviations logged and explained in `deviations.md`.
- **Aesthetic checks**:
  - Smooth camera motion without high-frequency vibration or abrupt snap cuts (blocker if jerk $> 2.0\text{ m/s}^3$).
  - Vehicle remains in cinematic composition throughout the rollout (major if lost from view).
  - Wheel rotation visually synchronized with translation speed without visible slipping (minor if drift $< 5\%$).

## Risks
- **Risk 1: High-frequency camera jitter caused by derivative kick in chase controller.**
  *Mitigation:* Implement a second-order critically damped low-pass filter ($\zeta = 1.0, \omega_n = 3.5\text{ rad/s}$) on camera target coordinates with velocity feedforward and jerk clamping.
- **Risk 2: Road crown cross-slope causing vehicle lateral drift or wheel mesh clipping.**
  *Mitigation:* Calculate analytical road crown height $z_{\text{crown}}(u)$ at the vehicle's instantaneous lane position and adjust chassis suspension offsets dynamically to maintain continuous wheel contact.
- **Risk 3: Visual wheel slip where tires rotate at incorrect speed relative to forward motion.**
  *Mitigation:* Strictly enforce kinematic angular velocity coupling $\omega_{\text{wheel}}(t) = v(t) / R_{\text{wheel}}$ where $R_{\text{wheel}} = 0.36\text{ m}$.
- **Risk 4: Lighting mismatch between static world and dynamic vehicle overlay.**
  *Mitigation:* Reuse identical visual mesh identifiers and PBR material definitions (`m_M_RV_Gelcoat_Alabaster`, `m_M_RV_Stripe_SkyBlue`, `m_M_RV_Stripe_Cerulean`, `m_M_Rubber_Black_Trim`, `m_M_Aluminum_Satin`) under existing scene light entities (`light_Sun_Key_Golden`, `light_Sky_Fill_Periwinkle`).
