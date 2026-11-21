"""Compiled, array-based view of a City used by the simulation engines."""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

from .config import JUNCTION, MINOR_PRIORITY
from .model import City, UrbanSimError


class Network:
    """Immutable numeric snapshot of a city's road graph (edges sorted by id)."""

    def __init__(self, city: City):
        edges = sorted(city.edges.values(), key=lambda e: e.id)
        if not edges:
            raise UrbanSimError("The city has no roads to simulate.")
        used = sorted({n for e in edges for n in (e.u, e.v)})
        self.city_nodes = used
        nidx = {n: i for i, n in enumerate(used)}
        self.nidx = nidx
        self.N, self.E = len(used), len(edges)
        self.edges = edges
        self.eid = np.array([e.id for e in edges])
        self.eindex = {e.id: i for i, e in enumerate(edges)}
        self.eu = np.array([nidx[e.u] for e in edges])
        self.ev = np.array([nidx[e.v] for e in edges])
        self.length = np.array([e.length for e in edges])
        self.lanes = np.array([e.lanes for e in edges])
        self.rank = np.array([e.rank for e in edges])
        self.speed = np.maximum(np.array([e.speed for e in edges]), 5.0) / 3.6  # m/s
        self.xy = np.array([[city.nodes[n].x, city.nodes[n].y] for n in used])
        self.control = [city.nodes[n].control for n in used]

        in_rank = np.full(self.N, -1)
        np.maximum.at(in_rank, self.ev, self.rank)
        np.maximum.at(in_rank, self.eu, self.rank)
        factor, delay = np.ones(self.E), np.zeros(self.E)
        self.minor = np.zeros(self.E, bool)
        self.group = np.zeros(self.E, int)  # 0 = east-west approach, 1 = north-south
        self.node_groups = [set() for _ in range(self.N)]
        for k, e in enumerate(edges):
            h = e.geom[-1] - e.geom[-2]
            self.group[k] = 0 if abs(h[0]) >= abs(h[1]) else 1
            self.node_groups[self.ev[k]].add(int(self.group[k]))
        self.ring = np.array([e.roundabout for e in edges])
        self.cyc = np.array([city.nodes[n].cycle for n in used])
        self.split = np.array([city.nodes[n].split for n in used])
        for k in range(self.E):
            c = self.control[self.ev[k]]
            if c == "signal":
                n = self.ev[k]
                if len(self.node_groups[n]) < 2:
                    factor[k], delay[k] = 1.0, 0.0
                else:
                    share = self.split[n] if self.group[k] == 0 else 1 - self.split[n]
                    factor[k] = min(0.95, JUNCTION["signal"]["factor"] * share / 0.5)
                    delay[k] = 0.5 * self.cyc[n] * (1 - share) ** 2
            elif c == "roundabout" and self.ring[k]:
                factor[k], delay[k] = 1.0, 0.0  # circulating traffic has priority
            elif c == "priority":
                if self.rank[k] < in_rank[self.ev[k]]:
                    factor[k], delay[k] = MINOR_PRIORITY["factor"], MINOR_PRIORITY["delay"]
                    self.minor[k] = True
            else:
                factor[k], delay[k] = JUNCTION[c]["factor"], JUNCTION[c]["delay"]
        self.cap_base = np.array([e.capacity for e in edges])
        inc_cap, inc_speed = np.ones(self.E), np.ones(self.E)
        for inc in city.custom.get("incidents", []):
            k = self.eindex.get(inc["edge"])
            if k is not None:
                inc_cap[k] = min(inc_cap[k], inc["capacity_factor"])
                inc_speed[k] = min(inc_speed[k], inc["speed_factor"])
        self.cap = np.maximum(self.cap_base * factor * inc_cap, 30.0)  # effective approach capacity (veh/h)
        self.tfree = self.length / self.speed
        self.t0 = self.tfree / np.maximum(inc_speed, 0.05) + delay

        g = csr_matrix((np.ones(self.E), (self.eu, self.ev)), shape=(self.N, self.N))
        _, lab = connected_components(g, directed=True, connection="strong")
        self.core = lab == np.argmax(np.bincount(lab))
        self.edge_core = self.core[self.eu] & self.core[self.ev]
        self.local = np.zeros(self.N, bool)  # nodes where trips may start/end (not pure motorway/trunk nodes)
        low = self.rank <= 4
        self.local[self.eu[low]] = True
        self.local[self.ev[low]] = True
        self.local &= self.core

    # ---------------------------------------------------------------- shortest paths
    def _best(self, t):
        key = self.eu.astype(np.int64) * self.N + self.ev
        order = np.lexsort((t, key))
        ks = key[order]
        first = np.concatenate([[True], ks[1:] != ks[:-1]])
        sel = order[first]
        return sel, key[sel]

    def trees(self, t: np.ndarray, origins: np.ndarray):
        """Shortest-path trees from ``origins`` (node idx). Returns (dist, pred_edge) of shape (n, N)."""
        sel, keys = self._best(t)
        g = csr_matrix((t[sel], (self.eu[sel], self.ev[sel])), shape=(self.N, self.N))
        dist, pred = dijkstra(g, directed=True, indices=origins, return_predecessors=True)
        k = pred.astype(np.int64) * self.N + np.arange(self.N)[None, :]
        idx = np.clip(np.searchsorted(keys, k), 0, len(keys) - 1)
        pe = np.where(pred >= 0, sel[idx], -1).astype(np.int32)
        return dist, pe

    def load(self, t: np.ndarray, origins: np.ndarray, dests: np.ndarray, T: np.ndarray):
        """All-or-nothing loading of demand matrix T[o, d] on shortest paths for edge times t."""
        dist, pe = self.trees(t, origins)
        flow = np.zeros(self.E)
        unserved = 0.0
        eu = self.eu.tolist()
        for i in range(len(origins)):
            D = T[i].copy()
            D[origins[i] == dests] = 0.0
            reach = np.isfinite(dist[i][dests])
            unserved += D[~reach].sum()
            D[~reach] = 0.0
            if D.sum() <= 0:
                continue
            acc = np.zeros(self.N)
            np.add.at(acc, dests, D)
            dd = np.where(np.isfinite(dist[i]), dist[i], -1.0)
            order = np.argsort(-dd)
            order = order[pe[i][order] >= 0]
            acc_l, pel, f = acc.tolist(), pe[i].tolist(), {}
            for v in order.tolist():
                a = acc_l[v]
                if a > 0.0:
                    e = pel[v]
                    f[e] = f.get(e, 0.0) + a
                    acc_l[eu[e]] += a
            for e, a in f.items():
                flow[e] += a
        return flow, pe, dist, unserved
