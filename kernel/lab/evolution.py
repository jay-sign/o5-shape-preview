"""Black-box optimisers: CMA-ES, genetic algorithm, MAP-Elites. All maximise fitness."""
from __future__ import annotations

from typing import Callable

import numpy as np


def cma_es(fitness: Callable[[np.ndarray], float], x0: np.ndarray, sigma0: float = 0.3,
           generations: int = 30, popsize: int | None = None, seed: int = 0,
           on_generation: Callable[[int, dict], None] | None = None, bounds=(0.0, 1.0)) -> dict:
    """Compact (mu/mu_w, lambda)-CMA-ES in the unit cube."""
    rng = np.random.default_rng(seed)
    n = len(x0)
    lam = popsize or (4 + int(3 * np.log(n)))
    mu = lam // 2
    w = np.log(mu + 0.5) - np.log(np.arange(1, mu + 1)); w /= w.sum()
    mueff = 1.0 / np.sum(w ** 2)
    cc = (4 + mueff / n) / (n + 4 + 2 * mueff / n)
    cs = (mueff + 2) / (n + mueff + 5)
    c1 = 2 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1 - c1, 2 * (mueff - 2 + 1 / mueff) / ((n + 2) ** 2 + mueff))
    damps = 1 + 2 * max(0, np.sqrt((mueff - 1) / (n + 1)) - 1) + cs
    chiN = np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
    mean, sigma = np.array(x0, float), sigma0
    C, B, D = np.eye(n), np.eye(n), np.ones(n)
    pc, ps = np.zeros(n), np.zeros(n)
    best_x, best_f, history, evals = mean.copy(), -np.inf, [], 0
    for g in range(generations):
        z = rng.standard_normal((lam, n))
        y = z * D @ B.T
        X = np.clip(mean + sigma * y, *bounds)
        f = np.array([fitness(x) for x in X]); evals += lam
        order = np.argsort(-f)
        if f[order[0]] > best_f:
            best_f, best_x = float(f[order[0]]), X[order[0]].copy()
        history.append({"gen": g, "best": float(f[order[0]]), "mean": float(f.mean()), "overall_best": best_f})
        if on_generation:
            on_generation(g, {**history[-1], "best_x": best_x})
        sel = (X[order[:mu]] - mean) / sigma
        old = mean.copy()
        mean = old + sigma * (w @ sel)
        invsqrtC = B @ np.diag(1 / D) @ B.T
        ps = (1 - cs) * ps + np.sqrt(cs * (2 - cs) * mueff) * invsqrtC @ (w @ sel)
        hsig = np.linalg.norm(ps) / np.sqrt(1 - (1 - cs) ** (2 * (g + 1))) / chiN < 1.4 + 2 / (n + 1)
        pc = (1 - cc) * pc + hsig * np.sqrt(cc * (2 - cc) * mueff) * (w @ sel)
        C = (1 - c1 - cmu) * C + c1 * (np.outer(pc, pc) + (1 - hsig) * cc * (2 - cc) * C) \
            + cmu * (sel.T * w) @ sel
        sigma *= np.exp((cs / damps) * (np.linalg.norm(ps) / chiN - 1))
        sigma = float(np.clip(sigma, 1e-3, 0.6))
        C = (C + C.T) / 2
        try:
            Dsq, B = np.linalg.eigh(C); D = np.sqrt(np.maximum(Dsq, 1e-12))
        except np.linalg.LinAlgError:
            C, B, D = np.eye(n), np.eye(n), np.ones(n)
    return {"best_x": best_x, "best_fitness": best_f, "history": history, "evaluations": evals}


def genetic_algorithm(fitness: Callable[[np.ndarray], float], dim: int, pop: int = 40, generations: int = 30,
                      mutation: float = 0.12, crossover: float = 0.7, elite: int = 2, seed: int = 0,
                      on_generation: Callable[[int, dict], None] | None = None) -> dict:
    rng = np.random.default_rng(seed)
    P = rng.random((pop, dim)); history = []; evals = 0
    best_x, best_f = P[0], -np.inf
    for g in range(generations):
        f = np.array([fitness(x) for x in P]); evals += pop
        order = np.argsort(-f)
        if f[order[0]] > best_f:
            best_f, best_x = float(f[order[0]]), P[order[0]].copy()
        history.append({"gen": g, "best": float(f[order[0]]), "mean": float(f.mean()), "overall_best": best_f})
        if on_generation:
            on_generation(g, {**history[-1], "best_x": best_x})
        new = [P[i].copy() for i in order[:elite]]
        while len(new) < pop:
            a, b = (max(rng.integers(0, pop, 3), key=lambda i: f[i]) for _ in range(2))   # tournament
            child = np.where(rng.random(dim) < 0.5, P[a], P[b]) if rng.random() < crossover else P[a].copy()
            mask = rng.random(dim) < mutation
            child[mask] += rng.normal(0, 0.15, mask.sum())
            new.append(np.clip(child, 0, 1))
        P = np.array(new)
    return {"best_x": best_x, "best_fitness": best_f, "history": history, "evaluations": evals}


def map_elites(evaluate: Callable[[np.ndarray], tuple[float, tuple[float, float]]], dim: int,
               bins: tuple[int, int] = (8, 8), init: int = 60, iterations: int = 400, seed: int = 0,
               mutation: float = 0.12, on_batch: Callable[[int, dict], None] | None = None) -> dict:
    """Quality-diversity: keep the best solution in each cell of a 2-D behaviour grid.
    `evaluate(x)` returns (fitness, (d0, d1)) with descriptors in [0,1]."""
    rng = np.random.default_rng(seed)
    archive: dict[tuple[int, int], tuple[float, np.ndarray, tuple]] = {}
    history, evals = [], 0

    def insert(x):
        nonlocal evals
        f, d = evaluate(x); evals += 1
        cell = (min(int(d[0] * bins[0]), bins[0] - 1), min(int(d[1] * bins[1]), bins[1] - 1))
        if cell not in archive or f > archive[cell][0]:
            archive[cell] = (float(f), x.copy(), tuple(d))
    for _ in range(init):
        insert(rng.random(dim))
    for it in range(iterations):
        keys = list(archive)
        parent = archive[keys[rng.integers(len(keys))]][1]
        child = np.clip(parent + rng.normal(0, mutation, dim) * (rng.random(dim) < 0.4), 0, 1)
        insert(child)
        if (it + 1) % max(iterations // 10, 1) == 0:
            fits = [v[0] for v in archive.values()]
            history.append({"iteration": it + 1, "coverage": len(archive) / (bins[0] * bins[1]),
                            "best": max(fits), "qd_score": float(sum(max(f, 0) for f in fits))})
            if on_batch:
                on_batch(it + 1, history[-1])
    return {"archive": archive, "history": history, "evaluations": evals,
            "best": max(archive.values(), key=lambda v: v[0])}
