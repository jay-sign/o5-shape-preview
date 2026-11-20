"""Offline demo city: organic street grid, a river with bridges, an elevated S-curve highway with
interchanges, parks, and buildings in many stylised shapes. Deterministic for a given seed."""
from __future__ import annotations

import math

import numpy as np

from . import geo, shapes
from .config import ROAD_DEFAULTS
from .model import Area, Building, City


def make_city(seed: int = 7, size: float = 3000.0, name: str = "Harbor Demo") -> City:
    rng = np.random.default_rng(seed)
    city = City(name, geo.Projection(44.31, 8.48))
    half, sp = size / 2, 150.0
    n = int(size / sp) + 1
    mid = n // 2
    city.bounds = (-half - 100, -half - 100, half + 100, half + 100)

    ry = lambda x: 280 * np.sin(np.asarray(x) / 560 + 0.5) + 0.10 * np.asarray(x) - 120
    RW = 45.0

    # ---- grid nodes (kept out of the river)
    grid = {}
    for i in range(n):
        for j in range(n):
            x = -half + i * sp + rng.uniform(-24, 24) + 36 * math.sin(j * 0.55)
            y = -half + j * sp + rng.uniform(-24, 24) + 36 * math.sin(i * 0.5)
            d = y - float(ry(x))
            if abs(d) < 68:
                y = float(ry(x)) + (68 if d >= 0 else -68)
            grid[i, j] = city._add_node(x, y, "auto")

    def cls(k):
        return "primary" if k == mid else "secondary" if k % 5 == 0 else "tertiary" if k % 2 == 0 else "residential"

    def add_pair(u, v, road, oneway=False, bridge=False, layer=0, name="", link=False, curve=True):
        a, b = city.nodes[u], city.nodes[v]
        g = np.array([[a.x, a.y], [b.x, b.y]])
        if curve and not bridge and rng.random() < 0.35:
            perp = np.array([-(b.y - a.y), b.x - a.x]) / max(math.hypot(b.x - a.x, b.y - a.y), 1)
            g = np.array([g[0], g.mean(0) + perp * rng.uniform(-9, 9), g[1]])
        d = ROAD_DEFAULTS[road]
        seg = city._new("seg")
        kw = dict(bridge=bridge, layer=layer, name=name, link=link)
        lanes = 1 if link else d["lanes"]
        city._make_edge(seg, u, v, g, road, lanes, 50 if link else d["speed"], **kw)
        if not oneway:
            city._make_edge(seg, v, u, g[::-1].copy(), road, lanes, 50 if link else d["speed"], **kw)

    bridge_lines = {mid - 6, mid, mid + 5}
    for i in range(n):
        for j in range(n):
            for (di, dj) in ((1, 0), (0, 1)):
                ii, jj = i + di, j + dj
                if ii >= n or jj >= n:
                    continue
                k = j if di else i
                road = cls(k)
                u, v = grid[i, j], grid[ii, jj]
                a, b = city.nodes[u], city.nodes[v]
                crossing = (a.y - ry(a.x)) * (b.y - ry(b.x)) < 0
                nm = (f"Via {k}" if di else f"Corso {k}") if road != "primary" else ("Grand Avenue" if di else "Harbor Road")
                if crossing:
                    if (i if not di else -1) in bridge_lines and dj:
                        add_pair(u, v, road if road in ("primary", "secondary") else "secondary", bridge=True,
                                 layer=1, name=f"Ponte {i}")
                    continue
                if road == "residential" and rng.random() < 0.12:
                    continue
                one = road == "residential" and k % 4 == 1
                if one and (k // 4) % 2:
                    u, v = v, u
                add_pair(u, v, road, oneway=one, name=nm)

    # ---- elevated S-curve highway
    xs = np.arange(-half - 150, half + 151, 100.0)
    ys = -350 + 0.28 * xs + 330 * np.sin(xs / 620)
    hw_nodes = [city._add_node(x, y, "free") for x, y in zip(xs, ys)]
    for a, b, x0, x1 in zip(hw_nodes[:-1], hw_nodes[1:], xs[:-1], xs[1:]):
        xm = (x0 + x1) / 2
        ym = float(np.interp(xm, xs, ys))
        near_river = abs(ym - float(ry(xm))) < 140
        flyover = abs(xm) < 520
        add_pair(a, b, "motorway", bridge=near_river or flyover, layer=2 if flyover else 1 if near_river else 0,
                 name="Autostrada", curve=False)
    hw_pts = np.stack([xs, ys], 1)
    cands = [grid[i, j] for i in range(n) for j in range(n) if (i % 5 == 0 or j % 5 == 0 or i == mid or j == mid)]
    for tx in (-1050.0, 760.0):
        hi = int(np.argmin(np.abs(xs - tx)))
        hx, hy = xs[hi], ys[hi]
        best = min(cands, key=lambda c: math.hypot(city.nodes[c].x - hx, city.nodes[c].y - hy))
        bn = city.nodes[best]
        mx, my = (hx + bn.x) / 2, (hy + bn.y) / 2
        nx, ny = -(bn.y - hy), bn.x - hx
        L = max(math.hypot(nx, ny), 1)
        for sgn, up in ((1, True), (-1, False)):
            m = np.array([mx + sgn * 28 * nx / L, my + sgn * 28 * ny / L])
            a, b = (best, hw_nodes[hi]) if up else (hw_nodes[hi], best)
            ga, gb = city.nodes[a], city.nodes[b]
            g = np.array([[ga.x, ga.y], m, [gb.x, gb.y]])
            seg = city._new("seg")
            city._make_edge(seg, a, b, g, "trunk", 1, 50, link=True, name="Svincolo")
        city.nodes[hw_nodes[hi]].control = "priority"

    # ---- water + parks
    wx = np.arange(-half - 250, half + 251, 60.0)
    top = np.stack([wx, ry(wx) + RW], 1)
    bot = np.stack([wx, ry(wx) - RW], 1)
    city.areas.append(Area("water", np.vstack([top, bot[::-1]])))

    # ---- parks (a few whole blocks), then buildings along the street frontage like a real town
    def lerp2(p00, p10, p11, p01, s, t):
        return (1 - s) * (1 - t) * p00 + s * (1 - t) * p10 + s * t * p11 + (1 - s) * t * p01

    for i in range(n - 1):
        for j in range(n - 1):
            P = [np.array([city.nodes[grid[a, b]].x, city.nodes[grid[a, b]].y])
                 for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
            c = sum(P) / 4
            if len({np.sign(p[1] - ry(p[0])) for p in P}) > 1 or abs(c[1] - ry(c[0])) < 110:
                continue
            central = abs(c[0]) < 160 and abs(c[1] - 150) < 160
            if central or (math.hypot(*c) > 400 and rng.random() < 0.07):
                inner = np.array([lerp2(*P, s_, t_) for s_, t_ in ((.08, .08), (.92, .08), (.92, .92), (.08, .92))])
                city.areas.append(Area("park", inner))

    def zoning(x, y, rng):
        r = math.hypot(x, y)
        if x > 500 and y < -450:
            return "industrial", float(rng.integers(1, 3)), (34, 70), (24, 44)
        if r < 450:
            u = ("office", "commercial", "retail", "mixed")[rng.choice(4, p=[.4, .25, .15, .2])]
            return u, float(rng.integers(8, 24) if u == "office" else rng.integers(4, 11)), (16, 36), (18, 34)
        if r < 1000:
            u = ("mixed", "residential", "commercial", "civic")[rng.choice(4, p=[.4, .47, .09, .04])]
            return u, float(rng.integers(3, 8)), (11, 22), (13, 24)
        u = ("residential", "retail", "civic")[rng.choice(3, p=[.88, .09, .03])]
        return u, float(rng.integers(1, 4)), (8, 14), (9, 15)

    m = half - 30
    city._fill_buildings(bbox=(-m, -m, m, m), density=0.95, zoning=zoning, rows=3, seed=seed, min_rank=1, max_count=40000)
    for b in city.buildings.values():
        b.added = False
    city.meta["source"] = "synthetic"
    return city
