"""A tiny vocabulary for talking about what an agent did.

Measures are *things you can count about an agent's life*; combine them with
``>=``/``<=`` to make a requirement, or hand them to ``prefer`` to rank agents.

    >>> a.require(pt.alive(), pt.ends_on(zone), pt.touches(key) >= 1)
    >>> a.prefer(pt.distance(), -pt.first_reach(goal))
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Stat:
    kind: str                     # alive age dist x y energy caught nsp end time touch first near
    target: Any = None            # Material or Species for the kinds that need one
    boolean: bool = False
    unit: str = ""
    scale: float = 1.0            # a "reasonable" magnitude, used to shape fitness gradients

    def key(self) -> tuple:
        return (self.kind, getattr(self.target, "id", None))

    # -- requirements -------------------------------------------------------------------------
    def __ge__(self, v: float) -> "Cond":
        return Cond(self, ">=", float(v))

    def __le__(self, v: float) -> "Cond":
        return Cond(self, "<=", float(v))

    def __invert__(self) -> "Cond":
        if not self.boolean:
            raise TypeError("only yes/no measures can be negated; use <= for numbers")
        return Cond(self, "==", 0.0)

    # -- preferences --------------------------------------------------------------------------
    def __neg__(self) -> "Pref":
        return Pref(self, -1, 1.0)

    def __pos__(self) -> "Pref":
        return Pref(self, 1, 1.0)

    def __hash__(self):
        return hash(self.key())

    def __eq__(self, other):  # structural equality, so stats work in sets
        return isinstance(other, Stat) and self.key() == other.key()

    def __repr__(self):
        t = f"({self.target.name})" if self.target is not None else "()"
        return f"{self.kind}{t}"


@dataclass(frozen=True)
class Cond:
    stat: Stat
    op: str
    value: float

    def __repr__(self):
        return f"{self.stat!r} {self.op} {self.value:g}"


@dataclass(frozen=True)
class Pref:
    stat: Stat
    direction: int = 1
    weight: float = 1.0

    def __repr__(self):
        return f"{'more' if self.direction > 0 else 'less'} {self.stat!r} x{self.weight:g}"


def as_cond(c) -> Cond:
    if isinstance(c, Cond):
        return c
    if isinstance(c, Stat) and c.boolean:
        return Cond(c, "==", 1.0)
    raise TypeError(f"{c!r} is not a requirement. Use e.g. pt.alive(), pt.ends_on(m), pt.touches(m) >= 2")


def as_pref(p, weight: float = 1.0) -> Pref:
    if isinstance(p, Pref):
        return Pref(p.stat, p.direction, p.weight * weight)
    if isinstance(p, Stat):
        return Pref(p, 1, weight)
    raise TypeError(f"{p!r} is not a measure")


# ---- the vocabulary ---------------------------------------------------------------------------
def alive() -> Stat:            return Stat("alive", boolean=True)
def lifetime() -> Stat:         return Stat("age", unit="%", scale=100)
def distance() -> Stat:         return Stat("dist", unit="cells", scale=50)
def final_x() -> Stat:          return Stat("x", unit="%", scale=50)
def final_y() -> Stat:          return Stat("y", unit="%", scale=50)
def energy() -> Stat:           return Stat("energy", unit="pts", scale=50)
def caught(species) -> Stat:    return Stat("caught", species, unit="caught", scale=1)
def time_near(species) -> Stat: return Stat("nsp", species, unit="%", scale=30)
def ends_on(material) -> Stat:  return Stat("end", material, boolean=True)
def time_on(material) -> Stat:  return Stat("time", material, unit="%", scale=30)
def touches(material) -> Stat:  return Stat("touch", material, unit="times", scale=3)
def first_reach(material) -> Stat: return Stat("first", material, unit="steps", scale=150)
def distance_to(material) -> Stat: return Stat("near", material, unit="cells", scale=3)


def more(stat: Stat, weight: float = 1.0) -> Pref:
    return Pref(stat, 1, weight)


def less(stat: Stat, weight: float = 1.0) -> Pref:
    return Pref(stat, -1, weight)


class _Fn:
    """Wraps a user function so it can sit in the ``target`` slot of a Stat."""
    def __init__(self, fn, name):
        self.fn, self.name, self.id = fn, name, id(fn)


def custom(fn, name: str = "custom", *, unit: str = "", boolean: bool = False) -> Stat:
    """Your own measure. ``fn(sim)`` gets the running :class:`Sim` and returns one number per agent
    (an array of length ``sim.n``; use ``sim.x``, ``sim.y``, ``sim.e``, ``sim.alive``, ``sim.dist``, ``sim.sp`` ...).

        near_centre = pt.custom(lambda s: -np.hypot(s.x[:s.n] - s.W / 2, s.y[:s.n] - s.H / 2), "closeness to centre")
        a.require(near_centre >= -3)
    """
    return Stat("custom", _Fn(fn, name), boolean=boolean, unit=unit)
