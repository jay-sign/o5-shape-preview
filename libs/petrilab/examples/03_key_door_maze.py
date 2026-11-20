"""Fetch a key, open the door, reach the goal. Compasses make long tasks learnable."""
import petrilab as pt
from petrilab import stats as st

world = pt.World(40, 26)
wall = world.add("Wall", solid=True)
key = world.add("Key", color="#E3A21A")
door = world.add("Door", solid=True, unlocked_by=key, color="#8B5CC8")
goal = world.add("Goal", floor=True, color="#2FA36B")
world.border(wall); world.fill(wall, (19, 1, 20, 24)); world.fill(door, (19, 11, 20, 14))
for x, y in [(8, 6), (10, 20), (14, 12), (5, 14)]:
    world.put(key, x, y)
world.fill(goal, (34, 1, 38, 24)); world.start_area((2, 2, 6, 6))

explorer = world.species("Explorer", count=120)
explorer.require(st.touches(key) >= 1, st.ends_on(goal)).prefer(-st.first_reach(goal))

exp = pt.Experiment(world, pt.Brain(position=False, compass=[key, goal]), steps=500, seed=1)
exp.train(40)
exp.plot_progress("progress.png")
print(exp.benchmark())
