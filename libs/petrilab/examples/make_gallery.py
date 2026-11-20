"""Regenerates every image in docs/. Takes a couple of minutes."""
import os
import petrilab as pt

out = os.path.join(os.path.dirname(__file__), "..", "docs")
os.makedirs(out, exist_ok=True)

for name, gens, title in [("left_side_survives", 30, "Left side survives"), ("flocking", 25, "Flocking"),
                          ("predators_and_prey", 30, "Predators and prey")]:
    exp = getattr(pt.templates, name)(seed=3)
    exp.train(gens, verbose=False)
    exp.report(f"{out}/report_{name}.png", title=title)
    if name == "predators_and_prey":
        exp.report(f"{out}/report_{name}_dark.png", title=title, theme_name="dark")
        exp.gif(f"{out}/predators.gif", steps=160, theme_name="dark", title=title)
        exp.plot_brain(f"{out}/brain.png")
exp = pt.templates.key_and_door(seed=1)
from petrilab.render import render_sim
s = exp.simulate(None)
for _ in range(25): s.step()
render_sim(s, f"{out}/key_and_door.png", title="Key and door", subtitle="untrained brains, step 25")
