# Crowd kit

1. **Pick the room.** `layout` is `none`, `pillars`, `partition` (a wall with one gap) or `corridor`; `width` and `height` are grid cells and the exit is on the right-hand wall.
2. **Pick the people and strategies.** `people` start in the left third of the room. `greedy` steps toward the exit and gets stuck behind walls; `shortest_path` plans around them.
3. **Run seeds.** Each strategy is run on the same seeds; completion rate and mean ticks are compared. A run that does not clear within `max_steps` counts at the cap.
4. **Check.** `check_crowd`: a strategy that clears nobody means the layout has no reachable exit.
5. **Look.** The HTML replays show the grid frame by frame; open one to see where people jam.
6. **Scope.** A grid model of movement, not a crowd-dynamics model of pushing or panic.

**Starting points.** The policies in `policies.py` (and the cityflow templates for the place) are this kit's references; a user's layout or place goes in the project's `references/` folder.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.crowd.policies` (`greedy`, `shortest_path`, `layout(kind, width, height)`), `agentforge` (`Agent`, `GridEvacuation`, `RulePolicy`, `Simulation`), and `cityflow` (`City`). Inspect with `inspect_api("kits.crowd.policies")`.
