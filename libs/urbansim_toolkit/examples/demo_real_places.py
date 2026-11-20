"""Demonstration of real-world map extraction and traffic simulation with urbansim."""
import os
from pathlib import Path

# Use the fast, responsive European/French mirror for Overpass
os.environ["URBANSIM_OVERPASS"] = "https://overpass.openstreetmap.fr/api/interpreter"
import urbansim as us

def main():
    out_dir = Path(__file__).resolve().parents[1] / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    lat = 28.29900662463545
    lon = 74.50885411688954

    print("=" * 60)
    print(f"1. Fetching Real Town: Dulrasar (lat={lat}, lon={lon})")
    print(f"   Area: 4km square (radius=2000m)")
    print("=" * 60)

    # 1. Fetch Dulrasar 4km square
    dulrasar = us.City.from_point(lat, lon, radius=2000, name="Dulrasar, Churu, Rajasthan", progress=print)
    print(f"Loaded: {len(dulrasar.nodes)} junctions, {len(dulrasar.edges)} road segments")

    # Render high-resolution map
    map_png = out_dir / "dulrasar_4km_map.png"
    us.render_png(dulrasar, str(map_png), dpi=200)
    print(f"Map rendered to: {map_png}")

    # Run traffic assignment
    dulrasar.assign()
    print("Traffic assignment completed for Dulrasar!")

    # 2. Also fetch the urban town center of Sardarshahar (20km away) to showcase dense city traffic
    print("\n" + "=" * 60)
    print("2. Fetching Urban Center: Sardarshahar, Rajasthan (radius=1500m)")
    print("=" * 60)

    sardarshahar = us.City.load("Sardarshahar", radius=1500, progress=print)
    print(f"Loaded: {len(sardarshahar.nodes)} junctions, {len(sardarshahar.edges)} roads, {len(sardarshahar.buildings)} buildings")

    # Baseline traffic
    base = sardarshahar.fork("baseline")
    res_base = base.assign()
    print(f"Baseline Traffic: {res_base.metrics['trips_per_hour']:.0f} trips/h, Avg Speed: {res_base.metrics['avg_speed_kmh']:.1f} km/h, Total Delay: {res_base.metrics['total_delay_veh_h']:.1f} veh-h")

    traffic_png = out_dir / "sardarshahar_traffic_congestion.png"
    us.render_png(base, str(traffic_png), mode="vc", result=base.results["assignment"], bottlenecks=6, dpi=200)
    print(f"Traffic congestion heatmap saved to: {traffic_png}")

    # What-if scenario: Widen major road by +1 lane
    alt = sardarshahar.fork("widened-corridor")
    if base.results["assignment"].top_bottlenecks(1):
        worst_edge_id = base.results["assignment"].top_bottlenecks(1)[0]["edge"]
        old_lanes = alt.edges[worst_edge_id].lanes
        alt.set_road(worst_edge_id, lanes=old_lanes + 1, capacity=alt.edges[worst_edge_id].capacity * 1.5)
        print(f"What-if: Widened bottleneck edge #{worst_edge_id} from {old_lanes} to {old_lanes + 1} lanes")
    alt.assign()

    # Compare Baseline vs What-If
    cmp = us.compare(base, alt)
    report_html = out_dir / "traffic_comparison_report.html"
    cmp.save_report(str(report_html))
    print(f"Comparison report saved to: {report_html}")
    print("\nSimulation complete! All real-world maps and traffic models generated successfully.")


if __name__ == "__main__":
    main()
