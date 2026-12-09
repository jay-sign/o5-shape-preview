# Slime & Obstacle Race Kit

This kit drives 3D obstacle-course evolution studies with interactive Three.js replay pages:

1. **Choose `mode`:**
   - **`slime` (default):** Soft-body 8x5x4 breathing muscle-cell lattice slimes (`Amoeba`, `Worm`, `Sheet`, `Tower`, `Starfish`) evolving across ripples, stairs, trench, rubble, climb, and cliff hazards (`agentforge.evolve.slime`).
   - **`spine_creatures`:** Articulated multi-segment spine-and-legged MuJoCo creatures evolving across rough obstacle zones (`agentforge.evolve.creatures`).
2. **Draft vs Full Run:** Start with a fast draft (`generations=6..15, population=16..32`), inspect `slime_progress.png`, `slime_species.png`, and the interactive 3D replay HTML, then bump `generations` (`40..120`) and `population` (`48..96`) for diverse species winners.
3. **Read `course_obstacles`** via `read_reference` for obstacle scaling (`scale`, `difficulty`) tuning tips.

**Open reference entrypoints (`run_script` / `run_experiment`):** `agentforge.evolve.slime` (`evolve_slimes`, `make_course`, `build_sdf`, `build_slime_page`), `agentforge.evolve.creatures` (`evolve_creatures`, `make_course`), `agentforge.evolve.creature_page.build_creature_page`.
