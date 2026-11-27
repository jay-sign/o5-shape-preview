# Creature morphology kit

1. **Pick the world.** `roughness` (0 flat to 0.6 m of relief) and `gravity` (Earth 9.81, Mars 3.71, Moon 1.62). The field is 24 m long and flat for the first few metres so the creature can stand.
2. **Pick the search.** `cma` (fast convergence), `ga` (robust, simple), `map_elites` (a gallery of different body plans by mass and limb count).
3. **Draft.** A few generations with a small population show whether the terrain is walkable at all (about 10 s). The default run is about a minute.
4. **Look.** Read the progress curve and the held-out table: the winner is judged on terrains the search never saw, against the agentforge default body.
5. **Film.** `film=true` replays the saved MuJoCo trajectory in Blender with `quality='fast'`. Physics stays MuJoCo's.
6. **Honest scope.** Bodies are agentforge's capsule creatures driven by one open-loop oscillator (plus an evolved frequency). They learn to stand and shuffle forward, not to run.

**Camera and length.** `references/film.json` (`cam_distance`, `orbit_deg`, `max_frames_fast`, `max_frames_cinematic`); a copy in the project's `references/` overrides the bundled one.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.creature_morphology.terrain` (`bounds`, `split`, `terrain_heights`, `build_xml`, `rollout`, `fitness`), `kits.creature_morphology.search` (`evolve`), plus `agentforge` (`MorphologyGenome`, `CMAES`, `GeneticAlgorithm`, `MAPElites`). Inspect with `inspect_api("kits.creature_morphology.terrain")`.
