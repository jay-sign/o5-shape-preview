# o5 Shape

o5 Shape turns a question into a world, a simulation and a finished result. You describe what you want to understand or try, and you get back a film you want to watch, the numbers behind it, charts, a model of the winning design, and a short explanation of what happened and why.

---

## The idea

Most good questions begin with "what would happen if...?", and the honest way to answer them is to simulate. That usually means finding an engine, building a scene, writing a controller, running it, plotting the numbers and making it presentable. It takes days, so most people never get to the answer.

o5 Shape does all of that. You write one request, and the app finds the right tools, builds the setting, runs the study and presents it beautifully. The result is something you can look at, share, and build the next question on.

A few of the things people ask:

1. **"What's the cheapest way to drop an egg from two stories without breaking it?"** A model of the protection, a video of the drop, the impact data, the costs, and the other candidates ranked.
2. **"Evolve a creature that can survive in this world."** A 3D creature with its traits and behaviour, shaped by the world's conditions.
3. **"Which tower design survives this earthquake best?"** Seismic runs on each candidate, the winner, and the reasons it held.
4. **"Protect this village from the flood."** Levees, channels and barriers tested, and the plan that works. If a key fact is missing, such as water volume or direction, the app asks first.
5. **"Build a domino chain that rings the bell."** Whether it can be done, and the layout and trigger path if it can.
6. **"Which infection rate explains this outbreak curve?"** A fit to real data.
7. **"How would a society evolve under these rules versus those rules?"** Autonomous agents, two rule sets, and the differences that emerge.
8. **"Which of these two city layouts handles traffic better?"** Both simulated side by side, with the bottlenecks and a recommendation.
9. **"What would happen to a human on each planet?"** One body across many environments.
10. **"Train an agent to cross this rugged terrain."** A learned controller, with the training told as a story.

For now each project holds one world, which acts as the constant stage for its questions. Questions that vary the world itself, like examples 6 and 9, come later.

---

## How it feels

Every design choice below serves one of these.

**One request is enough.** You say what you want. The app chooses the engine, the files and the steps. When a wrong guess would be costly it asks one clear question, and otherwise it gets on with the work.

**It talks like a person.** You can chat, ask, wonder and change your mind. The app brings in heavier machinery when it helps.

**Looks are part of the result.** Every output is framed, lit, coloured and finished. The physics may run on simple bodies, and what you watch is a real piece of cinematography.

**It tells you the truth.** Approximations are named, shortfalls are reported with what was tried, and when something is out of reach the app says what it can do instead.

**Fast first, deep when it matters.** A first answer arrives quickly. Long work such as training, evolution and high-quality rendering shows real progress, can be steered or stopped, and keeps everything made so far.

**Calm.** The interface shows what is happening and what has been made. Motion means something is going on.

---

## Words we use

A shared vocabulary keeps the whole app coherent.

| Word | Meaning |
|---|---|
| **Project** | A folder that holds one world and the experiments run in it. |
| **World** | The setting an experiment happens in: terrain, a room, a city, a 2D map. The stage. |
| **Experiment** | One question asked in a project, with everything it produced. |
| **Main agent** | The assistant the user talks to. It answers, asks, does small jobs and calls workflows. |
| **Workflow** | A complete way of doing one kind of job, offered to the main agent as a tool. |
| **Kit** | What gives a workflow its quality: references, data, tools, a playbook and a quality check. |
| **Fast path** | A kit workflow: one quick loop for a domain we know well. |
| **Heavy path** | The open experiment: Designer, Worker and Reviewer, for studies no kit covers yet. |
| **Reference** | A polished starting point such as a scene, an actor, a camera setup or a film layout. |
| **Library** | An engine in `libs/` that does real work: learning, traffic, evolution, charts. |
| **Stand-in** | A small, quick engine used for drafts and labelled as one. |
| **Proxy** | A model that represents something richer than it simulates, labelled as one. |
| **Artifact** | Anything a run gives the user: a video, still, chart, table, model or report. |

---

## Projects and worlds

A project is a folder with one world, and the experiments you run in it. Open a project and you are standing in its world.

### What a world is

A world is the setting an experiment happens in: its space, its rules and the things that belong to it. It might be a 3D scene, a flat map, or an abstract space where a society or an ecosystem lives. A world can be kept in several forms at once, each suited to a job:

| Form | Suited to | Files |
|---|---|---|
| **Blender scene** | Lighting, materials, cameras and final renders | `scene.blend` |
| **glTF model** | Viewing and sharing in 3D | `scene.glb` |
| **MuJoCo model** | Rigid-body physics and robot control | `world.xml` |
| **2D world** | Maps, cities and agents on a plane | a 2D bundle |
| **Imported** | Whatever the user brings: a `.blend`, a city from OpenStreetMap, a model | kept as given, converted when needed |

The world is described by its **manifest**, `world.json`: the number of dimensions, the units, gravity, the bounds, which forms exist, and the named things in it with their roles (the ground, the building, the bell). Each workflow reads the manifest to learn what it is working with and asks for the form it needs. A world that begins as a Blender scene becomes a physics model when a simulation calls for one, and the other way round.

### The world and the question

Every project is shaped by two prompts:

| | Purpose | Example |
|---|---|---|
| **World prompt** | The reusable physical setting | *"A two-story concrete building with a flat roof, standard Earth gravity."* |
| **Experiment prompt** | The goal, the conditions and the candidates | *"What's the cheapest way to drop an egg from two stories without breaking it?"* |

This split lets one world serve many questions. The building stays as it is, and whatever an experiment adds, like the egg and its cushion, sits on top as overlays that belong to that experiment.

The user writes one prompt, the question. When a world is needed and none exists, the app derives the world prompt from the question and builds it. A user can also generate a world first, or bring one in from Blender.

---

## The main agent

The main agent is the one you talk to. Say hello and it says hello back, and ask a question and it answers.

Its abilities:

- answering from what it knows and from the project's own results
- reading the files and images you give it
- doing small jobs itself: arithmetic, reading and writing files in the experiment, running a script
- asking a clear, option-based question when a wrong guess would be costly
- calling a workflow and reading its result like any other tool

It works within a project and an experiment, remembers the conversation, and accepts steering while it works. You can redirect it or stop it at any moment.

Its main skill is judgement. Each request is a chat, a small task, a kit, or a genuinely new study, and the agent picks the lightest option that will do the job well.

---

## Workflows

A workflow is a complete way of doing one kind of job. The main agent sees each one as a tool with a single line saying when it fits.

Workflows are **independent** and **pluggable**. Each stands alone, and one can be added or removed without touching the others. Code they share lives in libraries.

### Three foundations

Three workflows anchor the app. Everything else grows around them.

1. **World generation.** Turns a description into a world: terrain, rocks, trees, buildings, clouds and cities from real generators. It reviews its own renders, fixes what it sees, and compiles the result for physics. It sets the visual standard for everything else.
2. **The open experiment.** A Designer writes a frozen `experiment.md` contract, a Worker builds and runs it, and a Reviewer audits it against the contract. They repeat until it passes. It handles any study, and its thoroughness takes time, so it serves as the foundation for work no kit covers yet.
3. **Blender physics.** Cinematic rigid-body motion rendered in Blender: a room that spins, a vehicle that drives, a wall that collapses, a recorded simulation replayed as a film. It is how a result becomes something you want to watch.

### Kits

Every other workflow is a kit workflow. A kit holds what a domain needs, so each run starts from something excellent and adapts it.

A kit has five parts:

1. **References.** Polished starting points for the domain. A robot kit holds a humanoid with its walking motions, a few arenas, a race track, camera and lighting setups, and a finished film layout. Quality is built in once and every run inherits it.
2. **Data.** The constants, tables and presets the domain relies on, so every number has a source.
3. **Tools.** Small typed operations that adapt a reference without writing code: place or change things, set the goal, choose the actor, run, preview, look at frames, render the final.
4. **A playbook.** One page on using the kit well, what it covers, and what good looks like in this domain.
5. **A quality check.** Automatic checks (the whole run is visible, the subject stays in frame, the picture is well exposed) plus a look at sampled frames by the workflow itself.

### How a kit runs

A kit runs one short loop:

1. choose the closest reference
2. adapt it with the kit's tools
3. run a fast draft
4. look at the result
5. polish once
6. render the final and report honestly

One agent runs the loop with a small round limit. The loop is quick because it is a single focused agent. It finds its own mistakes and fixes them as it goes.

### Choosing a path

| | Kit workflow (fast path) | Open experiment (heavy path) |
|---|---|---|
| Fits | A domain we have a kit for | A new study, or a domain without a kit yet |
| Who works | One loop using the kit's tools | Designer, Worker, Reviewer |
| Starts from | A high-quality reference | A blank contract |
| Time | Minutes to a first draft | Long |
| Quality | As good as the reference and film layout | As good as what the Worker writes |

When a request falls outside every kit, the main agent says so and offers the heavy path, so every request has a way forward.

### Simulation and presentation

Simulation and presentation are two crafts, each with its own engine.

- The **simulation** runs on whatever answers the question fastest and well: MuJoCo, a traffic solver, an evolution loop.
- The **presentation** takes what the simulation recorded and renders it properly: a detailed model, a lit scene, a directed camera, a title and a result card.

A recorded trajectory in a neutral format connects them. A humanoid can be trained on a simple body and filmed as a detailed one, because the camera and the physics are separate jobs.

### Waiting well

Long jobs are part of simulation, so the app makes waiting good:

- a **draft** arrives early and is marked as a draft
- the **final** replaces it when ready
- progress is real and includes the time remaining
- stopping at any point keeps everything made so far

---

## Libraries

Real work is done by real libraries, kept in `libs/`. Each job uses the best engine available, and when two engines each do part of it well, both are used. The app is built for quality first.

| Library | What it brings | Feeds |
|---|---|---|
| **agentic_rl** | Reinforcement learning (PPO, SAC, Stable-Baselines3), vectorised environments, multi-agent simulation with LLM and agentic policies, evolutionary search (CMA-ES, genetic, MAP-Elites), morphology evolution, MuJoCo setup, visualizer adapters | Walking and racing robots, policy training, creature evolution, routes, society |
| **urbansim_toolkit** | Cities from OpenStreetMap, templates or blank, editing, traffic assignment and microsimulation, a SUMO bridge, comparison, reports, video and rendering | Traffic, city planning, outbreaks in a city |
| **petrilab** | Worlds of evolving neural-network agents, species and brains, statistics, dioramas, gait studies, reports and animations | Origin of life, evolution, life on another world, society |
| **o5_toolkit_v3** | The design system: charts, diagrams, decks, reports, media and quality checks | Every workflow that hands the user something to read or present |

How libraries fit in:

- A library is an engine. A kit wraps it with references, tools and a quality bar to make it a workflow.
- Libraries are dependencies of the app. If one fails to load, the app reports it clearly with the fix.
- A stand-in makes a draft instant, and its output is labelled as a draft. Finals come from the real engines.
- Each result states which library and model produced its numbers.

---

## Art and assets

A beautiful result starts with good material, and there are two ways to get it.

- **The user brings it.** Drop a model, a scene, a texture set or a reference photo into the project's `references/` and the kit uses it. A humanoid, a ruins pack or a brand palette all fit.
- **The app makes it.** The generators build terrain, rocks, trees, buildings, clouds and cities, and each kit carries its own references for its domain.

The user's assets take priority over built-in ones. When a request needs something neither side has, the app names the missing asset and offers to build one or to wait for yours.

---

## Quality and honesty

These principles apply to every workflow.

1. **Check before delivering.** A workflow looks at its own output: well exposed, framed on the subject, the whole event visible from start to finish.
2. **Report results as they are.** If training reached 9% of the goal, the result says 9% and what was tried.
3. **Name approximations.** Anything simplified or modelled loosely says so in its summary and report.
4. **Show what the simulation did.** A video is a faithful picture of the physics. When a robot walks, it is the controller that walks it.
5. **Always offer a way forward.** If a kit is missing, the heavy path is there. If an asset is missing, the app names it.
6. **Show real progress.** Long steps show where they are and how long remains.
7. **Review looks as well as numbers.** Framing, lighting and finish are part of what the reviewer judges.

---

## What the user sees

The interface follows the same calm. The chat is the centre and everything else supports it.

- **Messages lead.** The conversation comes first, and the assistant's words stay visible above its tools.
- **Work groups by how it happened.** Tool calls gather into a group between two assistant messages, so the structure on screen matches what took place.
- **One live line.** While something runs, a single status line says what is happening, with progress whenever progress is real.
- **Deliverables are the figures.** The final video and key charts of a turn appear large. Images the agent looked at along the way stay small on the row that looked at them.
- **A project is a place.** The sidebar lists projects that collapse, with a marker on a closed project that is generating.
- **Motion has meaning.** Spinners and progress appear when something is happening, and the interface stays still otherwise.

---

## The ten demos

We are building about ten showcase projects. Each one brings a new kit, so the list is our roadmap, and each should look as good as it works.

1. **High-fidelity simulation.** An ordinary, calm space such as an empty classroom starts to rotate and turns dramatic. Rendered directly in Blender for the best visual quality. *Blender physics.*
2. **Reinforcement learning.** A realistic, detailed robot crosses a hostile world of ruins, walls, rocks and falling debris, and the training is presented as a story. *Robot kit: `agentic_rl`, MuJoCo, Blender replay.*
3. **City planning and traffic.** The best layout or fixes for a city, with alternatives compared. *City kit: `urbansim_toolkit`.*
4. **Creature evolution.** A creature made of simple parts evolves over generations to cross hard terrain. *Creature kit: `agentic_rl` morphology evolution.*
5. **Disease outbreak.** A disease spreads through a city and we test responses to protect people. It reuses the city from demo 3. *City kit with an outbreak model.*
6. **Life on another world.** What life becomes after evolving on a very different planet, including how an existing creature would change. *World generation with `petrilab`.*
7. **Society under different rules.** Two rule sets, one comparison, and the visible difference in how each society turns out. *Society kit: `agentic_rl` multi-agent, `petrilab`.*
8. **High-speed impact and damage.** Kinetic impact, damage or shock absorption, with spectacle and a strong identity. The scenario is still open, and vehicles are one direction. *Blender physics with MuJoCo.*
9. **Evolution and the origin of life.** How cells became complex creatures, or why life is the way it is. Open and speculative. *Origin kit: `petrilab`.*
10. **Chain reaction.** A domino chain runs from a starting point to a bell on a peak. It is the simplest to define and the most satisfying to watch. *MuJoCo with Blender replay.*

All ten finish with a report, charts and a deck from `o5_toolkit_v3`.

---

## Adding a workflow

A new workflow follows these steps:

1. **Name the domain and the job.** One sentence on the request it answers and where it ends.
2. **Write its routing line.** One line telling the main agent when to choose it. The main agent's guide is assembled from these lines.
3. **Build the kit.** References, data, tools, a one-page playbook and a quality check, starting from the best reference available.
4. **Choose the engines.** Pick from `libs/`. When a domain needs a new engine, it joins `libs/` so every workflow can use it.
5. **Stay independent.** The workflow reads the pinned world and writes to its own artifacts folder.
6. **Respect time.** A draft early, a final later, progress throughout.
7. **Plan the hand-over.** When a request goes beyond the kit, the workflow hands it to the heavy path.
8. **Test it.** It runs end to end, its quality check catches a bad frame, and it stays within its write boundary.

---

## How a project is kept

A project is organised so that work is safe, repeatable and easy to find.

### Two places

| Place | Holds | Who writes |
|---|---|---|
| **The project folder** (visible) | the world (`world.xml`, `world.json`, `scene.blend`, `scene.glb`, `assets/`), `references/`, and each experiment under `experiments/<id>/` with its `experiment.md`, pinned `world/`, `overlays/`, `references/`, `artifacts/` and run records | World files: the world workflows and a confirmed `promote_world`. Experiment files: that experiment |
| **App data** (platform folder, keyed by the project's id) | temp files, caches, jobs, backups, locks, world blobs and world history | The app. Temp is disposable and tidied on open |

### Experiments write inside themselves

Reading is open to the whole project. Writing happens inside the active experiment and its own app-data folders. Paths that leave that area are refused, and with no active experiment nothing is written.

### Each experiment pins its world

- The project holds the canonical world.
- When an experiment first needs the world, it pins a copy into its own `world/` folder, locked by hash. Large files live once in a shared blob store and are linked in.
- Solvers load the pinned copy, so later changes to the project world leave earlier experiments as they were, and any tampering is detected.
- The pinned world is read-only to the agent. What an experiment adds or changes goes into `overlays/*.json` (`gravity`, `set`, `add`, `remove`), and the overlays are composed with the pinned world into the file a solver loads.
- `promote_world` is how an experiment changes the project's world. It asks the user, with No as the default, and keeps the previous world in history.

### Code lives in files

Code is a file in the experiment, run with `run_script`, and every run is recorded. Scripts run under a guard that confines their writes to the experiment, blocks process spawning and network access, and protects the pinned world. This guard is built to prevent accidents. `calc` handles pure arithmetic. All temporary work goes through the app's scratch area so that it is tidied automatically.

### Workflows stay independent

A workflow serves a domain, reads the pinned world, and writes to its own artifacts folder. Shared code lives in libraries. Each workflow carries a one-line routing hint, and the main agent's routing guide is generated from the registry.
