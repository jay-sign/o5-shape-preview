"""Reinforcement-learning workflow built on agentic_rl: train a policy, compare it with a random baseline on held-out seeds."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

TASKS = ("maze", "point_navigation")


def _maze_walls(size: int, density: float, seed: int, start, goal) -> set:
    """Random walls that keep a path from start to goal."""
    rng = np.random.default_rng(seed)
    for _ in range(200):
        walls = {(r, c) for r in range(size) for c in range(size) if rng.random() < density and (r, c) not in (start, goal)}
        seen, stack = {start}, [start]
        while stack:
            r, c = stack.pop()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (r + dr, c + dc)
                if 0 <= n[0] < size and 0 <= n[1] < size and n not in walls and n not in seen:
                    seen.add(n); stack.append(n)
        if goal in seen:
            return walls
    return set()


class RLTrainingWorkflow(BaseWorkflow):
    routing = "Train a reinforcement-learning policy (tabular Q-learning on a maze, PPO on continuous point navigation) and measure it against a random baseline on held-out seeds"

    @property
    def id(self) -> str:
        return "rl_training"

    @property
    def tool_name(self) -> str:
        return "run_rl_training"

    @property
    def title(self) -> str:
        return "Reinforcement Learning Training"

    @property
    def description(self) -> str:
        return (
            "Uses the agentic_rl library (Q-learning and Stable-Baselines3 PPO through one RLTask interface). Trains a policy on a "
            "random-walled maze or on continuous point navigation, evaluates it and a random baseline on held-out seeds, and "
            "returns the learning curve, a comparison chart and the saved policy."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, task: str = "maze", size: int = 8, wall_density: float = 0.18, episodes: int = 1500,
            timesteps: int = 20000, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if task not in TASKS:
            return s.finish(f"task must be one of {', '.join(TASKS)}.", success=False)
        if not (4 <= size <= 20) or not (0 <= wall_density <= 0.35) or not (50 <= episodes <= 20000) or not (2048 <= timesteps <= 300000):
            return s.finish("Use size 4-20, wall_density 0-0.35, episodes 50-20000, timesteps 2048-300000.", success=False)
        from agentic_rl import GridNavigation, PointNavigation, RLTask, RandomPolicy

        if task == "maze":
            start, goal = (0, 0), (size - 1, size - 1)
            walls = _maze_walls(size, wall_density, seed, start, goal)
            factory = lambda: GridNavigation(size=size, start=start, goal=goal, walls=walls, max_steps=size * size * 2)
            rl_task, kwargs, algo = RLTask("maze", factory), {"algorithm": "q_learning", "episodes": episodes, "seed": seed}, "Q-learning"
        else:
            rl_task, kwargs, algo = RLTask("point_navigation", lambda: PointNavigation()), {"algorithm": "PPO", "total_timesteps": timesteps, "seed": seed, "trainer_config": {"device": "cpu"}}, "PPO"

        s.phase("Training", f"{algo} on {task}")
        curve = []
        if task == "maze":
            kwargs["progress_callback"] = lambda d: (curve.append((d["episode"], d["mean_return_last_100"])), s.check_cancel())
            kwargs["progress_interval"] = max(10, episodes // 40)
        trained = rl_task.train(**kwargs)
        s.phase("Evaluating", "held-out seeds, against a random policy")
        seeds = [1000 + i for i in range(20)]
        ev = rl_task.evaluate(trained.policy, seeds=seeds).summary
        base = None
        if task == "maze":
            base = rl_task.evaluate(RandomPolicy(list(range(factory().n_actions)), seed=seed), seeds=seeds).summary

        out = s.exp.artifacts_dir
        returns = list(trained.outcome.history.get("returns", [])) if hasattr(trained, "outcome") else list(getattr(trained, "history", {}).get("returns", []))
        if returns:
            k = max(1, len(returns) // 100)
            smooth = [float(np.mean(returns[max(0, i - k):i + 1])) for i in range(len(returns))]
            s.figure("rl_learning_curve.png", lambda ax: ax.plot(smooth, color=PALETTE[0] if PALETTE else None), title=f"{algo} learning curve", xlabel="episode", ylabel="return (smoothed)")
        rows = [["trained", ev.get("success_rate"), ev.get("mean_return"), ev.get("mean_steps")]]
        if base:
            rows.append(["random", base.get("success_rate"), base.get("mean_return"), base.get("mean_steps")])
        s.save_table("rl_results.md", ["policy", "success rate", "mean return", "mean steps"], rows, title=f"{task}: held-out seeds")
        try:
            trained.policy.save(str(out / "rl_policy"))
            s._note("rl_policy")
        except Exception:
            pass
        metrics = {"success_rate": ev.get("success_rate"), "mean_return": ev.get("mean_return")}
        s.record("rl", {"task": task, "algorithm": algo}, task, {"seeds": len(seeds)}, metrics, seed=seed, stage="evaluation")
        cmp = f" The random baseline reached {base['success_rate']:.0%}." if base and base.get("success_rate") is not None else ""
        return s.finish(f"{algo} on {task}: success rate {ev.get('success_rate', 0):.0%}, mean return {ev.get('mean_return', 0):.2f} over {len(seeds)} held-out seeds.{cmp}", evaluation=ev, baseline=base)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_rl_training(task: str = "maze", size: int = 8, wall_density: float = 0.18, episodes: int = 1500,
                            timesteps: int = 20000, seed: int = 0) -> str:
            """Train a reinforcement-learning policy and test it on held-out seeds.

            Args:
                task: 'maze' (tabular Q-learning) or 'point_navigation' (PPO, continuous).
                size: Maze side length (4-20).
                wall_density: Fraction of maze cells that are walls (0-0.35).
                episodes: Q-learning episodes (50-20000).
                timesteps: PPO timesteps (2048-300000).
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, task=task, size=size, wall_density=wall_density, episodes=episodes, timesteps=timesteps, seed=seed), indent=2, default=str)
        return run_rl_training
