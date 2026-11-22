"""Planet parameters -> an evolab pond with evolving traits (size, speed, sight)."""
from __future__ import annotations

import numpy as np

import libs_path  # noqa: F401


def planet_effects(p: dict) -> dict:
    g, light, temp = p["gravity"], p["light"], p["temperature"]
    return {
        "drain": 0.22 * (g / 9.81) ** 0.8 * (1 + abs(temp - 15) / 70),
        "regrow": int(np.clip(420 / max(light, 0.05), 150, 4000)),
        "speed_cap": float(np.clip((9.81 / g) ** 0.35, 0.45, 1.6)),
        "water_speed": 0.55 if p["ocean"] > 0 else 1.0,
    }


def build(planet: dict, start: dict, seed: int = 0, cells: int = 100):
    import evolab as pt
    fx = planet_effects(planet)
    w = pt.World(48, 32, energy=True, drain=fx["drain"], seed=seed)
    rock = w.add("Rock", solid=True)
    algae = w.add("Algae", edible=True, energy=40, regrow=fx["regrow"], color="#1E9E78")
    water = w.add("Water", floor=True, speed=fx["water_speed"], color="#3C78D8")
    acid = w.add("Acid", floor=True, energy=-0.9, color="#E2552D")
    w.border(rock)
    rng = np.random.default_rng(seed)
    for _ in range(4):
        x, y = int(rng.integers(6, 40)), int(rng.integers(5, 26)); w.fill(rock, (x, y, x + 2, y + 2))
    area = 46 * 30
    for mat, share in ((water, planet["ocean"]), (acid, planet["hazard"])):
        n_blobs = max(0, int(share * area / 40))
        for _ in range(n_blobs):
            x, y = int(rng.integers(2, 42)), int(rng.integers(2, 26))
            w.fill(mat, (x, y, min(x + 5, 45), min(y + 5, 29)))
    w.scatter(algae, 80)
    cell = w.species("Lander", count=cells, speed=fx["speed_cap"], color="#3D5BD9")
    body = pt.Body([pt.traits.size(init=start["size"]), pt.traits.speed(init=start["speed"]), pt.traits.sight(init=start["sight"])])
    brain = pt.Brain(hidden=(10,), position=False, energy=True, sees=[algae, acid, water, rock], body=body)
    exp = pt.Experiment(w, brain, mode="open", seed=seed, open=pt.OpenConfig(reproduce_at=140, child_cost=60, cap=150, rescue_below=4))

    period = int(np.clip(4 / max(planet["light"], 0.1), 3, 40))

    def regrow_food(sim):
        if sim.t % period == 0:
            spots = np.flatnonzero((sim.obj == 0) & (sim.floor != acid.id))
            if len(spots):
                sim.obj[int(sim.rng.choice(spots))] = algae.id
    exp.on_step = regrow_food
    return exp, {"algae": algae, "cell": cell, "acid": acid}


def run(exp, steps: int, every: int = 50, check=None):
    sim = exp.last_open or exp._sim([(s, exp.spec.random_genomes(s.count, exp.rng)) for s in exp.world.species_list], steps=10 ** 9, open_mode=True)
    exp.last_open = sim
    rows = []
    for _ in range(steps):
        sim.step()
        if sim.t % every == 0:
            idx = np.flatnonzero(sim.alive[:sim.n])
            row = {"t": sim.t, "population": len(idx)}
            for j, tr in enumerate(exp.spec.body.traits):
                row[tr.name] = float(sim.ph[idx, j].mean()) if len(idx) else float("nan")
            rows.append(row)
            if check:
                check()
    return sim, rows
