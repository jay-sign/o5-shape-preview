# City & Venue Dispersal Kit

This kit equips agents for **urban traffic intervention, street-layout design, and post-event stadium dispersal** built on `cityflow`.

## Workflows in This Family

- **Stadium Night (`run_stadium_event` / `kit = "city"`):** Compares post-event crowd dispersal playbooks (`baseline`, `staged`, `oneway`, `relief`, `shuttle`, `playbook`) with IDM microsimulation on a real OpenStreetMap venue (`place="Wembley Stadium, London"`) or offline `place="demo"`, producing a comparison table, clearance chart, and an interactive offline 2D/3D Three.js viewer (`stadium_night.html`).
- **City Traffic What-If (`run_city_whatif`):** Compares a single baseline against road closures, widening, roundabouts, retimed signals, or incidents on any OSM place or synthetic template (`demo`, `grid`, `radial`, `roundabout`, `parking_lot`, `interchange`, `campus`).
- **Layout Designer (`design_layout`) & Custom Graph Comparison (`run_traffic_comparison`):** Invents a new district/campus/car park from scratch or benchmarks user-supplied graph edits.

## Stadium Night Rules of Thumb

1. **Draft vs Full Run:** Start with `plans="baseline,staged,shuttle"` (or full 6 plans without `stress=true`) to check demand scaling and road connectivity first. Turn on `stress=true` only when asked for bad-night sensitivity robustness.
2. **Real Venues vs Offline Demo:** When network is unavailable or in scripted/CI environments, use `place="demo"`. For real cities, pass `radius` (1200–2500 m) large enough to include arterial exits and metro/rail stops.
3. **Reading Metrics Honestly:** Report `clear90_min` (minutes until 90% of attendees are home), `p90_wait_min` (worst car-park queue delay), `peak_queue`, and `near_speed_kmh`. Note that travel demand and mode share (`car`, `shuttle`, `transit`, `walk`) are modelled assumptions (`check_city`).
4. **References:** Read `dispersal_presets` and `network_edits` via `read_reference`.

## Open reference (`run_script` / `run_experiment`)

`cityflow.event` (`make_stadium_district`, `run_event`, `run_stress`, `stadium_of`, `set_stadium`, `PLANS`), `cityflow.site` (`fetch_site`, `stadium_from_elements`), `cityflow.stadium_page` (`build_stadium_page`), `cityflow` (`City`, `assign`, `simulate`, `compare`, `render_png`, `render_video`). Inspect via `inspect_api("cityflow.event")`.
