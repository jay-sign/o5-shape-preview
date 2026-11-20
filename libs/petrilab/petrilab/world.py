"""World, materials and species: everything that is *not* the brain."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

import numpy as np

from . import theme
from .stats import Cond, Pref, as_cond, as_pref

ANY = 255  # start-area value meaning "any species may start here"


@dataclass(eq=False)
class Material:
    id: int
    name: str
    color: str                   # '' = theme wall ink (plain solids)
    floor: bool = False          # floor materials sit under agents (zones, mud); others are objects
    solid: bool = False          # blocks movement
    deadly: bool = False         # kills on entry
    energy: float = 0.0          # energy gained (or lost, if negative) on contact
    edible: bool = False         # disappears when touched (food)
    regrow: int = 0              # steps until an eaten object returns (0 = never)
    speed: float = 1.0           # movement multiplier while on it
    unlocked_by: Optional["Material"] = None  # a solid that opens for agents that touched this
    only_for: Optional[list] = None  # species that can eat it / feel its energy effect (None = everyone)

    def __repr__(self):
        return f"Material({self.name!r})"


@dataclass(eq=False)
class Species:
    id: int
    name: str
    color: str
    count: int = 100
    speed: float = 1.0
    requirements: list = field(default_factory=list)
    preferences: list = field(default_factory=list)

    def require(self, *conds) -> "Species":
        """Only agents satisfying **all** of these may reproduce (generations mode)."""
        self.requirements += [as_cond(c) for c in conds]
        return self

    def prefer(self, *prefs, weight: float = 1.0) -> "Species":
        """Among qualifiers, favour agents that score higher on these measures."""
        self.preferences += [as_pref(p, weight) for p in prefs]
        return self

    def __repr__(self):
        return f"Species({self.name!r}, count={self.count})"


@dataclass
class Interaction:
    a: Species
    b: Species
    kill: bool = True
    drain: float = 0.0
    gain: float = 0.0


Rect = tuple  # (x0, y0, x1, y1) inclusive


class World:
    """A 2-D grid. Paint it with materials, then populate it with species.

        world = World(40, 26, energy=True)
        wall = world.add("Wall", solid=True)
        world.border(wall)
    """

    def __init__(self, width: int = 40, height: int = 26, *, energy: bool = False, drain: float = 0.25,
                 seed: Optional[int] = None):
        self.W, self.H = int(width), int(height)
        self.energy, self.drain = energy, drain
        self.floor = np.zeros((self.H, self.W), np.uint8)
        self.obj = np.zeros((self.H, self.W), np.uint8)
        self.start = np.zeros((self.H, self.W), np.uint8)
        self.materials: list[Material] = []
        self.species_list: list[Species] = []
        self.interactions: list[Interaction] = []
        self.rng = np.random.default_rng(seed)
        self._version = 0
        self._fields: dict = {}

    # -- building blocks ----------------------------------------------------------------------
    def add(self, name: str, *, color: Optional[str] = None, floor: bool = False, solid: bool = False,
            deadly: bool = False, energy: float = 0.0, edible: bool = False, regrow: int = 0,
            speed: float = 1.0, unlocked_by: Optional[Material] = None, only_for: Optional[list] = None) -> Material:
        if floor and (solid or edible or unlocked_by):
            raise ValueError("floor materials cannot be solid, edible or doors")
        auto_ink = solid and unlocked_by is None and color is None      # plain walls take the theme's wall ink
        m = Material(len(self.materials) + 1, name, "" if auto_ink else (color or theme.MATERIALS[len(self.materials) % 8]), floor,
                     solid, deadly, energy, edible, regrow, speed, unlocked_by, only_for)
        self.materials.append(m)
        return m

    def species(self, name: str, *, count: int = 100, speed: float = 1.0, color: Optional[str] = None) -> Species:
        s = Species(len(self.species_list) + 1, name, color or theme.SPECIES[len(self.species_list) % 6], count, speed)
        self.species_list.append(s)
        return s

    def interact(self, a: Species, b: Species, *, kill: bool = True, drain: float = 0.0, gain: float = 0.0):
        """When an ``a`` touches a ``b``: optionally kill it, drain its energy, feed the ``a``."""
        self.interactions.append(Interaction(a, b, kill, drain, gain))

    # -- painting -----------------------------------------------------------------------------
    def _layer(self, m: Material):
        return self.floor if m.floor else self.obj

    def _touch(self):
        self._version += 1
        self._fields.clear()

    def put(self, m: Material, x: int, y: int):
        self._layer(m)[y, x] = m.id
        self._touch()

    def fill(self, m: Optional[Material], rect: Rect):
        """Fill an inclusive rectangle (x0, y0, x1, y1). ``None`` erases objects."""
        x0, y0, x1, y1 = rect
        if m is None:
            self.obj[y0:y1 + 1, x0:x1 + 1] = 0
        else:
            self._layer(m)[y0:y1 + 1, x0:x1 + 1] = m.id
        self._touch()

    def border(self, m: Material):
        self.obj[0, :] = self.obj[-1, :] = m.id
        self.obj[:, 0] = self.obj[:, -1] = m.id
        self._touch()

    def scatter(self, m: Material, n: int, *, margin: int = 1):
        """Drop ``n`` copies of a material on random empty cells."""
        free = np.argwhere((self.obj == 0) & (self.floor == 0))
        free = free[(free[:, 0] >= margin) & (free[:, 0] < self.H - margin) &
                    (free[:, 1] >= margin) & (free[:, 1] < self.W - margin)]
        pick = free[self.rng.permutation(len(free))[:n]]
        for y, x in pick:
            self._layer(m)[y, x] = m.id
        self._touch()

    def start_area(self, rect: Rect, species: Optional[Species] = None):
        """Where agents begin. ``species=None`` means any species may start there."""
        x0, y0, x1, y1 = rect
        self.start[y0:y1 + 1, x0:x1 + 1] = species.id if species else ANY
        self._touch()

    def clear(self):
        self.obj[:] = 0
        self.floor[:] = 0
        self.start[:] = 0
        self._touch()

    def maze(self, wall: Material, *, goal: Optional[Material] = None, corridor: int = 2) -> Material:
        """Carve a random maze. Start area top-left, goal bottom-right. Returns the goal material."""
        goal = goal or self.add("Goal", floor=True, color="#D79B14")
        p = corridor
        gw, gh = (self.W - 1) // (p + 1), (self.H - 1) // (p + 1)
        self.obj[:] = wall.id
        self.floor[:] = 0
        self.start[:] = 0
        rect = lambda cx, cy: (1 + cx * (p + 1), 1 + cy * (p + 1))
        carve = lambda x, y, w, h: self.obj.__setitem__((slice(y, y + h), slice(x, x + w)), 0)
        vis = np.zeros((gh, gw), bool)
        vis[0, 0] = True
        carve(*rect(0, 0), p, p)
        stack = [(0, 0)]
        while stack:
            cx, cy = stack[-1]
            nb = [(cx + dx, cy + dy, dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                  if 0 <= cx + dx < gw and 0 <= cy + dy < gh and not vis[cy + dy, cx + dx]]
            if not nb:
                stack.pop()
                continue
            nx, ny, dx, dy = nb[int(self.rng.integers(len(nb)))]
            vis[ny, nx] = True
            ax, ay = rect(cx, cy)
            bx, by = rect(nx, ny)
            carve(bx, by, p, p)
            if dx == 1: carve(ax + p, ay, 1, p)
            elif dx == -1: carve(bx + p, by, 1, p)
            elif dy == 1: carve(ax, ay + p, p, 1)
            else: carve(bx, by + p, p, 1)
            stack.append((nx, ny))
        gx, gy = rect(gw - 1, gh - 1)
        sx, sy = rect(0, 0)
        self.floor[gy:gy + p, gx:gx + p] = goal.id
        self.start[sy:sy + p, sx:sx + p] = ANY
        self._touch()
        return goal

    @classmethod
    def from_ascii(cls, rows: Sequence[str], legend: dict, **kw) -> "World":
        """Draw a world with text. ``legend`` maps a character to a Material-spec dict, or to ``'start'``.

            World.from_ascii(["#####", "#S.G#", "#####"], {"#": dict(name="Wall", solid=True), ...})
        """
        w = cls(max(map(len, rows)), len(rows), **kw)
        mats = {}
        for ch, spec in legend.items():
            if spec != "start":
                mats[ch] = w.add(**spec)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch in mats:
                    w._layer(mats[ch])[y, x] = mats[ch].id
                elif legend.get(ch) == "start":
                    w.start[y, x] = ANY
        w._touch()
        return w

    # -- paths (used for compasses and fitness gradients) ---------------------------------------
    def field(self, target: Material, closed: bool = False) -> dict:
        """Walking distance to ``target`` around walls. ``closed`` treats every door as a wall."""
        key = (target.id, closed, self._version)
        if key in self._fields:
            return self._fields[key]
        W, H = self.W, self.H
        solid = np.zeros(256, bool)
        door = np.zeros(256, bool)
        for m in self.materials:
            solid[m.id] = m.solid
            door[m.id] = m.solid and m.unlocked_by is not None
        blk = solid[self.obj] & ~(door[self.obj] & (not closed))
        blk = blk.ravel()
        d = np.full(W * H, -1, np.int32)
        q = deque()
        src = np.flatnonzero((self.floor.ravel() == target.id) | (self.obj.ravel() == target.id))
        for i in src:
            d[i] = 0
            q.append(int(i))
        while q:
            i = q.popleft()
            x, y = i % W, i // W
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < W and 0 <= ny < H:
                    j = ny * W + nx
                    if d[j] < 0 and not blk[j]:
                        d[j] = d[i] + 1
                        q.append(j)
        mx = max(1, int(d.max()))
        gx = np.zeros(W * H, np.float32)
        gy = np.zeros(W * H, np.float32)
        c = np.where(d >= 0, 1 - d / mx, 0).astype(np.float32)
        for i in np.flatnonzero(d > 0):
            x, y = i % W, i // W
            best, bx, by = d[i], 0, 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if not dx and not dy:
                        continue
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < W and 0 <= ny < H):
                        continue
                    j = ny * W + nx
                    if 0 <= d[j] < best:
                        if dx and dy and (blk[y * W + nx] or blk[ny * W + x]):
                            continue
                        best, bx, by = d[j], dx, dy
            n = np.hypot(bx, by) or 1.0
            gx[i], gy[i] = bx / n, by / n
        out = dict(d=d, max=mx, gx=gx, gy=gy, c=c)
        self._fields[key] = out
        return out

    def keys(self) -> list[Material]:
        seen, out = set(), []
        for m in self.materials:
            if m.unlocked_by and m.unlocked_by.id not in seen:
                seen.add(m.unlocked_by.id)
                out.append(m.unlocked_by)
        return out

    def __repr__(self):
        return f"World({self.W}x{self.H}, {len(self.materials)} materials, {len(self.species_list)} species)"
