# Chain reaction kit

1. **Pick the path.** `straight`, `curve`, `ramp` (a slope up to a raised plateau), `stairs` (treads that climb).
2. **Pick the spacing.** `spacing_ratio` is centre-to-centre distance over domino height: 0.5-0.9 carries a chain, wider stalls. `search=True` tries a range and keeps the most reliable one.
3. **Draft.** The MuJoCo run takes about a second; `check_chain` says whether the bell rang.
4. **Look.** Film with `quality='fast'`, open a still, adjust, film again.
5. **Final.** `quality='cinematic'`.

Physics is plain rigid-body MuJoCo: a ball rolls down a short ramp and nothing is pushed by script afterwards.

**Camera and length.** `references/film.json` (`cam_distance`, `orbit_deg`, `max_frames_fast`, `max_frames_cinematic`); a copy in the project's `references/` overrides the bundled one.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.chain_reaction.build` (`waypoints`, `build_chain`, `simulate`), `shape.parts` (`domino_chain`, `hinged_bell`, `ramp`), `kits.chain_reaction` check hook, and `shape_tools.film.film_trajectory`. Inspect with `inspect_api("kits.chain_reaction.build")`.
