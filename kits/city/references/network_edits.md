# Urban Network Editing Recipes (`cityflow`)

When constructing custom urban interventions inside `run_script` or `run_experiment`:

1. **Cloning & Modifying Roads Safely**
   - Always call `alt = city.fork("intervention_name")` before modifying edges or intersections so `city` remains untouched for fair side-by-side comparison.
   - Common mutations:
     - `alt.remove_road(edge_id)` — pedestrianization, bridge closure, construction barrier
     - `alt.set_road(edge_id, lanes=..., speed=...)` — widening or speed management
     - `alt.set_intersection(node_id, "roundabout")` or `"signal"` + `alt.set_signal(node_id, cycle=90, split=0.6)`
     - `alt.add_incident(edge_id, start=60, end=660, speed_factor=0.15)`

2. **Assignment Before Microsimulation**
   - Always run `alt.assign()` before `alt.simulate(...)` so route choices adapt to the changed network geometry rather than forcing cars onto closed/congested paths unrealistically.
