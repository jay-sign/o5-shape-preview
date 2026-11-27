# Origin kit

1. **Start simple.** The founders are plain cells: a round body with no organs, a small brain, living in an open-ended pond (energy, birth, death).
2. **Add pressure.** Hunters, a moving food bay, spreading acid and a drought arrive in three epochs. Complexity is not rewarded directly; selection favours whatever survives.
3. **Measure.** Mean organs per cell (flagella + spikes + feelers), defence, speed and sight over time, and the step at which the cell lineage first averages 1, 2 and 3 organs.
4. **Control.** The same pond with mutation switched off shows what evolution added.
5. **Draft** 6000 steps (about 10 s). **Final** 20000 steps with 3 seeds before claiming a pattern.

**Starting points.** evolab's body, hunter and cell presets are this kit's references; a user's own set-up goes in the project's `references/` folder.

**Open reference entrypoints (`run_script` / `run_experiment`):** `evolab` (`Morphology`, `OpenConfig`, `Experiment`, `plots.plot_organs`, `plots.plot_lineages`, `plots.plot_tradeoffs`) and `workflows.origin_complexity`. Inspect with `inspect_api("evolab.Morphology")`.
