"""Make a 2D world (a plane to put agents on): maze, rooms, terrain or streets, from a seed.

``generate(kind, seed, cols, rows)`` returns a ``Plan2D``: coloured rectangles in metres (1 cell = 1 m) with a role and a
name each, plus the start and goal when the kind has them. ``write(plan, directory)`` saves ``world.svg`` (vector) and
``world.png`` (image) and the ``world.json`` that names what is in it. Pure numpy and Pillow, no engine.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

KINDS = ("maze", "rooms", "terrain", "streets", "electorate")
MIN_CELLS, MAX_CELLS = 8, 120
PX_PER_M = 16

COLOURS = {"floor": "#f3efe6", "wall": "#2d3340", "start": "#2f9e6b", "goal": "#d9534f", "door": "#f3efe6",
           "water": "#6fa8dc", "sand": "#e6d8a8", "grass": "#9ccc7a", "forest": "#4f8a4f", "rock": "#8a8f98",
           "road": "#55595f", "building": "#c9a98b", "park": "#9ccc7a", "plaza": "#d8d2c4"}


@dataclass
class Plan2D:
    kind: str
    seed: int
    width: int
    height: int
    rects: list[tuple[float, float, float, float, str, str]] = field(default_factory=list)   # x, y, w, h, role, name
    start: tuple[float, float] | None = None
    goal: tuple[float, float] | None = None
    meta: dict = field(default_factory=dict)         # kind-specific data: an electorate keeps its blocs here

    def add(self, x, y, w, h, role, name=""):
        self.rects.append((float(x), float(y), float(w), float(h), role, name or role))


def _merge_runs(plan: Plan2D, grid: np.ndarray, roles: list[str], prefix: str) -> None:
    """Rectangles from a grid of role indices: merge equal cells along each row, then equal runs stacked in consecutive rows."""
    h, w = grid.shape
    open_runs: dict[tuple[int, int, int], list] = {}
    done: list = []
    for y in range(h + 1):
        runs = {}
        if y < h:
            x = 0
            while x < w:
                v = int(grid[y, x]); x0 = x
                while x < w and int(grid[y, x]) == v:
                    x += 1
                runs[(x0, x - x0, v)] = True
        for key in list(open_runs):
            if key not in runs:
                done.append(open_runs.pop(key))
        for key in runs:
            if key in open_runs:
                open_runs[key][3] += 1
            else:
                open_runs[key] = [key[0], y, key[1], 1, key[2]]
    for n, (x, y, rw, rh, v) in enumerate(done):
        plan.add(x, y, rw, rh, roles[v], f"{prefix}_{n}")


def _maze(rng, cols, rows) -> Plan2D:
    cw, ch = cols // 2, rows // 2                      # cells of the maze; walls take the odd grid lines
    cw, ch = max(cw, 3), max(ch, 3)
    w, h = cw * 2 + 1, ch * 2 + 1
    grid = np.ones((h, w), dtype=int)                  # 1 wall, 0 floor
    stack, seen = [(0, 0)], {(0, 0)}
    grid[1, 1] = 0
    while stack:
        cx, cy = stack[-1]
        nbrs = [(cx + dx, cy + dy, dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= cx + dx < cw and 0 <= cy + dy < ch and (cx + dx, cy + dy) not in seen]
        if not nbrs:
            stack.pop()
            continue
        nx, ny, dx, dy = nbrs[int(rng.integers(len(nbrs)))]
        grid[2 * ny + 1 - dy, 2 * nx + 1 - dx] = 0
        grid[2 * ny + 1, 2 * nx + 1] = 0
        seen.add((nx, ny)); stack.append((nx, ny))
    p = Plan2D("maze", 0, w, h)
    p.add(0, 0, w, h, "floor", "floor")
    _merge_runs(p, grid, ["floor", "wall"], "wall")
    p.rects = [r for r in p.rects if not (r[4] == "floor" and r[5] != "floor")]
    p.start, p.goal = (1.5, 1.5), (w - 1.5, h - 1.5)
    return p


def _rooms(rng, cols, rows) -> Plan2D:
    p = Plan2D("rooms", 0, cols, rows)
    p.add(0, 0, cols, rows, "floor", "floor")
    leaves: list[tuple[int, int, int, int]] = []
    walls: list[tuple[int, int, int, int]] = []

    def split(x, y, w, h, depth):
        if depth == 0 or (w < 12 and h < 12):
            leaves.append((x, y, w, h)); return
        vertical = w >= h if abs(w - h) > 3 else bool(rng.integers(2))
        if vertical and w >= 12:
            cut = int(rng.integers(5, w - 4)); walls.append((x + cut, y, 1, h))
            door = int(rng.integers(y + 1, y + h - 2)); walls.append((-(x + cut), door, 1, 2))     # negative x marks a door gap
            split(x, y, cut, h, depth - 1); split(x + cut + 1, y, w - cut - 1, h, depth - 1)
        elif h >= 12:
            cut = int(rng.integers(5, h - 4)); walls.append((x, y + cut, w, 1))
            door = int(rng.integers(x + 1, x + w - 2)); walls.append((door, -(y + cut) - 1, 2, 1))
            split(x, y, w, cut, depth - 1); split(x, y + cut + 1, w, h - cut - 1, depth - 1)
        else:
            leaves.append((x, y, w, h))
    split(1, 1, cols - 2, rows - 2, 4)
    grid = np.zeros((rows, cols), dtype=int)
    grid[0, :] = grid[-1, :] = 1; grid[:, 0] = grid[:, -1] = 1
    doors = []
    for x, y, w, h in walls:
        if x < 0 or y < 0:
            doors.append((abs(x) if x < 0 else x, abs(y + 1) if y < 0 else y, w, h))
        else:
            grid[y:y + h, x:x + w] = 1
    for x, y, w, h in doors:
        grid[y:y + h, x:x + w] = 0
    _merge_runs(p, grid, ["floor", "wall"], "wall")
    p.rects = [r for r in p.rects if not (r[4] == "floor" and r[5] != "floor")]
    p.rects = p.rects + [(x + w / 2, y + h / 2, 0.0, 0.0, "room", f"room_{n}") for n, (x, y, w, h) in enumerate(leaves)]
    p.start = (leaves[0][0] + 1.5, leaves[0][1] + 1.5)
    p.goal = (leaves[-1][0] + leaves[-1][2] - 1.5, leaves[-1][1] + leaves[-1][3] - 1.5)
    return p


def _noise(rng, w, h, scale):
    cw, ch = max(2, w // scale + 2), max(2, h // scale + 2)
    coarse = rng.random((ch, cw))
    ys = np.linspace(0, ch - 1.001, h); xs = np.linspace(0, cw - 1.001, w)
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    a, b = coarse[np.ix_(y0, x0)], coarse[np.ix_(y0, x0 + 1)]
    c, d = coarse[np.ix_(y0 + 1, x0)], coarse[np.ix_(y0 + 1, x0 + 1)]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def _terrain(rng, cols, rows) -> Plan2D:
    h = 0.65 * _noise(rng, cols, rows, 12) + 0.35 * _noise(rng, cols, rows, 5)
    m = 0.5 * _noise(rng, cols, rows, 9) + 0.5 * _noise(rng, cols, rows, 4)
    grid = np.where(h < 0.36, 0, np.where(h < 0.42, 1, np.where(h > 0.66, 4, np.where(m > 0.55, 3, 2))))
    p = Plan2D("terrain", 0, cols, rows)
    _merge_runs(p, grid, ["water", "sand", "grass", "forest", "rock"], "area")
    land = np.argwhere(grid >= 1)
    if len(land):
        a, b = land[int(rng.integers(len(land)))], land[int(rng.integers(len(land)))]
        p.start, p.goal = (float(a[1]) + 0.5, float(a[0]) + 0.5), (float(b[1]) + 0.5, float(b[0]) + 0.5)
    return p


def _streets(rng, cols, rows) -> Plan2D:
    p = Plan2D("streets", 0, cols, rows)
    p.add(0, 0, cols, rows, "plaza", "ground")
    xs, x = [], 0
    while x < cols:
        xs.append(x); x += int(rng.integers(10, 16))
    ys, y = [], 0
    while y < rows:
        ys.append(y); y += int(rng.integers(10, 16))
    xs.append(cols); ys.append(rows)
    for n, x in enumerate(xs[:-1]):
        p.add(max(0, x - 1), 0, 2 if x else 1, rows, "road", f"road_v{n}")
    for n, y in enumerate(ys[:-1]):
        p.add(0, max(0, y - 1), cols, 2 if y else 1, "road", f"road_h{n}")
    k = 0
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            x0, x1 = xs[i] + 1, xs[i + 1] - 1
            y0, y1 = ys[j] + 1, ys[j + 1] - 1
            if x1 - x0 < 3 or y1 - y0 < 3:
                continue
            role = "park" if rng.random() < 0.15 else "building"
            p.add(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1, role, f"{role}_{k}")
            k += 1
    p.start, p.goal = (0.5, rows / 2), (cols - 0.5, rows / 2)
    return p


_MAKERS = {"maze": _maze, "rooms": _rooms, "terrain": _terrain, "streets": _streets}


def _electorate(seed: int, cols: int, rows: int) -> Plan2D:
    """A political landscape: voting blocs on a plane where position is opinion (see ``kernel.world_electorate``)."""
    from .world_electorate import random_electorate
    el = random_electorate(seed, cols, rows)
    p = Plan2D("electorate", seed, cols, rows, meta={"electorate": el})
    for b in el.blocs:
        p.add(b.mu[0], b.mu[1], 0, 0, "bloc", b.name)
    return p


def generate(kind: str = "maze", seed: int = 0, cols: int = 40, rows: int = 40) -> Plan2D:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}.")
    if not (MIN_CELLS <= cols <= MAX_CELLS and MIN_CELLS <= rows <= MAX_CELLS):
        raise ValueError(f"cols and rows must be {MIN_CELLS}-{MAX_CELLS} (1 cell = 1 m).")
    if kind == "electorate":
        return _electorate(int(seed), int(cols), int(rows))
    rng = np.random.default_rng(int(seed))
    plan = _MAKERS[kind](rng, int(cols), int(rows))
    plan.seed = int(seed)
    return plan


def svg(plan: Plan2D) -> str:
    if plan.kind == "electorate":
        from .world_electorate import svg as _svg
        return _svg(plan.meta["electorate"], PX_PER_M)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {plan.width} {plan.height}" width="{plan.width * PX_PER_M}" height="{plan.height * PX_PER_M}">']
    for x, y, w, h, role, name in plan.rects:
        if w <= 0 or h <= 0:
            continue
        out.append(f'<rect id="{name}" data-role="{role}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{COLOURS.get(role, "#cccccc")}"/>')
    for role, pt in (("start", plan.start), ("goal", plan.goal)):
        if pt:
            out.append(f'<circle id="{role}" data-role="{role}" cx="{pt[0]:g}" cy="{pt[1]:g}" r="0.7" fill="{COLOURS[role]}"/>')
    out.append("</svg>")
    return "\n".join(out)


def png(plan: Plan2D, path: Path) -> None:
    if plan.kind == "electorate":
        from .world_electorate import render_image
        render_image(plan.meta["electorate"]).save(path, "PNG")
        return
    from PIL import Image, ImageDraw
    s = PX_PER_M
    img = Image.new("RGB", (plan.width * s, plan.height * s), COLOURS["floor"])
    d = ImageDraw.Draw(img)
    for x, y, w, h, role, _ in plan.rects:
        if w > 0 and h > 0:
            d.rectangle([x * s, y * s, (x + w) * s - 1, (y + h) * s - 1], fill=COLOURS.get(role, "#cccccc"))
    for role, pt in (("start", plan.start), ("goal", plan.goal)):
        if pt:
            d.ellipse([(pt[0] - 0.7) * s, (pt[1] - 0.7) * s, (pt[0] + 0.7) * s, (pt[1] + 0.7) * s], fill=COLOURS[role])
    img.save(path, "PNG")


def manifest(plan: Plan2D) -> dict:
    from .world_manifest import Entity, WorldManifest
    m = WorldManifest(name=f"{plan.kind}_{plan.seed}", dimension="2d", gravity=None, units={"length": "m", "time": "s"},
                      bounds={"min": [0.0, 0.0], "max": [float(plan.width), float(plan.height)]},
                      description=f"A {plan.width} x {plan.height} m {plan.kind} (seed {plan.seed}).")
    if plan.kind == "electorate":
        from .world_electorate import entity_tags
        el = plan.meta["electorate"]
        sh = el.arrays()[0]
        m.description = f"A {plan.width} x {plan.height} m political landscape (seed {plan.seed}): {len(el.blocs)} voting blocs; position is opinion."
        m.entities = [Entity(id=b.name, kind="point", role="bloc", tags=entity_tags(b, float(s))) for b, s in zip(el.blocs, sh)]
        return m
    for x, y, w, h, role, name in plan.rects:
        m.entities.append(Entity(id=name, kind="rect" if w and h else "point", role=role, tags=[]))
    for role, pt in (("start", plan.start), ("goal", plan.goal)):
        if pt:
            m.entities.append(Entity(id=role, kind="point", role=role, tags=[f"{pt[0]:g},{pt[1]:g}"]))
    return m


def write(plan: Plan2D, directory: str | Path) -> dict[str, str]:
    """Save ``world.svg``, ``world.png`` and ``world.json`` in ``directory``. Returns {form: file name}."""
    from .world_manifest import write_manifest
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    (d / "world.svg").write_text(svg(plan), encoding="utf-8")
    png(plan, d / "world.png")
    m = manifest(plan)
    m.forms = {"raster2d": "world.png", "svg2d": "world.svg"}
    write_manifest(m, d)
    return dict(m.forms)
