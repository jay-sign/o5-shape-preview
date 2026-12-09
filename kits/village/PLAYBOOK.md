# Village Life & Generalization Kit

Controls `evolab.village`: procedurally generated multi-district settlements containing water channels, bridges/gates, roaming carts, fetch resources, workshops, and festival plazas where travellers evolve neural brains guided by a spatial quest arrow.

1. **Generalization Study (`village_life`):** Compares agents evolved across **diverse procedurally sampled villages** (`multi_village`) vs agents overfitted on a **single fixed village** (`single_village`), then evaluates both on unseen test villages!
2. **Outputs:** Produces held-out stage progression charts, generalization comparison table, and interactive offline 2D village page (`village_explorer.html`) + 3D Three.js twilight diorama (`village_diorama.html`).
3. **Read `village_presets`** via `read_reference` for map sizes, agent counts, and quest-stage tuning.

**Open reference entrypoints (`run_script` / `run_experiment`):** `evolab.village` (`generate`, `to_world`, `village_experiment`, `run_village`, `quest`), `evolab.village.present`, `evolab.village.art`.
