# Terrain Driving Navigation Kit

Controls a 2D/3D bicycle-model autonomous vehicle equipped with 21 egocentric sensors (goal bearing/distance, vehicle speed, terrain slope lookahead at 3 m and 6 m, prior controls, and 11 lidar rangefinder beams across a 100-degree fan) navigating 40x40 m rolling heightfields and circular obstacles without memorizing maps.

1. **Choose `mode`:**
   - **`benchmark` (default):** Evaluates the bundled Evolution Strategies driver (`Driver()`) across `difficulty` (`easy`, `normal`, `hard`, `extreme`) and `worlds` random scenarios, emitting success/crash breakdown charts, top-down/3D terrain maps, animated GIF, and interactive HTML replay (`driving_replay.html`).
   - **`project_world`:** Converts the project's active 2D map (`world_2d` maze/rooms/terrain/streets or `world.png`) via `Scenario.from_project_world` and drives it.
   - **`train`:** Runs fresh or warm-started ES curriculum training (`train(..., generations=..., pop=...)`) on random heightfields, saving weights + learning curves.
2. **Read `difficulty_tiers`** via `read_reference` before sweeping harder obstacles or slope roughness.

**Open reference entrypoints (`run_script` / `run_experiment`):** `agentforge.envs.terrain_driving` (`Scenario`, `Driver`, `sim`, `viz`, `train`, `EASY`, `NORMAL`, `HARD`, `EXTREME`).
