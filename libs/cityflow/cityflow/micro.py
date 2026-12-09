"""Built-in microscopic traffic simulation.

* Car following: Intelligent Driver Model (Treiber et al.) with per-driver heterogeneity.
* Multi-lane edges, lane choice at junction entry, no overtaking inside a lane.
* Junctions: two-phase fixed-time signals with all-red clearance, stop signs, priority (minor
  approaches yield to major ones), roundabouts and free merges, with spillback blocking.
* Demand: sampled from the assignment's OD matrix, routed on the equilibrium route sets.

Pure Python + numpy: no GPU, no compiled extensions. ~1-3k simultaneous vehicles run in seconds.
"""
from __future__ import annotations

import math
import time
from array import array
from dataclasses import dataclass, field

import numpy as np

from .assignment import AssignmentResult, assign
from .geo import cumulative
from .model import City

INF = 1e9


class _V:
    __slots__ = ("id", "route", "ri", "pos", "v", "lane", "nl", "L", "vf", "a", "T", "s0", "acc",
                 "wait", "stuck", "t_dep", "t_in", "free_t", "removed", "kind", "vmax", "t_out")

    def __init__(self, vid, route, t_dep, rng, free_t, kind=0):
        self.id, self.route, self.ri = vid, route, 0
        self.pos = self.v = 0.0
        self.lane = self.nl = 0
        self.kind = kind  # 0 car, 1 truck, 2 bus
        r = rng.random
        self.L = (4.2 + r() * 1.2, 8.0 + r() * 4.0, 11.0 + r() * 2.0)[kind]
        self.vf = float(np.clip(rng.normal(0.95, 0.07), 0.75, 1.15))
        self.a = (1.2 + r() * 0.6, 0.7 + r() * 0.3, 0.9 + r() * 0.3)[kind]
        self.T = (1.1 + r() * 0.6, 1.5 + r() * 0.5, 1.4 + r() * 0.4)[kind]
        self.vmax = (INF, 22.2, 25.0)[kind]
        self.s0 = 2.0
        self.acc = 0.0
        self.wait = 0.0
        self.stuck = 0.0
        self.t_dep, self.t_in, self.free_t, self.removed = t_dep, None, free_t, False
        self.t_out = None


@dataclass
class MicroResult:
    kind = "micro"
    scenario: str
    net: object
    metrics: dict
    edge_flow: np.ndarray
    edge_speed: np.ndarray       # km/h, mean while occupied (free-flow when never occupied)
    edge_density: np.ndarray     # veh/km/lane
    frames: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    vehicles: dict = field(default_factory=dict)   # per vehicle: t_dep, kind, tag, t_in, routes (when recorded)

    def edge_values(self, name: str) -> dict[int, float]:
        n = self.net
        free = n.speed * 3.6
        vals = {
            "flow": self.edge_flow,
            "speed": self.edge_speed,
            "speed_ratio": np.clip(self.edge_speed / free, 0, 1),
            "density": self.edge_density,
            "vc": self.edge_flow / n.cap,
            "delay": np.maximum(n.length / np.maximum(self.edge_speed / 3.6, 0.5) - n.tfree, 0),
        }[name]
        return dict(zip(n.eid.tolist(), vals.tolist()))

    def vehicle_positions(self, frame: int):
        """(x, y, speed_kmh) arrays for one recorded frame."""
        f = self.frames
        a, b = f["offsets"][frame], f["offsets"][frame + 1]
        return f["xy"][a:b, 0], f["xy"][a:b, 1], f["speed"][a:b]

    def vehicle_kinds(self, frame: int):
        """0 = car, 1 = truck, 2 = bus for each vehicle of a recorded frame."""
        f = self.frames
        return f["kind"][f["offsets"][frame]:f["offsets"][frame + 1]] if "kind" in f else None

    @property
    def n_frames(self) -> int:
        return len(self.frames.get("t", []))

    def __repr__(self):
        m = self.metrics
        return (f"<MicroResult '{self.scenario}' arrived={m['vehicles_arrived']} avg_speed="
                f"{m['avg_speed_kmh']:.1f} km/h mean_trip={m['mean_travel_time_min']:.1f} min "
                f"frames={self.n_frames}>")


def _geometry_index(net):
    """Concatenated polylines so vehicles on any edge can be placed with one vectorised interpolation."""
    xs, ys, cum, first, last, off = [], [], [], [], [], []
    base, k = 0.0, 0
    for e in net.edges:
        c = cumulative(e.geom)
        scale = net.length[net.eindex[e.id]] / max(c[-1], 1e-9)
        xs.append(e.geom[:, 0]); ys.append(e.geom[:, 1]); cum.append(base + c * scale)
        first.append(k); k += len(c); last.append(k - 1)
        off.append(base); base += net.length[net.eindex[e.id]] + 5.0
    return (np.concatenate(xs), np.concatenate(ys), np.concatenate(cum), np.array(first), np.array(last),
            np.array(off))


def _positions(gi, net, e, pos, lane):
    X, Y, C, first, last, off = gi
    e = np.asarray(e)
    s = off[e] + np.clip(pos, 0, net.length[e])
    i = np.clip(np.searchsorted(C, s, side="right") - 1, first[e], last[e] - 1)
    seg = np.maximum(C[i + 1] - C[i], 1e-6)
    t = np.clip((s - C[i]) / seg, 0, 1)
    x = X[i] + t * (X[i + 1] - X[i])
    y = Y[i] + t * (Y[i + 1] - Y[i])
    dx, dy = X[i + 1] - X[i], Y[i + 1] - Y[i]
    n = np.maximum(np.hypot(dx, dy), 1e-6)
    d = 1.6 + 2.8 * np.asarray(lane)  # lateral offset to the right of travel
    return x + dy / n * d, y - dx / n * d


def sample_trips(res: AssignmentResult, tend: float, rng, demand_fraction: float = 1.0, max_vehicles: int = 60000,
                 profile=None):
    """Draw individual trips ``(depart_time, route_as_edge_indices)`` from an assignment's OD matrix and
    equilibrium route sets. Shared by the built-in and the SUMO engines."""
    net, dem = res.net, res.demand
    T = dem.matrix * demand_fraction
    prof = np.asarray(profile, float) if profile else None
    n_veh = int(rng.poisson(T.sum() / 3600.0 * tend * (prof.mean() if prof is not None else 1.0)))
    frac = 1.0
    if n_veh > max_vehicles:
        frac, n_veh = max_vehicles / n_veh, max_vehicles
    if n_veh == 0:
        raise ValueError("No demand to simulate (no buildings or no connected roads).")
    pairs = rng.choice(T.size, size=n_veh, p=T.ravel() / T.sum())
    if prof is not None and prof.sum() > 0:  # departures follow the demand profile over the run
        seg = rng.choice(len(prof), size=n_veh, p=prof / prof.sum())
        deps = np.sort((seg + rng.random(n_veh)) * tend / len(prof))
    else:
        deps = np.sort(rng.uniform(0, tend, n_veh))
    tw = np.array([w for w, _ in res.trees]) if res.trees else np.array([1.0])
    kk = rng.choice(len(tw), size=n_veh, p=tw / tw.sum())
    nz, cache, out = len(dem.nodes), {}, []
    for j in range(n_veh):
        oi, di = divmod(int(pairs[j]), nz)
        if oi == di:
            continue
        key = (oi, di, int(kk[j]))
        r = cache.get(key)
        if r is None:
            pe = res.trees[kk[j]][1][oi]
            o_node, v, path = dem.nodes[oi], dem.nodes[di], []
            while v != o_node:
                e = int(pe[v])
                if e < 0:
                    path = []
                    break
                path.append(e)
                v = net.eu[e]
            r = cache[key] = path[::-1]
        if r:
            out.append((float(deps[j]), r))
    return out, frac


def simulate(city: City, duration: float = 600.0, warmup: float = 300.0, dt: float = 0.5, seed: int = 1,
             record: bool = True, record_dt: float = 1.0, demand_fraction: float = 1.0,
             assignment: AssignmentResult | None = None, max_vehicles: int = 60000,
             progress=None, store: bool = True, extra_trips=None) -> MicroResult:
    """Run the built-in microscopic simulation.

    ``warmup`` seconds fill the network before measurement; frames are recorded only after warmup.
    Demand and routes come from the (cached or freshly computed) user-equilibrium assignment.

    ``extra_trips`` adds individually timed vehicles on top of the sampled demand: a list of
    ``(depart_s, route_edge_indices, kind, tag)`` with ``depart_s`` counted from the start of the run (warm-up included),
    ``kind`` 0 car / 1 truck / 2 bus, and ``tag`` any small integer that comes back in ``result.vehicles["tag"]``
    (0 is the sampled background traffic). Used for a stadium emptying, a shift change, a convoy.
    """
    t_wall = time.time()
    res = assignment or city.results.get("assignment") or assign(city)
    net, dem = res.net, res.demand
    rng = np.random.default_rng(seed)
    E, N = net.E, net.N
    tend = warmup + duration
    # ---- vehicles: OD pairs, departure times, routes on equilibrium route sets
    trips, frac = sample_trips(res, tend, rng, demand_fraction, max_vehicles, city.sim_opts.get("profile"))
    mix = city.sim_opts.get("vehicle_mix") or {"car": 1.0}
    mw = np.array([mix.get("car", 0), mix.get("truck", 0), mix.get("bus", 0)], float)
    kinds = rng.choice(3, size=len(trips), p=mw / mw.sum()) if mw.sum() > 0 else np.zeros(len(trips), int)
    entries = [(td, r, int(kinds[i]), 0) for i, (td, r) in enumerate(trips)]
    for td, r, kd, tg in (extra_trips or ()):
        if len(r):
            entries.append((float(td), list(r), int(kd), int(tg)))
    entries.sort(key=lambda x: x[0])
    vehicles: list[_V] = [_V(i, r, td, rng, float(net.tfree[r].sum()), kd) for i, (td, r, kd, _) in enumerate(entries)]
    veh_tag = np.array([e[3] for e in entries], np.int16)

    # ---- static lookups
    elen = net.length.tolist()
    vlim = net.speed.tolist()
    nlanes = net.lanes.tolist()
    ev = net.ev.tolist()
    ctrl = net.control
    major_in: dict[int, list[int]] = {}
    for k in range(E):
        if not net.minor[k]:
            major_in.setdefault(ev[k], []).append(k)
    ring_in: dict[int, list[int]] = {}
    for k in range(E):
        if net.ring[k]:
            ring_in.setdefault(ev[k], []).append(k)
    ring = net.ring.tolist()
    group = net.group.tolist()
    node_groups = net.node_groups
    cyc, split = net.cyc.tolist(), net.split.tolist()
    sig_off = {n: float(rng.uniform(0, cyc[n])) for n in range(N) if ctrl[n] == "signal"}
    incs = [(net.eindex[i["edge"]], warmup + i["start"], warmup + i["end"], i["speed_factor"])
            for i in city.custom.get("incidents", []) if i["edge"] in net.eindex]
    sf = [1.0] * E
    last_cross = [-99.0] * N
    lanes_q: list[list[list[_V]]] = [[[] for _ in range(nlanes[k])] for k in range(E)]
    occupied: set[int] = set()
    pending: dict[int, list[_V]] = {}
    nxt = 0

    sqrt_ab = 2.0 * math.sqrt(1.4 * 2.0)
    stat_flow = [0] * E
    stat_vsum = [0.0] * E
    stat_cnt = [0] * E
    done_tt, done_free, done_ins, vkm, vh, stopped = [], [], [], 0.0, 0.0, 0
    removed = arrived_total = 0
    dep_ins = 0
    max_pending = 0
    fe, fp, fv, fl, fk, fi, fr = array("i"), array("f"), array("f"), array("b"), array("b"), array("i"), array("i")
    f_t, f_off = [], [0]
    gi = _geometry_index(net) if record else None
    next_rec = warmup
    steps = int(math.ceil(tend / dt))

    def gate_open(veh, e, t):
        n = ev[e]
        c = ctrl[n]
        if c == "free":
            return True
        if c == "signal":
            gs = node_groups[n]
            if len(gs) < 2:
                return True
            ph = (t + sig_off[n]) % cyc[n]
            g0 = split[n] * cyc[n]
            return ph < g0 - 1.5 if group[e] == 0 else g0 <= ph < cyc[n] - 1.5
        if veh.wait > 150:
            return True
        if c == "roundabout" and n in ring_in:
            if ring[e]:
                return True  # circulating traffic has priority
            if t - last_cross[n] < 0.8 and veh.wait < 40:
                return False
            for me in ring_in[n]:
                Lm = elen[me]
                for q in lanes_q[me]:
                    if q and Lm - q[0].pos < 28 and q[0].v > 1.0:
                        return veh.wait > 40
            return True
        if c in ("stop", "roundabout"):
            need = 1.0 if c == "stop" else 0.0
            return veh.wait >= need and t - last_cross[n] > (2.2 if c == "stop" else 1.6)
        # priority
        if not net.minor[e]:
            return True
        if t - last_cross[n] < 0.9 or veh.wait > 40:
            return veh.wait > 40
        for me in major_in.get(n, ()):
            Lm = elen[me]
            for q in lanes_q[me]:
                if q and Lm - q[0].pos < 32 and q[0].v > 1.0:
                    return False
        return True

    for step in range(steps):
        t = step * dt
        # ---- departures
        while nxt < len(vehicles) and vehicles[nxt].t_dep <= t:
            v = vehicles[nxt]; nxt += 1
            pending.setdefault(v.route[0], []).append(v)
        for e in list(pending):
            lst = pending[e]
            q_e = lanes_q[e]
            while lst:
                v = lst[0]
                best, best_gap = -1, 7.5
                for li, q in enumerate(q_e):
                    g = (q[-1].pos - q[-1].L) if q else INF
                    if g > best_gap:
                        best, best_gap = li, g
                if best < 0:
                    break
                lst.pop(0)
                v.lane, v.pos, v.t_in = best, 0.0, t
                v.v = min(vlim[e] * v.vf * 0.6, q_e[best][-1].v if q_e[best] else INF)
                q_e[best].append(v)
                occupied.add(e)
                dep_ins += 1
            if not lst:
                del pending[e]
        max_pending = max(max_pending, sum(len(x) for x in pending.values()))

        for (ie, t0_, t1_, f_) in incs:
            sf[ie] = f_ if t0_ <= t < t1_ else 1.0

        # ---- pass 1: accelerations
        for e in occupied:
            L = elen[e]
            for q in lanes_q[e]:
                for idx, veh in enumerate(q):
                    v = veh.v
                    v0 = min(vlim[e] * veh.vf, veh.vmax) * sf[e]
                    gap, dv = INF, 0.0
                    if idx:
                        lead = q[idx - 1]
                        gap = lead.pos - lead.L - veh.pos
                        dv = v - lead.v
                    else:
                        to_end = L - veh.pos
                        if veh.ri + 1 < len(veh.route):
                            if to_end < 110.0:
                                ne = veh.route[veh.ri + 1]
                                if to_end < 40.0 and not gate_open(veh, e, t):
                                    gap, dv = to_end - 1.0, v
                                    if v < 0.2 and to_end < 8.0:
                                        veh.wait += dt
                                else:
                                    veh.wait = 0.0 if v > 1.0 else veh.wait
                                qn = lanes_q[ne]
                                bl, bg = 0, -INF
                                for li, qq in enumerate(qn):
                                    g2 = (qq[-1].pos - qq[-1].L) if qq else INF
                                    if g2 > bg:
                                        bl, bg = li, g2
                                veh.nl = bl
                                if bg < INF:
                                    g2 = to_end + bg
                                    if g2 < gap:
                                        gap = g2
                                        dv = v - qn[bl][-1].v
                    if gap < INF:
                        ss = veh.s0 + max(0.0, v * veh.T + v * dv / sqrt_ab)
                        acc = veh.a * (1 - (v / v0) ** 4 - (ss / max(gap, 0.3)) ** 2)
                    else:
                        acc = veh.a * (1 - (v / v0) ** 4)
                    veh.acc = acc if acc > -9.0 else -9.0

        # ---- pass 2: move, transfer, exit
        measuring = t >= warmup
        for e in list(occupied):
            L = elen[e]
            qs = lanes_q[e]
            empty = True
            for li, q in enumerate(qs):
                i = 0
                while i < len(q):
                    veh = q[i]
                    nv = veh.v + veh.acc * dt
                    if nv < 0.0:
                        nv = 0.0
                    adv = 0.5 * (veh.v + nv) * dt
                    pos = veh.pos + adv
                    if i:
                        lim = q[i - 1].pos - q[i - 1].L - 0.2
                        if pos > lim:
                            pos = max(veh.pos, lim)
                            nv = min(nv, q[i - 1].v)
                    veh.v, veh.pos = nv, pos
                    if measuring:
                        stat_vsum[e] += nv; stat_cnt[e] += 1
                        vkm += adv / 1000.0; vh += dt / 3600.0
                        if nv < 0.5:
                            stopped += 1
                    if pos >= L:
                        if veh.ri + 1 >= len(veh.route):  # leaves the network
                            q.pop(i)
                            veh.t_out = t
                            last_cross[ev[e]] = t
                            if measuring:
                                arrived_total += 1
                                done_tt.append(t - veh.t_in); done_free.append(veh.free_t)
                                done_ins.append(veh.t_in - veh.t_dep)
                                stat_flow[e] += 1
                            continue
                        ne = veh.route[veh.ri + 1]
                        nq = lanes_q[ne][veh.nl if veh.nl < len(lanes_q[ne]) else 0]
                        if nq and nq[-1].pos - nq[-1].L < 0.5:
                            veh.pos = L - 0.01  # blocked: wait at the stop line
                            veh.v = 0.0
                        else:
                            q.pop(i)
                            veh.ri += 1
                            veh.wait = 0.0
                            veh.pos = pos - L
                            veh.lane = veh.nl
                            nq.append(veh)
                            occupied.add(ne)
                            last_cross[ev[e]] = t
                            if measuring:
                                stat_flow[e] += 1
                            continue
                    if i == 0 and veh.v < 0.1:
                        veh.stuck += dt
                    else:
                        veh.stuck = 0.0
                    if veh.stuck > 300.0:  # gridlock: remove like SUMO teleports
                        q.pop(i); removed += 1
                        continue
                    i += 1
                if q:
                    empty = False
            if empty:
                occupied.discard(e)

        # ---- record
        if record and t >= next_rec:
            next_rec += record_dt
            cnt = 0
            for e in occupied:
                for li, q in enumerate(lanes_q[e]):
                    for veh in q:
                        fe.append(e); fp.append(veh.pos); fv.append(veh.v * 3.6); fl.append(li); fk.append(veh.kind); fi.append(veh.id); fr.append(veh.ri)
                        cnt += 1
            for e, lst in pending.items():                       # waiting to enter the network: lane -1 at the start of their first road
                for veh in lst:
                    fe.append(e); fp.append(0.0); fv.append(0.0); fl.append(-1); fk.append(veh.kind); fi.append(veh.id); fr.append(0)
                    cnt += 1
            f_t.append(t - warmup)
            f_off.append(f_off[-1] + cnt)
        if progress and step % 200 == 0:
            progress(step / steps)

    # ---- results
    dur = max(duration, 1e-9)
    cnt = np.array(stat_cnt, float)
    free_kmh = net.speed * 3.6
    speed = np.where(cnt > 0, np.array(stat_vsum) / np.maximum(cnt, 1) * 3.6, free_kmh)
    density = cnt * dt / dur / (net.length / 1000.0) / net.lanes
    flow = np.array(stat_flow, float) / dur * 3600.0
    tt = np.array(done_tt) if done_tt else np.array([0.0])
    ff = np.array(done_free) if done_free else np.array([0.0])
    metrics = dict(
        vehicles_departed=dep_ins, vehicles_arrived=arrived_total, vehicles_in_network=int(sum(
            len(q) for e in occupied for q in lanes_q[e])), vehicles_waiting_to_enter=int(sum(len(x) for x in pending.values())),
        throughput_per_hour=arrived_total / dur * 3600.0,
        mean_travel_time_min=float(tt.mean() / 60.0),
        mean_delay_min=float(np.maximum(tt - ff, 0).mean() / 60.0),
        mean_insertion_delay_s=float(np.mean(done_ins)) if done_ins else 0.0,
        avg_speed_kmh=(vkm / vh) if vh > 0 else 0.0, vkt=vkm, vht=vh,
        stopped_pct=100.0 * stopped / max(sum(stat_cnt), 1), max_entry_queue=max_pending,
        gridlock_removed=removed, demand_fraction_sampled=frac, simulated_s=duration,
        runtime_s=round(time.time() - t_wall, 1))
    frames = {}
    if record and f_t:
        e_arr, p_arr = np.frombuffer(fe, np.int32), np.frombuffer(fp, np.float32)
        l_arr = np.frombuffer(fl, np.int8)
        x, y = _positions(gi, net, e_arr, p_arr, l_arr)
        frames = dict(t=np.array(f_t, np.float32), offsets=np.array(f_off, np.int64),
                      xy=np.stack([x, y], 1).astype(np.float32), speed=np.frombuffer(fv, np.float32).copy(),
                      edge=e_arr.copy(), kind=np.frombuffer(fk, np.int8).copy(), id=np.frombuffer(fi, np.int32).copy(),
                      ri=np.frombuffer(fr, np.int32).copy(), lane=l_arr.copy(), pos=p_arr.copy())
    out = MicroResult(city.scenario, net, metrics, flow, speed, density, frames,
                      dict(duration=duration, warmup=warmup, dt=dt, seed=seed, engine="builtin"))
    if record:
        out.vehicles = dict(t_dep=np.array([v.t_dep for v in vehicles], np.float32), kind=np.array([v.kind for v in vehicles], np.int8), tag=veh_tag,
                            t_in=np.array([(-1.0 if v.t_in is None else v.t_in) for v in vehicles], np.float32),
                            t_out=np.array([(-1.0 if v.t_out is None else v.t_out) for v in vehicles], np.float32), routes=[np.asarray(v.route, np.int32) for v in vehicles])
    if store:
        city.results["micro"] = out
    return out
