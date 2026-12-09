"""Stadium Night workflow: a crowd leaves a stadium into a city, and dispersal plans are compared minute by minute."""

from __future__ import annotations

import json
from typing import Any

import libs_path  # noqa: F401

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


class StadiumEventWorkflow(BaseWorkflow):
    routing = (
        "A stadium or arena emptying into the surrounding streets after an event: how long the crowd takes to get home "
        "and which dispersal plan (staged release, contraflow, a relief road, shuttles, a full playbook) works best, "
        "with an interactive 2D/3D replay page"
    )
    kit = "city"

    @property
    def id(self) -> str:
        return "stadium_event"

    @property
    def tool_name(self) -> str:
        return "run_stadium_event"

    @property
    def title(self) -> str:
        return "Stadium Night"

    @property
    def description(self) -> str:
        return (
            "Uses cityflow to simulate the minutes after the final whistle. Each plan (baseline, staged, oneway, relief, shuttle, playbook) is run car by car on the "
            "street network with the crowd's own route choice, and compared on the time until 90% of people are home, car-park waits, queues and speed near the "
            "arena. With a place name or lat/lon it uses the real streets, stadium outline, car parks and stations from OpenStreetMap; with place='demo' it uses an "
            "invented district. Returns a comparison table and charts, plus an interactive page that replays every plan in 2D and 3D, day or night."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, place: str = "demo", attendance: int = 0, capacity: int = 0, plans: str = "", stress: bool = False,
            radius: int = 1700, duration: int = 4200, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import base as kits_base
        import kits.city  # noqa: F401
        from cityflow.event import PLANS, make_stadium_district, run_event, run_stress, stadium_of, set_stadium
        from cityflow.stadium_page import build_stadium_page

        picked = [p.strip() for p in plans.split(",") if p.strip()] or list(PLANS)
        if any(p not in PLANS for p in picked) or not (0 <= attendance <= 120000) or not (2400 <= duration <= 7200) or not (600 <= radius <= 3000):
            return s.refuse(f"Use plans from {', '.join(PLANS)}; attendance up to 120000; duration 2400-7200 s; radius 600-3000 m.", kit="city")
        s.plan({"Loading the place": 1.0, "Simulating the plans": 6.0 * len(picked) / 6, "Stress test": 20.0 if stress else 0.01, "Writing the page": 1.5})
        s.phase("Loading the place", place)
        key = place.strip().lower()
        synthetic_fallback = key in ("demo", "synthetic", "")
        try:
            if synthetic_fallback:
                city = make_stadium_district()
                if attendance:
                    st = stadium_of(city)
                    st.attendance = int(attendance)
                    set_stadium(city, st)
            else:
                from cityflow.site import fetch_site
                city = fetch_site(place, radius=radius, attendance=attendance or None, capacity=capacity or None, progress=lambda m: s.progress(m))
        except Exception as exc:
            return s.finish(f"Could not load '{place}': {type(exc).__name__}: {exc}. Run it with place='demo', or check the network connection to OpenStreetMap.", success=False)
        s.phase("Simulating the plans", f"{len(picked)} plans")
        study = run_event(city, plans=picked, duration=float(duration), progress=lambda m: s.progress(m), check=s.check_cancel)
        if stress:
            s.phase("Stress test", "five bad-night variants")
            run_stress(study, plans=picked, progress=lambda m: s.progress(m), check=s.check_cancel)
        s.phase("Writing the page")
        html = s.path("stadium_night.html")
        build_stadium_page(study, html)
        s._note("stadium_night.html")
        rows_all = study.table()
        s.figure("stadium_clearance.png", lambda ax: ax.barh([r["title"] for r in rows_all][::-1], [r["clear90_min"] for r in rows_all][::-1], color=PALETTE[0] if PALETTE else None),
                 title="Minutes until 90% of the crowd is home", xlabel="minutes")
        s.save_table("stadium_plans.md", ["plan", "90% home (min)", "98% home (min)", "mean extra delay (min)", "worst car-park wait (min)", "peak queue", "speed near arena (km/h)", "saved vs baseline (min)"],
                     [[r["title"], round(r["clear90_min"], 1), round(r["clear98_min"], 1), round(r["mean_extra_min"], 1), round(r["p90_wait_min"], 1), r["peak_queue"], round(r["near_speed_kmh"], 1), round(r["saved_min"], 1)] for r in rows_all],
                     title=f"{study.stadium.name}: {study.params['attendance']:,} people")
        s.save_json("stadium_event.json", {"stadium": study.stadium.name, "params": study.params, "table": rows_all, "stress": study.stress, "best": study.best})
        for r in rows_all:
            s.record(
                r["plan"],
                {"plan": r["plan"]},
                study.stadium.name,
                {"attendance": study.params["attendance"], "place": place},
                {"clear90_min": r["clear90_min"], "clear98_min": r["clear98_min"], "p90_wait_min": r["p90_wait_min"], "peak_queue": r["peak_queue"]},
                stage="evaluation",
            )
        ref_plan = "baseline" if "baseline" in study.runs else picked[0]
        base = study.runs[ref_plan].metrics
        best = study.best
        bm = study.runs[best].metrics
        qc = kits_base.get("city").run_check({"clear90_min": bm["clear90_min"], "duration_min": duration / 60.0, "synthetic_fallback": synthetic_fallback})
        s.headline([(f"{base['clear90_min']:.0f} min", f"to get 90% home ({ref_plan})"), (f"{bm['clear90_min']:.0f} min", f"with {best}"), (f"{base['clear90_min'] - bm['clear90_min']:.0f} min", "saved"), (f"{base['peak_queue']:,}", "cars waiting at the peak")],
                   finding=f"At {study.stadium.name}, {best} cuts 90% clearance from {base['clear90_min']:.0f} to {bm['clear90_min']:.0f} min.")
        return s.finish(f"At {study.stadium.name}, {study.params['attendance']:,} people leave at once. With {ref_plan} 90% are home after {base['clear90_min']:.0f} minutes; the best plan, "
                        f"{best}, gets there in {bm['clear90_min']:.0f}. "
                        + "; ".join(f"{r['title']} {r['clear90_min']:.0f} min" for r in rows_all if r["plan"] not in (ref_plan, best)) + ". "
                        + "Crowd and demand are modelled, so read this as a comparison between plans rather than a forecast. Open stadium_night.html for the 2D/3D replay.",
                        check=qc, page="stadium_night.html", results={r["plan"]: r["clear90_min"] for r in rows_all}, best=best)

    def as_tool(self, ctx: WorkflowContext):
        wf = self

        def run_stadium_event(place: str = "demo", attendance: int = 0, capacity: int = 0, plans: str = "",
                              stress: bool = False, radius: int = 1700, duration: int = 4200) -> str:
            """Simulate a stadium emptying into surrounding streets and compare dispersal plans (baseline, staged, oneway, relief, shuttle, playbook).

            Args:
                place: Stadium/city name or 'lat, lon' on OpenStreetMap, or 'demo' for the offline district.
                attendance: Override attendance (0 = default 85% of venue capacity, up to 120000).
                capacity: Override capacity (0 = infer from OpenStreetMap or demo default).
                plans: Comma-separated subset of plans (empty = all six).
                stress: Re-run across five bad-night variants (wet weather, higher car share, exit bottleneck, burst, transit delay).
                radius: Street network radius in metres around the stadium (600-3000).
                duration: Simulated seconds including warm-up (2400-7200).
            """
            return json.dumps(wf.run(ctx, place=place, attendance=attendance, capacity=capacity, plans=plans,
                                     stress=stress, radius=radius, duration=duration), indent=2, default=str)
        return run_stadium_event
