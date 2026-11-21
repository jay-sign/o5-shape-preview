"""Genetic Algorithm (GA) with tournament selection, SBX crossover, and polynomial mutation.

Designed for robust evolutionary search over continuous, bounded, or discrete
structural genomes (e.g. creature limb parameters, neural weights).
"""
from __future__ import annotations

import math
from typing import Callable, Sequence
import numpy as np


class GeneticAlgorithm:
    """Genetic Algorithm optimizer."""

    def __init__(
        self,
        dim: int,
        bounds: tuple[Sequence[float], Sequence[float]],
        population_size: int = 50,
        elite_count: int = 2,
        tournament_size: int = 3,
        crossover_prob: float = 0.9,
        mutation_prob: float | None = None,
        eta_c: float = 15.0,
        eta_m: float = 20.0,
        seed: int | None = None,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.dim = dim
        self.low = np.asarray(bounds[0], dtype=np.float64)
        self.high = np.asarray(bounds[1], dtype=np.float64)
        self.pop_size = population_size
        self.elite_count = elite_count
        self.tournament_size = tournament_size
        self.crossover_prob = crossover_prob
        self.mutation_prob = mutation_prob if mutation_prob is not None else 1.0 / dim
        self.eta_c = eta_c
        self.eta_m = eta_m

        # Initialize uniform population within bounds
        self.population = self.rng.uniform(self.low, self.high, size=(self.pop_size, self.dim))
        self.fitnesses = np.full(self.pop_size, -math.inf)
        self.generation = 0
        self.best_individual = np.copy(self.population[0])
        self.best_fitness = -math.inf

    def ask(self) -> list[np.ndarray]:
        """Return the current candidate population to evaluate."""
        return [np.copy(ind) for ind in self.population]

    def tell(self, fitnesses: Sequence[float]) -> None:
        """Receive evaluated fitnesses and breed the next generation."""
        self.generation += 1
        self.fitnesses = np.asarray(fitnesses, dtype=np.float64)

        order = np.argsort(-self.fitnesses)
        self.population = self.population[order]
        self.fitnesses = self.fitnesses[order]

        if self.fitnesses[0] > self.best_fitness:
            self.best_fitness = float(self.fitnesses[0])
            self.best_individual = np.copy(self.population[0])

        new_population = []
        # 1. Elitism: retain top performers
        for i in range(min(self.elite_count, self.pop_size)):
            new_population.append(np.copy(self.population[i]))

        # 2. Tournament selection & breeding
        while len(new_population) < self.pop_size:
            p1 = self._tournament_select()
            p2 = self._tournament_select()

            if self.rng.random() < self.crossover_prob:
                c1, c2 = self._sbx_crossover(p1, p2)
            else:
                c1, c2 = np.copy(p1), np.copy(p2)

            c1 = self._polynomial_mutate(c1)
            new_population.append(c1)
            if len(new_population) < self.pop_size:
                c2 = self._polynomial_mutate(c2)
                new_population.append(c2)

        self.population = np.asarray(new_population, dtype=np.float64)

    def _tournament_select(self) -> np.ndarray:
        idxs = self.rng.choice(self.pop_size, size=self.tournament_size, replace=False)
        best_idx = idxs[np.argmax(self.fitnesses[idxs])]
        return self.population[best_idx]

    def _sbx_crossover(self, p1: np.ndarray, p2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Simulated Binary Crossover (SBX)."""
        c1, c2 = np.copy(p1), np.copy(p2)
        for i in range(self.dim):
            if self.rng.random() <= 0.5 and abs(p1[i] - p2[i]) > 1e-14:
                y1 = min(p1[i], p2[i])
                y2 = max(p1[i], p2[i])
                yl, yu = self.low[i], self.high[i]
                rand = self.rng.random()

                beta = 1.0 + (2.0 * (y1 - yl) / (y2 - y1))
                alpha = 2.0 - (beta ** -(self.eta_c + 1.0))
                if rand <= (1.0 / alpha):
                    beta_q = (rand * alpha) ** (1.0 / (self.eta_c + 1.0))
                else:
                    beta_q = (1.0 / (2.0 - rand * alpha)) ** (1.0 / (self.eta_c + 1.0))
                c1[i] = 0.5 * ((y1 + y2) - beta_q * (y2 - y1))

                beta = 1.0 + (2.0 * (yu - y2) / (y2 - y1))
                alpha = 2.0 - (beta ** -(self.eta_c + 1.0))
                if rand <= (1.0 / alpha):
                    beta_q = (rand * alpha) ** (1.0 / (self.eta_c + 1.0))
                else:
                    beta_q = (1.0 / (2.0 - rand * alpha)) ** (1.0 / (self.eta_c + 1.0))
                c2[i] = 0.5 * ((y1 + y2) + beta_q * (y2 - y1))

                c1[i] = np.clip(c1[i], yl, yu)
                c2[i] = np.clip(c2[i], yl, yu)
        return c1, c2

    def _polynomial_mutate(self, ind: np.ndarray) -> np.ndarray:
        """Polynomial Mutation."""
        mutated = np.copy(ind)
        for i in range(self.dim):
            if self.rng.random() < self.mutation_prob:
                y = mutated[i]
                yl, yu = self.low[i], self.high[i]
                delta1 = (y - yl) / (yu - yl + 1e-12)
                delta2 = (yu - y) / (yu - yl + 1e-12)
                rand = self.rng.random()
                mut_pow = 1.0 / (self.eta_m + 1.0)
                if rand <= 0.5:
                    xy = 1.0 - delta1
                    val = 2.0 * rand + (1.0 - 2.0 * rand) * (xy ** (self.eta_m + 1.0))
                    delta_q = (val ** mut_pow) - 1.0
                else:
                    xy = 1.0 - delta2
                    val = 2.0 * (1.0 - rand) + 2.0 * (rand - 0.5) * (xy ** (self.eta_m + 1.0))
                    delta_q = 1.0 - (val ** mut_pow)
                mutated[i] = np.clip(y + delta_q * (yu - yl), yl, yu)
        return mutated


def ga_optimize(
    objective: Callable[[np.ndarray], float],
    dim: int,
    bounds: tuple[Sequence[float], Sequence[float]],
    generations: int = 50,
    population_size: int = 50,
    seed: int = 42,
    callback: Callable[[int, float, np.ndarray], None] | None = None,
) -> tuple[np.ndarray, float]:
    """Convenience runner for Genetic Algorithm optimization."""
    ga = GeneticAlgorithm(dim, bounds, population_size=population_size, seed=seed)
    for gen in range(1, generations + 1):
        candidates = ga.ask()
        fitnesses = [objective(x) for x in candidates]
        ga.tell(fitnesses)
        if callback is not None:
            callback(gen, ga.best_fitness, ga.best_individual)
    return ga.best_individual, ga.best_fitness


__all__ = ["GeneticAlgorithm", "ga_optimize"]
