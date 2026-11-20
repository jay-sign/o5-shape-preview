"""Static traffic assignment to user equilibrium (Wardrop) with BPR link performance functions.

Solved with the Frank-Wolfe algorithm and exact line search on the Beckmann objective. Junction control
(signals, stop signs, roundabouts, minor priority approaches) lowers approach capacity and adds delay.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from .demand import Demand, build_demand
from .model import City
from .network import Network


@dataclass
class AssignmentResult:
    kind = "assignment"
    scenario: str
    net: Network
    demand: Demand
    flow: np.ndarray
    time: np.ndarray
    metrics: dict
    trees: list = field(default_factory=list)   # [(weight, pred_edge[n_origins, N])]
    params: dict = field(default_factory=dict)

    # per-edge fields (keyed by edge id) used by renderers and reports
    def edge_values(self, name: str) -> dict[int, float]:
        n = self.net
        vals = {
            "flow": self.flow,
            "vc": self.flow / n.cap,
            "time": self.time,
            "speed": n.length / self.time * 3.6,
            "speed_ratio": np.clip(n.tfree / self.time, 0, 1),
            "delay": np.maximum(self.time - n.tfree, 0),
            "delay_vh": self.flow * np.maximum(self.time - n.tfree, 0) / 3600,
        }[name]
        return dict(zip(n.eid.tolist(), vals.tolist()))

    def edge_table(self) -> list[dict]:
        n = self.net
        vc = self.flow / n.cap
        sp = n.length / self.time * 3.6
        return [dict(edge=int(n.eid[i]), name=n.edges[i].label, road=n.edges[i].road, lanes=int(n.lanes[i]),
                     length_m=round(float(n.length[i]), 1), flow_vph=round(float(self.flow[i]), 1),
                     capacity_vph=round(float(n.cap[i]), 1), vc=round(float(vc[i]), 3),
                     speed_kmh=round(float(sp[i]), 1), time_s=round(float(self.time[i]), 1))
                for i in range(n.E)]

    def top_bottlenecks(self, k: int = 10) -> list[dict]:
        n = self.net
        d = self.edge_values("delay_vh")
        vc = self.edge_values("vc")
        order = sorted(d, key=d.get, reverse=True)[:k]
        out = []
        for eid in order:
            e = n.edges[n.eindex[eid]]
            out.append(dict(edge=eid, name=e.label, road=e.road, vc=round(vc[eid], 2),
                            flow=round(self.edge_values("flow")[eid]), delay_veh_h=round(d[eid], 2)))
        return out

    def __repr__(self):
        m = self.metrics
        return (f"<AssignmentResult '{self.scenario}' trips={m['trips_per_hour']:.0f}/h "
                f"avg_speed={m['avg_speed_kmh']:.1f} km/h delay={m['total_delay_veh_h']:.0f} veh-h "
                f"gap={m['relative_gap']:.3f}>")


def bpr(net: Network, x, alpha=0.15, beta=4.0):
    return net.t0 * (1.0 + alpha * (x / net.cap) ** beta)


def calibrate_demand(city: City, target_vc: float = 0.8) -> float:
    """Pick the demand scale so the busiest roads of the *pristine* city sit just under capacity.

    A free-flow all-or-nothing pass gives a first guess, then two equilibrium solves refine it. Done once
    when a city is loaded and inherited by every fork, so scenarios always carry the same travel demand
    per unit of land use and comparisons stay fair (a bridge closure cannot 'hide' demand)."""
    net = Network(city)
    dem = build_demand(city, net, scale=1.0)
    if len(dem.nodes) < 2 or dem.T.sum() <= 0:
        city.demand_scale = 1.0
        return 1.0
    flow, *_ = net.load(net.t0, dem.nodes, dem.nodes, dem.T)
    vc = flow[flow > 0] / net.cap[flow > 0]
    s = float(target_vc / max(np.percentile(vc, 99), 1e-6))
    for _ in range(2):
        r = assign(city, demand_scale=s, max_iter=10, tol=0.03, store=False)
        v = r.flow / net.cap
        busy = v[r.flow > 50]
        q = float(np.percentile(busy, 99)) if len(busy) else target_vc
        s *= float(np.clip(target_vc / max(q, 1e-6), 0.5, 2.0))
    city.demand_scale = s
    return s


def assign(city: City, max_iter: int = 25, tol: float = 0.01, demand_scale: float | None = None,
           alpha: float = 0.15, beta: float = 4.0, keep_trees: int = 6, store: bool = True) -> AssignmentResult:
    """Run user-equilibrium assignment and return an :class:`AssignmentResult`."""
    t_start = time.time()
    net = Network(city)
    if city.demand_scale is None and demand_scale is None:
        calibrate_demand(city)
    dem = build_demand(city, net, scale=demand_scale)
    origins, T = dem.nodes, dem.matrix
    f = lambda x: bpr(net, x, alpha, beta)
    if len(origins) < 2 or T.sum() <= 0:
        x = np.zeros(net.E)
        trees, unserved, gap, it = [], 0.0, 0.0, 0
    else:
        x, pe, _, unserved = net.load(f(np.zeros(net.E)), origins, origins, T)
        trees = [[1.0, pe]]
        gap, it = 1.0, 1
        for it in range(2, max_iter + 1):
            t = f(x)
            y, pe, _, unserved = net.load(t, origins, origins, T)
            d = y - x
            gap = float((t @ x - t @ y) / max(t @ x, 1e-9))
            if gap < tol:
                break
            lo, hi = 0.0, 1.0
            for _ in range(24):  # bisection on dZ/dlambda = sum t(x + lambda d) * d
                mid = (lo + hi) / 2
                if (f(x + mid * d) @ d) > 0:
                    hi = mid
                else:
                    lo = mid
            lam = (lo + hi) / 2
            x = x + lam * d
            for tr in trees:
                tr[0] *= (1 - lam)
            trees.append([lam, pe])
            trees = trees[-keep_trees:]
    wsum = sum(w for w, _ in trees) or 1.0
    trees = [(w / wsum, pe) for w, pe in trees]
    t = f(x)
    trips = float(T.sum() - unserved)
    vkt = float((x * net.length).sum() / 1000)
    vht = float((x * t).sum() / 3600)
    free_vht = float((x * net.tfree).sum() / 3600)
    delay = max(vht - free_vht, 0.0)
    vc = x / net.cap
    used = x > 1.0
    lane_len = net.length * net.lanes
    total_ll = max(lane_len[used].sum(), 1e-9)
    m = dict(
        trips_per_hour=trips, unserved_trips=float(unserved), vkt=vkt, vht=vht,
        avg_speed_kmh=vkt / vht if vht > 0 else 0.0,
        avg_trip_time_min=(vht / trips * 60) if trips > 0 else 0.0,
        total_delay_veh_h=delay, delay_per_trip_min=(delay / trips * 60) if trips > 0 else 0.0,
        congestion_index=(vht / free_vht) if free_vht > 0 else 1.0,
        mean_vc=float((vc[used] * lane_len[used]).sum() / total_ll),
        pct_over_capacity=float(100 * lane_len[used & (vc > 1.0)].sum() / total_ll),
        pct_near_capacity=float(100 * lane_len[used & (vc > 0.85)].sum() / total_ll),
        max_vc=float(vc.max()) if len(vc) else 0.0,
        road_km=float(net.length.sum() / 2000), buildings=len(city.buildings),
        iterations=it, relative_gap=float(gap), runtime_s=round(time.time() - t_start, 2),
        demand_scale=float(dem.scale), zones=int(len(origins)),
        disconnected_edges=int((~net.edge_core).sum()),
    )
    res = AssignmentResult(city.scenario, net, dem, x, t, m, trees,
                           dict(max_iter=max_iter, tol=tol, alpha=alpha, beta=beta))
    if store:
        city.results["assignment"] = res
    return res
