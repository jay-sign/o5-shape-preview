"""A pond of single-celled life. Watch a population adapt as the environment changes under it.

Cells eat algae, drift, divide when well fed and die when starved or hunted. Nothing tells them what to do:
the only 'rule' is the world. Every ~8000 steps the world changes (a nutrient bay moves, acid spreads, a drought
hits) and the population has to re-adapt through mutation and selection alone.
"""
import sys
import numpy as np
import petrilab as pt

EPOCHS = [(0, "Calm pond"), (8000, "Bay moves, acid spreads"), (16000, "Drought")]


def build(seed=0, mutation="normal", body=None):
    w = pt.World(56, 36, energy=True, drain=0.3, seed=seed)
    rock = w.add("Rock", solid=True)
    algae = w.add("Algae", edible=True, energy=38, regrow=500, color="#1E9E78")
    bay = w.add("Nutrient bay", floor=True, color="#1E9E78")
    acid = w.add("Acid", floor=True, energy=-0.9, color="#E2552D")
    w.border(rock)
    for x, y, a, b in [(12, 8, 14, 11), (40, 22, 43, 25), (26, 28, 29, 30)]:
        w.fill(rock, (x, y, a, b))
    w.scatter(algae, 50)
    cell = w.species("Cell", count=110, color="#3D5BD9")
    hunter = w.species("Hunter", count=8, speed=0.85, color="#E2552D")
    algae.only_for = [cell]                      # hunters cannot eat algae: they live on cells
    w.interact(hunter, cell, kill=True, gain=40)

    def paint(sim, region, mat):
        x0, y0, x1, y1 = region
        sim.floor.reshape(sim.H, sim.W)[y0:y1 + 1, x0:x1 + 1] = mat.id

    state = dict(rate=6)

    def environment(sim):
        t = sim.t
        fl = sim.floor.reshape(sim.H, sim.W)
        if t == 0:
            paint(sim, (2, 2, 17, 33), bay); paint(sim, (24, 8, 32, 26), acid)
        if t == EPOCHS[1][0]:
            fl[fl == bay.id] = 0; paint(sim, (38, 2, 53, 33), bay); paint(sim, (2, 18, 22, 33), acid); paint(sim, (24, 8, 32, 26), acid)
        if t == EPOCHS[2][0]:
            fl[fl == acid.id] = 0; paint(sim, (24, 4, 30, 14), acid); state["rate"] = 16
        if t % state["rate"] == 0:                       # the bay grows algae steadily
            cells = np.flatnonzero((sim.floor == bay.id) & (sim.obj == 0))
            if len(cells): sim.obj[int(sim.rng.choice(cells))] = algae.id

    brain = pt.Brain(hidden=(12,), position=False, energy=True, sees=[algae, acid, rock, cell, hunter], body=body)
    exp = pt.Experiment(w, brain, mode="open", mutation=mutation, seed=seed, on_step=environment,
                        open=pt.OpenConfig(reproduce_at=140, child_cost=60, cap=170, rescue_below=4))
    return exp, dict(algae=algae, bay=bay, acid=acid, cell=cell, hunter=hunter)


def run(exp, parts, steps, every=250, snap_at=(), snap_fn=None):
    """Run and record one row of numbers every ``every`` steps (and optional snapshots)."""
    sim = exp.last_open or exp._sim([(s, exp.spec.random_genomes(s.count, exp.rng)) for s in exp.world.species_list], steps=10 ** 9, open_mode=True)
    exp.last_open = sim
    rows, last_birth, last_eat = [], 0, 0
    for i in range(steps):
        sim.step()
        if snap_fn and sim.t in snap_at:
            snap_fn(sim)
        if sim.t % every == 0:
            a = sim.alive[:sim.n] & (sim.sp[:sim.n] == parts["cell"].id)
            idx = np.flatnonzero(a)
            on_acid = float((sim.floor[sim.cell[idx]] == parts["acid"].id).mean()) if len(idx) else 0
            rows.append(dict(t=sim.t, cells=len(idx), hunters=int((sim.alive[:sim.n] & (sim.sp[:sim.n] == parts["hunter"].id)).sum()),
                             age=float(sim.life[idx].mean()) if len(idx) else 0, energy=float(sim.e[idx].mean()) if len(idx) else 0,
                             acid=on_acid * 100, births=sim.births - last_birth, eaten=int(sim.eaten[parts["algae"].id]) - last_eat))
            last_birth, last_eat = sim.births, int(sim.eaten[parts["algae"].id])
        if sim.t % 4000 == 0:
            print(f"  step {sim.t:>6}  cells {rows[-1]['cells']:>3}  hunters {rows[-1]['hunters']:>2}  age {rows[-1]['age']:>5.0f}", file=sys.stderr, flush=True)
    return sim, rows


def forage_test(exp, parts, genomes, steps=700, reps=3):
    """Drop a fixed set of cell brains into a fresh calm pond (no births) and count algae eaten per cell."""
    out = []
    for r in range(reps):
        sim = exp._sim([(parts["cell"], genomes)], steps=steps)
        for _ in range(steps): sim.step()
        out.append((sim.eaten[parts["algae"].id] / len(genomes), sim.alive[:sim.n].mean() * 100))
    return np.mean(out, 0)


if __name__ == "__main__":
    import json, pickle
    mode = sys.argv[1] if len(sys.argv) > 1 else "normal"          # "normal" evolves; "none" is the no-mutation control
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 24000
    exp, parts = build(seed=1, mutation=mode)
    from petrilab.render import render_sim
    snaps = {}
    def snap(sim):
        snaps[sim.t] = render_sim(sim, theme_name="light", scale=14, legend=False, labels=False)
    sim, rows = run(exp, parts, steps, snap_at=(300, 7900, 15900, steps - 1), snap_fn=snap)
    cell_g = sim.G[:sim.n][sim.alive[:sim.n] & (sim.sp[:sim.n] == parts["cell"].id)].copy()
    fresh = exp.spec.random_genomes(len(cell_g), np.random.default_rng(5))
    res = dict(rows=rows, evolved=forage_test(exp, parts, cell_g).tolist(), fresh=forage_test(exp, parts, fresh).tolist())
    json.dump(res, open(f"pond_{mode}.json", "w"))
    pickle.dump(dict(snaps={k: v for k, v in snaps.items()}, cell_g=cell_g), open(f"pond_{mode}.pkl", "wb"))
    if mode == "normal":
        sim2 = sim
        from petrilab.playground import export_replay
        export_replay(sim2, "pond_replay.html", steps=360, title="Pond: after 24,000 steps of evolution")
        from petrilab.render import record_gif
        record_gif(sim2, "pond.gif", steps=240, every=2, scale=13, theme_name="dark", title="The evolved pond", subtitle=f"step {sim2.t}")
