# o5 Shape Simulation Platform: Target Design and Build Plan

**Status:** proposed architecture and implementation roadmap  
**Grounded in:** the current `design.md`, `world.py`, `tools/`, and `sandbox/agentforge/` checkout  
**Research checked:** 26 October 2026

## Executive decision

Build one Python-first simulation platform that lets a person or an authorized agent describe an experiment, discover only the capabilities that are actually installed and tested, run it through a suitable simulation engine, train or evaluate policies, and deliver evidence-backed artifacts. Keep the simple entry point; make the complex parts explicit and inspectable behind it.

“Any kind of simulation” must mean **any domain can be integrated through a documented engine/task plugin**. It cannot mean one physics engine, one RL algorithm, or one language model can truthfully simulate every physical, biological, social, and economic system. The platform must state each backend’s validation range and known limits. A shallow-water model, an epidemic model, and a rigid-body contact solver are different models with different evidence requirements.

The target is not a demo package. The biped video is a narrow integration example. The library should grow into the execution substrate for the workflow in [`../../design.md`](../../design.md): a reusable world, a written experiment contract, execution and artifacts produced together, a review against acceptance criteria, and a reproducible delivery bundle.

## 1. What exists now—and what does not

This assessment is based on the files present in this checkout, not the aspirational claims in a catalog.

| Area | Current implementation | Gap to the target |
| --- | --- | --- |
| Product workflow | [`world.py`](../../world.py) wires a designer, worker, reviewer, experiment directory, references, and tool collections. | `_derive_world_prompt()` raises `NotImplementedError`. The `project`, `review`, `shape`, and `kernel` modules imported by `world.py` are not present in this checkout’s file inventory, so the full `World` workflow is not runnable here. |
| Experiment contract | [`tools/experiment_design/validator.py`](../../tools/experiment_design/validator.py) checks a Markdown plan, required sections, YAML, metrics, seeds, and deliverables. | It is a validator, not a typed execution model. A validated Markdown file can still describe a backend or algorithm the worker cannot execute. |
| Capability catalog | [`tools/CATALOG.md`](../../tools/CATALOG.md) describes engines, proxies, optimizers, and artifacts. | The catalog is hand-maintained prose and includes capabilities not present in the executable source tree. For example, no flood or SIR solver is included in `sandbox/agentforge/`. Agents need machine-readable availability, dependencies, and validity limits. |
| Agentic simulation | [`sandbox/agentforge/agentforge/agents.py`](agentforge/agents.py) provides rule, callback, learned, and bounded tool-loop policies. [`simulation.py`](agentforge/simulation.py) schedules simultaneous agent actions and records JSON traces. | The model is a caller-supplied callback; there is no provider adapter, durable run orchestration, OS-level isolation, async tool execution, or broad agent benchmark. Some call budgets belong to a policy object’s lifetime rather than a clearly defined experiment/episode scope. |
| RL | The sandbox has a local tabular Q-learning trainer, an optional SB3 adapter, environment protocols, and a progress callback. | The demonstrated biped is a finite-state planar proxy. SB3/Gymnasium are optional and were not installed for the demonstrated run. There is no built-in vectorized training service, durable checkpoint/resume, algorithm compatibility planner, multi-agent RL trainer, or standardized evaluation report. |
| Engine adapters | [`envs/mujoco.py`](agentforge/envs/mujoco.py) wraps a user-supplied MuJoCo model and observation/action/reward functions. Gymnasium and PettingZoo **Parallel** adapters exist. | There is no generic conversion from a project `world.xml` plus experiment overlays into a task, no first-class rendering/telemetry stream, no AEC adapter, and no tested RL training path tied to the top-level `World`. |
| Evidence and media | Episode traces, JSON policies, a standalone biped MP4, and HTML replays exist. | Run data is not yet a common, versioned artifact bundle linking world, experiment contract, code, engine, policy checkpoint, evaluation, telemetry, and media. |

This separation is the main architecture problem to solve first: the top-level workflow, the tool catalog, and the sandbox library currently describe adjacent systems rather than one discoverable, executable platform.

## 2. Product contract

### User-facing contract

The default remains a small Python API, not a CLI. A beginner should be able to give the system a prompt and receive a run handle and finished artifacts; an expert should be able to provide a custom environment, algorithm, tool, or engine.

Illustrative API (names are a target shape, not a claim about current methods):

```python
from o5_shape import Project

project = Project.open("my_project")

# The agent can inspect references and the live capability catalog while designing.
draft = project.design_experiment(
    "Train a biped to cross randomized rocky terrain with at least 90% success.",
    references=["robot.xml", "terrain_reference.png"],
)

# Validate and freeze the contract before expensive work begins.
draft.validate()
run = draft.run()  # returns a Python RunHandle; no terminal workflow required
run.wait()

print(run.metrics)
print(run.artifacts.video)
print(run.artifacts.report)
```

The direct-programmer path must be equally short:

```python
task = project.rl.task(
    environment=my_gymnasium_env,
    algorithm="PPO",
    training={"timesteps": 2_000_000, "vector_envs": 8},
    evaluation={"seeds": 40, "selection": "best_checkpoint"},
)
trained = task.train()
report = trained.evaluate()
```

The prompt-first path composes the same APIs. There must not be a separate “magic AI pipeline” with different simulation semantics.

### Guarantees and limits

1. The platform never offers a capability to an agent unless a registered implementation and its dependencies are available.
2. “Supported” means a capability passed its conformance checks in a known environment. “Experimental”, “planned”, “optional dependency missing”, and “unsupported” are distinct states.
3. Each result records its engine, engine version, task definition, random seeds, configuration, source revision, and fidelity statement.
4. The default world is immutable during an experiment. Candidate designs and scenario changes are temporary, named overlays with reproducible hashes.
5. Training, evaluation, visualization, and review consume the same run data. A chart or video cannot silently run a second, different simulation.
6. Agent-generated code and model tool calls run under explicit budgets and scopes. Python callbacks in the current process are trusted-code mode, not a sandbox.

## 3. Target architecture

```mermaid
flowchart TD
    U[User or owning agent] --> W[Python Project / World API]
    W --> P[Experiment designer]
    P --> C[Live capability catalog]
    P --> S[experiment.md + typed lock file]
    S --> V[Deterministic validator and capability planner]
    V --> O[Run orchestrator]
    O --> Q[Run queue and isolated workers]
    Q --> E[Engine / environment plugins]
    E --> M[MuJoCo]
    E --> G[Gymnasium / SB3]
    E --> Z[PettingZoo / RLlib]
    E --> X[External domain engines]
    Q --> A[Agent runtime and provider adapters]
    A --> T[Scoped simulation tools / MCP bridge]
    M --> R[Telemetry and frame event stream]
    G --> R
    Z --> R
    X --> R
    T --> R
    R --> B[Run bundle and append-only ledger]
    B --> J[Evaluator and independent reviewer]
    J --> D[Evidence-backed report, video, data, model]
```

### 3.1 Project and world layer

- Keep the design’s one-project/one-base-world model for v1.
- `Project` owns project paths, assets, project metadata, and the active world. `World` opens the saved MJCF, validates dependencies, exposes sensors/actuators, and resolves immutable experiment overlays.
- Keep the base world read-only for a run. Store candidate objects, material changes, disturbances, terrain variants, and boundary conditions as overlay files, each with a content hash and parent world hash.
- World generation and Blender import are separate capabilities. A generated MJCF must be compiled and checked before the planner advertises it as runnable.
- A model quality/fidelity record accompanies the world: physics assumptions, parameter sources, calibration data, expected valid range, excluded phenomena, and uncertainty. “Runs in MuJoCo” must not be presented as “validated structural engineering” or “validated biology”.

### 3.2 Experiment contract and compiler

Keep `experiment.md` as the human-readable source of truth required by the existing workflow. Add a compiler that converts a validated document to a versioned, typed `experiment.lock.json`. The lock file is what workers execute and reviewers compare against; it stores a hash of the Markdown so edits after approval invalidate the lock.

Minimum contract fields:

- prompt/question, world hash, references and reference hashes;
- mode: simulate, compare, find-best, feasibility, learn/train, evolve, observe, or explain;
- subject/candidate design, scenario variables, fixed parameters, and overlays;
- selected engine/task and required capabilities;
- method configuration: RL algorithm, agent roster, search method, or combination;
- metrics with unit, direction, aggregation, source, and valid range;
- success/stop/constraint rules and failure handling;
- search, training, and validation seed sets (disjoint where selection can bias the reported result);
- budgets: runs, steps, wall time, memory/GPU, model calls, tool calls, and artifact size;
- required deliverables and deterministic acceptance checks;
- fidelity assumptions and explicitly unsupported effects.

The compiler must reject impossible plans before spending compute: missing engine, incompatible action space/algorithm, missing sensors, malformed reward, invalid seed overlap, absent evaluator, and deliverables with no source data. It should return specific repair suggestions, not just “plan invalid”.

### 3.3 Live capability and workflow catalog

Replace prose-only capability discovery with code-registered manifests. Generate both the human `tools/CATALOG.md` and agent-facing tool schemas from the same registry. Each capability descriptor includes:

```text
id/version; summary; status; required_packages/hardware;
supported_modes, engines, action/observation types, algorithms, render modes;
inputs/outputs and JSON Schema; preconditions and validation;
fidelity range/known exclusions; resource estimates;
determinism and retry/idempotency; side effects and permission class;
artifact types; conformance report and last verified versions.
```

Catalog lookup is two-level: a small summary for planning, then `describe_capability(id)` for detailed parameters. Only the detailed capabilities needed for the current experiment are passed to the planner, avoiding an enormous prompt. Runtime availability is discovered from installed plugins; the agent does not infer support from a filename or marketing text.

Every exposed tool must come from this registry and declare its scope (`read_world`, `edit_overlay`, `run_simulation`, `train_policy`, `read_artifact`, etc.), resource limits, and whether it needs user approval. Export a compatible MCP server so external agent hosts can call the same APIs; MCP defines tool discovery and structured input schemas, while this platform remains responsible for authorization, validation, and execution.[^mcp]

### 3.4 Run orchestration and isolated execution

Long-running experiments should return a `RunHandle` that supports `status`, progress events, `cancel`, `wait`, `checkpoint`, `resume`, and `artifacts`. The Python API is the primary control surface; no CLI is required. Internally, use a job protocol so execution can be local, subprocess-isolated, containerized, or remote without changing the experiment API.

The orchestrator owns a state machine:

```text
DRAFT → VALIDATED → LOCKED → QUEUED → RUNNING → EVALUATING
      → REVIEWING → DELIVERED
Any active state → FAILED or CANCELLED; failed runs remain recorded.
```

Workers receive a locked spec and explicit input files, not the user’s whole machine. Apply per-run CPU/GPU/memory/disk/time limits, path restrictions, network policy, tool/model-call budgets, secret redaction, and cancellation. The current `tool_scope` path restriction is useful application-level routing but is not OS-level containment; keep trusted in-process callbacks as an explicit expert mode and use a process/container boundary for untrusted generated code.

### 3.5 Run bundle, telemetry, and artifacts

Write an append-only event ledger and a stable run manifest. A run bundle should contain:

```text
run.json                 locked config, hashes, versions, status, seed lineage
events.jsonl             transitions, agent/tool actions, checkpoints, failures
metrics.json             raw per-episode and aggregate metrics with provenance
policy/                  checkpoints, normalization, algorithm metadata
telemetry/               selected signals with units, timestamps, sampling rate
frames/                  requested image stream or a link to encoded video
artifacts/               report, charts, tables, candidate model, videos
reproduce.py             a standalone deterministic or best-effort rerun
```

Write media while simulation advances by subscribing a recorder to engine frame/state events; rendering is an observer, not a separate simulation implementation. Keep high-rate telemetry in a columnar format, with JSON manifests and event summaries. Large traces must stream/chunk rather than accumulate in RAM. Every metric references a raw signal, aggregation operation, and unit. Preserve failed and partial attempts.

### 3.6 Environment and engine plugins

Do not flatten all environments to one lowest-common-denominator API. Keep engine-native semantics and make adapters explicit:

- **Single-agent:** Gymnasium-shaped `reset(seed, options)` / `step -> observation, reward, terminated, truncated, info`; typed observation/action spaces; `render`/recording capability. Keep termination separate from time-limit truncation because RL bootstrapping depends on it.[^gymnasium]
- **Simultaneous multi-agent:** PettingZoo Parallel-compatible dictionaries and per-agent spaces.
- **Turn-based multi-agent:** PettingZoo AEC-compatible cycle/agent iterator, preserving turns and per-agent termination. Do not fake turn-based games as simultaneous steps.[^pettingzoo]
- **RLlib:** optional adapter for policy mapping, parameter sharing, and mixed learned/fixed policies. Its policy mapping model supports many entities sharing a smaller number of policies.[^rllib]
- **MuJoCo:** first-class adapter for the design’s MJCF world; engine-specific config, overlays, actuators, sensors, reset, stepping, diagnostics, offscreen RGB, and model validation. MuJoCo has direct Python bindings and both classic and Filament rendering paths; headless rendering should be an engine capability rather than hard-coded into the RL trainer.[^mujoco][^rendering]
- **Other domains:** separate plugins, e.g. traffic, hydrology, epidemiology, biomechanics, or GPU robotics. A plugin must identify its units, assumptions, and validity boundary. Isaac Lab is a potential optional robotics backend because it provides modular robot-learning workflows, multiple physics/render backends, GPU simulation, and ready-made robot tasks; its hardware/dependency profile makes it a separate install/worker, not a mandatory dependency.[^isaac]

An engine adapter exposes a native environment factory, supported tasks, artifact hooks, and a conformance report. A task adds domain-specific observation/action mapping, reward/metrics, success/termination rules, and validation. Keep the project’s base world separate from task overlays.

### 3.7 RL training and evaluation

Define a backend-neutral `RLTask` API that validates the environment and creates an algorithm-specific trainer. The API describes a task and reports actual algorithm support; it must not claim every algorithm works on every space. SB3’s own table is a useful example of why: algorithm support differs across Box/Discrete/MultiDiscrete/MultiBinary action spaces, and some algorithms are in separate contrib/JAX projects.[^sb3]

Initial backend strategy:

1. Keep tabular Q-learning as a tiny dependency-free baseline for finite state/action tasks.
2. Make SB3 the first standard single-agent deep-RL backend: select PPO/A2C for broad baseline coverage; DQN for discrete action tasks; SAC/TD3/DDPG for supported continuous control. Add compatibility validation and do not silently rewrite an algorithm choice.
3. Add vectorized environment execution and correct autoreset/final-observation handling; Gymnasium vector environments batch transitions and have multiple autoreset modes that directly affect training targets.[^vector]
4. Add callbacks for progress, periodic evaluation, best checkpoint selection, early stopping, and resumable checkpoints. Keep training and evaluation environments/seeds distinct. SB3 callbacks provide a proven integration point for monitoring, saving, and model evaluation.[^callbacks]
5. Add RLlib as an optional multi-agent/distributed trainer after a working PettingZoo path exists. Avoid making Ray a mandatory install for small projects.
6. Add offline RL, imitation, recurrent policies, evolutionary methods, and custom trainer plugins based on real user tasks. Each must have an availability descriptor and benchmarks.

Training output includes curves with uncertainty, final checkpoint selection rule, per-seed evaluation, success and failure reasons, constraint violations, compute/time, and the policy artifact. Report more than one point estimate: RL results vary by seed. Use multiple training seeds, held-out test seeds, interval estimates, and robust aggregates such as IQM/stratified bootstrap when comparing methods.[^drl][^rliable]

### 3.8 Agentic simulation runtime

Keep policy decision-making separate from environment stepping. An agent receives an observation and a typed decision context; it returns an environment action or an explicitly requested simulation-tool call. The runtime applies policies against the same documented pre-step snapshot for simultaneous systems, validates all actions before advancing, then records the resulting transition.

Provide:

- model-provider adapters (including the existing `ai.Agent` integration) behind a provider-neutral request/response contract;
- Python tool adapters and MCP tool discovery/calls from the same capability registry;
- separate budgets for model turns, tool calls, latency, tokens/cost where available, and simulation steps;
- per-episode/session budget reset semantics, timeout/retry behavior, cancellation, and typed errors;
- action/schema validation and action masking where the environment supports it;
- explicit policy roster and policy-to-agent mapping, including rule, scripted, LLM, learned, and mixed populations;
- audit trace of model/provider/version, prompt-template hash, observations or their redacted hashes, tool schemas and calls, outputs/actions, retry/errors, and timing. Do not record private hidden chain-of-thought as required evidence;
- fixed response/model stubs and deterministic test providers for testing the orchestration without live API calls;
- optional human approval for external side effects. The agent may act freely inside a locked simulation within its granted capabilities, but cannot silently reach outside the project.

Evaluate agents as interactive systems over multiple tasks, not solely as final-text answers. Track task success, tool correctness, invalid calls, step count, latency, cost, robustness to observation perturbation, and artifact correctness. AgentBench’s multi-environment interactive evaluation is one useful precedent for testing more than one narrow task.[^agentbench] The OpenAI Agents SDK’s tracing and guardrail concepts are useful integration references, but should not be a required runtime dependency.[^agents]

### 3.9 Search, design optimization, and inverse problems

Expose a separate optimizer interface that consumes a candidate schema, constraints, objective metrics, and an evaluator callback. Start with random/LHS baselines, then add CMA-ES and Bayesian optimization/surrogates. Keep search seeds and final validation seeds disjoint. Track every attempted candidate (including failed/invalid) so the best candidate can be reproduced.

The generic optimizer can support design search, evolutionary controllers, and parameter fitting, but it cannot choose meaningful parameter bounds or validate domain assumptions on its own. Example 6 (inverse epidemic fit) is explicitly deferred by the current `design.md` validator; implement it as a separate inverse problem mode once the relevant simulator, identifiability checks, and uncertainty reporting exist.

## 4. Mapping the ten `design.md` examples to real capabilities

| Example | Required capability | Honest target boundary |
| --- | --- | --- |
| Egg protection/drop | MJCF overlay generation, contact simulation, candidate search, cost model, video and telemetry | Good first end-to-end physical experiment, if object/material/contact parameters are stated and checked. |
| Creature survival under extreme pressure | Procedural body model + biology/environment model + evolution/search | Not “biology in MuJoCo.” Requires a specific physiological model and declared survival rules. |
| Building under earthquake | Structural dynamics backend + measured input motion + drift/failure metrics + candidate comparison | Rigid-body boxes in MuJoCo are not automatically a validated civil-structural model. Add/validate a structural solver before making engineering claims. |
| Flood protection | Hydrology/hydraulics backend + terrain/inflow/boundary data + levee/drainage search | The catalog’s “shallow-water proxy” must have actual solver source and verification tests before it appears available. |
| Domino chain | MuJoCo contact task + placement parameters + repeated seeds + event detection | In the first-party MuJoCo physical domain. |
| Fit infection rate to outbreak | SIR/SEIR solver + observation likelihood + identifiability/uncertainty report | Inverse task; current v1 validator defers `fit`, so do not surface as executable yet. |
| Society under alternate rules | Agent-based engine + rule/policy populations + LLM budget + aggregate metrics + repeated trials | Model-dependent scenario exploration, not causal evidence about real societies. |
| City traffic comparison | Traffic-network engine such as a dedicated traffic simulator, or a clearly labeled small proxy | Use a traffic backend when road/lane/signal fidelity matters; an agent grid is not equivalent. |
| Human physiological response on planets | Validated physiology model + environmental conditions + uncertainty handling | No general body simulator is in the current package; do not imply this can be derived from MJCF. |
| Rugged-terrain locomotion | Actual articulated robot asset, physical terrain, continuous sensors/actuators, deep RL, checkpointed training, offscreen recording | First robotics vertical. Replace the current finite-state biped proxy with MuJoCo, then consider Isaac Lab for GPU-scale training. |

This map makes “complete” measurable: each example moves from **planned** to **available** only when its engine, task, metrics, fidelity note, and reproducibility checks exist.

## 5. Delivery and review gates

The reviewer in `world.py` should be a second line of evidence checking, not the only correctness mechanism. Before an experiment can be delivered, run these deterministic gates:

1. **Plan gate:** contract schema, metric definitions, units, seed separation, resource budget, requested artifacts, and supported capability all validate.
2. **World gate:** MJCF and assets compile; IDs exist; overlay does not modify base; action/observation/reward maps validate; model validity note is present.
3. **Smoke gate:** short seeded episode passes environment checks; outputs are finite and in declared spaces; recorder can capture state/frame.
4. **Execution gate:** all attempted runs, failures, seeds, checkpoints, and resource use are in the ledger.
5. **Evaluation gate:** selection used only search/training data; final score uses held-out seeds and named baseline(s); uncertainty and failure cases are reported.
6. **Artifact gate:** generated media/data/report names match the contract; all reported numbers trace to run bundle metrics; rerun artifact points to exact config and source.
7. **Independent review:** compare the deliverable bundle to the frozen spec; return blocker/major/minor findings tied to acceptance criteria and evidence paths. A model can explain results, but deterministic checks calculate metrics and verify numbers.

## 6. Prioritized implementation roadmap

Each phase has a reviewable exit gate. Do not start the next phase by adding more prose to `tools/CATALOG.md`; add working registered capability, conformance evidence, and an end-to-end example.

### Phase 0 — Establish one truthful system

- Inventory source files, imports, dependencies, and actual runnable modules.
- Mark every catalog row `available`, `optional`, `experimental`, `planned`, or `unsupported`, with a link to its implementation and verification evidence.
- Repair or clearly quarantine the broken top-level imports (`world.py` references absent project/review/shape/kernel modules in this checkout); reconcile the experiment validator with the intended modes.
- Decide package layout and supported Python versions; remove stale duplicated sandbox/tool descriptions.

**Exit:** fresh installation can import the documented public package; catalog generated from registrations; all example claims map to runnable code or are labeled planned.

### Phase 1 — Contracts, world ownership, and reproducible run records

- Define versioned `Project`, `World`, `ExperimentSpec`, `RunSpec`, `RunHandle`, `CapabilityManifest`, `MetricSpec`, `ArtifactRef`, and `EvaluationPlan` types.
- Compile `experiment.md` into a locked typed spec, hash it, and reject changed-after-approval plans.
- Introduce structured run IDs, append-only attempt ledger, stable event schema, config/environment hashes, named seed derivation, and bundle manifests.
- Keep one world per project; implement explicit world import/validation before model generation automation.

**Exit:** a simple deterministic grid task can run from a project through design, validation, execution, evaluation, review, and bundle delivery; rerunning the manifest reproduces all discrete outputs.

### Phase 2 — Capability registry and trustworthy tool access

- Register environment, trainer, search, artifact, and provider capabilities in code with status, dependencies, schemas, limits, fidelity, and validation.
- Generate `tools/CATALOG.md`, planning summaries, JSON Schema tools, and MCP listings from those registrations.
- Add capability planning/validation errors with actionable fixes and an API to inspect what the local install can execute.
- Add project-path sandboxing and then isolated worker execution for generated code; resource/network policy and cancel/resume.

**Exit:** an agent can discover installed capabilities, author a valid plan, run only granted actions, and cannot call a described-but-missing tool.

### Phase 3 — First-class MuJoCo experiments and media

- Adapt project `world.xml` to loaded MuJoCo model/data plus named experiment overlays; expose explicit task observation/action/reward/termination contracts.
- Add model compilation checks, sensor/actuator discovery, reset randomization, diagnostics, and physical validity statements.
- Implement streaming telemetry and offscreen render integration that consumes the same MuJoCo state used by training.
- Deliver MP4, state/sensor tables, plots, candidate MJCF, summary, and reproduction bundle through the existing artifact design where feasible.

**Exit:** the egg-drop and domino examples run repeatedly from a locked spec and deliver numerically traced reports/videos; invalid models fail before batch execution.

### Phase 4 — Reliable single-agent RL

- Make Gymnasium the maintained single-agent interoperability boundary; preserve `terminated`/`truncated`, seeded reset, spaces, and render/record capabilities.
- Harden SB3 API: validate algorithm-space compatibility, VecEnv/autoreset semantics, evaluation callbacks, checkpoint/resume, normalization artifacts, and resource configuration.
- Keep tabular Q as a baseline; remove the finite-state biped as the only robotics evidence and add a real continuous-control biped task.
- Separate training seeds from validation seeds and selection; compute run-level and cross-seed statistics with uncertainty.

**Exit:** CartPole/continuous navigation are automated smoke baselines; a MuJoCo biped trains with PPO (and a continuous-control baseline such as SAC/TD3 where supported), saves best checkpoint, passes an independent evaluation, and renders that checkpoint.

### Phase 5 — Agentic and multi-agent execution

- Introduce an async provider adapter while preserving the existing Python callback interface; add deterministic scripted-model tests.
- Define episode/session budget lifecycle and record token/cost/latency/errors where provider APIs expose them.
- Support policy rosters mixing rule, LLM, learned, and random baselines; preserve simultaneous vs turn-based semantics.
- Add PettingZoo Parallel and AEC conformance adapters; add RLlib integration as an optional training backend for policy sharing/self-play.
- Expose project-scoped MCP tools and live capability discovery; keep simulation tools separate from external side-effect tools.

**Exit:** one multi-agent task runs identical world seeds with rule/LLM/learned mixtures, is replayable from its trace subject to recorded model nondeterminism, respects budgets, and exports a task-based evaluation report.

### Phase 6 — Search, domain packs, and breadth

- Add reproducible candidate generation, constraints, optimization methods, surrogate uncertainty, Pareto reports, and held-out verification.
- Create domain packs one at a time from real design.md demand: first rigid-body mechanics, then traffic/flood/epidemiology/structural/etc only with dedicated engine/task validation.
- Offer Isaac Lab or other GPU simulators as separate optional/remote plugins when users need their specific assets/throughput; never install heavy engines for the default Python package.
- Add inverse/evolution modes only when each has an evaluator and uncertainty/identifiability gate.

**Exit:** each domain pack has a working tutorial, backend installation guide, benchmark/validation set, truthful fidelity limits, and capability manifest. No universal “all domains supported” label.

## 7. First implementation slice

The next coding milestone should be **Phase 0 + Phase 1**, not more demonstrations:

1. Make the documented public package importable from a clean environment and settle one canonical home for the runner and types.
2. Make the capability registry authoritative; reconcile `tools/CATALOG.md` and the `experiment.md` validator with what code can execute today.
3. Compile `experiment.md` to a frozen `ExperimentSpec` with typed modes/method/metrics/seeds/artifacts and useful compatibility diagnostics.
4. Create one end-to-end run bundle and append-only ledger from the existing navigation or MuJoCo CartPole environment.
5. Add conformance/contract checks for environment API, seed determinism, model compatibility, artifact lineage, and replay.
6. Only after that, wire a real MuJoCo robot training run and full video/telemetry output into the top-level `World` workflow.

That order prevents a polished task example from being mistaken for a complete library and gives the agent a reliable substrate before granting it a wider tool surface.

## 8. Research basis and design consequences

- Gymnasium’s environment API explicitly separates terminal MDP termination from external truncation, and its vector APIs batch transitions with multiple autoreset modes. The platform should use those semantics rather than inventing a subtly incompatible deep-RL API.[^gymnasium][^vector]
- PettingZoo provides distinct Parallel and AEC semantics; RLlib supports agent-to-policy mapping and mixed multi-agent policies. Keep those distinctions instead of forcing every environment into the current “all live agents act simultaneously” runner.[^pettingzoo][^rllib]
- SB3 exposes different action-space compatibility by algorithm and gives callbacks for progress/checkpoint/evaluation. Our trainer should query this compatibility rather than advertise one universal `algorithm` list.[^sb3][^callbacks]
- MuJoCo is a general-purpose contact/articulated-system simulator with MJCF and Python bindings/rendering; the existing world format makes it the natural first engine, but domain-specific claims still require validation.[^mujoco][^rendering]
- Isaac Lab’s current docs describe multi-backend robotics, GPU simulation, rendering, and task libraries. This supports a plugin/worker boundary for an optional specialized robotics backend rather than forcing it into the default install.[^isaac]
- MCP standardizes discoverable tools and schemas, while the spec still expects clear user visibility and permission handling. Generate MCP exposure from the same capability registry and enforce authorization in our runtime.[^mcp]
- Deep RL results vary with seeds and methodology; RLiable recommends uncertainty-aware aggregation such as stratified bootstrap intervals and IQM. The output bundle must contain distributions and confidence, not only a best rollout or one success percentage.[^drl][^rliable]
- AgentBench evaluates agents across interactive environments; OpenAI Agents SDK documents tracing and guardrail patterns. Use these as references for broad agentic evaluation and observability while keeping the library’s core provider-neutral.[^agentbench][^agents]

[^gymnasium]: [Gymnasium Env API](https://gymnasium.farama.org/api/env/)
[^vector]: [Gymnasium Vector Environments](https://gymnasium.farama.org/api/vector/)
[^pettingzoo]: [PettingZoo Parallel API](https://pettingzoo.farama.org/main/api/parallel/)
[^rllib]: [Ray RLlib Multi-Agent Environments](https://docs.ray.io/en/latest/rllib/multi-agent-envs.html)
[^sb3]: [Stable-Baselines3 Algorithm Compatibility](https://stable-baselines3.readthedocs.io/en/master/guide/algos.html)
[^callbacks]: [Stable-Baselines3 Callbacks](https://stable-baselines3.readthedocs.io/en/master/guide/callbacks.html)
[^mujoco]: [MuJoCo Documentation](https://mujoco.readthedocs.io/en/stable/index.html)
[^rendering]: [MuJoCo Rendering](https://mujoco.readthedocs.io/en/latest/programming/rendering.html)
[^isaac]: [Isaac Lab Documentation](https://isaac-sim.github.io/IsaacLab/main/index.html)
[^mcp]: [Model Context Protocol: Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
[^drl]: [Henderson et al., “Deep Reinforcement Learning that Matters”](https://arxiv.org/abs/1709.06560)
[^rliable]: [Agarwal et al., “Deep Reinforcement Learning at the Edge of the Statistical Precipice”](https://papers.neurips.cc/paper_files/paper/2021/file/f514cec81cb148559cf475e7426eed5e-Paper.pdf)
[^agentbench]: [Liu et al., “AgentBench: Evaluating LLMs as Agents”](https://arxiv.org/abs/2308.03688)
[^agents]: [OpenAI Agents SDK: Tracing](https://openai.github.io/openai-agents-python/tracing/) and [Guardrails](https://openai.github.io/openai-agents-python/guardrails/)
