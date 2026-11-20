"""Multi-dimensional Archive of Phenotypic Elites (MAP-Elites).

Quality-Diversity (QD) evolutionary algorithm that explores and populates a
high-dimensional behavioral space, maintaining a diverse archive of the highest-performing
solutions across different phenotypic niches.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Sequence
import numpy as np


class Elite:
    """A high-performing individual in a behavioral niche."""

    def __init__(self, genome: np.ndarray, fitness: float, descriptor: Sequence[float]) -> None:
        self.genome = np.asarray(genome, dtype=np.float64)
        self.fitness = float(fitness)
        self.descriptor = tuple(float(d) for d in descriptor)


class MAPElites:
    """MAP-Elites Quality-Diversity archive and optimizer."""

    def __init__(
        self,
        dim: int,
        bounds: tuple[Sequence[float], Sequence[float]],
        descriptor_ranges: Sequence[tuple[float, float]],
        bins: Sequence[int],
        mutation_sigma: float = 0.1,
        seed: int | None = None,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.dim = dim
        self.low = np.asarray(bounds[0], dtype=np.float64)
        self.high = np.asarray(bounds[1], dtype=np.float64)
        self.desc_ranges = [tuple(r) for r in descriptor_ranges]
        self.bins = tuple(bins)
        self.mutation_sigma = mutation_sigma

        # Archive storage: maps index tuple -> Elite
        self.archive: dict[tuple[int, ...], Elite] = {}
        self.total_evaluations = 0

    @property
    def total_cells(self) -> int:
        return int(np.prod(self.bins))

    @property
    def coverage(self) -> float:
        """Fraction of behavioral niches occupied."""
        return len(self.archive) / self.total_cells

    @property
    def qd_score(self) -> float:
        """Sum of fitnesses across all elites in the archive."""
        return sum(elite.fitness for elite in self.archive.values())

    def get_best(self) -> Elite | None:
        """Return the highest-fitness individual across all niches."""
        if not self.archive:
            return None
        return max(self.archive.values(), key=lambda e: e.fitness)

    def _get_bin_index(self, descriptor: Sequence[float]) -> tuple[int, ...]:
        """Convert continuous behavior descriptor to discrete bin coordinates."""
        coords = []
        for val, (min_val, max_val), n_bins in zip(descriptor, self.desc_ranges, self.bins):
            clamped = max(min_val, min(max_val - 1e-9, float(val)))
            norm = (clamped - min_val) / (max_val - min_val)
            bin_idx = int(norm * n_bins)
            coords.append(bin_idx)
        return tuple(coords)

    def add(self, genome: np.ndarray, fitness: float, descriptor: Sequence[float]) -> bool:
        """Try to add or update an individual in the archive. Returns True if accepted."""
        self.total_evaluations += 1
        bin_coords = self._get_bin_index(descriptor)
        if bin_coords not in self.archive or fitness > self.archive[bin_coords].fitness:
            self.archive[bin_coords] = Elite(genome, fitness, descriptor)
            return True
        return False

    def sample_elite(self) -> Elite:
        """Uniformly sample an existing elite from the archive."""
        if not self.archive:
            raise ValueError("archive is empty")
        keys = list(self.archive.keys())
        choice_key = keys[self.rng.choice(len(keys))]
        return self.archive[choice_key]

    def mutate(self, genome: np.ndarray) -> np.ndarray:
        """Gaussian mutation clamped to domain bounds."""
        noise = self.rng.normal(0.0, self.mutation_sigma * (self.high - self.low), size=self.dim)
        return np.clip(genome + noise, self.low, self.high)

    def run(
        self,
        eval_fn: Callable[[np.ndarray], tuple[float, Sequence[float]]],
        iterations: int = 1000,
        initial_random_samples: int = 100,
        callback: Callable[[int, float, float], None] | None = None,
        callback_interval: int = 100,
    ) -> None:
        """Execute MAP-Elites exploration loop.

        eval_fn: receives genome -> returns (fitness, behavior_descriptor)
        """
        # Phase 1: Random initial sampling to bootstrap archive
        for _ in range(initial_random_samples):
            random_genome = self.rng.uniform(self.low, self.high)
            fit, desc = eval_fn(random_genome)
            self.add(random_genome, fit, desc)

        # Phase 2: Elite variation loop
        for step in range(1, iterations + 1):
            parent = self.sample_elite()
            child = self.mutate(parent.genome)
            fit, desc = eval_fn(child)
            self.add(child, fit, desc)

            if callback and (step % callback_interval == 0 or step == iterations):
                best = self.get_best()
                callback(step, self.coverage, best.fitness if best else -1e9)

    def save_archive_json(self, path: str | Path) -> Path:
        """Save archive summary and solutions to JSON."""
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "coverage": self.coverage,
            "total_cells": self.total_cells,
            "occupied_cells": len(self.archive),
            "qd_score": self.qd_score,
            "elites": [
                {
                    "bin": list(k),
                    "fitness": elite.fitness,
                    "descriptor": list(elite.descriptor),
                    "genome": elite.genome.tolist(),
                }
                for k, elite in self.archive.items()
            ],
        }
        target.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return target


__all__ = ["Elite", "MAPElites"]
