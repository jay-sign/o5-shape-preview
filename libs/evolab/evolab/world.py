"""World, materials and species: everything that is *not* the brain."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
from pathlib import Path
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

    @classmethod
    def from_image(
        cls,
        path: str | Path,
        *,
        max_dim: int = 60,
        wall_name: str = "Wall",
        wall_color: Optional[str] = None,
        goal_name: str = "Goal",
        goal_color: str = "#D79B14",
        water_name: str = "Water",
        water_color: str = "#4C86C6",
        energy: bool = False,
        drain: float = 0.25,
        seed: Optional[int] = None,
    ) -> "World":
        """Build a 2-D grid World from a project's ``world.svg`` or raster image (``world.png``).

        Creates named solid wall, goal (floor), and optional water materials plus a carved start_area and
        goal patch. Look up materials afterward via ``world.material(goal_name)``.
        """
        src = Path(path)
        if not src.is_file():
            raise FileNotFoundError(f"2D world file not found: {src}")
        start_pt, goal_pt = None, None
        ext = src.suffix.lower()

        if ext == ".svg":
            import xml.etree.ElementTree as ET
            root = ET.fromstring(src.read_text(encoding="utf-8", errors="replace"))
            vb = (root.attrib.get("viewBox") or "").split()
            raw_w = int(round(float(vb[2]))) if len(vb) == 4 else 40
            raw_h = int(round(float(vb[3]))) if len(vb) == 4 else 26
            scale = max(1, math.ceil(max(raw_w, raw_h) / max(10, int(max_dim))))
            W, H = max(10, raw_w // scale), max(10, raw_h // scale)
            w = cls(W, H, energy=energy, drain=drain, seed=seed)
            wall = w.add(wall_name, solid=True, color=wall_color)
            goal = w.add(goal_name, floor=True, color=goal_color)
            water = None
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                role = (elem.attrib.get("data-role") or elem.attrib.get("id") or "").lower()
                if tag == "rect":
                    x = float(elem.attrib.get("x", 0)) / scale
                    y = float(elem.attrib.get("y", 0)) / scale
                    rw = float(elem.attrib.get("width", 0)) / scale
                    rh = float(elem.attrib.get("height", 0)) / scale
                    if rw <= 0 or rh <= 0:
                        continue
                    x0, y0 = max(0, int(x)), max(0, int(y))
                    x1, y1 = min(W - 1, max(x0, int(math.ceil(x + rw)) - 1)), min(H - 1, max(y0, int(math.ceil(y + rh)) - 1))
                    if role in ("wall", "building", "rock"):
                        w.fill(wall, (x0, y0, x1, y1))
                    elif role == "water":
                        if water is None:
                            water = w.add(water_name, deadly=True, color=water_color)
                        w.fill(water, (x0, y0, x1, y1))
                    elif role == "goal":
                        goal_pt = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
                    elif role == "start":
                        start_pt = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
                elif tag == "circle":
                    cx = float(elem.attrib.get("cx", 0)) / scale
                    cy = float(elem.attrib.get("cy", 0)) / scale
                    if role == "start":
                        start_pt = (cx, cy)
                    elif role == "goal":
                        goal_pt = (cx, cy)
        else:
            from PIL import Image
            im = Image.open(src).convert("RGB")
            scale = max(1, math.ceil(max(im.width, im.height) / max(10, int(max_dim))))
            W, H = max(10, im.width // scale), max(10, im.height // scale)
            arr = np.asarray(im.resize((W, H), Image.NEAREST))
            lum = arr.mean(axis=2)
            w = cls(W, H, energy=energy, drain=drain, seed=seed)
            wall = w.add(wall_name, solid=True, color=wall_color)
            goal = w.add(goal_name, floor=True, color=goal_color)
            for yy in range(H):
                for xx in range(W):
                    if lum[yy, xx] < 95:
                        w.put(wall, xx, yy)
            start_pt, goal_pt = (1.5, 1.5), (W - 2.5, H - 2.5)

        w.border(wall)
        free = np.argwhere(w.obj == 0)
        if goal_pt is None:
            gy, gx = free[-1] if len(free) else (H - 2, W - 2)
            goal_pt = (float(gx), float(gy))
        if start_pt is None:
            sy, sx = free[0] if len(free) else (1, 1)
            start_pt = (float(sx), float(sy))
        gx0, gy0 = max(1, min(W - 3, int(goal_pt[0]) - 1)), max(1, min(H - 3, int(goal_pt[1]) - 1))
        sx0, sy0 = max(1, min(W - 3, int(start_pt[0]) - 1)), max(1, min(H - 3, int(start_pt[1]) - 1))
        w.obj[gy0:gy0 + 2, gx0:gx0 + 2] = 0
        w.obj[sy0:sy0 + 2, sx0:sx0 + 2] = 0
        w.fill(goal, (gx0, gy0, gx0 + 1, gy0 + 1))
        w.start_area((sx0, sy0, sx0 + 1, sy0 + 1))
        return w

    @classmethod
    def from_project(cls, project_or_dir, **kw) -> "World":
        """Load the active project's 2-D world (``world.svg`` preferred, or ``world.png``)."""
        pdir = Path(getattr(project_or_dir, "dir", project_or_dir))
        for name in ("world.svg", "world.png"):
            cand = pdir / name
            if cand.is_file():
                return cls.from_image(cand, **kw)
        raise FileNotFoundError(
            "No 2D project world (world.svg or world.png) found. Create one with generate_world_2d or import_world first."
        )

    def material(self, name: str) -> Optional[Material]:
        """Look up a Material by name (case-insensitive)."""
        low = str(name or "").strip().lower()
        for m in self.materials:
            if m.name.lower() == low:
                return m
        return None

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

    def dead_ends(self, wall: Optional[Material] = None, *, max_width: int = 4) -> list[tuple[int, int]]:
        """Return `(x, y)` coordinates of corridor dead-end tips (works for `corridor=1` and `corridor>=2`).

        Excludes `start` cells and painted floor tiles (`Goal`, zones) so traps, mud, or clues
        placed on dead ends never block or overwrite the start or goal.
        """
        W, H = self.W, self.H
        if wall is not None:
            blk = (self.obj == wall.id)
        else:
            solid = np.zeros(256, bool)
            for m in self.materials:
                solid[m.id] = m.solid
            blk = solid[self.obj]

        def is_solid(x: int, y: int) -> bool:
            if not (0 <= x < W and 0 <= y < H):
                return True
            return bool(blk[y, x])

        def eligible(x: int, y: int) -> bool:
            return (1 <= x < W - 1 and 1 <= y < H - 1
                    and not blk[y, x] and self.start[y, x] == 0 and self.floor[y, x] == 0)

        found: list[tuple[int, int]] = []
        seen: set[tuple[int, int]] = set()

        # Pass 1: 1-cell-wide dead ends (3 or more solid cardinal neighbors)
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                if eligible(x, y):
                    walls = sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if is_solid(x + dx, y + dy))
                    if walls >= 3:
                        found.append((x, y))
                        seen.add((x, y))

        # Pass 2: wider corridor cul-de-sac caps (2 <= width <= max_width, bounded on both sides to depth >= 1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            px, py = -dy, dx
            for y in range(1, H - 1):
                for x in range(1, W - 1):
                    if blk[y, x] or not is_solid(x + dx, y + dy) or not is_solid(x - px, y - py):
                        continue
                    seg: list[tuple[int, int]] = []
                    for k in range(max_width + 1):
                        xk, yk = x + k * px, y + k * py
                        if is_solid(xk, yk):
                            break
                        if not is_solid(xk + dx, yk + dy):
                            seg = []
                            break
                        seg.append((xk, yk))
                    else:
                        seg = []  # wider than max_width -> open room wall, not a corridor cap
                    w = len(seg)
                    if w < 2:
                        continue
                    # Step back 1 cell away from the cap: channel must stay open across w and bounded on both flanks
                    if not (is_solid(x - px - dx, y - py - dy) and is_solid(x + w * px - dx, y + w * py - dy)):
                        continue
                    if any(is_solid(xk - dx, yk - dy) for xk, yk in seg):
                        continue
                    # Pick one interior/center eligible cell per dead-end tip without duplicating already captured corners
                    if any(c in seen for c in seg):
                        continue
                    order = sorted(range(w), key=lambda i: abs(i - (w - 1) / 2.0))
                    picked = next((seg[i] for i in order if eligible(*seg[i])), None)
                    for c in seg:
                        seen.add(c)
                    if picked is not None:
                        found.append(picked)
        return found

    def __repr__(self):
        return f"World({self.W}x{self.H}, {len(self.materials)} materials, {len(self.species_list)} species)"
