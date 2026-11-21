import numpy as np
import pytest

import cityflow as us
from cityflow import osm


@pytest.fixture(scope="module")
def city():
    return us.City.synthetic(seed=3, size=2400)


def mock_overpass():
    """Tiny hand-made Overpass response: two crossing streets, a signal, a bridge, a building, water."""
    def g(lat, lon): return {"lat": lat, "lon": lon}
    c, d = 44.3, 8.48
    k = 1 / 111320.0
    pt = lambda x, y: g(c + y * k, d + x * k / 0.7)
    ways = [
        dict(type="way", id=1, nodes=[1, 2, 3], tags=dict(highway="primary", name="Main", lanes="4"),
             geometry=[pt(-300, 0), pt(0, 0), pt(300, 0)]),
        dict(type="way", id=2, nodes=[4, 2, 5], tags=dict(highway="residential", oneway="yes"),
             geometry=[pt(0, -300), pt(0, 0), pt(0, 300)]),
        dict(type="way", id=3, nodes=[6, 7], tags=dict(highway="secondary", bridge="yes", layer="1", maxspeed="30 mph"),
             geometry=[pt(-300, 100), pt(300, 100)]),
        dict(type="way", id=4, nodes=[8, 9, 10, 11, 8], tags=dict(building="apartments", **{"building:levels": "6"}),
             geometry=[pt(50, 50), pt(90, 50), pt(90, 90), pt(50, 90), pt(50, 50)]),
        dict(type="way", id=5, nodes=[12, 13, 14, 15, 12], tags=dict(natural="water"),
             geometry=[pt(-200, -200), pt(-100, -200), pt(-100, -100), pt(-200, -100), pt(-200, -200)]),
        dict(type="node", id=2, lat=c, lon=d, tags=dict(highway="traffic_signals")),
        dict(type="way", id=6, nodes=[20, 21], tags=dict(highway="footway"), geometry=[pt(0, 0), pt(5, 5)]),
    ]
    return dict(elements=ways)


def test_osm_parser():
    from cityflow.geo import Projection
    c = osm.build_city(mock_overpass(), Projection(44.3, 8.48), "mock", (-400, -400, 400, 400))
    assert len(c.buildings) == 1 and len(c.areas) == 1
    roads = {e.road for e in c.edges.values()}
    assert roads == {"primary", "residential", "secondary"}
    main = [e for e in c.edges.values() if e.name == "Main"]
    assert len(main) == 4 and main[0].lanes == 2          # split at junction, 4 lanes -> 2 per direction
    res = [e for e in c.edges.values() if e.road == "residential"]
    assert len(res) == 2                                   # one-way: one edge per piece
    bridge = [e for e in c.edges.values() if e.bridge]
    assert bridge and abs(bridge[0].speed - 48.3) < 0.5
    assert [n.control for n in c.nodes.values() if n.control == "signal"]
    assert list(c.buildings.values())[0].floors == 6


def test_assignment_and_editing(city):
    base = city.fork("base"); r0 = base.assign()
    assert r0.metrics["relative_gap"] < 0.05 and r0.metrics["unserved_trips"] == 0
    alt = city.fork("closed")
    bridge = next(e for e in alt.edges.values() if e.bridge and e.road in ("primary", "secondary") and not e.name == "Autostrada")
    alt.remove_road(bridge.id)
    r1 = alt.assign()
    assert bridge.id not in alt.edges and bridge.id in base.edges   # forks are independent
    assert r1.metrics["total_delay_veh_h"] >= r0.metrics["total_delay_veh_h"] * 0.99
    assert alt.undo() and bridge.id in alt.edges


def test_buildings_drive_demand(city):
    a = city.fork("a"); ta = a.assign().metrics["trips_per_hour"]
    b = city.fork("b")
    for i in range(10):
        b.add_building(i * 30, 200, 40, 40, use="office", floors=25)
    tb = b.assign().metrics["trips_per_hour"]
    assert tb > ta


def test_add_road_snaps_and_splits(city):
    c = city.fork("x")
    e = next(e for e in c.edges.values() if e.road == "tertiary" and e.length > 100)
    mid = e.geom[len(e.geom) // 2]
    n_before = len(c.edges)
    ids = c.add_road([(mid[0], mid[1] + 2), (mid[0] + 400, mid[1] + 50)], road="secondary")
    assert len(ids) == 2 and len(c.edges) > n_before + 2       # split added extra edges
    c.set_direction(ids[0], "forward")
    assert c.twin(ids[0]) is None


def test_micro_and_artifacts(tmp_path):
    c = us.City.synthetic(seed=5, size=1800)
    c.assign()
    m = c.simulate(duration=60, warmup=120)
    assert m.n_frames == 60 and m.metrics["vehicles_arrived"] > 0
    ws = us.Workspace(tmp_path)
    ws.save_scenario(c)
    again = ws.load_scenario(c.scenario)
    assert len(again.edges) == len(c.edges) and again.demand_scale == c.demand_scale
    run = ws.record_run(c, animation=False)
    assert (run / "run.json").exists() and (run / "frames.npz").exists()
    alt = c.fork("alt"); alt.add_building(0, 0, use="retail", floors=8)
    cmp = us.compare(c, alt)
    d = ws.save_comparison(cmp)
    assert (d / "report.html").stat().st_size > 10000


def test_render(city, tmp_path):
    p = us.render_png(city, tmp_path / "a.png", size=(400, 300), dpi=50)
    assert p.stat().st_size > 1000
    assert us.render_png(city, None, size=(300, 200), dpi=50)[:4] == b"\x89PNG"


# ---------------------------------------------------------------------------- v0.2: any place, any layout
def test_templates_all_simulate():
    for kind in us.TEMPLATES:
        c = us.City.template(kind)
        r = c.assign()
        assert r.metrics["trips_per_hour"] > 0, kind
        c.simulate(duration=30, warmup=40, record=False)


def test_blank_canvas_layout_editing():
    c = us.City.blank(1000)
    n = c.generate_grid((-300, -300, 300, 300), 100, jitter=5)
    assert n > 50
    k = c.fill_buildings((-300, -300, 300, 300), density=0.8, use={"residential": 2, "retail": 1})
    assert k > 10
    nid = next(iter(c.nodes))
    c.move_node(nid, 7, 9)
    assert (c.nodes[nid].x, c.nodes[nid].y) == (7, 9)
    b = next(iter(c.buildings))
    c0 = c.buildings[b].centroid.copy()
    c.move_building(b, 20, 0)
    assert abs(c.buildings[b].centroid[0] - c0[0] - 20) < 1e-6
    c.transform_building(b, 2.0, 0.5)
    c.add_polygon_building([(0, 0), (30, 0), (30, 20), (0, 20)], "office", 8)
    c.add_area("water", [(0, 0), (50, 0), (50, 50)])
    before = (len(c.edges), len(c.buildings))
    c.clear_area((-120, -120, 120, 120))
    assert len(c.edges) < before[0] and len(c.buildings) < before[1]
    assert c.undo() and (len(c.edges), len(c.buildings)) == before


def test_custom_demand_incident_signals_and_mix():
    c = us.City.template("interchange")
    base = c.assign().metrics["trips_per_hour"]
    c.add_flow((-600, 0), (600, 0), 800)
    assert c.assign().metrics["trips_per_hour"] > base + 700
    c.set_sim(demand_mode="custom", vehicle_mix={"car": .6, "truck": .3, "bus": .1}, profile=[.5, 1.5])
    eid = next(e.id for e in c.edges.values() if e.road == "motorway")
    c.add_incident(eid, 10, 60, 0.1, 0.3)
    node = next(n.id for n in c.nodes.values() if n.control == "signal")
    c.set_signal(node, cycle=90, split=0.7)
    c.assign()
    m = c.simulate(duration=90, warmup=60)
    assert set(np.unique(m.frames["kind"])) >= {0, 1}
    again = us.City.from_dict(c.to_dict())
    assert again.custom["flows"] and again.nodes[node].cycle == 90


def test_roads_only_village_gets_demand():
    v = us.City.blank(1200)
    ids = [v._add_node(x, y) for x, y in ((-500, 0), (0, 0), (500, 60), (0, 400))]
    for q in ids[:1] + ids[2:]:
        v._pair(ids[1], q, "tertiary", added=False)
    v._auto_controls(only_nodes=set(v.nodes))
    r = v.finalize().assign()
    assert r.demand.source == "roads" and r.metrics["trips_per_hour"] > 0


def test_search_accepts_coordinates_offline():
    p = us.search_places("26.9124, 75.7873")[0]
    assert abs(p.lat - 26.9124) < 1e-9 and p.kind == "coordinates"
