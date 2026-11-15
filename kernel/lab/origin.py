"""Origin of life -> multicellularity: two linked, honest toy models (numpy/scipy only).

Part 1 - ``raf_sweep``: Kauffman's autocatalytic-set model. A soup of short binary polymers reacts by ligation and
cleavage; each molecule catalyses each reaction with probability ``p``. Above a critical ``p`` a self-sustaining
reflexively-autocatalytic-food-generated (RAF) set appears abruptly - a phase transition, the textbook picture of how
chemistry can "catch fire" into a self-maintaining network (Hordijk & Steel's RAF algorithm).

Part 2 - ``simulate``: an agent-based world fed by hydrothermal vents. It starts at the *protocell* level (cells
with a membrane that feed, divide and mutate); it does not model abiogenesis chemistry itself - that is what Part 1
is for. Two heritable genes evolve:

* ``a`` - adhesion: probability a daughter cell stays bonded to its parent (costs a little energy).
* ``s`` - soma programme: probability a *bonded* daughter differentiates into a non-dividing "soma" cell that
  swims (collective flagella) instead of reproducing; unbonded daughters are always germ cells.

Optional grazers that can only swallow groups up to a gape limit let you test the classic hypothesis that
predation drives the transition to multicellularity (Boraas et al.), against an otherwise identical world without
predators. Nothing is hard-coded to produce clusters: whether adhesion or division of labour evolves is measured.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from itertools import product

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


# ====================================================================== Part 1: autocatalytic sets
class ChemistryNetwork:
    """All binary strings up to ``n_max`` with ligation / cleavage reactions and a food set (strings up to ``food_max``)."""

    def __init__(self, n_max: int = 7, food_max: int = 2):
        self.n_max = n_max
        self.mols = ["".join(b) for L in range(1, n_max + 1) for b in product("01", repeat=L)]
        self.index = {m: i for i, m in enumerate(self.mols)}
        self.food = np.array([self.index[m] for m in self.mols if len(m) <= food_max])
        rx = []                                   # (reactant1, reactant2 or -1, product1, product2 or -1)
        for m in self.mols:
            for cut in range(1, len(m)):
                a, b = self.index[m[:cut]], self.index[m[cut:]]
                rx.append((a, b, self.index[m], -1))          # ligation  a + b -> ab
                rx.append((self.index[m], -1, a, b))          # cleavage  ab -> a + b
        self.rx = np.array(rx, dtype=int)
        self.n_mol, self.n_rx = len(self.mols), len(self.rx)

    def sample_catalysis_uniforms(self, rng) -> np.ndarray:
        """u[mol, reaction]; molecule catalyses reaction iff u < p. Monotone in p, so animations are consistent."""
        return rng.random((self.n_mol, self.n_rx), dtype=np.float32)

    def max_raf(self, catalysed: np.ndarray):
        """Maximal RAF: (boolean molecule mask, boolean reaction mask). Empty masks when no RAF exists."""
        r1, r2, p1, p2 = self.rx.T
        active = np.ones(self.n_rx, bool)
        while True:
            in_x = np.zeros(self.n_mol, bool)
            in_x[self.food] = True
            while True:                                           # closure of food under active reactions
                ok = active & in_x[r1] & ((r2 < 0) | in_x[np.maximum(r2, 0)])
                before = in_x.sum()
                in_x[p1[ok]] = True
                prod2 = p2[ok]
                in_x[prod2[prod2 >= 0]] = True
                if in_x.sum() == before:
                    break
            ok = active & in_x[r1] & ((r2 < 0) | in_x[np.maximum(r2, 0)]) & (catalysed & in_x[:, None]).any(0)
            if ok.sum() == active.sum():
                break
            active = ok
            if not active.any():
                break
        if not active.any():
            return np.zeros(self.n_mol, bool), active
        used = np.zeros(self.n_mol, bool)
        used[r1[active]] = True; used[p1[active]] = True
        used[r2[active & (r2 >= 0)]] = True; used[p2[active & (p2 >= 0)]] = True
        return used, active


def raf_sweep(p_values, trials: int = 30, n_max: int = 7, food_max: int = 2, seed: int = 0) -> dict:
    """Probability that a RAF exists and its size, as catalysis probability p rises."""
    net = ChemistryNetwork(n_max, food_max)
    rng = np.random.default_rng(seed)
    prob, size, size_sd = [], [], []
    for p in p_values:
        hit, sizes = 0, []
        for _ in range(trials):
            cat = net.sample_catalysis_uniforms(rng) < p
            mols, rxs = net.max_raf(cat)
            if rxs.any():
                hit += 1
            sizes.append(int(rxs.sum()))
        prob.append(hit / trials); size.append(float(np.mean(sizes))); size_sd.append(float(np.std(sizes)))
    p_arr = np.asarray(p_values, float)
    pc = None                                                      # first p where a RAF exists in >=50% of trials
    for p, pr in zip(p_arr, prob):
        if pr >= 0.5:
            pc = float(p); break
    return {"p": p_arr.tolist(), "prob_raf": prob, "mean_raf_reactions": size, "sd_raf_reactions": size_sd,
            "n_molecules": net.n_mol, "n_reactions": net.n_rx, "n_food": int(len(net.food)), "p_critical_50": pc,
            "expected_catalysed_reactions_per_molecule_at_pc": None if pc is None else pc * net.n_rx}


# ====================================================================== Part 2: protocell world
@dataclass
class OriginParams:
    width: float = 64.0
    height: float = 36.0
    radius: float = 0.5                  # cell radius
    max_cells: int = 2600
    n_vents: int = 3
    vent_strength: float = 0.5
    diffusion: float = 0.2
    decay: float = 0.02
    uptake_k: float = 0.14
    uptake_half: float = 1.0
    start_cells: int = 120
    start_energy: float = 1.2
    divide_energy: float = 2.0
    maintenance: float = 0.016
    soma_cost: float = 0.012
    adhesion_cost: float = 0.012
    mutation_sd: float = 0.04
    start_adhesion: float = 0.05
    start_soma: float = 0.05
    swim_base: float = 0.06
    swim_gain: float = 0.40
    brownian: float = 0.22
    # grazers
    predators: bool = True
    predator_start: int = 500
    predator_count: int = 8
    predator_max: int = 45
    gape: int = 3                         # grazers can swallow groups of at most this many cells
    predator_speed: float = 0.85
    predator_gain: float = 0.8
    predator_cost: float = 0.03
    predator_split: float = 8.0
    predator_sense: float = 9.0

    def to_dict(self):
        return asdict(self)


def _connected(n: int, bonds: np.ndarray):
    if n == 0:
        return 0, np.zeros(0, int)
    if len(bonds) == 0:
        return n, np.arange(n)
    g = coo_matrix((np.ones(len(bonds)), (bonds[:, 0], bonds[:, 1])), shape=(n, n))
    return connected_components(g, directed=False)


def _vent_x(p: OriginParams):
    return np.linspace(p.width * 0.2, p.width * 0.8, p.n_vents)


def simulate(params: OriginParams | None = None, steps: int = 2400, seed: int = 0, record_every: int = 0,
             log_every: int = 10, progress=None) -> dict:
    """Run one world. ``record_every > 0`` keeps full snapshots for rendering (memory heavy)."""
    P = params or OriginParams()
    rng = np.random.default_rng(seed)
    W, H, r = P.width, P.height, P.radius
    gx, gy = int(W), int(H)
    yy, xx = np.mgrid[0:gy, 0:gx]
    source = np.zeros((gy, gx))
    for vx in _vent_x(P):
        source += P.vent_strength * np.exp(-((xx - vx) ** 2) / (2 * 2.2 ** 2)) * np.exp(-(yy) / 2.5)
    R = source / max(P.decay, 1e-6) * 0.15

    # cells (parallel arrays)
    n = P.start_cells
    x = rng.uniform(W * 0.1, W * 0.9, n); y = rng.uniform(1, H * 0.35, n)
    e = np.full(n, P.start_energy) * rng.uniform(0.7, 1.3, n)
    z = np.zeros(n)                          # 0 germ, 1 soma
    a = np.full(n, P.start_adhesion); s = np.full(n, P.start_soma)
    heading = rng.uniform(0, 2 * np.pi, n)
    bonds = np.zeros((0, 2), int)
    # grazers
    px = py = pe = np.zeros(0)

    hist: dict[str, list] = {k: [] for k in (
        "t", "cells", "groups", "mean_group", "cell_weighted_group", "frac_in_groups", "frac_protected", "mean_adhesion",
        "mean_soma_gene", "soma_frac_in_groups", "grazers", "largest_group", "resource", "propagule_frac")}
    frames: list[dict] = []

    for t in range(steps + 1):
        n = len(x)
        # ---- grazers arrive
        if P.predators and t == P.predator_start:
            px = rng.uniform(0, W, P.predator_count); py = rng.uniform(H * 0.15, H * 0.8, P.predator_count)
            pe = np.full(P.predator_count, 4.0)

        ncomp, lab = _connected(n, bonds)
        gsize = np.bincount(lab, minlength=ncomp) if n else np.zeros(0, int)
        csize = gsize[lab] if n else np.zeros(0, int)

        # ---- logging / snapshots
        if t % log_every == 0:
            multi = csize >= 2
            big = csize >= 4
            hist["t"].append(t); hist["cells"].append(n); hist["groups"].append(int(ncomp))
            hist["mean_group"].append(float(gsize.mean()) if n else 0.0)
            hist["cell_weighted_group"].append(float(csize.mean()) if n else 0.0)
            hist["frac_in_groups"].append(float(multi.mean()) if n else 0.0)
            hist["frac_protected"].append(float((csize > P.gape).mean()) if n else 0.0)
            hist["mean_adhesion"].append(float(a.mean()) if n else 0.0)
            hist["mean_soma_gene"].append(float(s.mean()) if n else 0.0)
            hist["soma_frac_in_groups"].append(float(z[big].mean()) if big.any() else 0.0)
            hist["grazers"].append(len(px))
            hist["largest_group"].append(int(gsize.max()) if n else 0)
            hist["resource"].append(float(R.sum()))
            hist["propagule_frac"].append(float((csize == 1).mean()) if n else 0.0)
            if progress and t % (log_every * 20) == 0:
                progress(t, steps)
        if record_every and t % record_every == 0:
            frames.append({"t": t, "x": x.astype(np.float32).copy(), "y": y.astype(np.float32).copy(),
                           "z": z.astype(np.float32).copy(), "a": a.astype(np.float32).copy(), "s": s.astype(np.float32).copy(),
                           "e": e.astype(np.float32).copy(), "size": csize.astype(np.int16).copy(), "label": lab.astype(np.int32).copy(),
                           "heading": heading.astype(np.float32).copy(), "bonds": bonds.copy(),
                           "px": np.asarray(px, np.float32).copy(), "py": np.asarray(py, np.float32).copy(),
                           "pe": np.asarray(pe, np.float32).copy(), "R": R.astype(np.float32).copy()})
        if t == steps:
            break
        if n == 0 and len(px) == 0:
            for k in range(t + 1, steps + 1, log_every):
                pass
            break

        # ---- resource field: diffusion, vents, decay
        R = R + P.diffusion * (np.roll(R, 1, 0) + np.roll(R, -1, 0) + np.roll(R, 1, 1) + np.roll(R, -1, 1) - 4 * R)
        R[0, :] = R[1, :] * 0.5 + R[0, :] * 0.5
        R += source - P.decay * R
        np.clip(R, 0, 12, out=R)

        if n:
            # ---- feeding (shared fairly inside a grid cell)
            ix = np.clip(x.astype(int), 0, gx - 1); iy = np.clip(y.astype(int), 0, gy - 1)
            Rc = R[iy, ix]
            want = P.uptake_k * Rc / (Rc + P.uptake_half)
            flat = iy * gx + ix
            demand = np.bincount(flat, weights=want, minlength=gx * gy)
            avail = R.ravel()
            scale = np.where(demand > 1e-12, np.minimum(1.0, avail / np.maximum(demand, 1e-12)), 1.0)
            got = want * scale[flat]
            R -= (demand * scale).reshape(gy, gx)
            np.clip(R, 0, None, out=R)
            e += got - (P.maintenance + P.soma_cost * z + P.adhesion_cost * a)

            # ---- motion: Brownian + collective chemotaxis towards richer water
            gradY, gradX = np.gradient(gaussian_filter(R, 1.5))
            cxs = np.bincount(lab, weights=x, minlength=ncomp) / np.maximum(gsize, 1)
            cys = np.bincount(lab, weights=y, minlength=ncomp) / np.maximum(gsize, 1)
            szs = np.bincount(lab, weights=z, minlength=ncomp)
            ci = np.clip(cxs.astype(int), 0, gx - 1); cj = np.clip(cys.astype(int), 0, gy - 1)
            g_x, g_y = gradX[cj, ci], gradY[cj, ci]
            gn = np.hypot(g_x, g_y) + 1e-9
            speed = P.swim_base + P.swim_gain * szs / np.maximum(gsize, 1) ** (2 / 3)
            vxg = speed * g_x / gn * np.minimum(1.0, gn * 8)
            vyg = speed * g_y / gn * np.minimum(1.0, gn * 8)
            bsd = P.brownian / np.sqrt(np.maximum(gsize, 1))
            dxg = vxg + rng.normal(0, 1, ncomp) * bsd
            dyg = vyg + rng.normal(0, 1, ncomp) * bsd
            dx = dxg[lab] + rng.normal(0, 0.04, n)
            dy = dyg[lab] + rng.normal(0, 0.04, n)
            x += dx; y += dy
            heading = np.where(np.hypot(dxg[lab], dyg[lab]) > 1e-3, np.arctan2(dyg[lab], dxg[lab]), heading)

            # ---- soft-body relaxation: Jacobi-averaged repulsion + bond springs (stable even in dense colonies)
            for _ in range(5):
                if n > 1:
                    dxs = np.zeros(n); dys = np.zeros(n); cnt = np.zeros(n)
                    pairs = cKDTree(np.c_[x, y]).query_pairs(2 * r * 1.02, output_type="ndarray")
                    if len(pairs):
                        i, j = pairs[:, 0], pairs[:, 1]
                        d = np.c_[x[i] - x[j], y[i] - y[j]]
                        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
                        w = (2 * r - dist).clip(0) * 0.5 / dist
                        dxs += np.bincount(i, d[:, 0] * w, n) - np.bincount(j, d[:, 0] * w, n)
                        dys += np.bincount(i, d[:, 1] * w, n) - np.bincount(j, d[:, 1] * w, n)
                        cnt += np.bincount(i, minlength=n) + np.bincount(j, minlength=n)
                    if len(bonds):
                        i, j = bonds[:, 0], bonds[:, 1]
                        d = np.c_[x[i] - x[j], y[i] - y[j]]
                        dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
                        w = (dist - 2 * r) * 0.5 / dist
                        dxs += -np.bincount(i, d[:, 0] * w, n) + np.bincount(j, d[:, 0] * w, n)
                        dys += -np.bincount(i, d[:, 1] * w, n) + np.bincount(j, d[:, 1] * w, n)
                        cnt += np.bincount(i, minlength=n) + np.bincount(j, minlength=n)
                    k = 1.0 / np.maximum(cnt, 1.0)
                    x += np.clip(dxs * k * 1.5, -0.5, 0.5); y += np.clip(dys * k * 1.5, -0.5, 0.5)
            x = np.clip(x, r, W - r); y = np.clip(y, r, H - r)
            if len(bonds):                                   # strained bonds tear (keeps big colonies physically sane)
                L = np.hypot(x[bonds[:, 0]] - x[bonds[:, 1]], y[bonds[:, 0]] - y[bonds[:, 1]])
                bonds = bonds[L < 3.0]

        # ---- grazers
        if len(px):
            eaten = np.zeros(n, bool)
            if n:
                edible = csize <= P.gape
                if edible.any():
                    tree = cKDTree(np.c_[x[edible], y[edible]]); eidx = np.flatnonzero(edible)
                    dist, nn = tree.query(np.c_[px, py], distance_upper_bound=P.predator_sense)
                    for k in range(len(px)):
                        if np.isfinite(dist[k]):
                            tx, ty = x[eidx[nn[k]]], y[eidx[nn[k]]]
                            ang = np.arctan2(ty - py[k], tx - px[k])
                            if dist[k] < 1.2:                          # swallow the whole (small) group
                                victim = lab[eidx[nn[k]]]
                                m = lab == victim
                                m &= ~eaten
                                eaten |= m
                                pe[k] += P.predator_gain * m.sum()
                        else:
                            ang = rng.uniform(0, 2 * np.pi)
                        step = P.predator_speed * min(1.0, (dist[k] if np.isfinite(dist[k]) else 9) / 1.5 + 0.35)
                        px[k] += step * np.cos(ang); py[k] += step * np.sin(ang)
                else:
                    ang = rng.uniform(0, 2 * np.pi, len(px))
                    px += 0.5 * np.cos(ang); py += 0.5 * np.sin(ang)
            else:
                ang = rng.uniform(0, 2 * np.pi, len(px))
                px += 0.5 * np.cos(ang); py += 0.5 * np.sin(ang)
            px = np.clip(px, 0, W); py = np.clip(py, 0, H)
            pe -= P.predator_cost
            born = pe > P.predator_split
            if born.any() and len(px) < P.predator_max:
                room = P.predator_max - len(px)
                idx = np.flatnonzero(born)[:room]
                pe[idx] *= 0.5
                px = np.r_[px, px[idx] + rng.normal(0, 1, len(idx))]; py = np.r_[py, py[idx] + rng.normal(0, 1, len(idx))]
                pe = np.r_[pe, pe[idx]]
            alive_p = pe > 0
            px, py, pe = px[alive_p], py[alive_p], pe[alive_p]
        else:
            eaten = np.zeros(n, bool)

        # ---- division (germ cells only) and death
        if n:
            can = (e >= P.divide_energy) & (z < 0.5) & ~eaten & (rng.random(n) < 0.6)
            room = P.max_cells - n
            par = np.flatnonzero(can)[:max(room, 0)]
            new_b = []
            if len(par):
                ang = rng.uniform(0, 2 * np.pi, len(par))
                nx = x[par] + 2 * r * 1.02 * np.cos(ang); ny = y[par] + 2 * r * 1.02 * np.sin(ang)
                e[par] = e[par] * 0.5 - 0.05
                stick = rng.random(len(par)) < a[par]
                soma = stick & (rng.random(len(par)) < s[par])
                na = np.clip(a[par] + rng.normal(0, P.mutation_sd, len(par)), 0, 1)
                ns = np.clip(s[par] + rng.normal(0, P.mutation_sd, len(par)), 0, 1)
                base = len(x)
                x = np.r_[x, np.clip(nx, r, W - r)]; y = np.r_[y, np.clip(ny, r, H - r)]
                e = np.r_[e, e[par]]; z = np.r_[z, soma.astype(float)]
                a = np.r_[a, na]; s = np.r_[s, ns]; heading = np.r_[heading, ang]
                eaten = np.r_[eaten, np.zeros(len(par), bool)]
                for k, sp in enumerate(stick):
                    if sp:
                        new_b.append((par[k], base + k))
                if new_b:
                    bonds = np.vstack([bonds, np.array(new_b, int)])
            dead = (e <= 0) | eaten
            if dead.any():
                keep = ~dead
                remap = -np.ones(len(x), int); remap[keep] = np.arange(keep.sum())
                x, y, e, z, a, s, heading = x[keep], y[keep], e[keep], z[keep], a[keep], s[keep], heading[keep]
                if len(bonds):
                    nb = remap[bonds]
                    bonds = nb[(nb >= 0).all(1)]

    out = {"history": {k: np.asarray(v).tolist() for k, v in hist.items()}, "params": P.to_dict(), "seed": seed, "steps": steps}
    if record_every:
        out["frames"] = frames
    return out


def summarize(history: dict, tail_frac: float = 0.15) -> dict:
    """Final-state metrics: mean over the last ``tail_frac`` of the run (robust to jitter)."""
    n = len(history["t"])
    k = max(1, int(n * tail_frac))
    return {key: float(np.mean(v[-k:])) for key, v in history.items() if key != "t"}
