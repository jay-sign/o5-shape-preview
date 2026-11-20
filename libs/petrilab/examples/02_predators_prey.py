"""Two species, two selection rules, one arms race."""
import petrilab as pt
from petrilab import stats as st

world = pt.World(40, 26)
wall = world.add("Wall", solid=True)
world.border(wall); world.fill(wall, (12, 6, 13, 13)); world.fill(wall, (26, 12, 27, 19))

prey = world.species("Prey", count=50)
pred = world.species("Predator", count=14, speed=0.85)
world.interact(pred, prey, kill=True)

pred.require(st.caught(prey) >= 2).prefer(st.caught(prey))
prey.require(st.alive()).prefer(st.distance())

exp = pt.Experiment(world, pt.Brain(position=False, compass=[prey, pred]), steps=300, seed=2)
exp.train(60)
exp.plot_progress("arms_race.png")
exp.replay("arms_race.html")        # standalone file you can send to anyone
