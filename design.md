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

| Concept | Purpose | Example |
| :--- | :--- | :--- |
| **World Prompt** | Defines the reusable, persistent physical setting | *"A two-story concrete building with a flat roof and ground below, standard Earth gravity."* |
| **Experiment Prompt** | Specifies the goal, test conditions, and candidate solutions | *"What's the cheapest way to drop an egg from two stories without breaking it?"* |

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
So we can do generation like this
We have project dir and world.xml

We start with designing the experiment and produce a experiment.md
which will have all the stuff about our experiment and what outputs/artifacts user wants
like everything in detail

then we do the actual work
we use that experiment.md as our source of truth or validation reference
and start the experiment 
when we think we are done we ask reviewer to check our stuff it will review against the experiment.md and give us feed back and we improve our experiment or output quality of artifacts
*the artifacts and experiment are done simultaneously

when the work pass the reviewer we deliver all the artifacts

so that's the basic flow

Well now lets think what tools we need for each step

so for the experiment designing we only need basic tools which let it create files or do write and read operations on file and let it see references and images if there are any
now we have to give a tools or capabilities or workflow catalog so it can plan and design experiment more better not some shity generic shit because it should have context about what kind of workflow we use for experiment and what actually our worker can do

now that it we already all tools for this stage we just dont have the catalog as it needs to make the workflow first which we doing now

# Generation workflow

So we can have the basic generation is kind of very easy and we already have that
like currently we can do all experiments which can be done with bpy+ mojoco

so now we have to support other exp like RL and agentic sim ones
and traffic and other kind of stuff which we dont support naively yet,

and also we have to make sure our artifacts for each experiment should be top notch and very aesthetic


and we need 2 more feature
one is to forward our computation during the simulation to cloud server
and allow bpy render instead of just mojoco or basic rendered output
now this rendering will be optional as it's takes long
but if we need it we can do this