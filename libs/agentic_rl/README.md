# o5 Shape Agentic + RL Sandbox

An isolated, importable Python prototype for exploring agent-driven simulations and reinforcement learning. It is deliberately separate from `world.py` and the production kernel while the API and capability boundaries are being evaluated.

This is a library, not a command-line application. Import it from a notebook, an IDE, or a Python script. Install the package from this folder with `pip install -e .`; the core multi-agent simulator, agentic tool loop, and tabular Q-learning example use only the Python standard library. Optional extras connect Gymnasium, Stable-Baselines3, MuJoCo, and PettingZoo.

The target architecture and phased plan for turning this sandbox into the reusable platform described by the root `design.md` are in [PLATFORM_DESIGN.md](PLATFORM_DESIGN.md).

## Quick start: a simulation with mixed policies

```python
from agentic_rl import Agent, GridEvacuation, LLMPolicy, RulePolicy, Simulation

def toward_exit(obs, context):
    # Return one legal action using the observation and per-decision context.
    ...

def model_decision(obs, context):
    # Call your model here and return a schema-valid action, e.g. {"action": "right"}.
    ...

simulation = Simulation(
    name="Village evacuation",
    environment=lambda: GridEvacuation(
        width=8, height=6,
        starts={"a": (0, 0), "b": (5, 0)},
        exit=(3, 7),
        walls={(2, 3), (3, 3), (4, 3)},
    ),
    agents=[
        Agent("a", RulePolicy(toward_exit), decision_interval=1),
        Agent("b", LLMPolicy(
            model_decision,
            allowed_actions=("up", "right", "down", "left", "wait"),
            max_calls=100,
        ), decision_interval=5),
    ],
)

batch = simulation.run_many(seeds=[10, 11, 12], max_steps=100)
print(batch.summary)
batch.save("outputs/village_evacuation.json")
```

`LLMPolicy` accepts a single-step callback. `AgenticPolicy` adds a bounded tool-call loop: the model callback receives declared JSON schemas and can request only registered Python tools before returning a final action. Each accepted decision records the observation hash, tool arguments and results, and final action. Invalid actions, unknown tools, oversized outputs, and exhausted budgets fail loudly. The host application owns the model provider and controls the Python functions it registers.

Callbacks and registered Python tools run in the host process. This package records and limits their tool-call protocol but does not provide operating-system process isolation; keep model callbacks trusted and register only tools that are appropriate for the simulation.

```python
from agentic_rl import AgenticPolicy, ToolSpec

agent = AgenticPolicy(
    callback=model_turn,  # (observation, context, tool_schemas, history) -> tool call or action
    tools=[ToolSpec(
        "distance_to_exit",
        "Measure Manhattan distance to the exit.",
        lambda args: abs(args["row"] - args["exit_row"]) + abs(args["col"] - args["exit_col"]),
        parameters={"type": "object", "properties": {
            "row": {"type": "integer"}, "col": {"type": "integer"},
            "exit_row": {"type": "integer"}, "exit_col": {"type": "integer"},
        }, "required": ["row", "col", "exit_row", "exit_col"], "additionalProperties": False},
    )],
    allowed_actions=("up", "right", "down", "left", "wait"),
    max_tool_calls=3,
)
```

## Quick start: train a discrete RL policy

```python
from agentic_rl import GridNavigation, RLTask

task = RLTask(
    "maze",
    lambda: GridNavigation(size=7, start=(0, 0), goal=(6, 6), walls={(1, 2), (2, 2)}),
)
trained = task.train(algorithm="q_learning", episodes=1500, seed=42)
evaluation = task.evaluate(trained.policy, seeds=[101, 102, 103, 104, 105])
print(evaluation.summary)
trained.policy.save("outputs/maze_policy.json")
```

The tabular learner is an offline baseline for finite discrete state/action spaces. It is not a substitute for neural RL on large or continuous tasks.

## Continuous control with PPO

Install the optional backend from this directory:

```text
pip install -e ".[rl]"
```

For MuJoCo worlds, install `pip install -e ".[physics,rl]"`. The cart-pole example demonstrates how to map a bounded policy action to an actuator and expose measured state as observations. For PettingZoo API interoperability, install `pip install -e ".[multiagent]"` and pass per-agent observation/action spaces to `to_pettingzoo_parallel`.

Then train a policy through the same `RLTask` interface:

```python
from agentic_rl import PointNavigation, RLTask

task = RLTask("point_navigation", lambda: PointNavigation())
trained = task.train(
    algorithm="PPO",
    total_timesteps=60_000,
    seed=7,
    trainer_config={"policy": "MlpPolicy", "device": "cpu"},
)
evaluation = task.evaluate(trained.policy, seeds=[201, 202, 203, 204, 205])
trained.policy.save("outputs/point_navigation_ppo")
```

`SB3Trainer` also accepts `A2C`, `DQN`, `SAC`, `TD3`, and `DDPG`. The algorithm must match the environment’s action space; invalid combinations are reported by the backend. For your own Gymnasium environments, return one from the `RLTask` factory. For custom single-agent environments, implement `reset(seed=...)`, `step(action) -> EpisodeResult`, and `close()`; add a `gymnasium()` adapter when using SB3.

## Reuse a trained policy as a simulated world agent

```python
from agentic_rl import Agent, LearnedPolicy, Simulation

simulation = Simulation(
    name="Learned pedestrian in a crowd",
    environment=lambda: my_multi_agent_environment(),
    agents=[Agent("person_1", LearnedPolicy(trained.policy))],
)
episode = simulation.run(seed=33, max_steps=500)
episode.save("outputs/learned_agent_episode.json")
```

Your multi-agent environment implements `reset(seed)`, simultaneous `step(actions) -> StepResult`, and `close()`. For independent replications, give `Simulation` a factory that creates a fresh environment.

## Included examples

- `examples/01_mixed_agent_evacuation.py`: two rule-controlled agents and one bounded callback policy; runs three seeds and saves complete traces.
- `examples/02_train_discrete_policy.py`: tabular Q-learning against an independent random baseline, held-out seeds, and a saved policy.
- `examples/03_continuous_sb3.py`: optional PPO training/evaluation on continuous point navigation.
- `examples/04_mujoco_cartpole.py`: optional continuous PPO control through MuJoCo and Gymnasium.
- `examples/05_agentic_tool_loop.py`: bounded agentic tool use with an offline model stand-in and a replayable grid episode.
- `examples/06_train_terrain_biped.py`: train a tabular biped controller on randomized rough courses and record a held-out rollout.

## Training video

[Watch the 30-second biped learning video](showcase/biped_learning_progress.mp4). It shows the reward curve, policy snapshots from training episode 0 through 6,000, and the final rollout over the same terrain layout. Each checkpoint is measured on 40 randomized course seeds that were not used for training. In this run, the untrained policy completed 0/40, the final policy 40/40, and a random policy 25/40. The course and robot dynamics are a small planar locomotion proxy, not a rigid-body physics simulation.

To regenerate the recording from an IDE, run `showcase/build_learning_video.py`. It trains the controller through `RLTask.train(..., progress_callback=..., progress_interval=...)`, saves the evaluation evidence to `outputs/biped_learning_video.json`, then encodes the MP4 with Pillow and FFmpeg.

Run the examples from an IDE or Python editor after installing the package locally. There is no CLI entry point.

## What is implemented here

- Simultaneous multi-agent tick scheduling with seeded run traces and per-policy decision intervals.
- Rule policies, callback-based LLM policies with action allowlists/call budgets, and learned-policy adapters.
- Provider-neutral agentic tool loops with JSON Schema argument descriptions, explicit tool grants, per-decision tool budgets, and recorded tool results.
- A reusable evacuation grid and discrete maze task.
- A standard-library tabular Q-learning trainer and held-out evaluator.
- An optional Gymnasium wrapper and optional SB3 trainer/evaluator with policy save/load.
- A callback-based MuJoCo control adapter that builds a fresh model/data state from MJCF on reset, plus a PettingZoo Parallel adapter for existing multi-agent training frameworks.
- JSON episode traces and policy artifacts.

## Current limits

- The environments demonstrate software contracts; the included grid and point-navigation tasks are not domain-calibrated physical models.
- The LLM policy is a callback boundary. Provider selection, credentials, prompting, privacy policy, and retries belong to the host application.
- SB3/PPO support is optional and was not executable in the current workspace because Gymnasium and SB3 are not installed here.
- The package does not yet include process-isolated training jobs, live runtime rendering, or generated natural-language-to-environment construction. The biped video renderer is a standalone showcase utility.
- No multi-agent RL training algorithm is bundled. The PettingZoo adapter makes compatible environments available to external multi-agent trainers; the package's own mixed-policy runtime can combine rule, callback, and learned policies.
- This is an extensible starting point, not a claim that every RL algorithm or simulation domain is already implemented. New environments, policies, and framework adapters plug into the documented contracts.

## Capability check

```python
from agentic_rl import capabilities
print(capabilities())
```

The response reflects optional libraries currently importable in the active Python environment.

