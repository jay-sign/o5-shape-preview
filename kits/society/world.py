"""One evolab world, three rule sets: sharing, raiding, hoarding."""
from __future__ import annotations

import numpy as np

import libs_path  # noqa: F401

RULES = ("sharing", "raiding", "hoarding")
GIVE, RANGE = 12.0, 1.6


def _nearest(sim, idx, radius=RANGE):
    """Index (into the sim arrays) of the nearest other living agent within ``radius`` for each agent in ``idx``, or -1."""
    live = np.flatnonzero(sim.alive[:sim.n])
    if len(live) < 2:
        return np.full(len(idx), -1)
    dx = sim.x[idx][:, None] - sim.x[live][None, :]
    dy = sim.y[idx][:, None] - sim.y[live][None, :]
    d2 = dx * dx + dy * dy
    d2[idx[:, None] == live[None, :]] = np.inf
    j = d2.argmin(1)
    return np.where(d2[np.arange(len(idx)), j] < radius * radius, live[j], -1)


def _give(sim, idx, v):
    act = idx[(v > 0.3) & (sim.e[idx] > 40)]
    if len(act):
        tgt = _nearest(sim, act)
        ok = tgt >= 0
        sim.e[act[ok]] -= GIVE
        np.add.at(sim.e, tgt[ok], GIVE * 0.9)                # a little is lost in the handover


def _take(sim, idx, v):
    act = idx[v > 0.3]
    if len(act):
        tgt = _nearest(sim, act)
        ok = tgt >= 0
        amount = np.minimum(GIVE, np.maximum(sim.e[tgt[ok]], 0))
        np.add.at(sim.e, tgt[ok], -amount)
        np.add.at(sim.e, act[ok], amount * 0.8)              # theft is lossy too


def build(rule: str, seed: int = 0, agents: int = 60, scarcity: float = 0.6):
    import evolab as pt
    if rule not in RULES:
        raise ValueError(f"rule must be one of {RULES}")
    w = pt.World(40, 28, energy=True, drain=0.2, seed=seed)
    rock = w.add("Rock", solid=True)
    food = w.add("Food", edible=True, energy=45, regrow=int(60 + 500 * scarcity), color="#1E9E78")
    w.border(rock)
    for x, y, a, b in [(10, 6, 12, 10), (26, 16, 29, 18)]:
        w.fill(rock, (x, y, a, b))
    w.scatter(food, int(120 * (1.1 - scarcity) + 40))
    folk = w.species("Folk", count=agents, color="#3D5BD9")
    actions = {"sharing": [pt.action("give", _give)], "raiding": [pt.action("take", _take)], "hoarding": []}[rule]
    brain = pt.Brain(hidden=(10,), position=False, energy=True, sees=[food, rock, folk], actions=actions)
    exp = pt.Experiment(w, brain, mode="open", seed=seed, open=pt.OpenConfig(reproduce_at=130, child_cost=55, cap=140, rescue_below=3))
    return exp, {"food": food, "folk": folk}


def gini(x) -> float:
    x = np.sort(np.clip(np.asarray(x, float), 0, None))
    if len(x) == 0 or x.sum() == 0:
        return 0.0
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))


def run(exp, parts, steps: int, every: int = 50, check=None):
    sim = exp.last_open or exp._sim([(s, exp.spec.random_genomes(s.count, exp.rng)) for s in exp.world.species_list], steps=10 ** 9, open_mode=True)
    exp.last_open = sim
    rows = []
    for _ in range(steps):
        sim.step()
        if sim.t % every == 0:
            idx = np.flatnonzero(sim.alive[:sim.n])
            e = sim.e[idx]
            rows.append({"t": sim.t, "population": len(idx), "mean_energy": float(e.mean()) if len(e) else 0.0, "gini": gini(e), "births": int(sim.births)})
            if check:
                check()
    return sim, rows
