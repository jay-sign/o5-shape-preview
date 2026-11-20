"""How do agents learn to survive if only the left side may reproduce?"""
import petrilab as pt
from petrilab import stats as st

world = pt.World(40, 26)
wall = world.add("Wall", solid=True)
safe = world.add("Left half", floor=True, color="#2FA36B")
world.border(wall)
world.fill(safe, (1, 1, 19, 24))

agent = world.species("Agent", count=100)
agent.require(st.alive(), st.ends_on(safe))

exp = pt.Experiment(world, pt.Brain(hidden=(8,)), steps=300, seed=1)
exp.train(40)

exp.plot_progress("progress.png")
exp.render("final.png", highlight=True)
exp.gif("final.gif")
exp.playground()          # then click around: paint walls, drop agents, scrub generations
