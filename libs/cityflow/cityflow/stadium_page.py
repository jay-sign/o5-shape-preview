"""The interactive Stadium Night page: one self-contained HTML file with a 2D map and a 3D city that blend into each other,
every dispersal plan replayed minute by minute, and the numbers beside it. three.js is bundled, so it works offline."""
from __future__ import annotations

import base64
import gzip
import json
import math
from pathlib import Path

import numpy as np

from .event import EventStudy, PLANS

WEB = Path(__file__).parent / "web"
ROAD_CLASS = {"service": 0, "residential": 0, "tertiary": 1, "secondary": 2, "primary": 3, "trunk": 4, "motorway": 5}
USE_CLASS = {"residential": 0, "mixed": 1, "retail": 2, "commercial": 3, "office": 3, "industrial": 4, "civic": 5}
KDT = 3.0                      # seconds between stored vehicle positions
WIN = 30.0                     # seconds per road-colour window
DELTA_UNIT = 0.5               # metres per step in a stored trajectory


class _Pack:
    """Named numpy arrays in one binary blob (gzip + base64) with a JSON header the page reads back."""

    def __init__(self):
        self.parts: list = []
        self.head: dict = {}
        self.size = 0

    def add(self, name: str, arr: np.ndarray):
        arr = np.ascontiguousarray(arr)
        pad = (-self.size) % 4
        if pad:
            self.parts.append(b"\0" * pad)
            self.size += pad
        self.head[name] = [arr.dtype.str.lstrip("<|"), self.size, int(arr.size)]
        raw = arr.tobytes()
        self.parts.append(raw)
        self.size += len(raw)

    def encode(self) -> dict:
        blob = gzip.compress(b"".join(self.parts), 6)
        return dict(head=self.head, data=base64.b64encode(blob).decode("ascii"))


def _q(a, scale=10.0):
    return np.clip(np.round(np.asarray(a, float) * scale), -32000, 32000).astype(np.int16)


def _scene(study: EventStudy, R: float) -> tuple[dict, "_Pack", dict]:
    """Buildings, land cover and the road segments shared by every plan, cropped to a circle around the stadium."""
    c, st = study.base, study.stadium
    pack = _Pack()
    bn, bh, bu, bxy = [], [], [], []
    for b in c.buildings.values():
        cx, cy = b.centroid
        if math.hypot(cx - st.x, cy - st.y) > R + 60:
            continue
        pts = np.asarray(b.poly, float)
        if len(pts) > 1 and np.allclose(pts[0], pts[-1]):
            pts = pts[:-1]
        if len(pts) < 3 or len(pts) > 40:
            continue
        bn.append(len(pts))
        bh.append(int(np.clip(round(b.height / 0.5), 4, 250)))
        bu.append(USE_CLASS.get(b.use, 1))
        bxy.append(_q(pts - [st.x, st.y]).ravel())
    pack.add("bn", np.array(bn, np.uint8))
    pack.add("bh", np.array(bh, np.uint8))
    pack.add("bu", np.array(bu, np.uint8))
    pack.add("bxy", np.concatenate(bxy) if bxy else np.zeros(0, np.int16))
    an, ak, axy = [], [], []
    kinds = {"water": 0, "park": 1, "wood": 2, "field": 3, "paved": 4}
    for a in c.areas:
        cx, cy = np.mean(a.poly, axis=0)
        if math.hypot(cx - st.x, cy - st.y) > R + 200 or len(a.poly) < 3 or len(a.poly) > 400:
            continue
        an.append(len(a.poly))
        ak.append(kinds.get(a.kind, 3))
        axy.append(_q(np.asarray(a.poly, float) - [st.x, st.y]).ravel())
    pack.add("an", np.array(an, np.uint16))
    pack.add("ak", np.array(ak, np.uint8))
    pack.add("axy", np.concatenate(axy) if axy else np.zeros(0, np.int16))
    return dict(buildings=len(bn), areas=len(an)), pack, {}


def _plan_pack(run, st, seg_ids: dict, segs: list, R: float, warmup: float, duration: float) -> tuple[dict, "_Pack"]:
    m = run.micro
    net = m.net
    f = m.frames
    v = m.vehicles
    pack = _Pack()
    E = net.E
    # ---- edge table
    eseg = np.full(E, 65535, np.uint16)
    erev = np.zeros(E, np.uint8)
    elan = np.zeros(E, np.uint8)
    ecls = np.zeros(E, np.uint8)
    ebr = np.zeros(E, np.uint8)
    elen = np.zeros(E, np.float32)
    for k, e in enumerate(net.edges):
        elen[k] = net.length[k]
        g = np.asarray(e.geom, float)
        if np.min(np.hypot(g[:, 0] - st.x, g[:, 1] - st.y)) > R + 120:
            continue
        q = _q(g - [st.x, st.y])
        kf, kr = q.tobytes(), q[::-1].tobytes()
        rev = kr < kf
        key = kr if rev else kf
        sid = seg_ids.get(key)
        if sid is None:
            sid = len(segs)
            seg_ids[key] = sid
            segs.append(q[::-1] if rev else q)
        eseg[k], erev[k] = sid, 1 if rev else 0
        elan[k], ecls[k], ebr[k] = min(e.lanes, 6), ROAD_CLASS.get(e.road, 1), 1 if (e.bridge or e.layer > 0) else 0
    pack.add("elen", elen); pack.add("eseg", eseg); pack.add("erev", erev); pack.add("elan", elan); pack.add("ecls", ecls); pack.add("ebr", ebr)
    # ---- road colour windows: mean speed on each edge relative to free flow
    t = f["t"]
    nW = int(math.ceil(duration / WIN))
    sums = np.zeros((nW, E), np.float64)
    cnts = np.zeros((nW, E), np.float64)
    fidx = np.repeat(np.arange(len(t)), np.diff(f["offsets"]))
    w = np.clip((t[fidx] // WIN).astype(int), 0, nW - 1)
    ok = f["lane"] >= 0
    np.add.at(sums, (w[ok], f["edge"][ok]), f["speed"][ok])
    np.add.at(cnts, (w[ok], f["edge"][ok]), 1.0)
    free = net.speed * 3.6
    ratio = np.where(cnts > 0, sums / np.maximum(cnts, 1) / free[None, :], np.nan)
    esr = np.where(np.isfinite(ratio), np.clip(np.round(ratio * 250), 0, 250), 255).astype(np.uint8)
    pack.add("esr", esr.ravel())
    # ---- vehicles
    n_all = len(v["kind"])
    seen = np.zeros(n_all, bool)
    seen[np.unique(f["id"])] = True
    keep = np.flatnonzero(seen | (v["tag"] > 0))
    routes, route_ix, rid = [], {}, np.zeros(n_all, np.int32)
    for i in keep:
        r = tuple(int(x) for x in v["routes"][i])
        j = route_ix.get(r)
        if j is None:
            j = route_ix[r] = len(routes)
            routes.append(r)
        rid[i] = j
    r_off = np.zeros(len(routes) + 1, np.uint32)
    r_off[1:] = np.cumsum([len(r) for r in routes])
    r_edges = np.array([e for r in routes for e in r], np.uint16)
    r_cum_off = r_off.astype(np.int64)
    r_cum = np.zeros(len(r_edges), np.float64)
    for j, r in enumerate(routes):
        if r:
            r_cum[r_off[j]:r_off[j + 1]] = np.concatenate([[0.0], np.cumsum(net.length[list(r)])[:-1]])
    r_len = np.array([float(net.length[list(r)].sum()) if r else 0.0 for r in routes], np.float32)
    pack.add("r_off", r_off); pack.add("r_edges", r_edges); pack.add("r_len", r_len)
    # ---- trajectories as 0.5 m steps sampled at the frame times, with error feedback so the position never drifts
    mv = f["lane"] >= 0
    ids, fr, ri, pos, ed, ln = f["id"][mv], fidx[mv], f["ri"][mv], f["pos"][mv], f["edge"][mv], f["lane"][mv]
    row_route = rid[ids]
    s = r_cum[r_cum_off[row_route] + ri] + pos
    order = np.lexsort((fr, ids))
    ids, fr, s, ln = ids[order], fr[order], s[order], ln[order]
    bounds = np.flatnonzero(np.diff(ids)) + 1
    starts = np.concatenate([[0], bounds])
    ends = np.concatenate([bounds, [len(ids)]])
    first = {int(ids[a]): (a, b) for a, b in zip(starts, ends)}
    f0 = np.zeros(len(keep), np.uint16)
    nf = np.zeros(len(keep), np.uint16)
    deltas: list = []
    lanes: list = []
    for n, i in enumerate(keep):
        ab = first.get(int(i))
        if ab is None:
            continue
        a, b = ab
        frs, ss = fr[a:b], s[a:b]
        # a vehicle is on the road for consecutive frames; split defensively if there is a gap
        brk = np.flatnonzero(np.diff(frs) != 1)
        if len(brk):
            b = a + brk[0] + 1
            frs, ss = fr[a:b], s[a:b]
        ll = ln[a:b].astype(np.uint8)
        acc, out = 0.0, np.zeros(len(ss), np.uint8)
        for k, sk in enumerate(ss):
            q = int(np.clip(round((sk - acc) / DELTA_UNIT), 0, 255))
            out[k] = q
            acc += q * DELTA_UNIT
        f0[n], nf[n] = frs[0], len(frs)
        deltas.append(out)
        lanes.append(ll)
    t_off = np.zeros(len(keep) + 1, np.uint32)
    t_off[1:] = np.cumsum(nf)
    pack.add("f0", f0); pack.add("nf", nf); pack.add("t_off", t_off)
    pack.add("deltas", np.concatenate(deltas) if deltas else np.zeros(0, np.uint8))
    pack.add("dlane", np.concatenate(lanes) if lanes else np.zeros(0, np.uint8))
    dep = (v["t_dep"][keep] - warmup).astype(np.float32)
    tin = np.where(v["t_in"][keep] >= 0, v["t_in"][keep] - warmup, -1e9).astype(np.float32)
    tout = np.where(v["t_out"][keep] >= 0, v["t_out"][keep] - warmup, 1e9).astype(np.float32)
    pack.add("v_dep", dep); pack.add("v_in", tin); pack.add("v_out", tout)
    pack.add("v_kind", v["kind"][keep].astype(np.uint8)); pack.add("v_tag", v["tag"][keep].astype(np.uint8)); pack.add("v_route", rid[keep].astype(np.uint16))
    # gate of each event car (for the walk from the gate to the car park)
    return dict(vehicles=int(len(keep)), routes=len(routes), windows=nW), pack


def _walkers(run, st) -> "_Pack":
    """Little crowds: fans walking from their gate to the car park, to a bus bay, to the metro, or off into the streets."""
    su = run.setup
    pack = _Pack()
    rng = np.random.default_rng(5)
    ts, te, gate, kind, aux = [], [], [], [], []
    gx = np.array([[g["x"], g["y"]] for g in st.gates])
    lx = np.array([[l["x"], l["y"]] for l in st.lots])
    # cars: one dot per car walking from the gate to its car park, arriving when it leaves
    if su.cars:
        d = np.hypot(gx[su.gate, 0] - lx[su.lot, 0], gx[su.gate, 1] - lx[su.lot, 1])
        t1 = su.depart - 40.0
        t0 = t1 - np.maximum(d / 1.15, 45.0)
        ts.append(t0); te.append(t1); gate.append(su.gate); kind.append(np.full(su.cars, 2)); aux.append(su.lot)
    # walkers leave on foot; transit riders go to the metro
    n = len(su.walk_out)
    if n:
        thin = rng.random(n) < 0.35                                     # one dot stands for about three people
        w_out, w_gate, w_kind = su.walk_out[thin], su.walk_gate[thin], su.walk_kind[thin]
        dur = np.where(w_kind == 1, 320.0, 260.0)
        ts.append(w_out - dur); te.append(w_out); gate.append(w_gate); kind.append(w_kind); aux.append(rng.integers(0, 255, len(w_out)))
    if su.buses:
        pass
    cat = lambda xs, dt: np.concatenate(xs).astype(dt) if xs else np.zeros(0, dt)
    pack.add("p_ts", cat(ts, np.float32)); pack.add("p_te", cat(te, np.float32)); pack.add("p_gate", cat(gate, np.uint8))
    pack.add("p_kind", cat(kind, np.uint8)); pack.add("p_aux", cat(aux, np.uint8))
    return pack


def build_payload(study: EventStudy, radius: float = 1250.0) -> dict:
    st = study.stadium
    scene_meta, scene_pack, _ = _scene(study, radius)
    seg_ids: dict = {}
    segs: list = []
    plans = {}
    plan_packs = {}
    for k, run in study.runs.items():
        meta, pk = _plan_pack(run, st, seg_ids, segs, radius, run.warmup, study.params["duration"])
        wk = _walkers(run, st)
        plans[k] = dict(id=k, title=PLANS[k]["title"], short=PLANS[k]["short"], blurb=PLANS[k]["blurb"], metrics=run.metrics, series=run.series,
                        modes=run.setup.modes, counts=dict(cars=run.setup.cars, buses=run.setup.buses, walkers=run.setup.walkers, transit=run.setup.transit_riders), **meta)
        plan_packs[k] = (pk.encode(), wk.encode())
    seg_pack = _Pack()
    seg_n = np.array([len(s) // 2 if s.ndim == 1 else len(s) for s in segs], np.uint16)
    seg_pack.add("sn", seg_n)
    seg_pack.add("sxy", np.concatenate([np.asarray(s).ravel() for s in segs]) if segs else np.zeros(0, np.int16))
    return dict(
        stadium=dict(name=st.name, x=st.x, y=st.y, outline=[[round(x - st.x, 1), round(y - st.y, 1)] for x, y in st.outline], capacity=st.capacity,
                     attendance=study.params["attendance"], radius=st.radius,
                     gates=[dict(name=g["name"], x=round(g["x"] - st.x, 1), y=round(g["y"] - st.y, 1), share=g["share"]) for g in st.gates],
                     lots=[dict(name=l["name"], x=round(l["x"] - st.x, 1), y=round(l["y"] - st.y, 1), capacity=l["capacity"],
                                poly=[[round(x - st.x, 1), round(y - st.y, 1)] for x, y in l["poly"]]) for l in st.lots],
                     transit=[dict(name=t["name"], x=round(t["x"] - st.x, 1), y=round(t["y"] - st.y, 1), kind=t["kind"]) for t in st.transit],
                     occupancy=st.occupancy, bus_seats=st.bus_seats, modes=st.modes, source=st.source),
        params=study.params, view=dict(radius=radius), scene=scene_meta, scene_pack=scene_pack.encode(), seg_pack=seg_pack.encode(),
        plans=plans, plan_packs=plan_packs, order=list(study.runs), best=study.best, stress=study.stress, kdt=KDT, win=WIN, delta_unit=DELTA_UNIT,
        city=study.base.name, place_note=study.base.meta.get("source", "Offline demo district (invented)"))


def build_stadium_page(study: EventStudy, path: str | Path, radius: float = 1250.0) -> Path:
    """Write the interactive Stadium Night page as one self-contained HTML file."""
    payload = build_payload(study, radius)
    html = (WEB / "stadium_night.html").read_text(encoding="utf-8")
    parts = {"/*CSS*/": (WEB / "stadium_night.css").read_text(encoding="utf-8"), "/*THREE*/": (WEB / "three.min.js").read_text(encoding="utf-8"),
             "/*APP*/": (WEB / "stadium_night.js").read_text(encoding="utf-8"), "/*PAYLOAD*/": json.dumps(payload, separators=(",", ":"), default=float).replace("</", "<\\/")}
    for k in ("/*CSS*/", "/*PAYLOAD*/", "/*THREE*/", "/*APP*/"):
        a, b = html.split(k, 1)
        html = a + parts[k] + b
    path = Path(path)
    path.write_text(html, encoding="utf-8")
    return path
