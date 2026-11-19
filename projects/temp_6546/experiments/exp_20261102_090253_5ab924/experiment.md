# Experiment: Minimum-Cost Two-Story Egg Drop: Impact Dynamics Simulation and Candidate Design Ranking

## Question
What is the absolute cheapest physical protection mechanism that prevents a standard Grade A Large chicken egg from fracturing when dropped from a two-story elevation (6.5 meters) onto a rigid cobblestone surface, and how do distinct mechanical energy-dissipation strategies rank in terms of unit material cost, peak impact deceleration, and survival probability?

A rigorous, conclusive answer requires:
1. Simulating 3D multi-body impact dynamics at high temporal resolution (2000 Hz, $\Delta t = 0.0005$ s) to resolve sub-millisecond peak normal contact force ($F_{contact}$) and centroid deceleration ($a_{peak}$) on the eggshell.
2. Formally evaluating candidate designs representing diverse physical paradigms: aerodynamic drag canopies, autorotation rotocopters, plastic straw crumple trusses, pneumatic balloon cushions, viscoelastic bubble wrap envelopes, granular particle dampers, and viscoelastic foam sandwiches against an unprotected bare egg baseline.
3. Establishing an explicit Bill of Materials (BOM) with unit retail material costs ($USD) grounded in standard consumer and stationery pricing.
4. Pareto-ranking candidate designs across unit cost, survival rate under crosswind and orientation perturbations, peak impact force, and payload mass.
5. Providing a mechanistic explanation of why the winning candidate succeeds by decomposing energy dissipation into aerodynamic drag work vs. contact compression work ($\bar{F} \cdot \Delta z$).

```yaml modes
- find_best
- compare
- explain
```

## Assumptions
- **a_drop_height**: Two stories corresponds to an effective drop height of $H = 6.5$ meters (~21.3 feet) from release point to the cobblestone ground surface, matching standard residential architectural dimensions and the two-story village facade depicted in the reference image (`village.jpg`). *Source:* reference (village.jpg) & designer_default. *Impact if wrong:* high; lower heights reduce impact velocity $v = \sqrt{2gh}$, whereas higher heights increase required stopping distance $\Delta z$.
- **a_egg_physical_properties**: Grade A Large chicken egg has an average mass of $m = 58.0$ g ($0.058$ kg), modeled as an ellipsoid of revolution (prolate spheroid) with semi-major axis $r_a = 0.0285$ m (length 57.0 mm) and semi-minor axes $r_b = r_c = 0.0220$ m (diameter 44.0 mm). Shell thickness is $t = 0.35$ mm with density $\rho \approx 1080\,\text{kg/m}^3$. *Source:* web_research (USDA Poultry Standards & Romanoff & Romanoff, 1949). *Impact if wrong:* low; egg mass variance in commercial Grade A is tightly bounded between 54 g and 62 g.
- **a_eggshell_fracture_thresholds**: The eggshell fails (fractures or shatters) if the instantaneous normal contact force exceeds $F_{crit} = 28.0$ N (conservative threshold spanning equatorial limit of ~22–25 N and longitudinal pole limit of ~35–45 N) or if peak deceleration exceeds $a_{crit} = 50.0\,\text{g}$ ($490.5\,\text{m/s}^2$). *Source:* web_research (Carter 1977, "The strength of the eggshell: a review"; Voisey & Hunt 1974). *Impact if wrong:* medium; relative rankings remain preserved even if absolute shell strength shifts by $\pm 15\%$.
- **a_ground_pavement_surface**: The landing ground is a paved cobblestone street modeled as a rigid MuJoCo plane with dry Coulomb friction $\mu = 0.70$ and restitution coefficient $e \approx 0.15$. *Source:* reference (village.jpg paved cobblestone street) & designer_default. *Impact if wrong:* low; rigid stone contact represents the most challenging, unyielding landing surface.
- **a_atmospheric_conditions**: Ambient air at sea level ($T = 20^\circ\text{C}$) has density $\rho = 1.225\,\text{kg/m}^3$ and dynamic viscosity $\mu_{air} = 1.81 \times 10^{-5}\,\text{Pa}\cdot\text{s}$. Stochastic horizontal crosswind gusts are modeled in range $[-1.5, +1.5]$ m/s. *Source:* designer_default. *Impact if wrong:* low.
- **a_material_cost_basis**: Unit material costs are derived from consumer retail benchmarks (supermarket/stationery packaging packs amortized per unit item used): standard drinking straws ($0.010/ea), HDPE grocery shopping bag ($0.020/ea), 9-inch latex balloons ($0.060/ea), rubber bands ($0.010/ea), masking/duct tape ($0.015/m), 10mm bubble wrap ($0.120 per 30x30 cm sheet), kitchen sponge ($0.200/ea), paper cup ($0.030/ea), popped corn ($0.004/g), scrap cardboard packaging ($0.030/sheet). *Source:* web_research (retail stationery/hardware databases). *Impact if wrong:* low; costs reflect reproducible real-world retail purchasing.
- **a_solver_integrator_timestep**: Multi-body collision dynamics are integrated using the Runge-Kutta 4th order (RK4) integrator with a fine simulation timestep $\Delta t = 0.0005$ s ($2000$ Hz) to avoid contact chatter and accurately resolve sub-millisecond deceleration spikes during landing impact. *Source:* designer_default. *Impact if wrong:* high; coarse timesteps ($dt \ge 0.002$ s) introduce numerical penetration and false peak force spikes.

## World, Anchors & Overlays
Inspection of `world.xml` reveals:
- Stage contains an immutable 50m × 50m flat floor plane (`geom name="floor"`), standard gravitational acceleration ($g = -9.81\,\text{m/s}^2$), and default lighting.
- No drop tower, elevated platforms, egg payloads, or protection apparatus exist in `world.xml`.
- The world stage is strictly immutable. All experiment components—including the 6.5-meter vertical drop release site, building facade visual reference, egg payload body, protective structural capsules, contact sensors, accelerometers, and tracking cameras—are injected as MuJoCo overlays.

```yaml anchors
- name: floor
  kind: geom
  status: exists
- name: drop_release_site
  kind: site
  status: create_as_overlay
- name: landing_impact_site
  kind: site
  status: create_as_overlay
- name: tower_base_site
  kind: site
  status: create_as_overlay
- name: camera_overview_site
  kind: site
  status: create_as_overlay
- name: camera_macro_site
  kind: site
  status: create_as_overlay
```

```yaml overlays
- id: e_two_story_backdrop
  kind: test_object
  anchor: tower_base_site
- id: e_egg_payload
  kind: subject_part
  anchor: drop_release_site
- id: e_protective_capsule
  kind: subject_part
  anchor: drop_release_site
- id: e_egg_accelerometer
  kind: sensor
  anchor: drop_release_site
- id: e_eggshell_contact_sensor
  kind: sensor
  anchor: drop_release_site
- id: e_highspeed_impact_cam
  kind: camera
  anchor: camera_macro_site
- id: e_overview_descent_cam
  kind: camera
  anchor: camera_overview_site
```

## Subject
The subject under study is the physical protection design enclosing the egg payload. We compare seven distinct candidate engineering strategies spanning different physical dissipation principles, plus one unprotected baseline control:

1. **Baseline Control (`c_baseline_bare_egg`)**:
   - Unprotected bare egg dropped directly from 6.5 m.
   - Represents the unmitigated free-fall impact: $v_{impact} = \sqrt{2gh} \approx 11.3$ m/s, kinetic energy $E_k \approx 3.7$ J, stopping distance $< 0.8$ mm, peak force $> 3,000$ N, guaranteed $100\%$ shell shattering.
   - Unit Material Cost: **$0.00**.

2. **Cardboard Auto-Rotating Rotocopter (`c_cardboard_rotocopter`)**:
   - Strategy: *Rotary Aerodynamic Lift + Crumple Nose Cone*.
   - Assembly: 2 pitched fold-out cardboard blades ($25 \times 4$ cm) on a lightweight central spindle, with a pleated cardboard conical crumple nose (height 6 cm) beneath the egg cradle.
   - Mechanism: Autorotation generates steady lift ($C_L \approx 0.65, C_D \approx 1.1$) during descent, governing terminal velocity to ~4.8 m/s; the conical paper/cardboard tip crumples plastically on contact over 4 cm to arrest residual kinetic energy.
   - Bill of Materials: Scrap corrugated cardboard ($0.04), toothpick/pin pivot ($0.02), tape/glue ($0.03).
   - Unit Material Cost: **$0.09**.

3. **Grocery Bag Parachute & Paper Suspension Cup (`c_grocery_parachute_cup`)**:
   - Strategy: *Aerodynamic Canopy Drag + Tensile Suspension*.
   - Assembly: Recycled HDPE grocery shopping bag configured as a hemispherical parachute canopy (diameter $D = 0.55$ m, 4 cotton suspension lines $L = 0.65$ m), suspending a lightweight paper bathroom cup with 3 cotton balls at the bottom.
   - Mechanism: Large aerodynamic drag area ($C_D \approx 1.35$) dramatically reduces descent velocity to terminal speed $v_t \approx 3.8$ m/s ($E_k \approx 0.45$ J); cotton balls and cup base flexure absorb landing shock.
   - Bill of Materials: 1 recycled HDPE shopping bag ($0.02), 4 cotton strings ($0.04), 1 paper cup ($0.03), 4 cotton balls ($0.06).
   - Unit Material Cost: **$0.15**.

4. **Balloon Airbag Cluster Capsule (`c_balloon_airbag_cluster`)**:
   - Strategy: *Pneumatic Gas Compression & Restitution Damping*.
   - Assembly: 3 standard 9-inch latex balloons under-inflated to ~13 cm diameter, arranged in a symmetric tetrahedral cluster around the egg with elastic rubber band webbing holding the egg at the geometric center.
   - Mechanism: Impact compresses the enclosed gas pockets following isentropic relation $P V^\gamma = \text{const}$, spreading deceleration over $\Delta z \approx 6-8$ cm; outer rubber friction damps rebound.
   - Bill of Materials: 3 latex balloons ($3 \times 0.060 = \$0.18$), 3 rubber bands ($3 \times 0.010 = \$0.03$), 0.2 m tape ($0.01).
   - Unit Material Cost: **$0.22**.

5. **Bubble Wrap & Rubber Band Cocoon (`c_bubble_wrap_cocoon`)**:
   - Strategy: *Viscoelastic Polymer Damping & Micro-Cell Cushioning*.
   - Assembly: 3 concentric wraps of 10mm sealed-air polyethylene bubble wrap ($30 \times 30$ cm sheet) secured snugly with 4 cross-woven elastic rubber bands.
   - Mechanism: Micro-air cell compression and viscoelastic polymer yielding provide progressive resistance, extending contact duration from 1 ms to ~25 ms and distributing normal contact stress evenly across the eggshell surface.
   - Bill of Materials: 1 bubble wrap sheet ($0.16), 4 rubber bands ($0.04), 0.3 m tape ($0.01).
   - Unit Material Cost: **$0.21**.

6. **Straw & Masking Tape Geodesic Crumple Cage (`c_straw_truss_cage`)**:
   - Strategy: *Mechanical Truss Buckling & Hammock Suspension*.
   - Assembly: 24 plastic polypropylene drinking straws joined with masking tape into an octahedral tensegrity frame (diameter 18 cm), with a central tape web suspending the egg.
   - Mechanism: Ground impact forces exterior triangular straw struts to buckle plastically at Euler critical load ($P_{cr} \approx 6.5$ N per straw), absorbing kinetic energy through progressive structural deformation while keeping egg contact force below 18 N.
   - Bill of Materials: 24 drinking straws ($24 \times 0.010 = \$0.24$), 1.5 m masking tape ($0.04).
   - Unit Material Cost: **$0.28**.

7. **Popcorn Granular Media Carton (`c_popcorn_cushion_box`)**:
   - Strategy: *Granular Particle Compaction & Micro-Foam Crushing*.
   - Assembly: Lightweight folding paperboard carton ($10 \times 10 \times 12$ cm) filled with 45 g popped corn (puffed starch granules), surrounding the egg suspended in the center.
   - Mechanism: Impact kinetic energy is dissipated via inter-particle frictional sliding, granular reorientation, and plastic crushing of the foamed starch cells.
   - Bill of Materials: Cardboard folding carton ($0.08), 45 g popped corn ($0.18), tape closure ($0.04).
   - Unit Material Cost: **$0.30**.

8. **Dual Kitchen Sponge Elastic Sandwich (`c_sponge_sandwich`)**:
   - Strategy: *Open-Cell Viscoelastic Polyurethane Foam Damping*.
   - Assembly: 2 rectangular cellulose/polyurethane kitchen sponges ($11 \times 7 \times 2.5$ cm) hollowed out slightly in the center to seat the egg, bound with 4 elastic rubber bands.
   - Mechanism: Viscoelastic cell-wall bending and pneumatic air expulsion through open pores provide progressive compressive resistance over $\sim 3.5$ cm deflection.
   - Bill of Materials: 2 kitchen sponges ($2 \times 0.200 = \$0.40$), 4 rubber bands ($0.04).
   - Unit Material Cost: **$0.44**.

```yaml subject
kind: design
source: mixed
baseline: c_baseline_bare_egg
```

## Scenario
The test scenario evaluates dropping the protected egg package from rest at height $H = 6.5$ meters above the rigid cobblestone ground.

- **Fixed Factors**:
  - Nominal release elevation: $z_{release} = 6.50$ m.
  - Gravitational acceleration: $g = [0, 0, -9.81]\,\text{m/s}^2$.
  - Target landing surface: rigid planar cobblestone pavement ($z = 0$).
  - Atmospheric sea-level air density: $\rho = 1.225\,\text{kg/m}^3$.
  - Egg payload: Grade A Large egg ($m = 0.058$ kg, semi-axes $0.0285 \times 0.022 \times 0.022$ m).
  - Maximum rollout episode duration: $T = 3.5$ s (sufficient for full descent, impact, and rebound damping).
- **Varied Across Evaluations (Perturbations for Robustness)**:
  - Initial release pitch angle: $\theta \in [-15^\circ, +15^\circ]$.
  - Initial release roll angle: $\phi \in [-15^\circ, +15^\circ]$.
  - Initial release yaw heading: $\psi \in [0^\circ, 360^\circ]$.
  - Stochastic crosswind velocity: $v_{wind, x}, v_{wind, y} \in [-1.5, +1.5]$ m/s.
  - Drop height variation: $H \in [6.2, 6.8]$ m ($\pm 5\%$, testing elevation tolerances).
  - Initial release angular velocity: $\omega_{init} \in [-0.8, +0.8]$ rad/s (tumbling disturbance).

```yaml scenario
kind: sweep
perturbed:
  - release_pitch_deg
  - release_roll_deg
  - release_yaw_deg
  - crosswind_velocity_x
  - crosswind_velocity_y
  - drop_height_m
  - initial_angular_velocity
```

## Evaluator
The evaluation pipeline combines native MuJoCo multi-body physics with coupled aerodynamic and material response solvers:

1. **Multi-Body Contact & Kinematics Engine (`physics`)**:
   - Native MuJoCo multi-body dynamics executing at 2000 Hz ($\Delta t = 0.0005$ s) with RK4 integrator.
   - Solves 6-DOF unconstrained spatial trajectories, rigid payload-capsule kinematics, multi-contact impulse exchanges with cobblestone floor, and rebound mechanics using elliptic friction cones (`cone="elliptic"`).
2. **Aerodynamic Drag & Autorotation Solver (`aero_solver`)**:
   - Coupled aerodynamic force model applying quadratic drag $F_D = \frac{1}{2} \rho C_D A_{eff} v_{rel}^2$ and autorotational blade lift/torque $F_L = \frac{1}{2} \rho C_L A_{blade} (\omega r)^2$ based on instantaneous package velocity relative to crosswind vectors.
   - For parachute canopies, incorporates dynamic inflation lag ($\tau_{inflate} = 0.30$ s) to model canopy unfurling realism during free fall.
   - Validity range: $1.0 \le v_{rel} \le 15.0$ m/s, $10^4 \le Re \le 3 \times 10^5$.
3. **Capsule Compliance & Crumple Constitutive Model (`material_response_model`)**:
   - Implements material-specific constitutive stiffness, plastic deformation thresholds (Euler straw buckling, cardboard crease yielding), and viscoelastic contact parameters (`solref`, `solimp`) calibrated to experimental force-deflection data.
4. **Eggshell Stress & Fracture Evaluator (`damage_evaluator`)**:
   - Synchronously monitors normal contact forces ($F_{contact}(t)$) on the eggshell geom and centroid translational acceleration ($a_{egg}(t)$).
   - Computes continuous damage index:
     $$D(t) = \max\left( \frac{F_{contact}(t)}{F_{crit}}, \, \frac{\|\mathbf{a}_{egg}(t)\|}{a_{crit}} \right)$$
   - Shell fracture flag is triggered if $D(t) \ge 1.0$ at any instant during the landing episode.
5. **Cost Engine (`cost_engine`)**:
   - Evaluates total unit materials cost ($USD) for each design candidate based on physical item count and amortized consumer retail rates.
6. **High-Frequency Telemetry Logger (`telemetry_logger`)**:
   - Synchronously streams 2000 Hz time-series data of payload position $(x,y,z)$, velocity $(\dot{x}, \dot{y}, \dot{z})$, acceleration $(\ddot{x}, \ddot{y}, \ddot{z})$, contact force vectors, kinetic/potential energy, and damage index.

```yaml components
- id: physics
  kind: mujoco
  role: High-fidelity multi-body simulation of 6-DOF drop kinematics, payload-capsule constraint dynamics, and non-smooth unilateral contacts against rigid cobblestone ground.
  fidelity: native
- id: aero_solver
  kind: proxy_solver
  role: Aerodynamic canopy drag and autorotation blade lift/torque integration applying continuous fluid forces opposing descent velocity.
  fidelity: proxy
- id: material_response_model
  kind: proxy_solver
  role: Calibrated structural compliance, plastic truss buckling, and viscoelastic foam contact dynamics model.
  fidelity: proxy
- id: damage_evaluator
  kind: rule_engine
  role: Biomechanical failure detector monitoring eggshell peak normal contact force and centroid deceleration against established fracture limits.
  fidelity: native
- id: cost_engine
  kind: rule_engine
  role: Bill of Materials unit retail cost calculator tabulating total material expense in USD.
  fidelity: native
- id: telemetry_logger
  kind: rule_engine
  role: 2000 Hz synchronous telemetry recorder logging kinematics, contact forces, deceleration profiles, and work-energy budgets.
  fidelity: native
```

### What this simulation can and cannot tell you.
This simulation accurately models 3D rigid-body spatial trajectory dynamics, terminal descent velocities under aerodynamic drag, kinetic energy partitioning upon ground collision, contact duration elongation ($\Delta t$), and peak normal impact forces transmitted to the egg payload. It can definitively determine whether a candidate design slows descent sufficiently and cushions the landing impact to maintain peak eggshell deceleration and compressive force below the empirical rupture limits of large avian eggs. However, it models the eggshell as an intact prolate spheroid with a calibrated failure boundary ($F_{crit} = 28.0$ N, $a_{crit} = 50.0\,\text{g}$) rather than simulating micro-crack initiation, progressive acoustic fracture propagation through the crystalline calcite matrix, or fluid-structure sloshing of yolk and albumen inside the shell membrane.

## Metrics
- **m_unit_cost** (USD): Total Bill of Materials retail cost required to construct one unit of the protective package, computed by summing unit material components in USD. Data source: `cost_engine`.
- **m_survival_rate** (%): Percentage of evaluation drop episodes in which the egg completes the landing event without triggering shell fracture ($D(t) < 1.0$, $F_{contact} \le 28.0$ N, and $a_{peak} \le 50.0\,\text{g}$). Data source: `damage_evaluator`.
- **m_peak_contact_force** (N): Maximum instantaneous normal contact force experienced by the eggshell geom during the landing impact: $F_{peak} = \max_{t \in [0, T]} F_{contact}(t)$. Data source: `telemetry_logger`.
- **m_peak_deceleration** (g): Maximum centroid deceleration experienced by the egg during ground impact, normalized by standard gravity ($1\,\text{g} = 9.81\,\text{m/s}^2$): $a_{peak} = \frac{1}{9.81} \max_{t \in [t_{impact}, T]} \|\ddot{\mathbf{x}}_{egg}(t)\|$. Data source: `telemetry_logger`.
- **m_terminal_impact_velocity** (m/s): Magnitude of vertical velocity $|\dot{z}|$ immediately prior to initial contact with the ground plane: $v_{impact} = |\dot{z}(t_{impact}^-)|$. Data source: `telemetry_logger`.
- **m_impact_duration** (ms): Contact duration over which the landing deceleration pulse occurs, defined as the continuous time interval during which contact force exceeds 1.0 N: $\Delta t = t_{contact\_end} - t_{contact\_start}$. Data source: `telemetry_logger`.
- **m_stopping_distance** (cm): Total vertical displacement of the egg center of mass from the instant of first capsule ground contact to the lowest vertical position reached during compression: $\Delta z_{stop} = (z_{egg}(t_{touch}) - \min_{t} z_{egg}(t)) \times 100$. Data source: `telemetry_logger`.
- **m_package_mass** (g): Total combined mass of the protective apparatus and egg payload in grams: $M_{total} = m_{egg} + m_{protection}$. Data source: `physics`.
- **m_cost_survival_efficiency** (score): Dimensionless composite cost-effectiveness index rewarding high survival probability and penalizing unit material expense:
  $$\Phi = \frac{m\_survival\_rate}{m\_unit\_cost + 0.05}$$
  Data source: computed from `m_survival_rate` and `m_unit_cost`.
- **m_rebound_height** (cm): Peak vertical altitude attained by the egg on the primary bounce following ground impact: $h_{bounce} = (\max_{t > t_{rebound}} z_{egg}(t)) \times 100$. Data source: `telemetry_logger`.

```yaml success_criteria
- id: sc_survival_rate
  metric: m_survival_rate
  op: ">="
  value: 95.0
  statement: The winning egg protection design must achieve an empirical survival rate of at least 95.0% across all perturbed drop seeds.
- id: sc_peak_contact_force
  metric: m_peak_contact_force
  op: "<="
  value: 28.0
  statement: Peak normal contact force on the eggshell must remain at or below 28.0 N to prevent compressive shell rupture.
- id: sc_peak_deceleration
  metric: m_peak_deceleration
  op: "<="
  value: 50.0
  statement: Peak deceleration experienced by the egg centroid must remain at or below 50.0 g to prevent inertia-induced shattering.
- id: sc_unit_cost
  metric: m_unit_cost
  op: "<="
  value: 0.20
  statement: The target cheapest candidate design must cost no more than $0.20 USD in Bill of Materials unit material cost.
```

## Answer Rule
The experiment operates in `find_best`, `compare`, and `explain` modes. Candidate designs are first filtered by survival feasibility, then ranked to identify the cheapest viable solution.

```yaml answer_rule
kind: pareto_pick
primary_metrics:
  - m_unit_cost
  - m_survival_rate
```

**Selection and Ranking Protocol**:
1. **Feasibility Filter**: A candidate design is deemed *viable* if and only if it satisfies all success criteria:
   - $m\_survival\_rate \ge 95.0\%$ across all evaluation runs.
   - Mean peak contact force $\bar{F}_{peak} \le 28.0$ N.
   - Mean peak deceleration $\bar{a}_{peak} \le 50.0\,\text{g}$.
2. **Cheapest Design Selection (`find_best`)**:
   - Among all viable candidates, the one with the lowest Bill of Materials unit cost ($m\_unit\_cost$) is declared the overall winner and recommended design.
   - If two candidates tie in unit cost within $\$0.02$, the tie is broken in favor of the candidate with the lower mean peak contact force (higher safety factor).
3. **Candidate Ranking (`compare`)**:
   - All 8 candidates are ranked along a 2D Pareto frontier of Unit Cost vs. Survival Rate, as well as by their composite efficiency index ($m\_cost\_survival\_efficiency$).
4. **Physical Mechanism Explanation (`explain`)**:
   - The report must dissect the deceleration trace $\ddot{z}(t)$ and work-energy balance of the winning candidate, explaining how it mitigates impact (aerodynamic velocity reduction vs. impact duration extension $\Delta t$ vs. plastic strain absorption).

**Negative Result Handling**:
If zero candidate designs achieve $m\_survival\_rate \ge 95.0\%$, the report will explicitly state that a two-story unguided drop cannot be reliably survived using sub-$0.50 household materials under random crosswinds and release orientations. It will identify the closest candidate, pinpoint its primary failure mode (e.g. inverted landing, canopy tangled, strut bottoming out), and specify the minimum cost increment or design modification required to achieve viability.

## Evidence Standard
1. **Sanity Checks**:
   - Zero NaNs, infinite coordinates, or solver divergences in generalized positions ($q_{pos}$), velocities ($q_{vel}$), or contact forces.
   - Maximum contact penetration depth between any geom and the rigid floor must remain below $2.0$ mm; any episode exceeding $4.0$ mm penetration is flagged numerically invalid and re-run with halved timestep.
   - Baseline unprotected egg (`c_baseline_bare_egg`) must exhibit $100\%$ fracture rate (0% survival) with peak deceleration $> 500\,\text{g}$ and peak force $> 1,000$ N, confirming the unyielding severity of the two-story cobblestone impact.
   - Total energy conservation check during free fall prior to ground contact: $\Delta E = E_k + E_p - W_{drag} = 0 \pm 1.5\%$.
2. **Confirmation**:
   - The winning design and top challengers must be re-evaluated on 10 fresh, completely disjoint validation seeds (`seeds.validation: [201...210]`) with independent crosswind and release angle realizations.
   - Integrator step verification: Top candidates are re-tested with a doubled temporal resolution ($\Delta t = 0.00025$ s, $4000$ Hz) to verify that contact force peaks and survival determinations are numerically invariant.
3. **Robustness Testing**:
   - Evaluated across a parametric matrix of 8 candidates × 10 search seeds across varying drop heights ($6.2$ m, $6.5$ m, $6.8$ m), release pitch/roll tilt angles ($\pm 15^\circ$), and crosswind gusts ($\pm 1.5$ m/s).
   - All primary metrics reported with sample mean, standard deviation, and 95% bootstrap confidence intervals, never isolated single-run values.
4. **Ablation Analysis**:
   - To isolate why specific designs succeed, perform two targeted ablations on the top-performing candidates:
     1. *Aero-only vs. Cushion-only*: Evaluate the parachute design with zero internal cotton/cup cushioning, and evaluate the cushion design dropped in a vacuum ($C_D = 0$, free fall at full 11.3 m/s).
     2. *Orientation Sensitivity*: Evaluate survival rate under strictly vertical release versus severe $30^\circ$ release tilt to quantify aerodynamic self-righting stability.

## Budget & Provenance
The budget provides full coverage across all candidate designs, search seeds, validation seeds, and ablation configurations:
- Search phase: 8 design candidates × 10 search seeds = 80 drop episodes.
- Perturbation sweep: Top 4 candidate designs × 10 seeds × 3 drop heights = 120 drop episodes.
- Validation confirmation: Top 3 candidate designs × 10 validation seeds = 30 drop episodes.
- Ablation runs: 3 designs × 2 ablation conditions × 5 seeds = 30 drop episodes.
- Total simulation runs: 260 episodes. At ~0.4 s per headless drop rollout in MuJoCo, total simulation time is under 4 minutes wall-clock.

```yaml budget
max_runs: 300
max_wall_clock_min: 15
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
- [x] Executive engineering report (`report.md`) detailing the cheapest viable egg drop design, Bill of Materials breakdown, Pareto candidate ranking, impact dynamics analysis, and real-world assembly guidelines.
- [x] Self-contained headless reproduction script (`reproduce.py`) executing all simulation rollouts and computing metrics autonomously.
- [x] Standalone interactive HTML5 rollout replay (`interactive_replay.html`) featuring multi-angle views, playback scrubbing, slow-motion (0.25x), and live synchronized telemetry HUD.
- [x] Multi-candidate drop comparison video (`candidate_drop_comparison.mp4`) showcasing side-by-side drops of the baseline, winning design, and runner-up designs with slow-motion impact zooms.
- [x] Summary metrics CSV table (`telemetry_summary.csv`) recording episode-level results across all seeds and designs.
- [x] High-frequency 2000 Hz impact telemetry dataset (`impact_telemetry_timeseries.parquet` or CSV) recording contact force, acceleration, and position traces.
- [x] Unit Cost vs. Survival Rate Pareto frontier chart (`cost_vs_survivability_pareto.png`).
- [x] High-resolution impact deceleration and contact force profiles chart (`impact_deceleration_force_traces.png`).
- [x] Energy dissipation breakdown chart (`energy_dissipation_breakdown.png`) comparing kinetic, drag, and strain work.
- [x] MuJoCo MJCF 3D overlay model (`egg_drop_overlays.xml`) defining all candidate protection geometries, egg body, and drop tower anchors.

```yaml deliverables
- id: d_report
  file: report.md
  type: report
  required: true
  acceptance:
    - Executive summary directly answering what is the cheapest viable way to drop an egg from two stories without breaking it.
    - Comprehensive Bill of Materials (BOM) table detailing unit retail material costs in USD for all 8 candidates.
    - Performance ranking table listing m_unit_cost, m_survival_rate, m_peak_contact_force, m_peak_deceleration, m_terminal_impact_velocity, and m_package_mass.
    - Pareto optimality analysis identifying dominant and dominated design candidates.
    - Mechanistic explanation of impact dynamics contrasting aerodynamic terminal velocity reduction against structural contact cushion extension.
    - Practical build guide with assembly tolerances and failure risks for physical classroom/competition replication.
- id: d_rerun_script
  file: reproduce.py
  type: rerun_script
  required: true
  acceptance:
    - Headless executable Python script executing end-to-end without graphical display requirements.
    - Runs drop simulations across all candidate designs and seeds, tabulating all defined metrics.
    - Generates and saves telemetry_summary.csv and verifies machine-checked success criteria.
- id: d_interactive_replay
  file: interactive_replay.html
  type: interactive_replay
  required: true
  acceptance:
    - Standalone browser-executable HTML5 interactive viewer requiring zero external servers or network CDN dependencies.
    - Scrub slider, play/pause controls, variable speed playback (0.1x slow motion to 2.0x), and frame-stepping.
    - Synchronized telemetry HUD displaying live altitude, vertical velocity, centroid g-force, instantaneous contact force, and eggshell damage index.
    - Multi-camera toggle between full 6.5 m descent tracking view and ground-level high-speed impact macro view.
- id: d_comparison_video
  file: candidate_drop_comparison.mp4
  type: video
  required: true
  acceptance:
    - High-definition synchronized video comparing bare egg baseline against the top candidate designs dropping from 6.5 meters.
    - Dynamic zoom-in to ground impact with 0.1x slow-motion replay of the critical 50 ms contact event.
    - Visual telemetry overlays displaying instantaneous deceleration (g), contact force (N), and survival status banner (SURVIVED / SHATTERED).
- id: d_telemetry_summary
  file: telemetry_summary.csv
  type: telemetry_table
  required: true
  acceptance:
    - Tabular dataset containing row entries for every evaluation run: episode_id, design_name, seed, drop_height_m, release_tilt_deg, crosswind_speed_ms, survived_flag, unit_cost_usd, peak_contact_force_n, peak_deceleration_g, impact_velocity_ms, impact_duration_ms, stopping_distance_cm, package_mass_g.
    - Complete header documentation with SI physical units specified.
- id: d_high_freq_telemetry
  file: impact_telemetry_timeseries.parquet
  type: telemetry_table
  required: true
  acceptance:
    - Synchronous 2000 Hz time-series dataset covering the landing window for representative runs of all candidate designs.
    - Columns include timestamp_s, altitude_z, vertical_velocity_vz, vertical_accel_az, contact_force_total_n, contact_force_normal_n, damage_index, and kinetic_energy_j.
- id: d_pareto_chart
  file: cost_vs_survivability_pareto.png
  type: chart
  required: true
  acceptance:
    - Scatter plot displaying Unit Material Cost ($USD) on x-axis vs. Egg Survival Rate (%) on y-axis for all candidates.
    - Highlighted Pareto-optimal frontier curve connecting dominant non-dominated solutions.
    - Error bars showing 95% bootstrap confidence intervals for survival rate.
    - Callout annotation labeling the recommended minimum-cost winner.
- id: d_impact_dynamics_trace
  file: impact_deceleration_force_traces.png
  type: chart
  required: true
  acceptance:
    - High-resolution multi-panel plot comparing deceleration $\ddot{z}(t)$ and contact force $F_{contact}(t)$ profiles across time for baseline vs. top candidates.
    - Explicit horizontal threshold dashed line marking eggshell critical fracture force ($28.0$ N) and acceleration limit ($50\,\text{g}$).
    - Contact duration annotations ($\Delta t$) highlighting impulse elongation.
- id: d_energy_breakdown_chart
  file: energy_dissipation_breakdown.png
  type: chart
  required: true
  acceptance:
    - Stacked bar chart showing total gravitational potential energy ($m g H \approx 3.7$ J) partitioned into: Work done by aerodynamic drag, Work done by plastic/viscoelastic structural deformation, and Residual impact kinetic energy absorbed by the egg.
    - Clear color coding and quantitative percentages labeled per bar.
- id: d_model_overlays
  file: egg_drop_overlays.xml
  type: model_3d
  required: true
  acceptance:
    - Syntactically valid MuJoCo MJCF XML overlay referencing world.xml without modifying the base file.
    - Defines prolate spheroid egg payload with accurate mass, inertia, and visual shell appearance.
    - Defines 3D candidate protective structures (parachute canopy, autorotation blades, straw cage struts, balloons, bubble wrap shell) with appropriate collision geometries.
```

## Presentation
1. **Narrative Arc**:
   - *Act 1: The Physics of Destruction*: Establish the baseline problem. A Grade A egg dropped from 6.5 meters hits cobblestone at 11.3 m/s ($40.7$ km/h), generating $> 3,000$ N of shattering contact force within 0.8 ms.
   - *Act 2: The Engineering Candidates*: Introduce the 7 contenders representing fundamentally different physical strategies (aerodynamic drag, rotary lift, elastic pneumatic cushioning, plastic truss buckling, viscoelastic foam, and granular dispersion).
   - *Act 3: The Impact Dynamics Showdown*: High-speed slow-motion replays and 2000 Hz sensor traces reveal the physical mechanism of survival: stretching the stopping time $\Delta t$ from 1 ms to $> 25$ ms or dropping terminal velocity below 4 m/s.
   - *Act 4: The Minimum-Cost Verdict*: Present the Bill of Materials and the Pareto cost-survival curve, crowning the undisputed cheapest viable design with exact build instructions.
2. **Visual Palette & Typography**:
   - Aesthetic theme: Technical engineering dashboard with high-contrast scientific styling.
   - Background: Dark slate (`#13171F`), panel containers (`#1D2330`), gridlines (`#2A3245`).
   - Signal colors:
     - Recommended Winner: Electric Cyan (`#00E5FF`).
     - Survived Status: Emerald Green (`#00E676`).
     - Fractured / Baseline: Crimson Coral (`#FF3D00`).
     - Critical Thresholds: Warning Amber (`#FFC400`).
     - Telemetry traces: Polar White (`#F5F5F7`) and Cobalt Blue (`#2979FF`).
   - Typography: Clean sans-serif (Inter / Roboto) for chart labels; monospace (JetBrains Mono) for numerical values, costs, and equations.
3. **Camera Plan**:
   - `cam_descent_tracking`: Smoothly tracks the payload center of mass from release at 6.5 m to ground level, capturing canopy deployment, stability, and trajectory drift.
   - `cam_ground_macro`: High-speed close-up camera positioned 0.8 m from the cobblestone impact site, framed tightly on the landing zone to capture millisecond-by-millisecond structural compression, deformation, and rebound.
   - `cam_ortho_profile`: Fixed wide orthographic view capturing the full two-story building facade backdrop and vertical drop line.

## Review Rubric
- **Correctness Gates (Hard Blockers)**:
  - Base `world.xml` remains strictly unmodified; all new assets reside in `egg_drop_overlays.xml`.
  - Multi-body physics executes without NaN, infinity, or contact penetration exceeding $4.0$ mm.
  - Baseline bare egg (`c_baseline_bare_egg`) fractures in $100\%$ of evaluations, validating unmitigated drop lethality.
  - Winning design satisfies all four success criteria ($m\_survival\_rate \ge 95\%$, $F_{peak} \le 28$ N, $a_{peak} \le 50\,\text{g}$, $m\_unit\_cost \le \$0.20$).
  - Autonomous reproduction script `reproduce.py` runs end-to-end and reproduces summary metrics within 5% tolerance.
- **Plan vs. Delivered**:
  - All 10 deliverables are produced with specified filenames and fulfill all acceptance criteria.
  - Any engineering trade-offs or design variations are fully logged in `deviations.md`.
- **Aesthetic Checks**:
  - Synchronized comparison video features clear candidate labels, slow-motion callouts, and readable HUD telemetry (Severity: Major).
  - All charts feature clear physical SI units on both axes, explicit line legends or direct annotations, and minimum 300 DPI resolution (Severity: Minor).
  - Interactive HTML5 replay provides responsive timeline scrubbing, play/pause controls, and dual camera views without external network dependencies (Severity: Major).

## Risks
1. **Unrealistic Contact Impulse Spikes from Contact Solver Chatter**:
   - *Risk*: Standard penalty-based contact formulations can generate artificial high-frequency force spikes that falsely trigger eggshell fracture thresholds.
   - *Mitigation*: Integrate dynamics with 4th-order Runge-Kutta at $\Delta t = 0.0005$ s ($2000$ Hz), calibrate contact impedance (`solref=[0.004, 1.0]`, `solimp=[0.9, 0.95, 0.001]`), and apply a 200 Hz low-pass Butterworth filter matching standard SAE J211 crash test telemetry standards.
2. **Instantaneous Parachute Deployment Exploits**:
   - *Risk*: A simulated parachute that generates full drag instantaneously upon drop release would unrealisticly decelerate the payload before free fall develops.
   - *Mitigation*: Incorporate a dynamic canopy inflation lag model ($\tau_{inflate} = 0.30$ s) where drag area scales as $A(t) = A_0 (1 - e^{-t/\tau})$, reflecting realistic physical opening delays.
3. **Arbitrary or Subjective Material Costing**:
   - *Risk*: Ranking outcomes could be distorted by artificially inflating or deflating individual item prices.
   - *Mitigation*: Ground all Bill of Materials costs strictly in transparent, amortized unit retail prices sourced from standard consumer packaging (e.g. 100-pack straws at $1.00 = $0.010/straw; grocery bag = $0.020).
4. **Orientation and Wind Seed Overfitting**:
   - *Risk*: A candidate design could survive purely due to an upright landing on a single deterministic seed, but fail under realistic wind tilt.
   - *Mitigation*: Enforce a comprehensive robustness sweep across 10 search seeds and 10 disjoint validation seeds (`validation: [201...210]`) with randomized release angles ($\pm 15^\circ$) and crosswind gusts ($\pm 1.5$ m/s).
