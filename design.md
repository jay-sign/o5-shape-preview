# o5 Shape

o5 Shape is an app where you describe something you want to understand or try, and it builds a world, runs the simulation and gives back the result in a form you can use and want to look at.

This document is the idea behind the app. It says what we are building and why, in the words we use for it. When code and this document disagree, the document is the intent and the code is what needs fixing.

---

## What o5 Shape is for

Most questions worth asking are of the form "what would happen if...?", and the honest way to answer them is to simulate. Doing that by hand means finding a physics engine, building the scene, writing the controller, running it, plotting the numbers and making it presentable. That takes days and most people stop.

o5 Shape does that work. You write one request. You get back a finished piece of work: a film, the numbers behind it, charts, a 3D model of the winning design, and a short written explanation. You can look at it, share it and ask the next question.

Some of the things people ask:

1. **"What's the cheapest way to drop an egg from two stories without breaking it?"** A model of the protection, a video of the drop, the impact data, the cost sums, and the other candidates ranked.
2. **"Evolve a creature that can survive in this world."** A 3D creature, its traits and how it behaves, from a world with extreme conditions.
3. **"Which tower design survives this earthquake best?"** Seismic runs on candidate buildings and the winner, with the reasons it held.
4. **"Protect this village from the flood."** Levees, channels and barriers tested, and the plan that works. Missing facts (water volume, direction) are asked about first.
5. **"Build a domino chain that rings the bell."** Whether it is physically possible, and the layout and trigger path if it is.
6. **"Which infection rate explains this outbreak curve?"** A fit to real data rather than a test inside a fixed world.
7. **"How would a society evolve under these rules versus those rules?"** Autonomous agents, two rule sets, and the differences that emerge.
8. **"Which of these two city layouts handles traffic better?"** Both simulated side by side, with the bottlenecks and a recommendation.
9. **"What would happen to a human on each planet?"** One body, many environments, compared.
10. **"Train an agent to cross this rugged terrain."** A learned controller, with the training shown as a story.

**Scope for now:** one world at a time. The world is the stage and stays constant, which is why questions that vary the world itself (examples 6 and 9) wait.

---

## How it should feel

These are the promises. Every design choice below serves one of them.

**One request is enough.** You never have to know which engine, which file or which step. You say what you want. If a wrong guess would be expensive, the app asks one clear question first. Otherwise it gets on with it.

**It talks like a person.** You can chat, ask questions and think out loud without starting anything heavy. The app reaches for real machinery only when it helps.

**Looks are results.** A correct simulation that looks like grey boxes on a grey floor is a failed result. Every output should look as good as it works: framed, lit, coloured, finished. The physics may run on simple stand-ins. What you are shown is never simple.

**It tells the truth.** If something is an approximation, the result says so. If something failed or fell short, the result says that too, with what was tried. The app never says "I can't" and stops. It says what it can do instead.

**Fast first, deep when needed.** A first answer comes quickly. Long work (training, evolution, high-quality renders) is allowed, but it shows progress, can be steered or stopped, and is never hidden.

**Calm.** The interface shows what is happening and what has been made, and nothing else. No noise, no decoration for its own sake.

---

## Words we use

Using the same word for the same thing is part of the design, so here they are.

| Word | Meaning |
|---|---|
| **Project** | A folder with exactly one world. "Project" and "world" are the same thing seen from two sides. |
| **World** | The reusable setting an experiment happens in: terrain, a room, a city, a 2D map. The stage, not the play. It can be stored as a Blender scene, a glTF, a MuJoCo model, a 2D bundle or several of these, and is described by its `world.json` manifest. |
| **Experiment** | One question asked in a project, with everything it produced: the prompt, scripts, runs, results. |
| **Main agent** | The one assistant the user talks to. It answers, asks, uses small tools and calls workflows. |
| **Workflow** | A packaged way of doing one kind of job end to end. The main agent calls it like a tool. |
| **Kit** | What makes a workflow good: its references, data, tools, playbook and quality check. |
| **Fast path** | A kit workflow: one quick loop, for requests in a domain we know. |
| **Heavy path** | The open experiment: Designer, Worker and Reviewer, for studies no kit covers. |
| **Reference** | A polished starting point: a scene, an actor, a camera setup, a film layout. |
| **Library** | An engine in `libs/` that does real work: reinforcement learning, traffic, evolution, charts. |
| **Stand-in** | A small, fast, simplified engine used for drafts. Always labelled as one. |
| **Proxy** | A model that stands in for something more complex than it simulates. Always labelled. |
| **Artifact** | Anything a run produces for the user: video, still, chart, table, model, report. |

---

## Projects, worlds and experiments

A project has exactly one world, and a world lives in exactly one project.

### What a world is

A world is **not a file format**. It is the setting an experiment happens in: its space, its rules and the things that are part of it. It can be a 3D scene, a flat 2D map, or an abstract space for a social or biological model. The files are just how a world is stored, and a world can exist in several forms at once.

| Form | Used for | Example files |
|---|---|---|
| **Blender scene** | Looking at it: lighting, materials, cameras, final renders | `scene.blend` |
| **glTF model** | Viewing and sharing in 3D | `scene.glb` |
| **MuJoCo model** | Rigid-body physics and robot control | `world.xml` |
| **2D world** | Maps, cities, agents on a plane | a 2D bundle |
| **Imported** | Whatever the user brings: a `.blend`, a city from OpenStreetMap, a model | kept as given, then converted as needed |

What makes it a world is its **manifest**, `world.json`. It says what the world is: how many dimensions, the units, gravity, the bounds, which forms exist, and the named things in it with their roles (the ground, the building, the bell). Workflows read the manifest to know what they are working with, and ask for the form they need. A world that only exists as a Blender scene can be converted to a physics model when a simulation needs one, and the other way round.

No part of the app should assume a world is a MuJoCo file.

### The world and the question are separate

| | Purpose | Example |
|---|---|---|
| **World prompt** | The reusable physical setting | *"A two-story concrete building with a flat roof, standard Earth gravity."* |
| **Experiment prompt** | The goal, the conditions, the candidates | *"What's the cheapest way to drop an egg from two stories without breaking it?"* |

Keeping them apart is what makes worlds reusable. If the egg and its cushion were baked into the building, the building could never serve another question. So the world stays a **stage that does not change**, and whatever an experiment adds sits on top as temporary overlays.

The user only ever writes one prompt, the question. When a world is needed and none exists, the app derives the world prompt from the question and builds it. A user can also generate a world on its own first, or bring one in from Blender.

---

## The main agent

There is one main agent, and the user talks to it. It does not start a heavy process when you say hello.

It can:

- answer directly, from what it knows and from what is in the project
- look at files and images the user gave it, and read the project's results
- do small jobs itself: arithmetic, reading and writing files in the experiment, running a script
- ask the user a question with clear options when a wrong guess would cost a lot
- call a workflow when one fits, and read its result like any other tool

It works inside a project and an experiment, remembers the conversation, and stays interruptible. The user can steer it while it works, or stop it.

Its job is judgement: is this a chat, a small task, a kit, or a genuinely new study? It picks the cheapest thing that will do the job well.

---

## Workflows

A workflow is a way of doing one kind of job all the way through. The main agent sees each as a tool with a one-line description of when to use it.

Every workflow is **independent** and **pluggable**. It does not depend on another workflow, and we can add or remove one without touching the rest. Shared code lives in libraries, never in a sibling workflow.

### The three anchors

Three workflows are the foundation. Others are built around them and none of the three is replaced by a kit.

1. **World generation.** Turns a description into a world: terrain, rocks, trees, buildings, clouds and cities from real generators, reviewed by looking at its own renders, then compiled for physics. The most visually careful workflow we have, and the model for the quality bar.
2. **The open experiment.** Designer, Worker, Reviewer. The Designer writes a frozen `experiment.md` contract, the Worker builds and runs it, the Reviewer audits it against the contract, and it repeats until it passes. It works for any study. It is slow because it is thorough, and it is the fallback for everything no kit covers.
3. **Blender physics.** Cinematic rigid-body motion rendered in Blender: a room that spins, a vehicle that drives, a structure that collapses, a replay of a recorded simulation. This is how a result becomes something you want to watch.

### Kits

Everything else is a kit workflow. A kit is a workflow that already holds what the domain needs, so a run adapts something excellent instead of building from nothing.

A kit has five parts:

1. **References.** Polished, ready starting points for the domain. For a robot study: a humanoid with its walking motions, a few arenas, a race track, camera and lighting setups, and a finished film layout. Quality is put in once, ahead of time, and every run inherits it.
2. **Data.** The real constants, tables and presets the domain uses, so a workflow never invents numbers.
3. **Tools.** Small, typed operations that adapt a reference instead of writing code: place or change things, set the goal, choose the actor, run, preview, look at frames, render the final.
4. **A playbook.** One page on how to use the kit well, what it cannot do, and what good looks like here.
5. **A quality check.** Cheap, automatic checks (the whole run is visible, the subject stays in frame, the picture is neither dark nor cut off) and one look at sampled frames by the workflow itself.

### How a kit runs

A kit uses one short agent loop with a small round limit:

1. pick the closest reference
2. adapt it with the kit's tools
3. run a fast draft
4. look at it (the quality check, and the frames)
5. make one polish pass
6. render the final and report honestly

There is no designer, worker and reviewer. That is what keeps it fast. The loop is allowed to find its own mistakes and fix them. What it does not do is spend an hour re-planning.

### Choosing a path

| | Kit workflow (fast path) | Open experiment (heavy path) |
|---|---|---|
| Use when | The request fits a domain we have a kit for | No kit fits, or the study is genuinely new |
| Who works | One loop using the kit's tools | Designer, Worker, Reviewer |
| Starts from | A high-quality reference | A blank contract |
| Time | Minutes to start, longer if it trains | Long |
| Quality | As good as the reference and film layout | As good as what the Worker writes |

When a request fits no kit, the main agent says so plainly and offers the heavy path. A missing kit is never a dead end.

### Simulate cheaply, present beautifully

Simulation and presentation are two jobs and they use two different engines.

- The **simulation** runs on whatever is fastest and good enough for the question: MuJoCo, a traffic solver, an evolution loop.
- The **presentation** takes what the simulation recorded and renders it properly: a real model, a lit scene, a directed camera, a title and a result card.

The bridge between them is a recorded trajectory in a neutral format. This is why a humanoid can be trained on a simple body and still be filmed as a detailed one. A kit should never ask the simulation engine to also be the camera.

### Fast and honest at the same time

Long jobs are normal here: training takes time. What matters is the shape of the wait.

- A **draft** comes early and is clearly a draft.
- The **final** replaces it when it is ready.
- Progress is real and says how long is left.
- Stopping at any point keeps what exists. Partial work is never thrown away.

---

## Libraries

Real work is done by real libraries, kept in `libs/`. We use the best engine for each job, and when two engines each do part of it well, we use both. We do not trade quality for a lighter install.

| Library | What it brings | Feeds |
|---|---|---|
| **agentic_rl** | Reinforcement learning (PPO, SAC, Stable-Baselines3), vectorised environments, multi-agent simulation with LLM and agentic policies, evolutionary search (CMA-ES, genetic, MAP-Elites), morphology evolution, MuJoCo setup, visualizer adapters | Walking and racing robots, policy training, creature evolution, routes, society |
| **urbansim_toolkit** | Cities from OpenStreetMap, templates or blank; editing; traffic assignment and microsimulation; a SUMO bridge; comparison, reports, video and rendering | Traffic, city planning, outbreaks in a city |
| **petrilab** | Small worlds of evolving neural-network agents, species and brains, statistics, dioramas, gait studies, reports and animations | Origin of life, evolution, life on another world, society |
| **o5_toolkit_v3** | The design system: charts, diagrams, decks, reports, media and quality checks | Every workflow that hands the user something to read or present |

Rules for libraries:

- A library is an engine, not a workflow. A kit wraps it with references, tools and a quality bar.
- Libraries are dependencies of the app, not optional extras. If one cannot load, that is a visible error with a fix, not a silent switch to something weaker.
- A **stand-in** exists only to make a draft instant, and its output is labelled as a draft. A stand-in is never the final result.
- A workflow says in its result which library and which model produced the numbers.

---

## Art and assets

A beautiful result needs good source material. There are two ways to get it, and both are first-class.

- **The user brings it.** Drop a model, a scene, a texture set or a reference photo into the project's `references/`. The kit uses it. A humanoid, a ruins pack or a brand colour palette are all fair.
- **The app makes it.** The generators build terrain, rocks, trees, buildings, clouds and cities, and the kits carry their own references for the domain.

User assets always win over built-in ones. When a request needs something we have neither of, the app says which asset is missing and offers to build one or wait for the user's.

---

## Quality and honesty

These rules apply to every workflow.

1. **A result is checked before it is delivered.** The workflow looks at its own output. Not dark, not blank, not cut off, subject in frame, the whole event visible from the start to the end.
2. **A weak result is reported as weak.** If training reached 9% of the goal, the result says 9% and what was tried. It does not dress it up.
3. **Approximations are labelled.** Anything stood in for or modelled loosely says so in its summary and its report.
4. **No faked physics.** A video must show what the simulation did. Overwriting a robot's velocity to make it look like walking is a failed experiment, not a clever shortcut.
5. **No "can't" without a way forward.** If a kit does not exist, the heavy path does. If an asset is missing, the app says which.
6. **Nothing hidden is slow.** Long steps show progress and an honest remaining time.
7. **Looks are reviewed too.** Review covers framing, lighting and finish as well as the numbers.

---

## What the user sees

The interface follows the same calm. The chat is the centre, and everything is subordinate to it.

- **Messages first.** The conversation is the main thing. The assistant's own words are never buried under its tools.
- **Work is grouped by how it happened.** Tool calls collapse into a group between two assistant messages. We do not invent groups or phases that were not real.
- **One live line.** While something runs there is one status line saying what is happening now, with progress when there is real progress.
- **Results are the figures.** Only the deliverables of a turn (the final video, the key charts) appear large. Images the agent looked at along the way stay small on the row that looked at them.
- **A project is a place.** The sidebar lists projects that can be collapsed, with a marker only on a closed project that is generating.
- **No ornament.** No glowing, pulsing or shimmering for the sake of it. Motion means something is happening.

---

## The ten demos

We are building about ten showcase projects. Each one is also the reason a kit exists, so the demo list is our roadmap. Each should look as good as it works.

1. **High-fidelity simulation.** A calm, ordinary space (an empty classroom) that starts to rotate and turns dramatic. Rendered in Blender directly, for the best visual quality we can get. *Blender physics.*
2. **Reinforcement learning.** A realistic, detailed robot, not a stick figure, crossing a hostile world of ruins, walls, rocks and falling debris. It shows how we present a training run. *Robot kit: `agentic_rl`, MuJoCo, Blender replay.*
3. **City planning and traffic.** Finding the best layout or fixes for a city, comparing alternatives. *City kit: `urbansim_toolkit`.*
4. **Creature evolution.** A creature of simple parts that evolves over generations to cross hard terrain. *Creature kit: `agentic_rl` morphology evolution.*
5. **Disease outbreak.** A disease spreads through a city and we test responses. It reuses the city from demo 3. *City kit with an outbreak model.*
6. **Life on another world.** What life would look like having evolved on a very different planet, or how an existing creature would change. *World generation with `petrilab`.*
7. **Society under different rules.** Two rule sets, one comparison, and the visible difference in how each society turns out. *Society kit: `agentic_rl` multi-agent, `petrilab`.*
8. **High-speed impact and damage.** Kinetic impact, damage or shock absorption, with spectacle and a strong identity. Scenario still open; vehicles are one direction. *Blender physics with MuJoCo.*
9. **Evolution and the origin of life.** How cells became complex creatures, or why life is the way it is. Open and speculative. *Origin kit: `petrilab`.*
10. **Chain reaction.** A domino chain from a start to a bell on a peak. The simplest to define and the most satisfying to watch. *MuJoCo with Blender replay.*

All ten end with a report, charts and a deck drawn from `o5_toolkit_v3`.

---

## Adding a workflow

A new workflow is added by following these steps. Skipping one is how a workflow becomes a fixed script again.

1. **Name the domain and the job.** One sentence: what request does it answer, and where does it stop?
2. **Write its routing line.** One line telling the main agent when to choose it. The routing guide is generated from these lines.
3. **Build the kit.** References, data, tools, a one-page playbook and a quality check. Start from the best reference, not from a blank scene.
4. **Choose the engines.** Use a library from `libs/`. If none fits, add one there rather than writing an engine inside the workflow.
5. **Keep it independent.** It reads the pinned world, writes only to its artifacts folder, and imports no other workflow.
6. **Make it fast, and honest about being slow.** A draft early, a final later, progress throughout.
7. **Give it a failure path.** What does it say when its kit does not cover the request? It should hand over to the heavy path.
8. **Test it.** At least: it runs end to end, its quality check catches a bad frame, and it respects its write boundary.

---

## The rule book

This section is what the code enforces. Each rule has a test in `tests/`.

### Two trees

| Tree | Holds | Who may write |
|---|---|---|
| **Visible** (`<project>/`) | `world.xml`, `world.json`, `scene.blend`, `scene.glb`, `assets/`, `references/`, and `experiments/<id>/{experiment.md, world/, overlays/, references/, artifacts/, runs.jsonl, script_runs.jsonl, ...}` | Project files: only the world workflows and a confirmed `promote_world`. Experiment files: that experiment only. |
| **App data** (platform dir, keyed by the project's stable id) | `experiments/<id>/{temp, cache, jobs, backups, locks}`, `world_blobs/`, `world_history/` | The app. Temp is disposable and pruned on open. |

### Edits stay inside the experiment; reads go anywhere

`tools/fs_policy.py` is the single policy: read anywhere, write only inside the active experiment and its own app-data directories. `..`, symlinks and absolute paths outside are rejected. With no active experiment there are no writes.

### The world is a project asset; each experiment pins its own copy

- The project holds the canonical world bundle (`world.xml` and/or `scene.blend`/`scene.glb`, plus `world.json` and `assets/`). The forms depend on the project: 3D (MJCF, Blender, glTF) or 2D.
- `world.json` (`kernel/world_manifest.py`) says what the world is: dimension, units, gravity, bounds, which forms exist, and named entities with roles.
- When an experiment first needs the world, `kernel/world_bundle.py` pins it into `experiments/<id>/world/` with a hash-locked `world.lock`. Large files live once in a content-addressed blob store and are linked in.
- Solvers load the pinned copy. Later project changes never alter an old experiment; tampering is detected.
- The pinned `world/` is read-only to the agent. What an experiment adds or changes goes in `overlays/*.json` (`gravity`, `set`, `add`, `remove`); `kernel/world_overlay.py` composes pinned world and overlays into the file a solver loads (`Experiment.world_for_run()`).
- `promote_world` is the only way an experiment changes the project world: it asks the user (default No) and keeps the previous world in history.

### No scratch code, no stray temp

There is no inline Python tool. Code is a file in the experiment (or `temp/`), run with `run_script`, and every run is recorded. Scripts run under `tools/script_guard.py`: writes only inside the experiment (never the pinned world), no process spawning, no network. This stops accidents; it is not a hostile-code sandbox. `calc` handles pure arithmetic. All temporary work goes through `tools/scratch.py` into the experiment's app-data temp.

### Workflows are independent

A workflow serves a domain or experiment type, reads the pinned world, and writes only to its `artifacts_dir`. Workflows never import each other; shared code lives in libraries (`_lab`, `_world_service`, `kernel/`, `shape_tools/`, `libs/`). Each declares a one-line `routing` hint, and the main agent's routing guide is generated from the registry.
