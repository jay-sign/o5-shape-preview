# Society kit

1. **Pick two rule sets.** `sharing` (agents may give energy to a neighbour), `raiding` (agents may take energy from a neighbour), `hoarding` (no interaction: everyone lives off the land). The world, food and starting agents are identical; only the rules differ.
2. **Pick the scarcity.** `scarcity` 0.3 (plenty) to 1.0 (hard times). Hard times separate the societies fastest.
3. **Draft.** 3000 steps and 2 seeds take about 20 s. Compare population, mean energy and the Gini index of energy.
4. **Look.** The chart pairs the two societies per seed; the replay shows where agents cluster and who survives.
5. **Final.** More steps and seeds before claiming a difference; the workflow reports each seed so the spread is visible.

**Starting points.** The rule sets in `world.py` are this kit's references; a user's own rules go in the project's `references/` folder.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.society.world` (`build(rule, seed, agents, scarcity)`, `gini(x)`, `run(exp, parts, steps, every, check)`) and `evolab` (`World`, `Experiment`, `plots`). Inspect with `inspect_api("kits.society.world")`.
