"""No selection rule at all: agents eat, breed when well fed, starve otherwise."""
import petrilab as pt

world = pt.World(40, 26, energy=True, drain=0.3)
wall = world.add("Wall", solid=True)
food = world.add("Food", edible=True, energy=40, regrow=120, color="#2FA36B")
world.border(wall); world.scatter(food, 80)
world.species("Forager", count=40)

exp = pt.Experiment(world, pt.Brain(position=False, energy=True), mode="open",
                    open=pt.OpenConfig(reproduce_at=140, child_cost=60, cap=140))
exp.run_open(20_000)
exp.plot_open("economy.png")
exp.playground()
