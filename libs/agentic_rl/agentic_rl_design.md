# Agentic Simulation and Reinforcement Learning Design

**Status:** Proposed architecture and delivery plan  
**Scope:** Headless o5 Shape Preview core library  
**Starting point:** Existing `World` / `Project` / `Experiment` API, `experiment.md` contract, Worker/Reviewer prompts, MuJoCo helpers, and run ledger.

## 1. Executive decision

Add agentic simulation and reinforcement learning as explicit evaluator capabilities that plug into the existing experiment pipeline. Do not make a single broad “agent” feature that mixes tool-using LLMs, simulated people, and learned controllers.

Use three separate concepts:

1. **Workflow agents** are the current Designer, Worker, and Reviewer. They plan, implement, and inspect an experiment.
2. **World agents** are entities inside a simulation. Their behavior can be deterministic rules, a policy, or an LLM decision policy.
3. **RL policies** are learned functions that map observations to actions. They are trained in an environment, then evaluated as immutable candidate artifacts.

The proposed first implementation is:

- Define one internal `EpisodeEnv` contract. Adapt it to Gymnasium for single-agent RL and PettingZoo for multi-agent work.
- Use MuJoCo as the first physical episode backend. Build each episode from an immutable base world plus experiment overlays.
- Use Stable-Baselines3 (SB3) as an optional first training backend for single-agent RL. Keep it behind a small trainer interface so the core API does not depend on SB3.
- Build deterministic rule-based world agents before enabling LLM-driven world agents. Add LLM policies only for high-level, bounded decisions at explicit intervals or events.
- Track training and evaluation as budgeted runs in the existing ledger. Treat the trained policy, its configuration, and its evidence as experiment deliverables.
- Start with single-agent RL and rule-based multi-agent simulation. Add multi-agent RL after the single-agent lifecycle is sound.

This is a foundation for supported tasks, not a claim that any arbitrary natural-language request can become a scientifically valid simulator. The capability catalog must be honest about which domains are native, proxy, experimental, or unsupported.

## 2. What “agentic” means here

The word “agent” currently covers several distinct jobs. Keep them separate in code, prompts, saved data, and user-facing language.

| Concept | Example | Runs when | Output |
|---|---|---|---|
| Workflow agent | Worker writes `simulation.py` and deliverables | Experiment authoring/review | Files and tool calls |
| Rule-based world agent | A driver follows a route-choice rule | Simulation ticks | Validated action |
| LLM world agent | A village household chooses whether to evacuate | Scheduled decisions or events | Schema-validated action plus rationale/evidence record |
| RL policy | A robot controller learned with PPO | Every policy step | Bounded action vector |

Workflow agents can use developer tools. World agents must not inherit those tools. A simulated character’s allowed actions should be limited to an experiment-defined action schema; it must not be able to run shell commands, edit the project, or call arbitrary tools.

### Why LLM decisions must not run at physics frequency

Physics may advance at hundreds or thousands of steps per second. LLM requests are slower, can fail, and may return different outputs for equivalent prompts. Calling an LLM from each `mj_step` would stall the simulator and make replay and training impractical. An LLM policy should instead make a decision at an explicit, relatively slow interval or at named events. The simulator records the state snapshot, request, response, validation result, and chosen action, then continues stepping deterministically between decisions.

For RL, the action repeat or control interval is likewise explicit: one policy action can be held over multiple physics steps. Physics timestep and policy timestep are separate configuration values.

## 3. Fit with the existing architecture

Keep the existing user-facing flow:

```text
World / project
      │
      ├── immutable world.xml + reusable world assets
      │
      └── experiment(prompt, references)
               │
               ├── Designer → experiment.md contract
               ├── Worker → evaluator + training/simulation + deliverables
               ├── run ledger → train, search, validation, stress episodes
               └── Reviewer → contract/evidence audit → revision loop
```

Add a small simulation and training layer below the Worker. It should be callable from an experiment evaluator and should not replace the contract, run ledger, or artifact toolkit.

```text
kernel/
  agents/
    protocol.py           # WorldAgent, Policy, action and observation contracts
    rules.py              # Deterministic rule policies and policy composition
    llm.py                 # Optional bounded LLM policy adapter
    scheduler.py           # Decision events, intervals, and action resolution
  environments/
    base.py                # EpisodeEnv and EpisodeResult
    gymnasium.py           # Single-agent Gymnasium adapter
    mujoco.py              # Episode reset, overlay build, physics/control stepping
    multiagent.py          # Multi-agent adapter; PettingZoo-compatible later
  rl/
    trainer.py             # Trainer interface and SB3 backend
    evaluation.py          # Baseline, held-out, stress, and policy comparison
    artifacts.py           # Policy artifact manifest and persistence
  execution.py             # Existing orchestration; extend for experiment-wide budgets
  run.py                   # Existing evidence ledger; extend episode/policy metadata
```

These are proposed boundaries, not a mandate to add a file for every box. Keep the public API small and the implementation modular only where responsibilities differ.

### One environment contract; framework adapters at the edges

An internal environment should expose the lifecycle o5 Shape needs without requiring every component to import Gymnasium or SB3:

```python
class EpisodeEnv(Protocol):
    def reset(self, *, seed: int, options: dict | None = None) -> Observation: ...
    def observe(self, agent_id: str | None = None) -> Observation: ...
    def step(self, actions: Action | dict[str, Action]) -> StepResult: ...
    def close(self) -> None: ...
```

`StepResult` should include observations, reward components, terminated/truncated state, events, and diagnostics. The Gymnasium adapter maps this to Gymnasium’s `reset() -> (observation, info)` and `step() -> (observation, reward, terminated, truncated, info)` contract. Keep `terminated` distinct from `truncated`: task success/failure is different from a time limit, and RL bootstrapping depends on that distinction. [Gymnasium Env API](https://gymnasium.farama.org/api/env/)

For multi-agent environments, use a dictionary keyed by stable agent IDs. When all active agents act together, expose a PettingZoo Parallel adapter. Add an AEC adapter only for genuinely sequential turn-taking. PettingZoo documents these as different interaction models, not interchangeable naming conventions. [PettingZoo Parallel API](https://pettingzoo.farama.org/api/parallel/), [PettingZoo AEC API](https://pettingzoo.farama.org/main/api/aec/)

## 4. Environment and policy contracts

### Episode environment

Every episode gets a fresh, reproducible state. For MuJoCo episodes:

1. Load the base `world.xml` into a new `MjSpec`.
2. Apply declared overlays and scenario parameters; do not write experiment objects into `world.xml`.
3. Compile a model for that worker/episode and create new `MjData`.
4. Reset from the supplied episode seed and record the seed, scenario, world hash, and overlay hash.
5. On each policy step, validate and map actions to actuator controls; advance the configured number of physics frames; collect observations and reward components.
6. Stop with a structured terminal reason, record final state/evidence, close resources.

MuJoCo’s Python bindings expose low-level model/data structures that are modified in place during stepping. Copy values when recording observations or traces. A compiled model should not be mutated or shared across concurrent episodes unless the implementation explicitly guarantees safe independent data. [MuJoCo Python API](https://mujoco.readthedocs.io/en/stable/python.html)

Keep these clocks separate:

- `physics_timestep_s`: integrator timestep, for example 0.001 s.
- `control_repeat`: physics steps per policy action.
- `policy_timestep_s`: resulting decision interval.
- `episode_time_limit_s`: environment truncation limit.

### Observation and action spaces

Every task declares versioned observation and action schemas. Initial v1 support should prefer low-dimensional numeric observations and bounded discrete or continuous actions. Provide named body/site state and selected sensors as first-class observation inputs. Do not make rendered pixels the default: vision policies add substantial compute, data, and validation requirements.

For continuous actions, normalize policy outputs to `[-1, 1]` and map them through explicit actuator-specific limits. For discrete actions, list each legal action and define invalid-action behavior. Record clipping, safety projection, or rejected actions as evidence; never silently alter commands.

### Reward and objective definition

The experiment contract must define the reward formula and all terms before training. Record each reward component separately alongside the total. Distinguish:

- **Training reward**, which shapes learning.
- **Acceptance metrics**, which answer the user’s question.
- **Safety constraints**, which can invalidate an episode or policy.

Do not let the final recommendation depend only on reward. The Reviewer should compare independent physical/task metrics and inspect trajectories for reward exploits. A reward is a training signal, not proof of success.

## 5. RL training architecture

### Framework choice

Use Gymnasium as the single-agent interoperability boundary. Put SB3 in an optional `rl` dependency extra, not in the minimal core runtime. SB3 offers common on-policy and off-policy algorithms, vectorized environments, evaluation helpers, and an environment checker. Its own guidance emphasizes checking custom environments, separate evaluation episodes, multiple seeds, and the fact that results are not guaranteed to reproduce across versions or platforms. [SB3 custom environment guidance](https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html), [SB3 algorithms and reproducibility](https://stable-baselines3.readthedocs.io/en/master/guide/algos.html), [SB3 vectorized environments](https://stable-baselines3.readthedocs.io/en/v2.7.1/guide/vec_envs.html)

Initial algorithm policy:

- Start with **PPO** for the first working continuous-control and vectorized MuJoCo path.
- Add **DQN** only for tasks with discrete actions where its sample-efficiency tradeoff is useful.
- Add **SAC/TD3** when single-process continuous control needs better sample efficiency and the environment/reward has been validated.
- Do not present algorithm selection as automatic magic. The contract declares the algorithm or a constrained candidate set; the catalog explains supported action spaces and caveats.

This recommendation is intentionally conservative. Algorithms and libraries change; pin compatible versions in the optional dependency extra and record them in every policy manifest.

### Trainer interface

Keep trainer implementation behind a narrow interface:

```python
class Trainer(Protocol):
    def train(self, env_factory, config, *, seed, callbacks, job) -> TrainingResult: ...
    def load_policy(self, artifact_path) -> Policy: ...
```

`TrainingResult` contains the policy artifact path, training summary, checkpoints, logs, stop reason, and provenance. A first `SB3Trainer` owns algorithm construction, callbacks/checkpointing, environment vectorization, and saving. Workers interact through public tools, not by duplicating trainer loops in arbitrary generated scripts.

### Vectorization and process model

Training may run multiple independent environments. Start with in-process sequential vectorization for smoke/low-cost workloads, then enable subprocess workers for expensive MuJoCo rollout collection. Each worker constructs its own environment/model/data from serialized inputs. On Windows, multiprocessing uses spawn-like behavior and requires import-safe entry points; job startup, cancellation, errors, and cleanup must be managed by the job runner. Do not launch one renderer per training environment.

Keep rendering disabled during training. Render a small set of evaluation episodes after training. The existing video/image artifact tools can present those traces; training rollouts should not produce full video by default.

### Policy artifact format

Save a policy directory or archive with:

```text
policy.zip                    # backend-specific weights
policy.json                  # stable o5 Shape manifest
normalization.json           # if input/output normalization was fitted
training_summary.json
```

The manifest records at minimum:

- policy id, format version, algorithm, and backend version;
- observation/action schema IDs and versions;
- world hash, experiment-contract hash, evaluator/code hash, and overlay-builder version;
- normalized training configuration, seed set, environment steps, episode count, and stop reason;
- dependency versions, device type, and normalization state;
- supported operating range and known limitations.

A saved policy is an experiment output, not an opaque winner. `rerun.py` or the app’s public API must be able to load it and reproduce the documented evaluation protocol. State that cross-platform bitwise reproduction is not promised; preserve enough metadata for an auditable rerun on the same supported stack.

## 6. World-agent architecture

### Deterministic agent first

Create a `WorldAgent` interface that receives a typed observation and returns a schema-validated action. The first implementations should be:

- `RulePolicy`: deterministic rules, finite-state policies, and simple heuristics;
- `PolicyAdapter`: an RL policy loaded from a saved artifact;
- `LLMPolicy`: optional later adapter for high-level decisions.

World agents do not own physics state. They receive an observation snapshot; an action resolver applies actions in a defined order and advances the environment. For simultaneous decisions, collect every active agent’s action from the same pre-step state, validate the full action set, then advance once. This avoids order-dependent behavior caused by updating the world after each agent’s turn.

### LLM policy boundary

An LLM policy gets only:

- a bounded observation payload;
- a fixed system instruction tied to a version/hash;
- a small action schema and legal-value list;
- an optional short memory/state object maintained by the environment.

It returns structured action JSON. Validate the schema, ranges, agent ID, and preconditions before applying it. Record the exact observation hash, prompt/template version, provider/model identifier, response, parsed action, latency, retry/fallback decision, and any invalid output. Do not let the LLM adapter call the Worker’s file, shell, web, or Python tools.

LLM decisions are stochastic and externally dependent. If a model call times out or returns invalid output, use only the fallback specified in the contract (for example: pause episode, use declared safe action, or mark the run failed). Never silently substitute a different policy. To replay an episode, replay the recorded action trace; do not assume that calling the same model again reproduces the same response.

LLM decisions have their own `max_model_calls`, `max_decision_latency_s`, and wall-clock budget. These are separate from physical episode counts and RL timesteps. User-facing reports should identify LLM-controlled behavior as a proxy/LLM component rather than native physics.

### Multi-agent support

The environment core should support multiple entities, but v1 public tooling should first support deterministic rule agents and mixed populations (rule policies plus one learned policy). Add PettingZoo adapters when there is a concrete turn-taking or simultaneous-action use case. PettingZoo’s `parallel_api_test` and seed tests are suitable adapter-compliance checks for a Parallel environment. [PettingZoo environment tests](https://pettingzoo.farama.org/content/environment_tests/)

Do not add multi-agent RL algorithms until there are benchmarks demonstrating population scale, training stability, evaluation protocol, and resource needs. Adding a `PettingZoo` adapter is not equivalent to adding a validated multi-agent learner.

## 7. Experiment contract additions

Extend `experiment.md` with optional machine-readable blocks. Keep prose authoritative for assumptions and caveats; the blocks provide the executable values. Example shape:

```yaml
agent_task
kind: rl_control                # rl_control | agent_simulation | mixed
environment: mujoco_episode
world_hash: required-at-preflight
observation_schema: walker_obs_v1
action_schema: walker_action_v1
physics_timestep_s: 0.001
control_repeat: 20
episode_time_limit_s: 10
```

```yaml
rl_training
algorithm: PPO
total_timesteps: 500000
num_envs: 4
training_seeds: [11, 12, 13]
validation_seeds: [101, 102, 103, 104, 105]
validation_scenarios: [nominal, rough_terrain, slope_10deg]
checkpoint_interval_steps: 50000
```

```yaml
agent_population
agents:
  - id: driver_1
    policy: rule:yield_at_intersection_v1
  - id: driver_2
    policy: llm:traffic_choice_v1
    decision_interval_ticks: 20
    max_model_calls: 50
    invalid_action: fail_episode
```

```yaml
reward
total: "goal_reached * 1.0 - collision * 10.0 - energy_j * 0.001"
reported_terms: [goal_reached, collision, energy_j]
```

```yaml
acceptance
metrics:
  - id: m_success_rate
    op: ">="
    value: 0.8
  - id: m_collision_rate
    op: "<="
    value: 0.01
```

The actual parser must reject incomplete or malformed task blocks before the Worker starts. It must validate that training, validation, and stress scenario/seed sets are explicit and non-overlapping where required. `total_timesteps`, episode limits, process count, model calls, and wall time must all be budgeted and enforced for the whole experiment, not reset on each tool call.

Keep the existing standard blocks (`modes`, `components`, `answer_rule`, `budget`, `seeds`, `deliverables`). Add only the new blocks required to describe a trainable environment. Preserve a plain physics experiment with no agent block.

## 8. Pipeline and tools

### Designer tools

- `get_capability_catalog()` returns only installed/implemented capabilities and marks each `native`, `proxy`, `experimental`, or `unsupported`.
- `describe_capability(id)` supplies exact inputs, valid ranges, restrictions, and output types.
- `validate_experiment_design()` validates the contract, including agent/reward/observation/action schemas, budgets, supported algorithm/backend combinations, and seed splits.

The Designer must not receive a catalog entry for a backend the Worker cannot execute.

### Worker tools

- `inspect_environment()` reports world hash, sites/bodies, actuator/sensor names, available observation sources, and environment compatibility.
- `validate_environment()` creates one seeded episode, checks reset/step shapes/ranges and finite values, then closes it.
- `start_training(config)` returns a job id and records the pinned config/hash.
- `get_training_status(job_id)` returns progress, current metrics, resource use, stop reason, and recent errors.
- `cancel_training(job_id)` safely stops and records the job.
- `evaluate_policy(policy_id, scenario_set, seeds)` records independent evaluation episodes.
- `compare_policies(policy_ids, scenario_set, seeds)` runs paired comparisons using matched seeds/scenarios.
- `read_episode_records(filters)` returns traceable ledger records.
- `inspect_policy(policy_id)` returns manifest, schema, metrics, and artifact paths.

Long training work must be jobs, not a long synchronous function call. Make start/status/cancel idempotent where practical. Enforce experiment-wide budgets in the job manager and ledger.

### Reviewer tools

Keep review read-only. Add tools to inspect the policy manifest, sample trajectory frames, check action-bound violations, inspect reward components, and recompute acceptance summaries from run records. The Reviewer should not infer a policy is good from its training return or a generated narrative.

### Capability catalog truth

Replace catalog claims about unimplemented solvers and recorders with an explicit status and owner/version. A capability should only be labeled `native` when there is an executable backend and a supported test/validation procedure. A hand-coded proxy must include its method, valid range, calibration evidence, and invalidation conditions. Domain systems absent from the repository should be marked `unsupported` or `planned` until implemented.

## 9. Evaluation, evidence, and review

RL and agentic runs need stricter evaluation than a one-off deterministic physics comparison:

1. **Environment compliance:** validate reset/step contracts, observation/action spaces, finite values, legal action handling, termination versus truncation, and seed behavior. Use Gymnasium/SB3 environment checkers for single-agent adapters and PettingZoo API/seed tests for multi-agent adapters.
2. **Baselines:** evaluate a random policy and a named simple heuristic where meaningful. Include a no-op or failure baseline for control tasks.
3. **Separate data:** training seeds/scenarios are distinct from model-selection validation and final held-out stress evaluation. Do not select and claim performance on the same evaluation set.
4. **Multiple independent training seeds:** report the distribution across separately trained policies, not only the best seed. RL results vary by seed and library/platform; SB3 explicitly cautions that complete reproducibility across platforms and framework versions is not guaranteed.
5. **Paired evaluation:** compare policies on matching held-out seeds and scenarios. Report success rates with confidence intervals, return distribution, task-specific metrics, safety violations, and failures.
6. **Exploit review:** inspect failed and high-scoring trajectories; look for reward hacking, invalid contacts, actuator saturation, out-of-bounds behaviors, physics instabilities, and policy dependence on hidden state.
7. **Generalization:** use declared perturbations in mass, friction, slopes, wind, spawn states, populations, or rules. State which ranges were tested and do not extrapolate beyond them.
8. **Traceability:** every reported metric maps to episode records and policy/config hashes. Record reward components even when the combined reward is optimized.
9. **LLM evidence:** report model/version, prompt hash, call count, invalid-output rate, fallback rate, latency, and replay status. A model-generated rationale is not independent evidence for the action’s correctness.

SB3’s guidance recommends evaluation in a separate test environment and multiple episodes; its documentation also cautions that results need not be bitwise reproducible across platforms or CPU/GPU. Use those limits in the report wording rather than claiming exact rerun equivalence. [SB3 RL tips](https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html), [SB3 reproducibility notes](https://stable-baselines3.readthedocs.io/en/master/guide/algos.html)

## 10. Security and resource isolation

Training and LLM decision execution must be bounded by explicit job limits. The existing tool path scoping is useful for correctness, but it is not an operating-system sandbox; generated Python and shell commands can execute with the host process’s permissions. Run long jobs in child processes for cancellation and recovery. Treat actual isolation from user files, credentials, and network as a separate platform capability (restricted OS identity, container, or equivalent), not as something a Python import filter can guarantee.

Keep provider credentials in the host-side LLM broker. Do not pass credentials into RL workers or generated experiment scripts. Apply request size, output token, timeout, retry, and concurrency limits to LLM policies. Log only what is needed to reproduce and audit decisions, with configurable redaction for sensitive user data.

## 11. Delivery plan

### Phase 0 — Capability and contract repair

- Fix the catalog so it reflects executable code and tool attachment per agent.
- Add a structured capability registry and make the Designer query it.
- Tighten contract validation and enforce budgets across all `run_evaluations` calls/jobs.
- Update prompts so they describe only tools and backends actually supplied to each role.

**Exit criteria:** the catalog has no phantom native backends; invalid agent contracts fail before execution; experiment-wide run/time budgets cannot be bypassed by splitting calls.

### Phase 1 — Reusable episode environment and deterministic baseline

- Introduce `EpisodeEnv`, `StepResult`, observation/action schemas, and seeded reset semantics.
- Build a MuJoCo episode adapter using a fresh spec/model/data per episode and the current overlay approach.
- Add a small deterministic control task and a rule policy to exercise the episode lifecycle and ledger without involving LLM calls.
- Add a Gymnasium adapter and environment checker in the optional RL development extra.

**Exit criteria:** repeated episodes with the same seed and pinned software yield consistent state/metrics on the same platform; separate seeds change configured randomness; terminated/truncated behavior and action limits are verified; traces and failures persist in the ledger.

### Phase 2 — Single-agent RL training

- Add optional `rl` dependency extra and `SB3Trainer` behind `Trainer` protocol.
- Start with PPO, continuous bounded actions, one to four vectorized environments, and a strict step/time budget.
- Add asynchronous training jobs with progress, checkpoint, cancel, and cleanup.
- Save policy artifact plus manifest and normalization/config data.

**Exit criteria:** train a controller on a compact MuJoCo task; evaluate it against random and heuristic baselines on held-out seeds; compare several training seeds; produce a rerunnable policy artifact and report with reward and non-reward metrics.

### Phase 3 — Evidence-first policy evaluation and deliverables

- Add paired policy evaluation and scenario perturbation suites.
- Extend run records with episode, policy, environment, schema, and provenance IDs.
- Add policy/trajectory/reward QA to reviewer tools and policy deliverable support to artifact workflows.
- Define an RL report template that separates training curves from evaluation results.

**Exit criteria:** a Reviewer can reproduce acceptance metrics from recorded evaluation episodes and detect policy/schema mismatch, safety violations, and missing held-out evaluation evidence.

### Phase 4 — Rule-based and LLM world agents

- Add simultaneous and turn-based agent scheduling, stable IDs, population configs, and action validation.
- Build one deterministic grid/traffic/social proxy task as an explicit proxy capability.
- Add `LLMPolicy` only for high-level decisions with bounded action schemas, call budgets, logged requests/responses, and explicit timeout/invalid-output behavior.
- Keep LLM tasks separate from physics-frequency control.

**Exit criteria:** deterministic rule populations replay from seeds; LLM-driven episodes can be replayed from the recorded action trace; schema-invalid or timed-out model calls follow the declared policy and are visible in reports.

### Phase 5 — Multi-agent RL, only after a concrete use case

- Add PettingZoo Parallel/AEC adapters based on whether the task is simultaneous or turn based.
- Run PettingZoo compliance/seed tests and add a simple known multi-agent benchmark.
- Evaluate population generalization, agent count scaling, and training variance before advertising multi-agent RL support.

**Exit criteria:** a supported multi-agent example has stable API compliance, documented algorithm constraints, held-out population/scenario evaluation, and a bounded resource profile.

## 12. Initial public API proposal

Keep the existing convenience entry point; experiment mode comes from the validated contract. Add lower-level public interfaces for users who want explicit control:

```python
world = World("walker_project", blend="terrain.blend")

# The experiment workflow designs the contract and dispatches training/evaluation.
experiment = world.experiment(
    "Train a controller to reach the marker across the rough terrain",
    references=["terrain_notes.pdf"],
)

# Re-run or inspect a saved policy independently of the agent workflow.
policy = world.load_policy(experiment, "artifacts/policies/walker_ppo")
evaluation = world.evaluate_policy(
    policy,
    scenarios="validation",
    seeds=[101, 102, 103, 104, 105],
)
```

The exact API can change during implementation, but the stable concepts should be world, experiment contract, environment, policy artifact, evaluation set, and run record. Avoid exposing SB3-specific classes in the long-term public API.

## 13. Explicit non-goals for the first release

- LLM decisions every physics frame.
- Arbitrary third-party Python “agent plugins” treated as safe because paths are scoped.
- Training from only one seed and reporting its best checkpoint as general performance.
- Claiming an RL policy is safe because average reward is high.
- Simulating floods, disease, traffic, or social systems as native physics without a domain solver and validity statement.
- Multi-agent RL before single-agent training, evaluation, provenance, and job control are reliable.
- Exact bitwise reproducibility across operating systems, dependency versions, or CPU/GPU.

## 14. Research references

- [Gymnasium environment API](https://gymnasium.farama.org/api/env/) — reset/step contract, seeding, and terminated/truncated semantics.
- [Gymnasium custom environment guide](https://gymnasium.farama.org/v1.0.0/introduction/create_custom_env/) — implementing a custom environment.
- [Stable-Baselines3 custom environment and evaluation guidance](https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html) — environment checking, separate evaluation, and evaluation practices.
- [Stable-Baselines3 algorithm support and reproducibility](https://stable-baselines3.readthedocs.io/en/master/guide/algos.html) — action-space tradeoffs and reproducibility limits.
- [Stable-Baselines3 vectorized environments](https://stable-baselines3.readthedocs.io/en/v2.7.1/guide/vec_envs.html) — independent parallel environments and subprocess considerations.
- [PettingZoo Parallel API](https://pettingzoo.farama.org/api/parallel/) and [AEC API](https://pettingzoo.farama.org/main/api/aec/) — simultaneous and turn-based multi-agent interfaces.
- [PettingZoo environment tests](https://pettingzoo.farama.org/content/environment_tests/) — API and seed-compliance testing.
- [MuJoCo Python API](https://mujoco.readthedocs.io/en/stable/python.html) — Python bindings, model/data behavior, and `MjSpec` support.

