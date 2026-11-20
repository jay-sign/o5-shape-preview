# urbansim

Build or download **any** layout (a city, a village, an airport, a campus, a car park, a factory yard, a
junction you invent), edit it however you like, and simulate the traffic. CPU only, free data, no API keys.

```bash
pip install -r requirements.txt          # numpy, scipy, matplotlib, pillow, requests   (or: pip install -e .)
python examples/launch_gui.py            # graphical interface (Linux: sudo apt install python3-tk)
python examples/quickstart.py            # scripted tour on the offline demo city
```
Optional: `pip install eclipse-sumo` (SUMO engine) and `ffmpeg` on PATH (.mp4 export).

## If place search or download fails

1. Run `python -c "import urbansim; urbansim.diagnose()"` (or the GUI button *Place > Test search and map servers*).
   It reports whether **your** connection can reach each of the two OpenStreetMap servers. Search uses OpenStreetMap Nominatim and map data uses
   one Overpass server (override with env var `URBANSIM_OVERPASS`); big areas are split into smaller requests.
2. Type coordinates instead of a name: `26.9124, 75.7873` works with no geocoder at all.
3. Anything is still usable offline: `City.synthetic()`, `City.template("roundabout")`, `City.blank()`.

## Start anywhere

```python
import urbansim as us
city = us.City.load("Heathrow Airport", radius=2000)      # name or "lat, lon"; runways/taxiways become roads
city = us.City.load("Jaipur", radius=1500, detail="full")  # also driveways and parking aisles
city = us.City.template("parking_lot")   # grid | radial | roundabout | parking_lot | interchange | campus
city = us.City.blank(1500)               # empty canvas, draw whatever you want
```

## Edit anything

```python
alt = city.fork("what-if")
alt.remove_road(eid);  alt.add_road([(0,0),(200,80)], road="primary", lanes=3, bridge=True)
alt.set_road(eid, lanes=3, speed=60, capacity=2400);  alt.set_direction(eid, "forward")
alt.set_intersection(node, "roundabout");  alt.set_signal(node, cycle=90, split=0.65)
alt.move_node(node, x, y)                                   # drag a junction, roads stretch with it
alt.add_building(x, y, 40, 30, use="office", floors=20, shape="octagon")
alt.add_polygon_building(points, use="retail");  alt.move_building(b, dx, dy);  alt.transform_building(b, 1.5, 0.3)
alt.add_area("water", points)                               # water | park | wood | field | paved
alt.clear_area((x0, y0, x1, y1))                            # delete roads+buildings in a box
alt.generate_grid((x0, y0, x1, y1), spacing=110, road="residential")
alt.fill_buildings((x0, y0, x1, y1), density=0.7, use={"residential": 3, "retail": 1})
alt.undo(); alt.redo()
```

## Simulate any traffic

```python
alt.add_zone(x, y, produces=400, attracts=400, name="Stadium gate")   # veh/h, not tied to buildings
alt.add_flow((x1, y1), (x2, y2), vph=800)                             # fixed origin -> destination flow
alt.add_incident(eid, start=60, end=300, speed_factor=0.15)           # crash / roadworks window
alt.set_sim(demand_mode="custom",                                     # ignore buildings entirely
            vehicle_mix={"car": .8, "truck": .15, "bus": .05},
            profile=[0.5, 1.0, 1.7, 1.0])                             # demand multipliers over the run
alt.assign()                                    # user-equilibrium assignment (fast)
alt.simulate(duration=300, warmup=240)          # IDM microsimulation; engine="sumo" for SUMO
cmp = us.compare(city, alt);  print(cmp.summary());  cmp.save_report("report.html")
ws = us.Workspace("runs");  ws.save_scenario(alt);  ws.record_run(alt);  ws.save_comparison(cmp)
us.render_png(alt, "map.png", mode="vc", result=alt.results["assignment"], bottlenecks=6)
us.launch(alt)
```
Demand sources combine: buildings (gravity model, auto-calibrated once so forks stay comparable), custom
zones, custom flows, and an automatic road-based fallback for places with almost no mapped buildings.

## GUI

Tabs **Place · Edit · Simulate · Scenarios · View**, a tool bar above the map (Select, Road, Erase, Region,
Junction, Building, Shape, Trip zone, Flow, Incident) and a hint line that explains the active tool.
Select + drag moves buildings and junctions; Erase + drag clears a box; Region + buttons fills grids or
buildings; Delete removes the selection; Ctrl+Z / Ctrl+Y undo and redo. Drag empty space or right-drag to pan,
wheel or +/- to zoom. Every error is shown in full in a window you can copy from.

## Look

Minimal and flat: a dark ground, muted grey buildings, a green road hierarchy (width and tone by class), pale-cased
bridges and flyovers, dashed tunnels. Real map footprints are drawn exactly as mapped; nothing is smoothed or
invented. Buildings you generate (`fill_buildings`, templates, the demo city) are laid out along street frontages,
aligned to the road and terraced, like real urban fabric. Titles and legends sit in margins, never on the map.

## Models

| Layer | Model |
|---|---|
| Assignment | Static user equilibrium (Frank-Wolfe, exact line search), BPR delay functions, junction capacity and delay by control type, per-signal cycle and split, incidents. |
| Microsimulation | Intelligent Driver Model, multi-lane, cars/trucks/buses, signals, stop/priority gap acceptance, roundabouts with circulating priority, spillback, incident slow-downs, demand profiles. |
| SUMO (optional) | Same network, controls and routes exported to SUMO; results come back in the same type. |

Limits: vehicle traffic on a road-like network (cars, trucks, buses, AGVs, aircraft taxiing as vehicles);
no pedestrians or rail. No turn-specific lanes or left-turn conflicts; vehicles keep their route.

## Artifacts

```
workspace/ scenarios/<name>/ city.json.gz meta.json thumbnail.png
           runs/<stamp>_<name>/ run.json edges_*.csv roads_*.geojson frames.npz animation.mp4|gif figures/
           comparisons/<name>/ report.html metrics.csv comparison.json figures/
```
Map data © OpenStreetMap contributors (ODbL). Public servers are shared: results are cached and radius is capped at 6 km.

Tests: `pip install pytest && pytest` (11 tests).
