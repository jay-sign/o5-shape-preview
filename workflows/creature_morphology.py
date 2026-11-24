"""Creature evolution workflow, built on agentforge's morphology genomes and optimisers (CMA-ES, genetic, MAP-Elites) with MuJoCo."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


class CreatureMorphologyWorkflow(BaseWorkflow):
    routing = "Evolve a creature's body (trunk, limbs, joints) and gait to cross rough terrain or another planet's gravity (CMA-ES, genetic algorithm or MAP-Elites), validated on unseen terrain and filmed in Blender; the default for creature evolution"
    kit = "creature_morphology"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "creature_morphology"

    @property
    def tool_name(self) -> str:
        return "run_creature_morphology"

    @property
    def title(self) -> str:
        return "Creature Morphology Evolution"

    @property
    def description(self) -> str:
        return (
            "Uses agentforge's morphology genome and evolutionary optimisers with MuJoCo: creatures made of a trunk and jointed limbs "
            "evolve their body and gait to cross a rough heightfield under a chosen gravity. Algorithms: cma, ga, map_elites (which also "
            "returns a map of body types). The best creature is validated on terrain it never saw, compared with the first "
            "generation, and filmed in Blender."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, algorithm: str = "cma", generations: int = 40, population: int = 24, roughness: float = 0.35,
            gravity: float = 9.81, film: bool = True, quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0,
            seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import creature_morphology as kit
        from kits.creature_morphology import search as S, terrain as T
        if algorithm not in S.ALGORITHMS or not (2 <= generations <= 300) or not (6 <= population <= 80) or not (0.0 <= roughness <= 1.2) \
                or not (1.0 <= gravity <= 30.0) or quality not in ("fast", "cinematic"):
            return s.refuse(f"Use algorithm {', '.join(S.ALGORITHMS)}, generations 2-300, population 6-80, roughness 0-1.2, gravity 1-30 m/s^2, quality fast|cinematic.", kit="creature_morphology")

        s.plan({"Evolving": min(150.0, generations * population * 0.05), "Validating": 4.0, "Blender Render": (35.0 if quality == "fast" else 300.0) if film else 0.01})
        s.phase("Evolving", f"{algorithm}: {generations} generations of {population}")
        res = S.evolve(algorithm, generations, population, roughness, gravity, seed, train_seeds=[seed, seed + 1], seconds=6.0, budget_s=150.0,
                       on_gen=lambda r: s.progress(f"generation {r['generation']}/{generations}: best {r['best']:.2f}", r["generation"] / generations), check=s.check_cancel)
        hist = res["history"]
        best_x = res["best_x"]

        s.phase("Validating", "terrain the creature never saw")
        held = [seed + 100 + i for i in range(6)]
        val = [T.rollout(best_x, roughness, gravity, sd, seconds=8.0) for sd in held]
        v_dist = float(np.mean([v["distance"] for v in val])); v_falls = int(sum(v["fell"] for v in val))
        lo, hi = T.bounds()
        mid = [T.rollout(0.5 * (lo + hi), roughness, gravity, sd, seconds=8.0) for sd in held]          # the unevolved mid-range body
        m_dist = float(np.mean([v["distance"] for v in mid])); m_falls = int(sum(v["fell"] for v in mid))
        first = hist[0]["gen_best"] if hist else 0.0
        genome, (hz, kph, sph) = T.split(best_x)

        s.figure("creature_progress.png", lambda ax: (ax.plot([h["generation"] for h in hist], [h["best"] for h in hist], label="best so far", color=PALETTE[0] if PALETTE else None),
                                                      ax.plot([h["generation"] for h in hist], [h["mean"] for h in hist], label="generation mean", color=PALETTE[1] if PALETTE else None), ax.legend()),
                 title=f"{algorithm}: fitness per generation", xlabel="generation", ylabel="fitness (metres, penalised)")
        if res.get("archive") is not None:
            arc = res["archive"]
            try:
                grid = np.full(tuple(arc.bins), np.nan)
                for idx, el in arc.archive.items():
                    grid[idx] = el.fitness
                s.figure("creature_map.png", lambda ax: (ax.imshow(grid.T, origin="lower", aspect="auto", extent=(1, 60, 2, 6)),),
                         title="MAP-Elites: best fitness per body type", xlabel="body mass (kg)", ylabel="limbs")
            except Exception as exc:
                s.progress(f"body map skipped: {type(exc).__name__}")
        body = {"trunk_length_m": round(genome.trunk_length, 2), "limbs": int(genome.num_limbs), "limb_lengths_m": [round(genome.limb_length_1, 2), round(genome.limb_length_2, 2)],
                "mass_kg": round(val[0]["mass"], 1), "gait_hz": round(hz, 2)}
        s.save_table("creature_best.md", ["trait", "value"], [[k, json.dumps(v) if isinstance(v, list) else v] for k, v in body.items()] +
                     [["distance on unseen terrain (m)", round(v_dist, 2)], ["falls on unseen terrain", f"{v_falls}/{len(held)}"],
                                                                                     ["unevolved body: distance (m)", round(m_dist, 2)], ["unevolved body: falls", f"{m_falls}/{len(held)}"]], title="Best creature")
        metrics = {"best_fitness": res["best_fitness"], "first_gen_best": first, "unseen_distance_m": v_dist, "unseen_falls": v_falls, "unevolved_distance_m": m_dist, "unevolved_falls": m_falls, "evaluations": res["evaluations"]}
        s.record("creature", {"algorithm": algorithm, "roughness": roughness, "gravity": gravity}, algorithm, {"generations": generations}, metrics, seed=seed, stage="evaluation")

        video = None
        if film:
            from shape_tools.film import film_trajectory
            s.check_cancel()          # a stop here keeps everything made so far and skips the long render
            s.phase("Blender Render", f"{quality} quality")
            show = max(val, key=lambda v: v["distance"])
            ro = T.rollout(best_x, roughness, gravity, held[val.index(show)], seconds=8.0, record=True)
            out = film_trajectory(s, ro["trajectory"], quality=quality, width=width, height=height, max_frames=max_frames, kit="creature_morphology")
            video = out.get("video") if out["ok"] else None
            if not out["ok"]:
                s.progress("The film did not render: " + out["error"][-200:])
        s.save_json("creature_morphology.json", {"settings": {"algorithm": algorithm, "generations": generations, "roughness": roughness, "gravity": gravity}, "body": body, "metrics": metrics, "history": hist})
        trunc = " (stopped at the time budget)" if res["truncated"] else ""
        qc = kit.KIT.run_check(metrics)
        if not qc["ok"]:
            s.progress("Quality check: " + "; ".join(qc["issues"]))
        s.headline([(f"{res['best_fitness']:.2f}", f"best fitness (from {first:.2f})"), (f"{v_dist:.1f} m", "average walk on unseen terrain"), (str(v_falls), "falls on unseen terrain"), (f"{m_dist:.1f} m", "walked by the unevolved body")])
        return s.finish(f"{algorithm} evolved a {body['limbs']}-limbed creature ({body['mass_kg']} kg) over {len(hist)} generations{trunc}: best fitness {first:.2f} in the first generation to "
                        f"{res['best_fitness']:.2f}. On {len(held)} unseen terrains it walked {v_dist:.1f} m on average and fell {v_falls} times; the unevolved mid-range body walked {m_dist:.1f} m and fell {m_falls} times.", video=video, body=body, metrics=metrics, check=qc)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_creature_morphology(algorithm: str = "cma", generations: int = 40, population: int = 24, roughness: float = 0.35, gravity: float = 9.81,
                                    film: bool = True, quality: str = "fast", seed: int = 0) -> str:
            """Evolve a creature's body and gait to cross rough terrain.

            Args:
                algorithm: cma, ga or map_elites.
                generations: Generations (2-300).
                population: Population or batch size (6-80).
                roughness: Terrain relief (0 flat, 1.2 very rough).
                gravity: Gravity in m/s^2 (1-30; Moon 1.62, Earth 9.81, Mars 3.71).
                film: Render a Blender film of the best creature.
                quality: fast or cinematic.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, algorithm=algorithm, generations=generations, population=population, roughness=roughness, gravity=gravity,
                                     film=film, quality=quality, seed=seed), indent=2, default=str)
        return run_creature_morphology
