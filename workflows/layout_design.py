"""Layout design workflow, built on cityflow: invent a district, campus or car park from scratch, then test its traffic."""

from __future__ import annotations

import json
import math
import shutil
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

KINDS = ("grid_district", "campus", "car_park", "interchange", "radial_town")
_TEMPLATES = {"campus": "campus", "car_park": "parking_lot", "interchange": "interchange", "radial_town": "radial"}


def make_layout(us, kind: str, size: float, spacing: float, density: float, mix: dict, major_every: int, hubs: int, seed: int):
    """Build the layout with cityflow's editing tools."""
    if kind != "grid_district":
        return us.City.template(_TEMPLATES[kind]).fork("design")
    c = us.City.blank(size, name="Designed district").fork("design")
    h = size / 2 - 50
    c.generate_grid((-h, -h, h, h), spacing=spacing, road="residential", major_every=major_every, major_road="secondary", seed=seed)
    c.fill_buildings((-h, -h, h, h), density=density, use=mix, seed=seed)
    for i in range(hubs):
        ang = 2 * math.pi * i / max(1, hubs)
        c.add_zone(0.6 * h * math.cos(ang), 0.6 * h * math.sin(ang), produces=500, attracts=500, name=f"Hub {i + 1}")
    return c


class LayoutDesignWorkflow(BaseWorkflow):
    routing = "Design a new layout from scratch (a street-grid district, campus, car park, interchange or radial town) and test how its traffic behaves, optionally comparing plain streets with streets that have arterials"

    @property
    def id(self) -> str:
        return "layout_design"

    @property
    def tool_name(self) -> str:
        return "design_layout"

    @property
    def title(self) -> str:
        return "Layout Designer"

    @property
    def description(self) -> str:
        return (
            "Uses cityflow's editing tools to build a layout from nothing: a street-grid district (block spacing, arterials, "
            "building mix and density, trip hubs), or a campus, car park, interchange or radial town template. Runs the traffic "
            "assignment and a microsimulation (SUMO when installed and requested) and returns the layout map, a traffic map, "
            "KPIs and, for districts, a comparison of plain streets against streets with arterials."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, kind: str = "grid_district", size: float = 1400, spacing: float = 120, density: float = 0.7,
            residential: int = 3, retail: int = 1, office: int = 1, arterials_every: int = 4, hubs: int = 3,
            compare_arterials: bool = True, engine: str = "builtin", duration: int = 180, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if kind not in KINDS or engine not in ("builtin", "sumo") or not (600 <= size <= 4000) or not (60 <= spacing <= 400) \
                or not (0.1 <= density <= 1.0) or not (0 <= hubs <= 8) or not (30 <= duration <= 900):
            return s.finish(f"kind must be one of {', '.join(KINDS)}; engine builtin or sumo; size 600-4000, spacing 60-400, density 0.1-1, hubs 0-8, duration 30-900.", success=False)
        import cityflow as us

        note = ""
        if engine == "sumo" and not shutil.which("sumo"):
            engine, note = "builtin", " (SUMO is not installed here, so the built-in microsimulation ran)"
        mix = {"residential": max(0, residential), "retail": max(0, retail), "office": max(0, office)}
        variants = {"design": arterials_every if kind == "grid_district" else 0}
        if kind == "grid_district" and compare_arterials and arterials_every:
            variants = {"plain": 0, "with_arterials": arterials_every}

        out = s.exp.artifacts_dir
        built, kpis = {}, {}
        for name, major in variants.items():
            s.phase("Designing", f"{kind}: {name}")
            city = make_layout(us, kind, size, spacing, density, mix, major, hubs, seed)
            city.scenario = name.replace("_", " ")            # the comparison page labels its columns by scenario, so they must differ
            if "demand" in kw and kw["demand"] == "rush_hour":
                city.set_sim(profile=[0.5, 1.0, 1.7, 1.0])
            city.assign()
            city.simulate(duration=duration, warmup=min(240, duration), engine=engine)
            s.check_cancel()
            built[name] = city
            m = city.results["assignment"].metrics
            kpis[name] = {k: m[k] for k in ("avg_speed_kmh", "avg_trip_time_min", "total_delay_veh_h", "pct_over_capacity", "road_km", "buildings", "trips_per_hour")}
            us.render_png(city, str(out / f"layout_{name}.png"), mode="vc", result=city.results["assignment"], bottlenecks=5); s._note(f"layout_{name}.png")

        names = list(built)
        ws = us.Workspace(str(s.exp.dir / "cityflow_ws"))
        video = None
        for f in sorted(ws.record_run(built[names[-1]]).glob("simulation.*")):
            shutil.copy(f, out / f"layout_{f.name}"); video = s._note(f"layout_{f.name}")
        if len(names) == 2:
            cdir = ws.save_comparison(us.compare(built[names[0]], built[names[1]]))
            if (cdir / "report.html").exists():
                shutil.copy(cdir / "report.html", out / "layout_comparison.html"); s._note("layout_comparison.html")
            try:
                from cityflow.video import find_ffmpeg
                if find_ffmpeg():
                    us.render_comparison_video(built[names[0]], built[names[1]], str(out / "layout_comparison.mp4"), size="720p", fps=20, quality="good")
                    video = s._note("layout_comparison.mp4")
            except Exception as exc:
                s.progress(f"layout_comparison.mp4 skipped: {type(exc).__name__}")
        rows = [[n, *(round(v, 2) for v in k.values())] for n, k in kpis.items()]
        s.save_table("layout_kpis.md", ["variant", *kpis[names[0]].keys()], rows, title=f"{kind} traffic")
        s.record("layout", {"kind": kind, "spacing": spacing, "density": density}, kind, {"duration": duration}, {f"{n}_{k}": v for n, kk in kpis.items() for k, v in kk.items()}, seed=seed, stage="evaluation")
        best_n, best_k = min(kpis.items(), key=lambda kv: kv[1]["total_delay_veh_h"])
        s.headline([
            (f"{best_k['total_delay_veh_h']:.0f} veh-h", f"Best delay ({best_n})"),
            (f"{best_k['avg_speed_kmh']:.1f} km/h", f"Avg speed ({best_n})"),
            (f"{best_k['avg_trip_time_min']:.1f} min", f"Trip time ({best_n})"),
        ])
        text = "; ".join(f"{n}: {k['avg_speed_kmh']:.1f} km/h average speed, {k['avg_trip_time_min']:.1f} min per trip, {k['total_delay_veh_h']:.0f} veh-h delay" for n, k in kpis.items())
        return s.finish(f"{kind} ({kpis[names[0]]['road_km']:.0f} road-km, {kpis[names[0]]['buildings']:.0f} buildings). {text}.{note}", video=video, kpis=kpis)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def design_layout(kind: str = "grid_district", size: float = 1400, spacing: float = 120, density: float = 0.7,
                          residential: int = 3, retail: int = 1, office: int = 1, arterials_every: int = 4, hubs: int = 3,
                          compare_arterials: bool = True, engine: str = "builtin", duration: int = 180, seed: int = 0) -> str:
            """Build a layout from scratch and test its traffic.

            Args:
                kind: grid_district, campus, car_park, interchange or radial_town.
                size: District size in metres (grid_district, 600-4000).
                spacing: Block spacing in metres (60-400).
                density: Building density (0.1-1).
                residential: Relative share of residential buildings.
                retail: Relative share of retail buildings.
                office: Relative share of office buildings.
                arterials_every: Every n-th street is an arterial (0 = none).
                hubs: Trip hubs (stations, stadium gates) around the district (0-8).
                compare_arterials: Also build the plain-streets version and compare.
                engine: builtin or sumo.
                duration: Seconds of microsimulation (30-900).
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, kind=kind, size=size, spacing=spacing, density=density, residential=residential, retail=retail, office=office,
                                     arterials_every=arterials_every, hubs=hubs, compare_arterials=compare_arterials, engine=engine, duration=duration, seed=seed), indent=2, default=str)
        return design_layout
