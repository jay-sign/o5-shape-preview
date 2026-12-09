# Soft-Body Creatures & Gait Lab Kit

Controls `evolab.creatures`: 6x5 cellular gel, bone, and breathing muscle spring-mass robots with selectable goals (`run`, `back`, `jump`, `reach`), neural brains (`rhythm`, `reactive`, `rhythmic`, `explorer`), and 9 terrain grounds (`flat`, `hills`, `steps`, `rubble`, `sand`, `ice`, `slope`, `hurdles`, `pits`).

1. **Draft vs Full Evolution:** Draft with `generations=6..10, pop=40` to verify morphology & ground progress, then run `generations=20..40, pop=120..240` for specialists.
2. **Generalisation:** Test `train_ground` against unseen terrains (`eval_grounds`) and export the interactive offline `gait_lab.html` browser workbench + optional `creatures_race.mp4` video.
3. **Read `gait_terrains`** via `read_reference` for terrain friction/obstacle combinations.

**Open reference entrypoints (`run_script` / `run_experiment`):** `evolab.creatures` (`Lab`, `Ground`, `Creature`, `gait_page`, `compare`, `GROUNDS`, `GOALS`, `BRAINS`), `evolab.creatures.video` (`Panel`, `render_video`).
