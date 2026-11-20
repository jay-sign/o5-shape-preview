"""Trip generation and distribution.

Sources of demand, all optional and combinable:
  * buildings   - trips by land use and floor area, spread by a gravity model (relative units, calibrated)
  * zones       - custom trip generators/attractors you place anywhere (absolute veh/h)
  * flows       - fixed origin->destination flows (absolute veh/h)
  * roads       - automatic fallback when a place has (almost) no mapped buildings
``city.set_sim(demand_mode="custom")`` ignores buildings entirely: simulate only what you define.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from .config import USE_RATES
from .model import City
from .network import Network


@dataclass
class Demand:
    nodes: np.ndarray          # compiled node indices of zone centroids (origins == destinations)
    T: np.ndarray              # building-driven trips/h for scale == 1
    scale: float
    P: np.ndarray
    A: np.ndarray
    zone_xy: np.ndarray
    zone_size: float
    F: np.ndarray = None       # absolute custom demand (veh/h)
    source: str = "buildings"

    @property
    def matrix(self) -> np.ndarray:
        return self.T * self.scale + (self.F if self.F is not None else 0.0)

    @property
    def total(self) -> float:
        return float(self.matrix.sum())


def _spread(w_from, w_to, f, total_from=None, total_to=None):
    """Gravity split: row i sends ``total_from[i]`` trips to columns in proportion to w_to*f (or column j
    receives ``total_to[j]`` from rows in proportion to w_from*f)."""
    M = np.zeros_like(f)
    if total_from is not None:
        W = w_to[None, :] * f
        M += total_from[:, None] * W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    if total_to is not None:
        W = w_from[:, None] * f
        M += total_to[None, :] * W / np.maximum(W.sum(0, keepdims=True), 1e-9)
    return M


def build_demand(city: City, net: Network, scale: float | None = None) -> Demand:
    prm, opts, cust = city.demand_params, city.sim_opts, city.custom
    x0, y0, x1, y1 = city.bounds
    zs = prm.get("zone_size") or max(250.0, math.sqrt((x1 - x0) * (y1 - y0) / 140.0))
    N = net.N
    P, A = np.zeros(N), np.zeros(N)
    source = "custom"
    elig = np.flatnonzero(net.local)
    core = np.flatnonzero(net.core)
    if len(core) == 0:
        return Demand(np.zeros(0, int), np.zeros((0, 0)), 1.0, P, A, np.zeros((0, 2)), zs, np.zeros((0, 0)), source)

    if opts.get("demand_mode", "auto") == "auto" and len(elig):
        tree = cKDTree(net.xy[elig])
        zones: dict[tuple, list] = {}
        for b in city.buildings.values():
            p, a = USE_RATES.get(b.use, USE_RATES["other"])
            g = b.gfa / 100.0
            key = (int(b.centroid[0] // zs), int(b.centroid[1] // zs))
            z = zones.setdefault(key, [0.0, 0.0, 0.0, 0.0, 0.0])
            z[0] += p * g; z[1] += a * g
            w = (p + a) * g
            z[2] += w; z[3] += w * b.centroid[0]; z[4] += w * b.centroid[1]
        for (p, a, w, wx, wy) in zones.values():
            if w > 0:
                n = elig[tree.query([wx / w, wy / w])[1]]
                P[n] += p; A[n] += a
        source = "buildings"
        if P.sum() < 50 and not cust["zones"] and not cust["flows"]:
            # (almost) no buildings mapped, e.g. a village, a farm road, a bare canvas: use the roads themselves
            wt = np.zeros(N)
            np.add.at(wt, net.eu[net.edge_core], net.length[net.edge_core])
            wt = np.where(net.local, wt, 0.0)
            if wt.sum() > 0:
                P, A = wt / wt.sum() * 1000.0, wt / wt.sum() * 1000.0
                source = "roads"
        if P.sum() > 0:  # through traffic at the border on major roads
            m = 140.0
            near = (net.xy[:, 0] < x0 + m) | (net.xy[:, 0] > x1 - m) | (net.xy[:, 1] < y0 + m) | (net.xy[:, 1] > y1 - m)
            wgt = np.zeros(N)
            big = (net.rank >= 3) & net.edge_core
            np.add.at(wgt, net.ev[big], net.cap_base[big])
            wgt = np.where(near & net.core, wgt, 0.0)
            if wgt.sum() > 0:
                ext = wgt / wgt.sum() * prm.get("external_share", 0.12) * P.sum()
                P += ext; A += ext

    # custom zones and flows attach to the nearest connected junction
    ctree = cKDTree(net.xy[core])
    near_core = lambda x, y: int(core[ctree.query([x, y])[1]])
    Pc, Ac = np.zeros(N), np.zeros(N)
    for z in cust["zones"]:
        n = near_core(z["x"], z["y"])
        Pc[n] += z["produces"]; Ac[n] += z["attracts"]

    def node_of(loc):
        if "node" in loc:
            return net.nidx.get(loc["node"])
        return near_core(loc["x"], loc["y"])
    flows = []
    for f in cust["flows"]:
        o, d = node_of(f["origin"]), node_of(f["destination"])
        if o is not None and d is not None and o != d:
            flows.append((o, d, f["vph"]))

    flag = np.zeros(N, bool)
    for o, d, _ in flows:
        flag[o] = flag[d] = True
    nodes = np.flatnonzero((P > 0) | (A > 0) | (Pc > 0) | (Ac > 0) | flag)
    n = len(nodes)
    if n < 2:
        return Demand(nodes, np.zeros((n, n)), 1.0, P[nodes], A[nodes], net.xy[nodes], zs, np.zeros((n, n)), source)
    P, A, Pc, Ac = P[nodes], A[nodes], Pc[nodes], Ac[nodes]
    dist, _ = net.trees(net.t0, nodes)
    t = dist[:, nodes] / 60.0
    f = np.where(np.isfinite(t), np.exp(-prm.get("beta", 0.07) * t), 0.0)
    np.fill_diagonal(f, 0.0)
    T = np.zeros((n, n))
    if P.sum() > 0:
        A2 = A * (P.sum() / max(A.sum(), 1e-9))
        T = P[:, None] * A2[None, :] * f
        for _ in range(12):  # Furness balancing
            T *= (P / np.maximum(T.sum(1), 1e-9))[:, None]
            T *= (A2 / np.maximum(T.sum(0), 1e-9))[None, :]
    F = np.zeros((n, n))
    if Pc.sum() > 0 or Ac.sum() > 0:  # custom zones: absolute veh/h, distributed by attractiveness
        wA, wP = A + Ac + 1e-6, P + Pc + 1e-6
        F += _spread(wP, wA, f, total_from=Pc if Pc.sum() > 0 else None, total_to=Ac if Ac.sum() > 0 else None)
    pos = {int(v): i for i, v in enumerate(nodes)}
    for o, d, v in flows:
        F[pos[o], pos[d]] += v
    sc = city.demand_scale if scale is None else scale
    return Demand(nodes, T, 1.0 if sc is None else sc, P, A, net.xy[nodes], zs, F, source)
