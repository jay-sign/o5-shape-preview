"""City outbreak workflow: a SEIR epidemic over a cityflow city, with responses compared to doing nothing."""

from __future__ import annotations

import json
import shutil
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

TEMPLATES = ("demo", "grid", "radial", "roundabout", "parking_lot", "interchange", "campus")


class CityOutbreakWorkflow(BaseWorkflow):
    routing = 'A disease spreading through a city and which responses protect people, compared with doing nothing, with epidemic curves and a map animation; the default for outbreaks in a place'
    kit = "outbreak"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "city_outbreak"

    @property
    def tool_name(self) -> str:
        return "run_city_outbreak"

    @property
    def title(self) -> str:
        return "City Outbreak Response"

    @property
    def description(self) -> str:
        return (
            "Uses a cityflow city (demo, template, named place or a layout you designed) as the stage: people live in its residential "
            "buildings, work and study in its workplaces and civic buildings, and mix in neighbourhood places. A SEIR epidemic is calibrated "
            "to the R0 you give, then each response (close_schools, close_workplaces, lockdown, masks, vaccinate_hubs, vaccinate_random, "
            "isolate_cases) is run on the same seeds as the do-nothing baseline. Returns epidemic curves, peak and attack-rate comparison, "
            "and a map animation of the baseline beside the best response."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, place: str = "demo", agents: int = 6000, days: int = 120, r0: float = 2.5,
            responses: str = "close_schools,close_workplaces,masks,vaccinate_hubs,vaccinate_random,isolate_cases", seeds: int = 3,
            animate: bool = True, radius: int = 1500, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits.outbreak.model import RESPONSES, build_population, calibrate_beta, simulate
        from kits import outbreak as kit
        import cityflow as us

        picked = [r.strip() for r in responses.split(",") if r.strip()]
        if any(r not in RESPONSES for r in picked) or not picked or not (500 <= agents <= 30000) or not (30 <= days <= 365) or not (1.1 <= r0 <= 6) or not (1 <= seeds <= 8):
            return s.refuse(f"Use responses from {', '.join(RESPONSES)}; agents 500-30000, days 30-365, r0 1.1-6, seeds 1-8.", kit="outbreak")

        s.plan({"Building the city": 1.0, "Calibrating the disease": 0.3, "Simulating": 1.0 + 0.8 * len(picked) * seeds, "Rendering the map": 6.0 if animate else 0.01})
        s.phase("Building the city", place)
        note, key = "", place.strip().lower()
        try:
            city = us.City.synthetic() if key in ("demo", "synthetic", "") else us.City.template(key) if key in TEMPLATES else us.City.load(place, radius=radius)
        except Exception as exc:
            avail = ", ".join(sorted(TEMPLATES))
            return s.finish(
                f"Could not load real-world street network for '{place}' ({type(exc).__name__}: {exc}). "
                f"Check internet connectivity / spelling, or pass place='demo' or a built-in template ({avail}).",
                success=False,
            )
        try:
            pop = build_population(city, agents, 0)
        except ValueError as exc:
            return s.finish(str(exc), success=False)
        s.phase("Calibrating the disease", f"R0 {r0:g}")
        beta = calibrate_beta(pop, r0)

        scenarios = {"baseline": ()} | {r: (r,) for r in picked}
        runs: dict[str, list] = {}
        n_runs, done_runs = len(scenarios) * seeds, 0
        for name, resp in scenarios.items():
            s.phase("Simulating", name)
            runs[name] = []
            for sd in range(seeds):
                pop_sd = build_population(city, agents, sd)
                runs[name].append(simulate(pop_sd, beta, days, sd, resp))
                done_runs += 1
                s.progress(f"{name}, seed {sd + 1}/{seeds} done", done_runs / n_runs)
                s.check_cancel()

        def mean(name, key):
            return float(np.mean([r[key] for r in runs[name]]))

        res = {n: {"peak_infectious": mean(n, "peak_infectious"), "peak_day": mean(n, "peak_day"), "attack_rate": mean(n, "attack_rate")} for n in runs}
        qc = kit.KIT.run_check(res)

        def curves(ax):
            for i, name in enumerate(runs):
                arr = np.mean([[x["I"] for x in r["series"]] for r in runs[name]], 0)
                ax.plot(range(len(arr)), arr, label=name, color=("#555" if name == "baseline" else PALETTE[(i - 1) % len(PALETTE)]) if PALETTE else None, linewidth=2.2 if name == "baseline" else 1.4)
            ax.legend(fontsize=8)
        s.figure("outbreak_curves.png", curves, title=f"Infectious people per day ({agents} people, R0 {r0:g}, mean of {seeds} seeds)", xlabel="day", ylabel="infectious")
        names = list(runs)
        s.figure("outbreak_attack.png", lambda ax: ax.barh(names[::-1], [res[n]["attack_rate"] * 100 for n in names[::-1]], color=PALETTE[0] if PALETTE else None),
                 title="Share of people ever infected (%)", xlabel="%")
        rows = [[n, round(res[n]["peak_infectious"]), round(res[n]["peak_day"]), f"{res[n]['attack_rate'] * 100:.1f}%", f"{(1 - res[n]['attack_rate'] / max(res['baseline']['attack_rate'], 1e-9)) * 100:.0f}%" if n != "baseline" else "-"] for n in names]
        s.save_table("outbreak_responses.md", ["response", "peak infectious", "peak day", "ever infected", "infections avoided"], rows, title=f"{city.name}{note}")
        best = min((n for n in names if n != "baseline"), key=lambda n: res[n]["attack_rate"])

        video = None
        if animate and shutil.which("ffmpeg"):
            s.phase("Rendering the map", f"baseline beside {best}")
            video = self._animate(s, city, runs["baseline"][0], runs[best][0], pop, best)
        metrics = {f"{n}_attack_rate": res[n]["attack_rate"] for n in names} | {f"{n}_peak": res[n]["peak_infectious"] for n in names} | {"beta": beta, "r0": r0}
        s.record("outbreak", {"place": place, "responses": picked}, place, {"days": days, "agents": agents, "seeds": seeds}, metrics, stage="evaluation")
        s.save_json("city_outbreak.json", {"city": city.name, "r0": r0, "beta": beta, "results": res, "check": qc})
        b = res["baseline"]
        s.headline([(f"{b['attack_rate'] * 100:.0f}%", "infected with no response"), (f"{res[best]['attack_rate'] * 100:.0f}%", f"infected with {best}"),
                    (f"{b['peak_infectious']:.0f}", f"peak infectious (day {b['peak_day']:.0f})"), (f"{res[best]['peak_infectious']:.0f}", f"peak infectious with {best}")])
        return s.finish(f"In {city.name}{note}, doing nothing infected {b['attack_rate'] * 100:.0f}% of {agents} people (peak {b['peak_infectious']:.0f} infectious around day {b['peak_day']:.0f}). "
                        f"The best response, {best}, cut that to {res[best]['attack_rate'] * 100:.0f}% (peak {res[best]['peak_infectious']:.0f}); "
                        + ", ".join(f"{n} {res[n]['attack_rate'] * 100:.0f}%" for n in names if n not in ("baseline", best)) + f" (mean of {seeds} seeds).",
                        video=video, check=qc, results=res)

    def _animate(self, s, city, base, alt, pop, label):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import animation

        xy = pop.xy_home
        allb = pop.place_xy
        lo, hi = allb.min(0), allb.max(0)
        fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.8), dpi=100)
        fig.patch.set_facecolor("#10151c")
        rng = np.random.default_rng(0)
        sample = allb[rng.choice(len(allb), min(len(allb), 4000), replace=False)]
        scat, text = [], []
        for ax, title in zip(axes, ("do nothing", label)):
            ax.set_facecolor("#10151c"); ax.set_xticks([]); ax.set_yticks([]); ax.set_aspect("equal")
            ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1])
            ax.scatter(sample[:, 0], sample[:, 1], s=1.5, c="#3a4452")
            scat.append(ax.scatter([], [], s=6, c="#ff5a4e"))
            ax.set_title(title, color="#e8edf3", fontsize=11)
            text.append(ax.text(0.02, 0.03, "", transform=ax.transAxes, color="#e8edf3", fontsize=9))
        frames = min(len(base["infectious_frames"]), len(alt["infectious_frames"]))
        out = str(s.exp.artifacts_dir / "outbreak_map.mp4")
        writer = animation.FFMpegWriter(fps=10, bitrate=1800)

        def draw(f):
            for sc, tx, run in zip(scat, text, (base, alt)):
                idx = run["infectious_frames"][f]
                sc.set_offsets(xy[idx] if len(idx) else np.empty((0, 2)))
                tx.set_text(f"day {f}   infectious {len(idx)}")
        with writer.saving(fig, out, 100):
            for f in range(frames):
                draw(f); writer.grab_frame()
                s.check_cancel()
        plt.close(fig)
        s._note("outbreak_map.mp4")
        return "outbreak_map.mp4"

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_city_outbreak(place: str = "demo", agents: int = 6000, days: int = 120, r0: float = 2.5,
                              responses: str = "close_schools,close_workplaces,masks,vaccinate_hubs,vaccinate_random,isolate_cases", seeds: int = 3,
                              animate: bool = True, radius: int = 1500) -> str:
            """Simulate a disease in a city and compare responses with doing nothing.

            Args:
                place: demo, a template (grid, radial, roundabout, parking_lot, interchange, campus), a place name or 'lat, lon'.
                agents: People simulated (500-30000).
                days: Days to simulate (30-365).
                r0: Basic reproduction number (1.1-6).
                responses: Comma list from close_schools, close_workplaces, lockdown, masks, vaccinate_hubs, vaccinate_random, isolate_cases.
                seeds: Seeds per scenario (1-8).
                animate: Render a map animation of the baseline beside the best response.
                radius: Metres of map for a named place.
            """
            return json.dumps(wf.run(ctx, place=place, agents=agents, days=days, r0=r0, responses=responses, seeds=seeds, animate=animate, radius=radius), indent=2, default=str)
        return run_city_outbreak
