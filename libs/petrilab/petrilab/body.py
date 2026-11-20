"""Bodies: heritable physical traits that turn a genotype into a phenotype.

A genome is ``[brain parameters | one gene per trait]``. Each trait gene lives in [0, 1] and is mapped to a physical
value between ``low`` and ``high``. Mutation and crossover act on the genes; selection acts on what the body *does*:

    size   -> bigger bodies hold more energy (and reach further when touching) but burn more of it
    speed  -> faster movement, paid for with metabolism that grows with the square of speed
    sight  -> longer feelers, paid for with a small constant cost
    custom -> any trait you name; it does nothing by itself, read it in a hook with ``sim.trait("name")``

    pt.Brain(hidden=(10,), body=pt.Body([pt.traits.size(), pt.traits.speed(), pt.traits.sight()]))
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class Trait:
    name: str
    low: float
    high: float
    init: float
    unit: str = ""
    kind: str = "custom"          # size | speed | sight | custom

    def gene(self, value):
        return np.clip((np.asarray(value, np.float32) - self.low) / (self.high - self.low), 0, 1)

    def value(self, gene):
        return self.low + (self.high - self.low) * np.clip(gene, 0, 1)


class traits:
    """Constructors for the built-in traits (``pt.traits.size()`` ...)."""

    @staticmethod
    def size(low=0.6, high=1.8, init=1.0) -> Trait:
        return Trait("size", low, high, init, "x", "size")

    @staticmethod
    def speed(low=0.5, high=1.7, init=1.0) -> Trait:
        return Trait("speed", low, high, init, "x", "speed")

    @staticmethod
    def sight(low=3.0, high=10.0, init=6.0) -> Trait:
        return Trait("sight", low, high, init, "cells", "sight")

    @staticmethod
    def custom(name: str, low: float = 0.0, high: float = 1.0, init: float = 0.5, unit: str = "") -> Trait:
        return Trait(name, low, high, init, unit, "custom")


@dataclass
class Body:
    traits: Sequence[Trait] = ()
    mutation: float = 0.07        # gaussian step on a gene (in gene units) when it mutates
    rate: float = 0.35            # chance that a given gene mutates when an agent is born
    spread: float = 0.12          # variation between founders

    def __post_init__(self):
        self.traits = tuple(self.traits)
        names = [t.name for t in self.traits]
        if len(set(names)) != len(names):
            raise ValueError("trait names must be unique")

    def __len__(self):
        return len(self.traits)

    def index(self, name):
        for i, t in enumerate(self.traits):
            if t.name == name:
                return i
        return None
