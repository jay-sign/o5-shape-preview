# o5 Shape (Preview)

`o5 Shape` is an experimental world-generation and simulation desktop platform aimed at turning prompts, ideas, and references into interactive worlds where people can explore, run experiments, test designs, and see how different choices change outcomes.

The long-term goal is a world model capable of building rich, living environments that you can step inside and use to simulate real-world scenarios, predict the consequences of actions, and study complex behavior. This repository (`v0.9.0-preview`) is an active prototype exploring that vision through agentic AI workflows, procedural Blender generation, physics and multi-agent simulation engines, PyTorch surrogate modeling, and visual inspection loops.

---

## Vision and Core Idea

Most good engineering and design questions start with *"what would happen if...?"*, and the honest way to answer them is to simulate. Normally that requires choosing an engine, modeling an environment, setting up boundary conditions or controllers, running trials, plotting telemetry, and assembling something legible to inspect. That cycle takes days, so many questions go untested.

`o5 Shape` connects world creation directly to experiment execution in one workspace built with Python, Electron, and React:

- **One project, one persistent world.** A project owns a reusable stage (`scene.blend`, `world.glb`, `world.xml`, `world.json`, or a 2D layout) so different experiments can reuse the exact same geometry, physics, and rules without rebuilding from scratch.
- **Experiments ask concrete questions.** Inside a project, each experiment tests a hypothesis, compares design candidates, trains a controller, or explores an emergence rule while writing its artifacts (`MP4` simulations, stills, charts, telemetry `CSV`s, interactive WebGL labs, reports, and presentation decks) inside its own isolated directory.
- **Environment-driven capability.** Rather than forcing language models to write brittle raw scripting from nothing every run, `o5 Shape` focuses on giving agents a well-structured environment: higher-level Python abstractions over Blender's `bpy` API (`shape` and `shape_tools`), automatic Blender-to-MuJoCo conversion, visual self-inspection, and domain-specific kits.

---

## What Experiments Look Like

The five examples below come from multi-stage runs built inside `o5 Shape`, pairing rendered outputs directly with the solvers, internal field X-rays, raw physics skeletons, and interactive WebGL views underneath. Click any preview to open its full HD video.

### 1. Rotating an Entire Classroom Under Gravity

<p align="center">
  <a href="showcase/videos/01_classroom_spin.mp4">
    <img src="showcase/previews/01_classroom_spin.webp" width="100%" alt="Classroom filled with 773 rigid-body desks, chairs, and books rotating slowly under gravity" />
  </a>
</p>

Everything in this sunlit afternoon classroom, down to individual books, pencil cups, desks, and wooden chairs across 773 rigid bodies, begins completely still in warm window light before the entire room revolves under gravity. Furniture slides across the ceiling, piles against the tall windows, and crashes into a tangled heap as the room turns back upright. Watch full HD render: [`01_classroom_spin.mp4`](showcase/videos/01_classroom_spin.mp4).

### 2. A Soft Creature Climbing a Tall Glass Jug for Food

<p align="center">
  <a href="showcase/videos/02_proteus_jug_cycles.mp4">
    <img src="showcase/previews/02_proteus_pair.gif" width="100%" alt="Soft-bodied organism climbing a glass jug via chemotaxis beside a 4x internal motility X-ray" />
  </a>
</p>

Guided purely by chemical trails drifting down the glass walls, a soft-bodied organism wraps around a tall jug and hauls itself over the rim to reach bait trapped inside, consuming 98.01% of its target. Left renders path-traced Cycles glass refraction; right peers inside at 4x speed to expose the contractile motility wave driving every grip and pull. Full videos: [`02_proteus_jug_cycles.mp4`](showcase/videos/02_proteus_jug_cycles.mp4) | [`02_proteus_motility_xray.mp4`](showcase/videos/02_proteus_motility_xray.mp4).

### 3. Five Hundred Tendrils Hunting Down a Hotel Hallway

<p align="center">
  <a href="showcase/videos/03_hotel_corridor_hero.mp4">
    <img src="showcase/previews/03_hotel_swarm_pair.gif" width="100%" alt="Five hundred tendrils spilling down a hotel hallway beside a live spatial-hash density field" />
  </a>
</p>

Five hundred articulated tendril chains spill out of side doors into a dim hotel corridor, split smoothly around a central marble pillar, and surge back together wherever food appears. An early rigid-capsule prototype stalled at 0.21 fps, so rewriting the physics around a custom C++ Verlet solver, a 0.05 m baked 3D distance field, and a 0.062 m spatial hash cut contact checks from 24.5 million to 56.1 thousand per substep and unlocked 79.9 fps beside the live spatial-density heatmap. Full videos: [`03_hotel_corridor_hero.mp4`](showcase/videos/03_hotel_corridor_hero.mp4) | [`03_hotel_spatial_hash.mp4`](showcase/videos/03_hotel_spatial_hash.mp4).

### 4. Autonomous Parkour Through Overgrown Ruins

<p align="center">
  <a href="showcase/videos/04_ruins_clip_5.mp4">
    <img src="showcase/previews/04_ruins_runner_pair.gif" width="100%" alt="Autonomous bipedal runner clearing forest ruins beside its unskinned MuJoCo physics skeleton" />
  </a>
</p>

Trained across 124 million reinforcement learning steps, a simulated runner sprints, balances, and threads through weathered stone archways in a sunlit forest. Showing the unskinned physics capsule skeleton right next to the final shaded render proves none of the footwork is canned or hand-keyframed, including the exact failure point where current policies still catch on a fallen 13 m log. Full videos: [`04_ruins_clip_5.mp4`](showcase/videos/04_ruins_clip_5.mp4) | [`04_ruins_stick_mujoco.mp4`](showcase/videos/04_ruins_stick_mujoco.mp4).

### 5. Dropping a 2.6-Ton Block Onto a Sports Car Roof

<p align="center">
  <a href="showcase/videos/05_car_crush_demo.mp4">
    <img src="showcase/previews/05_car_crush_pair.gif" width="100%" alt="Sunset 2.6-ton roof drop impact beside interactive 3D chassis deformation inspector" />
  </a>
</p>

A 3,388-node sports car chassis lattice is calibrated to withstand 3.382x curb weight on its roof before a 2,600 kg block drops 14 meters onto the cabin at sunset, delivering 1,277.3 kN at peak impact and crushing the roofline by 1.273 m while absorbing 274.8 kJ of plastic energy. Beside the Blender render, the desktop app's interactive WebGL inspector lets you orbit and scrub through the 3D structural lattice directly. Full videos: [`05_car_crush_demo.mp4`](showcase/videos/05_car_crush_demo.mp4) | [`05_car_crush_live_lab.mp4`](showcase/videos/05_car_crush_live_lab.mp4).

---

## Key Capabilities in This Preview

### World Creation, Conversion, and Exploration
- **Procedural 3D Worlds:** Build environments using Blender (`bpy 5.0`) backed by seven geometry-node and procedural asset generators (`shape_tools/generators/` for terrain, rocks, stylized and realistic trees, buildings, clouds, and city layouts), visual look-checks, and calibrated lighting.
- **2D and Real-World Maps:** Generate 2D mazes, rooms, terrains, and thermal/fluid cutaways (`kernel/world_2d.py`), or pull real road networks and buildings from OpenStreetMap via `cityflow`.
- **Import and Cross-Form Compilation:** Bring existing `.blend`, `.glb`, MuJoCo `.xml`, or 2D `.png`/`.svg` layouts (`kernel/world_forms.py`). Blender-based worlds compile automatically to MuJoCo MJCF with convex collision decomposition (`coacd`) and terrain heightfields when physics simulation is needed.
- **Interactive 3D Viewing:** Inspect scenes natively in the Electron UI with the Three.js `SceneViewer` or launch the persistent Blender Explorer (`explorer/`) that preserves lighting and materials during exploration.

### Two Execution Paths: Domain Kits and Open Experiments
- **Fast Path (Domain Kits and Workflows):** `workflows/registry.py` exposes 37 workflows backed by 17 domain kits (`kits/`), each pairing curated reference assets, constants, typed tools, playbooks, and visual frame audits. Domains include:
  - Rigid-body & destruction studies (`blender_physics`, `impact`, `chain_reaction`)
  - Robotics & locomotion (`robot`, `creature_morphology`, `slime`, `soft_creatures`)
  - Autonomous driving (`driving`, evaluated across 3,500 unseen simulated worlds, reaching 90.6% success on a 500-world matched-difficulty test set)
  - Urban systems, crowds & epidemics (`city`, `crowd`, `outbreak`, `voting`)
  - Evolution & emergence (`ecosystem`, `alien`, `origin`, `society`, `village`)
- **Heavy Path (Open Experiment Pipeline):** For open-ended questions not covered by a preset kit, `run_experiment` coordinates a **Designer** (writes an explicit `experiment.md` contract), a **Worker** (executes guarded Python scripts or compiled solvers and renders artifacts), and a **Reviewer** (audits results against the contract before delivery).

### Simulation, Learning, and Surrogate Libraries
Real numerical work is performed by four internal libraries in `libs/` alongside fast kernels in `kernel/`:

| Component | Role | Capabilities |
|---|---|---|
| `agentforge` | Reinforcement learning & search | PPO, SAC, CMA-ES, genetic algorithms, MAP-Elites, morphology co-evolution, vectorized environments |
| `cityflow` | Urban & network dynamics | OpenStreetMap ingestion, IDM traffic microsimulation, SUMO bridge, crowd evacuation, epidemic modeling |
| `evolab` | Artificial life & emergence | Neural-network agent grids, ecological competition, planetary evolution, societal rule tests |
| `o5_studio` | Reporting & presentation | Publication-styled Matplotlib charts, interactive WebGL/HTML explorers, multi-section reports, `.pptx` decks |
| `kernel/models/surrogate.py` | PyTorch surrogate modeling | Residual MLP ensembles with uncertainty estimation, active sampling, inverse design, and multi-objective search |
| `cloud_worker/` | Remote GPU offloading | Packages and dispatches heavier simulation, RL training, and Blender rendering to self-hosted HTTP workers or Kaggle GPUs |

### Safe Experiment Isolation & Provenance
- **Pinned World Copies:** When an experiment runs physics or scripts against the project world, it pins a hash-verified copy inside its own `world/` subdirectory (`kernel/world_bundle.py`). Modifications happen via non-destructive JSON overlays (`kernel/world_overlay.py`), and `promote_world` asks explicitly before changing the shared project stage.
- **Guarded Script Execution:** Experiment code runs through `tools/script_guard.py` and `tools/fs_policy.py`, confining file writes cleanly to the active experiment and protecting the pinned world.

### Multi-Provider AI and Desktop Experience
- Supports configurable AI clients (`ANTIGRAVITY`, `CODEX`, and `GEMINI-WEB`) with OAuth/browser authentication, isolated credential storage in AppData (`ai/config_store.py`, `ai/auth/`), and automatic provider failover.
- Includes 15 bundled showcase projects under `demos/` spanning fluid and thermal dynamics, soft-tissue chemotaxis, reinforcement learning parkour, multi-agent traffic, social choice studies, custom C++ swarm solvers, and Blender physics scenes.

---

## Repository Layout

```text
o5-shape-preview/
├── ai/                 # AI config store, multi-provider auth (Antigravity, Codex, Gemini Web), context & client adapters
├── cloud_worker/       # Remote worker server & Dockerfile for Kaggle / GPU simulation & rendering offload
├── demos/              # 15 pre-built showcase worlds and multi-stage experiments
├── docs/               # Setup guides (BPY_SETUP_GUIDE.md, API_CHEATSHEET.md) and UI references
├── explorer/           # Persistent headless Blender renderer and Three.js explorer bridge
├── kernel/             # World form manifests/conversion, MuJoCo runner, 2D kernels, and PyTorch surrogate models
├── kits/               # 17 domain kits (playbooks, curated assets, tools, and visual quality checks)
├── libs/               # Simulation & design libraries (agentforge, cityflow, evolab, o5_studio)
├── prompts/            # System prompts for the main agent, experiment designers, workers, and reviewers
├── scripts/            # Packaging hooks (afterPack.cjs) and backend bundling helpers
├── shape/              # High-level Scene/Shape modeling API sitting above bpy
├── shape_tools/        # 7 procedural geometry-node generators, materials, lighting, film staging, and replay tools
├── showcase/           # Git-tracked README animated WebP/GIF loops and web-optimized HD simulation MP4s
├── src/
│   ├── main/           # Electron main process & Python JSON-lines RPC bridge
│   ├── preload/        # IPC preload script
│   └── renderer/       # React 19 UI, live event stream, Artifact drawer, Settings window, and SceneViewer
├── tests/              # Pytest suite covering contracts, bundling, discovery, auth failover, and workflows
├── tools/              # File/search/compute/execution tools and sandbox guards for agents
├── workflows/          # 37 registered domain and core workflows plus Designer/Worker/Reviewer orchestration
├── build_backend.py    # Assembles standalone compiled Python + bpy runtime bundle for distribution
├── design.md           # Architectural product & interaction specification
├── electron-builder.yml# Cross-platform packaging config (Windows .exe, macOS .dmg, Linux .AppImage)
├── package.json        # Node dependencies, Electron scripts, and version metadata
└── requirements.txt    # Python runtime dependencies
```

---

## Getting Started

### Prerequisites
- **Node.js:** `20.x` or `22.x` (`22` recommended)
- **Python:** `3.11.x`
- **Blender (`bpy`) Python wheel:** Required for 3D scene building and rendering (see [`docs/BPY_SETUP_GUIDE.md`](docs/BPY_SETUP_GUIDE.md))

### Local Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/jay-sign/o5-shape-preview.git
   cd o5-shape-preview
   ```

2. Install Node dependencies:
   ```bash
   npm install
   ```

3. Create a Python `3.11` virtual environment and install dependencies:
   ```bash
   python -m venv .venv

   # Windows (PowerShell):
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

4. Install `bpy` (`5.0.x`) inside the same virtual environment:
   ```bash
   pip install "bpy>=5.0,<5.1" --extra-index-url https://download.blender.org/pypi/
   ```
   On machines without a hardware GPU, set `O5_SHAPE_BLENDER_ENGINE=BLENDER_WORKBENCH` for fast software previews.

---

## Development, Testing, and Packaging

Run the desktop app in development mode:
```bash
npm run dev
```

Build the Electron and React production bundle:
```bash
npm run build
```

Assemble the standalone compiled Python backend bundle (`backend-bundle/`):
```bash
npm run bundle
```

Build standalone platform installers:
```bash
# Windows NSIS installer (.exe)
npm run dist:win

# macOS Apple Silicon disk image (.dmg)
npm run dist:mac

# Linux AppImage (.AppImage)
npm run dist:linux
```

Run the test suite:
```bash
pytest
```

---

## License

This preview codebase (`o5 Shape Preview`, version `0.9.0-preview`) is licensed under the [MIT License](LICENSE).

The MIT License in [LICENSE](LICENSE) applies strictly to this `v0.9.0-preview` preview release and the files contained in this repository. Subsequent versions, hosted services, or commercial distributions of `o5 Shape` are separate and are not covered by this preview license.
