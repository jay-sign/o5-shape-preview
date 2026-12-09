"""The driver's brain: a small neural network.

Input  (21 numbers, all relative to the car):
    goal bearing (cos, sin), goal distance, speed, slope under / beside the car,
    slope 3 m and 6 m ahead, previous steer & throttle, 11 range sensors that
    see obstacles / arena edge / too-steep terrain.
Output (2 numbers in [-1, 1]): steering and throttle (negative = brake / reverse).
"""
from __future__ import annotations

import numpy as np

from .sim import N_ACT, N_OBS


class MLP:
    def __init__(self, sizes=(N_OBS, 24, 24, N_ACT)):
        self.sizes = tuple(sizes)
        self.shapes = [(a, b) for a, b in zip(sizes[:-1], sizes[1:])]
        self.n_params = sum(a * b + b for a, b in self.shapes)

    def init(self, rng: np.random.Generator) -> np.ndarray:
        parts = []
        for i, (a, b) in enumerate(self.shapes):
            parts.append(rng.normal(0, 1 / np.sqrt(a), a * b))
            bias = np.zeros(b)
            if i == len(self.shapes) - 1:
                bias[1] = 0.5                  # start by gently pressing the throttle
            parts.append(bias)
        return np.concatenate(parts)

    def forward(self, theta: np.ndarray, obs: np.ndarray) -> np.ndarray:
        """theta: (P, n_params) one parameter vector per policy; obs: (P, K, N_OBS)."""
        h, i = obs, 0
        for a, b in self.shapes:
            W = theta[:, i:i + a * b].reshape(-1, a, b); i += a * b
            bias = theta[:, i:i + b][:, None, :]; i += b
            h = np.tanh(h @ W + bias)          # tanh everywhere -> outputs in [-1, 1]
        return h

    def policy(self, theta: np.ndarray):
        """Function obs -> actions for ONE parameter vector (applied to all scenarios)."""
        th = np.asarray(theta)[None, :]
        return lambda obs: self.forward(th, obs)


def save_model(path: str, theta: np.ndarray, net: MLP, **meta):
    np.savez(path, theta=theta, sizes=np.array(net.sizes), **meta)


def load_model(path: str):
    d = np.load(path)
    net = MLP(tuple(int(s) for s in d["sizes"]))
    return net, d["theta"]
