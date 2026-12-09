# Blender physics kit

1. **Pick the scenario.** `tower_collapse`, `rigid_body_drop`, `vehicle_drive`, `room_shake` / `room_spin`, `classroom_spin`, or a `preset` starter (`camper_highway`, `classroom`, `orbital_deck`). A scene the user supplies (in the project world or `references/`) is used as it is; when no scene is loaded, `vehicle_drive` defaults to `camper_highway` and `classroom_spin` defaults to `classroom`.
2. **Pick the look.** `lighting` (`golden_hour`, `golden_classroom`, `orbital`, `noon`, `studio`, `overcast`, `night`), `floor`, `palette`, camera mode (`hero`, `orbit`, `wide`, `top`, `chase`, `side`). Defaults suit each scenario.
3. **Draft.** `quality='draft'` (640x360) runs the physics once, probes three tiny frames and corrects exposure and framing.
4. **Look.** Open a still. Read `lookdev_recipes` and `camera_and_lighting` via `read_reference` for chase-cam jerk and enclosure hull tips. If the subject is small or cut off, change `object_count`, camera mode or `time_scale` and draft again.
5. **Final.** `quality='preview'` (1280x720) or `'final'` (1920x1080). The built-in check reads the stills for exposure, contrast and subjects in frame.

Tools: `shape_tools/stage.py` (lighting, sky, floor, camera direction, probe-and-fix, checks), `shape_tools.scene.light`, `shape_tools.materials`, `kits.blender_physics.presets`.

**Open reference entrypoints (`run_experiment`):** `workflows.blender_visual_physics` (`BlenderVisualPhysicsWorkflow`), `kits.blender_physics.presets` (`build_preset`, `STARTERS`), `shape_tools.stage`, `shape.parts`, `kernel.mujoco.simulate`. Do not invoke raw `bpy` in `run_script`; use `run_visual_physics`, `render_cinematic_replay`, or `run_experiment`.
