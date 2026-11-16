# o5 Shape Preview Headless

**o5 Shape Preview Headless** (`o5-shape-preview-headless`) is the non-UI / core library of o5 Shape Preview. It powers world generation, physics and agentic simulations, analysis, and multi-modal result delivery without any UI or Electron bloat.

## What We Do

We create explorable 3D worlds and environments. On top of that, we let users run any kind of simulation inside those worlds and retrieve the results in whatever format they need:
- Simulation videos
- Raw telemetry and data tables for analysis
- Analytical graphs and charts
- Generated 3D models (candidate solutions, evolved creatures, structures)
- Natural language summaries and structured reports

The user provides a **prompt**, optional **references** (images, 3D assets, specs), and points to a **world / project**.

---

## 10 Examples of What Users Can Ask

1. **"What’s the cheapest way to drop an egg from two stories without breaking it?"**  
   Expects a 3D model of the protective structure, a video of the drop test, raw impact telemetry, cost calculations, and alternative candidate designs ranked by score.

2. **"Evolve a creature that can survive in this world."**  
   The user provides an extreme environment (e.g. atmospheric pressure is 1000x normal). We simulate evolutionary pressure and deliver a 3D creature model along with its biological traits and survival behaviors.

3. **“Which tower or building design survives this earthquake best?”**  
   The user provides candidate buildings (or asks us to design one from scratch). We run seismic simulations, recommend the best design as a 3D model, and explain the key structural traits that allowed the winner to survive.

4. **“Protect this village from the flood.”**  
   The user provides a village environment. If critical flood details are unspecified (e.g. water volume, source direction), the system clarifies them, tests various defense layouts (levees, drainage channels, barriers), and delivers the most effective mitigation plan.

5. **“Build a domino chain that rings the bell.”**  
   Given a terrain with a bell on a peak and a budget of domino blocks, we simulate chain reactions, determine whether ringing the bell is physically feasible, and return the optimal domino layout and trigger path.

6. **“Which infection rate explains this outbreak curve?”**  
   An inverse problem: rather than testing solutions inside a fixed world, we fit the world parameters themselves, searching through transmission configurations until the simulation matches the empirical outbreak curve.

7. **"How would a society evolve under these rules versus those rules?"**  
   An agentic simulation rather than pure physics. We model social dynamics, economic policies (e.g. zero tax rate), or voting systems using autonomous agents to observe emergent cooperation, wealth distribution, and societal outcomes.

8. **"Which of these two city layouts handles traffic better?"**  
   Side-by-side comparative simulation of two traffic networks to identify bottlenecks and recommend the layout with higher throughput.

9. **"How would the human body react if teleported to each planet in the solar system?"**  
   Multi-environment comparative simulation analyzing the physiological impact of different gravitational forces, temperatures, and atmospheric compositions.

10. **"Train an agent to navigate this rugged terrain with these selection criteria."**  
    A reinforcement learning / policy search task where an agent learns locomotion, obstacle traversal, or flight maneuvering in accordance with environmental constraints.

> **v1 Scope Note:** For simplicity and rapid initial prototyping, we assume **one world at a time**. We are currently deferring multi-world parameter optimization (e.g. Examples 6 and 9) so that the base world is treated as a constant stage.

---

# The World API

The World API is the core engine behind o5 Shape. External apps, CLI tools, and user interfaces are thin wrappers around this library.

## World & Project (1:1 Relationship)

- Every project directory has exactly one world.
- Every world has its own project directory.
- "Project" and "World" are interchangeable concepts.
- The physical world definition is saved on disk as `world.xml` (MuJoCo MJCF format), but users interact through high-level Python methods rather than manually touching XML files.

### Initializing a World

Users only specify the project directory, and optionally a `.blend` file if importing from Blender:

```python
# 1. Open an existing project (or target a new directory)
world = World("my_project")

# 2. Or import an existing Blender scene
world = World("my_project", blend="path/to/scene.blend")
```

The `world.xml` file gets established in one of three ways:
1. **Existing project:** `world.xml` already exists in `project_dir` from earlier runs, so it is loaded immediately.
2. **From Blender (.blend):** The converter translates `.blend` geometry and materials into `world.xml`, saving both inside `project_dir`.
3. **Automatic / Lazy Creation:** For brand-new projects, users do not need to create a world upfront. When the first experiment is triggered, the system automatically derives and creates the world.

---

## World Prompt vs. Experiment Prompt

A critical design principle is keeping the **world environment** distinct from the **experiment**:

| Concept               | Purpose                                                      | Example                                                                                      |
| :-------------------- | :----------------------------------------------------------- | :------------------------------------------------------------------------------------------- |
| **World Prompt**      | Defines the reusable, persistent physical setting            | *"A two-story concrete building with a flat roof and ground below, standard Earth gravity."* |
| **Experiment Prompt** | Specifies the goal, test conditions, and candidate solutions | *"What's the cheapest way to drop an egg from two stories without breaking it?"*             |
|                       |                                                              |                                                                                              |

### Why separate them?
**Worlds must be reusable.** If an experiment's entities (e.g. the egg, the protective cushion, or the dominoes) were permanently baked into `world.xml`, the world could not be cleanly reused for future experiments. 

By keeping the world generic:
- The base world acts as an **immutable stage**.
- Experiment entities are injected as temporary **overlays**.
- Users only ever provide **one prompt** (the experiment prompt). The system automatically derives the generic world prompt from it when needed.

---

## Explicit World Generation (Optional)

If a user wants to explicitly define and generate the world environment before running any experiments, they can do so directly:

```python
world = World("my_project")
world.generate("A two-story building with flat concrete roof and ground below")
```

> **Note:** `world.generate()` expects a **world prompt** (describing the physical setting), *not* an experiment prompt.

---

## Running Experiments

Experiments are executed using `.experiment()`, which is our primary and most intuitive entry point:

```python
results = world.experiment(
    prompt="What's the cheapest way to drop an egg from two stories without breaking it?",
    references=["egg_specs.pdf", "building_photo.png"]  # optional
)
```

When `.experiment()` is called:
- If `world.xml` already exists in the project directory, it is reused directly.
- If `world.xml` does not exist yet, the system automatically derives a world prompt from the experiment prompt, calls `world.generate(world_prompt)` to create and save `world.xml`, and then proceeds with the experiment.

---

## Project Architecture & Internal Structure

Once we have a `World` object with its project directory and `world.xml` established, the actual work is split cleanly between two core systems: **`shape`** and **`kernel`**.

```text
o5-shape-preview-headless/
├── shape/                  # 3D, Blender, world generation, MJCF building
│   ├── environment.py      # Environment generator (placeholder)
│   └── utils/
│       └── blend_to_mujoco # Blender (.blend) to MuJoCo MJCF converter
│
├── kernel/                 # Simulation runner, search, and optimization
│   └── artifacts/          # Real-time recorders, telemetry, reporting, media export
│
├── world.py                # Top-level API tying shape and kernel together
└── design.md
```

### 1. `shape/` (Spatial & 3D Engine)

This handles everything visual, geometrical, and 3D:
- **`blend_to_mujoco` (`shape.utils.blend_to_mujoco`):** Converts imported Blender scenes (`.blend`) into MuJoCo-compatible MJCF XML models, handling mesh extraction and material mapping.
- **`Environment` (`shape.environment`):** The world generation interface. World generation in the UI app (`experiments/o5-shape-preview`) is driven by a complex agentic workflow, generation harness, and specialized tools. To keep this headless library focused and avoid hauling over Electron-tied harnesses prematurely, `Environment` acts as a placeholder for now. If a new world is needed, we generate it in the UI app or import a `.blend` file. We will port the headless generation harness directly into this class in a future update.

### 2. `kernel/` (Simulation & Computation Engine)

This handles everything dynamic and analytical:
- Runs physics simulations (MuJoCo) and agentic simulations (discrete rule-based or LLM-driven).
- Drives search and optimization loops across candidate designs.
- **`artifacts/` (`kernel/artifacts/`):** Manages presentation and data capture. Because video recording, sensor telemetry, and collision forces must be recorded live as the simulation steps, the artifact tools live directly inside the kernel. It captures frames and telemetry in real time, and packages the final outputs into videos, analytical charts, raw data tables, and structured summaries.
---
## Experiment Workflow

This is the main experiment workflow, one of the workflows the main agent can use. It starts from a project directory that already has a `world.xml`.

### The flow

1. **Design the experiment.** We start by writing `experiment.md`. It captures everything about the experiment in detail: the goal, the setup, and the outputs and artifacts the user wants.
2. **Do the work.** We run the experiment and build the artifacts, using `experiment.md` as the source of truth and the validation reference. The experiment and its artifacts are developed together, not one after the other.
3. **Review.** When we think the work is done, a reviewer checks it against `experiment.md` and gives feedback. We use that feedback to improve the experiment and the quality of the artifacts, and repeat until the work passes.
4. **Deliver.** Once the work passes review, we deliver all the artifacts.

### Tools for each step

**Experiment design** needs only basic tools:

- Create, read, and write files
- View references and images, if the user provided any

The designer also needs a **workflow catalog**: a description of the workflows and capabilities our worker actually has. Without it, the designer would produce generic plans that don't match what we can do. With it, the designer plans around real capabilities and knows what kind of workflow each experiment will use.

The tools for this stage already exist. The missing piece is the catalog, and it depends on the workflows being defined first, which is what we're working on now.

**Tools for the work and review steps** are still to be defined.

---
## App's Workflow

The design above works, but we found it too slow. A normal IDE with agentic capabilities can do the same things faster and better than our app.

So here is the new design.

There is one **main agent** that talks to the user like a normal chat LLM. It doesn't start a rigid, heavy workflow every time the user sends a message. The user can simply chat with it, ask questions, and think things through.

On top of that, the main agent has access to a set of **workflows**, which live in a `workflows/` folder. Each workflow is:

- **Independent and standalone**, so it doesn't depend on the other workflows.
- **Pluggable**, so we can add or remove one at any time without touching the rest of the system.

The main agent decides which workflow fits the user's need, and only uses one when it actually helps. Otherwise it just works directly.

The main agent still works within a **project / experiment scope**, as before.

---

Two small notes, in case they're useful:

- "Main agent" and "main worker" were used for the same thing in your draft, so I used **main agent** throughout. Pick one term and keep it everywhere in the doc.
- This design changes the earlier flow (design the experiment, then run it, then review it). That flow now becomes one workflow among several, instead of the fixed pipeline for everything. It's worth saying that explicitly in the doc.

## Presentation

We're building about 10 demo projects. Each one is a showcase and also pushes us to build one new workflow or backend, so the demo set doubles as our workflow roadmap.

Every demo should look as good as it works. The simulation can run on simplified stand-ins, but the final output should be cinematic, and the more detailed the visuals, the better.

---

**1. High-fidelity simulation showcase**  
A calm, ordinary space (an empty classroom, for example) that starts rotating and slowly turns into something dramatic. Nothing about the setup is exotic. The point is the quality of the simulation and rendering, so this one uses Blender directly rather than MuJoCo, for the highest visual quality we can get.

**2. Reinforcement learning showcase**  
A realistic, detailed robot (not a stick figure or a block) moving through a hostile environment full of ruins, walls, rocks, obstacles, and falling debris. It shows RL and how we present a training run, and it should match demo 1 in visual quality. It's a more cinematic take on the RL example from the earlier list.

**3. City planning and traffic**  
Finding the best layout, or the best fixes, for a city. The focus is on improving traffic flow and comparing alternatives, but the same workflow should cover city planning problems in general.

**4. Creature evolution**  
A fun one. A creature built from simple parts evolves over generations to handle a hard task or get across difficult terrain.

**5. Disease outbreak**  
A disease spreads through a city, and we test responses (policy, human behavior, interventions) to find the best way to protect people and handle the situation. It can reuse the city from demo 3.

**6. Life on another world**  
A world very different from Earth, and what life would look like if it evolved there, including its features and traits. It could also take existing creatures, humans included, and show how they'd change after evolving on that planet.

**7. Society under different rules**  
The "how would a society evolve under these rules versus those rules?" example, run as an agent-based simulation. Two rule sets, one comparison, and the visible differences in how each society turns out.

**8. High-speed impact and damage**  
A demo around kinetic impact, damage analysis, or shock absorption, with the emphasis on spectacle and a strong visual identity. The exact scenario is still open. Vehicles are one direction we're considering.

**9. Evolution and the origin of life**  
Something in biology: the origins of life, how single cells became complex multicellular creatures, or why living things are the way they are. It's a more open-ended and speculative demo, and the direction isn't fixed yet.

**10. Chain reaction**  
Building a domino chain from a starting point to a bell on a peak, with the chain reaction as the payoff. It's the simplest to define and the most satisfying to watch.
---

## How the app works (storage, edits and the world)

This section is the rule book the code enforces. Each rule has a test in `tests/`.

### Two trees

| Tree | Holds | Who may write |
|---|---|---|
| **Visible** (`<project>/`) | `world.xml`, `world.json`, `scene.blend`, `scene.glb`, `assets/`, and `experiments/<id>/{experiment.md, world/, overlays/, references/, artifacts/, runs.jsonl, script_runs.jsonl, ...}` | Project files: only the world workflows and a confirmed `promote_world`. Experiment files: that experiment only. |
| **App data** (platform dir, keyed by the project's stable id) | `experiments/<id>/{temp, cache, jobs, backups, locks}`, `world_blobs/`, `world_history/` | The app. Temp is disposable and pruned on open. |

### Edits stay inside the experiment; reads go anywhere

`tools/fs_policy.py` is the single policy: read anywhere, write only inside the active experiment and its own app-data directories. `..`, symlinks and absolute paths outside are rejected. With no active experiment there are no writes.

### The world is a project asset; each experiment pins its own copy

- The project holds the canonical world bundle (`world.xml` and/or `scene.blend`/`scene.glb`, plus `world.json` and `assets/`). The forms depend on the project: 3D (MJCF, Blender, glTF) or 2D.
- `world.json` (`kernel/world_manifest.py`) says what the world is: dimension, units, gravity, bounds, which forms exist, and named entities with roles.
- When an experiment first needs the world, `kernel/world_bundle.py` pins it into `experiments/<id>/world/` with a hash-locked `world.lock`. Large files live once in a content-addressed blob store and are linked in.
- Solvers load the pinned copy. Later project changes never alter an old experiment; tampering is detected.
- The pinned `world/` is read-only to the agent. What an experiment adds or changes goes in `overlays/*.json` (`gravity`, `set`, `add`, `remove`); `kernel/world_overlay.py` composes pinned world + overlays into the file a solver loads (`Experiment.world_for_run()`).
- `promote_world` is the only way an experiment changes the project world: it asks the user (default No) and keeps the previous world in history.

### No scratch code, no stray temp

There is no inline Python tool. Code is a file in the experiment (or `temp/`), run with `run_script`, and every run is recorded. Scripts run under `tools/script_guard.py`: writes only inside the experiment (never the pinned world), no process spawning, no network. This stops accidents; it is not a hostile-code sandbox. `calc` handles pure arithmetic. All temporary work goes through `tools/scratch.py` into the experiment's app-data temp.

### Workflows are fast paths

A workflow serves a domain or experiment type, reads the pinned world, and writes only to its `artifacts_dir`. Workflows never import each other; shared code lives in libraries (`_lab`, `_world_service`, `kernel/`). Each declares a one-line `routing` hint, and the main agent's routing guide is generated from the registry.
