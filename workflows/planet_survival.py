"""Planetary survival workflow: screen how a human body fares on each world (first-order model)."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from kernel.lab.planets import SOLAR_SYSTEM, World, assess
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

HAZARDS = ["hypoxia", "decompression", "hypercapnia", "hypothermia", "hyperthermia", "toxicity", "radiation", "gravity_load"]


def _fmt_t(t: float) -> str:
    if not np.isfinite(t):
        return "no acute limit"
    return f"{t:.0f} s" if t < 120 else f"{t/60:.0f} min" if t < 7200 else f"{t/3600:.0f} h"


class PlanetSurvivalWorkflow(BaseWorkflow):
    routing = 'Human body on other planets'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "planet_survival"

    @property
    def tool_name(self) -> str:
        return "run_planet_survival"

    @property
    def title(self) -> str:
        return "Human Body on Every Planet"

    @property
    def description(self) -> str:
        return (
            "Screen what would happen to a human exposed to each world's gravity, pressure, temperature and atmosphere "
            "(all solar-system bodies built in, plus custom worlds). Scores each hazard (hypoxia, decompression, CO2, "
            "cold, heat, toxicity, radiation, gravity load), names the dominant killer, estimates time to incapacitation, "
            "and can compare bare vs. suited. First-order threshold model for explanation, NOT a validated physiological "
            "simulation or medical guidance."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, worlds: str = "", custom_worlds_json: str = "", suited: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        pool = list(SOLAR_SYSTEM)
        try:
            for w in (json.loads(custom_worlds_json) if custom_worlds_json else []):
                pool.append(World(**w))
        except (json.JSONDecodeError, TypeError) as exc:
            return s.finish(f"custom_worlds_json invalid: {exc}. Fields: name, gravity, pressure_kpa, temp_c, o2_frac, [co2_frac, toxic, radiation, note].", success=False)
        if worlds.strip():
            want = [w.strip().lower() for w in worlds.split(",") if w.strip()]
            pool = [w for w in pool if any(q in w.name.lower() for q in want)]
        if not pool:
            return s.finish("No matching worlds. Built-ins: " + ", ".join(w.name for w in SOLAR_SYSTEM), success=False)
        s.phase("Planetary Screening", f"{len(pool)} worlds, bare and {'suited' if suited else 'bare only'}")
        rows = []
        for w in pool:
            s.check_cancel()
            bare = assess(w)
            suit = assess(w, suit=True) if suited else None
            rows.append({"world": w, "bare": bare, "suit": suit})
            s.record(w.name, w.__dict__, "body", {"suited": suited},
                     {"survivability_bare": bare["survivability"], **({"survivability_suited": suit["survivability"]} if suit else {})})
        rows.sort(key=lambda r: -r["bare"]["survivability"])

        def draw(ax):
            names = [r["world"].name for r in rows]; y = np.arange(len(rows))
            ax.barh(y - 0.2, [r["bare"]["survivability"] for r in rows], 0.4, color=PALETTE[1], label="bare")
            if suited:
                ax.barh(y + 0.2, [r["suit"]["survivability"] for r in rows], 0.4, color=PALETTE[2], label="pressure suit + life support")
            ax.set_yticks(y); ax.set_yticklabels(names); ax.invert_yaxis(); ax.set_xlim(0, 1.08)
            if suited: ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2, frameon=False)
        s.figure("planet_survivability.png", draw, size=(9, 5.5), title="Survivability score by world (1 = no acute hazard)")

        def heat(ax):
            m = np.array([[r["bare"]["hazards"][h] for h in HAZARDS] for r in rows])
            im = ax.imshow(m, cmap="Reds", vmin=0, vmax=1, aspect="auto"); ax.grid(False)
            ax.set_xticks(range(len(HAZARDS))); ax.set_xticklabels(HAZARDS, rotation=35, ha="right")
            ax.set_yticks(range(len(rows))); ax.set_yticklabels([r["world"].name for r in rows])
            import matplotlib.pyplot as plt; plt.colorbar(im, ax=ax, label="hazard (0-1)")
        s.figure("planet_hazard_matrix.png", heat, size=(9, 5.5), title="Hazard matrix (bare human)")
        hdr = ["World", "Gravity (m/s²)", "Weight of 70 kg person", "Dominant hazard", "Time to incapacitation (bare)", "Survivability bare"] + (["Suited"] if suited else [])
        s.save_table("planet_assessment.md", hdr, [[r["world"].name, r["world"].gravity, f"{r['bare']['weight_kg_for_70kg']:.0f} kg-f", r["bare"]["dominant"],
                                                    _fmt_t(r["bare"]["time_to_incapacitation_s"]), r["bare"]["survivability"]] + ([r["suit"]["survivability"]] if suited else []) for r in rows],
                     "Human exposure screening")
        s.save_json("planet_results.json", {"model": "threshold screening", "worlds": [{"world": r["world"].__dict__, "bare": r["bare"], "suited": r["suit"]} for r in rows]})
        top = rows[0]; worst = rows[-1]
        s.headline([(f"{top['bare']['survivability']:.2f}", f"most survivable ({top['world'].name})"),
                    (f"{worst['bare']['survivability']:.2f}", f"least survivable ({worst['world'].name})"),
                    (str(len(rows)), "worlds screened")])
        return s.finish(f"Most survivable bare: {top['world'].name} ({top['bare']['survivability']:.2f}); least: {worst['world'].name} "
                        f"(dominant hazard {worst['bare']['dominant']}, ~{_fmt_t(worst['bare']['time_to_incapacitation_s'])}). "
                        "First-order screening model, not medical guidance.", ranking=[r["world"].name for r in rows])

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_planet_survival(worlds: str = "", custom_worlds_json: str = "", suited: bool = True) -> str:
            """Screen human survivability on solar-system worlds or custom planets (instant).

            Args:
                worlds: Optional comma-separated name filter (e.g. 'mars,venus,titan'). Empty = all built-in worlds plus custom ones.
                custom_worlds_json: Optional JSON list of {name, gravity, pressure_kpa, temp_c, o2_frac, co2_frac, toxic (0-1), radiation, note}.
                suited: Also score a pressurised suit with life support.
            """
            return json.dumps(wf.run(ctx, worlds=worlds, custom_worlds_json=custom_worlds_json, suited=suited), indent=2)
        return run_planet_survival
