"""The simulation core, vectorised over agents with numpy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from .brain import DIRS, Spec
from .stats import Stat
from .world import ANY, World

RAY_R = 6.0                                       # default sight; a ``sight`` trait overrides it per agent
NEAR_R = 8.0


@dataclass
class OpenConfig:
    reproduce_at: float = 150.0   # energy needed to have a child
    child_cost: float = 70.0      # energy the parent pays
    cap: int = 120                # max living agents per species
    rescue_below: int = 8         # re-seed a species from its best ancestors under this size


class Sim:
    """One run of the world with a set of agents. Step it, render it, measure it."""

    def __init__(self, world: World, spec: Spec, groups: list, *, steps: int = 300, mutation: str = "normal",
                 open_cfg: Optional[OpenConfig] = None, rng: Optional[np.random.Generator] = None, hooks=()):
        self.world, self.spec, self.W, self.H = world, spec, world.W, world.H
        self.max_steps, self.mutation = steps, mutation
        self.open_cfg = open_cfg
        self.hooks = list(hooks)
        self.rng = rng or np.random.default_rng()
        self.floor = world.floor.ravel().copy()
        self.obj = world.obj.ravel().copy()
        N = len(world.materials) + 1
        lut = lambda f, dt=np.float32: np.array([0] + [f(m) for m in world.materials], dt)
        self.m_block = lut(lambda m: m.solid, bool)
        self.m_kill = lut(lambda m: m.deadly, bool)
        self.m_energy = lut(lambda m: m.energy)
        self.m_eat = lut(lambda m: m.edible, bool)
        self.m_regrow = lut(lambda m: m.regrow, np.int32)
        self.m_speed = lut(lambda m: m.speed)
        self.m_unlock = lut(lambda m: m.unlocked_by.id if m.unlocked_by else 0, np.int32)
        self.NI = N + 1
        self.NS = len(world.species_list) + 1
        self.allow = np.ones((self.NS + 1, self.NI), bool)         # who may eat / feel the energy of each material
        for m in world.materials:
            if m.only_for is not None:
                self.allow[:, m.id] = False
                for sp_ in m.only_for: self.allow[sp_.id, m.id] = True
        self.sp_by_id = {s.id: s for s in world.species_list}
        self.keys = [k.id for k in spec.keys]
        self.max_sight = max([RAY_R] + [t.high for t in spec.body.traits if t.kind == 'sight'])
        self.ray_t = np.arange(0.5, self.max_sight + 0.01, 0.5, dtype=np.float32)
        self.snaps: list = []
        self.t = 0
        self.births = 0                      # children born so far (open mode)
        self.eaten = np.zeros(self.NI, np.int64)   # times each material was eaten
        self.queue: list = []
        self.n = 0
        self.introduced: set = set()
        self.lineage: dict = {}                       # uid -> (parent uid or -1, birth step, species, phenotype)
        self.cap = 0
        self._alloc(max(64, sum(len(g) for _, g in groups) * 2))
        self.log: list = []
        self.hall: dict = {}
        self._dead_life: dict = {}
        self._dead_n: dict = {}
        self.used_nsp = sorted({c.stat.target.id for s in world.species_list for c in s.requirements
                                if c.stat.kind == "nsp"} | {p.stat.target.id for s in world.species_list
                                for p in s.preferences if p.stat.kind == "nsp"})
        self.need_pairs = (len(world.species_list) > 1 or bool(spec.ch_s) or bool(spec.dir_s) or bool(self.used_nsp))
        # where may agents be born?
        bad = set()
        for s in world.species_list:
            for c in s.requirements:
                if c.stat.kind in ("end", "time"):
                    bad.add(c.stat.target.id)
        blocked = (self.m_block[self.obj] | self.m_kill[self.obj] | self.m_eat[self.obj] | self.m_kill[self.floor]
                   | np.isin(self.obj, list(bad)) | np.isin(self.floor, list(bad)))
        self.free = np.flatnonzero(~blocked) if (~blocked).any() else np.array([self.W + 1])
        self.spawn = {}
        st = world.start.ravel()
        for s in world.species_list:
            cells = np.flatnonzero((st == ANY) | (st == s.id))
            self.spawn[s.id] = cells if len(cells) else self.free
        for sp, genomes in groups:
            cells = self.spawn[sp.id]
            for g in genomes:
                c = int(cells[self.rng.integers(len(cells))])
                self._add(g, sp.id, c % self.W + 0.5, c // self.W + 0.5)
        self.names = {s.id: s.name for s in world.species_list}

    # ---------------------------------------------------------------- storage
    def _alloc(self, cap: int):
        old = self.cap
        def grow(name, shape, dt, fill=0):
            a = np.full((cap, *shape), fill, dt)
            if old: a[:old] = getattr(self, name)
            setattr(self, name, a)
        grow("x", (), np.float32); grow("y", (), np.float32); grow("e", (), np.float32, 100)
        grow("alive", (), bool); grow("sp", (), np.int16); grow("spd", (), np.float32, 1)
        grow("dist", (), np.float32); grow("vx", (), np.float32); grow("vy", (), np.float32); grow("life", (), np.int32); grow("cell", (), np.int32)
        grow("rec", (), bool); grow("nspN", (), np.int32)
        grow("mem", (self.spec.brain.memory,), np.float32)
        grow("tm", (self.NI,), np.int32); grow("tc", (self.NI,), np.int32); grow("first", (self.NI,), np.int32, -1)
        grow("caught", (self.NS,), np.int32); grow("nsp", (self.NS,), np.int32)
        grow("G", (self.spec.glen,), np.float32); grow("inp", (self.spec.n_in,), np.float32); grow("ph", (self.spec.n_genes,), np.float32); grow("sz", (), np.float32, 1); grow("sight", (), np.float32, RAY_R); grow("metab", (), np.float32, 1); grow("ecap", (), np.float32, 150); grow("hs", (self.spec.model.state_size,), np.float32)
        for nm, fv in (("hdg", 0), ("uid", 0), ("bite", 0), ("defense", 0), ("spike", 0), ("reach", 1)): grow(nm, (), np.float32 if nm != "uid" else np.int64, fv)
        self.cap = cap

    def _add(self, g, sid: int, x: float, y: float, parent: int = -1) -> int:
        if self.n >= self.cap:
            self._alloc(self.cap * 2)
        i = self.n
        self.n += 1
        self.G[i] = g
        self.sp[i] = sid
        ph = self.spec.phenotype(self.G[i:i + 1])
        d = self.spec.derived(ph if self.spec.n_genes else np.zeros((1, 0), np.float32))
        if self.spec.n_genes: self.ph[i] = ph[0]
        self.sz[i], self.sight[i], self.metab[i], self.ecap[i] = d["size"][0], d["sight"][0], d["metab"][0], d["ecap"][0]
        for nm in ("bite", "defense", "spike", "reach"):
            if nm in d: getattr(self, nm)[i] = d[nm][0]
        self.uid[i] = self._uid = getattr(self, "_uid", -1) + 1; self.hdg[i] = self.rng.uniform(0, 6.283)
        if self.open_cfg: self.lineage[int(self.uid[i])] = (int(parent), self.t, int(sid), self.ph[i].copy() if self.spec.n_genes else None)
        self.spd[i] = self.sp_by_id[sid].speed * d["speed"][0]
        self.x[i], self.y[i], self.e[i] = x, y, 100 * d["size"][0]
        self.alive[i] = True
        self.cell[i] = int(y) * self.W + int(x)
        for a in (self.dist, self.life, self.nspN, self.vx, self.vy):
            a[i] = 0
        self.mem[i] = 0; self.hs[i] = 0; self.tm[i] = 0; self.tc[i] = 0; self.first[i] = -1; self.caught[i] = 0; self.nsp[i] = 0
        self.rec[i] = False
        return i

    def add_agent(self, genome, species, x: float, y: float) -> int:
        """Drop one agent into the running world (the interactive playground uses this)."""
        return self._add(genome, species.id if hasattr(species, "id") else int(species), x, y)

    # ---------------------------------------------------------------- queries
    def trait(self, name: str) -> np.ndarray:
        """Phenotype value of a body trait for every agent (length ``n``)."""
        j = self.spec.body.index(name)
        if j is None:
            raise KeyError(f"no body trait called {name!r}")
        return self.ph[:self.n, j]

    @property
    def alive_count(self) -> int:
        return int(self.alive[:self.n].sum())

    def indices(self, species=None) -> np.ndarray:
        m = np.ones(self.n, bool) if species is None else self.sp[:self.n] == species.id
        return np.flatnonzero(m)

    def positions(self):
        n = self.n
        return self.x[:n], self.y[:n], self.sp[:n], self.alive[:n]

    # ---------------------------------------------------------------- senses
    def _blocked(self, nx, ny, idx):
        oob = (nx < 0.1) | (ny < 0.1) | (nx >= self.W - 0.1) | (ny >= self.H - 0.1)
        c = np.clip(ny.astype(np.int32), 0, self.H - 1) * self.W + np.clip(nx.astype(np.int32), 0, self.W - 1)
        o = self.obj[c]
        unl = self.m_unlock[o]
        opened = (unl > 0) & (self.tc[idx, unl] > 0)
        return oob | (self.m_block[o] & ~opened)

    def _sense(self, idx: np.ndarray):
        sp, W, H, n = self.spec, self.W, self.H, len(idx)
        x, y = self.x[idx], self.y[idx]
        RT = self.ray_t
        R = self.sight[idx]
        px = x[:, None, None] + DIRS[None, :, 0, None] * RT
        py = y[:, None, None] + DIRS[None, :, 1, None] * RT
        inb = (px >= 0) & (py >= 0) & (px < W) & (py < H)
        cell = np.clip(py.astype(np.int32), 0, H - 1) * W + np.clip(px.astype(np.int32), 0, W - 1)
        o, f = self.obj[cell], self.floor[cell]
        solid = self.m_block[o]
        valid = (np.cumsum(~inb, 2) == 0) & ((np.cumsum(solid, 2) - solid) == 0) & (RT[None, None, :] <= R[:, None, None] + 1e-4)
        vis = 1 - RT[None, :] / R[:, None]                         # (n, samples): closeness relative to own sight
        chans = []
        for m in sp.ch_m:
            hit = ((o == m.id) | (f == m.id)) & valid
            first = hit.argmax(2)
            chans.append(np.where(hit.any(2), np.take_along_axis(vis[:, None, :].repeat(8, 1), first[..., None], 2)[..., 0], 0))
        if sp.ch_s:
            ia = np.flatnonzero(self.alive[:self.n])
            ex = self.x[ia][None, :] - x[:, None]
            ey = self.y[ia][None, :] - y[:, None]
            t_proj = ex[..., None] * DIRS[:, 0] + ey[..., None] * DIRS[:, 1]
            perp = np.abs(ex[..., None] * DIRS[:, 1] - ey[..., None] * DIRS[:, 0])
            wall_t = np.where((solid & valid).any(2), RT[(solid & valid).argmax(2)], 99)   # (n,8)
            ok = (perp < 0.6) & (t_proj > 0.2) & (t_proj <= R[:, None, None] + 0.3) & (t_proj <= wall_t[:, None, :] + 0.5)
            ok &= (ia[None, :, None] != idx[:, None, None])
            v = 1 - np.clip(t_proj, 0.5, R[:, None, None]) / R[:, None, None]
            for s in sp.ch_s:
                sel = (self.sp[ia] == s.id)[None, :, None]
                chans.append(np.where(ok & sel, v, 0).max(1))
        feel = np.stack(chans, -1).reshape(n, -1) if chans else np.zeros((n, 0), np.float32)
        parts = [feel]
        if sp.dir_m:
            c = self.cell[idx]
            have_all = np.ones(n, bool)
            for k in self.keys:
                have_all &= self.tc[idx, k] > 0
            for m in sp.dir_m:
                fo, fc = self.world.field(m, False), self.world.field(m, True)
                gx = np.where(have_all, fo["gx"][c], fc["gx"][c]); gy = np.where(have_all, fo["gy"][c], fc["gy"][c])
                cl = np.where(have_all, fo["c"][c], fc["c"][c])
                if m.id in self.keys:
                    got = self.tc[idx, m.id] > 0
                    gx, gy, cl = gx * ~got, gy * ~got, cl * ~got
                parts.append(np.stack([gx, gy, cl], 1))
        for s in sp.dir_s:
            ia = np.flatnonzero(self.alive[:self.n] & (self.sp[:self.n] == s.id))
            out = np.zeros((n, 3), np.float32)
            if len(ia):
                ex = self.x[ia][None, :] - x[:, None]; ey = self.y[ia][None, :] - y[:, None]
                d = np.hypot(ex, ey)
                d[ia[None, :] == idx[:, None]] = 1e9
                j = d.argmin(1); dm = d[np.arange(n), j]
                near = dm < NEAR_R
                dd = np.maximum(dm, 1e-6)
                out[:, 0] = np.where(near, ex[np.arange(n), j] / dd, 0)
                out[:, 1] = np.where(near, ey[np.arange(n), j] / dd, 0)
                out[:, 2] = np.where(near, np.maximum(0, 1 - dm / NEAR_R), 0)
            parts.append(out)
        if sp.brain.position: parts.append(np.stack([x / self.W * 2 - 1, y / self.H * 2 - 1], 1))
        if sp.use_energy: parts.append((self.e[idx] / 100)[:, None])
        if sp.brain.clock: parts.append(np.full((n, 1), np.sin(self.t * 0.15), np.float32))
        for sn in sp.senses: parts.append(np.asarray(sn.fn(self, idx), np.float32).reshape(n, 1))
        for k in self.keys: parts.append((self.tc[idx, k] > 0).astype(np.float32)[:, None])
        if sp.brain.memory: parts.append(self.mem[idx])
        parts.append(np.ones((n, 1), np.float32))
        return np.concatenate([p.astype(np.float32) for p in parts], 1)

    # ---------------------------------------------------------------- dynamics
    def step(self):
        idx = np.flatnonzero(self.alive[:self.n])
        W, w, t = self.W, self.world, self.t
        if len(idx):
            inp = self._sense(idx)
            self.inp[idx] = inp
            if self.spec.model.state_size:
                out, hn = self.spec.forward(self.G[idx], inp, self.hs[idx])
                self.hs[idx] = hn
            else:
                out = self.spec.forward(self.G[idx], inp)
            c0 = self.cell[idx]
            o0, f0 = self.obj[c0], self.floor[c0]
            sp = 0.4 * self.spd[idx] * np.where((o0 > 0) & ~self.m_block[o0], self.m_speed[o0], 1) * np.where(f0 > 0, self.m_speed[f0], 1)
            spr = (out[:, 2] > 0) if self.spec.brain.sprint else np.zeros(len(idx), bool)
            sp = np.where(spr, sp * 2, sp)
            vx, vy = out[:, 0] * sp, out[:, 1] * sp
            ox, oy = self.x[idx].copy(), self.y[idx].copy()
            nx = self.x[idx] + vx
            ok = ~self._blocked(nx, self.y[idx], idx)
            self.x[idx] = np.where(ok, nx, self.x[idx])
            ny = self.y[idx] + vy
            ok = ~self._blocked(self.x[idx], ny, idx)
            self.y[idx] = np.where(ok, ny, self.y[idx])
            self.vx[idx] = self.x[idx] - ox; self.vy[idx] = self.y[idx] - oy
            mv = (self.vx[idx] ** 2 + self.vy[idx] ** 2) > 1e-6
            self.hdg[idx] = np.where(mv, np.arctan2(self.vy[idx], self.vx[idx]), self.hdg[idx])
            self.dist[idx] += np.hypot(self.x[idx] - ox, self.y[idx] - oy)
            if w.energy: self.e[idx] -= w.drain * self.metab[idx] * np.where(spr, 2, 1)
            mb = 3 if self.spec.brain.sprint else 2
            if self.spec.brain.memory: self.mem[idx] = out[:, mb:mb + self.spec.brain.memory]
            ab = mb + self.spec.brain.memory
            for k, act in enumerate(self.spec.actions):
                act.fn(self, idx, out[:, ab + k])
            cell = np.clip(self.y[idx].astype(np.int32), 0, self.H - 1) * W + np.clip(self.x[idx].astype(np.int32), 0, W - 1)
            enter = cell != self.cell[idx]
            self.cell[idx] = cell
            fo, ob = self.floor[cell], self.obj[cell]
            for ids, is_obj in ((fo, False), (ob, True)):
                m = ids > 0
                if not m.any(): continue
                ii, kk = idx[m], ids[m]
                self.tm[ii, kk] += 1
                en = enter[m]
                if en.any():
                    ie, ke = ii[en], kk[en]
                    self.tc[ie, ke] += 1
                    fresh = self.first[ie, ke] < 0
                    self.first[ie[fresh], ke[fresh]] = t
                    dead = self.m_kill[ke]
                    if dead.any():
                        self.alive[ie[dead]] = False; self.e[ie[dead]] = -1
                    if is_obj:
                        eat = self.m_eat[ke] & ~dead & self.allow[self.sp[ie], ke]
                        if eat.any():
                            ce = cell[m][en][eat]
                            _, first_idx = np.unique(ce, return_index=True)
                            ia, ka, ca = ie[eat][first_idx], ke[eat][first_idx], ce[first_idx]
                            if w.energy: self.e[ia] = np.minimum(self.ecap[ia], self.e[ia] + self.m_energy[ka])
                            self.obj[ca] = 0
                            np.add.at(self.eaten, ka, 1)
                            for c_, k_ in zip(ca, ka):
                                if self.m_regrow[k_] > 0: self.queue.append((int(c_), t + int(self.m_regrow[k_]), int(k_)))
                if w.energy:
                    cont = ~self.m_eat[kk] & (self.m_energy[kk] != 0) & self.allow[self.sp[ii], kk]
                    if cont.any():
                        self.e[ii[cont]] = np.minimum(self.ecap[ii[cont]], self.e[ii[cont]] + self.m_energy[kk[cont]])
            self.life[idx] += 1
            if w.energy: self.alive[idx[self.e[idx] <= 0]] = False
            if self.need_pairs: self._pairs(t)
        if self.queue and t % 5 == 0:
            keep = []
            for c_, due, k_ in self.queue:
                if due > t: keep.append((c_, due, k_))
                elif self.obj[c_] == 0: self.obj[c_] = k_
            self.queue = keep
        if self.open_cfg: self._open_step()
        for h in self.hooks:
            h(self)
        self.t += 1

    def _pairs(self, t):
        w = self.world
        ia = np.flatnonzero(self.alive[:self.n])
        if len(ia) < 2: return
        if w.interactions:
            ex = self.x[ia][:, None] - self.x[ia][None, :]; ey = self.y[ia][:, None] - self.y[ia][None, :]
            d2 = ex * ex + ey * ey
            np.fill_diagonal(d2, 9)
            spv = self.sp[ia]
            for r in w.interactions:
                A = np.flatnonzero(spv == r.a.id)
                if not len(A): continue
                szv = self.sz[ia]
                cand = (d2[A] < (0.4 * (szv[A][:, None] * self.reach[ia][A][:, None] + szv[None, :])) ** 2) & (spv == r.b.id)[None, :]
                for row in np.flatnonzero(cand.any(1)):
                    a = ia[A[row]]
                    if not self.alive[a]: continue
                    js = np.flatnonzero(cand[row])
                    js = js[self.alive[ia[js]]]
                    if not len(js): continue
                    b = ia[js[d2[A[row], js].argmin()]]
                    if self.spec.n_genes and getattr(self.spec.body, "is_morph", False):
                        # a bite lands with a chance set by the attacker's mouth against the victim's defences;
                        # spikes hurt whoever tries, landed or not
                        p = float(np.clip((0.7 + 0.6 * self.bite[a]) * (1 - 0.8 * self.defense[b]), 0.04, 1))
                        if w.energy: self.e[a] -= 7.0 * self.spike[b]
                        if self.rng.random() > p:
                            continue
                    if r.kill:
                        self.alive[b] = False; self.e[b] = 0
                    else:
                        self.e[b] -= r.drain
                        if self.e[b] <= 0: self.alive[b] = False
                    if w.energy: self.e[a] = min(self.ecap[a], self.e[a] + r.gain)
                    self.caught[a, r.b.id] += 1
        if self.used_nsp and t % 3 == 0:
            ia = np.flatnonzero(self.alive[:self.n])
            cx, cy = self.x[ia].astype(np.int32), self.y[ia].astype(np.int32)
            near = (np.abs(cx[:, None] - cx[None, :]) <= 2) & (np.abs(cy[:, None] - cy[None, :]) <= 2)
            np.fill_diagonal(near, False)
            self.nspN[ia] += 1
            for sid in self.used_nsp:
                self.nsp[ia, sid] += (near & (self.sp[ia] == sid)[None, :]).any(1)

    # ---------------------------------------------------------------- open-ended mode
    def _open_step(self):
        O, t = self.open_cfg, self.t
        alive = self.alive[:self.n]
        counts = {s: int(((self.sp[:self.n] == s) & alive).sum()) for s in self.sp_by_id}
        sf = self.ecap[:self.n] / 150.0
        for i in np.flatnonzero(alive & (self.e[:self.n] >= O.reproduce_at * sf) & (self.life[:self.n] >= 20)):
            s = int(self.sp[i])
            if counts[s] >= O.cap: continue
            self.e[i] -= O.child_cost * sf[i]
            child = self._add(self.spec.mutate(self.G[i:i + 1], self.rng, self.mutation)[0], s, self.x[i], self.y[i], parent=int(self.uid[i]))
            self.e[child] = O.child_cost * sf[i] * 0.9
            self.births += 1
            counts[s] += 1
        newly = np.flatnonzero(~self.alive[:self.n] & ~self.rec[:self.n])
        for i in newly:
            self.rec[i] = True
            s = int(self.sp[i])
            self._dead_n[s] = self._dead_n.get(s, 0) + 1
            self._dead_life[s] = self._dead_life.get(s, 0) + int(self.life[i])
            if self.life[i] > 40:
                h = self.hall.setdefault(s, [])
                h.append((int(self.life[i]), self.G[i].copy(), int(self.uid[i])))
                if len(h) > 40:
                    h.sort(key=lambda p: -p[0]); del h[20:]
        if t % 100 == 99:
            entry = dict(t=t + 1, n={}, life={}, traits={}, morph={}, alive={})
            for s in self.sp_by_id:
                entry["n"][s] = counts[s]
                entry["alive"][s] = self.uid[np.flatnonzero(self.alive[:self.n] & (self.sp[:self.n] == s))].copy()
                entry["life"][s] = self._dead_life[s] / self._dead_n[s] if self._dead_n.get(s) else None
                if self.spec.n_genes:
                    li = np.flatnonzero(self.alive[:self.n] & (self.sp[:self.n] == s))
                    entry["traits"][s] = {tr.name: (float(self.ph[li, j].mean()), float(self.ph[li, j].std())) for j, tr in enumerate(self.spec.body.traits)} if len(li) else {}
                    if hasattr(self.spec.body, "summary") and len(li):
                        entry["morph"][s] = {k: (float(v.mean()), float(v.std())) for k, v in self.spec.body.summary(self.ph[li]).items()}
            if self.spec.n_genes and (t + 1) % 500 == 0:
                self.snaps.append(dict(t=t + 1, ph={s: self.ph[np.flatnonzero(self.alive[:self.n] & (self.sp[:self.n] == s))][:60].copy() for s in self.sp_by_id}))
            self.log.append(entry)
            self._dead_life, self._dead_n = {}, {}
            keep = np.flatnonzero(self.alive[:self.n])
            m = len(keep)
            for name in ("x", "y", "vx", "vy", "e", "alive", "sp", "spd", "dist", "life", "cell", "rec", "nspN", "mem", "tm", "tc",
                         "first", "caught", "nsp", "G", "inp", "hs", "ph", "sz", "sight", "metab", "ecap",
                         "hdg", "uid", "bite", "defense", "spike", "reach"):
                a = getattr(self, name); a[:m] = a[keep]
            self.n = m
            for s in self.sp_by_id:
                c = int((self.sp[:self.n] == s).sum())
                if self.sp_by_id[s].count == 0 and s not in self.introduced: continue   # a species that starts empty is only rescued once introduced
                for _ in range(max(0, O.rescue_below - c)):
                    h = self.hall.get(s)
                    k = int(self.rng.integers(len(h))) if h else -1
                    g = self.spec.mutate(h[k][1][None], self.rng, self.mutation)[0] if h else self.spec.random_genomes(1, self.rng)[0]
                    par = h[k][2] if h else -1
                    cell = int(self.free[self.rng.integers(len(self.free))])
                    self._add(g, s, cell % self.W + 0.5, cell // self.W + 0.5, parent=par)

    # ---------------------------------------------------------------- measuring
    def has_all_keys(self) -> np.ndarray:
        ok = np.ones(self.n, bool)
        for k in self.keys:
            ok &= self.tc[:self.n, k] > 0
        return ok

    def stat(self, s: Stat) -> np.ndarray:
        n, k = self.n, s.kind
        tid = s.target.id if s.target is not None else 0
        if k == "custom": return np.asarray(s.target.fn(self), np.float32)[:n]
        if k == "alive": return self.alive[:n].astype(np.float32)
        if k == "energy": return self.e[:n]
        if k == "age": return self.life[:n] / self.max_steps * 100
        if k == "dist": return self.dist[:n]
        if k == "x": return self.x[:n] / self.W * 100
        if k == "y": return self.y[:n] / self.H * 100
        if k == "caught": return self.caught[:n, tid].astype(np.float32)
        if k == "nsp": return self.nsp[:n, tid] / np.maximum(1, self.nspN[:n]) * 100
        if k == "end":
            c = self.cell[:n]
            return ((self.floor[c] == tid) | (self.obj[c] == tid) | (self.world.obj.ravel()[c] == tid)).astype(np.float32)
        if k == "time": return self.tm[:n, tid] / np.maximum(1, self.life[:n]) * 100
        if k == "touch": return self.tc[:n, tid].astype(np.float32)
        if k == "first": return np.where(self.first[:n, tid] < 0, self.max_steps, self.first[:n, tid]).astype(np.float32)
        if k == "near":
            d = self.world.field(s.target)["d"][self.cell[:n]]
            return np.where(d < 0, 99, d).astype(np.float32)
        raise ValueError(k)

    def judge(self, species) -> dict:
        """For each agent of ``species``: does it qualify, how close is it, and what is its preference score."""
        idx = self.indices(species)
        n = len(idx)
        ok = np.ones(n, bool)
        viol = np.zeros(n)
        have = self.has_all_keys()[idx]
        for c in species.requirements:
            v = self.stat(c.stat)[idx]
            passed = (v >= c.value) if c.op == ">=" else (v <= c.value) if c.op == "<=" else (np.abs(v - c.value) < 0.5)
            ok &= passed
            k, tgt = c.stat.kind, c.stat.target
            goal_like = (k == "end" and c.value == 1) or (k == "touch" and c.op == ">=") or (k == "time" and c.op == ">=") or (k == "first" and c.op == "<=")
            if goal_like:
                fo, fc = self.world.field(tgt, False), self.world.field(tgt, True)
                dd = np.where(have, fo["d"][self.cell[idx]], fc["d"][self.cell[idx]])
                mx = np.where(have, fo["max"], fc["max"])
                pen = np.where(dd < 0, 1.0, np.minimum(1.0, dd / mx))
            elif k == "alive":
                pen = np.ones(n)
            else:
                u = c.stat.unit
                sc = 100 if u == "%" else 30 if u == "cells" else self.max_steps if u == "steps" else max(1.0, abs(c.value))
                pen = np.minimum(1.0, np.abs(v - c.value) / sc)
            viol += np.where(passed, 0, pen)
        score = np.zeros((n, len(species.preferences)))
        for j, p in enumerate(species.preferences):
            score[:, j] = self.stat(p.stat)[idx]
        return dict(idx=idx, ok=ok, viol=viol, score=score)
