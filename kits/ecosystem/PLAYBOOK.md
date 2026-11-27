# Ecosystem kit

1. **Pick the pond.** `cells` start with a brain, `hunters` live on them, `steps` sets the length. The world changes at one third (a drought or moving food) and again at two thirds.
2. **Pick how bodies evolve.** `none` (brains only), `traits` (size, speed, sight) or `morphology` (outline and organs).
3. **Control.** With `control=True` the same pond runs with mutation off, so any adaptation is measured against it.
4. **Check.** `check_pond`: a pond where every cell died, or one pinned at the population cap, taught nothing; the result says so.
5. **Look.** The population curve marks the world changes; the gallery and trait plots show what the survivors became.
6. **Scope.** Nobody sets a goal: survival is the only selection, and the model is a pond, not a real ecology.

**Starting points.** The pond species and their parameters in `pond.py` are this kit's references; a user's own species table goes in the project's `references/` folder.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.ecosystem.pond` (`build`, `make_body`, `run`), plus `evolab` (`World`, `OpenConfig`, `Morphology`, `Brain`, `plots`). Inspect with `inspect_api("kits.ecosystem.pond")`.
