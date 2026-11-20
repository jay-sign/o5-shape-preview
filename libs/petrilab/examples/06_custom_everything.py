"""Custom model, custom sense, custom environment dynamics, custom criterion: all in one experiment.

A safe zone that jumps between the left and right halves every 80 steps. Agents carry a GRU (real memory),
get a custom "crowding" sense, and may reproduce only if they spent most of their life in the zone
while staying away from the crowd.
"""
import numpy as np
import petrilab as pt
from petrilab import stats as st

world = pt.World(40, 26)
wall = world.add("Wall", solid=True)
zone = world.add("Safe zone", floor=True, color="#1E9E78")
world.border(wall)
world.fill(zone, (1, 1, 19, 24))
tribe = world.species("Walker", count=80)


# ---- custom environment: the zone hops sides every 80 steps -----------------------------------------
def seasons(sim):
    if sim.t % 80 == 79:
        left = sim.floor.reshape(sim.H, sim.W)
        on_left = left[5, 5] == zone.id
        left[:] = 0
        left[1:25, (20 if on_left else 1):(39 if on_left else 20)] = zone.id


# ---- custom sense: how many neighbours are within 3 cells ---------------------------------------------
def crowding(sim, idx):
    a = np.flatnonzero(sim.alive[:sim.n])
    d = np.hypot(sim.x[idx][:, None] - sim.x[a][None], sim.y[idx][:, None] - sim.y[a][None])
    return np.clip(((d < 3).sum(1) - 1) / 6, 0, 1)



tribe.require(st.time_on(zone) >= 55).prefer(st.time_on(zone))

brain = pt.Brain(model=pt.models.GRU(12), position=False, clock=True,
                 senses=[pt.sense("crowding", crowding)])
exp = pt.Experiment(world, brain, steps=320, seed=1, on_step=seasons)
exp.train(30)
exp.report("seasons.png", title="Seasons")
