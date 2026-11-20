"""Ready-made layouts for non-urban or experimental setups. Everything is editable afterwards."""
from __future__ import annotations

import math

import numpy as np

from .model import City, UrbanSimError

KINDS = ("grid", "radial", "roundabout", "parking_lot", "interchange", "campus")


def _ring(c: City, r: float, n: int, road: str, oneway=False, roundabout=False, center=(0.0, 0.0)):
    ids = [c._add_node(center[0] + r * math.cos(2 * math.pi * k / n), center[1] + r * math.sin(2 * math.pi * k / n))
           for k in range(n)]
    for k in range(n):
        c._pair(ids[k], ids[(k + 1) % n], road, oneway=oneway, added=False, roundabout=roundabout)
    return ids


def make_template(kind: str, size: float = 1500.0, **kw) -> City:
    if kind not in KINDS:
        raise UrbanSimError(f"template must be one of {KINDS}")
    c = City.blank(size, kind.replace("_", " ").title())
    h = size / 2
    box = (-h * 0.9, -h * 0.9, h * 0.9, h * 0.9)

    if kind == "grid":
        c.generate_grid(box, spacing=kw.get("spacing", 130), road="residential", jitter=8, major_every=4)
        c.fill_buildings(box, density=0.9, use={"residential": 4, "mixed": 2, "retail": 1}, rows=2, seed=1)

    elif kind == "radial":
        centre = c._add_node(0, 0)
        rings = [_ring(c, h * f, 24, "secondary" if f > 0.5 else "tertiary") for f in (0.22, 0.48, 0.78)]
        for k in range(24):
            if k % 3 == 0:
                prev = centre
                for ring in rings:
                    c._pair(prev, ring[k], "primary" if k % 6 == 0 else "tertiary", added=False)
                    prev = ring[k]
        c._auto_controls()
        c.fill_buildings((-h * 0.95, -h * 0.95, h * 0.95, h * 0.95), density=0.9, use={"residential": 4, "mixed": 2, "office": 1}, rows=2, seed=2)

    elif kind == "roundabout":
        ring = _ring(c, 28, 12, "secondary", oneway=True, roundabout=True)
        arms = []
        for k, ang in enumerate((0, 90, 180, 270)):
            end = c._add_node(h * 0.85 * math.cos(math.radians(ang)), h * 0.85 * math.sin(math.radians(ang)))
            c._pair(ring[k * 3], end, "secondary", added=False)
            arms.append(end)
        c._auto_controls()
        c.set_sim(demand_mode="custom")
        for a in arms:
            n = c.nodes[a]
            c.add_zone(n.x, n.y, 230, 230, name="Arm")

    elif kind == "parking_lot":
        w, d, aisle = size * 0.6, size * 0.45, 24.0
        c.add_area("paved", [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)])
        xs, ys = np.arange(-w / 2, w / 2 + 1, w / 6), np.arange(-d / 2, d / 2 + 1, aisle * 2)
        ids = {(i, j): c._add_node(x, y) for i, x in enumerate(xs) for j, y in enumerate(ys)}
        for (i, j), n in ids.items():
            if i + 1 < len(xs):
                c._pair(n, ids[i + 1, j], "service", lanes=1, speed=15, added=False)
            if j + 1 < len(ys) and i in (0, len(xs) - 1):
                c._pair(n, ids[i, j + 1], "service", lanes=1, speed=15, added=False)
        gate = c._add_node(-w / 2 - 160, ys[0])
        c._pair(gate, ids[0, 0], "tertiary", added=False)
        c._auto_controls()
        c.set_sim(demand_mode="custom")
        c.add_zone(c.nodes[gate].x, c.nodes[gate].y, 220, 220, name="Entrance")
        for j, y in enumerate(ys):
            c.add_zone(xs[-2], y, 0, 14, name=f"Bay {j + 1}")

    elif kind == "interchange":
        L = h * 0.9
        w_, e_ = c._add_node(-L, 0), c._add_node(L, 0)
        n_, s_ = c._add_node(0, L), c._add_node(0, -L)
        a, b = c._add_node(-70, 0), c._add_node(70, 0)
        c._pair(w_, a, "motorway", added=False); c._pair(a, b, "motorway", added=False); c._pair(b, e_, "motorway", added=False)
        ra, rb = c._add_node(-70, 90), c._add_node(70, 90)
        rc, rd = c._add_node(-70, -90), c._add_node(70, -90)
        mid_n, mid_s = c._add_node(0, 90), c._add_node(0, -90)
        c._pair(n_, mid_n, "primary", added=False); c._pair(mid_n, mid_s, "primary", added=False)
        c._pair(mid_s, s_, "primary", added=False)
        for (hw, rn, mid) in ((a, ra, mid_n), (b, rb, mid_n), (a, rc, mid_s), (b, rd, mid_s)):
            c._pair(hw, rn, "trunk", lanes=1, speed=50, added=False, link=True)
            c._pair(rn, mid, "secondary", added=False)
        c._auto_controls()
        c.set_signal(mid_n); c.set_signal(mid_s)
        c.set_sim(demand_mode="custom")
        c.add_flow(c.nodes[w_].id, c.nodes[e_].id, 2600, "Through east")
        c.add_flow(c.nodes[e_].id, c.nodes[w_].id, 2400, "Through west")
        c.add_flow(c.nodes[n_].id, c.nodes[e_].id, 300, "Exit north-east")
        c.add_flow(c.nodes[w_].id, c.nodes[s_].id, 350, "Exit south")

    elif kind == "campus":
        r = h * 0.7
        ring = _ring(c, r, 20, "tertiary")
        centre = c._add_node(0, 0)
        for k in (0, 5, 10, 15):
            c._pair(centre, ring[k], "service", added=False)
        gates = []
        for k, ang in enumerate((200, 340)):
            g = c._add_node(h * 0.95 * math.cos(math.radians(ang)), h * 0.95 * math.sin(math.radians(ang)))
            c._pair(g, ring[int(ang / 18) % 20], "secondary", added=False)
            gates.append(g)
        c._auto_controls()
        c.add_area("park", [(-r * 0.25, -r * 0.25), (r * 0.25, -r * 0.25), (r * 0.25, r * 0.25), (-r * 0.25, r * 0.25)])
        c.fill_buildings(polygon=[(-r * .95, -r * .95), (r * .95, -r * .95), (r * .95, r * .95), (-r * .95, r * .95)],
                         density=0.85, use={"civic": 3, "office": 1, "residential": 1}, floors=(2, 5),
                         size=(22, 48), rows=2, min_rank=0, seed=3)
        c.set_sim(demand_mode="custom")
        for g in gates:
            c.add_zone(c.nodes[g].x, c.nodes[g].y, 350, 350, name="Gate")
        for k in (2, 7, 12, 17):
            c.add_zone(c.nodes[ring[k]].x, c.nodes[ring[k]].y, 100, 250, name="Building group")
    c._auto_controls(only_nodes=set(c.nodes))
    return c
