"""Creature evolution workflow: evolve a legged body + gait (CMA-ES / GA / MAP-Elites) for terrain and gravity."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import numpy as np

from kernel.lab.creature import Morphology, LocomotionEnv, GENE_NAMES
from kernel.lab.evolution import cma_es, genetic_algorithm, map_elites
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


class _OutOfBudget(Exception):
    pass


class CreatureEvolutionWorkflow(BaseWorkflow):
    routing = "Fast open-loop creature evolution with a held-out terrain check and a quality-diversity gallery. For jointed bodies with limbs, a Blender film or another planet's gravity use `run_creature_morphology`"

    @property
    def id(self) -> str:
        return "creature_evolution"

    @property
    def tool_name(self) -> str:
        return "run_creature_evolution"

    @property
    def title(self) -> str:
        return "Creature Evolution"

    @property
    def description(self) -> str:
        return (
            "Evolve a legged creature (body proportions, leg count, motor strength, gait) in MuJoCo over generations "
            "to cross flat or rugged terrain, optionally under a different gravity (use this for 'life on another world'). "
            "Algorithms: 'cma' (CMA-ES), 'ga' (genetic algorithm), 'map_elites' (quality-diversity: a gallery of different "
            "body plans). Delivers a video of the winner vs. generation-0, fitness curve, trait table and held-out terrain "
            "validation. Bodies are parametric open-loop walkers, not full biology."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, algorithm: str = "cma", generations: int = 20, population: int = 12,
            roughness: float = 0.15, gravity: float = 9.81, seed: int = 0, budget_s: float = 120.0,
            render: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        algorithm = (algorithm or "cma").lower().replace("-", "_")
        if algorithm not in ("cma", "ga", "map_elites"):
            return s.finish("algorithm must be 'cma', 'ga' or 'map_elites'.", success=False)
        if not (1 <= generations <= 80 and 4 <= population <= 40 and 0 <= roughness <= 0.6 and 0.5 <= gravity <= 40):
            return s.finish("Out of range: generations 1-80, population 4-40, roughness 0-0.6, gravity 0.5-40 m/s^2.", success=False)
        t_start = time.time()
        train_seed = seed + 1000

        def fitness(x) -> float:
            if time.time() - t_start > budget_s:
                raise _OutOfBudget()
            s.check_cancel()
            m = Morphology.from_vector(x)
            scores = []
            for k in range(2):                       # two terrains per body so winners generalise, not memorise
                r = LocomotionEnv(m, rough=roughness, seed=train_seed + k, gravity=gravity).rollout_gait()
                scores.append(r["distance"] - (4.0 if r["fallen"] else 0.0) - 0.2 * r["energy"] - 0.01 * m.mass_estimate())   # mild cost for heavy bodies
            return float(np.mean(scores))

        s.phase("Evolution", f"{algorithm.upper()}: {generations} generations x {population} bodies, roughness {roughness}, gravity {gravity:g} m/s^2")
        history, best_x, extra, truncated = [], None, {}, False

        def on_gen(g, info):
            s.progress(f"Generation {g + 1}/{generations}: best fitness {info['best']:.2f} m")
        try:
            if algorithm == "cma":
                res = cma_es(fitness, np.full(12, 0.5), 0.3, generations, population, seed, on_gen)
                history, best_x = res["history"], res["best_x"]
            elif algorithm == "ga":
                res = genetic_algorithm(fitness, 12, population, generations, seed=seed, on_generation=on_gen)
                history, best_x = res["history"], res["best_x"]
            else:
                def evaluate(x):
                    f = fitness(x); m = Morphology.from_vector(x)
                    return f, (float(x[GENE_NAMES.index("n_legs")]), float(x[GENE_NAMES.index("thigh")]))
                res = map_elites(evaluate, 12, (5, 5), init=population * 2, iterations=generations * population, seed=seed,
                                 on_batch=lambda it, h: s.progress(f"Iteration {it}: {h['coverage']*100:.0f}% of niches filled, best {h['best']:.2f}"))
                history, best_x = res["history"], res["best"][1]
                extra = {"archive": res["archive"]}
        except _OutOfBudget:
            truncated = True
            res = locals().get("res")
        if best_x is None:
            return s.finish("Time budget ran out before any generation finished; lower population or raise budget_s.", success=False)

        best = Morphology.from_vector(best_x)
        base = Morphology()                                       # reference: the hand-made default body
        # --- held-out validation on terrain the optimiser never saw -------------------------------
        s.phase("Validation", "Testing the winner on 6 unseen terrains")
        def validate(m):
            out = [LocomotionEnv(m, rough=roughness, seed=seed + 5000 + k, gravity=gravity).rollout_gait() for k in range(6)]
            d = np.array([o["distance"] for o in out]); return float(d.mean()), float(d.std()), int(sum(o["fallen"] for o in out))
        bm, bs, bf = validate(best); rm, rs, rf = validate(base)
        s.record("winner", best.describe(), "heldout", {"roughness": roughness, "gravity": gravity, "terrains": 6},
                 {"distance_mean": bm, "distance_std": bs, "falls": bf}, seed=seed, stage="confirmation")
        s.record("default_body", base.describe(), "heldout", {"roughness": roughness, "gravity": gravity, "terrains": 6},
                 {"distance_mean": rm, "distance_std": rs, "falls": rf}, seed=seed, stage="baseline")

        def draw(ax):
            if algorithm == "map_elites":
                ax.plot([h["iteration"] for h in history], [h["best"] for h in history], color=PALETTE[0], lw=2.4, label="best fitness")
                ax2 = ax.twinx(); ax2.plot([h["iteration"] for h in history], [100 * h["coverage"] for h in history], color=PALETTE[1], lw=2, label="niches filled %")
                ax2.set_ylabel("% niches filled")
            else:
                ax.plot([h["gen"] + 1 for h in history], [h["overall_best"] for h in history], color=PALETTE[0], lw=2.6, label="best so far")
                ax.plot([h["gen"] + 1 for h in history], [h["mean"] for h in history], color=PALETTE[4], lw=1.6, label="population mean")
        s.figure("evolution_fitness.png", draw, title="Evolution progress", xlabel="Generation" if algorithm != "map_elites" else "Evaluations", ylabel="Fitness (metres walked, penalised)")

        if algorithm == "map_elites" and extra.get("archive"):
            arch = extra["archive"]
            def gal(ax):
                grid = np.full((5, 5), np.nan)
                for (i, j), (f, x, d) in arch.items():
                    grid[j, i] = f
                im = ax.imshow(grid, origin="lower", cmap="viridis"); ax.grid(False)
                ax.set_xlabel("leg count (low -> high)"); ax.set_ylabel("thigh length (short -> long)")
                import matplotlib.pyplot as plt; plt.colorbar(im, ax=ax, label="fitness")
            s.figure("map_elites_gallery.png", gal, size=(6.5, 5.5), title="Body-plan gallery (best per niche)")

        rendered = False
        if render:
            s.phase("Rendering", "Filming the winner and the starting body side by side")
            try:
                fw = LocomotionEnv(best, rough=roughness, seed=seed + 5000, gravity=gravity, horizon_s=14.0).rollout_gait(record=True, label="EVOLVED")
                fb = LocomotionEnv(base, rough=roughness, seed=seed + 5000, gravity=gravity, horizon_s=14.0).rollout_gait(record=True, label="DEFAULT BODY")
                n = max(len(fw["frames"]), len(fb["frames"]))
                pad = lambda fr: fr + [fr[-1]] * (n - len(fr)) if fr else [np.zeros((450, 800, 3), np.uint8)] * n
                a, b = pad(fb["frames"]), pad(fw["frames"])
                side = [np.concatenate([x, y], axis=1) for x, y in zip(a, b)]
                rendered = s.video("evolved_vs_default.mp4", side, fps=25) is not None
            except Exception as exc:
                print(f"Warning: render failed: {exc}")
        desc = best.describe()
        s.save_table("winning_traits.md", ["Trait", "Evolved", "Default body"],
                     [[k, desc[k], base.describe()[k]] for k in desc], "Evolved body plan")
        s.save_json("creature_results.json", {"algorithm": algorithm, "truncated_by_budget": truncated, "terrain_roughness": roughness, "gravity": gravity,
                                              "winner": desc, "winner_vector": best_x, "heldout": {"winner": {"mean_m": bm, "std_m": bs, "falls": bf},
                                              "default": {"mean_m": rm, "std_m": rs, "falls": rf}}, "history": history})
        verdict = "beat" if bm > rm + 0.5 * max(bs, rs) else "did not clearly beat"
        return s.finish(
            f"Evolved a {desc['n_legs']}-legged creature ({desc['est_mass_kg']} kg, leg span {desc['leg_span_m']} m) that walks "
            f"{bm:.1f} ± {bs:.1f} m on unseen terrain (falls {bf}/6) and {verdict} the default body ({rm:.1f} ± {rs:.1f} m, falls {rf}/6)."
            + (" Stopped early on time budget." if truncated else "") + ("" if rendered or not render else " (No video: renderer unavailable.)"),
            winner=desc, heldout_mean_m=bm, default_mean_m=rm, video="evolved_vs_default.mp4" if rendered else None)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_creature_evolution(algorithm: str = "cma", generations: int = 20, population: int = 12, roughness: float = 0.15,
                                   gravity: float = 9.81, seed: int = 0, budget_s: float = 120.0, render: bool = True) -> str:
            """Evolve a walking creature for given terrain and gravity (MuJoCo, about 1 minute).

            Args:
                algorithm: 'cma' (default), 'ga', or 'map_elites' (gallery of diverse body plans).
                generations: Generations (1-80).
                population: Bodies per generation (4-40).
                roughness: Terrain bumpiness 0 (flat) to 0.6 (very rugged), in metres of relief.
                gravity: Surface gravity in m/s^2 (Earth 9.81, Mars 3.71, Moon 1.62, Jupiter 24.8).
                seed: Random seed.
                budget_s: Wall-clock budget; stops early and returns the best found.
                render: Whether to render a side-by-side video.
            """
            return json.dumps(wf.run(ctx, algorithm=algorithm, generations=generations, population=population, roughness=roughness,
                                     gravity=gravity, seed=seed, budget_s=budget_s, render=render), indent=2)
        return run_creature_evolution
