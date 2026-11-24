# o5 Shape 🪐

> **A world-based simulation and experiment studio**
> *Create or import a reusable world, design experiments for it, run the work, and deliver the results as models, videos, data, visualizations, and reports.*

---

## 🌟 Overview

**o5 Shape** is built around experiments conducted inside reusable worlds. A project owns one world; an experiment describes a goal, its conditions, candidate solutions, and the outputs needed to answer the question. The system designs the experiment in `experiment.md`, carries out the work while producing its artifacts, and asks a reviewer to check those results against the experiment contract. Findings can drive another iteration before delivery.

The desktop app provides a conversational interface inside each experiment. It can discuss the project, inspect experiment context, ask for missing details, and start an existing workflow when the request needs actual work. World creation is one part of the system; experiments and their results are the broader purpose.

```
                  ┌─────────────────────────────────────────────────┐
                  │       User's experiment request                 │
                  │   "Which design survives this flood best?"      │
                  └───────────────────────┬─────────────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │   Project / reusable world            │
                      │   created, imported, or reused         │
                      └───────────────────┬───────────────────┘
                                       │
                                       ▼
                      ┌───────────────────────────────────────┐
                      │ Experiment Designer                   │
                      │ writes experiment.md as the contract   │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │ Worker runs the experiment            │
                      │ artifacts are created along the way    │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │ Reviewer checks work against contract  │
                      └───────────────────┬───────────────────┘
                                          │
                           revise ────────┴──────── deliver
```

---

## ✨ Key Features

### 1. 🌍 Reusable Worlds and Experiments
- **One project, one world**: A project provides the persistent environment that experiments can reuse.
- **Separate world and experiment intent**: The world describes the setting; the experiment describes its goal, conditions, candidates, and requested outputs.
- **World creation and import**: Worlds can be generated or imported from Blender scenes and represented as MuJoCo MJCF.

### 2. 🧪 Design, Run, Review, Iterate
- **Experiment contract**: `experiment.md` records what the experiment must do and how its results will be judged.
- **Work and artifacts together**: Simulation work and user-facing artifacts are produced as part of the same experiment.
- **Review against the contract**: The reviewer reports gaps for another iteration; accepted results can be delivered with their supporting artifacts.

### 3. 💬 Conversational Experiments
- **Talk in context**: Each experiment retains its own messages and attachments alongside its world, activity, artifacts, and review.
- **Conversation first**: Questions, explanations, planning, and project inspection are answered without launching a generation workflow.
- **Work when asked**: World generation, simulation, and experiment continuation remain available as independent workflows selected from the user's intent.
- **Honest outcomes**: Unresolved reviews are marked **Needs attention** with a resumable path instead of being reported as successful.

### 4. 📦 Multi-Modal Results
- **Simulation media**: Videos and visualizations that help explain an outcome.
- **Inspectable data**: Raw telemetry and tables for further analysis.
- **Designed outputs**: Candidate 3D models, analytical charts, natural-language summaries, and structured reports.

### 5. 🖥️ Interactive Explorer & Desktop Experience
- **Three.js WebGL Viewport**: Orbit, pan, measure, and inspect live 3D models directly within the Electron desktop interface.
- **Cross-Platform Installers**: Native standalone installers for Windows (`.exe`), macOS (`.dmg`), and Linux (`.AppImage`).
- **Bundled Backend Runtime**: The standalone backend bundle can include Python, `bpy`, and their runtime dependencies.

### Design Direction
The current design assumes one world at a time and centers on reusable 3D worlds, Blender-based world work, and MuJoCo experiments. The design document calls out expansion into additional experiment methods such as reinforcement learning, agentic simulations, and traffic, along with remote compute and optional Blender rendering. Those are expansion areas; this README does not imply every one is already available as a finished workflow. Multi-world parameter optimization is deferred.

---

## 🧰 Workflows

The chat agent (`workflows/main_agent.py`, prompt in `prompts/main_agent.md`) picks from independent, pluggable workflows registered in `workflows/registry.py`. Adding one is a `BaseWorkflow` subclass plus one registry line; the agent's prompt is built from the registry automatically.

| Tool | What it does | Engine |
|---|---|---|
| `generate_world` | Build or import a 3D world | Blender + MuJoCo compile |
| `generate_world_2d` | Make a 2D world (maze, rooms, terrain, streets) with a start and goal; PNG + SVG + manifest | Pillow/numpy |
| `export_world` | A shareable `.glb` of the world, from its Blender scene or straight from the physics model | Blender or trimesh |
| `generate_world_from_place` | A real place (OpenStreetMap), a template or the demo city as the world: roads and buildings as a physics model plus a 2D map | cityflow |
| `import_world` | Use a world you already have: MuJoCo `.xml`, `.blend`, `.glb`, or a 2D map as `.png`/`.svg` | Copy, validate, keep history |
| `run_experiment` / `resume_experiment` | Reviewed Designer → Worker → Reviewer study | agents + any engine |
| `run_seismic_analysis`, `run_ballistics_trajectory` | Fast rigid-body studies (seconds) | MuJoCo |
| `run_visual_physics` | Cinematic Blender physics (room spin/shake, vehicle, brick-wall collapse, drops). Lights and colours bare scenes, keeps the action framed with a directed camera, checks exposure and framing before rendering, and writes motion telemetry | Blender (`shape_tools/stage.py`) |
| `render_cinematic_replay` | Re-render any recorded MuJoCo rollout as a Blender video + stills + `.glb` | MuJoCo → Blender |
| `run_city_whatif` | Traffic on a real, template or demo layout: bottlenecks, a change (close/widen/roundabout/signals/incident), IDM microsimulation, comparison report | cityflow |
| `run_agent_evolution` | Evolve neural-network agents under a selection rule (predator/prey, key and door, lava, side) | evolab |
| `run_rl_training` | Train Q-learning (maze) or PPO (point navigation) and compare with a random baseline | agentforge |
| `run_ecosystem_pond` | Open-ended pond of evolving cells, food and hunters; evolving bodies (traits or morphology); no-mutation control | evolab |
| `run_crowd_evacuation` | People leaving a room: greedy vs shortest-path strategies on pillar, partition or corridor layouts | agentforge |
| `design_layout` | Build a district, campus, car park, interchange or radial town from scratch and test traffic (plain vs arterial streets) | cityflow |
| `build_results_report` | Designed self-contained HTML report from an experiment's charts, tables and videos | o5_studio  (`deck=True` adds a .pptx) |
| Domain workflows below (`run_robot_course` to `run_city_outbreak`, plus crowd and ecosystem) | Each runs **its own agent**: the main agent passes a `brief`; the agent reads the kit's playbook and references, drafts, looks at the result and runs the final with the workflow's simulation tool | kit + agent |
| `run_robot_course` | A 21-joint humanoid crosses straight, turning, slalom, ruins (broken walls, rubble) or falling-debris arenas (CMA-ES-trained walk skill); `story=True` films first attempts, learning and the trained walker | MuJoCo + agentforge → Blender |
| `run_chain_reaction` | Domino chain on a straight, curved, ramp or stair path to a bell; spacing search; Blender film | MuJoCo → Blender |
| `run_impact_damage` | Vehicle into a wall with no absorber, foam or crumple zone; peak g, stopping distance; slow-motion film | MuJoCo → Blender |
| `run_creature_morphology` | Evolve a legged body and gait over rough terrain (CMA-ES or random search), filmed | MuJoCo + agentforge → Blender |
| `run_society_rules` | Agents under two rule sets (sharing, raiding, ...) compared across seeds, with replay | agentforge |
| `run_alien_life` | Evolve life on a planet with chosen gravity, light, temperature, ocean and hazards | evolab |
| `run_origin_complexity` | Open-ended chemistry-like world: how complexity starts, with a no-mutation control | evolab |
| `run_city_outbreak` | Agent-based epidemic on a city (households, places) with response policies compared | cityflow |
| `run_flood_mitigation` | Compare levees / drainage | 2D shallow water (proxy) |
| `run_traffic_comparison` | Compare road layouts | Static user equilibrium (proxy) |
| `run_policy_training` | Train a locomotion controller | Evolution-strategies RL |
| `run_route_navigation` | Train a rover to follow a route, race a track, run laps or steer around obstacles | Evolution-strategies RL |
| `run_planet_survival` | Screen human survivability across worlds | Threshold model (proxy) |
| `run_surrogate_optimization`, `generate_executive_deck` | Surrogate search (needs PyTorch) and slide deck | — |

Quick draft engines live in `kernel/lab/` (numpy/scipy/MuJoCo). The full libraries live in `libs/` (`agentforge`, `cityflow`, `evolab`, `o5_studio`), are put on the Python path by `libs_path.py`, and need the packages in `requirements.txt` (including PyTorch).

> On machines without a GPU, set `O5_SHAPE_BLENDER_ENGINE=BLENDER_WORKBENCH` to make `run_visual_physics` render quickly (EEVEE falls back to very slow software rendering there: roughly 20 s per 480x270 frame on a 2-core CPU). `O5_SHAPE_PREVIEW_WIDTH` / `O5_SHAPE_PREVIEW_HEIGHT` override the preview resolution.

> `design.md` is the design of the app: the ideas behind it and where it is heading.

## 🏗️ Architecture & Tech Stack

| Layer | Technologies | Description |
| :--- | :--- | :--- |
| **Desktop Shell** | Electron 43, Node.js 22 | Native window management, lifecycle control, and IPC bridge |
| **Frontend UI** | React 19, Vite 6, CSS | Desktop interface, event streaming, and asset management |
| **3D Viewport** | Three.js, GLTFLoader | Interactive client-side 3D model rendering and measurement tools |
| **Backend Core** | Python 3.11, JSON-lines RPC, Werkzeug | Project and experiment storage, workflow orchestration, live IPC, and Explorer server |
| **World & Simulation** | Blender `bpy`, MuJoCo MJCF, Python kernels | World creation/import, physics-based experiments, and computation |
| **AI Layer** | LLM-backed agents and tools | Experiment design, execution support, project inspection, and review |

---

## 📁 Repository Structure

```
o5-shape/
├── ai/                     # LLM Agent orchestration, tools, and context management
├── explorer/               # In-app WebGL explorer and local HTTP server
├── prompts/                # System prompts for coder, designers, and scene reviewer
│   └── generators/         # Domain-specific prompts (tree_albero, building, rock, etc.)
├── shape_tools/            # Procedural generator adapters, scene measurement, and preview tools
│   └── generators/         # Geometry node systems (Albero, Stylized Trees, Buildings, Rocks, etc.)
├── src/
│   ├── main/               # Electron main process & Python bridge
│   ├── preload/            # Electron secure IPC preload scripts
│   └── renderer/           # React 19 frontend UI & Three.js SceneViewer
├── workflows/              # Experiment conversation service, per-experiment storage, and workflow adapters
├── docs/                   # Setup guides and architecture documentation
├── build_backend.py        # Automated standalone Python + bpy packager
├── electron-builder.yml    # Multi-platform distribution configuration
└── requirements.txt        # Python dependencies
```

---

## 🚀 Getting Started

### Prerequisites
- **Node.js** `>= 20.x` (Node 22 recommended)
- **Python** `3.11.x`
- **Blender `bpy` Wheel** (refer to [`docs/BPY_SETUP_GUIDE.md`](docs/BPY_SETUP_GUIDE.md))

### Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/jay-sign/o5-shape-preview.git
   cd o5-shape-preview
   ```

2. **Install Node dependencies**:
   ```bash
   npm install
   ```

3. **Set up Python Virtual Environment**:
   ```bash
   python -m venv .venv
   
   # Windows:
   .\.venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

4. **Install `bpy`**:
   Download the matching `bpy` wheel from [Blender Builder](https://builder.blender.org/download/bpy/) and install:
   ```bash
   pip install path/to/bpy-*.whl
   ```

---

## 💻 Development & Packaging

### Run in Development Mode
```bash
npm run dev
```

### Build Frontend
```bash
npm run build
```

### Assemble Backend Standalone Bundle
```bash
npm run bundle
```

### Create Release Installers
```bash
# Windows (.exe)
npm run dist:win

# macOS (.dmg)
npm run dist:mac

# Linux (.AppImage)
npm run dist:linux
```

---

## 📄 License & Credits

- **Author**: Jay
- **Project**: o5 Shape
- **License**: MIT License


## Kits

A kit (`kits/<name>/`) is a domain in a box: a one-page `PLAYBOOK.md`, bundled references, typed tools, a cheap quality check and a fast loop. Users add their own assets to the project's `references/` folder and kits offer them alongside the bundled ones. Current kits: `robot`, `blender_physics`, `ecosystem`, `crowd`, `chain_reaction`, `impact`, `creature_morphology`, `society`, `alien`, `origin`, `outbreak`. A project's `world.json` (`{"form": "mujoco|blender|gltf|2d|mixed", "primary": "<file>"}`) says what form its world takes; projects without one are MuJoCo worlds.


## Core behaviour

- **World forms.** A world can exist as `world.xml` (physics), `scene.blend`, `scene.glb` or a 2D file. A workflow asks for the form it needs (`experiment.world_file("mjcf")`); a Blender-only world is compiled to physics the first time a simulation needs it, and a form that cannot be made says what exists and what to do (`kernel/world_forms.py`).
- **Waiting well.** `Session.plan({...})` declares the phases, `Session.progress(text, fraction)` / `Session.tracker()` report real progress, and the live line shows the current step with time left. Cinematic films render a fast draft first (`Session.draft_ready`) that shows at once; the final replaces it. Stopping a run keeps everything already made.
- **Look before delivering.** Every Blender film is checked on its rendered stills (too dark, blown out, empty); problems are written into the workflow result and the agent is told to fix them before presenting.
- **Hand-over.** A workflow that cannot cover a request returns `hand_over` pointing at `run_experiment` and the kit to start from.
