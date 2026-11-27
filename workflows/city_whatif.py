"""City traffic what-if workflow, built on the cityflow toolkit (user-equilibrium assignment + IDM microsimulation)."""

from __future__ import annotations

import json
import shutil
from typing import Any, Callable

import libs_path  # noqa: F401  (puts libs/ on sys.path)

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

CHANGES = ("none", "close_worst_road", "widen_worst_road", "roundabout_at_worst_junction", "incident_on_worst_road", "signal_retime_at_worst_junction")
TEMPLATES = ("demo", "grid", "radial", "roundabout", "parking_lot", "interchange", "campus")


class CityWhatIfWorkflow(BaseWorkflow):
    routing = "Traffic on a real or invented layout (city, campus, car park, junction, airport): find the bottlenecks, try a change (close or widen a road, roundabout, retime signals, incident) and compare, with maps and an animation"

    @property
    def id(self) -> str:
        return "city_whatif"

    @property
    def tool_name(self) -> str:
        return "run_city_whatif"

    @property
    def title(self) -> str:
        return "City Traffic What-if"

    @property
    def description(self) -> str:
        return (
            "Uses the cityflow toolkit: loads a place (a name or 'lat, lon' from OpenStreetMap, the offline demo city, or a "
            "template: grid, radial, roundabout, parking_lot, interchange, campus), runs a user-equilibrium traffic assignment "
            "and finds the bottlenecks, applies a change (close/widen the worst road, roundabout or retimed signals at the worst "
            "junction, an incident), re-runs an IDM microsimulation, and compares the two with maps, an animation and a report."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, place: str = "demo", change: str = "close_worst_road", radius: int = 1500,
            duration: int = 180, lanes_added: int = 1, incident_minutes: int = 10, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if change not in CHANGES:
            return s.finish(f"change must be one of {', '.join(CHANGES)}.", success=False)
        if not (30 <= duration <= 900) or not (300 <= radius <= 6000):
            return s.finish("Use duration 30-900 s and radius 300-6000 m.", success=False)
        import cityflow as us

        note = ""
        s.phase("Building the layout", place)
        key = place.strip().lower()
        try:
            if key in ("demo", "synthetic", ""):
                city = us.City.synthetic()
            elif key in TEMPLATES:
                city = us.City.template(key)
            else:
                city = us.City.load(place, radius=radius)
        except Exception as exc:
            avail = ", ".join(sorted(TEMPLATES))
            return s.finish(
                f"Could not load real-world map data for '{place}' ({type(exc).__name__}: {exc}). "
                f"Check internet connectivity / spelling, or pass place='demo' or a built-in template ({avail}).",
                success=False,
            )

        base = city.fork("baseline")
        s.phase("Traffic assignment", "finding the bottlenecks")
        base.assign()
        worst = base.results["assignment"].top_bottlenecks(3)
        if not worst:
            return s.finish("The layout has no loaded roads to analyse.", success=False)
        w = worst[0]
        edge = base.edges[w["edge"]]

        alt, edit = None, "no change"
        if change != "none":
            alt = city.fork(change)
            if change == "close_worst_road":
                alt.remove_road(w["edge"]); edit = f"closed {w['name'] or w['road']}"
            elif change == "widen_worst_road":
                alt.set_road(w["edge"], lanes=max(1, edge.lanes) + max(1, lanes_added)); edit = f"added {max(1, lanes_added)} lane(s) to {w['name'] or w['road']}"
            elif change == "roundabout_at_worst_junction":
                alt.set_intersection(edge.v, "roundabout"); edit = f"roundabout at the end of {w['name'] or w['road']}"
            elif change == "signal_retime_at_worst_junction":
                alt.set_intersection(edge.v, "signal"); alt.set_signal(edge.v, cycle=90, split=0.65); edit = f"retimed signal at the end of {w['name'] or w['road']}"
            elif change == "incident_on_worst_road":
                alt.add_incident(w["edge"], start=60, end=60 + incident_minutes * 60, speed_factor=0.15); edit = f"{incident_minutes}-minute incident on {w['name'] or w['road']}"
            alt.assign()

        s.phase("Microsimulation", f"{duration} s of IDM traffic")
        for c in [base] + ([alt] if alt else []):
            c.simulate(duration=duration, warmup=min(240, duration))
            s.check_cancel()

        s.phase("Reporting", "maps, animation and comparison")
        ws = us.Workspace(str(s.exp.dir / "cityflow_ws"))
        out = s.exp.artifacts_dir
        us.render_png(base, str(out / "traffic_baseline.png"), mode="vc", result=base.results["assignment"], bottlenecks=6); s._note("traffic_baseline.png")
        video = None
        target = alt or base
        run_dir = ws.record_run(target)
        for f in sorted(run_dir.glob("simulation.*")):
            shutil.copy(f, out / f"traffic_{f.name}"); video = s._note(f"traffic_{f.name}")
        metrics = {f"base_{k}": v for k, v in base.results["assignment"].metrics.items() if isinstance(v, (int, float))}
        summary = f"Baseline on '{city.name}'{note}: worst road {w['name'] or w['road']} (v/c {w['vc']:.2f}, {w['delay_veh_h']:.1f} veh-h of delay)."
        if alt:
            us.render_png(alt, str(out / "traffic_changed.png"), mode="vc", result=alt.results["assignment"], bottlenecks=6); s._note("traffic_changed.png")
            cmp = us.compare(base, alt)
            cdir = ws.save_comparison(cmp)
            if (cdir / "report.html").exists():
                shutil.copy(cdir / "report.html", out / "traffic_comparison.html"); s._note("traffic_comparison.html")
            for f in (cdir / "figures").glob("*.png"):
                shutil.copy(f, out / f"traffic_{f.name}"); s._note(f"traffic_{f.name}")
            try:
                from cityflow.video import find_ffmpeg
                if find_ffmpeg():
                    us.render_comparison_video(base, alt, str(out / "traffic_comparison.mp4"), size="720p", fps=20, quality="good")
                    video = s._note("traffic_comparison.mp4")
            except Exception as exc:
                s.progress(f"traffic_comparison.mp4 skipped: {type(exc).__name__}")
            bm, am = base.results["assignment"].metrics, alt.results["assignment"].metrics
            metrics.update({f"alt_{k}": v for k, v in am.items() if isinstance(v, (int, float))})
            summary += (f" After {edit}: average speed {bm['avg_speed_kmh']:.1f} -> {am['avg_speed_kmh']:.1f} km/h, trip time "
                        f"{bm['avg_trip_time_min']:.1f} -> {am['avg_trip_time_min']:.1f} min, total delay {bm['total_delay_veh_h']:.0f} -> {am['total_delay_veh_h']:.0f} veh-h.")
        bm = base.results["assignment"].metrics
        hl_nums = [
            (f"{bm.get('avg_speed_kmh', 0.0):.1f} km/h", "Baseline speed"),
            (f"{bm.get('total_delay_veh_h', 0.0):.0f} veh-h", "Baseline delay"),
        ]
        tbl_rows = [["Baseline", f"{bm.get('avg_speed_kmh', 0.0):.1f}", f"{bm.get('avg_trip_time_min', 0.0):.1f}", f"{bm.get('total_delay_veh_h', 0.0):.0f}"]]
        if alt:
            am = alt.results["assignment"].metrics
            hl_nums = [
                (f"{bm.get('avg_speed_kmh', 0.0):.1f} -> {am.get('avg_speed_kmh', 0.0):.1f} km/h", "Avg speed"),
                (f"{bm.get('avg_trip_time_min', 0.0):.1f} -> {am.get('avg_trip_time_min', 0.0):.1f} min", "Trip time"),
                (f"{bm.get('total_delay_veh_h', 0.0):.0f} -> {am.get('total_delay_veh_h', 0.0):.0f} veh-h", "Total delay"),
            ]
            tbl_rows.append([edit or change, f"{am.get('avg_speed_kmh', 0.0):.1f}", f"{am.get('avg_trip_time_min', 0.0):.1f}", f"{am.get('total_delay_veh_h', 0.0):.0f}"])
        s.save_table("city_whatif_summary.md", ["Scenario", "Avg speed (km/h)", "Trip time (min)", "Total delay (veh-h)"], tbl_rows, title=f"{city.name}: {change}")
        s.headline(hl_nums, finding=summary)
        s.save_json("city_whatif.json", {"place": place, "city": city.name, "change": change, "edit": edit, "bottlenecks": worst, "metrics": metrics})
        s.record("city", {"place": place, "change": change}, "assignment", {"duration": duration}, metrics, seed=seed, stage="evaluation")
        return s.finish(summary, video=video, bottlenecks=worst, edit=edit)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_city_whatif(place: str = "demo", change: str = "close_worst_road", radius: int = 1500, duration: int = 180,
                            lanes_added: int = 1, incident_minutes: int = 10, seed: int = 0) -> str:
            """Analyse traffic on a layout and test a change to it.

            Args:
                place: 'demo' (offline demo city), a template (grid, radial, roundabout, parking_lot, interchange, campus), a place name or 'lat, lon'.
                change: none, close_worst_road, widen_worst_road, roundabout_at_worst_junction, incident_on_worst_road or signal_retime_at_worst_junction.
                radius: Metres of map to load for a named place (300-6000).
                duration: Seconds of microsimulation (30-900).
                lanes_added: Lanes to add for widen_worst_road.
                incident_minutes: Length of the incident for incident_on_worst_road.
                seed: Run seed.
            """
            return json.dumps(wf.run(ctx, place=place, change=change, radius=radius, duration=duration, lanes_added=lanes_added,
                                     incident_minutes=incident_minutes, seed=seed), indent=2, default=str)
        return run_city_whatif
