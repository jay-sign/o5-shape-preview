# Impact kit

1. **Set the crash.** `mass` (kg) and `speed` (m/s): a 1200 kg car at 15 m/s (54 km/h) carries 135 kJ.
2. **Choose absorbers.** `none` (rigid wall), `foam` (spring + damper cells in series, springs back a little), `crumple` (cells that crush at a constant force, like honeycomb).
3. **Search the strength.** The workflow tries a range of strengths per absorber and keeps the lowest peak deceleration that does not bottom out. The ideal constant crush force is m v² / 2d.
4. **Check.** `check_impact`: peak deceleration under 40 g, absorber not bottomed out.
5. **Slow motion.** The impact lasts a tenth of a second; the film is recorded at 300 fps and played at 30 (10x slower).

Physics is plain rigid-body MuJoCo. The block starts with a velocity and contacts do the rest.

**Camera and length.** `references/film.json` (`cam_distance`, `orbit_deg`, `max_frames_fast`, `max_frames_cinematic`); a copy in the project's `references/` overrides the bundled one.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.impact.model` (`design(kind, mass, speed, depth, strength, cells, progressive)`, `build(d)`, `run(d, record, capture_fps, max_seconds)`), `shape.parts` (`payload_container`), and `shape_tools.film`. Inspect with `inspect_api("kits.impact.model")`.
