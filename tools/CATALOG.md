# o5 Shape Capability & Tool Catalog

This catalog defines what **o5 Shape Preview Headless** can simulate, build, and deliver. Use this as your reference when drafting `experiment.md`.

---

## 1. Simulation Backends & Evaluators

| Backend | Kind | Status / Validity Range | Typical Use Cases |
| :--- | :--- | :--- | :--- |
| **MuJoCo (Native)** | `mujoco` | **Native**. High-fidelity rigid-body dynamics, contact friction cones, joint constraints, actuator limits, gyroscopes/accelerometers. | Drop tests, domino chains, robotics locomotion, structural shaking, projectile impact, mechanical linkages. |
| **Deep Reinforcement Learning (Native)** | `kernel.sim` / `rl` | **Native**. State-of-the-art continuous PPO and Soft Actor-Critic (SAC) with automatic space deduction, twin Q-critics, auto-alpha tuning, and parallel vectorized rollouts (`make_vec`). | Quadruped/biped locomotion, obstacle traversal, terrain navigation, continuous robotic control. |
| **Evolutionary Morphology Engine (Native)** | `kernel.sim` / `evolve` | **Native**. CMA-ES continuous parameter adaptation, Genetic Algorithms, and MAP-Elites Quality-Diversity search with procedural MuJoCo creature morphology compiler (`MorphologyGenome`). | Body-brain co-evolution, structural topology optimization, diverse behavioral niche exploration. |
| **Agent-Based & Cognitive Simulation (Native)** | `kernel.sim` / `agents` | **Native**. Deliberative cognitive agents with working and episodic memory (with recency decay and reflection), multi-agent communication bus (whispers, spatial broadcasts, bulletin boards), and Gemini/heuristic policies. | Traffic flow, market dynamics, emergent societies, evacuation, resource distribution. |
| **Urban & Geospatial Network Simulator (Native)** | `kernel.sim` / `urban` | **Native**. High-speed static user equilibrium (Frank-Wolfe with BPR curves), IDM microscopic vehicle simulation, OpenStreetMap ingestion, what-if layout comparisons, and automated 3D MuJoCo MJCF export (`to_mujoco_xml`). | City layout comparisons (design.md Ex. 8), emergency evacuation clearance (Ex. 4), bottleneck relief, real-world geospatial network interventions. |
| **Heightmap Shallow-Water (Proxy)** | `proxy_solver` | **Proxy**. 2D grid shallow-water flow over terrain heightfields. Valid for surface inundation, flow routing, barrier overtopping; *cannot* model 3D turbulence, spray, or non-hydrostatic pressures. | Flood protection, levee placement, drainage design, terrain runoff. |
| **Compartmental SIR/SEIR (Proxy)** | `proxy_solver` | **Proxy**. Differential equation solver for transmission curves and population compartments. | Infection outbreak modeling, contagion curve parameter fitting. |

---

## 2. Procedural Physical Parts Library (`shape.parts`)

The Worker can import and use pre-calibrated physical Lego blocks using MuJoCo's procedural `MjSpec` API without manual XML string writing:

- **`payload_container(pos, suspension_stiffness, suspension_damping, stroke, ...)`**:
  - Protective package with an egg-shaped ellipsoid suspended inside on springs and dampers.
  - Built-in accelerometer sensor (`accel_sensor`). Measures impact deceleration with `Peak` tracker.
- **`shear_building(pos, floors, floor_mass, story_stiffness, fundamental_period_s, ...)`**:
  - Multi-story building model with inter-story drift joints in X and Y.
  - Returns floor body handles and story drift metrics to detect collapse prevention limits.
- **`ground_shaker(pos, size, axis, ...)` & `shake(model, data, name, t, ...)`**:
  - Ground platform driven by a high-gain velocity servo for seismic testing (sine waves or near-fault pulses).
  - Built-in displacement and acceleration sensors.
- **`domino_chain(spec, points, headings, height, density, friction, ...)`**:
  - Mathematical domino layout along 3D paths (spacing $\approx 0.9 \times \text{height}$ for reliable propagation).
- **`hinged_bell(pos, radius, height, range_deg, ...)`**:
  - Brass bell swinging on a hinge with angle threshold measurement to detect when rung.
- **`hanging_log(...)`, `ramp(...)`, `box(...)`, `ball(...)`**:
  - Striker pendulums, ramps, and rigid geometric primitives.
- **Measurement Helpers (`shape.parts.measure`)**:
  - `fallen(model, data, name)`, `tilt_deg()`, `joint_value()`, `sensor_value()`, `Peak`, `max_contact_force()`, `speed()`.

---

## 3. Worker Optimization & Search Tools

The Worker has access to powerful mathematical and ML search engines:

- **Surrogate Intelligence Tools (`surrogate_tools` in `tools.surrogates`)**:
  - `fit_surrogate`: Fits neural surrogates (`kumo_tabular` with 999 quantiles or residual MLP `adaptive_ensemble`) on simulation data.
  - `predict_surrogate`: High-speed inference with calibrated uncertainty confidence intervals (80% / 95% CI).
  - `generate_candidate_space`: Latin Hypercube Sampling (LHS) across continuous, integer, or categorical parameters.
  - `screen_candidates`: High-throughput filtering of thousands of candidate designs against hard constraints.
  - `acquire_next_experiments`: Bayesian active learning (UCB, Expected Improvement) to pick the most informative next simulation runs.
  - `find_pareto_front`: Non-dominated sorting across multi-objective trade-offs (e.g. cost vs safety).
  - `get_feature_sensitivity`: Global variance-based sensitivity analysis (identifies dominant physical parameters).
  - `solve_inverse_target`: Solves for the parameter combination that hits an exact target output.
- **CMA-ES, GA & MAP-Elites (`kernel.sim`)**:
  - Covariance Matrix Adaptation Evolution Strategy, Genetic Algorithms, and Quality-Diversity archives for continuous and structural design spaces.
- **Pure Python Code Execution**:
  - Vectorized rollouts, SciPy solvers, PyTorch training loops.

---

## 4. Deliverable Generators & Presentation Tools

The Worker can produce professional deliverables:

- **Cinematic Film Director & Visual Replays (`kernel.artifacts.video` & `kernel.sim.record_rollout_replay`)**:
  - Automatic action-tracking camera follow shot.
  - Headless 1080p 60fps MP4 video compilation with telemetry HUD overlay.
  - Standalone interactive HTML5 video replays with play/pause, scrub slider, 0.5x/1x/2x speed controls, and live telemetry.
- **Visuals & Architecture Diagrams (`visuals_tools` in `tools.artifacts`)**:
  - `make_diagram`: Automatic Sugiyama layout for system architecture, pipeline, flow, and hierarchy diagrams (SVG + PNG).
  - `make_sequence_diagram`: Sequence diagram of communication across services or agent tool loops.
  - `make_timeline`: Milestone roadmaps and phase schedules on rounded tracks.
  - `make_interactive_diagram`: Self-contained interactive diagram page with hover link tracing, click-to-inspect detail panels, and pan/zoom.
  - `make_interactive_chart`: Interactive line, bar, and scatter chart page with hover tooltips, legend toggles, and data tables.
- **On-Demand Capability Catalog (`catalog_tools` in `tools.artifacts`)**:
  - `get_toolkit_catalog`: Compact summary of all tool capabilities for planning without context bloat.
  - `describe_tool`: Detailed signature, parameter types, and docstrings for a chosen tool.
- **Publication Charts (`chart_tools` in `tools.artifacts`)**:
  - `make_line_chart`, `make_bar_chart`, `make_comparison_chart`, `make_scatter_chart`, `make_heatmap_chart`.
  - Required SI units on all axes, OKLCH color-blind safe palettes, measured label overlap prevention, card styling, and confidence intervals.
- **PowerPoint Slide Decks (`deck_tools` in `tools.artifacts`)**:
  - `create_deck`, `add_metrics_slide`, `add_image_slide`, `add_split_slide`, `add_bullets_slide`, `add_table_slide`, `add_compare_slide`, `add_steps_slide`, `add_statement_slide`, `add_section_slide`, `add_quote_slide`, `add_custom_slide`, `remove_slide`, `get_deck_outline`, `build_deck`.
  - Measured text wrapping, widow prevention, rounded cards, and lint checks.
- **Results Storyline Presentation (`story_tools` in `tools.artifacts`)**:
  - `build_results_deck`: Automated full results deck generation combining findings, metrics, comparison interval charts, search convergence, method, failure postmortems, and next steps with number verification.
- **Structured Tables (`table_tools` in `tools.artifacts`)**:
  - `make_markdown_table`, `make_table_image` with best values highlighted per column and pill row markers.
- **Self-Contained HTML Reports (`report_tools` in `tools.artifacts`)**:
  - `build_report_html`: Standalone single-file HTML report with embedded fonts, media, charts, dark mode, and executive summary.
- **Design System & Palettes (`design_tools` in `tools.artifacts`)**:
  - `list_design_options`, `get_design_tokens`, `make_theme`, `check_palette`.
- **Media & Frame Processing (`media_tools` in `tools.artifacts`)**:
  - `make_contact_sheet`, `make_before_after`, `make_video_from_images`, `sample_video_frames`.
- **Deterministic Claim Checker (`qa_tools` in `tools.artifacts`)**:
  - `check_numbers`, `check_file_numbers`, `check_contrast`, `inspect_image`: Traces all numbers in reports/decks back to raw simulation logs; rejects ungrounded or invented statistics.
- **Standalone Reproduction Script (`rerun.py`)**:
  - Executable standalone Python script accepting `--seed`, `--render`, `--record_video` to reproduce winning results.
