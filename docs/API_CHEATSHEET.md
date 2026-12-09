# o5 Shape Runtime & Library API Cheat Sheet

Use `inspect_api("<module_or_symbol>")` anytime for exact live signatures and docstrings (works in both dev and compiled release bundles).

## 1. Running Custom Scripts (`run_script`)
- **Zero boilerplate:** `evolab`, `agentforge`, `cityflow`, `o5_studio`, `kernel`, `workflows`, `kits`, and `shape` import directly — never add `sys.path` search code or write `test_import.py` probes.
- **Turn-1 ready:** `write_file`, `edit_file`, and `run_script` lazily create an experiment if none is open yet.
- **Working directory & timeout:** `scripts/*.py` runs with `cwd = experiment_dir` (write deliverables directly to `artifacts/...`, scratch to `os.environ["O5_TEMP_DIR"]` or `"temp/..."`). Default `timeout_s=300` (pass `450..900` for complex RL/evolution sweeps).
- **Pre-wired runtime & fonts:** `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `MPLBACKEND=Agg`, and bundled `IMAGEIO_FFMPEG_EXE` are already configured. In custom Pillow visuals, load bundled fonts via `o5_studio.fonts.pil("Figtree", 600, px)` (or `evolab.render.get_font(px)`) and **never render raw Unicode emojis** (`□` tofu boxes on Windows/Linux — use crisp ASCII labels + Pillow geometric shapes).
- **Network sandbox in scripts:** `run_script` and `run_evaluations` block outbound sockets. Never call live Overpass/Nominatim `cityflow.City.load(...)` inside a simulation script unless cached; use `City.synthetic()` or dedicated workflows (`generate_world_from_place`, `run_traffic_layout`, `run_city_whatif`).

## 2. `evolab` Quick Reference
```python
import evolab as el
import evolab.plots as ep

# Load existing project 2D world (world.svg / world.png) with custom styling:
w = el.World.from_project(project_dir, wall_name="Pine", wall_color="#1E5233", goal_name="Presents", goal_color="#E5A93B")
goal = w.material("Presents")  # look up created material by name

# Or build procedural world (corridor=1 gives tight winding mazes; use steps >= (W+H)*20):
w = el.World(41, 27, seed=0)
wall = w.add("Wall", solid=True, color="#1E5233")
goal = w.maze(wall, corridor=1)
alcoves = w.dead_ends(wall)    # detects pockets in BOTH corridor=1 and corridor>=2 mazes

sp = w.species("Runner", count=80, color="#C83737")
sp.require(el.ends_on(goal)).prefer(-el.first_reach(goal))
exp = el.Experiment(w, el.Brain(hidden=(8,), position=False, compass=[goal]), steps=1200, seed=0)
exp.train(generations=40)

# Uniform plotting (all plot_* functions accept title= & subtitle=):
exp.plot_progress("artifacts/progress.png", title="Maze learning curve", subtitle="41x27 corridor maze")

# Smooth H.264 MP4s, multi-gen films & interactive HTML replays (note: NEVER use imageio plugin="pyav"):
exp.mp4("artifacts/final.mp4", gen=-1, fps=24, scale=16, trail=8, title="Trained agents", theme_name="dark",
        theme_overrides={"bg": "#0B1610", "paper": "#122119"})
frames = exp.generations_frames(title="Progress across generations", scale=16, trail=6, theme_name="dark",
                                theme_overrides={"bg": "#0B1610", "paper": "#122119"})
import imageio
imageio.mimsave("artifacts/generations.mp4", frames, fps=24, macro_block_size=1, quality=8)
exp.replay("artifacts/replay.html", gen=-1, title="Interactive replay")  # note: exp.replay does NOT take theme_name
```

## 3. Publishing Structured Summaries (`o5_studio` -> `build_results_report`)
When a custom `run_script` finishes a study, call `publish_results` once so `build_results_report` and `generate_executive_deck` get clean metrics, narrative highlights, and tables:
```python
from o5_studio import publish_results

publish_results(
    finding="Dense Christmas maze solved at 100% by generation 28.",
    summary="Agents started at 0% on Gen 0, learned wall-following by Gen 12, and reached 100% solve rate across held-out seeds by Gen 28.",
    numbers=[("100%", "Final solve rate"), ("28", "Generations to 100%"), ("41x27", "Grid size")],
    tables=[{"title": "Training Summary", "header": ["Stage", "Solve Rate"], "rows": [["Gen 1", "0%"], ["Gen 28", "100%"]]}],
    next_steps="Inspect final.mp4; compare against dark baseline",
)
```
Then call `build_results_report(deck=True, images_json='["progress.png"]', videos_json='["final.mp4"]')` (leave `finding=""` so the headline & summary written by `publish_results` are kept automatically).

## 4. Domain Map Across All 17 Kits, `libs/`, & Standalone Workflows
- **17 domain kits (`kits/<name>/PLAYBOOK.md`):** `alien`, `blender_physics`, `chain_reaction`, `city`, `creature_morphology`, `crowd`, `driving`, `ecosystem`, `impact`, `origin`, `outbreak`, `robot`, `slime`, `society`, `soft_creatures`, `village`, `voting`. Read `<kit>/PLAYBOOK.md` for copyable module helpers.
- **`agentforge`:** `GridNavigation`, `GridEvacuation`, `PointNavigation`, `BipedTerrain`, `RLTask`, `PPOTrainer`, `SACTrainer`, `QLearningTrainer`, `Simulation`, `record_rollout_replay`, `CMAES`, `GeneticAlgorithm`, `MAPElites`, plus `agentforge.evolve.{slime, creatures}` and `agentforge.envs.terrain_driving`.
- **`cityflow`:** `City`, `compare`, `Comparison`, `assign`, `AssignmentResult`, `simulate`, `MicroResult`, `render_png`, `render_video`, `render_comparison_video`, `animate`, plus `cityflow.{event, site, micro, stadium_night, stadium_page}`.
- **`evolab`:** `World`, `Species`, `Brain`, `Body`, `Experiment`, `Study`, plus `evolab.creatures` (soft-body Gait Lab) and `evolab.village` (puzzle villages + 3D/2D live viewers).
- **`kernel.lab` & `kernel.world_*` & `shape.parts`:** `kernel.lab.{policy, creature, evolution, society, traffic, flood, epidemic, planets, trajectory}`, `kernel.world_2d` (incl. `electorate` / `kernel.world_electorate`), and `shape.parts.{payload_container, shear_building, ground_shaker, domino_chain, hinged_bell, ramp, box, ball}`.
- **Kit helpers (`kits.*`):** `kits.impact.{car_model, crush, crush_render, crush_film}`, `kits.robot.{parkour, parkour_scene, mjx_parkour}`, `kits.blender_physics.presets` (`camper_highway`, `classroom`, `orbital_deck`).
- **`o5_studio`:** `build_toolkit`, `publish_results`, `Workspace`, `resolve`, `THEMES`, `fonts.pil`.
