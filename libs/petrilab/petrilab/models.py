"""Brains you can swap. A model is anything that turns a batch of senses into a batch of actions
using one flat parameter vector per agent. Evolution only needs that flat vector, so any architecture fits.

    pt.Brain(model=pt.models.GRU(12))                     # built in
    pt.Brain(model=pt.models.Custom(forward, n_params))   # your own
"""
from __future__ import annotations

from typing import Callable, Optional, Sequence, Union

import numpy as np

ACT = {"tanh": np.tanh, "relu": lambda x: np.maximum(x, 0), "sigmoid": lambda x: 1 / (1 + np.exp(-x)),
       "linear": lambda x: x, "softsign": lambda x: x / (1 + np.abs(x)), "sin": np.sin}


class Model:
    """Subclass this (or use :class:`Custom`) to bring your own architecture.

    Parameters live in rows of a ``(n_agents, param_count)`` array ``G``. ``forward`` is *batched*: row i of ``G``
    is the brain of agent i and row i of ``x`` is what it senses. Return actions in ``[-1, 1]`` (movement is
    ``out[:, 0:2]``). Recurrent models set ``state_size`` and return ``(out, new_state)``.
    """
    name = "model"
    state_size = 0

    def param_count(self, n_in: int, n_out: int) -> int:
        raise NotImplementedError

    def init(self, n: int, n_in: int, n_out: int, rng: np.random.Generator) -> np.ndarray:
        return (rng.standard_normal((n, self.param_count(n_in, n_out))) * 0.5).astype(np.float32)

    def forward(self, G: np.ndarray, x: np.ndarray, n_in: int, n_out: int, h: Optional[np.ndarray] = None):
        raise NotImplementedError

    def layers(self, n_in: int, n_out: int) -> Optional[list]:
        """Layer sizes if the model is a plain stack (used only for drawing); ``None`` otherwise."""
        return None

    def describe(self, n_in: int, n_out: int) -> str:
        return f"{self.name} · {n_in} → {n_out}"


class MLP(Model):
    """A plain feed-forward network. ``hidden=()`` is a single linear-ish layer."""

    def __init__(self, hidden: Sequence[int] = (8,), activation: str = "tanh", output_activation: str = "tanh"):
        self.hidden, self.act, self.out_act = tuple(int(h) for h in hidden), ACT[activation], ACT[output_activation]
        self.name = f"MLP {'-'.join(map(str, self.hidden)) or 'direct'} {activation}"

    def layers(self, n_in, n_out):
        return [n_in, *self.hidden, n_out]

    def param_count(self, n_in, n_out):
        L = self.layers(n_in, n_out)
        return sum(L[l] * (L[l - 1] + 1) for l in range(1, len(L)))

    def init(self, n, n_in, n_out, rng):
        L = self.layers(n_in, n_out)
        g = np.zeros((n, self.param_count(n_in, n_out)), np.float32)
        off = 0
        for l in range(1, len(L)):
            ni, no = L[l - 1], L[l]
            g[:, off:off + ni * no] = rng.standard_normal((n, ni * no)) * np.sqrt(2 / ni)
            off += no * (ni + 1)
        return g

    def forward(self, G, x, n_in, n_out, h=None):
        L, off, a = self.layers(n_in, n_out), 0, x.astype(np.float32)
        for l in range(1, len(L)):
            ni, no = L[l - 1], L[l]
            Wm = G[:, off:off + ni * no].reshape(-1, no, ni)
            a = np.einsum("noi,ni->no", Wm, a) + G[:, off + ni * no:off + no * (ni + 1)]
            a = (self.out_act if l == len(L) - 1 else self.act)(a)
            off += no * (ni + 1)
        return a

    def activations(self, G, x, n_in, n_out):
        """Every layer's activations (the playground inspector draws these)."""
        L, off, a, acts = self.layers(n_in, n_out), 0, x.astype(np.float32), [x]
        for l in range(1, len(L)):
            ni, no = L[l - 1], L[l]
            a = np.einsum("noi,ni->no", G[:, off:off + ni * no].reshape(-1, no, ni), a) + G[:, off + ni * no:off + no * (ni + 1)]
            a = (self.out_act if l == len(L) - 1 else self.act)(a)
            acts.append(a); off += no * (ni + 1)
        return acts


class Recurrent(Model):
    """Elman RNN: the hidden state is carried from step to step, so the agent has real memory."""
    state_size = 0

    def __init__(self, hidden: int = 10):
        self.H, self.state_size, self.name = int(hidden), int(hidden), f"RNN {hidden}"

    def param_count(self, n_in, n_out):
        H = self.H
        return H * (n_in + H + 1) + n_out * (H + 1)

    def init(self, n, n_in, n_out, rng):
        H = self.H
        g = np.zeros((n, self.param_count(n_in, n_out)), np.float32)
        a, b = H * (n_in + H), H * (n_in + H + 1)
        g[:, :a] = rng.standard_normal((n, a)) * np.sqrt(1 / (n_in + H))
        g[:, b:b + n_out * H] = rng.standard_normal((n, n_out * H)) * np.sqrt(1 / H)
        return g

    def forward(self, G, x, n_in, n_out, h=None):
        H = self.H
        h = np.zeros((len(x), H), np.float32) if h is None else h
        z = np.concatenate([x, h], 1)
        Wh = G[:, :H * (n_in + H)].reshape(-1, H, n_in + H)
        h2 = np.tanh(np.einsum("nhi,ni->nh", Wh, z) + G[:, H * (n_in + H):H * (n_in + H + 1)])
        b = H * (n_in + H + 1)
        out = np.tanh(np.einsum("noh,nh->no", G[:, b:b + n_out * H].reshape(-1, n_out, H), h2) + G[:, b + n_out * H:b + n_out * (H + 1)])
        return out, h2


class GRU(Model):
    """Gated recurrent unit: better at remembering what matters (where the key was, who chased me)."""

    def __init__(self, hidden: int = 10):
        self.H, self.state_size, self.name = int(hidden), int(hidden), f"GRU {hidden}"

    def param_count(self, n_in, n_out):
        H = self.H
        return 3 * H * (n_in + H + 1) + n_out * (H + 1)

    def init(self, n, n_in, n_out, rng):
        g = (rng.standard_normal((n, self.param_count(n_in, n_out))) * np.sqrt(1 / (n_in + self.H))).astype(np.float32)
        return g

    def forward(self, G, x, n_in, n_out, h=None):
        H, k = self.H, n_in + self.H
        h = np.zeros((len(x), H), np.float32) if h is None else h
        zx = np.concatenate([x, h], 1)
        Wz, Wr, Wc = (G[:, i * H * k:(i + 1) * H * k].reshape(-1, H, k) for i in range(3))
        o = 3 * H * k
        bz, br, bc = (G[:, o + i * H:o + (i + 1) * H] for i in range(3))
        sig = ACT["sigmoid"]
        z = sig(np.einsum("nhi,ni->nh", Wz, zx) + bz)
        r = sig(np.einsum("nhi,ni->nh", Wr, zx) + br)
        c = np.tanh(np.einsum("nhi,ni->nh", Wc, np.concatenate([x, r * h], 1)) + bc)
        h2 = (1 - z) * h + z * c
        b = o + 3 * H
        out = np.tanh(np.einsum("noh,nh->no", G[:, b:b + n_out * H].reshape(-1, n_out, H), h2) + G[:, b + n_out * H:b + n_out * (H + 1)])
        return out, h2


class Custom(Model):
    """Wrap a function as a model.

        def forward(G, x, h):                 # G: (n, n_params), x: (n, n_in)  ->  (n, n_out)
            ...
        pt.models.Custom(forward, n_params=lambda n_in, n_out: n_in * n_out)

    ``n_params`` is an int or ``f(n_in, n_out)``. ``init`` defaults to small gaussians. For recurrent behaviour
    pass ``state_size`` and return ``(out, new_state)``.
    """

    def __init__(self, forward: Callable, n_params: Union[int, Callable], *, init: Optional[Callable] = None,
                 state_size: int = 0, name: str = "custom"):
        self._f, self._n, self._init = forward, n_params, init
        self.state_size, self.name = state_size, name

    def param_count(self, n_in, n_out):
        return int(self._n(n_in, n_out) if callable(self._n) else self._n)

    def init(self, n, n_in, n_out, rng):
        return self._init(n, n_in, n_out, rng) if self._init else super().init(n, n_in, n_out, rng)

    def forward(self, G, x, n_in, n_out, h=None):
        return self._f(G, x, h) if self.state_size else self._f(G, x)
