"""End-to-end tour. Run:  python examples/quickstart.py            (offline demo city)
                         python examples/quickstart.py "Savona, Italy"   (real data, needs internet)"""
import sys
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # run without installing
import urbansim as us

# 1. Load a city -----------------------------------------------------------------------------------
if len(sys.argv) > 1:
    for p in us.City.search(sys.argv[1]):                       # free Nominatim geocoder
        print("found:", p)
    city = us.City.load(sys.argv[1], radius=1500)               # free Overpass download, cached on disk
else:
    city = us.City.synthetic()
print(city)

ws = us.Workspace("urbansim_workspace")

# 2. Baseline ----------------------------------------------------------------------------------------
base = city.fork("baseline")
print(base.assign())                                             # user-equilibrium traffic assignment
us.render_png(base, "baseline_traffic.png", mode="vc", result=base.results["assignment"], bottlenecks=6)

# 3. What if we close the most loaded bridge and add an office tower? -------------------------------
alt = city.fork("close-worst-bridge")
worst = base.results["assignment"].top_bottlenecks(1)[0]["edge"]
alt.remove_road(worst)                                           # removes both directions
x, y = alt.edges[next(iter(alt.edges))].geom[0]
alt.add_building(x + 40, y + 40, 40, 40, use="office", floors=20, shape="octagon")
alt.assign()

# 4. Microscopic simulation (IDM vehicles, signals, priority) with a recorded animation ------------
alt.simulate(duration=240, warmup=240)                           # engine="sumo" if SUMO is installed

# 5. Compare + artifacts -----------------------------------------------------------------------------
cmp = us.compare(base, alt)
print(cmp.summary())
ws.save_scenario(alt)
ws.record_run(alt)                                               # metrics, csv, geojson, frames, gif/mp4, figures
print("report:", ws.save_comparison(cmp) / "report.html")

# 6. Or just use the GUI: us.launch(city)
