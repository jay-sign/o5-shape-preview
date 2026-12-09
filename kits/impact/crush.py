"""Heavy object dropped on a car: elastoplastic structural crush model built from the car's own mesh (numpy, SI units).

The car's real geometry (body panels, glass, interior, chassis metal) is voxelised at ``H`` = 14 cm. Every voxel corner that
touches geometry becomes a mass node, neighbouring nodes are joined by springs. Each spring knows what it is made of:

  * sheet-metal panels      : buckle at a peak load, then crush at a lower plateau, tear when stretched far
  * roof rails and pillars  : stronger tubes, calibrated so the roof meets a FMVSS-216-style roof-crush strength-to-weight ratio
  * floor tub, engine bay   : strong and dense
  * glass                   : brittle, breaks (permanently) at ~1% strain and shows it
  * seats, dash, trim       : soft foam / plastic that compacts

The falling body is a rigid box (6 DOF, real inertia). Tyres are stiff damped springs to the ground. Nothing in the motion is
keyed: gravity, mass and height decide it, and the energy ledger (kinetic, elastic, plastic work) is recorded.

Reduced-order model (about 5,000 nodes), calibrated, not certified crash FEA.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

G = 9.81
H = 0.14                                   # voxel size, metres
YIELD_STRAIN = 0.03                        # elastic strain at yield is capped at 3%: stiffer than that is physical, softer stores too much springback energy
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def resolve_asset(filename: str, project=None) -> Path:
    """Resolve a bundled or user-overridden asset (project ``references/`` first, then ``kits/impact/assets/``)."""
    if project is not None:
        ref = getattr(project, "references_dir", None)
        if ref is not None:
            cand = Path(ref) / filename
            if cand.is_file():
                return cand
    return ASSETS_DIR / filename


# ----------------------------------------------------------------------------------------------------------------------
def build_structure(scan_path: str | Path | None = None, car_mass: float = 1380.0, wheel_mass: float = 28.0, frame_fc: float = 4.0e3, seed: int = 11, project=None, voxel_size: float = H) -> dict:
    resolved = resolve_asset("ferrari_scan.npz", project=project) if scan_path is None else Path(scan_path)
    h = float(voxel_size)
    z = np.load(str(resolved), allow_pickle=True)
    wheels = json.loads(str(z["wheels"]))
    cats = {c: z["v_" + c] for c in ("body", "glass", "skin", "metal", "interior")}
    allv = np.vstack(list(cats.values()))
    origin = allv.min(0) - 0.01
    dims = np.ceil((allv.max(0) - origin) / h).astype(int) + 1
    nd = dims + 1

    def cell_occ(v):
        c = np.floor((v - origin) / h).astype(int)
        o = np.zeros(dims, bool)
        o[c[:, 0], c[:, 1], c[:, 2]] = True
        return o

    def to_nodes(o):
        n = np.zeros(nd, bool)
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    n[dx:dx + dims[0], dy:dy + dims[1], dz:dz + dims[2]] |= o
        return n

    occ = {k: cell_occ(v) for k, v in cats.items()}
    nlab = {k: to_nodes(o) for k, o in occ.items()}
    exists = to_nodes(np.logical_or.reduce(list(occ.values())))
    ijk = np.stack(np.nonzero(exists), 1)
    idx = -np.ones(nd, np.int32)
    idx[exists] = np.arange(len(ijk))
    n = len(ijk)
    P = origin + ijk * h
    lb, lg, ls, lm, li = (nlab[k][exists] for k in ("body", "glass", "skin", "metal", "interior"))
    # --- springs
    pad = np.pad(idx, 1, constant_values=-1)
    A, B = [], []
    for d in (d for d in np.ndindex(3, 3, 3) if d > (1, 1, 1)):
        di, dj, dk = d[0] - 1, d[1] - 1, d[2] - 1
        nb = pad[ijk[:, 0] + 1 + di, ijk[:, 1] + 1 + dj, ijk[:, 2] + 1 + dk]
        ok = nb >= 0
        A.append(np.nonzero(ok)[0]); B.append(nb[ok])
    A, B = np.concatenate(A), np.concatenate(B)
    L0 = np.linalg.norm(P[B] - P[A], axis=1)
    mid = 0.5 * (P[A] + P[B])
    x, y, zz = mid[:, 0], np.abs(mid[:, 1]), mid[:, 2]
    both = lambda a: a[A] & a[B]
    any_ = lambda a: a[A] | a[B]
    body_b, glass_b, int_b, skin_b = both(lb), both(lg), both(li), both(ls)
    met = any_(lm)
    m = len(A)
    k = np.full(m, 4.0e4); fc = np.full(m, 0.25e3); ft = np.full(m, 0.6e3); pk = np.full(m, 1.0); brittle = np.zeros(m, bool)
    cls = np.zeros(m, np.int8)       # 0 air, 1 interior, 2 skin, 3 panel, 4 glass, 5 frame, 6 crumple, 7 tub, 8 engine

    def setc(mask, c, kk, f_c, f_t, peak=1.0, brit=False):
        k[mask], fc[mask], ft[mask], pk[mask], cls[mask] = kk, f_c, f_t, peak, c
        brittle[mask] = brit

    setc(int_b & ~lb[A] & ~lb[B], 1, 8.0e4, 0.8e3, 1.5e3)
    setc(skin_b, 2, 1.5e5, 0.6e3, 1.2e3, 1.2)
    setc(body_b, 3, 3.0e5, 1.2e3, 3.5e3, 1.3)
    setc(glass_b & ~lb[A] & ~lb[B], 4, 8.0e5, 1.3e3, 1.3e3, 1.0, True)
    setc(body_b & (zz > 0.88), 5, 1.0e6, frame_fc, 2.5 * frame_fc, 1.5)                 # roof, header, upper shell
    setc(body_b & (zz > 0.88) & (y > 0.55), 5, 1.0e6, 2.5 * frame_fc, 5 * frame_fc, 1.6)   # side rails and A/B/C pillars
    setc((x > 1.3) & (zz < 0.75) & (body_b | skin_b | met), 6, 6.0e5, 4.0e3, 10e3, 1.3)
    setc((zz < 0.36) & (body_b | int_b | skin_b | met), 7, 4.0e6, 7.0e3, 14e3, 1.2)
    setc((x < -0.55) & (zz < 0.95) & (met | int_b | skin_b | body_b), 8, 3.0e6, 12e3, 20e3, 1.2)
    diag = L0 > 1.2 * h
    fc, ft = np.where(diag, fc * 0.6, fc), np.where(diag, ft * 0.6, ft)
    rng = np.random.default_rng(seed)
    jit = 1 + 0.07 * rng.standard_normal(m)
    fc, ft = fc * jit, ft * jit
    # --- masses
    px, pz = P[:, 0], P[:, 2]
    w = 0.5 * lb + 0.8 * lg + 0.5 * ls + 1.0 * li + 2.0 * lm + 4.0 * (pz < 0.36) + 14.0 * ((px < -0.55) & (pz < 0.95) & (lm | li))
    w = np.maximum(w, 0.3)
    total = car_mass - 4 * wheel_mass
    mass = w * total / w.sum()
    for _ in range(4):                                   # lumped-mass floor (explicit stability), total mass preserved
        low = mass < 0.25
        mass[low] = 0.25
        mass[~low] *= (total - 0.25 * low.sum()) / mass[~low].sum()
    # --- wheels: extra nodes bolted to the floor tub
    wn, wpos, wrad = [], [], []
    for key in ("fl", "fr", "rl", "rr"):
        c = np.array(wheels[key]["centre"])
        tub = np.nonzero(pz < 0.5)[0]
        dd = np.linalg.norm(P[tub] - c, axis=1)
        near = tub[np.argsort(dd)[:8]]
        widx = n + len(wn)
        wn.append(widx); wpos.append(c); wrad.append(wheels[key]["radius"])
        A = np.concatenate([A, np.full(len(near), widx)]); B = np.concatenate([B, near])
        k = np.concatenate([k, np.full(len(near), 2.5e6)]); fc = np.concatenate([fc, np.full(len(near), 40e3)]); ft = np.concatenate([ft, np.full(len(near), 40e3)])
        pk = np.concatenate([pk, np.full(len(near), 1.0)]); brittle = np.concatenate([brittle, np.zeros(len(near), bool)]); cls = np.concatenate([cls, np.full(len(near), 9, np.int8)])
    L_all = np.linalg.norm(np.vstack([P, np.array(wpos)])[B] - np.vstack([P, np.array(wpos)])[A], axis=1)
    k = np.maximum(k, np.maximum(fc * pk, ft * 0.5) / (YIELD_STRAIN * L_all))
    P_all = np.vstack([P, np.array(wpos)])
    m_all = np.concatenate([mass, np.full(4, wheel_mass)])
    L0 = np.linalg.norm(P_all[B] - P_all[A], axis=1)
    return dict(P0=P_all, m=m_all, ia=A.astype(np.int64), ib=B.astype(np.int64), k=k, fc=fc, ft=ft, pk=pk, brittle=brittle, cls=cls, L0=L0,
                n_body=n, wheel_nodes=np.array(wn), wheel_r=np.array(wrad), origin=origin, idx=idx, car_mass=car_mass, H=h)


# ----------------------------------------------------------------------------------------------------------------------
def _rot(a):
    a = np.asarray(a, float)
    th = np.linalg.norm(a)
    if th < 1e-12:
        return np.eye(3)
    k = a / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def euler_rot(yaw=0.0, pitch=0.0, roll=0.0):
    return _rot([0, 0, yaw]) @ _rot([0, pitch, 0]) @ _rot([roll, 0, 0])


class Solver:
    """Explicit time integration of the structure."""

    def __init__(self, car: dict, dt: float | None = None):
        self.car = car
        self.dt = dt or 1e-5
        self.x = car["P0"].copy()
        self.v = np.zeros_like(self.x)
        self.m = car["m"]
        self.L0 = car["L0"]
        self.Lr = self.L0.copy()
        self.alive = np.ones(len(self.L0), bool)
        self.buckled = np.zeros(len(self.L0), bool)
        zeta = np.where(np.isin(car["cls"], (7, 8, 9)), 0.3, 0.15)
        ma, mb = self.m[car["ia"]], self.m[car["ib"]]
        self.mu_red = ma * mb / (ma + mb)
        self.cdamp = 2 * zeta * np.sqrt(car["k"] * self.mu_red)
        self.Fd = np.minimum(3.0 * car["fc"], 1.5e5)
        ia, ib = car["ia"], car["ib"]
        self.struct = np.isin(car["cls"], (2, 3, 5, 6, 7, 8))
        N = len(self.x)
        self.N = N
        self.deg = np.maximum(np.bincount(ia[self.struct], minlength=N) + np.bincount(ib[self.struct], minlength=N), 1)
        self.gl = car["cls"] == 4
        self.gdeg = np.maximum(np.bincount(ia[self.gl], minlength=N) + np.bincount(ib[self.gl], minlength=N), 1)
        ksum = np.bincount(ia, car["k"], N) + np.bincount(ib, car["k"], N)
        self.dt_stable = float(np.min(2.0 / np.sqrt(ksum / self.m)))
        if dt is None:
            self.dt = 0.35 * self.dt_stable
        self.Wp = 0.0
        self.wn = car["wheel_nodes"]
        self.wr = car["wheel_r"]
        self.g = np.array([0, 0, -G])
        self.t = 0.0

    def forces(self):
        c, x, v = self.car, self.x, self.v
        ia, ib, k, fc, ft = c["ia"], c["ib"], c["k"], c["fc"], c["ft"]
        d = x[ib] - x[ia]
        L = np.sqrt((d * d).sum(1))
        nv = d / np.maximum(L, 1e-9)[:, None]
        e = L - self.Lr
        F = k * e
        Lmin = 0.2 * self.L0
        dens = (self.Lr <= Lmin * 1.0001) & (e < 0)
        ycomp = np.where(self.buckled, fc, fc * c["pk"])
        ten = (F > ft) & self.alive
        comp = (F < -ycomp) & ~dens & self.alive
        dLr = np.zeros_like(F)
        dLr[ten] = (F[ten] - ft[ten]) / k[ten]
        dLr[comp] = (F[comp] + fc[comp]) / k[comp]
        self.buckled |= comp
        Fc_ = np.where(ten, ft, np.where(comp, -fc, F))
        Fraw_d = 10.0 * k * e
        over = dens & (Fraw_d < -self.Fd) & self.alive
        dLr[over] = (Fraw_d[over] + self.Fd[over]) / (10.0 * k[over])
        Fc_ = np.where(dens, np.maximum(Fraw_d, -self.Fd), Fc_)
        yfc = np.where(dens, self.Fd, fc)
        vrel = ((v[ib] - v[ia]) * nv).sum(1)
        mu = self.mu_red
        Fdamp = self.cdamp * np.where(dens, 4.0, 1.0) * vrel
        cap = 0.08 * mu * np.abs(vrel) / self.dt                  # a damper may never over-correct the relative velocity within one step
        Fs = Fc_ + np.clip(Fdamp, -cap, cap)
        strain = e / self.L0
        gb = c["brittle"] & self.alive & (np.abs(strain) > 0.011)
        tear = self.alive & ~c["brittle"] & (self.Lr > 1.7 * self.L0)
        self.alive &= ~(gb | tear)
        Fs = np.where(self.alive, Fs, 0.0)
        self.Lr = np.maximum(self.Lr + dLr, 0.03 * self.L0)
        yw = float(np.sum(np.abs(dLr) * np.where(ten, ft, yfc)))
        fs = Fs[:, None] * nv
        f = np.zeros_like(x)
        for a in range(3):
            f[:, a] = np.bincount(ia, fs[:, a], self.N) - np.bincount(ib, fs[:, a], self.N)
        return f, yw

    def ground(self, f):
        x, v, wn = self.x, self.v, self.wn
        pen = np.maximum(0.0, 0.003 - x[:, 2])
        pen[wn] = 0.0
        if pen.any():
            cg = np.minimum(60000.0, 0.4 * self.m / self.dt)
            fn = 3.0e6 * pen - cg * np.minimum(v[:, 2], 0.0) * (pen > 0)
            f[:, 2] += fn
            vt = v[:, :2]
            sp = np.linalg.norm(vt, axis=1) + 1e-9
            f[:, :2] -= 0.5 * fn[:, None] * vt / sp[:, None] * np.tanh(sp / 0.05)[:, None]
        zw = x[wn, 2]
        penw = np.maximum(0.0, self.wr - zw)
        fnw = 3.5e5 * penw + 9000.0 * np.maximum(-v[wn, 2], 0.0) * (penw > 0)
        fnw = fnw + np.where(penw > 0.12, 2.0e6 * (penw - 0.12) + 6.0e4 * np.maximum(-v[wn, 2], 0.0), 0.0)
        f[wn, 2] += fnw
        vtw = v[wn, :2]
        spw = np.linalg.norm(vtw, axis=1) + 1e-9
        f[wn, :2] -= 0.8 * fnw[:, None] * vtw / spw[:, None] * np.tanh(spw / 0.05)[:, None]
        return penw

    def settle(self, T=0.3):
        for _ in range(int(T / self.dt)):
            f, _ = self.forces()
            f += self.m[:, None] * self.g
            self.ground(f)
            f -= 18.0 * self.m[:, None] * self.v
            self.v += f / self.m[:, None] * self.dt
            self.x += self.v * self.dt
        self.Lr = self.L0.copy()
        self.buckled[:] = False
        self.v[:] = 0.0
        self.Wp = 0.0

    def damage(self):
        car = self.car
        ia, ib = car["ia"], car["ib"]
        comp = np.clip((self.L0 - self.Lr) / self.L0, 0, 1)
        ten = np.clip((self.Lr - self.L0) / self.L0, 0, 1)
        ps = np.where(self.struct, comp + ten, 0.0)
        nd = (np.bincount(ia, ps, self.N) + np.bincount(ib, ps, self.N)) / self.deg
        gb = (~self.alive & self.gl).astype(float)
        gd = (np.bincount(ia, gb, self.N) + np.bincount(ib, gb, self.N)) / self.gdeg
        return np.clip(nd * 3.0, 0, 1) + np.clip(gd * 2.0, 0, 1) * (self.gdeg > 1)


def roof_crush_test(car: dict, log=print, plate=(1.0, 0.76), speed=0.5, depth=0.20):
    """Quasi-static roof-crush test (FMVSS 216 style): a rigid plate presses the roof down. Returns (curve, strength/weight)."""
    s = Solver(car)
    s.settle(0.25)
    nb = car["n_body"]
    roof = s.x[:nb]
    top = roof[:, 2].max()
    tp = roof[roof[:, 2] > top - 0.12]
    cx, cy = float(tp[:, 0].mean()), float(tp[:, 1].mean())
    hx, hy = plate[0] / 2, plate[1] / 2
    W = car["car_mass"] * G
    out = []
    steps = int(depth / speed / s.dt)
    for i in range(steps):
        zp = top + 0.001 - speed * i * s.dt
        f, _ = s.forces()
        f += s.m[:, None] * s.g
        s.ground(f)
        f -= 6.0 * s.m[:, None] * s.v
        body = s.x[:nb]
        inside = (np.abs(body[:, 0] - cx) < hx) & (np.abs(body[:, 1] - cy) < hy) & (body[:, 2] > zp)
        Fp = 0.0
        if inside.any():
            ids = np.nonzero(inside)[0]
            pen = body[ids, 2] - zp
            fn = np.minimum(-(4.0e6 * pen + 3.0e4 * (s.v[ids, 2] + speed)), 0.0)
            f[ids, 2] += fn
            Fp = float(-fn.sum())
        s.v += f / s.m[:, None] * s.dt
        s.x += s.v * s.dt
        s.t += s.dt
        out.append(Fp)
    out = np.array(out)
    win = int(0.01 / s.dt)                                # average over 10 ms: contact on a crumpling roof is intermittent
    nwin = len(out) // win
    force = out[:nwin * win].reshape(nwin, win).mean(axis=1)
    arr = np.stack([speed * (np.arange(nwin) + 0.5) * win * s.dt, force], axis=1)
    peak = float(arr[arr[:, 0] <= 0.127, 1].max())
    log(f"roof-crush test: peak force within 127 mm = {peak / 1e3:.1f} kN = {peak / W:.2f} x vehicle weight ({W / 1e3:.1f} kN)")
    return arr, peak / W


# ----------------------------------------------------------------------------------------------------------------------
def simulate(car: dict, drop_height: float = 8.0, block_mass: float = 2600.0, block_size=(1.2, 1.0, 0.9), block_xy=None,
             yaw_deg=12.0, pitch_deg=4.0, roll_deg=-3.0, t_end: float = 0.9, dt: float | None = None, record_dt: float = 1.0e-3, log=print, settle_s: float = 0.3):
    s = Solver(car, dt)
    dt = s.dt
    log(f"time step {dt * 1e6:.1f} us (stability limit {s.dt_stable * 1e6:.1f} us)")
    if settle_s > 0:
        s.settle(settle_s)
    x, v, m = s.x, s.v, s.m
    nb = car["n_body"]
    roof_pts = x[:nb][x[:nb, 2] > x[:nb, 2].max() - 0.1]
    if block_xy is None:
        block_xy = (float(roof_pts[:, 0].mean()) + 0.05, float(roof_pts[:, 1].mean()))
    hx, hy, hz = np.array(block_size) / 2
    hext = np.array([hx, hy, hz])
    R = euler_rot(np.radians(yaw_deg), np.radians(pitch_deg), np.radians(roll_deg))
    corners = np.array([[sx * hx, sy * hy, sz * hz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    roof_top = float(x[:nb, 2].max())
    low = (corners @ R.T)[:, 2].min()
    gap = 0.10
    c0 = np.array([block_xy[0], block_xy[1], roof_top + gap - low])
    t_fall = float(np.sqrt(2 * (drop_height - gap) / G))
    vb = np.array([0.0, 0.0, -G * t_fall])
    c = c0.copy()
    w = np.zeros(3)
    Ib = block_mass / 12.0 * np.diag([block_size[1] ** 2 + block_size[2] ** 2, block_size[0] ** 2 + block_size[2] ** 2, block_size[0] ** 2 + block_size[1] ** 2])
    Ibinv = np.linalg.inv(Ib)
    v_imp = float(abs(vb[2]))
    ke0 = 0.5 * block_mass * v_imp ** 2
    log(f"block {block_mass:.0f} kg from {drop_height:.1f} m: v = {v_imp:.2f} m/s ({v_imp * 3.6:.0f} km/h), KE = {ke0 / 1e3:.1f} kJ")
    k_c, c_c, mu_c = 2.0e7, 14000.0, 0.4
    steps = int(t_end / dt)
    every = int(round(record_dt / dt))
    rec = {k_: [] for k_ in ("t", "x", "bc", "bR", "pen", "dmg", "en", "Fc", "gb", "elc")}
    peak_F = peak_a = 0.0
    for step in range(steps):
        f, yw = s.forces()
        s.Wp += yw
        f += m[:, None] * s.g
        penw = s.ground(f)
        f -= 0.6 * m[:, None] * v
        fb = np.array([0.0, 0.0, -G * block_mass])
        tb = np.zeros(3)
        q = (x[:nb] - c) @ R
        ext = hext + 0.015
        inside = (np.abs(q) < ext).all(axis=1)
        Fc_tot = 0.0
        if inside.any():
            ids = np.nonzero(inside)[0]
            qi = q[ids]
            dp = ext - np.abs(qi)
            dp[qi[:, 2] > 0, 2] = 1e3                      # the block sits on top of the car: never push a node out through the block's top face
            ax = dp.argmin(axis=1)
            r_ = np.arange(len(ids))
            depth = dp[r_, ax]
            nl = np.zeros_like(qi)
            nl[r_, ax] = np.sign(qi[r_, ax] + 1e-12)
            nw = nl @ R.T
            pn = x[ids]
            vrel = v[ids] - (vb + np.cross(w, pn - c))
            vn = (vrel * nw).sum(1)
            cdn = np.minimum(c_c, 0.4 * m[ids] / dt)
            fn = np.maximum(k_c * depth - cdn * np.minimum(vn, 0.0), 0.0)
            fnode = fn[:, None] * nw
            vt = vrel - vn[:, None] * nw
            spt = np.linalg.norm(vt, axis=1) + 1e-9
            fnode -= (mu_c * fn / spt * np.tanh(spt / 0.05))[:, None] * vt
            f[ids] += fnode
            fb -= fnode.sum(0)
            tb -= np.cross(pn - c, fnode).sum(0)
            Fc_tot = float(fn.sum())
        wc = c + corners @ R.T
        wv = vb + np.cross(w, wc - c)
        penc = np.maximum(0.0, 0.003 - wc[:, 2])
        if penc.any():
            fn = np.maximum(4.0e6 * penc - 1.5e5 * np.minimum(wv[:, 2], 0.0), 0.0)
            fcn = np.zeros_like(wc)
            fcn[:, 2] = fn
            vt = wv[:, :2]
            spt = np.linalg.norm(vt, axis=1) + 1e-9
            fcn[:, :2] = -(0.55 * fn / spt * np.tanh(spt / 0.05))[:, None] * vt
            fb += fcn.sum(0)
            tb += np.cross(wc - c, fcn).sum(0)
        v += f / m[:, None] * dt
        x += v * dt
        vb = vb + fb / block_mass * dt
        Iw = R @ Ib @ R.T
        w = w + (R @ Ibinv @ R.T) @ (tb - np.cross(w, Iw @ w)) * dt
        c = c + vb * dt
        R = _rot(w * dt) @ R
        if step % 50 == 0:
            u, _, vt_ = np.linalg.svd(R)
            R = u @ vt_
        s.t += dt
        peak_F = max(peak_F, Fc_tot)
        if Fc_tot > 0:
            peak_a = max(peak_a, Fc_tot / block_mass / G)
        if step % every == 0:
            ke_b = 0.5 * block_mass * float(vb @ vb) + 0.5 * float(w @ Iw @ w)
            ke_n = 0.5 * float((m * (v * v).sum(1)).sum())
            dd = x[car["ib"]] - x[car["ia"]]
            Ln = np.sqrt((dd * dd).sum(1))
            el = float(0.5 * (car["k"] * np.where(s.alive, Ln - s.Lr, 0.0) ** 2).sum())
            ec = np.bincount(car["cls"], 0.5 * car["k"] * np.where(s.alive, Ln - s.Lr, 0.0) ** 2, minlength=10)
            pw = penw.astype(float)
            tire_e = float((0.5 * 3.5e5 * np.minimum(pw, 0.12) ** 2 + np.where(pw > 0.12, 0.5 * 3.5e5 * 0.12 ** 2 + 1.0e6 * (pw - 0.12) ** 2, 0)).sum())
            rec["elc"].append(np.append(ec, tire_e))
            rec["t"].append(s.t); rec["x"].append(x.astype(np.float32).copy()); rec["bc"].append(c.copy()); rec["bR"].append(R.copy())
            rec["pen"].append(penw.astype(np.float32)); rec["dmg"].append(s.damage().astype(np.float16))
            rec["en"].append([ke_b, ke_n, block_mass * G * (c[2] - c0[2]), el, s.Wp]); rec["Fc"].append(Fc_tot)
            rec["gb"].append(float((~s.alive & s.gl).sum() / max(1, s.gl.sum())))
    out = {k_: np.array(v_) for k_, v_ in rec.items()}
    en = out["en"]
    roofz = out["x"][:, :nb, 2].max(axis=1)
    t0 = out["t"][0]
    out["t"] = out["t"] - t0                                   # time since the sim began = first contact
    meta = dict(drop_height=drop_height, block_mass=block_mass, block_size=list(block_size), car_mass=car["car_mass"], v_impact=v_imp, t_fall=t_fall,
                ke_impact_kj=ke0 / 1e3, c0=c0.tolist(), peak_contact_kn=peak_F / 1e3, peak_block_g=peak_a, plastic_work_kj=float(en[-1, 4]) / 1e3,
                roof_top_before_m=roof_top, roof_top_after_m=float(roofz[-1]), roof_top_min_m=float(roofz.min()), glass_broken_fraction=float(out["gb"][-1]),
                t_end=float(out["t"][-1]))
    log(f"peak contact force {peak_F / 1e3:.0f} kN ({peak_a:.1f} g), plastic work {en[-1, 4] / 1e3:.1f} kJ ({100 * en[-1, 4] / ke0:.0f}% of impact KE), "
        f"roof top {roof_top:.2f} m -> {roofz[-1]:.2f} m, glass broken {100 * out['gb'][-1]:.0f}%")
    return out, meta


def save(out, meta, car, path):
    np.savez_compressed(path, t=out["t"], nodes=out["x"], block_c=out["bc"], block_R=out["bR"], tire_pen=out["pen"], dmg=out["dmg"], energy=out["en"],
                        contact_force=out["Fc"], glass_broken=out["gb"], el_by_class=out["elc"], P0=car["P0"], origin=car["origin"], idx=car["idx"], H=car.get("H", H),
                        wheel_nodes=car["wheel_nodes"], n_body=car["n_body"], meta=json.dumps(meta))


def run_structural_crush(drop_height: float = 8.0, block_mass: float = 2600.0, t_end: float = 0.45,
                         car_mass: float = 1380.0, roof_check: bool = True, project=None, log=print,
                         voxel_size: float = H, settle_s: float = 0.3) -> dict:
    """High-level entry: build structural lattice from scanned vehicle, run drop crush + optional FMVSS-216 roof check."""
    car = build_structure(car_mass=car_mass, project=project, voxel_size=voxel_size)
    ratio = None
    if roof_check:
        _, ratio = roof_crush_test(car, log=log)
    out, meta = simulate(car, drop_height=drop_height, block_mass=block_mass, t_end=t_end, log=log, settle_s=settle_s)
    if ratio is not None:
        meta["roof_strength_to_weight"] = float(ratio)
    meta["crush_m"] = float(max(0.0, float(meta["roof_top_before_m"]) - float(meta["roof_top_min_m"])))
    return {"car": car, "out": out, "meta": meta}
