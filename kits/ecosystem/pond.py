"""A pond of evolving cells built on evolab: algae, cells, hunters, and a world that changes under them."""
from __future__ import annotations

import numpy as np

import libs_path  # noqa: F401


def build(seed=0, mutation="normal", body=None, hunters=8, cells=110, epochs=(0, 8000, 16000)):
    import evolab as pt

    w = pt.World(56, 36, energy=True, drain=0.3, seed=seed)
    rock = w.add("Rock", solid=True)
    algae = w.add("Algae", edible=True, energy=38, regrow=500, color="#1E9E78")
    bay = w.add("Nutrient bay", floor=True, color="#1E9E78")
    acid = w.add("Acid", floor=True, energy=-0.9, color="#E2552D")
    w.border(rock)
    for x, y, a, b in [(12, 8, 14, 11), (40, 22, 43, 25), (26, 28, 29, 30)]:
        w.fill(rock, (x, y, a, b))
    w.scatter(algae, 50)
    cell = w.species("Cell", count=cells, color="#3D5BD9")
    hunter = w.species("Hunter", count=hunters, speed=0.85, color="#E2552D") if hunters else None
    algae.only_for = [cell]
    if hunter is not None:
        w.interact(hunter, cell, kill=True, gain=40)

    def paint(sim, region, mat):
        x0, y0, x1, y1 = region
        sim.floor.reshape(sim.H, sim.W)[y0:y1 + 1, x0:x1 + 1] = mat.id

    state = dict(rate=6)

    def environment(sim):
        t, fl = sim.t, sim.floor.reshape(sim.H, sim.W)
        if t == epochs[0]:
            paint(sim, (2, 2, 17, 33), bay); paint(sim, (24, 8, 32, 26), acid)
        if t == epochs[1]:                                   # the bay moves and acid spreads
            fl[fl == bay.id] = 0; paint(sim, (38, 2, 53, 33), bay); paint(sim, (2, 18, 22, 33), acid); paint(sim, (24, 8, 32, 26), acid)
        if t == epochs[2]:                                   # drought
            fl[fl == acid.id] = 0; paint(sim, (24, 4, 30, 14), acid); state["rate"] = 16
        if t % state["rate"] == 0:
            spots = np.flatnonzero((sim.floor == bay.id) & (sim.obj == 0))
            if len(spots):
                sim.obj[int(sim.rng.choice(spots))] = algae.id

    sees = [algae, acid, rock, cell] + ([hunter] if hunter is not None else [])
    brain = pt.Brain(hidden=(12,), position=False, energy=True, sees=sees, body=body)
    exp = pt.Experiment(w, brain, mode="open", mutation=mutation, seed=seed, on_step=environment,
                        open=pt.OpenConfig(reproduce_at=140, child_cost=60, cap=170, rescue_below=4))
    return exp, dict(algae=algae, bay=bay, acid=acid, cell=cell, hunter=hunter)


def make_body(kind: str, organs: float = 0.45):
    import evolab as pt
    if kind == "traits":
        return pt.Body([pt.traits.size(), pt.traits.speed(), pt.traits.sight()])
    if kind == "morphology":
        return pt.Morphology(organs=organs)
    return None


def run(exp, parts, steps, every=250, on_tick=None):
    """Run the open-ended pond, returning the sim and a row of numbers every ``every`` steps."""
    sim = exp.last_open or exp._sim([(s, exp.spec.random_genomes(s.count, exp.rng)) for s in exp.world.species_list], steps=10 ** 9, open_mode=True)
    exp.last_open = sim
    rows, last_birth = [], 0
    for _ in range(steps):
        sim.step()
        if sim.t % every == 0:
            idx = np.flatnonzero(sim.alive[:sim.n] & (sim.sp[:sim.n] == parts["cell"].id))
            h = int((sim.alive[:sim.n] & (sim.sp[:sim.n] == parts["hunter"].id)).sum()) if parts["hunter"] is not None else 0
            on_acid = float((sim.floor[sim.cell[idx]] == parts["acid"].id).mean() * 100) if len(idx) else 0.0
            rows.append(dict(t=sim.t, cells=len(idx), hunters=h, age=float(sim.life[idx].mean()) if len(idx) else 0.0,
                             on_acid_pct=on_acid, births=sim.births - last_birth))
            last_birth = sim.births
            if on_tick:
                on_tick(rows[-1])
    return sim, rows
