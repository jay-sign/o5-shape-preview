"""Route-following workflow: train a wheeled rover to follow a route (slalom, oval track laps, obstacle field) and dodge obstacles."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import numpy as np

from kernel.lab.route import COURSES, RouteEnv, build_course, film_episode
from kernel.lab.policy import MLPPolicy, train_es
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

HELD_OUT = 6


def _run(env: RouteEnv, policy: MLPPolicy) -> dict:
    obs, done, info = env.reset(), False, {}
    while not done:
        obs, _, done, info = env.step(policy(obs))
    return {"complete": bool(info["complete"]), "checkpoints": info["checkpoints"], "of": len(env.route),
            "collisions": info["collisions"], "time_s": info["time_s"], "reason": info["reason"], "trail": None}


def _summarise(rows: list[dict]) -> dict:
    done = [r for r in rows if r["complete"]]
    return {"completed": len(done), "of": len(rows),
            "checkpoint_frac": float(np.mean([r["checkpoints"] / max(r["of"], 1) for r in rows])),
            "collisions_mean": float(np.mean([r["collisions"] for r in rows])),
            "time_mean_s": float(np.mean([r["time_s"] for r in done])) if done else None}


class RouteNavigationWorkflow(BaseWorkflow):
    routing = 'Teach a rover or robot to follow a route, race a track, run laps, or steer around obstacles'

    @property
    def id(self) -> str:
        return "route_navigation"

    @property
    def tool_name(self) -> str:
        return "run_route_navigation"

    @property
    def title(self) -> str:
        return "Route & Obstacle Navigation"

    @property
    def description(self) -> str:
        return (
            "Train a two-wheeled rover (neural-network steering, evolution strategies) to follow a route and avoid obstacles on a "
            "slalom, an oval track (with laps) or a random obstacle field. It senses the next checkpoints and an obstacle range scan. "
            "Validates on unseen course layouts against the untrained controller and films the whole run to the finish line or the failure, "
            "with a route minimap. The embodiment is a wheeled rover, not a legged robot or a humanoid, and the ground is flat."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, course: str = "slalom", laps: int = 1, difficulty: float = 0.5, iterations: int = 60,
            population: int = 24, seed: int = 0, budget_s: float = 600.0, render: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if course not in COURSES:
            return s.finish(f"Unknown course '{course}'. Choose one of {list(COURSES)}.", success=False)
        if not (1 <= iterations <= 300 and 6 <= population <= 64 and 0 <= difficulty <= 1 and 1 <= laps <= 5):
            return s.finish("Out of range: iterations 1-300, population 6-64, difficulty 0-1, laps 1-5.", success=False)
        make_train = lambda sd: RouteEnv(build_course(course, sd, laps=1, difficulty=difficulty))
        make_eval = lambda sd: RouteEnv(build_course(course, sd, laps=laps, difficulty=difficulty))
        probe = make_train(0)
        policy = MLPPolicy(probe.obs_dim, probe.n_act, hidden=12, seed=seed)
        t0 = time.time()
        s.phase("Training", f"Evolution-strategies RL on '{course}' ({iterations} iterations x {population} perturbations), fresh course layout each iteration")
        seeds = [7000 + k for k in range(HELD_OUT)]
        before = [_run(make_eval(sd), policy) for sd in seeds]
        theta0, mean0, std0 = policy.theta.copy(), policy.obs_mean.copy(), policy.obs_std.copy()
        res = train_es(make_train, policy, iterations=iterations, pop=population, sigma=0.15, lr=0.1, seed=seed,
                       on_iteration=lambda i, r: s.progress(f"Iteration {i}/{iterations}: {r['distance']:.1f} m of route followed, failures {r['falls']}"),
                       cancelled=lambda: s.ctx.is_cancelled() or (time.time() - t0 > budget_s))
        trained_iters = len(res["history"])
        after = [_run(make_eval(sd), policy) for sd in seeds]
        sb, sa = _summarise(before), _summarise(after)
        cfg = {"course": course, "laps": laps, "difficulty": difficulty}
        s.record("untrained", {"policy": "random init"}, "heldout", {**cfg, "layouts": HELD_OUT},
                 {"completed": sb["completed"], "checkpoint_frac": sb["checkpoint_frac"], "collisions_mean": sb["collisions_mean"]}, seed=seed, stage="baseline")
        s.record("trained", {"policy": "ES-MLP", "iterations": trained_iters}, "heldout", {**cfg, "layouts": HELD_OUT},
                 {"completed": sa["completed"], "checkpoint_frac": sa["checkpoint_frac"], "collisions_mean": sa["collisions_mean"]}, seed=seed, stage="confirmation")
        hist = res["history"]

        def draw(ax):
            ax.plot([h["iteration"] for h in hist], [h["distance"] for h in hist], color=PALETTE[0], lw=2.2, label="route followed per episode (m)")
            ax.plot([h["iteration"] for h in hist], [h["pop_mean"] for h in hist], color=PALETTE[4], lw=1.4, label="mean return of perturbations")
        s.figure("training_curve.png", draw, title="Learning curve", xlabel="Iteration", ylabel="Route followed (m) / return")
        rendered, outcomes = False, {}
        if render:
            s.phase("Rendering", "Filming the untrained and trained rover over the whole route, to the finish or the failure")
            try:
                env_b, env_a = make_eval(seeds[0]), make_eval(seeds[0])
                pol_b = MLPPolicy(probe.obs_dim, probe.n_act, hidden=12, seed=seed)
                pol_b.theta, pol_b.obs_mean, pol_b.obs_std = theta0, mean0, std0
                fb, ib = film_episode(env_b, pol_b, "UNTRAINED")
                fa, ia = film_episode(env_a, policy, "TRAINED")
                n = max(len(fb), len(fa))
                pad = lambda fr: fr + [fr[-1]] * (n - len(fr))       # the last frame carries the outcome card, so the hold is meaningful
                side = [np.concatenate([x, y], axis=1) for x, y in zip(pad(fb), pad(fa))]
                rendered = s.video("untrained_vs_trained.mp4", side, fps=20) is not None
                outcomes = {"untrained": ib.get("reason"), "trained": ia.get("reason")}
            except Exception as exc:
                print(f"Warning: render failed: {exc}")
                s.progress(f"Video could not be rendered: {exc}")
        s.save_table("navigation_validation.md",
                     ["Controller", f"Routes completed (of {HELD_OUT} unseen layouts)", "Checkpoints reached", "Obstacle hits per run", "Mean finish time (s)"],
                     [["Untrained", f"{sb['completed']}", f"{sb['checkpoint_frac'] * 100:.0f}%", f"{sb['collisions_mean']:.1f}", "-" if sb["time_mean_s"] is None else f"{sb['time_mean_s']:.1f}"],
                      ["Trained", f"{sa['completed']}", f"{sa['checkpoint_frac'] * 100:.0f}%", f"{sa['collisions_mean']:.1f}", "-" if sa["time_mean_s"] is None else f"{sa['time_mean_s']:.1f}"]],
                     "Held-out course validation")
        s.save_json("navigation_results.json", {"method": "evolution strategies, tanh MLP (12 hidden); senses next two checkpoints + 7-ray obstacle scan",
                                                "embodiment": "two-wheel differential-drive rover on flat ground (not legged, not a humanoid)", **cfg,
                                                "iterations_run": trained_iters, "untrained": sb, "trained": sa, "film_outcomes": outcomes, "history": hist})
        improved = bool(sa["checkpoint_frac"] > sb["checkpoint_frac"] + 0.15)
        verdict = ("Clear improvement." if improved else "No clear improvement over untrained yet: train longer or lower the difficulty.")
        s.headline([
            (f"{sa['completed']}/{HELD_OUT}", "Trained courses solved"),
            (f"{sa['checkpoint_frac'] * 100:.0f}%", "Checkpoints reached"),
            (f"{sb['checkpoint_frac'] * 100:.0f}%", "Untrained baseline"),
            (f"{sa['collisions_mean']:.1f}", "Mean obstacle hits"),
        ])
        return s.finish(
            f"Trained {trained_iters} iterations on '{course}'{' (' + str(laps) + ' laps)' if laps > 1 else ''}: the trained rover finished {sa['completed']}/{HELD_OUT} unseen layouts "
            f"({sa['checkpoint_frac'] * 100:.0f}% of checkpoints, {sa['collisions_mean']:.1f} obstacle hits per run) vs {sb['completed']}/{HELD_OUT} untrained "
            f"({sb['checkpoint_frac'] * 100:.0f}%, {sb['collisions_mean']:.1f} hits). {verdict} "
            "Embodiment is a wheeled rover on flat ground, not a legged robot or humanoid."
            + (" Stopped on time budget." if trained_iters < iterations else ""),
            improved=improved, video="untrained_vs_trained.mp4" if rendered else None)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_route_navigation(course: str = "slalom", laps: int = 1, difficulty: float = 0.5, iterations: int = 60, population: int = 24,
                                 seed: int = 0, budget_s: float = 600.0, render: bool = True) -> str:
            """Train a wheeled rover to follow a route and dodge obstacles (a few minutes), then film it end to end.

            Args:
                course: "slalom" (weave through posts), "oval_track" (closed track with chicane blocks; use laps) or "obstacle_field" (random blocks and cylinders).
                laps: Laps to run for oval_track (1-5); other courses are one pass.
                difficulty: 0 (few obstacles) ... 1 (many obstacles).
                iterations: Training iterations (1-300).
                population: Perturbations per iteration (6-64).
                seed: Random seed.
                budget_s: Wall-clock training budget in seconds.
                render: Render the untrained-vs-trained video.
            """
            return json.dumps(wf.run(ctx, course=course, laps=laps, difficulty=difficulty, iterations=iterations, population=population,
                                     seed=seed, budget_s=budget_s, render=render), indent=2)
        return run_route_navigation
