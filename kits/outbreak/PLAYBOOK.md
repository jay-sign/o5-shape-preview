# Outbreak kit

1. **Pick the city.** The same cityflow layouts as the traffic kit: demo, templates, a named place or one you designed. Buildings give homes (residential), workplaces (office, commercial, industrial, retail), schools and civic places (civic) and leisure places (retail, mixed).
2. **People.** Each agent has a home, a workplace or school and a leisure place, sampled by building floor area. A day has three slots: work, leisure, night at home. People mix only where they are together.
3. **Disease.** SEIR with `r0`, a latent and an infectious period. `r0` is converted to a per-contact rate by a short calibration run on this city, so the baseline reaches the R0 you asked for.
4. **Responses.** `close_schools`, `close_workplaces`, `lockdown` (a share of everyone stays home), `masks` (lower transmission), `vaccinate_hubs` (immunise the people with the most contacts first) and `vaccinate_random` (same number, chosen at random), `isolate_cases` (detected cases stay home).
5. **Compare.** Every response runs on the same seeds as the do-nothing baseline: peak, day of peak, share ever infected.
6. **Draft** 90 days with 3 seeds takes about 20 s.

**Starting points.** The cityflow templates (demo, grid, radial, campus, ...) and a named real place are this kit's references; a user's own city goes in the project's `references/` folder.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.outbreak.model` (`Population`, `build_population`, `calibrate_beta`, `simulate`) and `cityflow` (`City`). Inspect with `inspect_api("kits.outbreak.model")`.
