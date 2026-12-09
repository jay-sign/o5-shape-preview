"""Soft-body slime: genome, hard course, and the C simulator (ctypes)."""
from __future__ import annotations

import ctypes
import math
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
GX, GY, GZ, GH = 8, 5, 4, 3          # lattice, GH = independent half of the width (mirrored)
PN = 64
FREQS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0]
SPECIES_NAMES = ["Amoeba", "Worm", "Sheet", "Tower", "Starfish"]

PHYS = dict(DT=0.0015, STEPS=90000, REC=44, AMP=0.30, FREQ=2.0, S=0.1, M=0.02, K=400.0, C=0.8, G=9.81, RAD=0.045, KG=4000.0, CG=4.0, MU=2.0,
            KF=60.0, YW=0.55, KY=2000.0, PN=PN, X0=0.45, Z0=-1.2, RES=0.01, NX=0, NZ=0, FINISH=24.0, STUCK=8000, STUCKD=0.04, DRAG=0.6, KBONE=4.0, KMUS=1.4, SX0=0.0)
PKEYS = ["DT", "STEPS", "REC", "AMP", "FREQ", "S", "M", "K", "C", "G", "RAD", "KG", "CG", "MU", "KF", "YW", "KY", "PN", "X0", "Z0", "RES", "NX", "NZ", "FINISH", "STUCK",
         "STUCKD", "DRAG", "KBONE", "KMUS", "SX0"]
TABLE = [round(math.sin(2 * math.pi * i / PN), 6) for i in range(PN)]
_LIB_EXT = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")


def _lib():
    """Compile or load the native C library if possible; return None to trigger the pure-NumPy fallback."""
    so = HERE / f"slime_core{_LIB_EXT}"
    src = HERE / "slime_core.c"
    if (not so.exists() or (src.exists() and so.stat().st_mtime < src.stat().st_mtime)) and src.exists():
        compiler = shutil.which("gcc") or shutil.which("cc")
        if not compiler:
            return None
        cmd = [compiler, "-O2", "-ffp-contract=off", "-fno-fast-math", "-shared"]
        if sys.platform != "win32":
            cmd.append("-fPIC")
        cmd.extend(["-o", str(so), str(src)])
        if sys.platform != "win32":
            cmd.append("-lm")
        try:
            subprocess.check_call(cmd)
        except Exception:
            if not so.exists():
                return None
    if not so.exists():
        return None
    try:
        lib = ctypes.CDLL(str(so))
        dp, ip, sp = ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_short)
        lib.simulate.argtypes = [ip, ip, ctypes.c_int, ctypes.c_int, ctypes.c_int, dp, dp, sp, dp, ctypes.c_int, dp]
        lib.simulate.restype = ctypes.c_int
        return lib
    except Exception:
        return None


_LIB = False   # False = unresolved; None = unavailable (use pure-NumPy fallback)


# ------------------------------------------------------------------------------------------------ the course
@dataclass
class Course:
    length: float
    dx: float
    h: np.ndarray
    zones: list
    finish: float
    sdf: np.ndarray = field(default=None, repr=False)
    nx: int = 0
    nz: int = 0


def make_course(seed: int = 3, scale: float = 1.0, climb: float = 0.4, climb_len: float = 2.6) -> Course:
    """Eight obstacles, each about the size of the creature or bigger. ``scale`` multiplies every height."""
    rng = np.random.default_rng(seed)
    dx, L = 0.01, 26.0
    x = np.arange(0.0, L + dx / 2, dx)
    h = np.zeros_like(x)
    sc = scale

    def seg(a, b):
        return (x >= a) & (x < b)

    def sm(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    zones = [("Meadow", 0.0, 2.5), ("Ripples", 2.5, 5.5), ("Stairs", 5.5, 9.0), ("Trench", 9.0, 11.5), ("Rubble", 11.5, 15.0), ("Climb", 15.0, 18.5),
             ("Ridges", 18.5, 21.0), ("Cliff", 21.0, 23.0), ("Finish", 23.0, 26.0)]
    m = seg(2.5, 5.5)
    h[m] += (0.06 * sc * np.sin((x - 2.5) * 2 * math.pi / 0.75) * sm((x - 2.5) / 0.6))[m]
    base = np.zeros_like(x)
    for k in range(4):
        base = np.where(x >= 5.7 + 0.7 * k, 0.09 * sc * (k + 1), base)
    h = np.where(x >= 5.5, base, h)                                   # the plateau after the stairs stays at 0.48
    top = 0.36 * sc
    h = np.where(x >= 8.5, top, h)
    gap = (x >= 9.6) & (x < 10.25)
    h = np.where(gap, top - 0.25 * sc, h)                             # a trench: a fall is recoverable
    cells = np.floor((x - 11.5) / 0.25).astype(int)
    blocks = rng.uniform(0.0, 0.16 * sc, size=int(3.6 / 0.25) + 2)
    h = np.where(seg(11.5, 15.0), top + blocks[np.clip(cells, 0, len(blocks) - 1)], h)
    h = np.where(seg(15.0, 18.5), top + climb * sc * sm((x - 15.0) / climb_len), h)
    top2 = top + climb * sc
    ridge = 0.5 * (1 - np.cos(2 * math.pi * (x - 18.5) / 0.7)) * 0.10 * sc * sm((x - 18.5) / 0.5) * (1 - sm((x - 20.6) / 0.4))
    h = np.where(seg(18.5, 21.0), top2 + ridge, h)
    drop = np.where(x < 21.0, top2, np.where(x < 21.65, top2, np.where(x < 22.3, top2 * 0.66, np.where(x < 22.95, top2 * 0.33, 0.0))))
    h = np.where(seg(21.0, 23.0), drop, h)
    h = np.where(x >= 23.0, 0.0, h)
    return Course(length=L, dx=dx, h=h, zones=zones, finish=PHYS["FINISH"])


def build_sdf(c: Course):
    p = PHYS
    res = p["RES"]
    xs = np.arange(-0.0, c.length + 1.5, res)
    zs = np.arange(p["Z0"], 2.4, res)
    hh = np.interp(xs, np.arange(len(c.h)) * c.dx, c.h)
    solid = zs[None, :] <= hh[:, None]
    solid[xs < 0.06, :] = True                       # a wall behind the start
    solid[:, zs < -1.1] = True
    out = ndimage.distance_transform_edt(~solid) * res
    ins = ndimage.distance_transform_edt(solid) * res
    d = np.where(solid, -ins, out)
    q = np.clip(np.round(d / 0.0005), -2000, 2000).astype(np.int16)
    c.sdf, c.nx, c.nz = np.ascontiguousarray(q), len(xs), len(zs)
    return c


def phys_array(c: Course, **over) -> np.ndarray:
    p = dict(PHYS)
    p.update(over)
    p["NX"], p["NZ"] = c.nx, c.nz
    return np.array([float(p[k]) for k in PKEYS])


# ------------------------------------------------------------------------------------------------ genome
def expand(g: dict):
    """half-width arrays (GX,GH,GZ) -> full (GX,GY,GZ) mirrored about the middle."""
    t = np.zeros((GX, GY, GZ), np.int32)
    ph = np.zeros((GX, GY, GZ), np.int32)
    for j in range(GY):
        h = min(j, GY - 1 - j)
        t[:, j, :] = g["t"][:, h, :]
        ph[:, j, :] = g["ph"][:, h, :]
    return t, ph


def clean(g: dict) -> dict:
    t, _ = expand(g)
    lab, n = ndimage.label(t > 0, structure=np.ones((3, 3, 3)))
    if n > 1:
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        keep = 1 + int(np.argmax(sizes))
        for h in range(GH):
            j = GY - 1 - h if False else h
        mask = lab == keep
        g["t"] = np.where(mask[:, : GH, :], g["t"], 0).astype(np.int32)
    return g


def n_cells(g):
    t, _ = expand(g)
    return int((t > 0).sum())


def random_genome(rng: np.random.Generator, size=None) -> dict:
    t = np.zeros((GX, GH, GZ), np.int32)
    size = size or int(rng.integers(14, 40))
    cur = [(int(rng.integers(1, GX - 1)), GH - 1, int(rng.integers(0, 2)))]
    t[cur[0]] = 1
    while int((t > 0).sum()) < size:
        a, b, c = cur[int(rng.integers(len(cur)))]
        d = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)][int(rng.integers(6))]
        a2, b2, c2 = a + d[0], b + d[1], c + d[2]
        if 0 <= a2 < GX and 0 <= b2 < GH and 0 <= c2 < GZ:
            t[a2, b2, c2] = 1
            cur.append((a2, b2, c2))
    occ = t > 0
    kinds = rng.choice([1, 2, 3, 3], size=t.shape)
    t = np.where(occ, kinds, 0).astype(np.int32)
    ph = rng.integers(0, PN, size=t.shape).astype(np.int32)
    g = dict(t=t, ph=ph, freq=int(rng.integers(len(FREQS))), amp=float(rng.uniform(0.18, 0.38)))
    return g


def species_of(g: dict) -> int:
    t, _ = expand(g)
    occ = t > 0
    if not occ.any():
        return 0
    xs, ys, zs = np.where(occ)
    dx, dy, dz = np.ptp(xs) + 1, np.ptp(ys) + 1, np.ptp(zs) + 1
    fill = occ.sum() / (dx * dy * dz)
    if fill < 0.42:
        return 4
    if dx >= 6 and dz <= 2:
        return 1
    if dz <= 2 and dy >= 3:
        return 2
    if dz >= 4 and dx <= 5:
        return 3
    return 0


def copy_g(g):
    return dict(t=g["t"].copy(), ph=g["ph"].copy(), freq=g["freq"], amp=g["amp"])


def mutate(g: dict, rng: np.random.Generator, strength: float = 1.0) -> dict:
    n = copy_g(g)
    t, ph = n["t"], n["ph"]
    k = max(1, int(rng.poisson(1.5 * strength)))
    for _ in range(k):
        r = rng.random()
        if r < 0.28:                                     # grow or shrink at the surface
            a, b, c = int(rng.integers(GX)), int(rng.integers(GH)), int(rng.integers(GZ))
            if t[a, b, c] == 0:
                nb = sum(1 for d in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
                         if 0 <= a + d[0] < GX and 0 <= b + d[1] < GH and 0 <= c + d[2] < GZ and t[a + d[0], b + d[1], c + d[2]] > 0)
                if nb:
                    t[a, b, c] = int(rng.choice([1, 2, 3, 3]))
                    ph[a, b, c] = int(rng.integers(PN))
            else:
                t[a, b, c] = 0
        elif r < 0.50:                                   # change what a cell is
            idx = np.argwhere(t > 0)
            if len(idx):
                a, b, c = idx[int(rng.integers(len(idx)))]
                t[a, b, c] = int(rng.choice([1, 2, 3]))
        elif r < 0.72:                                   # nudge phases
            m = rng.random(t.shape) < 0.25
            ph[m] = (ph[m] + rng.integers(-8, 9, size=int(m.sum()))) % PN
        elif r < 0.86:                                   # a travelling wave through the body
            gxp, gzp, gyp = int(rng.integers(-9, 10)), int(rng.integers(-5, 6)), int(rng.integers(-4, 5))
            base = int(rng.integers(PN))
            ii, jj, kk = np.meshgrid(np.arange(GX), np.arange(GH), np.arange(GZ), indexing="ij")
            w = (base + gxp * ii + gyp * jj + gzp * kk) % PN
            m = (t == 3)
            ph[m] = w[m]
        elif r < 0.93:
            n["freq"] = int(np.clip(n["freq"] + rng.choice([-1, 1]), 0, len(FREQS) - 1))
        else:
            n["amp"] = float(np.clip(n["amp"] + rng.normal(0, 0.05), 0.12, 0.42))
    n = clean(n)
    if n_cells(n) < 10 or (n["t"] == 3).sum() < 2:
        return random_genome(rng)
    return n


def crossover(a: dict, b: dict, rng: np.random.Generator) -> dict:
    n = copy_g(a)
    cut = int(rng.integers(2, GX - 1))
    n["t"][cut:] = b["t"][cut:]
    n["ph"][cut:] = b["ph"][cut:]
    if rng.random() < 0.5:
        n["freq"], n["amp"] = b["freq"], b["amp"]
    n = clean(n)
    return n if n_cells(n) >= 10 and (n["t"] == 3).sum() >= 2 else copy_g(a)


def _simulate_numpy(t: np.ndarray, ph: np.ndarray, P: np.ndarray, tab: np.ndarray, sdf: np.ndarray, maxf: int, record: bool) -> dict:
    """Pure-NumPy vectorized fallback matching slime_core.c when no C shared library or compiler is available."""
    pn = int(P[17])
    dt, steps, rec = float(P[0]), int(P[1]), int(P[2])
    AMP, FREQ, S, m, K, C, g, rad = float(P[3]), float(P[4]), float(P[5]), float(P[6]), float(P[7]), float(P[8]), float(P[9]), float(P[10])
    KG, CG, MU, KF, YW, KY = float(P[11]), float(P[12]), float(P[13]), float(P[14]), float(P[15]), float(P[16])
    x0, Z0, RES, NX, NZ = float(P[18]), float(P[19]), float(P[20]), int(P[21]), int(P[22])
    finishX, stuckN, stuckD, DRAG, KBONE, KMUS, SX0 = float(P[23]), int(P[24]), float(P[25]), float(P[26]), float(P[27]), float(P[28]), float(P[29])
    idx = np.full((GX, GY, GZ), -1, np.int32)
    occ = t > 0
    np_count = int(occ.sum())
    if np_count == 0:
        return dict(fitness=0.0, progress=0.0, finished=False, time=0.0, np=0, ok=False)
    coords = np.argwhere(occ)
    idx[occ] = np.arange(np_count, dtype=np.int32)
    pos = np.column_stack([coords[:, 0] * S, (coords[:, 1] - (GY - 1) * 0.5) * S, coords[:, 2] * S]).astype(np.float64)
    vel = np.zeros_like(pos)
    ty = t[occ].astype(np.int32)
    php = ph[occ].astype(np.int32)
    pos[:, 0] += x0 - pos[:, 0].min()
    pos[:, 2] += rad + 0.004 - pos[:, 2].min()
    cs0 = float(pos[:, 0].mean())

    kf_map = np.array([0.0, 1.0, KBONE, KMUS], dtype=np.float64)
    sa_l, sb_l, sk_l, sl_l = [], [], [], []
    for p_id, (i, j, k) in enumerate(coords):
        for di in range(-1, 2):
            for dj in range(-1, 2):
                for dk in range(-1, 2):
                    if di < 0 or (di == 0 and (dj < 0 or (dj == 0 and dk <= 0))):
                        continue
                    a, b, d = i + di, j + dj, k + dk
                    if 0 <= a < GX and 0 <= b < GY and 0 <= d < GZ:
                        q_id = int(idx[a, b, d])
                        if q_id >= 0:
                            l2 = float(di * di + dj * dj + dk * dk)
                            sa_l.append(p_id); sb_l.append(q_id); sl_l.append(S * math.sqrt(l2))
                            sk_l.append(K * 0.5 * (kf_map[ty[p_id]] + kf_map[ty[q_id]]) / (3.0 if l2 > 2.5 else (2.0 if l2 > 1.5 else 1.0)))
    sa = np.array(sa_l, np.int32); sb = np.array(sb_l, np.int32); sk = np.array(sk_l); sl = np.array(sl_l)
    is_mus = ty == 3
    mus_idx = np.flatnonzero(is_mus)
    sdf2 = sdf.reshape(NX, NZ).astype(np.float64)

    best, mark, laststep, frames = -1e30, -1e30, 0, 0
    finished, ok, tend = False, True, 0.0
    out_list = [] if record else None
    s_done = 0
    for s in range(steps):
        ph0 = int(math.floor(s * dt * FREQ * pn))
        act = np.zeros(np_count, dtype=np.float64)
        if len(mus_idx):
            act[mus_idx] = tab[(php[mus_idx] + ph0) % pn]
        f = np.zeros_like(pos)
        f[:, 2] = -m * g
        if len(sa):
            dvec = pos[sb] - pos[sa]
            dist = np.sqrt((dvec * dvec).sum(axis=1))
            valid = dist >= 1e-12
            if valid.any():
                uv = np.zeros_like(dvec)
                uv[valid] = dvec[valid] / dist[valid, None]
                rest = sl * (1.0 + AMP * 0.5 * (act[sa] + act[sb]))
                rv = ((vel[sb] - vel[sa]) * uv).sum(axis=1)
                F = sk * (dist - rest) + C * rv
                F[~valid] = 0.0
                fvec = F[:, None] * uv
                np.add.at(f, sa, fvec)
                np.add.at(f, sb, -fvec)
        fx = (pos[:, 0] - SX0) / RES
        fz = (pos[:, 2] - Z0) / RES
        in_sdf = (fx >= 0) & (fz >= 0) & (fx < NX - 1) & (fz < NZ - 1)
        if in_sdf.any():
            pidx = np.flatnonzero(in_sdf)
            ix = np.floor(fx[pidx]).astype(np.int32)
            iz = np.floor(fz[pidx]).astype(np.int32)
            tx = fx[pidx] - ix
            tz = fz[pidx] - iz
            d00 = sdf2[ix, iz]; d01 = sdf2[ix, iz + 1]; d10 = sdf2[ix + 1, iz]; d11 = sdf2[ix + 1, iz + 1]
            dval = ((d00 * (1 - tz) + d01 * tz) * (1 - tx) + (d10 * (1 - tz) + d11 * tz) * tx) * 0.0005
            pen = rad - dval
            hit = pen > 0
            if hit.any():
                hp = pidx[hit]
                gx = ((d10[hit] * (1 - tz[hit]) + d11[hit] * tz[hit]) - (d00[hit] * (1 - tz[hit]) + d01[hit] * tz[hit])) * 0.0005 / RES
                gz = ((d01[hit] * (1 - tx[hit]) + d11[hit] * tx[hit]) - (d00[hit] * (1 - tx[hit]) + d10[hit] * tx[hit])) * 0.0005 / RES
                gl = np.sqrt(gx * gx + gz * gz)
                nx = np.where(gl < 1e-9, 0.0, gx / np.maximum(gl, 1e-12))
                nz = np.where(gl < 1e-9, 1.0, gz / np.maximum(gl, 1e-12))
                vn = vel[hp, 0] * nx + vel[hp, 2] * nz
                Fn = np.maximum(0.0, KG * pen[hit] - CG * vn)
                f[hp, 0] += Fn * nx; f[hp, 2] += Fn * nz
                tvx = vel[hp, 0] - vn * nx; tvz = vel[hp, 2] - vn * nz
                sx = -KF * tvx; sy = -KF * vel[hp, 1]; sz = -KF * tvz
                sm = np.sqrt(sx * sx + sy * sy + sz * sz)
                lim = MU * Fn
                scale = np.where((sm > lim) & (sm > 0), lim / np.maximum(sm, 1e-12), 1.0)
                f[hp, 0] += sx * scale; f[hp, 1] += sy * scale; f[hp, 2] += sz * scale
        ay = np.abs(pos[:, 1])
        wmask = ay > YW
        if wmask.any():
            f[wmask, 1] += np.where(pos[wmask, 1] < 0, 1.0, -1.0) * (KY * (ay[wmask] - YW))
        vel = (vel + (f / m) * dt) * (1.0 - DRAG * dt)
        pos = pos + vel * dt
        cx = float(pos[:, 0].mean()); cz = float(pos[:, 2].mean())
        if not (math.isfinite(cx) and math.isfinite(cz)) or cx > 1e4 or cx < -1e4:
            ok = False; s_done = s; break
        if cx > best: best = cx
        if cx > mark + stuckD: mark = cx; laststep = s
        if record and frames < maxf and s % rec == 0:
            out_list.append(pos.copy()); frames += 1
        if best >= finishX:
            finished = True; s_done = s + 1; break
        if s - laststep > stuckN or cz < -3.0:
            s_done = s + 1; break
        s_done = s + 1
    tend = float(s_done) * dt
    prog = best - cs0
    fit = prog if ok else 0.0
    if finished:
        fit += 4.0 + max(0.0, (steps * dt - tend)) * 0.1
    r = dict(fitness=fit, progress=prog, finished=finished, time=tend, np=np_count, ok=ok)
    if record and frames:
        r["rec"] = np.stack(out_list, axis=0)
    return r


# ------------------------------------------------------------------------------------------------ simulation
def simulate(g: dict, c: Course, record: bool = False, **over) -> dict:
    global _LIB
    if _LIB is False:
        _LIB = _lib()
    t, ph = expand(g)
    t = np.ascontiguousarray(t, np.int32)
    ph = np.ascontiguousarray(ph, np.int32)
    P = phys_array(c, FREQ=FREQS[g["freq"]], AMP=g["amp"], **over)
    tab = np.array(TABLE)
    maxf = int(P[1] / P[2]) + 2 if record else 1
    if _LIB is None:
        return _simulate_numpy(t, ph, P, tab, c.sdf, maxf, record)
    np_max = GX * GY * GZ
    out = np.zeros(maxf * np_max * 3 if record else 3 * np_max)
    res = np.zeros(10)
    dp, ip, sp = ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_short)
    _LIB.simulate(t.ctypes.data_as(ip), ph.ctypes.data_as(ip), GX, GY, GZ, P.ctypes.data_as(dp), tab.ctypes.data_as(dp), c.sdf.ctypes.data_as(sp),
                  out.ctypes.data_as(dp), maxf if record else 0, res.ctypes.data_as(dp))
    best, tend, fin, frames = float(res[0]), float(res[1]), bool(res[2]), int(res[3])
    prog = best - float(res[8])
    fit = prog if res[6] else 0.0
    if fin:
        fit += 4.0 + max(0.0, (P[1] * P[0] - tend)) * 0.1
    r = dict(fitness=fit, progress=prog, finished=fin, time=tend, np=int(res[4]), ok=bool(res[6]))
    if record and frames:
        r["rec"] = out[: frames * int(res[4]) * 3].reshape(frames, int(res[4]), 3).copy()
    return r
