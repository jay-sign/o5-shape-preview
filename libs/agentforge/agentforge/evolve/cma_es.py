"""Covariance Matrix Adaptation Evolution Strategy (CMA-ES).

Pure NumPy implementation of Hansen's standard CMA-ES for high-dimensional,
non-linear continuous parameter optimization. Features an ask/tell interface
for seamless integration with distributed or parallel evaluation loops.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence
import numpy as np


class CMAES:
    """Covariance Matrix Adaptation Evolution Strategy."""

    def __init__(
        self,
        mean: Sequence[float] | np.ndarray,
        sigma: float,
        bounds: tuple[Sequence[float], Sequence[float]] | None = None,
        population_size: int | None = None,
        seed: int | None = None,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.mean = np.asarray(mean, dtype=np.float64)
        self.dim = len(self.mean)
        self.sigma = float(sigma)
        self.bounds = bounds

        # Population size lambda and recombination weights mu
        if population_size is None:
            self.pop_size = 4 + int(3 * math.log(self.dim))
        else:
            self.pop_size = population_size

        self.mu = self.pop_size // 2
        weights = math.log(self.mu + 0.5) - np.log(np.arange(1, self.mu + 1))
        self.weights = weights / np.sum(weights)
        self.mueff = (np.sum(self.weights) ** 2) / np.sum(self.weights ** 2)

        # Adaptation parameters
        self.cc = (4.0 + self.mueff / self.dim) / (self.dim + 4.0 + 2.0 * self.mueff / self.dim)
        self.cs = (self.mueff + 2.0) / (self.dim + self.mueff + 5.0)
        self.c1 = 2.0 / ((self.dim + 1.3) ** 2 + self.mueff)
        self.cmu = min(1.0 - self.c1, 2.0 * (self.mueff - 2.0 + 1.0 / self.mueff) / ((self.dim + 2.0) ** 2 + self.mueff))
        self.damps = 1.0 + 2.0 * max(0.0, math.sqrt((self.mueff - 1.0) / (self.dim + 1.0)) - 1.0) + self.cs

        # Dynamic strategy parameters
        self.pc = np.zeros(self.dim, dtype=np.float64)
        self.ps = np.zeros(self.dim, dtype=np.float64)
        self.B = np.eye(self.dim, dtype=np.float64)
        self.D = np.ones(self.dim, dtype=np.float64)
        self.C = np.eye(self.dim, dtype=np.float64)
        self.chiN = math.sqrt(self.dim) * (1.0 - 1.0 / (4.0 * self.dim) + 1.0 / (21.0 * (self.dim ** 2)))

        self.generation = 0
        self.best_x = np.copy(self.mean)
        self.best_fitness = -math.inf
        self._current_population: list[np.ndarray] = []

    def ask(self) -> list[np.ndarray]:
        """Generate a new candidate population."""
        self._current_population = []
        for _ in range(self.pop_size):
            z = self.rng.standard_normal(self.dim)
            # y = B * D * z
            y = self.B @ (self.D * z)
            x = self.mean + self.sigma * y

            # Clamp to bounds if supplied
            if self.bounds is not None:
                low, high = self.bounds
                x = np.clip(x, low, high)

            self._current_population.append(x)
        return [np.copy(x) for x in self._current_population]

    def tell(self, solutions: Sequence[np.ndarray], fitnesses: Sequence[float]) -> None:
        """Update covariance matrix and mean from evaluated candidate fitnesses."""
        self.generation += 1
        sols = np.asarray(solutions, dtype=np.float64)
        fits = np.asarray(fitnesses, dtype=np.float64)

        # Sort solutions by descending fitness (maximization)
        order = np.argsort(-fits)
        sorted_sols = sols[order]
        sorted_fits = fits[order]

        if sorted_fits[0] > self.best_fitness:
            self.best_fitness = float(sorted_fits[0])
            self.best_x = np.copy(sorted_sols[0])

        old_mean = np.copy(self.mean)
        # Update mean
        selected = sorted_sols[: self.mu]
        self.mean = np.sum(self.weights[:, None] * selected, axis=0)

        # Cumulation: update evolution paths
        y = (self.mean - old_mean) / self.sigma
        # Invert C^(1/2) = B * D^(-1) * B^T
        inv_sqrt_C = self.B @ np.diag(1.0 / self.D) @ self.B.T
        self.ps = (1.0 - self.cs) * self.ps + math.sqrt(self.cs * (2.0 - self.cs) * self.mueff) * (inv_sqrt_C @ y)

        hsig = float(
            np.linalg.norm(self.ps) / math.sqrt(1.0 - (1.0 - self.cs) ** (2 * self.generation))
            / self.chiN
            < 1.4 + 2.0 / (self.dim + 1.0)
        )

        self.pc = (1.0 - self.cc) * self.pc + hsig * math.sqrt(self.cc * (2.0 - self.cc) * self.mueff) * y

        # Adapt covariance matrix C
        artmp = (selected - old_mean) / self.sigma
        C_mu = np.sum(self.weights[:, None, None] * (artmp[:, :, None] @ artmp[:, None, :]), axis=0)
        delta_hsig = (1.0 - hsig) * self.cc * (2.0 - self.cc)
        self.C = (
            (1.0 - self.c1 - self.cmu + self.c1 * delta_hsig) * self.C
            + self.c1 * np.outer(self.pc, self.pc)
            + self.cmu * C_mu
        )

        # Adapt step size sigma
        self.sigma *= math.exp((self.cs / self.damps) * (np.linalg.norm(self.ps) / self.chiN - 1.0))

        # Enforce symmetry and diagonalize C -> B * D^2 * B^T
        self.C = np.triu(self.C) + np.triu(self.C, 1).T
        evals, evecs = np.linalg.eigh(self.C)
        evals = np.maximum(evals, 1e-14)
        self.D = np.sqrt(evals)
        self.B = evecs


def cma_es_optimize(
    objective: Callable[[np.ndarray], float],
    initial_mean: Sequence[float],
    sigma: float = 0.5,
    generations: int = 50,
    population_size: int | None = None,
    bounds: tuple[Sequence[float], Sequence[float]] | None = None,
    seed: int = 42,
    callback: Callable[[int, float, np.ndarray], None] | None = None,
) -> tuple[np.ndarray, float]:
    """Convenience functional loop for CMA-ES optimization."""
    es = CMAES(initial_mean, sigma=sigma, bounds=bounds, population_size=population_size, seed=seed)
    for gen in range(1, generations + 1):
        candidates = es.ask()
        fitnesses = [objective(x) for x in candidates]
        es.tell(candidates, fitnesses)
        if callback is not None:
            callback(gen, es.best_fitness, es.best_x)
    return es.best_x, es.best_fitness


__all__ = ["CMAES", "cma_es_optimize"]
