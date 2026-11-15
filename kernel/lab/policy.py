"""Evolution-strategies policy search (OpenAI-ES style): reinforcement learning without torch.

Works with any env exposing reset()->obs, step(a)->(obs, r, done, info) and obs_dim / n_act.
The policy is a small tanh MLP held in a flat numpy vector.
"""
from __future__ import annotations

from typing import Callable

import numpy as np


class MLPPolicy:
    def __init__(self, obs_dim: int, act_dim: int, hidden: int = 24, seed: int = 0):
        self.shapes = [(obs_dim, hidden), (hidden,), (hidden, act_dim), (act_dim,)]
        self.sizes = [int(np.prod(s)) for s in self.shapes]
        rng = np.random.default_rng(seed)
        self.theta = np.concatenate([
            rng.normal(0, 1 / np.sqrt(obs_dim), self.sizes[0]), np.zeros(self.sizes[1]),
            rng.normal(0, 0.1, self.sizes[2]), np.zeros(self.sizes[3])])
        self.obs_mean, self.obs_std = np.zeros(obs_dim), np.ones(obs_dim)

    @staticmethod
    def act(theta, shapes, sizes, obs):
        i = 0; ps = []
        for s, n in zip(shapes, sizes):
            ps.append(theta[i:i + n].reshape(s)); i += n
        h = np.tanh(obs @ ps[0] + ps[1])
        return np.tanh(h @ ps[2] + ps[3])

    def __call__(self, obs, theta=None):
        th = self.theta if theta is None else theta
        return self.act(th, self.shapes, self.sizes, (obs - self.obs_mean) / self.obs_std)


def evaluate(env, policy: MLPPolicy, theta=None, episodes: int = 1) -> dict:
    total, dist, falls, steps = 0.0, 0.0, 0, 0
    for _ in range(episodes):
        obs = env.reset(); done = False
        while not done:
            obs, r, done, info = env.step(policy(obs, theta))
            total += r; steps += 1
        dist += info["x"] - env.x0; falls += int(info["fallen"])
    return {"return": total / episodes, "distance": dist / episodes, "falls": falls, "steps": steps / episodes}


def train_es(make_env: Callable[[int], object], policy: MLPPolicy, iterations: int = 40, pop: int = 24,
             sigma: float = 0.08, lr: float = 0.05, seed: int = 0, on_iteration: Callable[[int, dict], None] | None = None,
             cancelled: Callable[[], bool] | None = None) -> dict:
    """Antithetic-sampling ES with rank-shaped returns. `make_env(seed)` builds a fresh env (terrain seed)."""
    rng = np.random.default_rng(seed)
    n = len(policy.theta)
    history, best = [], {"return": -np.inf, "theta": policy.theta.copy()}
    # observation normalisation from a random-ish warm-up rollout
    env0 = make_env(0); obs = env0.reset(); xs = [obs]
    for _ in range(60):
        obs, _, d, _ = env0.step(rng.uniform(-1, 1, env0.n_act)); xs.append(obs)
        if d: break
    X = np.array(xs); policy.obs_mean, policy.obs_std = X.mean(0), X.std(0) + 1e-2
    for it in range(iterations):
        if cancelled and cancelled():
            break
        eps = rng.standard_normal((pop, n))
        env = make_env(int(rng.integers(0, 10_000)))     # fresh terrain each iteration -> generalisation
        scores = np.zeros((pop, 2))
        for i in range(pop):
            for j, sgn in enumerate((1, -1)):
                scores[i, j] = evaluate(env, policy, policy.theta + sgn * sigma * eps[i])["return"]
        flat = scores.ravel()
        ranks = np.empty_like(flat); ranks[np.argsort(flat)] = np.linspace(-0.5, 0.5, flat.size)
        ranks = ranks.reshape(pop, 2)
        grad = ((ranks[:, 0] - ranks[:, 1])[:, None] * eps).sum(0) / (pop * sigma)
        policy.theta = policy.theta + lr * grad
        cur = evaluate(env, policy)
        row = {"iteration": it + 1, "return": cur["return"], "distance": cur["distance"],
               "falls": cur["falls"], "pop_mean": float(flat.mean())}
        history.append(row)
        if cur["return"] > best["return"]:
            best = {"return": cur["return"], "theta": policy.theta.copy()}
        if on_iteration:
            on_iteration(it + 1, row)
    policy.theta = best["theta"]
    return {"history": history, "best_return": best["return"]}
