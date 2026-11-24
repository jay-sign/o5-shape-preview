"""Origin-of-complexity workflow, built on evolab morphology: simple cells under rising pressure, with a no-mutation control."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

ORGANS = ("n_flagella", "n_spikes", "n_feelers")


def _series(sim, species_id: int, key: str):
    out = []
    for entry in sim.log:
        m = entry.get("morph", {}).get(species_id)
        if m:
            out.append((entry["t"], m[key][0] if key in m else sum(m[o][0] for o in ORGANS)))
    return out


class OriginComplexityWorkflow(BaseWorkflow):
    routing = "How simple cells became complex creatures: evolve organs, armour, speed and senses from plain cells under rising pressure, with a no-mutation control; the default for 'evolution of complexity'"
    kit = "origin"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "origin_complexity"

    @property
    def tool_name(self) -> str:
        return "run_origin_complexity"

    @property
    def title(self) -> str:
        return "Origin of Complexity"

    @property
    def description(self) -> str:
        return (
            "Uses evolab's open-ended mode with evolving morphology: plain cells with no organs live in a pond whose pressure rises in epochs "
            "(hunters, a moving food bay, acid, a drought). Nothing rewards complexity; selection keeps what survives. Returns organs, defence, "
            "speed and sight over time against a no-mutation control, the steps at which organ counts first reach 1, 2 and 3, a body gallery "
            "of founders against descendants, and a replay."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, steps: int = 12000, hunters: int = 8, cells: int = 110, seeds: int = 2, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if not (2000 <= steps <= 60000) or not (0 <= hunters <= 30) or not (30 <= cells <= 160) or not (1 <= seeds <= 5):
            return s.refuse("Use steps 2000-60000, hunters 0-30, cells 30-160, seeds 1-5.", kit="origin")
        from kits.ecosystem.pond import build, make_body, run
        from kits import origin as kit

        third = steps // 3
        epochs = (0, third, 2 * third)
        runs = {"evolving": [], "control": []}
        keep = None
        s.plan({"Simulating": 1.0})
        done_runs = 0
        for label, mutation in (("evolving", "normal"), ("control", "none")):
            for sd in range(seeds):
                s.phase("Simulating", f"{label}, seed {sd + 1}/{seeds}")
                exp, parts = build(seed=sd + 1, mutation=mutation, body=make_body("morphology", organs=0.0), hunters=hunters, cells=cells, epochs=epochs)
                sim, rows = run(exp, parts, steps, every=max(50, steps // 100), on_tick=lambda r: s.check_cancel())
                cid = parts["cell"].id
                runs[label].append({"rows": rows, "organs": _series(sim, cid, "organs"), "defense": _series(sim, cid, "defense"), "speed": _series(sim, cid, "speed"),
                                    "sight": _series(sim, cid, "sight"), "pop": rows[-1]["cells"]})
                done_runs += 1
                s.progress(f"{label}, seed {sd + 1}/{seeds} done", done_runs / (2 * seeds))
                if label == "evolving" and sd == 0:
                    keep = exp

        def mean_curve(label, key):
            ser = [r[key] for r in runs[label] if r[key]]
            n = min(len(x) for x in ser)
            return [x[0] for x in ser[0][:n]], np.mean([[v for _, v in x[:n]] for x in ser], 0)

        for key, title in (("organs", "Organs per cell (flagella + spikes + feelers)"), ("defense", "Defence"), ("speed", "Speed"), ("sight", "Sight")):
            def draw(ax, key=key):
                for i, label in enumerate(("evolving", "control")):
                    t, v = mean_curve(label, key)
                    ax.plot(t, v, label=label, color=PALETTE[i] if PALETTE else None)
                for e in epochs[1:]:
                    ax.axvline(e, color="#888", linewidth=0.8, linestyle=":")
                ax.legend()
            s.figure(f"origin_{key}.png", draw, title=title + " (dotted: pressure rises)", xlabel="step", ylabel=key)

        t, organs = mean_curve("evolving", "organs")
        first = {k: next((int(tt) for tt, v in zip(t, organs) if v >= k), None) for k in (1, 2, 3)}
        organ_gain = float(organs[-1] - organs[0])
        c_t, c_org = mean_curve("control", "organs")
        try:
            keep.gallery(str(s.exp.artifacts_dir / "origin_gallery.png")); s._note("origin_gallery.png")
            keep.replay(str(s.exp.artifacts_dir / "origin_replay.html"), steps=300); s._note("origin_replay.html")
        except Exception as exc:
            s.progress(f"gallery/replay skipped: {type(exc).__name__}")
        qc = kit.KIT.run_check({"final_population": float(np.mean([r["pop"] for r in runs["evolving"]])), "organ_gain": organ_gain})
        rows = [["evolving", round(float(organs[0]), 2), round(float(organs[-1]), 2), *(first[k] if first[k] is not None else "-" for k in (1, 2, 3))],
                ["control", round(float(c_org[0]), 2), round(float(c_org[-1]), 2), "-", "-", "-"]]
        s.save_table("origin_milestones.md", ["run", "organs at start", "organs at end", "first step at 1 organ", "2 organs", "3 organs"], rows, title=f"{seeds} seeds, {steps} steps, {hunters} hunters")
        metrics = {"organs_start": float(organs[0]), "organs_end": float(organs[-1]), "control_organs_end": float(c_org[-1]), "organ_gain": organ_gain}
        s.record("origin", {"hunters": hunters, "cells": cells}, "origin", {"steps": steps, "seeds": seeds}, metrics, stage="evaluation")
        s.save_json("origin_complexity.json", {"metrics": metrics, "milestones": first, "check": qc})
        said = (f"Organs per cell rose from {organs[0]:.2f} to {organs[-1]:.2f} over {steps} steps ({seeds} seeds), while the no-mutation control ended at {c_org[-1]:.2f}."
                + (f" The lineage first averaged 1 organ at step {first[1]}" + (f", 2 at step {first[2]}" if first[2] else "") + (f" and 3 at step {first[3]}." if first[3] else ".") if first[1] else " The lineage never averaged a full organ."))
        s.headline([(f"{organs[0]:.2f} to {organs[-1]:.2f}", "organs per cell"), (f"{c_org[-1]:.2f}", "organs in the no-mutation control"),
                    (f"step {first[1]}" if first[1] else "never", "first reached 1 organ")])
        return s.finish(said, check=qc, milestones=first, metrics=metrics)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_origin_complexity(steps: int = 12000, hunters: int = 8, cells: int = 110, seeds: int = 2) -> str:
            """Evolve complexity from plain cells under rising pressure and compare with a no-mutation control.

            Args:
                steps: Simulation steps (2000-60000).
                hunters: Hunters that eat cells (0-30).
                cells: Starting cells (30-160).
                seeds: Seeds per run (1-5).
            """
            return json.dumps(wf.run(ctx, steps=steps, hunters=hunters, cells=cells, seeds=seeds), indent=2, default=str)
        return run_origin_complexity
