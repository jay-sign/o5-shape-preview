"""Evolving bodies. A pond where shape, organs and brains evolve together, through two kinds of pressure.

  steps 0 - 12,000    a calm pond. Cells graze algae in a nutrient bay. No predators.
  steps 12,000 -      hunters arrive and eat cells. Hunters have bodies too (jaws, speed, sight, spikes of their own).

Every body is grown from 29 genes (see petrilab/morphology.py). Flagella give thrust, spikes defend, feelers sense,
the outline sets drag and capacity, mouths set bite, armour trades speed for survival. Nobody tells evolution which
combination works; a cell that cannot feed or cannot escape simply does not reproduce.

    python 08_evolving_bodies.py [steps] [--control]

--control freezes the bodies (brains still evolve), so you can see what the body evolution actually changed.
Writes bodies_*.png and a replay into the current directory.
"""
import sys
import numpy as np
import petrilab as pt

EPOCHS = [(0, "calm pond"), (12000, "hunters arrive")]


def build(seed=1, control=False):
    w = pt.World(56, 36, energy=True, drain=0.3, seed=seed)
    rock = w.add("Rock", solid=True)
    algae = w.add("Algae", edible=True, energy=38, regrow=500, color="#1E9E78")
    bay = w.add("Nutrient bay", floor=True, color="#1E9E78")
    w.border(rock)
    for x, y, a, b in [(12, 8, 14, 11), (40, 22, 43, 25), (26, 28, 29, 30), (20, 16, 22, 17)]:
        w.fill(rock, (x, y, a, b))
    w.scatter(algae, 40)
    cell = w.species("Cell", count=110, color="#3D5BD9")
    hunter = w.species("Hunter", count=0, speed=0.85, color="#E2552D")
    algae.only_for = [cell]
    w.interact(hunter, cell, kill=True, gain=45)

    def environment(sim):
        t = sim.t
        fl = sim.floor.reshape(sim.H, sim.W)
        if t == 0:
            fl[2:34, 3:30] = bay.id
        if t == EPOCHS[1][0]:
            sim.introduced.add(hunter.id)
            free = np.flatnonzero(~sim.m_block[sim.obj] & ~sim.m_kill[sim.obj])
            for c in sim.rng.choice(free, 14, replace=False):
                sim._add(sim.spec.random_genomes(1, sim.rng)[0], hunter.id, (c % sim.W) + .5, (c // sim.W) + .5)
        if t % 6 == 0:
            cells = np.flatnonzero((sim.floor == bay.id) & (sim.obj == 0))
            if len(cells): sim.obj[int(sim.rng.choice(cells))] = algae.id

    if control:
        body = pt.Morphology(rate=0, organ_rate=0, duplication=0)
    else:
        body = pt.Morphology()
    brain = pt.Brain(hidden=(12,), position=False, energy=True, sees=[algae, rock, cell, hunter], body=body)
    exp = pt.Experiment(w, brain, mode="open", seed=seed, on_step=environment,
                        open=pt.OpenConfig(reproduce_at=140, child_cost=60, cap=170, rescue_below=4))
    return exp, dict(cell=cell, hunter=hunter, algae=algae)


if __name__ == "__main__":
    steps = int(next((a for a in sys.argv[1:] if a.isdigit()), 36000))
    control = "--control" in sys.argv
    tag = "control" if control else "evolving"
    exp, parts = build(seed=1, control=control)
    sim = exp.run_open(steps, verbose=True)
    import pickle
    pickle.dump(dict(log=sim.log, snaps=sim.snaps, births=sim.births), open(f"bodies_{tag}.pkl", "wb"))
    exp.gallery(f"bodies_{tag}_gallery.png")
    exp.plot_organs(f"bodies_{tag}_organs.png", epochs=EPOCHS)
    exp.plot_tradeoffs(f"bodies_{tag}_tradeoffs.png")
    exp.portrait(f"bodies_{tag}_portrait.png", points=6)
    if not control:
        from petrilab.playground import export_replay
        export_replay(sim, "bodies_replay.html", steps=300, title=f"Evolved pond, step {sim.t:,}")
    for sp in exp.world.species_list:
        for i in (0, len(sim.log) // 3, 2 * len(sim.log) // 3, len(sim.log) - 1):
            e = sim.log[i]
            if e["morph"].get(sp.id):
                print(sp.name, e["t"], e["n"][sp.id], {k: round(v[0], 2) for k, v in e["morph"][sp.id].items() if k in ("speed", "defense", "sight", "n_flagella", "n_spikes", "n_feelers", "armor", "mouth")})

    import os
    study = pt.Study.load("study.pkl") if (not control and os.path.exists("study.pkl")) else None
    if study is not None: study.report_metrics = ["cells", "speed"]
    if not control:
        exp.lab_report("bodies_report.html", title="An evolving pond", epochs=EPOCHS, study=study,
                       subtitle="Cells graze a nutrient bay; at step 12,000 hunters arrive. Bodies, brains and lineages evolve together.")
