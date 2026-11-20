"""Draw a world with text, then give it rules."""
import petrilab as pt
from petrilab import stats as st

rows = ["####################",
        "#S...#.........#...#",
        "#....#.###.###.#.G.#",
        "#....#.#.....#.#...#",
        "#......#.###.#.....#",
        "####################"]
world = pt.World.from_ascii(rows, {
    "#": dict(name="Wall", solid=True),
    "G": dict(name="Goal", floor=True, color="#2FA36B"),
    "S": "start"})
goal = world.materials[1]
world.species("Walker", count=100).require(st.ends_on(goal)).prefer(-st.first_reach(goal))
exp = pt.Experiment(world, pt.Brain(position=False, compass=[goal]), steps=250, seed=0)
exp.train(30)
exp.render("walker.png", highlight=True)
