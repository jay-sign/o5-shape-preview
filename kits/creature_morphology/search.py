"""Drive agentforge's CMA-ES, genetic algorithm and MAP-Elites on the rough-terrain creature task, one generation at a time.

Going generation by generation (rather than agentforge's one-shot ``Evolver.run``) lets the workflow report progress, honour
cancellation and a time budget, and record the progress curve. The optimisers themselves are agentforge's.
"""
from __future__ import annotations

import time
from typing import Callable

import numpy as np

import libs_path  # noqa: F401
from . import terrain as T

ALGORITHMS = ("cma", "ga", "map_elites")


class OutOfBudget(Exception):
    pass


def evolve(algorithm: str, generations: int, population: int, roughness: float, gravity: float, seed: int,
           train_seeds, seconds: float = 6.0, budget_s: float = 90.0, on_gen: Callable[[dict], None] | None = None,
           check: Callable[[], None] | None = None) -> dict:
    """Returns {history, best_x, best_fitness, archive (map_elites only), truncated}."""
    from agentforge.evolve import CMAES, GeneticAlgorithm, MAPElites
    low, high = T.bounds()
    t0 = time.time()
    cache: dict[bytes, tuple[float, dict]] = {}

    def score(x) -> tuple[float, dict]:
        if check:
            check()
        if time.time() - t0 > budget_s:
            raise OutOfBudget()
        x = np.clip(x, low, high)
        key = x.tobytes()
        if key not in cache:
            cache[key] = T.fitness(x, roughness, gravity, train_seeds, seconds)
        return cache[key]

    history: list[dict] = []
    best = {"x": None, "f": -np.inf}
    truncated = False
    archive = None

    def log(gen: int, fits, extra: dict | None = None):
        rec = {"generation": gen, "best": float(best["f"]), "gen_best": float(np.max(fits)), "mean": float(np.mean(fits)),
               "elapsed_s": round(time.time() - t0, 1), **(extra or {})}
        history.append(rec)
        if on_gen:
            on_gen(rec)

    def note(x, f):
        if f > best["f"]:
            best["x"], best["f"] = np.array(x, float), float(f)

    try:
        if algorithm == "cma":
            opt = CMAES(0.5 * (low + high), sigma=0.2 * float(np.mean(high - low)), bounds=(low, high),
                        population_size=population, seed=seed)
            for g in range(1, generations + 1):
                cands = opt.ask()
                fits = []
                for c in cands:
                    f, _ = score(c); fits.append(f); note(np.clip(c, low, high), f)
                opt.tell(cands, fits)
                log(g, fits)
        elif algorithm == "ga":
            opt = GeneticAlgorithm(len(low), (low, high), population_size=population, seed=seed)
            for g in range(1, generations + 1):
                cands = opt.ask()
                fits = []
                for c in cands:
                    f, _ = score(c); fits.append(f); note(c, f)
                opt.tell(fits)
                log(g, fits)
        else:
            archive = MAPElites(len(low), (low, high), descriptor_ranges=[(1.0, 60.0), (2.0, 6.0)], bins=[8, 5],
                                mutation_sigma=0.12, seed=seed)
            for _ in range(population):                       # random seeding, as in agentforge's Evolver
                x = archive.rng.uniform(low, high)
                f, info = score(x); archive.add(x, f, (info["mass"], info["limbs"])); note(x, f)
            for g in range(1, generations + 1):
                fits = []
                for _ in range(population):
                    parent = archive.sample_elite()
                    child = archive.mutate(parent.genome)
                    f, info = score(child)
                    archive.add(child, f, (info["mass"], info["limbs"])); note(child, f); fits.append(f)
                log(g, fits, {"coverage": archive.coverage, "qd_score": archive.qd_score})
    except OutOfBudget:
        truncated = True
    if best["x"] is None:
        raise RuntimeError("time budget ran out before the first evaluation finished")
    return {"history": history, "best_x": best["x"], "best_fitness": best["f"], "archive": archive, "truncated": truncated,
            "evaluations": len(cache)}
