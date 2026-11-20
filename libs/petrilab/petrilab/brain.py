"""Brains: a small tanh network whose weights are the genome, plus the senses that feed it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import numpy as np

from .body import Body
from .models import MLP, Model
from .world import Material, Species, World

DIRS = np.array([[np.cos(i * np.pi / 4), np.sin(i * np.pi / 4)] for i in range(8)], np.float32)
DIR_NAMES = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]
MUTATION = {"none": (0.0, 0.0), "gentle": (0.05, 0.15), "normal": (0.1, 0.3), "wild": (0.2, 0.5)}


@dataclass
class Sense:
    """A custom input. ``fn(sim, idx)`` returns one number per agent in ``idx`` (a 1-D array)."""
    name: str
    fn: Callable


@dataclass
class Action:
    """A custom output. Each step ``fn(sim, idx, values)`` is called with the agents' output in [-1, 1],
    so an agent can *do* anything you code: eat, build, shout, share energy."""
    name: str
    fn: Callable


def sense(name: str, fn: Callable) -> Sense:
    return Sense(name, fn)


def action(name: str, fn: Callable) -> Action:
    return Action(name, fn)


@dataclass
class Brain:
    """What an agent can sense and what network thinks for it.

    ``sees``     materials / species it gets 8 direction feelers for (default: everything)
    ``compass``  materials it always knows the walkable way to, species whose nearest member it tracks
    ``model``    the architecture: ``pt.models.MLP`` (default, from ``hidden``), ``GRU``, ``Recurrent``, or your own
    ``senses``   extra inputs from your code (``pt.sense``).  ``actions`` extra outputs (``pt.action``)
    """
    hidden: Sequence[int] = (8,)
    memory: int = 0
    sees: Optional[Sequence] = None
    compass: Sequence = ()
    position: bool = True
    energy: bool = False
    clock: bool = False
    sprint: bool = False
    model: Optional[Model] = None
    senses: Sequence[Sense] = ()
    actions: Sequence[Action] = ()
    body: Optional[Body] = None

    def build(self, world: World) -> "Spec":
        sees = list(world.materials) + list(world.species_list) if self.sees is None else list(self.sees)
        ch_m = [m for m in sees if isinstance(m, Material)]
        ch_s = [s for s in sees if isinstance(s, Species)]
        dir_m = [c for c in self.compass if isinstance(c, Material)]
        dir_s = [c for c in self.compass if isinstance(c, Species)]
        keys = world.keys()
        names = [f"feel {DIR_NAMES[d]} {c.name}" for d in range(8) for c in ch_m + ch_s]
        for m in dir_m:
            names += [f"way to {m.name} x", f"way to {m.name} y", f"closeness to {m.name}"]
        for s in dir_s:
            names += [f"nearest {s.name} x", f"nearest {s.name} y", f"closeness to {s.name}"]
        if self.position: names += ["x", "y"]
        if self.energy and world.energy: names += ["energy"]
        if self.clock: names += ["clock"]
        names += [x.name for x in self.senses]
        names += [f"has {k.name}" for k in keys]
        names += [f"memory {i + 1}" for i in range(self.memory)]
        names += ["bias"]
        outs = (["move x", "move y"] + (["sprint"] if self.sprint else []) + [f"write memory {i + 1}" for i in range(self.memory)]
                + [a.name for a in self.actions])
        model = self.model or MLP(self.hidden)
        return Spec(self, ch_m, ch_s, dir_m, dir_s, keys, names, outs, model, self.energy and world.energy,
                    list(self.senses), list(self.actions), self.body or Body())


@dataclass
class Spec:
    brain: Brain
    ch_m: list
    ch_s: list
    dir_m: list
    dir_s: list
    keys: list
    in_names: list
    out_names: list
    model: Model
    use_energy: bool
    senses: list
    actions: list
    body: Body

    @property
    def n_in(self) -> int:
        return len(self.in_names)

    @property
    def n_out(self) -> int:
        return len(self.out_names)

    @property
    def sizes(self) -> list:
        return self.model.layers(self.n_in, self.n_out) or [self.n_in, self.n_out]

    @property
    def n_brain(self) -> int:
        return self.model.param_count(self.n_in, self.n_out)

    @property
    def n_genes(self) -> int:
        return len(self.body)

    @property
    def glen(self) -> int:
        """Total genome length: brain parameters followed by one gene per body trait."""
        return self.n_brain + self.n_genes

    @property
    def signature(self) -> tuple:
        return (self.model.name, self.glen, tuple(self.in_names), tuple(self.out_names), tuple(t.name for t in self.body.traits))

    def phenotype(self, G: np.ndarray) -> np.ndarray:
        """Genomes ``(n, glen)`` -> physical trait values ``(n, n_traits)``."""
        G = np.atleast_2d(G)
        if not self.n_genes:
            return np.zeros((len(G), 0), np.float32)
        genes = G[:, self.n_brain:]
        return np.stack([t.value(genes[:, i]) for i, t in enumerate(self.body.traits)], 1).astype(np.float32)

    def derived(self, ph: np.ndarray) -> dict:
        """What the body *does* with its traits (vectorised): speed multiplier, size, sight, metabolism, energy capacity."""
        n, b = len(ph), self.body
        if hasattr(b, "derived"):
            return b.derived(ph)
        def col(kind, default):
            for i, t in enumerate(b.traits):
                if t.kind == kind:
                    return ph[:, i]
            return np.full(n, default, np.float32)
        size, speed, sight = col("size", 1.0), col("speed", 1.0), col("sight", 6.0)
        metab = 0.5 + 0.2 * speed ** 2 + 0.2 * size ** 1.5 + 0.1 * sight / 6.0
        return dict(size=size, speed=speed, sight=sight, metab=metab, ecap=150.0 * size)

    def mutate(self, G: np.ndarray, rng: np.random.Generator, level: str = "normal") -> np.ndarray:
        G = np.atleast_2d(G).astype(np.float32)
        out = mutate(G[:, :self.n_brain], rng, level)
        if not self.n_genes:
            return out
        f = {"none": 0.0, "gentle": 0.5, "normal": 1.0, "wild": 1.8}[level]
        genes = G[:, self.n_brain:]
        if hasattr(self.body, "mutate_genes"):
            return np.concatenate([out, self.body.mutate_genes(genes, rng, f)], 1)
        hit = rng.random(genes.shape) < self.body.rate * (1 if f else 0)
        genes = np.clip(genes + hit * rng.standard_normal(genes.shape) * self.body.mutation * f, 0, 1)
        return np.concatenate([out, genes.astype(np.float32)], 1)

    def describe(self) -> str:
        lay = self.model.layers(self.n_in, self.n_out)
        return "-".join(map(str, lay)) if lay else f"{self.model.name} ({self.n_in} in, {self.n_out} out)"

    def random_genomes(self, n: int, rng: np.random.Generator) -> np.ndarray:
        g = self.model.init(n, self.n_in, self.n_out, rng).astype(np.float32)
        if self.n_genes:
            b = self.body
            if hasattr(b, "founders"):
                return np.concatenate([g, b.founders(n, rng)], 1).astype(np.float32)
            genes = np.stack([np.clip(t.gene(t.init) + rng.standard_normal(n) * b.spread, 0, 1) for t in b.traits], 1)
            g = np.concatenate([g, genes.astype(np.float32)], 1)
        return g

    def forward(self, G: np.ndarray, x: np.ndarray, h=None, keep: bool = False):
        """Run a *batch* of brains (one genome per row) on a batch of inputs. Returns ``out`` or ``(out, state)``."""
        G = G[:, :self.n_brain]
        if keep and hasattr(self.model, "activations"):
            return self.model.activations(G, x, self.n_in, self.n_out)
        res = self.model.forward(G, x.astype(np.float32), self.n_in, self.n_out, h)
        return res

    def sensitivity(self, g: np.ndarray, samples: int = 48, eps: float = 0.25, seed: int = 0) -> np.ndarray:
        """Model-agnostic 'attention': how much does the output move when each input is nudged?"""
        rng = np.random.default_rng(seed)
        x = rng.uniform(-1, 1, (samples, self.n_in)).astype(np.float32)
        G = np.repeat(g[None, :self.n_brain], samples, 0)
        h = np.zeros((samples, self.model.state_size), np.float32) if self.model.state_size else None
        def f(z):
            r = self.model.forward(G, z, self.n_in, self.n_out, h)
            return r[0] if isinstance(r, tuple) else r
        base = f(x)
        out = np.zeros(self.n_in)
        for i in range(self.n_in):
            z = x.copy(); z[:, i] += eps
            out[i] = np.abs(f(z) - base).mean()
        return out


def mutate(G: np.ndarray, rng: np.random.Generator, level: str = "normal") -> np.ndarray:
    rate, strength = MUTATION[level]
    mask = rng.random(G.shape) < rate
    return (G + mask * rng.standard_normal(G.shape).astype(np.float32) * strength).astype(np.float32)


def crossover(a: np.ndarray, b: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return np.where(rng.random(a.shape) < 0.5, a, b)
