# Impact kit

1. **Choose mode.**
   - **`bumper` (default):** Compares bumper absorbers (`none`, `foam`, `crumple`) in MuJoCo (`mass` 50–40000 kg, `speed` 2–60 m/s, `depth` 0.2–1.5 m). Searches strengths to minimize peak deceleration without bottoming out. Ideal constant crush force is `m v² / 2d`.
   - **`structural_crush`:** Drops a heavy rigid block (`block_mass` kg from `drop_height` m) onto a voxelized 3D elastoplastic car chassis (`kits.impact.crush`, calibrated to FMVSS-216 roof strength) and measures roof intrusion, plastic energy absorbed, glass fracture, and contact force (with optional Cycles mesh-bound render & HUD film).
2. **Check.** `check_impact`: 1D peak deceleration under 40 g and not bottomed out; 3D roof crush intruding < 0.65 m and strength-to-weight benchmarked.
3. **Slow motion.** Both modes film in slow motion (10x in bumper MuJoCo; speed-ramped 24 fps Cycles+HUD in `structural_crush`).

**References:** Read `film` (`cam_distance`, `orbit_deg`, `max_frames_*`) and `structural_crush` via `read_reference`. Custom car `.glb` / `.npz` in project `references/` overrides bundled assets.

**Open reference entrypoints (`run_script` / `run_experiment`):**
- 1D absorber rig: `kits.impact.model` (`design`, `build`, `run`), `shape.parts.payload_container`, `shape_tools.film`.
- 3D structural lattice crush: `kits.impact.crush` (`build_structure`, `roof_crush_test`, `simulate`, `run_structural_crush`, `save`), `kits.impact.car_model`, `kits.impact.crush_render`, `kits.impact.crush_film`. Inspect with `inspect_api("kits.impact.crush")`.
