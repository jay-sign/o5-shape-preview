# o5 Shape Capability & Tool Catalog

This catalog defines what **o5 Shape Preview** can simulate, build, and deliver. For exact Python signatures and docstrings at runtime (in both dev and compiled release builds), call `inspect_api("<module_or_symbol>")` or read `docs/API_CHEATSHEET.md`.

---

## 1. Simulation Backends & Evaluators

| Backend | Kind | Status / Validity Range | Typical Use Cases |
| :--- | :--- | :--- | :--- |
| **MuJoCo (Native)** | `mujoco` | **Native**. High-fidelity rigid-body dynamics, contact friction cones, joint constraints, actuator limits, gyroscopes/accelerometers. | Drop tests, domino chains, robotics locomotion, structural shaking, projectile impact, mechanical linkages. |
| **Policy learning (in-repo)** | `kernel.lab.policy` | **Native, short-run.** Evolution-strategies RL with a small tanh MLP (no torch). `MLPPolicy`, `train_es(make_env, policy, iterations, pop, ...)`, `evaluate`. Works with any env exposing `reset()`, `step(a) -> (obs, r, done, info)`, `obs_dim`, `n_act`. Expect minutes of training, modest skill. | Legged locomotion, terrain traversal, simple continuous control. |
| **Creature bodies & locomotion** | `kernel.lab.creature` | **Native.** `Morphology` (12-gene legged body, 2-6 legs, gait parameters) compiled to MJCF by `build_xml(m, rough, gravity)`; `LocomotionEnv(m, rough, seed, horizon_s, gravity)` with `rollout_gait(record=True)` for video. Open-loop gaits and closed-loop policies, heightfield terrain, any gravity. | Body evolution, alien-world creatures, locomotion benchmarks. |
| **Optimisers** | `kernel.lab.evolution` | **Native.** `cma_es`, `genetic_algorithm` (both maximise, unit-cube genomes), `map_elites` (2-D quality-diversity archive). | Parameter search, body-plan search, diverse design galleries. |
| **Agent-based society** | `kernel.lab.society` | **Native, stylised.** `Rules` (tax, wealth tax, redistribution, punishment, inheritance, mobility, voting), `run(rules, n, steps, seed)`, `replicate(rules, seeds)`. Rule-based agents with a public-goods game and imitation dynamics; no LLM agents. | Comparing rule sets, inequality and cooperation mechanisms. |
| **Traffic network (static)** | `kernel.lab.traffic` | **Native, static.** `grid_city`, `Network` (`add_road`, `remove_road`, `set_lanes`, `fork`), `assign` (Frank-Wolfe user equilibrium, BPR), `compare`. No signals, queue spillback, time of day or OSM import. | Layout comparison, bottleneck relief. |
| **Heightmap shallow-water (Proxy)** | `kernel.lab.flood` | **Proxy.** `make_valley_terrain`, `simulate(z, dx, inflow_m3s, duration_s, source, barriers, drain_mask, ...)`, `damage_metrics`. Local-inertial 2D scheme: valid for inundation, routing, barrier overtopping; NOT waves, turbulence, sediment or structural failure. Walls can trap water and make flooding worse; check mass balance. | Flood protection, levee placement, drainage. |
| **Compartmental SEIR & network outbreak (Proxy)** | `kernel.lab.epidemic` | **Proxy.** `SEIRParams`, `seir`, `intervention_beta`, `fit_curve` (inverse problem with approximate CI), `NetworkOutbreak` (stochastic contact network with masks, contact reduction, vaccination, isolation). Well-mixed, no age or geography. | Outbreak response comparison, R0 fitting. |
| **Human-on-planet screening (Proxy)** | `kernel.lab.planets` | **Proxy.** `SOLAR_SYSTEM`, `World`, `assess(world, suit=False)`: threshold hazards for oxygen, pressure, CO2, temperature, toxicity, radiation and gravity. Screening only; not a physiological simulation or medical guidance. | Comparing worlds, explaining dominant hazards. |

**Libraries in `libs/` (importable, PyTorch installed):**

| Library | Import | What it gives |
| :--- | :--- | :--- |
| **agentforge** | `import agentforge` | PPO, SAC and Stable-Baselines3 training, vectorised and multi-agent environments, LLM and agentic policies, CMA-ES, genetic and MAP-Elites search, morphology evolution, biped terrain task, MuJoCo auto-setup, visualizer adapters. Also reachable as `kernel.sim`. |
| **cityflow** | `import cityflow` | Cities from OpenStreetMap, templates or blank, editing, user-equilibrium assignment, IDM microsimulation, SUMO bridge, comparison, reports, video and rendering. Also reachable as `kernel.urban`. |
| **evolab** | `import evolab` | Worlds of evolving neural-network agents: species, brains, statistics, dioramas, gait studies, reports and animations. |
| **o5_studio** | `import o5_studio` | Design-system charts, diagrams, decks, reports, media and quality checks. |

Anything the engines above do not cover is built in the experiment itself.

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
- **CMA-ES, GA & MAP-Elites (`kernel.lab.evolution`)**:
  - Covariance Matrix Adaptation Evolution Strategy, Genetic Algorithm and a 2-D Quality-Diversity archive for continuous and structural design spaces (all maximise).
- **Pure Python Code Execution**:
  - Vectorized rollouts, NumPy/SciPy solvers. PyTorch is not guaranteed to be installed.

---

## 4. Deliverable Generators & Presentation Tools

The Worker can produce professional deliverables:

- **Video:**
  - MuJoCo frames via `mujoco.Renderer` (`MUJOCO_GL=egl`) written to MP4 with `imageio`; follow-camera and side-by-side comparisons are done by the Worker. Cinematic Blender video comes only from the `run_visual_physics` workflow.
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
  - `make_contact_sheet`, `make_before_after`, `make_video_from_images`, `make_video_from_frames`, `sample_video_frames`.
- **Deterministic Claim Checker (`qa_tools` in `tools.artifacts`)**:
  - `check_numbers`, `check_file_numbers`, `check_contrast`, `inspect_image`: Traces all numbers in reports/decks back to raw simulation logs; rejects ungrounded or invented statistics.
- **Standalone Reproduction Script (`rerun.py`)**:
  - Executable standalone Python script accepting `--seed`, `--render`, `--record_video` to reproduce winning results.
