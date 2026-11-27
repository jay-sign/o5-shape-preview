"""Reinforcement-learning workflow: train a closed-loop locomotion policy (evolution strategies) on rugged terrain."""

from __future__ import annotations

import json
import time
from dataclasses import fields
from typing import Any, Callable

import numpy as np
import mujoco

from kernel.lab.creature import Morphology, LocomotionEnv
from kernel.lab.policy import MLPPolicy, train_es, evaluate
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


def _record(env: LocomotionEnv, policy: MLPPolicy, label: str = "", width=800, height=450, every=2) -> list:
    """Film one full attempt (until it falls, reaches the far end or the clip horizon) with a lead-in and an outcome card."""
    from kernel.lab.cinema import Recorder, wrap_clip, rollout_outcome
    rec = Recorder(env.model, width, height, label=label)
    obs, done, frames, k, info = env.reset(), False, [], 0, {}
    while not done:
        obs, _, done, info = env.step(policy(obs))
        if k % every == 0:
            frames.append(rec.frame(env.data, env.x0, env.horizon // every))
        k += 1
    rec.close()
    step_dt = env.sub * env.model.opt.timestep
    ok, head, detail = rollout_outcome(info, info.get("x", 0.0) - env.x0, k * step_dt)
    return wrap_clip(frames, ok, head, detail, fps=int(round(1.0 / (step_dt * every))))


class PolicyTrainingWorkflow(BaseWorkflow):
    routing = 'Teach a robot or agent to move or traverse terrain by training a policy and reporting how it does. To see a humanoid cross an arena filmed in Blender use `run_robot_course`'

    @property
    def id(self) -> str:
        return "policy_training"

    @property
    def tool_name(self) -> str:
        return "run_policy_training"

    @property
    def title(self) -> str:
        return "RL Locomotion Training"

    @property
    def description(self) -> str:
        return (
            "Train a closed-loop neural-network controller for a legged robot to run across rugged terrain "
            "(reinforcement learning via evolution strategies, fresh terrain each iteration so it generalises). "
            "Shows a training curve and before/after video, and validates on unseen terrain against the untrained policy. "
            "Training is short (about a minute): expect modest skill, not a finished product."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, iterations: int = 30, population: int = 12, roughness: float = 0.1,
            gravity: float = 9.81, morphology_json: str = "", seed: int = 0, budget_s: float = 120.0, render: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if not (1 <= iterations <= 200 and 4 <= population <= 48 and 0 <= roughness <= 0.5 and 0.5 <= gravity <= 40):
            return s.finish("Out of range: iterations 1-200, population 4-48, roughness 0-0.5, gravity 0.5-40.", success=False)
        morph = Morphology()
        if morphology_json:
            try:
                morph = Morphology.from_dict(json.loads(morphology_json))
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                return s.finish(f"morphology_json invalid: {exc}", success=False)
        make_env = lambda sd: LocomotionEnv(morph, rough=roughness, seed=sd, horizon_s=5.0, gravity=gravity)
        probe = make_env(0)
        policy = MLPPolicy(probe.obs_dim, probe.n_act, seed=seed)
        t0 = time.time()
        s.phase("Training", f"Evolution-strategies RL, {iterations} iterations x {population} perturbations, roughness {roughness}")

        def untrained_eval():
            return [evaluate(make_env(7000 + k), policy) for k in range(6)]
        before = untrained_eval()
        theta0 = policy.theta.copy(); mean0, std0 = policy.obs_mean.copy(), policy.obs_std.copy()
        make_film = lambda sd: LocomotionEnv(morph, rough=roughness, seed=sd, horizon_s=12.0, gravity=gravity)     # the clip runs longer than the 5 s evaluation so the whole attempt is visible
        frames_before = _record(make_film(7000), policy, "UNTRAINED") if render else []
        res = train_es(make_env, policy, iterations=iterations, pop=population, seed=seed,
                       on_iteration=lambda i, r: s.progress(f"Iteration {i}/{iterations}: distance {r['distance']:.2f} m, falls {r['falls']}"),
                       cancelled=lambda: s.ctx.is_cancelled() or (time.time() - t0 > budget_s))
        trained_iters = len(res["history"])
        after = [evaluate(make_env(7000 + k), policy) for k in range(6)]
        d_b, d_a = np.array([e["distance"] for e in before]), np.array([e["distance"] for e in after])
        f_b, f_a = sum(e["falls"] for e in before), sum(e["falls"] for e in after)
        s.record("untrained", {"policy": "random init"}, "heldout", {"terrains": 6, "roughness": roughness}, {"distance_mean": d_b.mean(), "falls": f_b}, seed=seed, stage="baseline")
        s.record("trained", {"policy": "ES-MLP", "iterations": trained_iters}, "heldout", {"terrains": 6, "roughness": roughness}, {"distance_mean": d_a.mean(), "falls": f_a}, seed=seed, stage="confirmation")
        hist = res["history"]

        def draw(ax):
            ax.plot([h["iteration"] for h in hist], [h["distance"] for h in hist], color=PALETTE[0], lw=2.4, label="distance per episode")
            ax.plot([h["iteration"] for h in hist], [h["pop_mean"] for h in hist], color=PALETTE[4], lw=1.5, label="mean return of perturbations")
        s.figure("training_curve.png", draw, title="Learning curve", xlabel="Iteration", ylabel="Distance (m) / return")
        rendered = False
        if render:
            s.phase("Rendering", "Filming untrained vs trained policy")
            try:
                frames_after = _record(make_film(7000), policy, "TRAINED")
                n = max(len(frames_before), len(frames_after))
                pad = lambda fr: fr + [fr[-1]] * (n - len(fr))
                side = [np.concatenate([a, b], axis=1) for a, b in zip(pad(frames_before), pad(frames_after))]
                rendered = s.video("untrained_vs_trained.mp4", side, fps=25) is not None
            except Exception as exc:
                print(f"Warning: render failed: {exc}")
        s.save_table("policy_validation.md", ["Policy", "Distance (m, mean ± sd)", "Falls (of 6 unseen terrains)"],
                     [["Untrained", f"{d_b.mean():.2f} ± {d_b.std():.2f}", f_b], ["Trained", f"{d_a.mean():.2f} ± {d_a.std():.2f}", f_a]], "Held-out terrain validation")
        s.save_json("policy_results.json", {"method": "OpenAI-style evolution strategies, tanh MLP (24 hidden)", "iterations_run": trained_iters, "morphology": morph.describe(),
                                            "untrained": {"mean_m": d_b.mean(), "falls": f_b}, "trained": {"mean_m": d_a.mean(), "falls": f_a}, "history": hist})
        improved = bool(d_a.mean() > d_b.mean() + 0.5 and d_a.mean() > 1.0)
        s.headline([
            (f"{d_a.mean():.2f} ± {d_a.std():.2f} m", "Trained distance"),
            (f"{d_b.mean():.2f} ± {d_b.std():.2f} m", "Untrained baseline"),
            (f"{f_a}/6", "Trained falls"),
        ])
        return s.finish(
            f"Trained {trained_iters} iterations: {d_a.mean():.1f} ± {d_a.std():.1f} m on unseen terrain vs {d_b.mean():.1f} ± {d_b.std():.1f} m untrained "
            f"(falls {f_a}/6 vs {f_b}/6). {'Clear improvement.' if improved else ('The robot has barely learned to move (under 1 m); train much longer, lower the roughness, or evolve a better body first.' if d_a.mean() < 1.0 else 'No clear improvement over untrained yet.')}"
            + " For routes and obstacles use run_route_navigation."
            + (" Stopped on time budget." if trained_iters < iterations else ""),
            improved=bool(improved), video="untrained_vs_trained.mp4" if rendered else None)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_policy_training(iterations: int = 30, population: int = 12, roughness: float = 0.1, gravity: float = 9.81,
                                morphology_json: str = "", seed: int = 0, budget_s: float = 120.0, render: bool = True) -> str:
            """Train a legged robot controller by reinforcement learning on rugged terrain (about 1 minute).

            Args:
                iterations: Training iterations (1-200).
                population: Perturbations per iteration (4-48).
                roughness: Terrain relief in metres (0 flat ... 0.5 very rugged).
                gravity: Gravity in m/s^2.
                morphology_json: Optional JSON object of body fields (n_legs, body_len, thigh, shin, gear, ...), e.g. the winner from run_creature_morphology. Default quadruped if omitted.
                seed: Random seed.
                budget_s: Wall-clock training budget in seconds.
                render: Render a before/after video.
            """
            return json.dumps(wf.run(ctx, iterations=iterations, population=population, roughness=roughness, gravity=gravity,
                                     morphology_json=morphology_json, seed=seed, budget_s=budget_s, render=render), indent=2)
        return run_policy_training
