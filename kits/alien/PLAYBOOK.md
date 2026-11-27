# Alien life kit

1. **Pick the planet.** A preset (`mars`, `titan`, `super_earth`, `venus`, `ocean_world`) or your own gravity, light, temperature, ocean and hazard shares.
2. **Pick the starting creature.** `size`, `speed`, `sight` of the creature that lands (default: an Earth cell-like forager). The same creature also lives on Earth as the control.
3. **How the planet acts.** Gravity raises the energy cost of moving and caps top speed; light sets how fast food regrows; temperature away from 15 C raises the metabolic drain; ocean cells slow walkers; hazard is the acid share of the surface.
4. **Draft.** 3000 steps take about 15 s. **Look** at the trait curves and the portraits: what changed against the Earth control is the planet's effect.
5. **Scope.** Bodies evolve three traits (size, speed, sight) plus the brain; the planet model is the table above, not a climate simulation.

**Your own planets.** Save `references/planets.json` in the project (same shape as the bundled one: `gravity`, `light`, `temperature`, `ocean`, `hazard` per planet); the names then work as `planet=`. Yours add to or replace the bundled ones.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.alien.world` (`planet_effects(p)`, `build(planet, start, seed, cells)`, `run(exp, steps, every, check)`) + `evolab` (`Body`, `Trait`, `Experiment`, `plots`). Inspect exact signatures via `inspect_api("kits.alien.world")`.
