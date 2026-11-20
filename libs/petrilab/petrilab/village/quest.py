"""The quest layer: turns a generated village into a World, runs the puzzle chain, and gives agents a quest arrow.

An agent works through the village's stages in order (find planks, find rope, build the bridge at the workshop,
cross it, ... festival square). It gets:

  * eight-direction feelers for walls, water, carts and closed barriers,
  * a quest arrow: the direction and nearness of the next thing to do, which changes as stages complete.

The arrow is the quest log of a game: it says *what* is next, not *how* to get there. The agent still has to read the
streets, keep out of the water, dodge carts and not push at closed doors. Barriers stay shut until the stages that
earn them are done, so the puzzle order is enforced by the world, not by the agent's goodwill.
"""
from __future__ import annotations

import numpy as np

from .. import stats as st
from ..brain import Brain, sense
from ..world import World
from .gen import (BRIDGE, GATE, SOLID, WATER, Village, bfs, generate, gradient, stage_open)

FETCH, WORKSHOP, CROSS, FINAL = 0, 1, 2, 3
_KIND = {"fetch": FETCH, "workshop": WORKSHOP, "cross": CROSS, "final": FINAL}
REACH = 1.15                                          # how close counts as "there"


def to_world(V: Village, agents: int = 140, speed: float = 1.6, retire: bool = True) -> World:
    w = World(V.W, V.H, seed=V.seed)
    wall = w.add("Wall", solid=True)
    water = w.add("Water", floor=True, deadly=True, color="#7FB2D6")
    cart = w.add("Cart", deadly=True, color="#B0584A")
    pas = w.add("Pass", floor=True, color="#D79B14")
    door = w.add("Door", solid=True, unlocked_by=pas, color="#9B7B4B")
    parts = [w.add(n, color=c) for n, c in (("Part A", "#D79B14"), ("Part B", "#8A5CC2"), ("Part C", "#1798AA"))]
    shop = w.add("Workshop", floor=True, color="#E2552D")
    fest = w.add("Festival", floor=True, color="#1E9E78")
    w.floor[V.kind == WATER] = water.id
    w.obj[np.isin(V.kind, SOLID)] = wall.id
    w.obj[np.isin(V.kind, (BRIDGE, GATE))] = door.id
    per = {}
    for s in V.stages:
        x, y = s["cell"]
        if s["kind"] == "fetch":
            k = per.get(s["barrier"], 0); per[s["barrier"]] = k + 1
            w.obj[y, x] = parts[k].id
        elif s["kind"] == "workshop": w.floor[y, x] = shop.id
        elif s["kind"] == "final": w.floor[y, x] = fest.id
    sp = w.species("Traveller", count=agents, speed=speed, color="#3D5BD9")
    sx, sy = V.start
    w.start_area((sx - 1, sy - 1, sx + 1, sy + 1))
    sp.require(DONE).prefer(PROGRESS).prefer(FAST, weight=.6)
    w.village, w.village_retire, w.pass_id, w.cart_id = V, retire, pas.id, cart.id
    w._touch()
    return w


class Quest:
    """Per-simulation puzzle state: stage of every agent, quest-arrow fields, carts."""

    def __init__(self, sim, V: Village, retire: bool = True):
        self.V, self.retire = V, retire
        S, H, W = len(V.stages), V.H, V.W
        self.S = S
        self.D = np.full((S, H * W), 1e6, np.float32)
        self.G = np.zeros((S, H * W, 2), np.float32)
        self.dstart = np.ones(S, np.float32)
        prev = V.start
        for s, stg in enumerate(V.stages):
            ok = V.passable(stage_open(V, s))
            D = bfs(ok, stg["cell"])
            self.D[s] = np.where(np.isfinite(D), D, 1e6).ravel()
            self.G[s] = gradient(D, ok).reshape(-1, 2)
            self.dstart[s] = max(1.0, float(D[prev[1], prev[0]]) if np.isfinite(D[prev[1], prev[0]]) else 1.0)
            prev = stg["cell"]
        self.goal = np.array([s["cell"] for s in V.stages], np.float32) + 0.5
        self.kind = np.array([_KIND[s["kind"]] for s in V.stages], np.int8)
        cap = sim.cap
        self.stage = np.zeros(cap, np.int32); self.best = np.zeros(cap, np.float32)
        self.done = np.zeros(cap, bool); self.done_t = np.full(cap, -1, np.int32)
        self.pass_id, self.cart_id = sim.world.pass_id, sim.world.cart_id
        self._a = (-1, None, 0)
        self._carts = [None] * len(V.carts)
        self._move_carts(sim, 0)

    def _grow(self, sim):
        if len(self.stage) < sim.cap:
            for nm, fv in (("stage", 0), ("best", 0), ("done", False), ("done_t", -1)):
                a = getattr(self, nm); b = np.full(sim.cap, fv, a.dtype); b[:len(a)] = a; setattr(self, nm, b)

    def _move_carts(self, sim, t):
        W = self.V.W
        for i, c in enumerate(self.V.carts):
            old = self._carts[i]
            if old is not None and sim.obj[old] == self.cart_id: sim.obj[old] = 0
            x, y = self.V.cart_cell(c, t)
            self._carts[i] = y * W + x
            sim.obj[y * W + x] = self.cart_id
        return

    # -- one tick, after movement -------------------------------------------------------------------------------------
    def step(self, sim):
        self._grow(sim)
        n, S = sim.n, self.S
        self._move_carts(sim, sim.t + 1)
        cells = sim.cell[:n]
        hit = np.isin(cells, self._carts) & sim.alive[:n]
        if hit.any(): sim.alive[:n][hit] = False
        idx = np.flatnonzero(sim.alive[:n] & ~self.done[:n])
        if not len(idx): return
        s = np.minimum(self.stage[idx], S - 1)
        g = self.goal[s]
        near = np.hypot(sim.x[idx] - g[:, 0], sim.y[idx] - g[:, 1]) < REACH
        self.stage[idx[near]] += 1
        fin = self.stage[idx] >= S
        if fin.any():
            f = idx[fin]; self.done[f] = True; self.done_t[f] = sim.t
            if self.retire: sim.alive[f] = False
        live = idx[~fin]
        if len(live):
            s = self.stage[live]
            dd = self.D[s, sim.cell[live]]
            frac = np.clip(1 - dd / self.dstart[s], 0, 1)
            self.best[live] = np.maximum(self.best[live], s + np.where(dd >= 1e5, 0, frac))
            sim.tc[live, self.pass_id] = (self.kind[s] == CROSS).astype(np.int32)
        if fin.any(): self.best[idx[fin]] = S
        # an agent that is somehow not at a stage keeps its token only while crossing

    # -- the arrow -------------------------------------------------------------------------------------------------
    def arrow(self, sim, idx):
        t, key, vals = self._a
        if t == sim.t and key is not None and len(key) == len(idx) and (key[:1] == idx[:1]).all():
            return vals
        s = np.minimum(self.stage[idx], self.S - 1)
        c = sim.cell[idx]
        g, d = self.G[s, c], self.D[s, c]
        near = np.where(d >= 1e5, 0.0, 1.0 / (1.0 + d / 12.0))
        vals = np.concatenate([g, near[:, None]], 1).astype(np.float32)
        self._a = (sim.t, idx.copy(), vals)
        return vals


def quest(sim) -> Quest:
    q = getattr(sim, "quest", None)
    if q is None:
        q = sim.quest = Quest(sim, sim.world.village, getattr(sim.world, "village_retire", True))
    return q


def quest_hook(sim):
    quest(sim).step(sim)


# ---- measures and brain -------------------------------------------------------------------------------------------
PROGRESS = st.custom(lambda s: quest(s).best[:s.n], "progress", unit="stages")
DONE = st.custom(lambda s: quest(s).done[:s.n].astype(np.float32), "reached the festival", boolean=True)
FAST = st.custom(lambda s: np.where(quest(s).done[:s.n], 1.0 - quest(s).done_t[:s.n] / max(1, s.max_steps), 0.0), "speed")


def village_brain(world: World, hidden=(16,)) -> Brain:
    m = {x.name: x for x in world.materials}
    return Brain(hidden=hidden, position=False, sees=[m["Wall"], m["Water"], m["Cart"], m["Door"]],
                 senses=[sense("quest_x", lambda s, i: quest(s).arrow(s, i)[:, 0]),
                         sense("quest_y", lambda s, i: quest(s).arrow(s, i)[:, 1]),
                         sense("quest_near", lambda s, i: quest(s).arrow(s, i)[:, 2])])


def village_sampler(size=(72, 48), districts=None, agents: int = 140, fixed_seed=None, carts: float = 1.0):
    """``sampler(rng) -> World``: a brand-new village every call (or always the same one if ``fixed_seed`` is set)."""
    def sample(rng):
        seed = fixed_seed if fixed_seed is not None else int(rng.integers(1 << 30))
        return to_world(generate(seed, size, districts, carts=carts), agents)
    return sample


def village_experiment(seed: int = 0, *, hidden=(16,), agents: int = 140, steps: int = 700, maps_per_gen: int = 3,
                       size=(72, 48), districts=None, fixed_seed=None, mutation: str = "normal"):
    from ..experiment import Experiment
    rng = np.random.default_rng(seed + 7)
    sampler = village_sampler(size, districts, agents, fixed_seed)
    w0 = sampler(rng)
    return Experiment(w0, village_brain(w0, hidden), steps=steps, seed=seed, mutation=mutation, on_step=quest_hook,
                      world_sampler=sampler, maps_per_gen=maps_per_gen)


def run_village(exp, genomes, world, steps=None, retire=True):
    """Run ``genomes`` through one village. Returns the simulation and a few headline numbers."""
    world.village_retire = retire
    sp = world.species_list[0]
    sim = exp._sim([(sp, np.asarray(genomes, np.float32))], steps, world=world)
    while sim.t < sim.max_steps and sim.alive_count > 0:
        sim.step()
    q = quest(sim)
    n = sim.n
    return sim, dict(done=float(q.done[:n].mean()), progress=float(q.best[:n].mean() / q.S), stages=q.S,
                     dead=float((~sim.alive[:n] & ~q.done[:n]).mean()))
