"""Autonomous terrain car navigation workflow (built on agentforge.envs.terrain_driving)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import PALETTE, Session
from .base import BaseWorkflow, WorkflowContext

MODES = ("benchmark", "project_world", "train")
DIFFICULTIES = ("easy", "normal", "hard", "extreme")


class DrivingNavigationWorkflow(BaseWorkflow):
    routing = (
        "Off-road autonomous car navigation on rolling 3D heightfields with circular obstacles and lidar range sensors: "
        "benchmark the pretrained Evolution Strategies driver, test it on the project's 2D map, or fine-tune a policy"
    )
    kit = "driving"

    @property
    def id(self) -> str:
        return "driving_navigation"

    @property
    def tool_name(self) -> str:
        return "run_driving_navigation"

    @property
    def title(self) -> str:
        return "Off-Road Car Navigation"

    @property
    def description(self) -> str:
        return (
            "Evaluates or trains a neural bicycle-model driver with 21 egocentric sensors (bearing, slope lookahead, 11 lidar beams) "
            "across 40x40 m terrain heightfields and obstacles. Supports 'benchmark' across difficulty tiers, 'project_world' on the "
            "active project map, and 'train' curriculum Evolution Strategies fine-tuning. Exports top-down/3D maps and HTML replay."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, mode: str = "benchmark", difficulty: str = "normal", worlds: int = 30,
            generations: int = 20, pop: int = 40, seed: int = 0, gif: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import base as kits_base
        import kits.driving  # noqa: F401
        from agentforge.envs.terrain_driving import EASY, EXTREME, HARD, NORMAL, Driver, Scenario, sim, train as es_train, viz

        if mode not in MODES or difficulty not in DIFFICULTIES or not (1 <= int(worlds) <= 400) or not (2 <= int(generations) <= 300) or not (8 <= int(pop) <= 160):
            return s.refuse(f"Use mode {', '.join(MODES)}; difficulty {', '.join(DIFFICULTIES)}; worlds 1-400; generations 2-300; pop 8-160.", kit="driving")

        worlds = int(worlds)
        seed = int(seed)
        diffs = {"easy": EASY, "normal": NORMAL, "hard": HARD, "extreme": EXTREME}

        if mode == "project_world":
            s.plan({"Loading world & driving": 1.0, "Rendering visuals": 1.5})
            s.phase("Loading world & driving", "evaluating bundled ES driver on project terrain")
            scn = Scenario.from_project_world(ctx.project.dir)
            drv = Driver()
            res = drv.drive(scn, max_steps=600)
            s.phase("Rendering visuals", "saving HTML replay & maps")
            viz.export_replay_html(scn, res, s.path("driving_replay.html"), title="Project World Car Navigation")
            s._note("driving_replay.html")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(6.0, 5.8))
            viz.plot_topdown(ax, scn, res)
            fig.savefig(s.path("driving_topdown.png"), dpi=140, bbox_inches="tight")
            plt.close(fig)
            s._note("driving_topdown.png")
            if gif:
                try:
                    viz.animate_3d(scn, res, str(s.path("driving_3d.gif")), frames=45, fps=12)
                    s._note("driving_3d.gif")
                except Exception as exc:
                    s.progress(f"3D GIF skipped: {exc}")
            rate = 1.0 if res.success else 0.0
            qc = kits_base.get("driving").run_check({"success_rate": rate, "rollover_rate": 1.0 if res.reason == "rollover" else 0.0})
            s.save_json("driving_results.json", {"mode": "project_world", "success": res.success, "reason": res.reason, "seconds": res.seconds, "goal_distance_m": res.goal_distance, "check": qc})
            s.record("project_world", {"mode": "project_world"}, "project_world", {"obstacles": len(scn.obstacles)},
                     {"success": float(res.success), "seconds": float(res.seconds), "goal_distance_m": float(res.goal_distance)}, seed=seed, stage="evaluation")
            s.headline([
                ("REACHED" if res.success else res.reason.upper(), "run outcome"),
                (f"{res.seconds:.1f} s", "drive duration"),
                (f"{res.goal_distance:.1f} m", "final distance to goal"),
                (f"{len(scn.obstacles)}", "obstacles mapped"),
            ], next_steps="Open driving_replay.html to scrub the lidar vehicle path interactively")
            return s.finish(f"Project-world car navigation: {res.reason} in {res.seconds:.1f} s (final goal distance {res.goal_distance:.1f} m). Open driving_replay.html.", check=qc, page="driving_replay.html", reason=res.reason)

        if mode == "train":
            s.plan({"ES curriculum training": 6.0, "Validation & visuals": 1.5})
            s.phase("ES curriculum training", f"{generations} generations x pop {pop}")
            drv0 = Driver()
            hist = es_train(
                generations=int(generations), pop=int(pop), worlds=6, seed=seed,
                out_dir=str(s.exp.dir / "temp" / "train_runs"), init_theta=drv0.theta,
                val_worlds=min(40, max(12, worlds)), val_every=max(1, int(generations) // 5), verbose=False,
            )
            ckpt = s.exp.dir / "temp" / "train_runs" / "last.npz"
            drv = Driver(str(ckpt)) if ckpt.is_file() else drv0
            s.phase("Validation & visuals", "benchmarking fine-tuned policy")
            val_batch = sim.random_scenarios(worlds, diffs[difficulty], np.random.default_rng(seed + 101))
            sv = drv.drive_many(val_batch, max_steps=350)
            succ = float(sv.success.mean())
            roll = float((sv.crash == 3).mean())
            scn = Scenario.random(seed=seed + 7, difficulty=diffs[difficulty])
            res = drv.drive(scn, max_steps=450)
            viz.export_replay_html(scn, res, s.path("driving_replay.html"), title="Fine-tuned ES Car Navigation")
            s._note("driving_replay.html")
            xs = [h["gen"] for h in hist]
            s.figure("driving_training.png",
                     lambda ax: (ax.plot(xs, [h["pop_mean"] for h in hist], label="population mean", color=PALETTE[0] if PALETTE else None),
                                 ax.plot(xs, [h["pop_best"] for h in hist], label="population best", color=PALETTE[1] if PALETTE else "#d97706"),
                                 ax.legend()),
                     title="Curriculum ES Car Training", xlabel="generation", ylabel="fitness")
            qc = kits_base.get("driving").run_check({"success_rate": succ, "rollover_rate": roll})
            s.save_json("driving_results.json", {"mode": "train", "difficulty": difficulty, "val_success_rate": succ, "rollover_rate": roll, "history": hist, "check": qc})
            s.record("train", {"mode": "train", "generations": generations, "pop": pop}, difficulty, {"worlds": worlds}, {"success_rate": succ, "rollover_rate": roll}, seed=seed, stage="evaluation")
            s.headline([(f"{100 * succ:.1f}%", f"{difficulty} held-out success"), (f"{hist[-1]['pop_best']:.2f}", "final gen best fitness"), (f"{100 * roll:.1f}%", "rollover rate"), (f"{generations}x{pop}", "ES budget")])
            return s.finish(f"ES fine-tuning over {generations} generations achieved {100 * succ:.1f}% completion on {worlds} held-out {difficulty} terrains.", check=qc, page="driving_replay.html", success_rate=succ)

        # Default: benchmark across difficulties
        s.plan({"Evaluating difficulty tiers": 3.0, "Rendering visuals": 2.0})
        s.phase("Evaluating difficulty tiers", f"{worlds} terrains per tier")
        drv = Driver()
        rows, tier_rates = [], {}
        for name in ("easy", "normal", "hard"):
            s.check_cancel()
            batch = sim.random_scenarios(worlds, diffs[name], np.random.default_rng(seed + hash(name) % 997))
            res_b = drv.drive_many(batch, max_steps=350)
            rate = float(res_b.success.mean())
            roll = float((res_b.crash == 3).mean())
            obst = float((res_b.crash == 1).mean())
            tier_rates[name] = dict(success=rate, rollover=roll, obstacle=obst)
            rows.append([name, worlds, f"{100 * rate:.1f}%", f"{100 * obst:.1f}%", f"{100 * roll:.1f}%"])
        focus = tier_rates.get(difficulty, tier_rates["normal"])
        s.save_table("driving_benchmark.md", ["tier", "worlds", "reached goal", "obstacle crash", "rollover crash"], rows,
                     title=f"Pretrained ES Driver ({worlds} unseen terrains per tier)")
        s.figure("driving_rates.png",
                 lambda ax: ax.bar(list(tier_rates.keys()), [100 * v["success"] for v in tier_rates.values()], color=PALETTE[:3] if PALETTE else None),
                 title="Autonomous Terrain Navigation Success by Difficulty", ylabel="goal reached (%)")

        s.phase("Rendering visuals", f"sample {difficulty} trajectory")
        scn = Scenario.random(seed=seed + 19, difficulty=diffs[difficulty])
        sample_res = drv.drive(scn, max_steps=450)
        viz.export_replay_html(scn, sample_res, s.path("driving_replay.html"), title=f"Car Navigation ({difficulty})")
        s._note("driving_replay.html")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6.0, 5.8))
        viz.plot_topdown(ax, scn, sample_res)
        fig.savefig(s.path("driving_topdown.png"), dpi=140, bbox_inches="tight")
        plt.close(fig)
        s._note("driving_topdown.png")
        if gif:
            try:
                viz.animate_3d(scn, sample_res, str(s.path("driving_3d.gif")), frames=40, fps=12)
                s._note("driving_3d.gif")
            except Exception as exc:
                s.progress(f"3D GIF skipped: {exc}")

        qc = kits_base.get("driving").run_check({"success_rate": focus["success"], "rollover_rate": focus["rollover"]})
        s.save_json("driving_results.json", {"mode": "benchmark", "tiers": tier_rates, "focus": difficulty, "sample_reason": sample_res.reason, "check": qc})
        s.record("benchmark", {"mode": "benchmark", "worlds": worlds}, difficulty, {"worlds": worlds}, {"success_rate": focus["success"], "rollover_rate": focus["rollover"]}, seed=seed, stage="evaluation")
        s.headline([
            (f"{100 * tier_rates['easy']['success']:.0f}%", "easy terrain completion"),
            (f"{100 * tier_rates['normal']['success']:.0f}%", "normal terrain completion"),
            (f"{100 * tier_rates['hard']['success']:.0f}%", "hard terrain completion"),
            (sample_res.reason, "featured rollout"),
        ], next_steps="Open driving_replay.html to inspect steering over steep terrain; try mode='project_world' on a generated map")
        return s.finish(
            f"Pretrained ES driver benchmark ({worlds} worlds/tier): {100 * tier_rates['easy']['success']:.1f}% easy, "
            f"{100 * tier_rates['normal']['success']:.1f}% normal, {100 * tier_rates['hard']['success']:.1f}% hard. "
            "Open driving_replay.html for interactive playback.",
            check=qc, page="driving_replay.html", tiers=tier_rates,
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_driving_navigation(mode: str = "benchmark", difficulty: str = "normal", worlds: int = 30,
                                   generations: int = 20, pop: int = 40, seed: int = 0, gif: bool = True) -> str:
            """Benchmark or fine-tune an autonomous off-road car controller with 21 lidar/slope sensors on rough 3D terrain heightfields.

            Args:
                mode: 'benchmark' (evaluate pretrained ES driver across easy/normal/hard), 'project_world' (drive the active 2D map), or 'train' (fine-tune ES policy).
                difficulty: Featured difficulty tier: 'easy', 'normal', 'hard', or 'extreme'.
                worlds: Number of unseen random terrains per tier (1-400).
                generations: Training generations when mode='train' (2-300).
                pop: ES population size when mode='train' (8-160).
                seed: Random seed.
                gif: Export a 3D animated terrain GIF alongside the HTML replay.
            """
            return json.dumps(wf.run(ctx, mode=mode, difficulty=difficulty, worlds=worlds,
                                     generations=generations, pop=pop, seed=seed, gif=gif), indent=2, default=str)
        return run_driving_navigation
