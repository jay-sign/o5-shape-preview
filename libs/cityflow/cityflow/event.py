"""A stadium emptying into a city: the site, the dispersal plans, and the microsimulation that compares them.

``Stadium`` describes the venue (outline, gates, car parks, transit stops, who comes by what). ``make_stadium_district`` builds an
offline demo district around one; ``detect_stadium`` finds the real one in a loaded OpenStreetMap place. ``run_event`` simulates
the minutes after the final whistle under several plans and returns an ``EventStudy`` that the report and the interactive page
are built from.

Nothing here is measured: the road network, buildings and venue outline are real when the place is real, but who leaves when,
and by what, is modelled from the assumptions in ``Stadium.modes`` and the plan. The study says so and tests how much the
answer moves when those assumptions are wrong (``stress``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Callable

import numpy as np

from . import geo
from .model import City

# --------------------------------------------------------------------------------------------------------- the site


@dataclass
class Stadium:
    name: str
    x: float
    y: float
    outline: list                      # [[x, y], ...] closed ring in metres
    capacity: int = 30000
    attendance: int = 25000
    gates: list = field(default_factory=list)      # [{name, x, y, share}]
    lots: list = field(default_factory=list)       # [{name, x, y, poly, capacity, share}]  share = of the people who drive
    transit: list = field(default_factory=list)    # [{name, x, y, kind}]  kind: bus | metro | rail
    modes: dict = field(default_factory=lambda: dict(car=0.46, shuttle=0.06, transit=0.20, walk=0.28))
    occupancy: float = 2.4             # people per car
    bus_seats: int = 50
    source: str = "demo"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Stadium":
        return cls(**d)

    @property
    def radius(self) -> float:
        o = np.asarray(self.outline, float)
        return float(np.max(np.hypot(o[:, 0] - self.x, o[:, 1] - self.y)))


def stadium_of(city: City) -> Stadium | None:
    d = city.custom.get("stadium")
    return Stadium.from_dict(d) if d else None


def set_stadium(city: City, st: Stadium) -> None:
    city.custom["stadium"] = st.to_dict()
    city._dirty()


def _oval(cx, cy, a, b, n=48, rot=0.0):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    x, y = a * np.cos(t), b * np.sin(t)
    c, s = math.cos(rot), math.sin(rot)
    return [[round(cx + c * xi - s * yi, 1), round(cy + s * xi + c * yi, 1)] for xi, yi in zip(x, y)]


def _nearest_node_xy(city: City, x: float, y: float):
    n = city.nearest_node(x, y)
    n = n[0] if isinstance(n, tuple) else n
    return city.nodes[n] if not isinstance(n, int) else city.nodes[n]


def make_stadium_district(seed: int = 7, attendance: int = 25000, name: str = "Riverside Arena") -> City:
    """The offline demo district: the Harbor Demo city with an arena on its south bank, a ring road, four car parks, a transit
    stop and the roads that tie them into the grid. Deterministic for a seed."""
    c = City.synthetic(seed=seed)
    rng = np.random.default_rng(seed)
    sx, sy = 560.0, -430.0
    R = 230.0
    c.clear_area(circle=(sx, sy, R + 25.0), roads=True, buildings=True, areas=True)
    a, b, rot = 118.0, 92.0, math.radians(18)
    outline = _oval(sx, sy, a, b, 56, rot)

    # ring road around the arena, tied into the surrounding grid by eight approach roads
    ring_r = 168.0
    ring_pt = lambda ang, k=1.0: (sx + ring_r * k * 1.12 * math.cos(ang), sy + ring_r * k * 0.92 * math.sin(ang))
    n_ring = 48
    ring = [ring_pt(2 * math.pi * i / n_ring) for i in range(n_ring)]
    for i in range(n_ring):
        c.add_road([ring[i], ring[(i + 1) % n_ring]], road="tertiary", lanes=2, speed=30.0, name="Arena Ring", snap=3.0)
    used = set()
    for k in range(8):
        ang = math.radians(22.5 + 45 * k)
        tx, ty = sx + (R + 70) * math.cos(ang), sy + (R + 70) * math.sin(ang)
        nid, _ = c.nearest_node(tx, ty)
        if nid is None or nid in used or math.hypot(c.nodes[nid].x - sx, c.nodes[nid].y - sy) < R + 20:
            continue
        used.add(nid)
        try:
            c.add_road([ring_pt(ang), nid], road="primary", lanes=3, speed=50.0, name="Arena Approach", snap=10.0)
        except Exception:
            pass

    # car parks: paved areas outside the ring between the approaches, each with its own exit road onto the ring
    lots = []
    lot_specs = [("North Park", 90, 58, 40), ("East Park", 0, 62, 44), ("South Park", -90, 62, 40), ("West Park", 180, 56, 44)]
    for lname, deg_, w, h in lot_specs:
        ang = math.radians(deg_)
        cx, cy = ring_pt(ang, 1.0)
        cx, cy = cx + 62 * math.cos(ang), cy + 62 * math.sin(ang)
        poly = _oval(cx, cy, w, h, 14, ang + math.pi / 2)
        c.add_area("paved", poly)
        try:
            c.add_road([(cx, cy), ring_pt(ang + math.radians(6))], road="tertiary", lanes=3, speed=25.0, name=f"{lname} exit", snap=10.0)
        except Exception:
            pass
        lots.append(dict(name=lname, x=round(cx, 1), y=round(cy, 1), poly=poly, capacity=int(attendance * 0.46 / 2.4 * rng.uniform(0.20, 0.30)), share=0.25))
    tot = sum(l["share"] for l in lots)
    for l in lots:
        l["share"] = l["share"] / tot

    # gates on the outline
    gates = []
    for gname, ang, share in (("Gate A", 90, 0.27), ("Gate B", 10, 0.23), ("Gate C", 270, 0.25), ("Gate D", 190, 0.25)):
        t = math.radians(ang)
        gates.append(dict(name=gname, x=round(sx + (a + 14) * math.cos(t), 1), y=round(sy + (b + 14) * math.sin(t), 1), share=share))
    transit = [dict(name="Arena Metro", x=round(sx - 330.0, 1), y=round(sy + 60.0, 1), kind="metro"),
               dict(name="Shuttle Bay", x=round(sx + 40.0, 1), y=round(sy - 255.0, 1), kind="bus")]
    st = Stadium(name=name, x=sx, y=sy, outline=outline, capacity=attendance + 3000, attendance=attendance, gates=gates, lots=lots, transit=transit, source="demo")
    set_stadium(c, st)
    c.name = f"{name} district"
    c.scenario = c.name
    c.finalize(calibrate=True) if hasattr(c, "finalize") and False else None
    return c


# ------------------------------------------------------------------------------------------------------------ plans

PLANS: dict[str, dict] = {
    "baseline": dict(title="Everyone out at once", short="Baseline",
                     blurb="Gates open at the final whistle and everyone heads for their car at the same time. This is what happens if nobody manages the exit.",
                     waves=1, oneway=False, relief=False, shuttle=False),
    "staged": dict(title="Staged release by gate", short="Staged",
                   blurb="Stewards release the stands one gate at a time, eight minutes apart, with music and a screen show to keep the others seated.",
                   waves=4, oneway=False, relief=False, shuttle=False),
    "oneway": dict(title="Contraflow: every lane leads out", short="Contraflow",
                   blurb="For the exit window the ring road and all eight approach roads run one way, away from the arena, using the lanes that normally carry traffic in.",
                   waves=1, oneway=True, relief=False, shuttle=False),
    "relief": dict(title="New relief road to the motorway", short="Relief road",
                   blurb="A new three-lane road leaves the ring on the motorway side and joins the motorway directly, a permanent second way out.",
                   waves=1, oneway=False, relief=True, shuttle=False),
    "shuttle": dict(title="Shuttle and transit push", short="Shuttle push",
                    blurb="Free shuttle buses and extra metro trains take 16 more points of fans off the road, and fewer cars leave the car parks.",
                    waves=1, oneway=False, relief=False, shuttle=True),
    "playbook": dict(title="Operational playbook", short="Playbook",
                     blurb="Staged release, contraflow and the shuttle push together: everything that can be switched on for a match night, with no construction.",
                     waves=4, oneway=True, relief=False, shuttle=True),
}
SHUTTLE_MODES = dict(car=0.30, shuttle=0.19, transit=0.25, walk=0.26)
WAVE_GAP_S = 480.0
WALK_MS = 1.15


def _ring_edges(city: City) -> list:
    return [e for e in city.edges.values() if e.name == "Arena Ring"]


def _site_roads(c: City, st: Stadium) -> tuple[list, list]:
    """The roads around the arena a plan can change: (ring, approaches). The demo district names them; for a real city they are found
    by shape: short streets that run around the arena close to it, and streets that run radially away from it a bit further out."""
    ring = _ring_edges(c)
    appr = [e for e in c.edges.values() if e.name == "Arena Approach"]
    if ring or appr:
        return ring, appr
    for e in c.edges.values():
        if e.road in ("motorway", "trunk", "motorway_link", "trunk_link") or e.bridge or e.tunnel:
            continue
        g = np.asarray(e.geom, float)
        v = g[-1] - g[0]
        L = float(np.hypot(*v))
        if L < 15.0:
            continue
        m = g[len(g) // 2]
        d = float(np.hypot(m[0] - st.x, m[1] - st.y))
        radial = np.array([m[0] - st.x, m[1] - st.y]) / max(d, 1.0)
        cosang = abs(float(np.dot(v / L, radial)))
        if d <= st.radius + 230.0 and cosang < 0.55:
            ring.append(e)
        elif st.radius + 230.0 < d < st.radius + 700.0 and cosang > 0.6:
            appr.append(e)
    return ring, appr


def apply_plan(base: City, st: Stadium, plan: str) -> City:
    """A fork of ``base`` with the plan's road and signal changes applied (demand changes are applied in ``event_trips``)."""
    spec = PLANS[plan]
    c = base.fork(plan)
    if spec["oneway"]:
        cx, cy = st.x, st.y
        ring, appr = _site_roads(c, st)
        for e in list(ring):
            if e.id not in c.edges:
                continue
            g = e.geom
            cross = (g[0, 0] - cx) * (g[-1, 1] - cy) - (g[0, 1] - cy) * (g[-1, 0] - cx)
            if cross > 0:
                try:
                    c.set_direction(e.id, "forward")                                # keep counter-clockwise, drop the twin
                    c.set_road(e.id, lanes=min(e.lanes + 1, 3) if e.name != "Arena Ring" else 3)   # the opposite lanes now lead out as well
                except Exception:
                    pass
        for e in list(appr):
            if e.id not in c.edges:
                continue
            d0 = math.hypot(e.geom[0, 0] - cx, e.geom[0, 1] - cy)
            d1 = math.hypot(e.geom[-1, 0] - cx, e.geom[-1, 1] - cy)
            keep = e if d0 < d1 else c.twin(e.id)
            if keep is not None and keep.id in c.edges:
                try:
                    c.set_direction(keep.id, "forward")                             # leaves the arena
                    c.set_road(keep.id, lanes=keep.lanes + 1)
                except Exception:
                    pass
    if spec["relief"]:
        _add_relief_road(c, st)
    return c


def _add_relief_road(c: City, st: Stadium) -> None:
    """A new three-lane road from the ring to the nearest motorway/trunk, joining it with a junction."""
    best, bd = None, 1e18
    for e in c.edges.values():
        if e.road not in ("motorway", "trunk") or e.bridge or e.tunnel:
            continue
        for p in e.geom[::2]:
            d = math.hypot(p[0] - st.x, p[1] - st.y)
            if 330 < d < bd:
                best, bd = (float(p[0]), float(p[1])), d
    if best is None:
        return
    ang = math.atan2(best[1] - st.y, best[0] - st.x)
    ring = _site_roads(c, st)[0]
    pts = [p for e in ring for p in np.asarray(e.geom, float)]
    if pts and not _ring_edges(c):                                                  # real city: leave from the ring street nearest to the motorway
        q = min(pts, key=lambda p: math.hypot(p[0] - best[0], p[1] - best[1]))
        start = (float(q[0]), float(q[1]))
    else:
        start = (st.x + 168 * 1.12 * math.cos(ang), st.y + 168 * 0.92 * math.sin(ang))
    mid = ((start[0] + best[0]) / 2 + 20 * math.sin(ang), (start[1] + best[1]) / 2 - 20 * math.cos(ang))
    c.add_road([start, mid, best], road="primary", lanes=3, speed=60.0, name="Arena Relief Road", snap=30.0)


def ring_margin(st: Stadium) -> float:
    return st.radius + 35.0


# ------------------------------------------------------------------------------------------------------------ trips


@dataclass
class EventSetup:
    """How the crowd leaves under one plan (all in seconds after the final whistle)."""
    plan: str
    cars: int
    buses: int
    walkers: int
    transit_riders: int
    depart: np.ndarray              # car departure times (s after whistle)
    lot: np.ndarray                 # lot index per car
    gate: np.ndarray                # gate index per car
    bus_depart: np.ndarray
    walk_out: np.ndarray            # time walkers/transit riders have left (s)
    walk_gate: np.ndarray           # gate index per walker/transit rider
    walk_kind: np.ndarray           # 0 walk, 1 transit (to a stop)
    modes: dict


def _path(res, oi: int, di: int, k: int, net) -> list:
    pe = res.trees[k][1][oi]
    o_node, v, path = res.demand.nodes[oi], res.demand.nodes[di], []
    while v != o_node:
        e = int(pe[v])
        if e < 0:
            return []
        path.append(e)
        v = net.eu[e]
    return path[::-1]


def crowd_setup(st: Stadium, plan: str, rng, attendance: int | None = None, car_shift: float = 0.0) -> EventSetup:
    spec = PLANS[plan]
    modes = dict(SHUTTLE_MODES if spec["shuttle"] else st.modes)
    if car_shift:
        modes["car"] = float(np.clip(modes["car"] + car_shift, 0.05, 0.9))
        modes["walk"] = float(max(0.02, modes["walk"] - car_shift))
    tot = sum(modes.values())
    modes = {k: v / tot for k, v in modes.items()}
    A = int(attendance or st.attendance)
    n_car = int(round(A * modes["car"] / st.occupancy))
    n_bus_riders = int(round(A * modes["shuttle"]))
    n_walk = int(round(A * modes["walk"]))
    n_tr = A - int(round(A * modes["car"])) - n_bus_riders - n_walk

    gshare = np.array([g["share"] for g in st.gates], float)
    gshare /= gshare.sum()

    def ready(n, gates):
        """Seconds after the whistle until a person is ready to leave the arena: a few minutes in the stands and concourse,
        spread out (lognormal), plus the wave offset when the stands are released one gate at a time."""
        delay = np.minimum(60.0 + rng.lognormal(math.log(470.0) - 0.18, 0.6, n), 2400.0)
        if spec["waves"] > 1:
            delay = delay * 0.55 + (np.asarray(gates) % spec["waves"]) * WAVE_GAP_S
        return delay

    gate = rng.choice(len(st.gates), size=n_car, p=gshare)
    lot_p = np.array([l["share"] for l in st.lots], float)
    lot_p /= lot_p.sum()
    gx = np.array([[g["x"], g["y"]] for g in st.gates])
    lx = np.array([[l["x"], l["y"]] for l in st.lots])
    # people prefer the nearest car park to their gate
    d = np.hypot(gx[:, None, 0] - lx[None, :, 0], gx[:, None, 1] - lx[None, :, 1])
    pref = np.exp(-d / 140.0) * lot_p[None, :]
    pref /= pref.sum(1, keepdims=True)
    lot = np.array([rng.choice(len(st.lots), p=pref[g]) for g in gate]) if n_car else np.zeros(0, int)
    walk_time = d[gate, lot] / WALK_MS if n_car else np.zeros(0)
    depart = ready(n_car, gate) + walk_time + 60.0

    n_b = int(math.ceil(n_bus_riders / st.bus_seats)) if n_bus_riders else 0
    b_gate = rng.choice(len(st.gates), size=n_bus_riders, p=gshare)
    b_ready = np.sort(ready(n_bus_riders, b_gate) + 90.0)
    bus_depart = np.array([b_ready[min((i + 1) * st.bus_seats, n_bus_riders) - 1] + 150.0 for i in range(n_b)]) if n_b else np.zeros(0)

    w_n = n_walk + max(n_tr, 0)
    w_gate = rng.choice(len(st.gates), size=w_n, p=gshare)
    walk_out = ready(w_n, w_gate) + 300.0
    walk_kind = np.concatenate([np.zeros(n_walk, int), np.ones(max(n_tr, 0), int)])
    return EventSetup(plan, n_car, n_b, n_walk, max(n_tr, 0), depart, lot, gate, bus_depart, walk_out, w_gate, walk_kind, modes)


def event_trips(res, st: Stadium, setup: EventSetup, rng, bg_nodes_w: np.ndarray):
    """Build the individually timed trips for the microsimulation: cars from their car park, buses from the shuttle bay."""
    net, dem = res.net, res.demand
    nodes = dem.nodes
    node_pos = {int(n): i for i, n in enumerate(nodes)}
    lot_nodes = []
    for l in st.lots:
        nid, _ = res_city_nearest(res, l["x"], l["y"])
        lot_nodes.append(node_pos.get(nid, -1))
    w = bg_nodes_w
    kk = rng.choice(len(res.trees), size=setup.cars + setup.buses + 8, p=np.array([w_ for w_, _ in res.trees]) / sum(w_ for w_, _ in res.trees)) if res.trees else np.zeros(setup.cars + setup.buses + 8, int)
    cache: dict = {}
    out, meta = [], []
    for j in range(setup.cars):
        oi = lot_nodes[int(setup.lot[j])]
        if oi < 0:
            continue
        di = int(rng.choice(len(nodes), p=w))
        if di == oi:
            continue
        key = (oi, di, int(kk[j]))
        if key not in cache:
            cache[key] = _path(res, oi, di, int(kk[j]), net)
        r = cache[key]
        if r:
            out.append((float(setup.depart[j]), r, 0, 1 + int(setup.lot[j])))
            meta.append(("car", int(setup.lot[j]), int(setup.gate[j])))
    bay = next((t for t in st.transit if t["kind"] == "bus"), None)
    if bay and setup.buses:
        nid, _ = res_city_nearest(res, bay["x"], bay["y"])
        oi = node_pos.get(nid, -1)
        if oi >= 0:
            for j in range(setup.buses):
                di = int(rng.choice(len(nodes), p=w))
                if di == oi:
                    continue
                key = (oi, di, int(kk[setup.cars + j]))
                if key not in cache:
                    cache[key] = _path(res, oi, di, int(kk[setup.cars + j]), net)
                if cache[key]:
                    out.append((float(setup.bus_depart[j]), cache[key], 2, 10))
                    meta.append(("bus", -1, -1))
    return out, meta


def res_city_nearest(res, x, y):
    net = res.net
    d = np.hypot(net.xy[:, 0] - x, net.xy[:, 1] - y)
    # only junctions that are zone nodes can be origins; fall back to the nearest of those
    zn = np.asarray(res.demand.nodes, int)
    j = int(np.argmin(d[zn]))
    return int(zn[j]), float(d[zn][j])


# ------------------------------------------------------------------------------------------------------------ the study


@dataclass
class PlanRun:
    plan: str
    city: City
    setup: EventSetup
    micro: object
    metrics: dict
    series: dict
    warmup: float


@dataclass
class EventStudy:
    base: City
    stadium: Stadium
    runs: dict                        # plan -> PlanRun
    params: dict
    stress: dict = field(default_factory=dict)

    @property
    def best(self) -> str:
        return min(self.runs, key=lambda k: self.runs[k].metrics["clear90_min"])

    def table(self) -> list[dict]:
        base = self.runs["baseline"].metrics if "baseline" in self.runs else None
        rows = []
        for k, r in self.runs.items():
            m = r.metrics
            rows.append(dict(plan=k, title=PLANS[k]["title"], **{a: m[a] for a in ("clear90_min", "clear98_min", "mean_extra_min", "p90_wait_min", "peak_queue", "peak_on_road", "near_speed_kmh", "cars", "buses")},
                             saved_min=(base["clear90_min"] - m["clear90_min"]) if base else 0.0))
        return rows


def _zones_for_site(city: City, st: Stadium) -> None:
    have = {z["name"] for z in city.custom["zones"]}
    for l in st.lots:
        if f"lot:{l['name']}" not in have:
            city.add_zone(l["x"], l["y"], produces=0.5, attracts=0.5, name=f"lot:{l['name']}")
    for tstop in st.transit:
        if tstop["kind"] == "bus" and f"bay:{tstop['name']}" not in have:
            city.add_zone(tstop["x"], tstop["y"], produces=0.5, attracts=0.5, name=f"bay:{tstop['name']}")


def _free_times(net, routes) -> np.ndarray:
    return np.array([float(net.tfree[r].sum()) if len(r) else 0.0 for r in routes])


def _metrics(run_micro, net, setup: EventSetup, st: Stadium, warmup: float, duration: float, step: float = 30.0) -> tuple[dict, dict]:
    v = run_micro.vehicles
    tag = v["tag"]
    ev = np.flatnonzero(tag > 0)
    t_dep = v["t_dep"][ev] - warmup
    t_in = np.where(v["t_in"][ev] >= 0, v["t_in"][ev] - warmup, np.inf)
    t_out = np.where(v["t_out"][ev] >= 0, v["t_out"][ev] - warmup, np.inf)
    kind = v["kind"][ev]
    free = _free_times(net, [v["routes"][i] for i in ev])
    horizon = duration
    people = np.where(kind == 2, float(st.bus_seats), st.occupancy)
    out_t = np.where(np.isfinite(t_out), t_out, horizon + 1.0)
    total_people = float(setup.walkers + setup.transit_riders) + float(people.sum())
    # everybody counts once: walkers and transit riders have left when they reach the edge of the site, vehicles when they leave the network
    t_all = np.concatenate([out_t, setup.walk_out])
    w_all = np.concatenate([people, np.ones(len(setup.walk_out))])
    order = np.argsort(t_all)
    cum = np.cumsum(w_all[order]) / max(w_all.sum(), 1e-9)

    def when(q):
        i = int(np.searchsorted(cum, q))
        return float(t_all[order][min(i, len(order) - 1)]) / 60.0
    cars = kind == 0
    extra = np.where(np.isfinite(t_out), t_out - t_dep - free, horizon - t_dep - free)[cars]
    wait = np.where(np.isfinite(t_in), t_in - t_dep, horizon - t_dep)[cars]
    grid = np.arange(0.0, horizon + step, step)
    on = lambda a, b: ((a[:, None] <= grid[None, :]) & (b[:, None] > grid[None, :])).sum(0)
    queue = on(t_dep, t_in)
    road = on(t_in, t_out)
    cleared_cars = (t_out[:, None] <= grid[None, :]).sum(0)
    # people-weighted cleared curve
    cleared = np.array([(w_all[t_all <= g].sum()) / max(w_all.sum(), 1e-9) for g in grid])
    # speed near the arena
    f = run_micro.frames
    near = np.zeros(len(grid))
    if f:
        near_v = []
        tt = f["t"]
        for k in range(len(tt)):
            a, b = f["offsets"][k], f["offsets"][k + 1]
            if b > a:
                lane = f["lane"][a:b]
                xy = f["xy"][a:b]
                m = (lane >= 0) & (np.hypot(xy[:, 0] - st.x, xy[:, 1] - st.y) < 600)
                near_v.append(float(f["speed"][a:b][m].mean()) if m.any() else np.nan)
            else:
                near_v.append(np.nan)
        near_v = np.array(near_v)
        near = np.array([np.nanmean(near_v[(tt >= g) & (tt < g + step)]) if ((tt >= g) & (tt < g + step)).any() else np.nan for g in grid])
    metrics = dict(
        clear50_min=when(0.5), clear90_min=when(0.9), clear98_min=when(0.98),
        mean_extra_min=float(np.mean(extra) / 60.0) if len(extra) else 0.0, p90_wait_min=float(np.percentile(wait, 90) / 60.0) if len(wait) else 0.0,
        peak_queue=int(queue.max()) if len(queue) else 0, peak_on_road=int(road.max()) if len(road) else 0,
        near_speed_kmh=float(np.nanmean(near[(grid >= 300) & (grid <= 1800)])) if np.isfinite(near).any() else 0.0,
        cars=int(cars.sum()), buses=int((kind == 2).sum()), unfinished=int((~np.isfinite(t_out)).sum()),
        last_out_min=float(np.max(np.where(np.isfinite(t_out), t_out, 0)) / 60.0) if len(t_out) else 0.0,
        people=int(round(total_people)),
        mean_trip_min=float(np.mean(t_out[np.isfinite(t_out) & np.isfinite(t_in)] - t_in[np.isfinite(t_out) & np.isfinite(t_in)]) / 60.0) if (np.isfinite(t_out) & np.isfinite(t_in)).any() else 0.0)
    series = dict(t=grid.tolist(), queue=queue.tolist(), road=road.tolist(), cleared=cleared.tolist(), cleared_cars=cleared_cars.tolist(),
                  near_speed=[None if not np.isfinite(x) else round(float(x), 1) for x in near])
    return metrics, series


def run_event(base: City | None = None, plans=None, attendance: int | None = None, duration: float = 3000.0, warmup: float = 240.0, seed: int = 1,
              bg_fraction: float = 0.3, record_dt: float = 3.0, progress: Callable | None = None, car_shift: float = 0.0,
              incident_edge: bool = False, check: Callable | None = None) -> EventStudy:
    """Simulate the minutes after the final whistle under each plan and measure how fast the district clears."""
    import dataclasses
    from .assignment import assign
    base = base or make_stadium_district()
    st = stadium_of(base)
    if st is None:
        raise ValueError("This city has no stadium. Use make_stadium_district() or detect_stadium(city).")
    plans = list(plans or PLANS)
    if "baseline" not in plans:
        plans.insert(0, "baseline")
    base = base.fork(base.name)
    _zones_for_site(base, st)
    base.set_sim(demand_mode="auto")
    base.demand_scale = None if base.demand_scale is None else base.demand_scale
    ass0 = base.assign()
    # destinations: the attraction zones of the district outside the arena's own surroundings
    d0 = ass0.demand
    nodes0 = np.asarray(d0.nodes, int)
    runs: dict[str, PlanRun] = {}
    A = int(attendance or st.attendance)
    for plan in plans:
        if check:
            check()
        if progress:
            progress(f"{PLANS[plan]['title']}")
        rng = np.random.default_rng(seed * 1009 + sum(map(ord, plan)))
        c = apply_plan(base, st, plan)
        setup = crowd_setup(st, plan, np.random.default_rng(seed * 7919 + 17), attendance=A, car_shift=car_shift)
        # event demand enters the assignment as flows so route choice sees it; it is kept out of the sampled background
        dest_nodes = _destination_nodes(base, ass0, st, 14)
        for li, l in enumerate(st.lots):
            n_l = int(np.sum(setup.lot == li))
            for dn in dest_nodes:
                c.add_flow((l["x"], l["y"]), int(dn), vph=max(n_l / 0.45 / len(dest_nodes), 1.0), name=f"egress {l['name']}")
        if incident_edge:
            _close_busiest_approach(c, st)
        res = assign(c)
        res_bg = dataclasses.replace(res, demand=dataclasses.replace(res.demand, F=np.zeros_like(res.demand.F) if res.demand.F is not None else None))
        c.results["assignment"] = res
        dem = res.demand
        w = _destination_weights(dem, st, c.bounds)
        trips, meta = event_trips(res_bg, st, setup, rng, w)
        trips = [(td + warmup, r, k, tg) for td, r, k, tg in trips]
        mic = c.simulate(duration=duration, warmup=warmup, dt=0.5, seed=seed, record=True, record_dt=record_dt, demand_fraction=bg_fraction,
                         assignment=res_bg, extra_trips=trips, max_vehicles=60000)
        metrics, series = _metrics(mic, res.net, setup, st, warmup, duration)
        runs[plan] = PlanRun(plan, c, setup, mic, metrics, series, warmup)
    return EventStudy(base, st, runs, dict(attendance=A, duration=duration, warmup=warmup, seed=seed, bg_fraction=bg_fraction, car_shift=car_shift))


def _destination_nodes(city: City, ass, st: Stadium, k: int) -> list:
    """City node ids of the k busiest attraction zones that are not next to the arena: where the crowd goes home to."""
    d = ass.demand
    net = ass.net
    far = np.hypot(d.zone_xy[:, 0] - st.x, d.zone_xy[:, 1] - st.y) > 450.0
    score = np.where(far, d.A, 0.0)
    pick = np.argsort(-score)[:k * 3]
    rng = np.random.default_rng(3)
    pick = rng.permutation(pick)[:k]
    return [int(net.city_nodes[int(d.nodes[i])]) for i in pick]


def _close_busiest_approach(c: City, st: Stadium) -> None:
    appr = _site_roads(c, st)[1]
    if appr:
        e = max(appr, key=lambda e: e.length)
        c.add_incident(e.id, start=240.0, end=240.0 + 1500.0, speed_factor=0.1, both_directions=True)


def _destination_weights(dem, st: Stadium, bounds, outbound_share: float = 0.45) -> np.ndarray:
    """Where the cars go: some leave the district by the main roads at its edge, the rest go home to the zones of the district itself
    (weighted by how many trips each zone attracts), never to somewhere next to the arena."""
    xy = dem.zone_xy
    x0, y0, x1, y1 = bounds
    near_edge = (xy[:, 0] < x0 + 260) | (xy[:, 0] > x1 - 260) | (xy[:, 1] < y0 + 260) | (xy[:, 1] > y1 - 260)
    far = np.hypot(xy[:, 0] - st.x, xy[:, 1] - st.y) > 450.0
    home = np.where(far & ~near_edge, np.maximum(dem.A, 1e-6), 0.0)
    out = np.where(far & near_edge, np.maximum(dem.A, 1e-6) + dem.P * 0.0, 0.0)
    if out.sum() <= 0:
        out = np.where(far, np.maximum(dem.A, 1e-6), 0.0)
    if home.sum() <= 0:
        home = out.copy()
    return outbound_share * out / out.sum() + (1 - outbound_share) * home / home.sum()


STRESS_SCENARIOS = [
    dict(name="Sell-out crowd", desc="The stadium is full: attendance rises to its seated capacity.", kw=lambda st, A: dict(attendance=st.capacity)),
    dict(name="Small crowd (−25%)", desc="A quieter night: a quarter fewer people.", kw=lambda st, A: dict(attendance=int(A * 0.75))),
    dict(name="More people drive (+10 pts)", desc="A transit strike or bad weather pushes ten points of the crowd from walking and the metro into cars.", kw=lambda st, A: dict(car_shift=0.10)),
    dict(name="Busiest approach blocked", desc="An incident closes the busiest road leading away from the arena.", kw=lambda st, A: dict(incident_edge=True)),
    dict(name="Heavy evening traffic", desc="Ordinary traffic is twice as dense as in the main study.", kw=lambda st, A: dict(bg_fraction=0.6)),
]


def run_stress(study: EventStudy, scenarios=None, plans=None, progress: Callable | None = None, check: Callable | None = None) -> dict:
    """Re-run every plan under bad-night variants. Stores and returns {"scenarios": [{name, desc, results: {plan: minutes to 90% home}}]}."""
    plans = list(plans or study.runs)
    out = []
    p = study.params
    for sc in (scenarios or STRESS_SCENARIOS):
        if progress:
            progress(sc["name"])
        kw = dict(attendance=p["attendance"], duration=p["duration"] * 1.3, warmup=p["warmup"], seed=p["seed"] + 1, bg_fraction=p["bg_fraction"], car_shift=p.get("car_shift", 0.0))
        kw.update(sc["kw"](study.stadium, p["attendance"]))
        s2 = run_event(study.base, plans=plans, record_dt=6.0, check=check, **kw)
        out.append(dict(name=sc["name"], desc=sc["desc"], results={k: round(r.metrics["clear90_min"], 1) for k, r in s2.runs.items()}))
    study.stress = dict(scenarios=out)
    return study.stress
