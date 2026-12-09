"""Soft-body 6x5 creature evolution & interactive Gait Lab workflow (built on evolab.creatures)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import PALETTE, Session
from .base import BaseWorkflow, WorkflowContext


class SoftCreaturesWorkflow(BaseWorkflow):
    routing = (
        "6x5 gel/bone/muscle soft-body creatures evolving walking, jumping, or flag-reaching gaits across flat, hills, steps, "
        "rubble, sand, ice, slope, hurdles, or pits, with a video race and interactive Gait Lab HTML sandbox"
    )
    kit = "soft_creatures"

    @property
    def id(self) -> str:
        return "soft_creatures"

    @property
    def tool_name(self) -> str:
        return "run_soft_creatures"

    @property
    def title(self) -> str:
        return "Soft-Body Gait Lab"

    @property
    def description(self) -> str:
        return (
            "Uses evolab.creatures to evolve both cell layouts (gel, bone, muscle in a 6x5 grid) and neural/rhythm controllers "
            "for soft-body creatures across terrains (flat, hills, steps, rubble, sand, ice, slope, hurdles, pits). Exports training "
            "curves, champion cross-ground generalisation chart, interactive Gait Lab HTML page, and optional MP4 comparison race."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, goal: str = "run", grounds: str = "hills,hurdles", brain: str = "rhythmic",
            generations: int = 12, pop: int = 60, secs: float = 6.0, video: bool = True, lab: bool = True, seed: int = 1, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import base as kits_base
        import kits.soft_creatures  # noqa: F401
        from evolab.creatures import BRAINS, GOALS, GROUNDS, Lab, compare

        picked_grounds = [g.strip() for g in str(grounds).split(",") if g.strip()] or ["flat"]
        if (goal not in GOALS or brain not in BRAINS or any(g not in GROUNDS for g in picked_grounds)
                or not (2 <= int(generations) <= 200) or not (12 <= int(pop) <= 500) or not (2.0 <= float(secs) <= 20.0)):
            return s.refuse(
                f"Use goal {', '.join(GOALS)}; brain {', '.join(BRAINS)}; grounds from {', '.join(GROUNDS)}; "
                "generations 2-200; pop 12-500; secs 2-20.",
                kit="soft_creatures",
            )

        generations = int(generations)
        pop = int(pop)
        secs = float(secs)
        s.plan({"Evolving creatures": 5.0, "Generalisation & visuals": 2.0, "Video race": 3.0 if video else 0.01})

        s.phase("Evolving creatures", f"{generations} generations x pop {pop} ({brain}, {', '.join(picked_grounds)})")
        lab_obj = Lab(goal=goal, grounds=picked_grounds, brain=brain, pop=pop, secs=secs, seed=int(seed), workers=2)
        try:
            lab_obj.evolve(generations, verbose=False)
        except Exception as exc:
            return s.finish(f"Soft-body creature engine error: {type(exc).__name__}: {exc}", success=False)
        s.check_cancel()

        s.phase("Generalisation & visuals", "plotting & evaluating across unseen grounds")
        gens = [h["gen"] for h in lab_obj.history]
        bests = [h["best"] for h in lab_obj.history]
        meds = [h["med"] for h in lab_obj.history]
        means = [h["mean"] for h in lab_obj.history]
        best_c = lab_obj.best

        s.figure("creatures_progress.png",
                 lambda ax: (ax.plot(gens, bests, label="best", color=PALETTE[0] if PALETTE else "#b4452a", lw=2.2),
                             ax.plot(gens, meds, label="median", color=PALETTE[1] if PALETTE else "#334155", lw=1.5),
                             ax.plot(gens, means, label="mean", color="#64748b", ls="--"),
                             ax.legend()),
                 title=f"Soft-Body Creature Evolution ({goal}, {brain})", xlabel="generation", ylabel="score")

        eval_list = list(dict.fromkeys([picked_grounds[0], "flat", "ice", "hills", "rubble"]))[:4]
        gen_scores = lab_obj.evaluate(eval_list, best_c)
        s.figure("creatures_generalisation.png",
                 lambda ax: ax.bar(list(gen_scores.keys()), list(gen_scores.values()), color=PALETTE[:len(gen_scores)] if PALETTE else None),
                 title="Champion Generalisation Across Terrains", ylabel="score")
        s.save_table("creatures_summary.md", ["ground", "champion score"],
                     [[g, round(float(v), 2)] for g, v in gen_scores.items()],
                     title=f"Soft-Body Gait Study ({generations} gens, {best_c.cells.astype(bool).sum()} cells)")

        page_name = None
        if lab:
            page_name = "gait_lab.html"
            lab_obj.page(str(s.path(page_name)), title="Soft-Body Gait Lab")
            s._note(page_name)

        video_name = None
        if video:
            s.phase("Video race", "rendering multi-generation rollout race")
            try:
                video_name = "creatures_race.mp4"
                lab_obj.video(str(s.path(video_name)), size=(960, 540), title="Soft-Body Gait Evolution", music=False, intro=False)
                s._note(video_name)
            except Exception as exc:
                s._warn(f"Creature video skipped: {type(exc).__name__}: {exc}")
                video_name = None

        qc = kits_base.get("soft_creatures").run_check({"best_score": float(best_c.fitness), "generations": generations})
        s.save_json("creatures_results.json", {
            "goal": goal, "brain": brain, "grounds": picked_grounds, "generations": generations, "pop": pop,
            "best_fitness": float(best_c.fitness), "active_cells": int((best_c.cells > 0).sum()),
            "generalisation": gen_scores, "check": qc,
        })
        s.record("soft_creatures", {"goal": goal, "brain": brain, "grounds": picked_grounds, "generations": generations, "pop": pop},
                 ",".join(picked_grounds), {"secs": secs}, {"best_fitness": float(best_c.fitness), **gen_scores}, seed=int(seed), stage="evaluation")
        s.headline([
            (f"{best_c.fitness:.2f}", "best score"),
            (f"{int((best_c.cells > 0).sum())}/30", "active cells (gel/bone/muscle)"),
            (f"{gen_scores.get(eval_list[0], best_c.fitness):.2f}", f"score on {eval_list[0]}"),
            (f"{generations}x{pop}", "search budget"),
        ], next_steps="Open gait_lab.html to inspect the anatomy & test new terrains live")
        return s.finish(
            f"6x5 soft-body creature evolution ({goal}, {brain}, {', '.join(picked_grounds)}): "
            f"best score {best_c.fitness:.2f} with {int((best_c.cells > 0).sum())} active cells over {generations} generations. "
            + ("Open gait_lab.html for the interactive sandbox." if page_name else ""),
            check=qc, page=page_name, video=video_name, best_fitness=float(best_c.fitness),
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_soft_creatures(goal: str = "run", grounds: str = "hills,hurdles", brain: str = "rhythmic",
                               generations: int = 12, pop: int = 60, secs: float = 6.0, video: bool = True, lab: bool = True, seed: int = 1) -> str:
            """Evolve 6x5 gel/bone/muscle soft-body creatures across terrains with an interactive Gait Lab HTML sandbox and MP4 race.

            Args:
                goal: 'run', 'back', 'jump', or 'reach'.
                grounds: Comma-separated terrain names from flat, hills, steps, rubble, sand, ice, slope, hurdles, pits.
                brain: 'rhythm', 'reactive', 'rhythmic', or 'explorer'.
                generations: Number of evolution generations (2-200).
                pop: Population per generation (12-500).
                secs: Trial duration in seconds (2-20).
                video: Render multi-generation comparison MP4 race.
                lab: Write interactive offline Gait Lab HTML page.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, goal=goal, grounds=grounds, brain=brain, generations=generations,
                                     pop=pop, secs=secs, video=video, lab=lab, seed=seed), indent=2, default=str)
        return run_soft_creatures
