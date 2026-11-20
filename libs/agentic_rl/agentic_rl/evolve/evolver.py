"""High-level Evolver facade for evolutionary optimization and creature co-evolution."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence
import numpy as np

from .cma_es import CMAES
from .ga import GeneticAlgorithm
from .map_elites import MAPElites
from .morphology import MorphologyGenome, evaluate_creature_locomotion


@dataclass
class EvolutionOutcome:
    """Results from an evolutionary search run."""

    algorithm: str
    best_fitness: float
    best_genome: Any
    history: list[dict[str, Any]] = field(default_factory=list)
    archive: Any | None = None

    def export_mjcf(self, path: str | Path) -> Path:
        """Export best creature MJCF XML if the genome is a MorphologyGenome."""
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(self.best_genome, MorphologyGenome):
            xml = self.best_genome.to_mjcf()
        elif hasattr(self.best_genome, "to_mjcf"):
            xml = self.best_genome.to_mjcf()
        else:
            genome = MorphologyGenome.from_vector(self.best_genome)
            xml = genome.to_mjcf()
        target.write_text(xml, encoding="utf-8")
        return target


class Evolver:
    """Intuitive evolutionary optimization orchestrator."""

    def __init__(
        self,
        algorithm: str = "MAP-Elites",
        dim: int | None = None,
        bounds: tuple[Sequence[float], Sequence[float]] | None = None,
        search_space: str = "custom",
        fitness_fn: Callable[[Any], float] | None = None,
        behavior_descriptors: Sequence[str] | None = None,
        population_size: int = 40,
        seed: int = 42,
    ) -> None:
        self.algorithm = algorithm.lower()
        self.search_space = search_space.lower()
        self.fitness_fn = fitness_fn
        self.population_size = population_size
        self.seed = seed

        if self.search_space == "morphology":
            low, high = MorphologyGenome.get_bounds()
            self.dim = len(low)
            self.bounds = (low, high)
            if self.fitness_fn is None:
                self.fitness_fn = lambda g: evaluate_creature_locomotion(g)["fitness"]
            self.behavior_descriptors = behavior_descriptors or ["mass", "num_limbs"]
        else:
            if dim is None or bounds is None:
                raise ValueError("dim and bounds are required when search_space is not 'morphology'")
            self.dim = dim
            self.bounds = bounds
            self.behavior_descriptors = behavior_descriptors or []

    def run(
        self,
        generations: int = 30,
        eval_steps: int = 400,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> EvolutionOutcome:
        """Run evolutionary optimization."""
        history = []

        def eval_wrapper(x: np.ndarray) -> tuple[float, list[float]]:
            if self.search_space == "morphology":
                genome = MorphologyGenome.from_vector(x)
                res = evaluate_creature_locomotion(genome, steps=eval_steps)
                desc = [res.get(d, 0.0) for d in self.behavior_descriptors]
                return res["fitness"], desc
            else:
                fit = self.fitness_fn(x)
                return fit, []

        if self.algorithm in {"cma-es", "cmaes", "cma"}:
            mid = 0.5 * (self.bounds[0] + self.bounds[1])
            sigma = 0.2 * np.mean(self.bounds[1] - self.bounds[0])
            opt = CMAES(mid, sigma=float(sigma), bounds=self.bounds, population_size=self.population_size, seed=self.seed)

            for gen in range(1, generations + 1):
                candidates = opt.ask()
                fits = [eval_wrapper(c)[0] for c in candidates]
                opt.tell(candidates, fits)
                record = {"generation": gen, "best_fitness": opt.best_fitness, "mean_fitness": float(np.mean(fits))}
                history.append(record)
                if progress_callback:
                    progress_callback(record)

            best_g = MorphologyGenome.from_vector(opt.best_x) if self.search_space == "morphology" else opt.best_x
            return EvolutionOutcome("cma-es", opt.best_fitness, best_g, history)

        elif self.algorithm in {"ga", "genetic_algorithm"}:
            opt = GeneticAlgorithm(self.dim, self.bounds, population_size=self.population_size, seed=self.seed)

            for gen in range(1, generations + 1):
                candidates = opt.ask()
                fits = [eval_wrapper(c)[0] for c in candidates]
                opt.tell(fits)
                record = {"generation": gen, "best_fitness": opt.best_fitness, "mean_fitness": float(np.mean(fits))}
                history.append(record)
                if progress_callback:
                    progress_callback(record)

            best_g = MorphologyGenome.from_vector(opt.best_individual) if self.search_space == "morphology" else opt.best_individual
            return EvolutionOutcome("ga", opt.best_fitness, best_g, history)

        elif self.algorithm in {"map-elites", "map_elites", "qd"}:
            # Default descriptor ranges: mass in [1.0, 50.0], limbs in [2, 6]
            ranges = [(1.0, 60.0), (2.0, 6.0)] if self.search_space == "morphology" else [(0.0, 1.0)]
            bins = [10, 5] if self.search_space == "morphology" else [10]

            opt = MAPElites(self.dim, self.bounds, descriptor_ranges=ranges, bins=bins, seed=self.seed)

            total_evals = generations * self.population_size
            opt.run(
                eval_fn=eval_wrapper,
                iterations=total_evals,
                initial_random_samples=min(50, total_evals // 2),
                callback=lambda step, cov, best_f: history.append({"step": step, "coverage": cov, "best_fitness": best_f}),
                callback_interval=max(10, total_evals // 10),
            )

            best_elite = opt.get_best()
            best_fit = best_elite.fitness if best_elite else -1e9
            best_vec = best_elite.genome if best_elite else opt.low
            best_g = MorphologyGenome.from_vector(best_vec) if self.search_space == "morphology" else best_vec
            return EvolutionOutcome("map-elites", best_fit, best_g, history, archive=opt)

        else:
            raise ValueError(f"unknown evolutionary algorithm: {self.algorithm}")


__all__ = ["EvolutionOutcome", "Evolver"]
