"""Procedural villages: districts split by rivers and fences, streets, houses, forests, patrolling carts, and a chain of
puzzles that must be solved in order to reach the festival square.

Every village shares the same material set, so one brain can be trained on thousands of different maps.

    v = generate(seed=7)                       # 72 x 48, three or four districts
    v = generate(seed=7, size=(96, 56), districts=6)    # a bigger one
    world = v.to_world()
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

# ---- terrain kinds (art and engine both read these) ---------------------------------------------------------------
GRASS, ROAD, PLAZA, WATER, BRIDGE, GATE, HOUSE, TREE, FENCE, ROCK, SOLIDDECOR = range(11)
SOLID = (HOUSE, TREE, FENCE, ROCK, SOLIDDECOR)
PART_NAMES = ["planks", "rope", "nails"]


@dataclass
class Village:
    seed: int
    W: int
    H: int
    kind: np.ndarray                      # (H, W) terrain kind
    houses: list = field(default_factory=list)
    trees: list = field(default_factory=list)
    decor: list = field(default_factory=list)       # {type, x, y, ...}
    districts: list = field(default_factory=list)   # (x0, y0, x1, y1) inclusive
    barriers: list = field(default_factory=list)    # {kind, cells, axis, access, landing, district}
    stages: list = field(default_factory=list)      # {kind, cell, barrier, label, part}
    carts: list = field(default_factory=list)       # {path, period, phase}
    start: Tuple[int, int] = (2, 2)
    target: Tuple[int, int] = (2, 2)
    n_districts: int = 3
    wind: float = 0.0
    config: dict = field(default_factory=dict)

    # ---- queries -------------------------------------------------------------------------------------------------
    def passable(self, open_barriers=()) -> np.ndarray:
        """Walkable cells (carts are dynamic and ignored). ``open_barriers``: barrier indices whose doors are open."""
        ok = ~np.isin(self.kind, SOLID + (WATER,))
        for b in self.barriers:
            ok[b["rows"], b["cols"]] = b["index"] in open_barriers if False else (b["index"] in open_barriers)
        return ok

    def cart_cell(self, cart: dict, t: int) -> Tuple[int, int]:
        p = cart["path"]
        L = len(p)
        k = (t // cart["period"] + cart["phase"]) % max(1, 2 * (L - 1))
        return p[k if k < L else 2 * (L - 1) - k]

    def summary(self) -> str:
        return (f"village {self.seed}: {self.W}x{self.H}, {self.n_districts} districts, {len(self.barriers)} barriers "
                f"({', '.join(b['kind'] for b in self.barriers)}), {len(self.stages)} stages, {len(self.carts)} carts, {len(self.houses)} houses")


# ---- distance fields ----------------------------------------------------------------------------------------------
def bfs(passable: np.ndarray, goal: Tuple[int, int]) -> np.ndarray:
    """4-connected walking distance to ``goal`` (inf where unreachable)."""
    H, W = passable.shape
    D = np.full(H * W, np.inf, np.float32)
    flat = passable.ravel()
    gx, gy = goal
    D[gy * W + gx] = 0
    q = deque([gy * W + gx])
    while q:
        c = q.popleft()
        d = D[c] + 1
        x, y = c % W, c // W
        for n, ok in ((c - 1, x > 0), (c + 1, x < W - 1), (c - W, y > 0), (c + W, y < H - 1)):
            if ok and flat[n] and D[n] == np.inf:
                D[n] = d
                q.append(n)
    return D.reshape(H, W)


def gradient(D: np.ndarray, passable: np.ndarray) -> np.ndarray:
    """Unit vector at each cell pointing along the shortest path (diagonals only when neither side is blocked)."""
    H, W = D.shape
    big = np.float32(1e6)
    Dp = np.pad(np.where(np.isfinite(D), D, big), 1, constant_values=big)
    Pp = np.pad(passable, 1, constant_values=False)
    cur = Dp[1:-1, 1:-1]
    best, vec = cur.copy(), np.zeros((H, W, 2), np.float32)
    offs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    for dx, dy in offs:
        nb = Dp[1 + dy:1 + dy + H, 1 + dx:1 + dx + W]
        if dx and dy:
            ok = Pp[1:-1 + 0 or None, 1 + 0:W + 1][:0] if False else (Pp[1:1 + H, 1 + dx:1 + dx + W] & Pp[1 + dy:1 + dy + H, 1:1 + W])
            nb = np.where(ok, nb + 0.4, big)          # diagonals cost slightly more, so straight lines win ties
        better = nb < best - 1e-6
        best = np.where(better, nb, best)
        vec[better] = (dx, dy)
    n = np.hypot(vec[..., 0], vec[..., 1])
    vec /= np.maximum(n, 1e-6)[..., None]
    return vec


# ---- generator ----------------------------------------------------------------------------------------------------
def _grid_layout(nd: int, rng) -> Tuple[int, int, list]:
    """(cols, rows, snake order of grid cells) for ``nd`` playable districts."""
    if nd <= 3 and rng.random() < 0.55:
        cols, rows, order = 3, 1, [(0, 0), (1, 0), (2, 0)]
    elif nd <= 4:
        cols, rows = 2, 2
        order = [(0, 0), (1, 0), (1, 1), (0, 1)][:max(3, nd)]
    elif nd == 5:
        cols, rows, order = 3, 2, [(0, 0), (1, 0), (2, 0), (2, 1), (1, 1)]
    else:
        cols, rows, order = 3, 2, [(0, 0), (1, 0), (2, 0), (2, 1), (1, 1), (0, 1)]
    if rng.random() < .5: order = [(cols - 1 - c, r) for c, r in order]
    if rng.random() < .5: order = [(c, rows - 1 - r) for c, r in order]
    return cols, rows, order


def generate(seed: int = 0, size: Tuple[int, int] = (72, 48), districts: Optional[int] = None, carts: float = 1.0,
             density: float = 1.0, _retry: int = 0) -> Village:
    rng = np.random.default_rng(seed + 100003 * _retry)
    W, H = size
    nd = districts or int(rng.choice([3, 4, 4]))
    cols, rows, order = _grid_layout(nd, rng)
    nd = len(order)
    kind = np.full((H, W), GRASS, np.uint8)
    V = Village(seed, W, H, kind, n_districts=nd, config=dict(size=size, districts=nd, carts=carts, density=density))

    # -- grid lines and bands -------------------------------------------------------------------------------------
    jit = lambda: int(rng.integers(-3, 4))
    xs = [int(round(W * i / cols)) + (jit() if 0 < i < cols else 0) for i in range(cols + 1)]
    ys = [int(round(H * j / rows)) + (jit() if 0 < j < rows else 0) for j in range(rows + 1)]
    band_hw, margin = 1, 4

    def inner(c, r):
        x0 = xs[c] + (margin if c > 0 else 3); x1 = xs[c + 1] - 1 - (margin if c < cols - 1 else 3)
        y0 = ys[r] + (margin if r > 0 else 3); y1 = ys[r + 1] - 1 - (margin if r < rows - 1 else 3)
        return (x0, y0, x1, y1)

    rects = [inner(c, r) for c, r in order]
    V.districts = rects
    used = set(order)
    wig = lambda amp, ph, fr, t: int(round(amp * np.sin(t * fr + ph)))
    band_cells = {}                                   # ("v"|"h", index) -> list of (x, y) of the band (water or fence)
    band_style = {}
    for i in range(1, cols):                          # vertical bands
        ph, fr, amp = rng.uniform(0, 6.3), rng.uniform(.12, .25), 1
        style = "river" if rng.random() < .62 else "fence"
        cells = []
        for y in range(H):
            cx = xs[i] + wig(amp, ph, fr, y)
            for x in range(cx - (band_hw if style == "river" else 0), cx + (band_hw if style == "river" else 0) + 1):
                cells.append((x, y))
        band_cells[("v", i)] = cells; band_style[("v", i)] = style
    for j in range(1, rows):
        ph, fr, amp = rng.uniform(0, 6.3), rng.uniform(.12, .25), 1
        style = "river" if rng.random() < .62 else "fence"
        cells = []
        for x in range(W):
            cy = ys[j] + wig(amp, ph, fr, x)
            for y in range(cy - (band_hw if style == "river" else 0), cy + (band_hw if style == "river" else 0) + 1):
                cells.append((x, y))
        band_cells[("h", j)] = cells; band_style[("h", j)] = style
    # non-playable grid cells become a lake or a wood
    for c in range(cols):
        for r in range(rows):
            if (c, r) not in used:
                lake = rng.random() < .6
                for y in range(ys[r], ys[r + 1]):
                    for x in range(xs[c], xs[c + 1]):
                        kind[y, x] = WATER if lake else TREE
    for (ax, idx), cells in band_cells.items():
        st = band_style[(ax, idx)]
        for x, y in cells:
            if 0 <= x < W and 0 <= y < H: kind[y, x] = WATER if st == "river" else FENCE
    reserved = np.zeros((H, W), bool)                  # cells we must keep clear of houses and trees
    road = np.zeros((H, W), bool)

    # -- barriers between consecutive districts ---------------------------------------------------------------
    def crossing(a_idx: int):
        (ca, ra), (cb, rb) = order[a_idx], order[a_idx + 1]
        A, B = rects[a_idx], rects[a_idx + 1]
        if ra == rb:                                   # vertical band between columns
            bi = max(ca, cb); axis = "v"; sty = band_style[("v", bi)]
            lo = max(A[1], B[1]) + 3; hi = min(A[3], B[3]) - 4
            y0 = int(rng.integers(lo, max(lo + 1, hi + 1)))
            rowsl = [y0, y0 + 1]
            cells = sorted({(x, y) for (x, y) in band_cells[("v", bi)] if y in rowsl})
            xmin, xmax = min(c[0] for c in cells), max(c[0] for c in cells)
            if ca < cb: access, landing = (xmin - 1, y0), (xmax + 1, y0)
            else: access, landing = (xmax + 1, y0), (xmin - 1, y0)
        else:
            bi = max(ra, rb); axis = "h"; sty = band_style[("h", bi)]
            lo = max(A[0], B[0]) + 3; hi = min(A[2], B[2]) - 4
            x0 = int(rng.integers(lo, max(lo + 1, hi + 1)))
            colsl = [x0, x0 + 1]
            cells = sorted({(x, y) for (x, y) in band_cells[("h", bi)] if x in colsl})
            ymin, ymax = min(c[1] for c in cells), max(c[1] for c in cells)
            if ra < rb: access, landing = (x0, ymin - 1), (x0, ymax + 1)
            else: access, landing = (x0, ymax + 1), (x0, ymin - 1)
        return dict(kind="bridge" if sty == "river" else "gate", cells=cells, axis=axis, access=access, landing=landing,
                    district=a_idx, index=a_idx)

    for a in range(nd - 1):
        b = crossing(a)
        b["rows"] = np.array([c[1] for c in b["cells"]]); b["cols"] = np.array([c[0] for c in b["cells"]])
        for x, y in b["cells"]: kind[y, x] = BRIDGE if b["kind"] == "bridge" else GATE
        V.barriers.append(b)

    # -- per district: nodes, roads --------------------------------------------------------------------------------
    def inside(R, x, y, m=0): return R[0] + m <= x <= R[2] - m and R[1] + m <= y <= R[3] - m

    def stamp(R, x, y):
        for dx in (0, 1):
            for dy in (0, 1):
                xx, yy = x + dx, y + dy
                if inside(R, xx, yy) and kind[yy, xx] in (GRASS, ROAD, PLAZA): road[yy, xx] = True

    def lay_road(R, p, q):
        pts = [p]
        if rng.random() < .75:                         # a bend in the middle makes streets wind
            mx = int(np.clip(rng.integers(min(p[0], q[0]) - 3, max(p[0], q[0]) + 4), R[0], R[2]))
            my = int(np.clip(rng.integers(min(p[1], q[1]) - 3, max(p[1], q[1]) + 4), R[1], R[3]))
            pts.append((mx, my))
        pts.append(q)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if rng.random() < .5:
                for x in range(min(ax, bx), max(ax, bx) + 1): stamp(R, x, ay)
                for y in range(min(ay, by), max(ay, by) + 1): stamp(R, bx, y)
            else:
                for y in range(min(ay, by), max(ay, by) + 1): stamp(R, ax, y)
                for x in range(min(ax, bx), max(ax, bx) + 1): stamp(R, x, by)

    def plaza(R, c, r=1):
        for y in range(c[1] - r, c[1] + r + 1):
            for x in range(c[0] - r, c[0] + r + 1):
                if inside(R, x, y) and kind[y, x] in (GRASS, ROAD, PLAZA): kind[y, x] = PLAZA; road[y, x] = True; reserved[y, x] = True

    def far_enough(pts, p, d): return all(abs(p[0] - q[0]) + abs(p[1] - q[1]) >= d for q in pts)

    def sample(R, pts, d, tries=300, m=3):
        for _ in range(tries):
            p = (int(rng.integers(R[0] + m, R[2] - m + 1)), int(rng.integers(R[1] + m, R[3] - m + 1)))
            if far_enough(pts, p, d) and kind[p[1], p[0]] == GRASS: return p
        return None

    def clamp_in(R, p): return (int(np.clip(p[0], R[0], R[2])), int(np.clip(p[1], R[1], R[3])))

    stages = []
    spawn = None
    for k in range(nd):
        R = rects[k]
        if k == 0:
            nodes_prev = []
            # start far from the exit
            exit_b = V.barriers[0]["access"]
            for _ in range(200):
                s = sample(R, [], 0)
                if s and abs(s[0] - exit_b[0]) + abs(s[1] - exit_b[1]) > 0.7 * (R[2] - R[0] + R[3] - R[1]) * .55: break
            entry = s
            V.start = entry
        else:
            entry = clamp_in(R, V.barriers[k - 1]["landing"])
        exitp = clamp_in(R, V.barriers[k]["access"]) if k < nd - 1 else None
        pts = [entry] + ([exitp] if exitp else [])
        plaza(R, entry, 1)
        if k == nd - 1:                                # the festival square
            tgt = sample(R, pts, 14, m=4) or sample(R, pts, 6, m=4) or ((R[0] + R[2]) // 2, (R[1] + R[3]) // 2)
            V.target = tgt; pts.append(tgt)
        bar = V.barriers[k] if k < nd - 1 else None
        items = []
        if bar:
            nparts = 1 if bar["kind"] == "gate" else int(rng.choice([2, 2, 3]))
            for _ in range(nparts + (1 if bar["kind"] == "bridge" else 0)):
                p = sample(R, pts, 9) or sample(R, pts, 5)
                if p is None: p = clamp_in(R, (int(rng.integers(R[0], R[2] + 1)), int(rng.integers(R[1], R[3] + 1))))
                pts.append(p); items.append(p)
        deco_pts = []
        for _ in range(int(rng.integers(1, 3))):
            p = sample(R, pts + deco_pts, 8)
            if p: deco_pts.append(p)
        allp = pts + deco_pts
        # a street network: nearest-neighbour spanning tree plus a loop or two
        conn, rest = [allp[0]], allp[1:]
        edges = []
        while rest:
            bd, bp, bq = 1e9, None, None
            for q in rest:
                for p in conn:
                    d = abs(p[0] - q[0]) + abs(p[1] - q[1])
                    if d < bd: bd, bp, bq = d, p, q
            edges.append((bp, bq)); conn.append(bq); rest.remove(bq)
        for _ in range(int(rng.integers(1, 3))):
            if len(allp) > 3:
                i, j = rng.choice(len(allp), 2, replace=False); edges.append((allp[i], allp[j]))
        for p, q in edges: lay_road(R, p, q)
        for p in allp: plaza(R, p, 1)
        for p in deco_pts: V.decor.append(dict(type=str(rng.choice(["well", "market", "market", "lamp"])), x=p[0], y=p[1]))
        # stages for this district
        if bar:
            if bar["kind"] == "gate":
                stages.append(dict(kind="fetch", cell=items[0], barrier=k, part="key", label="Find the gate key"))
            else:
                for pi, p in enumerate(items[:-1]):
                    stages.append(dict(kind="fetch", cell=p, barrier=k, part=PART_NAMES[pi], label=f"Find the {PART_NAMES[pi]}"))
                stages.append(dict(kind="workshop", cell=items[-1], barrier=k, part="bridge", label="Build the bridge at the workshop"))
            stages.append(dict(kind="cross", cell=bar["landing"], barrier=k, part="", label="Cross the bridge" if bar["kind"] == "bridge" else "Pass through the gate"))
            V.decor.append(dict(type="workshop" if bar["kind"] == "bridge" else "gatehouse", x=items[-1][0], y=items[-1][1], barrier=k))
        else:
            stages.append(dict(kind="final", cell=V.target, barrier=-1, part="", label="Reach the festival square"))
    V.stages = stages
    keep = [(s["cell"][0], s["cell"][1]) for s in stages] + [V.start]
    for x, y in keep:
        plaza(rects[0], (x, y), 0) if False else None

    # banks: carve a two-wide road from each district's edge across the margin to the crossing
    def carve(R, bank, axis):
        bx, by = bank
        if axis == "v":
            ex = int(np.clip(bx, R[0], R[2]))
            for x in range(min(bx, ex), max(bx, ex) + 1):
                for y in (by, by + 1):
                    if 0 <= y < H and kind[y, x] in (GRASS, TREE, ROCK, ROAD): road[y, x] = True; kind[y, x] = GRASS if kind[y, x] != ROAD else ROAD
        else:
            ey = int(np.clip(by, R[1], R[3]))
            for y in range(min(by, ey), max(by, ey) + 1):
                for x in (bx, bx + 1):
                    if 0 <= x < W and kind[y, x] in (GRASS, TREE, ROCK, ROAD): road[y, x] = True; kind[y, x] = GRASS if kind[y, x] != ROAD else ROAD
    for b in V.barriers:
        carve(rects[b["district"]], b["access"], b["axis"])
        carve(rects[b["district"] + 1], b["landing"], b["axis"])

    # -- apply roads, then houses, trees, ponds ----------------------------------------------------------------------
    kind[(road) & (kind == GRASS)] = ROAD
    for b in V.barriers:
        for x, y in b["cells"]: reserved[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = True
    reserved |= road
    pad = lambda m, r=1: np.pad(m, r)
    # distance to nearest road (chebyshev, via repeated dilation)
    near_road = np.full((H, W), 99, np.int16)
    cur = road.copy(); near_road[cur] = 0
    for d in range(1, 8):
        nxt = cur.copy()
        nxt[1:, :] |= cur[:-1, :]; nxt[:-1, :] |= cur[1:, :]; nxt[:, 1:] |= cur[:, :-1]; nxt[:, :-1] |= cur[:, 1:]
        nxt[1:, 1:] |= cur[:-1, :-1]; nxt[:-1, :-1] |= cur[1:, 1:]; nxt[1:, :-1] |= cur[:-1, 1:]; nxt[:-1, 1:] |= cur[1:, :-1]
        near_road[nxt & ~cur] = d; cur = nxt
    house_id = np.full((H, W), -1, np.int32)
    for k, R in enumerate(rects):
        area = (R[2] - R[0]) * (R[3] - R[1])
        for _ in range(int(area * .9 * density)):
            w, h = int(rng.choice([3, 3, 4, 5])), int(rng.choice([3, 3, 4]))
            x = int(rng.integers(R[0] + 1, R[2] - w + 1)); y = int(rng.integers(R[1] + 1, R[3] - h + 1))
            sl = (slice(y, y + h), slice(x, x + w))
            if (kind[sl] != GRASS).any() or reserved[sl].any(): continue
            if near_road[sl].min() > 3 or near_road[sl].min() < 1: continue
            y0, y1, x0, x1 = max(0, y - 1), min(H, y + h + 1), max(0, x - 1), min(W, x + w + 1)
            if (house_id[y0:y1, x0:x1] >= 0).any(): continue
            hid = len(V.houses)
            house_id[sl] = hid; kind[sl] = HOUSE
            # the door faces the nearest road
            best, side = 99, "s"
            for sd, (cx, cy) in dict(n=(x + w // 2, y - 1), s=(x + w // 2, y + h), w=(x - 1, y + h // 2), e=(x + w, y + h // 2)).items():
                if 0 <= cx < W and 0 <= cy < H and near_road[cy, cx] < best: best, side = near_road[cy, cx], sd
            V.houses.append(dict(x=x, y=y, w=w, h=h, roof=int(rng.integers(0, 6)), door=side, district=k))
    # ponds
    for k, R in enumerate(rects):
        for _ in range(int(rng.integers(0, 3))):
            cx, cy, rr = int(rng.integers(R[0] + 3, R[2] - 2)), int(rng.integers(R[1] + 3, R[3] - 2)), int(rng.integers(2, 4))
            ys_, xs_ = np.ogrid[:H, :W]
            m = ((xs_ - cx) ** 2 / (rr * 1.3) ** 2 + (ys_ - cy) ** 2 / rr ** 2) <= 1
            m &= (kind == GRASS) & (near_road > 1) & (house_id < 0)
            if m.sum() > 5: kind[m] = WATER
    # forest and scattered rocks: smooth noise gives clumps
    from scipy.ndimage import gaussian_filter
    noise = gaussian_filter(rng.random((H, W)), 2.0)
    noise = (noise - noise.min()) / (noise.max() - noise.min())
    inner_mask = np.zeros((H, W), bool)
    for R in rects: inner_mask[R[1]:R[3] + 1, R[0]:R[2] + 1] = True
    for y in range(H):
        for x in range(W):
            if kind[y, x] != GRASS: continue
            nr = near_road[y, x]
            p = 0.0
            if nr >= 3: p = 0.62 if noise[y, x] > .56 else 0.06
            elif nr == 2: p = 0.07
            if not inner_mask[y, x]: p = 0.9
            if reserved[y, x]: p = 0
            if rng.random() < p * (density if inner_mask[y, x] else 1):
                kind[y, x] = TREE; V.trees.append((x, y, int(rng.integers(0, 3))))
            elif nr >= 2 and rng.random() < .01:
                kind[y, x] = ROCK
    # forest ring
    kind[:2, :] = TREE; kind[-2:, :] = TREE; kind[:, :2] = TREE; kind[:, -2:] = TREE
    V.trees = [(x, y, v) for (x, y, v) in V.trees if kind[y, x] == TREE]
    for y in range(H):
        for x in range(W):
            if kind[y, x] == TREE and (x < 2 or y < 2 or x >= W - 2 or y >= H - 2): V.trees.append((x, y, int(rng.integers(0, 3))))
    # a windmill sits on one of the houses' lots
    wm = [h for h in V.houses if h["w"] >= 4]
    if wm:
        h = wm[int(rng.integers(len(wm)))]; h["windmill"] = True; V.wind = float(rng.uniform(0, 6.28))
    # -- carts ------------------------------------------------------------------------------------------------------
    stage_cells = [s["cell"] for s in stages] + [V.start] + [b["access"] for b in V.barriers] + [b["landing"] for b in V.barriers]
    passable_road = (kind == ROAD) | (kind == PLAZA)
    cands = []
    for y in range(H - 1):
        x = 0
        while x < W:
            if passable_road[y, x] and passable_road[y + 1, x]:
                x0 = x
                while x < W and passable_road[y, x] and passable_road[y + 1, x]: x += 1
                if x - x0 >= 9: cands.append(("h", x0, x - 1, y))
            else: x += 1
    for x in range(W - 1):
        y = 0
        while y < H:
            if passable_road[y, x] and passable_road[y, x + 1]:
                y0 = y
                while y < H and passable_road[y, x] and passable_road[y, x + 1]: y += 1
                if y - y0 >= 9: cands.append(("v", y0, y - 1, x))
            else: y += 1
    rng.shuffle(cands)
    want = int(round((2 + nd) * carts))
    for ax, a0, a1, c in cands:
        if len(V.carts) >= want: break
        lane = c + int(rng.integers(0, 2))
        path = [(t, lane) if ax == "h" else (lane, t) for t in range(a0, a1 + 1)]
        path = [p for p in path if all(abs(p[0] - s[0]) + abs(p[1] - s[1]) > 3 for s in stage_cells)]
        # keep the longest contiguous piece
        if len(path) < 6: continue
        if any(abs(p[0] - q["path"][0][0]) + abs(p[1] - q["path"][0][1]) < 3 for q in V.carts for p in path[:1]): continue
        V.carts.append(dict(path=path, period=int(rng.integers(3, 6)), phase=int(rng.integers(0, 60)), kind=str(rng.choice(["hay", "barrel", "cart"]))))
    # -- solvable? --------------------------------------------------------------------------------------------------
    if not check_solvable(V) and _retry < 8:
        return generate(seed, size, districts, carts, density, _retry + 1)
    V.config["retry"] = _retry
    return V


def stage_open(V: Village, s: int) -> set:
    """Barriers open while working on stage ``s`` (those whose crossing stage is ``s`` or earlier)."""
    return {st["barrier"] for i, st in enumerate(V.stages) if st["kind"] == "cross" and i <= s}


def check_solvable(V: Village) -> bool:
    prev = V.start
    for s, st in enumerate(V.stages):
        ok = V.passable(stage_open(V, s))
        D = bfs(ok, st["cell"])
        if not np.isfinite(D[prev[1], prev[0]]): return False
        prev = st["cell"]
    return True
