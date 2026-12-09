"""Soft-body slime & articulated obstacle-race evolution workflow (built on agentforge.evolve.slime & creatures)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import PALETTE, Session
from .base import BaseWorkflow, WorkflowContext

MODES = ("slime", "spine_creatures")


class SlimeRaceWorkflow(BaseWorkflow):
    routing = (
        "Soft-body breathing voxel slimes OR articulated spine-and-legged MuJoCo creatures evolving across a hard obstacle "
        "race course (ripples, stairs, trench, rubble, climb, boulders), with an interactive 3D Three.js race viewer"
    )
    kit = "slime"

    @property
    def id(self) -> str:
        return "slime_race"

    @property
    def tool_name(self) -> str:
        return "run_slime_race"

    @property
    def title(self) -> str:
        return "Slime & Creature Obstacle Race"

    @property
    def description(self) -> str:
        return (
            "Evolves either soft-body breathing voxel slimes ('slime') or multi-segment spine-and-legged MuJoCo creatures "
            "('spine_creatures') across a multi-obstacle course using species-protected mu+lambda evolution. Returns fitness "
            "and distance charts, species distribution tables, and an interactive offline 3D Three.js race replay page."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, mode: str = "slime", generations: int = 16, population: int = 24,
            scale: float = 1.0, duration: float = 10.0, top_k: int = 6, seed: int = 7, workers: int = 1, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import base as kits_base
        import kits.slime  # noqa: F401

        if mode not in MODES or not (2 <= int(generations) <= 300) or not (6 <= int(population) <= 160) or not (0.2 <= float(scale) <= 2.0):
            return s.refuse(f"Use mode {', '.join(MODES)}; generations 2-300; population 6-160; scale 0.2-2.0.", kit="slime")

        generations = int(generations)
        population = int(population)
        top_k = min(int(top_k), population)
        workers = max(1, int(workers))

        if mode == "slime":
            from agentforge.evolve.slime import engine as E, evolve_slimes
            from agentforge.evolve.slime.page import build_slime_page

            s.plan({"Building course": 0.5, "Evolving slimes": 6.0, "Interactive 3D page": 1.0})
            s.phase("Building course", f"scale {scale:g}")
            course = E.build_sdf(E.make_course(seed=int(seed), scale=float(scale)))
            s.phase("Evolving slimes", f"{generations} generations x {population} slimes")
            study = evolve_slimes(
                generations=generations, population=population, seed=int(seed), course=course,
                top_k=top_k, workers=workers,
                progress=lambda msg: s.progress(msg, 0.5),
                check=lambda _st: s.check_cancel(),
            )
            s.phase("Interactive 3D page", "building Three.js slime evolution page")
            page_name = "slime_evolution.html"
            build_slime_page(study, s.path(page_name), title="Slime Creatures Race")
            s._note(page_name)

            champ = study.creatures[study.champion]
            gens_x = list(range(1, len(study.generations) + 1))
            bests = [g["best"] for g in study.generations]
            means = [g["mean"] for g in study.generations]
            recs = [g["record"] for g in study.generations]
            species_names = list(E.SPECIES_NAMES)
            last_sp = study.generations[-1]["species"] if study.generations else [0] * 5
            best_dist = float(study.generations[-1]["record"]) if study.generations else 0.0
            finished_cnt = sum(1 for c in study.creatures.values() if c.get("finished"))
            s.figure("slime_progress.png",
                     lambda ax: (ax.plot(gens_x, recs, label="furthest distance (m)", color=PALETTE[0] if PALETTE else "#2563eb", lw=2.2),
                                 ax.plot(gens_x, bests, label="generation best fitness", color=PALETTE[1] if PALETTE else "#d97706", ls="--"),
                                 ax.plot(gens_x, means, label="population mean", color="#64748b", ls=":"),
                                 ax.legend()),
                     title="Slime Obstacle Race Evolution", xlabel="generation", ylabel="metres / fitness")
            s.figure("slime_species.png",
                     lambda ax: ax.bar(species_names, last_sp, color=PALETTE[:5] if PALETTE else None),
                     title="Final Generation Morphologies", ylabel="population share")
            s.save_table("slime_summary.md",
                         ["species", "final count"],
                         [[sp, int(cnt)] for sp, cnt in zip(species_names, last_sp)],
                         title=f"Slime Race ({generations} gens x {population} pop, scale {scale:g})")
            qc = kits_base.get("slime").run_check({"best_progress_m": best_dist, "generations": generations})
            s.save_json("slime_results.json", {
                "mode": "slime", "generations": generations, "population": population,
                "best_distance_m": best_dist, "champion_species": species_names[champ["species"]],
                "champion_cells": champ["cells"], "finished_count": finished_cnt, "check": qc,
            })
            s.record("slime_race", {"mode": "slime", "generations": generations, "population": population, "scale": scale},
                     "slime_course", {"scale": scale},
                     {"best_distance_m": best_dist, "best_fitness": bests[-1] if bests else 0.0}, seed=int(seed), stage="evaluation")
            s.headline([
                (f"{best_dist:.2f} m", "furthest distance reached"),
                (species_names[champ["species"]], "champion morphology"),
                (f"{champ['cells']}", "voxel cells in champion"),
                (f"{generations}x{population}", "search budget"),
            ], next_steps="Open slime_evolution.html for interactive 3D replay across generations; try scale=1.3 for steep climb stress")
            return s.finish(
                f"Soft-body slime race evolved over {generations} generations (pop {population}): best distance {best_dist:.2f} m "
                f"by a {species_names[champ['species']]} ({champ['cells']} cells). Open slime_evolution.html to watch the 3D WebGL race.",
                check=qc, page=page_name, best_distance_m=best_dist,
            )

        # Spine + legged MuJoCo obstacle race
        from agentforge.evolve.creatures import SPECIES_NAMES as CR_SPECIES, evolve_creatures, make_course
        from agentforge.evolve.creature_page import build_creature_page

        s.plan({"Building course": 0.5, "Evolving creatures": 6.0, "Interactive 3D page": 1.0})
        s.phase("Building course", f"difficulty {scale:g}")
        course = make_course(seed=int(seed), difficulty=float(scale))
        s.phase("Evolving creatures", f"{generations} generations x {population} creatures")
        study = evolve_creatures(
            generations=generations, population=population, seed=int(seed), duration=float(duration),
            course=course, top_k=top_k, workers=workers,
            progress=lambda msg: s.progress(msg, 0.5),
            check=lambda: s.check_cancel(),
        )
        s.phase("Interactive 3D page", "building Three.js creature evolution page")
        page_name = "creature_evolution.html"
        build_creature_page(study, s.path(page_name), title="Creature Obstacle Race")
        s._note(page_name)

        champ = study.creatures[study.champion]
        gens_x = list(range(1, len(study.generations) + 1))
        recs = [g["record"] for g in study.generations]
        last_sp = study.generations[-1]["species"] if study.generations else [0] * len(CR_SPECIES)
        best_dist = float(study.generations[-1]["record"]) if study.generations else 0.0
        s.figure("slime_progress.png",
                 lambda ax: (ax.plot(gens_x, recs, label="furthest progress (m)", color=PALETTE[0] if PALETTE else "#2563eb", lw=2.2),
                             ax.plot(gens_x, [g["best"] for g in study.generations], label="gen best fitness", color=PALETTE[1] if PALETTE else "#d97706", ls="--"),
                             ax.legend()),
                 title="Spine-Leg Creature Obstacle Race", xlabel="generation", ylabel="metres / fitness")
        s.figure("slime_species.png",
                 lambda ax: ax.bar(list(CR_SPECIES), last_sp, color=PALETTE[:5] if PALETTE else None),
                 title="Body Architecture Distribution", ylabel="count")
        qc = kits_base.get("slime").run_check({"best_progress_m": best_dist, "generations": generations})
        s.save_json("slime_results.json", {
            "mode": "spine_creatures", "generations": generations, "population": population,
            "best_distance_m": best_dist, "champion_species": CR_SPECIES[champ["species"]], "check": qc,
        })
        s.record("spine_creatures", {"mode": "spine_creatures", "generations": generations, "population": population, "scale": scale},
                 "obstacle_course", {"difficulty": scale},
                 {"best_distance_m": best_dist}, seed=int(seed), stage="evaluation")
        s.headline([
            (f"{best_dist:.2f} m", "furthest course progress"),
            (CR_SPECIES[champ["species"]], "champion architecture"),
            (f"{len(champ['genome']['legs'])}", "leg pairs"),
            (f"{generations}x{population}", "evolution budget"),
        ], next_steps="Open creature_evolution.html to inspect the MuJoCo obstacle race in 3D")
        return s.finish(
            f"Spine-and-legged MuJoCo race evolved over {generations} generations (pop {population}): best distance {best_dist:.2f} m "
            f"by a {CR_SPECIES[champ['species']]}. Open creature_evolution.html for interactive 3D playback.",
            check=qc, page=page_name, best_distance_m=best_dist,
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_slime_race(mode: str = "slime", generations: int = 16, population: int = 24,
                           scale: float = 1.0, duration: float = 10.0, top_k: int = 6, seed: int = 7) -> str:
            """Evolve 3D soft-body slimes or articulated spine creatures to race across an obstacle course with an interactive Three.js replay.

            Args:
                mode: 'slime' (voxel muscle lattice) or 'spine_creatures' (MuJoCo spine+leg obstacle race).
                generations: Number of evolution generations (2-300).
                population: Individuals per generation (6-160).
                scale: Obstacle height / difficulty multiplier (0.2-2.0).
                duration: Rollout seconds per individual in spine_creatures mode.
                top_k: Champions stored per generation for the interactive 3D replay page.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, mode=mode, generations=generations, population=population,
                                     scale=scale, duration=duration, top_k=top_k, seed=seed), indent=2, default=str)
        return run_slime_race
