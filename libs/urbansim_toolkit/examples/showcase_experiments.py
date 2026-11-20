"""Comprehensive Demonstration Suite for urbansim_toolkit in o5 Shape.

Showcases 4 distinct simulation & experiment workflows:
1. Macro Traffic Optimization (Grid vs. Arterial Ring-Road Bypass)
2. Disaster Evacuation & Infrastructure Failure Stress-Test (IDM Microsimulation)
3. Real-World Urban Intervention on Jay's Coordinates (Dulrasar / Sardarshahar)
4. 3D Procedural World Generation Bridge (urbansim City -> o5 Shape MuJoCo MJCF world.xml)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure urbansim is importable
TOOLKIT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLKIT_DIR))

import urbansim as us
import numpy as np
import matplotlib.pyplot as plt

OUTPUTS_DIR = TOOLKIT_DIR / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


# ==============================================================================
# DEMO 1: MACRO TRAFFIC OPTIMIZATION (design.md Example 8)
# "Which of these two city layouts handles traffic better?"
# ==============================================================================
def run_demo_1_layout_comparison():
    print("\n" + "="*70)
    print("DEMO 1: MACRO TRAFFIC OPTIMIZATION — DOWNTOWN GRID VS. RING BYPASS")
    print("="*70)

    # 1. Base grid city
    base = us.City.template("grid")
    base.scenario = "Baseline Congested Grid"

    # Add heavy cross-town commuter demand across opposite zones
    xs = [n.x for n in base.nodes.values()]
    ys = [n.y for n in base.nodes.values()]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    # Heavy west-to-east and north-to-south commuter flow funneled through downtown
    nw_node = base.nearest_node(min_x, max_y)
    se_node = base.nearest_node(max_x, min_y)
    sw_node = base.nearest_node(min_x, min_y)
    ne_node = base.nearest_node(max_x, max_y)

    base.add_flow(nw_node, se_node, vph=1500, name="Commuter Corridor NW-SE")
    base.add_flow(sw_node, ne_node, vph=1500, name="Commuter Corridor SW-NE")

    # 2. Alternative scenario: Outer Arterial Ring-Road Bypass
    alt = base.fork("Arterial Ring-Road Bypass")
    pad = 120.0
    r1 = alt.add_node(min_x - pad, min_y - pad)
    r2 = alt.add_node(max_x + pad, min_y - pad)
    r3 = alt.add_node(max_x + pad, max_y + pad)
    r4 = alt.add_node(min_x - pad, max_y + pad)

    # High-speed perimeter expressway (3 lanes, 70 km/h)
    alt.add_road([r1, r2], road="primary", lanes=3, speed=70, oneway=False)
    alt.add_road([r2, r3], road="primary", lanes=3, speed=70, oneway=False)
    alt.add_road([r3, r4], road="primary", lanes=3, speed=70, oneway=False)
    alt.add_road([r4, r1], road="primary", lanes=3, speed=70, oneway=False)

    # Connector feeder links
    alt.add_road([r1, sw_node], road="primary", lanes=2, speed=60, oneway=False)
    alt.add_road([r2, se_node], road="primary", lanes=2, speed=60, oneway=False)
    alt.add_road([r3, ne_node], road="primary", lanes=2, speed=60, oneway=False)
    alt.add_road([r4, nw_node], road="primary", lanes=2, speed=60, oneway=False)

    # Run Frank-Wolfe Wardrop User Equilibrium assignment
    print("[1/3] Running User-Equilibrium Assignment on Baseline...")
    res_base = base.assign()
    print(f"      Baseline Avg Speed: {res_base.metrics['avg_speed_kmh']:.1f} km/h, Total Delay: {res_base.metrics['total_delay_veh_h']:.1f} veh-h")

    print("[2/3] Running User-Equilibrium Assignment on Bypass Alternative...")
    res_alt = alt.assign()
    print(f"      Bypass Avg Speed:   {res_alt.metrics['avg_speed_kmh']:.1f} km/h, Total Delay: {res_alt.metrics['total_delay_veh_h']:.1f} veh-h")

    # Render volume-to-capacity maps
    p1 = OUTPUTS_DIR / "demo1_baseline_vc.png"
    p2 = OUTPUTS_DIR / "demo1_bypass_vc.png"
    us.render_png(base, p1, mode="vc", result=res_base, bottlenecks=6)
    us.render_png(alt, p2, mode="vc", result=res_alt, bottlenecks=6)
    print(f"      Rendered: {p1.name} and {p2.name}")

    # Generate comparison and HTML report
    print("[3/3] Generating comparative report...")
    cmp = us.compare(base, alt)
    report_path = OUTPUTS_DIR / "demo1_layout_comparison.html"
    cmp.save_report(report_path)
    print(f"      Saved report: {report_path.name}")
    print("\nComparison Summary:")
    print(cmp.summary())
    return base, alt, cmp


# ==============================================================================
# DEMO 2: DISASTER EVACUATION & BRIDGE RESILIENCE (design.md Example 4)
# "What happens if a critical bridge fails during emergency evacuation?"
# ==============================================================================
def run_demo_2_disaster_evacuation():
    print("\n" + "="*70)
    print("DEMO 2: DISASTER EVACUATION & INFRASTRUCTURE FAILURE (MICRO-SIM)")
    print("="*70)

    # Create a river city with 2 primary bridges
    c = us.City.blank(size=1000)
    c.scenario = "Normal Evacuation (2 Bridges)"

    # Left bank (Residential danger zone)
    # Right bank (Safe shelter zone)
    # River runs along x = 0
    # Left nodes
    l1 = c.add_node(-400, 250)
    l2 = c.add_node(-400, 0)
    l3 = c.add_node(-400, -250)
    l_mid = c.add_node(-150, 0)

    # Right nodes (Safe zone)
    r1 = c.add_node(400, 250)
    r2 = c.add_node(400, 0)
    r3 = c.add_node(400, -250)
    r_mid = c.add_node(150, 0)

    # Left network
    c.add_road([l1, l2], road="secondary", lanes=2, speed=50)
    c.add_road([l2, l3], road="secondary", lanes=2, speed=50)
    c.add_road([l1, l_mid], road="primary", lanes=2, speed=50)
    c.add_road([l2, l_mid], road="primary", lanes=2, speed=50)
    c.add_road([l3, l_mid], road="primary", lanes=2, speed=50)

    # Right network
    c.add_road([r1, r2], road="secondary", lanes=2, speed=50)
    c.add_road([r2, r3], road="secondary", lanes=2, speed=50)
    c.add_road([r_mid, r1], road="primary", lanes=2, speed=50)
    c.add_road([r_mid, r2], road="primary", lanes=2, speed=50)
    c.add_road([r_mid, r3], road="primary", lanes=2, speed=50)

    # Two bridges across the river
    bridge_north_l = c.add_node(-80, 180)
    bridge_north_r = c.add_node(80, 180)
    c.add_road([l1, bridge_north_l], road="primary", lanes=2, speed=60)
    b_north_eid = c.add_road([bridge_north_l, bridge_north_r], road="primary", lanes=2, speed=60, bridge=True)
    c.add_road([bridge_north_r, r1], road="primary", lanes=2, speed=60)

    bridge_south_l = c.add_node(-80, -180)
    bridge_south_r = c.add_node(80, -180)
    c.add_road([l3, bridge_south_l], road="primary", lanes=2, speed=60)
    b_south_eid = c.add_road([bridge_south_l, bridge_south_r], road="primary", lanes=2, speed=60, bridge=True)
    c.add_road([bridge_south_r, r3], road="primary", lanes=2, speed=60)

    # Central connector
    c.add_road([l_mid, bridge_north_l], road="primary", lanes=2, speed=50)
    c.add_road([l_mid, bridge_south_l], road="primary", lanes=2, speed=50)
    c.add_road([bridge_north_r, r_mid], road="primary", lanes=2, speed=50)
    c.add_road([bridge_south_r, r_mid], road="primary", lanes=2, speed=50)

    # Add residential buildings on left bank, shelters on right bank
    c.add_building(-350, 100, 80, 60, use="residential", floors=5)
    c.add_building(-350, -100, 80, 60, use="residential", floors=5)
    c.add_building(350, 100, 100, 80, use="retail", floors=3)
    c.add_building(350, -100, 100, 80, use="retail", floors=3)

    # Evacuation flow from left to right (high demand surge)
    c.add_flow(l2, r2, vph=2400, name="Evacuation Flow Main")
    c.add_flow(l1, r1, vph=1200, name="Evacuation Flow North")
    c.add_flow(l3, r3, vph=1200, name="Evacuation Flow South")

    # Fork: Disaster Scenario where North Bridge is destroyed / severed
    disaster = c.fork("Disaster: North Bridge Severed")
    # Sever the north bridge
    disaster.remove_road(b_north_eid[0])

    # Assign static traffic first for background vc overlay
    c.assign()
    disaster.assign()

    # Run microscopic simulations (IDM vehicle car-following)
    print("[1/3] Simulating Normal Evacuation (IDM car-following, 60s)...")
    res_normal = c.simulate(duration=60, warmup=15)
    print(f"      Normal Evacuation Throughput: {res_normal.metrics['throughput_per_hour']:.0f} veh/h, Mean Delay: {res_normal.metrics['mean_delay_min']*60:.1f} s")

    print("[2/3] Simulating Disaster Scenario (North Bridge Collapsed)...")
    res_disaster = disaster.simulate(duration=60, warmup=15)
    print(f"      Disaster Evacuation Throughput: {res_disaster.metrics['throughput_per_hour']:.0f} veh/h, Mean Delay: {res_disaster.metrics['mean_delay_min']*60:.1f} s")

    # Render maps
    p1 = OUTPUTS_DIR / "demo2_evacuation_normal.png"
    p2 = OUTPUTS_DIR / "demo2_evacuation_bridge_severed.png"
    us.render_png(c, p1, mode="vc", result=c.results["assignment"], bottlenecks=3)
    us.render_png(disaster, p2, mode="vc", result=disaster.results["assignment"], bottlenecks=3)

    # Render side-by-side comparison video/animation
    anim_path = OUTPUTS_DIR / "demo2_evacuation_comparison.mp4"
    print(f"[3/3] Generating animated side-by-side comparison ({anim_path.name})...")
    try:
        us.render_comparison_video(c, disaster, path=anim_path, size="480p", fps=15, speed=5.0)
        print(f"      Rendered side-by-side video: {anim_path.name}")
    except Exception as e:
        print(f"      Video render skipped: {e}")

    cmp = us.compare(c, disaster, kind="micro")
    print("\nMicro Simulation Comparison:")
    print(cmp.summary())
    return c, disaster, cmp


# ==============================================================================
# DEMO 3: REAL-WORLD URBAN INTERVENTION ON JAY'S SARDARSHAHAR / DULRASAR MAP
# ==============================================================================
def run_demo_3_real_world_intervention():
    print("\n" + "="*70)
    print("DEMO 3: REAL-WORLD URBAN INTERVENTION — SARDARSHAHAR / DULRASAR")
    print("="*70)

    os.environ["URBANSIM_OVERPASS"] = "https://overpass.openstreetmap.fr/api/interpreter"

    # Load Sardarshahar dense town center
    print("[1/3] Loading real OSM data for Sardarshahar (28.4411, 74.4925)...")
    city = us.City.load("28.4411, 74.4925", radius=1200)
    city.scenario = "Sardarshahar Baseline"
    res_base = city.assign()

    # Find the top bottleneck edge
    bottlenecks = res_base.top_bottlenecks(3)
    print(f"      Found {len(bottlenecks)} severe bottlenecks in real network.")
    worst_edge = bottlenecks[0]["edge"]
    worst_info = city.edges[worst_edge]
    print(f"      Top Bottleneck: Edge #{worst_edge} ({worst_info.road}, {worst_info.lanes} lanes, v/c={bottlenecks[0]['vc']:.2f})")

    # Intervention: Widen the bottleneck corridor and upgrade adjacent junctions
    alt = city.fork("Corridor Widening & Bottleneck Relief")
    # Upgrade top bottlenecks to 4-lane divided primary corridors
    for b in bottlenecks:
        eid = b["edge"]
        alt.set_road(eid, lanes=4, speed=60, capacity=2800)

    print("[2/3] Running User-Equilibrium Assignment on Upgraded Network...")
    res_alt = alt.assign()

    # Save maps
    p1 = OUTPUTS_DIR / "demo3_real_sardarshahar_baseline.png"
    p2 = OUTPUTS_DIR / "demo3_real_sardarshahar_upgraded.png"
    us.render_png(city, p1, mode="vc", result=res_base, bottlenecks=5)
    us.render_png(alt, p2, mode="vc", result=res_alt, bottlenecks=5)
    print(f"      Rendered: {p1.name} and {p2.name}")

    # Comparison
    print("[3/3] Quantifying real-world impact...")
    cmp = us.compare(city, alt)
    print(cmp.summary())
    return city, alt, cmp


# ==============================================================================
# DEMO 4: 3D WORLD GENERATION BRIDGE (urbansim City -> o5 Shape MuJoCo MJCF)
# ==============================================================================
def run_demo_4_3d_world_generation():
    print("\n" + "="*70)
    print("DEMO 4: 3D WORLD GENERATION BRIDGE (urbansim -> o5 Shape world.xml)")
    print("="*70)

    # Use a synthetic or template city
    city = us.City.template("roundabout")
    city.fill_buildings((-300, -300, 300, 300), density=0.6)

    xml_lines = [
        '<mujoco model="urbansim_to_o5_shape_world">',
        '  <compiler angle="degree" coordinate="local" balanceinertia="true"/>',
        '  <option gravity="0 0 -9.81" timestep="0.01"/>',
        '  <visual>',
        '    <headlight ambient="0.4 0.4 0.4" diffuse="0.8 0.8 0.8" specular="0.1 0.1 0.1"/>',
        '    <rgba haze="0.15 0.25 0.35 1"/>',
        '  </visual>',
        '  <asset>',
        '    <texture type="skybox" builtin="gradient" rgb1="0.3 0.5 0.7" rgb2="0 0 0" width="512" height="512"/>',
        '    <material name="asphalt" rgba="0.18 0.18 0.20 1" specular="0.2" roughness="0.8"/>',
        '    <material name="curb" rgba="0.8 0.75 0.2 1" specular="0.1"/>',
        '    <material name="ground_mat" rgba="0.1 0.12 0.14 1"/>',
        '    <material name="building_res" rgba="0.4 0.45 0.5 1"/>',
        '    <material name="building_office" rgba="0.25 0.5 0.75 1"/>',
        '    <material name="building_retail" rgba="0.8 0.4 0.25 1"/>',
        '  </asset>',
        '  <worldbody>',
        '    <light pos="0 0 400" dir="0 0 -1" diffuse="1 1 1" specular="0.3 0.3 0.3"/>',
        '    <geom name="ground" type="plane" size="600 600 0.1" material="ground_mat"/>',
    ]

    # Convert roads to 3D box or capsule segments
    road_count = 0
    for eid, e in city.edges.items():
        if eid % 2 == 1:  # skip duplicate reverse edge for visual representation
            continue
        geom = e.geom
        half_width = (e.lanes * 3.5) / 2.0
        for i in range(len(geom) - 1):
            p1, p2 = np.array(geom[i]), np.array(geom[i+1])
            mid = (p1 + p2) / 2.0
            diff = p2 - p1
            length = np.linalg.norm(diff)
            if length < 1e-3:
                continue
            angle = np.degrees(np.arctan2(diff[1], diff[0]))
            xml_lines.append(
                f'    <geom name="road_{eid}_{i}" type="box" '
                f'pos="{mid[0]:.2f} {mid[1]:.2f} 0.05" '
                f'size="{length/2:.2f} {half_width:.2f} 0.05" '
                f'euler="0 0 {angle:.2f}" material="asphalt"/>'
            )
            road_count += 1
            if road_count >= 150:  # cap for preview
                break
        if road_count >= 150:
            break

    # Convert buildings to 3D extruded blocks
    bldg_count = 0
    for bid, b in city.buildings.items():
        cx, cy = b.centroid
        h = max(6.0, b.height if hasattr(b, 'height') and b.height else b.floors * 3.2)
        # determine bounding box of building polygon
        poly = np.array(b.poly)
        half_x = max(4.0, (poly[:, 0].max() - poly[:, 0].min()) / 2.0)
        half_y = max(4.0, (poly[:, 1].max() - poly[:, 1].min()) / 2.0)
        mat = "building_office" if b.use == "office" else ("building_retail" if b.use == "retail" else "building_res")
        xml_lines.append(
            f'    <geom name="bldg_{bid}" type="box" '
            f'pos="{cx:.2f} {cy:.2f} {h/2:.2f}" '
            f'size="{half_x:.2f} {half_y:.2f} {h/2:.2f}" material="{mat}"/>'
        )
        bldg_count += 1
        if bldg_count >= 120:
            break

    xml_lines.extend([
        '  </worldbody>',
        '</mujoco>'
    ])

    world_xml_path = OUTPUTS_DIR / "demo4_urban_world.xml"
    world_xml_path.write_text("\n".join(xml_lines), encoding="utf-8")
    print(f"[1/1] Generated 3D MuJoCo MJCF World from urbansim network:")
    print(f"      File: {world_xml_path.name} ({len(xml_lines)} lines, {road_count} road segments, {bldg_count} 3D buildings)")
    return world_xml_path


if __name__ == "__main__":
    print("="*70)
    print("STARTING URBANSIM EXPERIMENT SHOWCASE")
    print("="*70)
    run_demo_1_layout_comparison()
    run_demo_2_disaster_evacuation()
    run_demo_3_real_world_intervention()
    run_demo_4_3d_world_generation()
    print("\n" + "="*70)
    print("ALL 4 EXPERIMENTS COMPLETED SUCCESSFULLY!")
    print("="*70)
