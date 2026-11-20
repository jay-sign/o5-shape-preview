# petrilab

![predators and prey](docs/report_predators_and_prey.png)

Build a 2-D world, say who gets to reproduce, and watch neural-network agents evolve to fit it.
Quiet, minimalist visuals out of the box; an interactive playground in one line.

```python
import petrilab as pt
from petrilab import stats as st

world = pt.World(40, 26)
wall  = world.add("Wall", solid=True)
safe  = world.add("Left half", floor=True)
world.border(wall); world.fill(safe, (1, 1, 19, 24))

agent = world.species("Agent", count=100)
agent.require(st.alive(), st.ends_on(safe))       # only these may reproduce

exp = pt.Experiment(world, pt.Brain(hidden=(8,)), steps=300)
exp.train(40)

exp.plot_progress("progress.png")
exp.gif("final.gif")
exp.playground()                                   # live, in your browser
```

Install: `pip install -e .` (needs numpy and Pillow; `pip install -e ".[plots]"` adds matplotlib for charts).

## The model

| Piece | What it is |
|---|---|
| `World` | A grid. `add()` materials (floor zones, walls, food, lava, keys, doors), paint with `fill`, `border`, `scatter`, `put`, `maze`, or draw with `World.from_ascii`. |
| `Material` | `floor`, `solid`, `deadly`, `energy`, `edible` + `regrow`, `speed`, `unlocked_by=key`, `only_for=[species]` (who can eat it / feel its energy) |
| `Species` | `count`, `speed`, `.require(...)`, `.prefer(...)`. Several species can share a world; `world.interact(a, b, kill=, drain=, gain=)` makes them touch. |
| `Brain` | Network size (`hidden`, `memory`) and senses: 8-direction feelers (`sees`), walkable-path `compass` to materials and nearest-species tracking, `position`, `energy`, `clock`, `sprint`. |
| `Experiment` | Ties them together: `train`, `simulate`, `evaluate`, `benchmark`, `run_open`, `save/load`, and every visual below. |

### Selection in plain words

Measures (`petrilab.stats`): `alive`, `lifetime`, `distance`, `final_x`, `final_y`, `energy`, `caught(sp)`, `time_near(sp)`,
`ends_on(m)`, `time_on(m)`, `touches(m)`, `first_reach(m)`, `distance_to(m)`.

```python
a.require(st.alive(), st.touches(key) >= 1, st.ends_on(goal))   # must satisfy all
a.require(~st.ends_on(lava))                                    # must NOT
a.prefer(st.distance(), -st.first_reach(goal))                  # more distance, fewer steps
```

Each species has its own rules, so predators and prey, or any number of species, evolve side by side.
With `help_closest=True` (default) the nearest-to-qualifying agents breed when almost nobody qualifies, which gives evolution a slope to climb on hard tasks.

### Two modes

* `mode="generations"`: every life is a fixed number of `steps`; qualifiers breed. `exp.train(n)`.
* `mode="open"`: no selection rule. Agents reproduce when energy exceeds `OpenConfig.reproduce_at`, starve at zero. `exp.run_open(steps)`.

## A worked example: a pond of single-celled life

`examples/07_pond.py` is a full ecosystem in ~80 lines: cells that eat algae, divide when fed and starve otherwise; hunters that live
only on cells (`algae.only_for = [cell]`); acid pools; and a world that changes twice (a nutrient bay moves, then a drought).
Run `python examples/07_pond.py normal` for the evolving pond or `... none` for the no-mutation control.

![pond](docs/pond_story.png)

## Make it yours

Every part is replaceable. See `examples/06_custom_everything.py` for all of it in one experiment.

| You want | You write |
|---|---|
| **Your own model** | `pt.Brain(model=pt.models.GRU(12))`, or `pt.models.Recurrent`, `pt.models.MLP((16, 8), activation="relu")`, or `pt.models.Custom(forward, n_params)` where `forward(G, x)` is any batched function of a flat parameter vector per agent. |
| **Your own criterion** | `pt.custom(lambda sim: ...)`: one number per agent, then `a.require(m >= 3)` / `a.prefer(m)`. |
| **Your own world** | Paint it, generate it, or draw it in text. For rules that change over time pass `on_step=fn(sim)` to `Experiment` (moving food, seasons, events). |
| **Your own senses** | `pt.Brain(senses=[pt.sense("crowding", fn(sim, idx))])` |
| **Your own actions** | `pt.Brain(actions=[pt.action("shout", fn(sim, idx, values))])`: build, share energy, signal, anything your code does. |

Hooks get the live `Sim` (`sim.x`, `sim.y`, `sim.e`, `sim.alive`, `sim.sp`, `sim.floor`, `sim.obj`, ...). If a hook changes walls or doors,
compass directions are not recomputed; floor zones and objects are fine.

## Bodies: genotype to phenotype

Give agents a body and the genome grows a second part: a few **trait genes** in [0, 1] that decode into physical
traits, inherited and mutated like the brain. Bodies have costs, so nothing is free:

```python
body = pt.Body([pt.traits.size(), pt.traits.speed(), pt.traits.sight(),
                pt.traits.custom("fat", low=0, high=2, init=1)])     # your own trait: read it with sim.trait("fat")
exp = pt.Experiment(world, pt.Brain(energy=True, body=body), mode="open")
```

- **size** scales the drawn body, energy capacity and starting energy, contact range, and upkeep.
- **speed** moves faster and burns more energy (quadratic).
- **sight** extends how far feelers reach and costs upkeep.
- Trait mutation is separate from brain mutation (`pt.Body(..., mutation=0.07, rate=0.35)`).

```python
exp.plot_traits("traits.png")      # mean ± sd of each trait over the run, per species
exp.portrait("bodies.png")         # the median individual at several moments, redrawn from its genes
exp.plot_genotype()                # one agent: genes -> body -> metabolic cost
```

Bodies are drawn everywhere (stills, gifs, replay and live playground): radius is size, the wavy tail is speed,
the faint ring is sight. `examples/08_evolving_bodies.py` is a worked run (one seed, so read it as an
illustration of the tooling, not a general biological result).

![traits](docs/bodies_traits.png)
![portrait](docs/bodies_portrait.png)

## Morphology: shapes and organs that evolve

`pt.Morphology()` grows a body from 29 genes: an evolvable outline (egg, ellipse, lobes), six organ slots, a mouth
and an armour gene. Organs come in three kinds, chosen by a gene, so evolution can gain, lose, move and
re-purpose them. Every part has a mechanical job:

| part | what it does | what it costs |
|---|---|---|
| flagellum | thrust, best at the back | upkeep |
| spike | predators land fewer bites and get hurt trying | drag, upkeep |
| feeler | longer senses, best at the front | upkeep |
| outline | sets drag and energy capacity | bigger means hungrier |
| mouth | a predator's bite strength and reach | upkeep |
| armour | defence | slower, hungrier |

```python
brain = pt.Brain(energy=True, body=pt.Morphology())
exp = pt.Experiment(world, brain, mode="open")
exp.run_open(36000)
exp.gallery("who_lived_here.png")      # real individuals, founders vs evolved
exp.plot_organs("organs.png")          # organ counts and the abilities they add up to
exp.plot_tradeoffs("tradeoffs.png")    # morphospace: speed vs defence, coloured by time
exp.portrait("bodies.png")             # the typical individual at several moments
```

A species created with `count=0` starts empty; add its first members from an `on_step` hook
(`sim._add(...)`, then `sim.introduced.add(species.id)`) to bring in predators or invaders later.

`examples/08_evolving_bodies.py` runs a pond with hunters arriving at step 12,000 and a `--control` mode with frozen
bodies. It is one seed per condition, so read it as a demonstration of the tooling, not a general result.

![gallery](docs/bodies_evolving_gallery.png)
![organs](docs/bodies_evolving_organs.png)

## Is it real? Studies, lineages and lab reports

**Studies.** One run is an anecdote. `pt.Study` repeats an open-ended experiment over seeds for each condition (say,
evolving bodies against a frozen-body control), in parallel, and compares them honestly:

```python
def build(seed, frozen=False):
    ...
    return pt.Experiment(world, brain, mode="open", seed=seed)

study = pt.Study(build, {"evolving": {}, "frozen": {"frozen": True}}, seeds=range(5), steps=30000)
study.run(workers=4)
study.plot("cells", "cells.png", species="Cell")             # mean, 95% band, one thin line per seed
study.plot_effects(["cells", "speed", "defense"], "effects.png", species="Cell")   # forest plot
print(study.compare("cells", "Cell"))                         # bootstrap interval for the difference
study.save("study.pkl")                                       # pt.Study.load("study.pkl")
```

**Lineages.** Open-ended runs record who descended from whom. `exp.plot_lineages()` draws a Muller-style plot of the
share of each species descended from each founder, with the founders' bodies beside it. A band that swallows the plot is
a selective sweep. `sim.lineage[uid]` gives `(parent, birth step, species, phenotype)` for your own analysis.

**Lab report.** `exp.lab_report("report.html", title=..., epochs=[(12000, "hunters arrive")], study=study)` writes one
self-contained page (no network needed): numbers, a start-versus-end table with sparklines, the timeline, who lived
here, lineages, the replication section if you pass a study, an embedded replay, and the settings. Figures swap with
the light/dark toggle.

## Seeing it

| Call | Output |
|---|---|
| `exp.report("story.png")` | **one image that tells the whole story**: the world, learning curve, what the brain attends to, untrained → champions |
| `exp.render("a.png", gen=-1, highlight=True)` | still image (light/dark with `theme_name="dark"`) |
| `exp.gif("a.gif")` | animated GIF with fading trails (`trail=0` to turn off) |
| `exp.replay("a.html")` | one standalone HTML file with a scrubber, share it anywhere |
| `exp.plot_progress()`, `plot_brain()`, `plot_open()` | minimalist matplotlib figures |
| `exp.playground()` | local live app: pick a generation, restart, paint materials, drop agents, change speed. In Jupyter, leave it as the last expression. |

## Design

Everything petrilab draws follows one quiet visual language, so a screenshot from any part of the library looks like it belongs to the same object.

* **A floor plan, not a game board.** Walls are merged ink shapes (only convex corners are rounded), zones are soft tints with a hairline edge and a small-caps label. The world recedes so the agents read.
* **Agents are the only saturated things.** Species colours share one perceived lightness; a pale dot shows heading; light mode gets a soft shadow, dark mode a soft glow.
* **Warm paper in light mode, ink in dark.** One token set (`petrilab.theme`) drives PNG, GIF, charts and the HTML pages.
* **Charts label directly.** No legends, boxes or gridline clutter. Open circle = first generation; ticks along the bottom mark where the closest agents had to be let through.
* **Type is small and tabular.** Inter when it is installed, a safe sans otherwise.
* **Colour a material yourself, or don't.** Plain solids take the theme's wall ink automatically; pass `color=` for anything that should stand out.

## Templates

`pt.templates.maze_runner()`, `predators_and_prey()`, `flocking()`, `survival_economy()`, `key_and_door()`,
`left_side_survives()`, `forage_and_avoid_poison()` return ready experiments. Read `petrilab/templates.py` for compact examples; `examples/` has runnable scripts.

## Honest notes

* Agents can only react to what they sense. Long mazes and key puzzles are not solvable blind; give the brain a `compass` to the goal.
* Predator and prey keep trading wins. That is the arms race, not a bug.
* Open-ended runs are noisy; read the trend, not a single number.
* Speed: the engine is vectorised numpy, about 0.3 to 3 s per generation at default sizes. Use fewer species/agents or `steps` for quick iteration.

## Tests

`python -m pytest tests`

## Village Run (`petrilab.village`)

A procedural village generator (3–6 districts split by rivers and fences, streets, houses, forests, patrolling carts) with a
chain of puzzles per village: find parts, build a bridge at the workshop, cross, open gates, reach the festival green.
Train on a fresh set of villages every generation and test on held-out ones:

    exp = village_experiment(seed=1, maps_per_gen=4); exp.train(220)
    exp.evaluate_maps([to_world(generate(s), 40) for s in range(8_000_000, 8_000_040)])

`examples/10_village_train.py` trains; `petrilab.village.present.build(...)` writes `docs/village.html`, the animated map page.
Honest numbers from the shipped run (one seed): many-village brain finishes 41.8% on 40 held-out villages, one-village brain 13.2%, random 0%.
