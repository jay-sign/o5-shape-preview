# Experiment: Seismic Resilience and Structural Tower Design Optimization

## Question
Which tower or building design survives severe earthquake ground excitation best? Specifically, when subjected to dynamic multi-axial seismic ground motions matching recorded earthquake accelerograms (scaled from design-basis to catastrophic intensities), which structural lateral-force resisting system minimizes inter-story drift, prevents collapse, controls peak floor accelerations, and maximizes post-earthquake structural salvageability?

A good answer provides:
1. An unambiguous recommendation of the winning structural design based on an explicit, multi-objective resilience score.
2. A quantitative ranking of all candidate designs across key performance indicators (drift ratio, floor acceleration, base shear, and damage index).
3. A mechanistic explanation of why the winner survives best (e.g. period elongation, spectral decoupling, hysteretic damping), supported by an ablation study.
4. Comprehensive empirical evidence including synchronized side-by-side rollout video, fragility curves, and interactive 3D telemetry.

```yaml modes
- compare
- find_best
- explain
```

## Assumptions
- **a_archetype_selection**: The user's query asks for "Which tower or building design survives this earthquake best?" without prescribing proprietary CAD blueprints. A canonical set of five established structural engineering lateral-force resisting systems (Moment-Resisting Frame baseline, Concentric X-Braced Frame, Tuned Mass Damper Tower, Base-Isolated Tower, and Outrigger Shear Core) is tested. *Source:* designer_default (standard structural engineering taxonomy). *Impact if wrong:* medium (findings represent fundamental system behaviors rather than a specific proprietary geometry).
- **a_seismic_record**: The reference scenario represents severe near-fault tectonic ground shaking modeled after the Kobe 1995 JMA accelerogram (with secondary validation against El Centro 1940 broadband record), scaled across Peak Ground Acceleration (PGA) levels: 0.35g (Design Earthquake), 0.70g (Maximum Considered Earthquake), and 1.00g (Extreme Catastrophic). *Source:* designer_default (standard international seismic testing benchmark). *Impact if wrong:* low (robustness sweeps across frequency scaling $\pm 15\%$ and incidence angles prevent record-specific bias).
- **a_structural_scale**: The towers are evaluated as 6-story building structures (footprint 8m x 8m, story height 3.5m, total height 21m) with identical floor masses (40 metric tons per floor, 240 metric tons total superstructure mass) mounted onto the shake table platform at `center_site`. *Source:* designer_default. *Impact if wrong:* low (normalizing total mass and footprint ensures fair, paired comparison across structural topologies).
- **a_plastic_hinge_model**: Non-linear structural member yielding is modeled via rotational compliant joints with bilinear hysteretic stiffness and ultimate rotation limits ($M_y$, $\theta_p$, $\theta_u$), matching ASCE 41 / FEMA P-58 performance-based seismic design formulations. *Source:* web_research (ASCE 41-17 Standard for Seismic Evaluation and Retrofit of Existing Buildings). *Impact if wrong:* low (accurately reflects structural damage thresholds).
- **a_shake_table_boundary**: The ground floor of `world.xml` acts as rigid foundation supporting an actuated seismic shake-table overlay at `center_site`, with horizontal displacement limits ($\pm 1.2\text{ m}$) exceeding maximum ground motion excursions. *Source:* world_file. *Impact if wrong:* low.

## World, Anchors & Overlays
From `world.xml`, the environment is an open proving ground with gravity $g = [0, 0, -9.81]\text{ m/s}^2$, RK4 integrator at $0.002\text{ s}$ timestep, and a $50\text{ m} \times 50\text{ m}$ flat floor. A key site `center_site` exists at $[0, 0, 0.02]\text{ m}$.

All experiment-specific entities (shake table, building structures, sensors, and tracking cameras) are injected exclusively as overlays.

```yaml anchors
- name: center_site
  kind: site
  status: exists
- name: shake_table_surface
  kind: surface
  status: create_as_overlay
- name: tower_base_anchor
  kind: site
  status: create_as_overlay
- name: tower_roof_anchor
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_shake_table
  kind: test_object
  anchor: center_site
- id: e_tower_specimen
  kind: subject_part
  anchor: shake_table_surface
- id: e_sensor_drift
  kind: sensor
  anchor: tower_roof_anchor
- id: e_sensor_accel
  kind: sensor
  anchor: tower_roof_anchor
- id: e_sensor_joint_stress
  kind: sensor
  anchor: tower_base_anchor
- id: e_camera_front
  kind: camera
  anchor: center_site
- id: e_camera_isometric
  kind: camera
  anchor: center_site
```

## Subject
The subject is the structural lateral-force resisting configuration of the multi-story tower. To ensure an honest and rigorous evaluation, five distinct architectural and structural engineering strategies are compared. All candidates share identical dimensions (8m x 8m footprint, 6 stories at 3.5m = 21m total height) and identical floor mass allocations (40,000 kg per floor):

1. **c_moment_frame (Baseline):** Unbraced Rigid Moment-Resisting Frame (MRF). Resists lateral seismic shear entirely via frame beam-column flexural bending. Represents traditional flexible construction, highly prone to inter-story drift and P-Delta collapse.
2. **c_x_braced:** Concentric X-Braced Truss Tower. Rigid frame augmented with diagonal structural steel bracing in exterior bays, transmitting shear forces axially. High lateral stiffness and drift control, but induces higher floor accelerations and base overturning moments.
3. **c_tuned_mass_damper:** Tuned Mass Damper (TMD) Tower. Moment frame equipped with an internal 6,000 kg pendulum mass (2.5% of total building mass) suspended in the top story, tuned to the tower's fundamental lateral vibration mode ($f_1 \approx 1.2\text{ Hz}$) with calibrated viscous dashpot damping ($\zeta \approx 10\%$).
4. **c_base_isolated:** Base-Isolated Tower. Stiff superstructure decoupled from the foundation via lead-rubber / friction-pendulum elastomeric isolator bearings at ground level ($k_{\text{iso}}$ calibrated to shift natural period from $T_1 = 0.8\text{ s}$ to $T_{\text{iso}} = 2.4\text{ s}$), limiting seismic energy transmission into the tower.
5. **c_outrigger_core:** Outrigger Shear Core Tower. Central rigid concrete/steel shear wall core connected to perimeter columns at stories 3 and 6 via stiff outrigger trusses, mobilizing exterior column axial stiffness against overturning.

```yaml subject
kind: design
source: mixed
baseline: c_moment_frame
```

## Scenario
The scenario exposes each tower candidate to dynamic base excitation replicating recorded and synthetic earthquake ground motions:
- **Primary Excitation:** 1995 Kobe Earthquake JMA accelerogram (near-fault record with high-velocity pulse, $t = 30\text{ s}$ duration), baseline-corrected and double-integrated to generate continuous shake-table displacement and acceleration trajectories.
- **Intensity Levels:**
  - Design Basis Earthquake (DBE): $\text{PGA} = 0.35g$.
  - Maximum Considered Earthquake (MCE): $\text{PGA} = 0.70g$.
  - Catastrophic Collapse-Margin Earthquake: $\text{PGA} = 1.00g$.
- **Robustness Perturbations:**
  - Ground motion incidence angle: rotated through $0^\circ$, $30^\circ$, and $45^\circ$ relative to the tower principal axes (evaluating biaxial response and torsional coupling).
  - Frequency scaling factor: time-axis dilation/compression by factors of $0.85\times$, $1.00\times$, and $1.15\times$ to test structural sensitivity under off-resonance and resonant conditions.
  - Live load variation: $\pm 20\%$ randomized story mass perturbations.
- **Held-out Generalization Scenario:** Evaluation against the broadband 1940 El Centro N-S accelerogram ($\text{PGA} = 0.70g$) with fresh random initial perturbations.

```yaml scenario
kind: distribution
perturbed:
  - peak_ground_acceleration
  - seismic_incidence_angle
  - ground_motion_frequency_scale
  - floor_live_load
```

## Evaluator
The evaluation pipeline combines high-fidelity rigid-body multi-joint physics with structural plastic hinge constitutive proxies:
1. **`physics` (MuJoCo, native):** Computes rigid-body dynamics of columns, floor slabs, bracing elements, dampers, and isolators at 500 Hz ($dt = 0.002\text{ s}$) using RK4 integration. Accurately captures multi-story mass distribution, geometric non-linearities (P-Delta effects), multi-axis inertial coupling, and contact/impact interactions.
2. **`seismic_actuator` (proxy_solver, proxy):** Actuates the shake-table kinematic state ($d_g(t)$, $v_g(t)$, $a_g(t)$) via baseline-corrected double integration of the input seismic accelerogram. Validity range: accelerations up to $2.0g$, displacement stroke within $\pm 1.2\text{ m}$, frequency bandwidth $0.1 - 25\text{ Hz}$.
3. **`structural_damage_proxy` (rule_engine, proxy):** Tracks internal joint bending moments, shear forces, and plastic rotations $\theta_p$ at beam-column connections and base columns. Implements an elastoplastic bilinear backbone with stiffness degradation once yield moment $M_y$ is breached; if cumulative plastic rotation exceeds ultimate limit $\theta_u$, the connection is flagged as fractured, triggering localized redistribution or collapse. Validity range: 2D and 3D lumped-parameter structural frames conforming to ASCE 41-17 guidelines.

```yaml components
- id: physics
  kind: mujoco
  role: Simulates rigid-body and articulated multi-story structural dynamics, elastic-plastic joint compliance, contact forces, and gravity loads at 500 Hz.
  fidelity: native
- id: seismic_actuator
  kind: proxy_solver
  role: Generates and applies baseline-corrected multi-axial earthquake accelerograms (Kobe 1995 and El Centro 1940 records) to drive the shake-table kinematic trajectory.
  fidelity: proxy
- id: structural_damage_proxy
  kind: rule_engine
  role: Evaluates inter-story shear, joint bending moments, and plastic strain against yield and ultimate rotation capacities to model structural degradation and failure.
  fidelity: proxy
```

### What this simulation can and cannot tell you
**What this simulation can tell you:**
- The comparative structural survival, dynamic stability, and collapse resistance of distinct lateral-force resisting strategies under identical earthquake accelerograms.
- Inter-story drift ratios (IDR), identifying soft-story mechanisms, excessive lateral sway, and P-Delta vulnerability.
- Floor acceleration amplifications that dictate non-structural damage, equipment failure, and occupant safety.
- The precise physical efficacy of base isolation (period shift) versus tuned mass damping (harmonic energy absorption) in mitigating seismic demand.

**What this simulation cannot tell you:**
- Micro-scale material phenomena such as rebar fatigue micro-cracking, cyclic concrete spalling, or weld embrittlement at microscopic grain boundaries.
- Complex geotechnical non-linearities including soil liquefaction, soil-structure interaction (SSI) in soft clay, or foundation settlement (the shake table provides a uniform kinematic base excitation).
- Aerodynamic buffeting or fire propagation following earthquake-induced gas line ruptures.

## Metrics
- **m_survival_state** (binary 0 or 1): Survival indicator at the conclusion of the earthquake episode ($t = 30\text{ s}$). Defined as 1 if the structure maintains global vertical stability (center of mass height $z_{\text{CoM}} > 0.65 \times z_{\text{CoM,0}}$ and no unseated floor collapse), and 0 if global overturn or catastrophic progressive collapse occurs. Data source: telemetry channel `specimen_com_pos`.
- **m_peak_interstory_drift_ratio** (%): Maximum relative lateral displacement between adjacent floors divided by story height across all levels and time steps, $\max_{t, i} \left(\frac{|\Delta x_i(t) - \Delta x_{i-1}(t)|}{h_i}\right) \times 100\%$. Data source: computed from floor horizontal displacement sensors. Caveat: values $> 2.0\%$ violate ASCE 7 structural life-safety limits; values $> 4.0\%$ indicate imminent collapse.
- **m_peak_roof_drift** (m): Maximum relative horizontal displacement between the roof slab and the shake-table base, $\max_t |x_{\text{roof}}(t) - x_{\text{base}}(t)|$. Data source: telemetry channels `specimen_roof_pos` and `table_pos`.
- **m_peak_floor_accel** (g): Maximum absolute horizontal acceleration recorded across all story levels, $\max_{t, i} |a_i(t)| / 9.81$. Data source: story accelerometer telemetry channels. Crucial for assessing interior content damage and human survivability.
- **m_base_shear_coeff** (dimensionless): Peak total horizontal base shear force normalized by total building weight, $\max_t |V_{\text{base}}(t)| / (M_{\text{total}} \cdot g)$. Data source: base joint load cell telemetry. Indicates foundation stress demand.
- **m_cumulative_plastic_damage** (index 0.0 to 1.0): Aggregate structural damage index computed across all monitored structural joints, $D = \frac{1}{N} \sum_{j=1}^N \min\left(1.0, \frac{\theta_{p, j}}{\theta_{u, j}}\right)$, where $\theta_{p, j}$ is cumulative plastic hinge rotation and $\theta_{u, j}$ is ultimate plastic rotation capacity. Data source: structural damage proxy channel.
- **m_residual_drift_ratio** (%): Permanent residual drift ratio between roof and base after vibration has ceased ($t = 30\text{ s}$), $\frac{|x_{\text{roof, residual}} - x_{\text{base, residual}}|}{H_{\text{total}}} \times 100\%$. Data source: quiescent telemetry state. Values $> 0.5\%$ signify irreversible tilt requiring total building demolition.
- **m_resilience_score** (points 0.0 to 100.0): Composite engineering score quantifying overall seismic performance:
  $$S = 100 \times m_{\text{survival\_state}} \times \exp\left( - \left[ \frac{m_{\text{peak\_interstory\_drift\_ratio}}}{2.0} + \frac{m_{\text{peak\_floor\_accel}}}{1.5} + \frac{m_{\text{cumulative\_plastic\_damage}}}{0.4} + \frac{m_{\text{residual\_drift\_ratio}}}{0.5} \right] \times 0.25 \right)$$
  Yields exactly 0 for collapsed structures, and rewards designs that simultaneously limit drift, floor acceleration, and permanent structural damage. Data source: computed metric.

```yaml success_criteria
- id: sc_collapse_prevention
  metric: m_survival_state
  op: "=="
  value: 1
  statement: Structure must survive the Maximum Considered Earthquake (MCE, PGA=0.70g) without global or progressive collapse.
- id: sc_drift_limit
  metric: m_peak_interstory_drift_ratio
  op: "<="
  value: 2.0
  statement: Peak inter-story drift ratio must remain within the 2.0% ASCE 7 life-safety design threshold under MCE shaking.
- id: sc_residual_drift
  metric: m_residual_drift_ratio
  op: "<="
  value: 0.5
  statement: Residual post-earthquake drift ratio must not exceed 0.5% to ensure building salvageability without demolition.
```

## Answer Rule
The winning design is selected via `argmax` on the composite metric `m_resilience_score` across the validation ensemble, provided all success criteria (`sc_collapse_prevention`, `sc_drift_limit`, and `sc_residual_drift`) are satisfied.

If multiple designs satisfy the criteria, the winner is the candidate that achieves the highest mean resilience score across all perturbed ground motion conditions. If no design satisfies all success criteria under MCE shaking (PGA = 0.70g), the result is reported as a conditional negative result: "No evaluated tower archetype meets all life-safety and salvageability criteria under 0.70g MCE ground shaking," and the candidate with the highest survival margin under 0.35g DBE shaking is highlighted alongside recommendations for combined hybrid systems (e.g. Base Isolation combined with Tuned Mass Dampers).

```yaml answer_rule
kind: argmax
primary_metrics:
  - m_resilience_score
```

## Evidence Standard
To ensure unequivocal and defensible conclusions, the results must satisfy four rigorous verification gates:
1. **Component Sanity Checks:**
   - *Static Stability:* At $t = 0$ with zero ground motion, verified that structural frames exhibit zero drift velocity ($< 10^{-4}\text{ m/s}$), static gravity deflection matches linear beam theory within $5\%$, and internal energy is stable.
   - *Numerical Divergence:* Monitored for NaN values, unbounded velocities ($> 50\text{ m/s}$), or constraint interpenetration ($> 2\text{ mm}$). Any occurrence immediately halts the run and triggers a fallback to smaller timestep ($dt = 0.001\text{ s}$).
   - *Actuator Fidelity:* The shake-table actual acceleration trajectory must track the prescribed accelerogram within $1.0\%$ root-mean-square error.
2. **Confirmation:**
   - Candidate performance is confirmed across 5 distinct random seeds (`validation: [201, 202, 203, 204, 205]`) perturbing live-load spatial distribution and initial micro-offsets.
   - The winning design must maintain its first-place ranking in at least $80\%$ of validation runs and demonstrate statistically significant superiority ($p < 0.01$ via paired two-sided Wilcoxon signed-rank test against baseline and closest competitor).
   - Re-evaluated on the held-out 1940 El Centro seismic record at 0.70g PGA to verify generalizability beyond the Kobe waveform.
3. **Robustness:**
   - Systematically evaluated across the full perturbation matrix (PGA $\in [0.35g, 0.70g, 1.00g]$, incidence angles $\in [0^\circ, 30^\circ, 45^\circ]$, frequency scaling $\in [0.85, 1.00, 1.15]$).
   - Metrics are reported with mean values and $95\%$ bootstrap confidence intervals, along with empirical probability of collapse $P(\text{collapse})$ across the ensemble.
4. **Ablation (Explaining Why the Winner Wins):**
   - For the recommended winner:
     - *Damping Ablation:* Set viscous/hysteretic damping coefficients to zero to isolate the contribution of period-shift / geometric stiffness from energy dissipation.
     - *Decoupling / Mass Ablation:* Lock the isolation bearings or immobilize the tuned mass damper to measure the performance degradation when protective features are removed.
     - Report the exact percentage change in base shear, peak drift, and plastic damage attributable to each component.

## Budget & Provenance
The simulation suite evaluates 5 candidate designs across 1 baseline run, 18 robustness perturbation combinations, 5 validation confirmation runs, and 2 ablation runs, totaling 130 runs. At 500 Hz physics rate for 30-second episodes, each rollout completes in approximately 0.5 to 1.5 seconds on a modern multi-core CPU. The entire experimental evaluation fits comfortably within 15 minutes of wall-clock time.

If runtime exceeds allocation, the frequency scaling sweep is reduced from 3 points to 2 points while strictly preserving all PGA levels and confirmation seeds.

```yaml budget
max_runs: 150
max_wall_clock_min: 20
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
```

## Deliverables
A comprehensive deliverable package providing full visual evidence, interactive telemetry, publication-ready charts, 3D assets, and reproducible code:

- `video_shake_comparison.mp4`: Side-by-side synchronized video showing all 5 candidate tower designs under severe MCE earthquake ground motion (PGA = 0.70g).
- `replay_earthquake_sim.html`: Standalone interactive HTML5 3D/video rollout player with timeline scrubbing, play/pause, and camera orbit.
- `telemetry_seismic_response.csv`: Complete CSV time-history and summary table logging all telemetry channels with physical units across all evaluated conditions.
- `chart_drift_profiles.png`: High-resolution engineering chart displaying floor height vs peak inter-story drift profiles with ASCE 7 thresholds.
- `chart_fragility_curves.png`: Fragility curve diagram plotting probability of exceeding damage states as a function of ground motion intensity (PGA).
- `tower_winner_model.obj`: Exported 3D structural model of the recommended winning tower design at 1:1 scale with material definitions.
- `report.md`: Formal engineering report presenting the recommended winner, full metric comparisons, ablation findings, and physical limitations.
- `rerun_experiment.py`: Standalone, reproducible Python script to re-execute simulations, metrics processing, and chart generation from scratch.

```yaml deliverables
- id: d_video_comparison
  file: video_shake_comparison.mp4
  type: video
  required: true
  acceptance:
    - Side-by-side synchronized video showing all 5 candidate tower designs under severe MCE earthquake ground motion (PGA = 0.70g).
    - Clear visual HUD overlay displaying elapsed simulation time, ground acceleration, and real-time inter-story drift.
    - Annotations identifying structural yielding, damage onset, or collapse events.
- id: d_interactive_replay
  file: replay_earthquake_sim.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone interactive HTML5 3D/video rollout player with timeline scrubbing, play/pause, and camera orbit.
    - Real-time telemetry panel showing drift ratios and base shear alongside the 3D deformation.
- id: d_telemetry_table
  file: telemetry_seismic_response.csv
  type: telemetry_table
  required: true
  acceptance:
    - CSV format containing time-step telemetry and summary performance metrics across all candidates and ground motion intensities.
    - Standard engineering column headers with explicit units (time in s, acceleration in g, displacement in m, drift in %, shear in kN).
- id: d_chart_drift_profiles
  file: chart_drift_profiles.png
  type: chart
  required: true
  acceptance:
    - Multi-panel publication-quality chart displaying floor level vs peak inter-story drift ratio profiles for all 5 candidates.
    - Visual demarcation of ASCE 7 2.0% life-safety drift threshold.
    - Base shear coefficient vs peak floor acceleration trade-off comparison.
- id: d_chart_fragility
  file: chart_fragility_curves.png
  type: chart
  required: true
  acceptance:
    - Seismic fragility curves showing probability of exceeding damage states (Slight, Moderate, Extensive, Collapse) as a function of PGA from 0.1g to 1.2g.
    - 95% bootstrap confidence intervals across ground motion perturbation seeds.
- id: d_model_3d
  file: tower_winner_model.obj
  type: model_3d
  required: true
  acceptance:
    - Exported 3D geometry of the recommended winning tower design at 1:1 scale in OBJ format with accompanying MTL file.
    - Includes structural member topology (columns, beams, bracing/dampers/isolation bearings).
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Executive summary clearly declaring the recommended winning structural design and key quantitative margins.
    - Comparative evaluation table summarizing all primary and secondary metrics across all 5 designs.
    - Failure mode and ablation analysis explaining the dynamic mechanism behind the winner's superior performance.
    - Dedicated section on simulation capabilities, validity range, and structural engineering limitations.
- id: d_rerun_script
  file: rerun_experiment.py
  type: rerun_script
  required: true
  acceptance:
    - Standalone executable Python script that reproduces the entire simulation suite, metric calculations, and figure generation without manual intervention.
    - Accepts CLI arguments for random seeds, candidate selection, and PGA scaling factors.
```

## Presentation
The deliverables tell a cohesive, evidence-driven story structured to provide immediate clarity to both executive decision-makers and structural engineers:
- **Narrative Arc:**
  1. *The Hook:* Side-by-side synchronized video showing all five towers experiencing the severe 0.70g Kobe earthquake. The dramatic visual contrast between the catastrophic soft-story collapse of the unbraced baseline frame, the rigid high-acceleration vibration of the X-braced tower, and the graceful, decoupled stability of the winning design immediately anchors the conclusion.
  2. *The Data:* Story drift profiles and fragility curves demonstrating that the winning design preserves structural integrity within the 2.0% ASCE 7 limit across all ground motion variations.
  3. *The Explanation:* Dynamic response spectra and ablation charts demonstrating the physical mechanism (frequency decoupling vs resonant amplification).
  4. *The Recommendation:* Clear bill of materials, stiffness guidelines, and engineering recommendations for implementation.
- **Palette and Typography:**
  - Modern technical dark-mode aesthetic with slate background (`#0f172a`), high-contrast text (`#f8fafc`), and gridlines (`#334155`).
  - Distinctive color coding per candidate:
    - Baseline Unbraced Frame: Coral Red (`#ef4444`)
    - X-Braced Truss: Amber (`#f59e0b`)
    - Tuned Mass Damper: Purple (`#a855f7`)
    - Outrigger Core: Teal (`#14b8a6`)
    - Base-Isolated Tower: Cyan (`#06b6d4`)
    - Life-safety threshold: Crimson dashed line (`#dc2626`)
  - Direct line annotations instead of ambiguous legends; physical units on all axes.
- **Camera Plan:**
  - *Frontal Tracking Camera (`e_camera_front`):* Orthographic side-by-side view at $z = 10\text{ m}$ capturing synchronous lateral deflection and story shear angles.
  - *Isometric Hero Camera (`e_camera_isometric`):* Angle $35^\circ$ elevation, $45^\circ$ azimuth, capturing 3D torsional modes and base isolation displacement clearance during peak ground velocity pulses.

## Review Rubric
- **Correctness Gates (Hard Blockers):**
  - No NaN values, physics explosions, or unconstrained constraint penetrations ($> 2\text{ mm}$) in simulation telemetry.
  - The shake table accurately reproduces the prescribed Kobe accelerogram with tracking error $< 1.0\%$.
  - All 5 candidate models share identical footprint, total height, and story mass allocations to ensure an uncompromised, paired comparison.
  - Baseline unbraced frame must be included and evaluated under identical loading.
- **Plan vs. Delivered:**
  - All 8 deliverables (`video_shake_comparison.mp4`, `replay_earthquake_sim.html`, `telemetry_seismic_response.csv`, `chart_drift_profiles.png`, `chart_fragility_curves.png`, `tower_winner_model.obj`, `report.md`, `rerun_experiment.py`) exist and meet all acceptance criteria.
  - Every defined metric ($m_1$ through $m_8$) is computed and populated in `telemetry_seismic_response.csv`.
  - All deviations from this contract are logged in `deviations.md`.
- **Aesthetic Checks:**
  - *Side-by-side Video (Major):* Synchronous playback speed (1.0x real time, with slow-motion 0.25x callout during the peak pulse $t = 8\text{ s} - 14\text{ s}$), legible HUD telemetry, and non-overlapping labels.
  - *Charts (Major):* Crisp vectors/PNGs, explicit units on axes, direct series labels, ASCE 7 threshold line visually prominent.
  - *Report Structure (Blocker):* Leads directly with the winner recommendation; includes complete trade-off matrix and limitations paragraph.

## Risks
1. **Linear Spring Proxy Exploit:** Linear rotational springs in rigid-body physics engines can artificially sustain infinite moments without yielding, masking real-world structural failure.
   *Mitigation:* Implement explicit plastic hinge yielding and degradation rules in `structural_damage_proxy` with ultimate rotation capacity limits $\theta_u$ that trigger member fracture when exceeded.
2. **Moat Wall / Displacement Clearance Strike:** Base-isolated structures can appear unrealistically effective if isolation displacement is unconstrained, whereas real elastomeric bearings can impact perimeter moat retaining walls during extreme long-period pulses.
   *Mitigation:* Model physical bumper stops / moat boundary limits at $\pm 0.45\text{ m}$ displacement with non-linear contact stiffness to evaluate impact forces under extreme 1.00g shaking.
3. **Harmonic Resonance Detuning:** A Tuned Mass Damper tuned to an initial elastic natural frequency $f_1$ can become detuned as structural damage softens the frame during strong shaking, leading to sudden loss of effectiveness.
   *Mitigation:* The perturbation matrix incorporates frequency scaling sweeps ($0.85\times - 1.15\times$) and cumulative damage tracking to evaluate off-resonance and degraded-state performance.
4. **Seed Overfitting / Record Specificity:** A structural archetype might perform exceptionally well against one specific accelerogram waveform but fail under a different spectral content.
   *Mitigation:* Confirmation testing evaluates performance across multiple incidence angles ($0^\circ, 30^\circ, 45^\circ$) and requires verification on the independent, held-out 1940 El Centro seismic record.
