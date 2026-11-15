"""Road-network traffic assignment: static user equilibrium (Frank-Wolfe, BPR) and layout comparison."""
from __future__ import annotations

from dataclasses import dataclass, field
import copy

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra


@dataclass
class Network:
    n_nodes: int
    coords: np.ndarray                       # (n,2) metres
    edges: list = field(default_factory=list)   # dicts: u,v,length,speed,lanes,capacity,name
    demand: dict = field(default_factory=dict)  # (o,d) -> veh/h

    def add_road(self, u: int, v: int, speed_kmh: float = 50.0, lanes: int = 1, two_way: bool = True,
                 name: str = "") -> None:
        length = float(np.linalg.norm(self.coords[u] - self.coords[v]))
        for a, b in ([(u, v), (v, u)] if two_way else [(u, v)]):
            self.edges.append({"u": a, "v": b, "length": length, "speed": speed_kmh, "lanes": lanes,
                               "capacity": 900.0 * lanes, "name": name or f"{a}-{b}"})

    def fork(self) -> "Network":
        return copy.deepcopy(self)

    def remove_road(self, u: int, v: int) -> None:
        self.edges = [e for e in self.edges if {e["u"], e["v"]} != {u, v}]

    def set_lanes(self, u: int, v: int, lanes: int) -> None:
        for e in self.edges:
            if {e["u"], e["v"]} == {u, v}:
                e["lanes"] = lanes; e["capacity"] = 900.0 * lanes

    def free_time(self) -> np.ndarray:
        return np.array([e["length"] / (e["speed"] / 3.6) / 60.0 for e in self.edges])   # minutes


def grid_city(rows: int = 6, cols: int = 6, block: float = 250.0, arterial_every: int = 3,
              demand_scale: float = 6.0, seed: int = 0) -> Network:
    """Grid city with faster arterials and a CBD attracting trips."""
    rng = np.random.default_rng(seed)
    coords = np.array([[c * block, r * block] for r in range(rows) for c in range(cols)], float)
    net = Network(rows * cols, coords)
    idx = lambda r, c: r * cols + c
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols:
                art = r % arterial_every == 0
                net.add_road(idx(r, c), idx(r, c + 1), 60 if art else 40, 2 if art else 1)
            if r + 1 < rows:
                art = c % arterial_every == 0
                net.add_road(idx(r, c), idx(r + 1, c), 60 if art else 40, 2 if art else 1)
    cbd = idx(rows // 2, cols // 2)
    for o in range(rows * cols):
        for d in range(rows * cols):
            if o == d:
                continue
            w = 3.0 if d == cbd else 1.0
            if rng.random() < 0.35:
                net.demand[(o, d)] = float(rng.uniform(5, 30) * w * demand_scale)
    return net


def _bpr(t0, flow, cap, alpha=0.15, beta=4.0):
    return t0 * (1 + alpha * (flow / np.maximum(cap, 1e-9)) ** beta)


def _all_or_nothing(net: Network, cost: np.ndarray) -> np.ndarray:
    n = net.n_nodes
    u = [e["u"] for e in net.edges]; v = [e["v"] for e in net.edges]
    # parallel edges: keep cheapest in the sparse matrix, remember its index
    best = {}
    for k, (a, b) in enumerate(zip(u, v)):
        if (a, b) not in best or cost[k] < cost[best[(a, b)]]:
            best[(a, b)] = k
    rows, cols, data = zip(*[(a, b, cost[k]) for (a, b), k in best.items()])
    g = csr_matrix((data, (rows, cols)), shape=(n, n))
    flow = np.zeros(len(net.edges))
    by_o: dict[int, list] = {}
    for (o, d), q in net.demand.items():
        by_o.setdefault(o, []).append((d, q))
    for o, dests in by_o.items():
        _, pred = dijkstra(g, directed=True, indices=o, return_predecessors=True)
        for d, q in dests:
            node = d
            while node != o and pred[node] >= 0:
                p = pred[node]
                flow[best[(int(p), int(node))]] += q
                node = p
    return flow


def assign(net: Network, iters: int = 60, tol: float = 1e-4) -> dict:
    """Frank-Wolfe user equilibrium. Returns flows, times, and congestion summary."""
    t0 = net.free_time()
    cap = np.array([e["capacity"] for e in net.edges])
    flow = _all_or_nothing(net, t0)
    gap = None
    for k in range(1, iters + 1):
        cost = _bpr(t0, flow, cap)
        aon = _all_or_nothing(net, cost)
        step = 2.0 / (k + 2)
        new = (1 - step) * flow + step * aon
        gap = float(np.abs(cost @ (flow - aon)) / max(cost @ flow, 1e-9))
        flow = new
        if gap < tol:
            break
    cost = _bpr(t0, flow, cap)
    total_veh = float(sum(net.demand.values()))
    vc = flow / cap
    order = np.argsort(-vc)[:8]
    return {
        "flow": flow, "time_min": cost, "vc": vc,
        "total_vehicle_hours": float(flow @ cost / 60.0),
        "avg_trip_time_min": float(flow @ cost / max(total_veh, 1e-9)) / 1.0 if total_veh else 0.0,
        "free_flow_vehicle_hours": float(flow @ t0 / 60.0),
        "delay_vehicle_hours": float(flow @ (cost - t0) / 60.0),
        "congested_edges": int((vc > 1).sum()),
        "bottlenecks": [{"edge": net.edges[i]["name"], "vc": float(vc[i]), "flow": float(flow[i])} for i in order],
        "gap": gap, "iterations": k, "total_vehicles": total_veh,
    }


def compare(base: Network, alt: Network, **kw) -> dict:
    a, b = assign(base, **kw), assign(alt, **kw)
    return {
        "base": a, "alt": b,
        "delay_change_pct": 100.0 * (b["delay_vehicle_hours"] - a["delay_vehicle_hours"]) / max(a["delay_vehicle_hours"], 1e-9),
        "winner": "alt" if b["total_vehicle_hours"] < a["total_vehicle_hours"] else "base",
    }
